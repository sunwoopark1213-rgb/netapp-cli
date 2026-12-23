"""E. 하드웨어 및 환경 경보 (일반적인 학습용 경보 모델).

실제 하드웨어를 제어하지 않으며 부품 교체를 CLI 로 해결하지 않습니다.
 - ONTAP CLI 에서 볼 수 있는 것: `system node environment sensors show`, `storage shelf show`, `network port show`
 - SP/BMC 에서 확인하는 것(모사): `sim sp sensors`, `sim sp events`
 - 현장 엔지니어의 물리 작업 기록(시뮬레이터 전용): `sim hw field-action`
FAS8300 의 실제 센서 이름/지원 명령은 장비·버전별로 다르므로 일반 모델로 구현했습니다.
"""
from __future__ import annotations

from ..core import CliError, Opt, command, entries_msg, glob_match, render_table

SENSOR_TYPES = ("fan", "thermal", "voltage", "current", "battery-life", "discrete", "fru", "nvmem")


def _sensors(st, node_filter="*"):
    """(node, name, type, state, value, unit) 목록 생성."""
    hw = st.data["hw"]
    rows = []
    for p in hw["psu"]:
        rows.append((p["node"], f'{p["id"]} Status', "discrete", "normal" if p["state"] == "ok" else "FAILED", p["state"], ""))
    for f in hw["fans"]:
        rows.append((f["node"], f'{f["id"]} Speed', "fan", "normal" if f["state"] == "ok" else "FAILED", f["rpm"], "RPM"))
    for t in hw["temps"]:
        state = "normal" if t["c"] < t["warn"] else "WARNING-HIGH"
        rows.append((t["node"], f'{t["sensor"]} Temp', "thermal", state, t["c"], "C"))
    for n in hw["nvmem"]:
        rows.append((n["node"], "NVMEM Battery", "nvmem", "normal" if n["state"] == "ok" else "LOW", n["battery_pct"], "%"))
        rows.append((n["node"], "NVMEM Battery Life", "battery-life", "normal" if n["state"] == "ok" else "LOW", n["battery_pct"], "%"))
    return [r for r in rows if glob_match(r[0], node_filter)]


@command("system node environment sensors show", help="Display environmental sensors", options=[
    Opt("node", "Node", "<nodename>"), Opt("type", "Sensor Type", "<sensor type>", choices=SENSOR_TYPES),
    Opt("name", "Sensor Name", "<text>")])
def sensors_show(sh, o):
    rows = [r for r in _sensors(sh.state, o.get("node", "*"))
            if ("type" not in o or r[2] == o["type"]) and glob_match(r[1], o.get("name", "*"))]
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Node", "<"), ("Sensor Name", "<"), ("Type", "<"), ("State", "<"), ("Value", ">"), ("Units", "<")],
                                 [[r[0], r[1], r[2], r[3], r[4], r[5]] for r in rows])
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))
    sh.write("[SIM] 센서 이름/값은 일반적인 학습용 모델입니다 (실제 FAS8300 센서 목록과 다를 수 있음).")


@command("storage shelf show", help="Display storage shelves", options=[
    Opt("shelf", "Shelf Name", "<text>"), Opt("node", "Node", "<nodename>")], positional="shelf")
def shelf_show(sh, o):
    st = sh.state
    n1, n2 = st.nodes
    rows = []
    for s in st.data["hw"]["shelves"]:
        if not glob_match(s["id"], o.get("shelf", "*")):
            continue
        disks = sum(1 for d in st.data["disks"] if f"1.{d['shelf']}" == s["id"])
        mods_ok = (s["iom_a"] == "ok") + (s["iom_b"] == "ok")
        paths = "multi-path" if mods_ok == 2 else ("SINGLE-PATH" if mods_ok == 1 else "NO PATH")
        state = "online" if mods_ok else "offline"
        rows.append([s["id"], s["model"], state, disks, f'{s["iom_a"]} ({n1})', f'{s["iom_b"]} ({n2})', paths])
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Shelf", "<"), ("Model", "<"), ("State", "<"), ("Disks", ">"),
                                  ("Module A (path from)", "<"), ("Module B (path from)", "<"), ("Paths", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


# ------------------------------------------------------------------ SP / 시뮬레이터 전용
@command("sim hw dimm", kind="sim", help="Show DIMM/ECC counters (training model; real command not verified)",
         options=[Opt("node", "Node", "<nodename>")])
def sim_dimm(sh, o):
    rows = [[x["node"], x["slot"], x["state"], x["ecc_corrected"], x["ecc_uncorrected"]]
            for x in sh.state.data["hw"]["dimms"] if glob_match(x["node"], o.get("node", "*"))]
    header, lines = render_table([("Node", "<"), ("Slot", "<"), ("State", "<"), ("ECC corrected", ">"), ("ECC uncorrected", ">")], rows)
    sh.emit(lines, header=header)


@command("sim hw sfp", kind="sim", help="Show SFP/transceiver diagnostics (training model)",
         options=[Opt("node", "Node", "<nodename>")])
def sim_sfp(sh, o):
    rows = [[p["node"], p["port"], p["role"], p["link"], p["sfp"]["state"], p["sfp"]["rx_dbm"], p["sfp"]["tx_dbm"]]
            for p in sh.state.data["ports"] if glob_match(p["node"], o.get("node", "*"))]
    header, lines = render_table([("Node", "<"), ("Port", "<"), ("Role", "<"), ("Link", "<"), ("SFP", "<"), ("RX dBm", ">"), ("TX dBm", ">")], rows)
    sh.emit(lines, header=header)


@command("sim sp sensors", kind="sim", help="SP-side view of sensors (SP shell item, not ONTAP CLI)",
         options=[Opt("node", "Node", "<nodename>", required=True)])
def sim_sp_sensors(sh, o):
    st = sh.state
    node = st.valid_node(o["node"])
    sh.write(f"[SIM] {node} Service Processor 관점의 센서 (실제로는 SP 에 SSH 로 접속해 확인하는 항목)")
    rows = [[r[1], r[3], r[4], r[5]] for r in _sensors(st, node)]
    sp = st.data["sp"][node]
    rows.append(["SP Network", "online" if sp["ip"] != "-" else "NO-NETWORK", sp["ip"], ""])
    header, lines = render_table([("Sensor", "<"), ("State", "<"), ("Value", ">"), ("Unit", "<")], rows)
    sh.emit(lines, header=header)


@command("sim sp events", kind="sim", help="SP-side hardware event list (SEL-like, from simulated hw events)",
         options=[Opt("node", "Node", "<nodename>", required=True)])
def sim_sp_events(sh, o):
    st = sh.state
    node = st.valid_node(o["node"])
    ev = [e for e in st.data["events"] if e["node"] == node and (e["name"].startswith("sim.hw.") or e["name"] == "netif.linkDown")]
    ev = sorted(ev, key=lambda e: e["time"], reverse=True)[:20]
    if not ev:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Time", "<"), ("Severity", "<"), ("Event", "<"), ("Message", "<")],
                                 [[e["time"], e["severity"], e["name"], e["message"]] for e in ev])
    sh.emit(lines, header=header)


_FIX = {  # 컴포넌트 접두 -> 유효한 현장 작업
    "PSU": ("replace", "reconnect"), "FAN": ("replace",), "NVMEM": ("replace",), "DIMM": ("replace",),
    "IOM": ("reseat", "replace"), "SFP": ("replace", "reconnect")}


@command("sim hw field-action", kind="sim", mutating=True,
         help="Record a PHYSICAL field action by an engineer (not possible via ONTAP CLI)", options=[
    Opt("node", "Node", "<nodename>", required=True),
    Opt("component", "PSU1|PSU2|FAN1-4|NVMEM|DIMM-A1..|IOM-A|IOM-B|SFP", "<text>", required=True),
    Opt("action", "Action", "<reseat|replace|reconnect>", choices=("reseat", "replace", "reconnect"), required=True),
    Opt("shelf", "Shelf id for IOM (e.g. 1.1)", "<text>"), Opt("port", "Port for SFP (e.g. a0b)", "<text>")])
def sim_field(sh, o):
    st = sh.state
    hw = st.data["hw"]
    node, comp, act = st.valid_node(o["node"]), o["component"].upper(), o["action"]
    sh.write("[SIM] 이 명령은 현장 엔지니어의 물리 작업(부품 교체/재장착/재연결) 결과를 시뮬레이션합니다. "
             "실제 ONTAP CLI 로는 수행할 수 없습니다.")
    prefix = next((p for p in _FIX if comp.startswith(p)), None)
    if prefix is None:
        raise CliError(f'command failed: Unknown component "{o["component"]}".')
    target, was_bad = None, False
    if prefix == "PSU":
        target = next((x for x in hw["psu"] if x["node"] == node and x["id"] == comp), None)
        was_bad = bool(target and target["state"] != "ok")
    elif prefix == "FAN":
        target = next((x for x in hw["fans"] if x["node"] == node and x["id"] == comp), None)
        was_bad = bool(target and target["state"] != "ok")
    elif prefix == "NVMEM":
        target = next((x for x in hw["nvmem"] if x["node"] == node), None)
        was_bad = bool(target and target["state"] != "ok")
    elif prefix == "DIMM":
        target = next((x for x in hw["dimms"] if x["node"] == node and x["slot"] == comp), None)
        was_bad = bool(target and target["state"] != "ok")
    elif prefix == "IOM":
        shelf = next((x for x in hw["shelves"] if x["id"] == o.get("shelf")), None)
        if shelf is None or comp not in ("IOM-A", "IOM-B"):
            raise CliError('command failed: for IOM use -component IOM-A|IOM-B and -shelf <id> (e.g. 1.1).')
        key = "iom_a" if comp == "IOM-A" else "iom_b"
        target, was_bad = shelf, shelf[key] != "ok"
    elif prefix == "SFP":
        target = st.port(node, o.get("port", ""))
        if target is None:
            raise CliError("command failed: for SFP use -port <name> (e.g. a0b).")
        was_bad = target["sfp"]["state"] != "ok" or target["link"] == "down"
    if target is None:
        raise CliError(f'command failed: Component "{o["component"]}" not found on {node}.')
    if not was_bad:
        sh.write(f"{comp} on {node} is already healthy; no change.")
        return
    if act not in _FIX[prefix]:
        st.add_event(node, "NOTICE", "sim.hw.fieldaction.nochange", f"{act} of {comp} did not clear the fault (still failed).")
        sh.write(f"작업({act}) 후에도 {comp} 상태가 변하지 않았습니다 (이 모델에서는 {'/'.join(_FIX[prefix])} 가 필요).")
        return
    if prefix == "PSU":
        target["state"] = "ok"
    elif prefix == "FAN":
        target.update(state="ok", rpm=7200)
        for t in hw["temps"]:
            if t["node"] == node:
                t["c"] = 52 if t["sensor"] == "CPU" else 24      # 냉각 복구 후 온도 정상화(모델)
    elif prefix == "NVMEM":
        target.update(state="ok", battery_pct=100)
    elif prefix == "DIMM":
        target.update(state="ok", ecc_corrected=0, ecc_uncorrected=0)
    elif prefix == "IOM":
        target["iom_a" if comp == "IOM-A" else "iom_b"] = "ok"
    elif prefix == "SFP":
        target["sfp"] = {"state": "ok", "rx_dbm": -3.1, "tx_dbm": -2.2}
        target["link"] = "up"
        st.add_event(node, "NOTICE", "netif.linkUp", f'Ethernet {target["port"]}: Link up.')
    st.add_event(node, "INFORMATIONAL", "sim.hw.fieldaction.completed", f"{act} of {comp} completed; component healthy.")
    st.sync_health()
    sh.write(f"{comp} on {node}: {act} 완료 -> 상태 정상. 경보는 헬스 재계산으로 해소됩니다 (`system health alert show`).")
    if prefix == "SFP":
        sh.write("이동했던 LIF 는 자동 복귀하지 않습니다: `network interface revert` 로 복귀하세요.")
