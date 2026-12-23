"""C. 성능 분석 / QoS.  ※ 모든 수치는 SAMPLE DATA (실측 아님). 실제 측정/자동 튜닝을 하지 않습니다."""
from __future__ import annotations

import re

from .. import perf
from ..core import CliError, Opt, command, entries_msg, glob_match, render_table

SAMPLE = "[SAMPLE DATA] 학습용 더미 성능 데이터입니다 (실측값 아님)."
_MAX = re.compile(r"^(\d+)\s*iops$|^inf$", re.I)


def _vols(cur, o):
    return {n: x for n, x in cur["vols"].items() if glob_match(n, o.get("volume", "*"))}


# ------------------------------------------------------------------ qos policy-group
@command("qos policy-group show", help="Display QoS policy groups", options=[
    Opt("policy-group", "Policy Group Name", "<text>"), Opt("vserver", "Vserver", "<vserver name>")],
    positional="policy-group")
def qos_show(sh, o):
    st = sh.state
    rows = []
    for p in st.data["perf"]["qos_policies"]:
        if not glob_match(p["name"], o.get("policy-group", "*")) or not glob_match(p["vserver"], o.get("vserver", "*")):
            continue
        wl = [n for n, v in st.data["perf"]["volumes"].items() if v["qos"] == p["name"]]
        rows.append([p["name"], p["vserver"], "user-defined", len(wl), f'0-{p["max_iops"]}IOPS', ",".join(wl) or "-"])
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Name", "<"), ("Vserver", "<"), ("Class", "<"), ("Wklds", ">"),
                                  ("Throughput", "<"), ("Volumes (sim)", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


def _parse_max(text):
    m = _MAX.match(text.strip())
    if not m:
        raise CliError(f'invalid value "{text}" for -max-throughput (simulator supports "<n>IOPS" or "INF" only)')
    return 10 ** 9 if text.strip().lower() == "inf" else int(m.group(1))


@command("qos policy-group modify", mutating=True, help="Modify a QoS policy group", options=[
    Opt("policy-group", "Policy Group Name", "<text>", required=True),
    Opt("max-throughput", "Maximum Throughput (e.g. 5000iops)", "<text>", required=True)],
    positional="policy-group")
def qos_modify(sh, o):
    st = sh.state
    pol = next((p for p in st.data["perf"]["qos_policies"] if p["name"] == o["policy-group"]), None)
    if pol is None:
        raise CliError(f'command failed: QoS policy group "{o["policy-group"]}" does not exist.')
    old, pol["max_iops"] = pol["max_iops"], _parse_max(o["max-throughput"])
    st.add_event(st.nodes[0], "NOTICE", "sim.qos.policy.modified",
                 f'QoS policy-group {pol["name"]} max-throughput changed {old} -> {pol["max_iops"]} IOPS.')
    perf.record(st)


@command("qos policy-group create", mutating=True, help="Create a QoS policy group", options=[
    Opt("policy-group", "Policy Group Name", "<text>", required=True),
    Opt("vserver", "Vserver", "<vserver name>", required=True),
    Opt("max-throughput", "Maximum Throughput (e.g. 5000iops)", "<text>"),
    Opt("is-shared", "Shared policy", "<true|false>", choices=("true", "false"))], positional="policy-group")
def qos_create(sh, o):
    st = sh.state
    if any(p["name"] == o["policy-group"] for p in st.data["perf"]["qos_policies"]):
        raise CliError(f'command failed: QoS policy group "{o["policy-group"]}" already exists.')
    mx = _parse_max(o["max-throughput"]) if "max-throughput" in o else 10 ** 9
    st.data["perf"]["qos_policies"].append({"name": o["policy-group"], "vserver": o["vserver"], "max_iops": mx,
                                            "shared": o.get("is-shared", "true") == "true"})
    st.add_event(st.nodes[0], "NOTICE", "sim.qos.policy.created", f'QoS policy-group {o["policy-group"]} created.')


# ------------------------------------------------------------------ qos statistics
@command("qos statistics volume performance show", help="Display volume performance (SAMPLE DATA)", options=[
    Opt("vserver", "Vserver", "<vserver name>"), Opt("volume", "Volume", "<volume name>")], positional="volume")
def qos_perf(sh, o):
    st = sh.state
    cur = perf.compute(st.data)
    rows = [[f"{n}-wid{abs(hash(n)) % 90000 + 1000}", st.data["perf"]["volumes"][n]["qos"] or "-", x["iops"],
             f'{x["mbps"]:.1f}MB/s', f'{x["lat_ms"]:.2f}ms'] for n, x in _vols(cur, o).items()]
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Workload", "<"), ("Policy Group", "<"), ("IOPS", ">"), ("Throughput", ">"), ("Latency", ">")], rows)
    sh.emit(lines, header=header)
    sh.write(SAMPLE)


@command("qos statistics volume latency show", help="Display volume latency breakdown (SAMPLE DATA)", options=[
    Opt("volume", "Volume", "<volume name>")], positional="volume")
def qos_latency(sh, o):
    cur = perf.compute(sh.state.data)
    rows = []
    for n, x in _vols(cur, o).items():
        rows.append([n, f'{x["lat_ms"]:.2f}ms', f'{x["qos_wait_ms"]:.2f}ms', f'{x["lat_ms"] - x["qos_wait_ms"]:.2f}ms'])
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Workload", "<"), ("Total Latency", ">"), ("QoS Max Wait", ">"), ("Other (cpu/disk/net)", ">")], rows)
    sh.emit(lines, header=header)
    sh.write(SAMPLE)


# ------------------------------------------------------------------ sim perf
@command("sim perf summary", kind="sim", help="Node / aggregate / top volume overview (SAMPLE DATA)")
def sim_summary(sh, o):
    st = sh.state
    P = st.data["perf"]
    cur = perf.compute(st.data)
    th = P["thresholds"]
    sh.write(SAMPLE)
    rows = [[n, f'{x["cpu"]:.0f}%', f'{x["mem"]}%', x["iops"], "HIGH" if x["cpu"] >= th["cpu_warn"] else "ok"] for n, x in cur["nodes"].items()]
    header, lines = render_table([("Node", "<"), ("CPU", ">"), ("Memory", ">"), ("IOPS", ">"), ("CPU state", "<")], rows)
    sh.emit(header + lines)
    sh.write("")
    rows = [[a, x["iops"], P["aggr_capacity_iops"][a], f'{x["util"]:.0f}%', "HIGH" if x["util"] >= th["aggr_util_warn"] else "ok"] for a, x in cur["aggrs"].items()]
    header, lines = render_table([("Aggregate", "<"), ("IOPS", ">"), ("Capability(sample)", ">"), ("Util", ">"), ("State", "<")], rows)
    sh.emit(header + lines)
    sh.write("")
    top = sorted(cur["vols"].items(), key=lambda kv: kv[1]["lat_ms"], reverse=True)
    rows = [[n, x["aggr"], x["iops"], f'{x["mbps"]}', f'{x["lat_ms"]:.2f}', "THROTTLED" if x["throttled"] else "-",
             "HIGH" if x["lat_ms"] >= th["lat_warn_ms"] else "ok"] for n, x in top]
    header, lines = render_table([("Volume", "<"), ("Aggr", "<"), ("IOPS", ">"), ("MB/s", ">"), ("Latency ms", ">"), ("QoS", "<"), ("State", "<")], rows)
    sh.emit(lines, header=header)


@command("sim perf history", kind="sim", help="Time series samples of a volume (SAMPLE DATA)", options=[
    Opt("volume", "Volume", "<volume name>", required=True), Opt("last", "Number of samples", "<integer>")],
    positional="volume")
def sim_history(sh, o):
    v = sh.state.data["perf"]["volumes"].get(o["volume"])
    if v is None:
        raise CliError(f'command failed: Volume "{o["volume"]}" is not part of the sample data set.')
    n = int(o["last"]) if str(o.get("last", "")).isdigit() else 12
    header, lines = render_table([("Time", "<"), ("IOPS", ">"), ("MB/s", ">"), ("Latency ms", ">")],
                                 [[x["time"], x["iops"], x["mbps"], x["lat_ms"]] for x in v["history"][-n:]])
    sh.emit(lines, header=header)
    sh.write(SAMPLE + " 조치 후 값은 마지막 행(최근 샘플)에서 비교하세요.")


@command("sim perf analyze", kind="sim", help="Facts and further checks for a volume (does not assert a root cause)",
         options=[Opt("volume", "Volume", "<volume name>", required=True)], positional="volume")
def sim_analyze(sh, o):
    st = sh.state
    P = st.data["perf"]
    if o["volume"] not in P["volumes"]:
        raise CliError(f'command failed: Volume "{o["volume"]}" is not part of the sample data set.')
    cur = perf.compute(st.data)
    x, th = cur["vols"][o["volume"]], P["thresholds"]
    node, aggr = cur["nodes"][x["node"]], cur["aggrs"][x["aggr"]]
    peers = sorted(((n, y) for n, y in cur["vols"].items() if y["aggr"] == x["aggr"] and n != o["volume"]),
                   key=lambda kv: kv[1]["iops"], reverse=True)[:2]
    base = P["volumes"][o["volume"]]["history"][0]
    sh.write(SAMPLE)
    sh.write(f'관찰된 사실 ({o["volume"]}):')
    facts = [f'지연시간 {x["lat_ms"]:.2f} ms (경고 기준 {th["lat_warn_ms"]} ms, 24시간 전 샘플 {base["lat_ms"]} ms)',
             f'IOPS {x["iops"]} (요구 {x["demand"]}), QoS 상한 {x["limit"] if x["limit"] else "없음"}'
             + (f' -> THROTTLED, QoS 대기 {x["qos_wait_ms"]} ms' if x["throttled"] else ""),
             f'노드 {x["node"]} CPU {node["cpu"]:.0f}% (기준 {th["cpu_warn"]}%)',
             f'Aggregate {x["aggr"]} 사용률 {aggr["util"]:.0f}% (기준 {th["aggr_util_warn"]}%)',
             "같은 aggregate 의 상위 IOPS 볼륨: " + ", ".join(f"{n}={y['iops']}" for n, y in peers)]
    for f in facts:
        sh.write("  - " + f)
    sh.write("병목 후보 구분 (단정이 아닌 가능성):")
    cands = []
    if x["throttled"]:
        cands.append("QoS 상한에 의한 제한: 요구 IOPS 가 상한을 초과하고 QoS 대기시간이 존재")
    if node["cpu"] >= th["cpu_warn"]:
        cands.append("노드(CPU) 포화 후보: 노드 CPU 가 기준 이상")
    if aggr["util"] >= th["aggr_util_warn"]:
        cands.append("Aggregate(디스크) 포화 후보: aggr 사용률이 기준 이상")
    if not cands:
        cands.append("임계값을 넘는 후보 없음 (정상 범위로 보임)")
    for c in cands:
        sh.write("  * " + c)
    sh.write("추가 점검 항목 (근거 수집용):")
    for c in ["`qos statistics volume latency show` 로 QoS 대기와 기타 지연 구성 확인",
              "`qos policy-group show` 로 상한/적용 볼륨 확인, `sim perf history` 로 시작 시점 확인",
              "`event log show -event *perf*` 와 같은 시각의 변경 이력(`sim security audit show`) 대조",
              "동시간대 SnapMirror/백업/스냅샷 작업 여부 확인 (`snapmirror show`)",
              "클라이언트 측 변화(접속 수, 배치 작업)와 네트워크 지연 확인 -- 시뮬레이터 범위 밖"]:
        sh.write("  - " + c)
