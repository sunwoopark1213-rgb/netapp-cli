"""G. 라이선스, AutoSupport, 구성 백업 (모의).

 - 실제 NetApp 으로 지원 정보를 전송하지 않습니다 (AutoSupport 는 모의 이력만 기록).
 - 실제 라이선스를 발급/활성화하지 않습니다. `system license add` 는 DUMMY- 코드만 허용하며 코드는 저장하지 않습니다.
 - 백업 항목은 모두 '학습용 더미 메타데이터' 입니다. 실제 구성 백업 파일은 생성되지 않습니다.
"""
from __future__ import annotations

import re
import zlib
from datetime import datetime

from ..core import CliError, Opt, ago, command, entries_msg, glob_match, parse_iso, render_table

ISO = "%Y-%m-%d %H:%M:%S"
DUMMY = re.compile(r"^DUMMY-([A-Za-z0-9]+)-(\d{4})$")


def _lic_state(l):
    if l["expiration"] and l["expiration"] < datetime.now().strftime("%Y-%m-%d"):
        return "expired"
    return "licensed"


# ------------------------------------------------------------------ system license
@command("system license show", help="Display installed licenses", options=[
    Opt("package", "Package", "<text>"), Opt("type", "Type", "<text>")], positional="package")
def lic_show(sh, o):
    rows = [[l["package"], l["type"], l["description"], (l["expiration"] or "-") + (" (EXPIRED)" if _lic_state(l) == "expired" else "")]
            for l in sh.state.data["licenses"] if glob_match(l["package"], o.get("package", "*")) and glob_match(l["type"], o.get("type", "*"))]
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Package", "<"), ("Type", "<"), ("Description", "<"), ("Expiration", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))
    sh.write("[SIM] 모든 라이선스 정보는 학습용 더미 데이터입니다.")


@command("system license show-status", kind="approx", help="Display license status by package")
def lic_status(sh, o):
    rows = [[l["package"], _lic_state(l), "available" if _lic_state(l) == "licensed" else "NOT available (expired)"]
            for l in sh.state.data["licenses"]]
    header, lines = render_table([("Package", "<"), ("Status", "<"), ("Feature use", "<")], rows)
    sh.emit(lines, header=header)


@command("system license add", mutating=True,
         help="Add a license (simulator accepts DUMMY-<PACKAGE>-NNNN codes only; code is not stored)", options=[
    Opt("license-code", "License Code V2 (DUMMY- only)", "<license code v2>", required=True)])
def lic_add(sh, o):
    st = sh.state
    m = DUMMY.match(o["license-code"])
    if not m:
        raise CliError("command failed: this simulator accepts only DUMMY-<PACKAGE>-NNNN codes "
                       "(e.g. DUMMY-SnapMirror-0001). NEVER enter real license keys.")
    pkg = next((l for l in st.data["licenses"] if l["package"].lower() == m.group(1).lower()), None)
    if pkg is None:
        st.data["licenses"].append({"package": m.group(1), "type": "license", "description": f"{m.group(1)} License",
                                    "expiration": None, "serial": "DUMMY-0001"})
    else:
        pkg["expiration"] = None
    st.add_event(st.nodes[0], "NOTICE", "sim.license.added", f"License package {m.group(1)} installed (DUMMY code, not stored).")


# ------------------------------------------------------------------ AutoSupport
def _asup_ok(a):
    return a["enabled"] and any(h in a["reachable_hosts"] for h in a["mail_hosts"])


@command("system node autosupport show", kind="approx", help="Display AutoSupport configuration (simulated)")
def asup_show(sh, o):
    a = sh.state.data["autosupport"]
    header, lines = render_table([("Node", "<"), ("State", "<"), ("Transport", "<"), ("Mail Hosts", "<"), ("To", "<"), ("Delivery (sim)", "<")],
                                 [[n, "enable" if a["enabled"] else "disable", a["transport"], ",".join(a["mail_hosts"]),
                                   ",".join(a["to"]), "OK" if _asup_ok(a) else "FAILING"] for n in sh.state.nodes])
    sh.emit(lines, header=header)
    sh.write("[SIM] 실제 NetApp 으로 전송하지 않습니다. 수신처 example.invalid 는 존재하지 않는 더미 주소입니다.")


@command("system node autosupport modify", mutating=True, kind="approx", help="Modify AutoSupport settings (simulated)",
         options=[Opt("node", "Node", "<nodename>"), Opt("state", "State", "<enable|disable>", choices=("enable", "disable")),
                  Opt("mail-hosts", "Mail Hosts", "<text>"), Opt("transport", "Transport", "<smtp|http|https>", choices=("smtp", "http", "https"))])
def asup_modify(sh, o):
    st = sh.state
    a = st.data["autosupport"]
    if not any(k in o for k in ("state", "mail-hosts", "transport")):
        raise CliError("missing parameter(s): -state, -mail-hosts or -transport")
    if "state" in o:
        a["enabled"] = o["state"] == "enable"
    if "mail-hosts" in o:
        a["mail_hosts"] = [h.strip() for h in o["mail-hosts"].split(",") if h.strip()]
    if "transport" in o:
        a["transport"] = o["transport"]
    st.add_event(st.nodes[0], "NOTICE", "sim.asup.config.modified",
                 f'AutoSupport config: state={"enable" if a["enabled"] else "disable"} transport={a["transport"]} '
                 f'mail-hosts={",".join(a["mail_hosts"])}')


@command("system node autosupport history show", help="Display AutoSupport message history (simulated)", options=[
    Opt("node", "Node", "<nodename>"), Opt("last", "Show last N", "<integer>")])
def asup_history(sh, o):
    hist = [h for h in sh.state.data["autosupport"]["history"] if glob_match(h["node"], o.get("node", "*"))]
    hist = sorted(hist, key=lambda h: h["last_update"], reverse=True)
    hist = hist[:int(o["last"])] if str(o.get("last", "")).isdigit() else hist[:15]
    if not hist:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Seq", ">"), ("Node", "<"), ("Subject", "<"), ("Destination", "<"), ("Status", "<"),
                                  ("Attempts", ">"), ("Last Update", "<")],
                                 [[h["seq"], h["node"], h["subject"], h["destination"], h["status"], h["attempts"], h["last_update"]] for h in hist])
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("system node autosupport invoke", mutating=True, help="Generate a MOCK AutoSupport message (nothing is sent)",
         options=[Opt("node", "Node (use * for all)", "<nodename>", required=True),
                  Opt("type", "Message type", "<test|performance|all>", choices=("test", "performance", "all")),
                  Opt("message", "Message text", "<text>")])
def asup_invoke(sh, o):
    st = sh.state
    a = st.data["autosupport"]
    nodes = st.nodes if o["node"] == "*" else [st.valid_node(o["node"])]
    ok = _asup_ok(a)
    seq = max(h["seq"] for h in a["history"]) + 1 if a["history"] else 1
    for n in nodes:
        a["history"].append({"seq": seq, "node": n, "subject": (o.get("type") or "test").upper(), "destination": a["transport"],
                             "status": "sent-successful" if ok else "transmission-failed", "attempts": 1 if ok else 3,
                             "last_update": datetime.now().strftime(ISO)})
        seq += 1
    st.add_event(nodes[0], "INFORMATIONAL" if ok else "ERROR", "sim.asup.sent" if ok else "sim.asup.send.failed",
                 "MOCK AutoSupport " + ("recorded as sent." if ok else f'failed: mail host(s) {",".join(a["mail_hosts"])} unreachable or AutoSupport disabled.'))
    sh.write("The AutoSupport has been queued.")
    sh.write("[SIM] " + ("모의 전송 성공 (실제로는 아무 곳에도 전송되지 않았습니다)" if ok else
                         "모의 전송 실패: 메일 서버 설정/활성화 상태를 확인하세요 (`system node autosupport show`)"))


# ------------------------------------------------------------------ 구성 백업
@command("system configuration backup show", kind="approx", help="Display configuration backup files (simulated metadata)", options=[
    Opt("node", "Node", "<nodename>"), Opt("backup-type", "Type", "<cluster|node>", choices=("cluster", "node"))])
def backup_show(sh, o):
    bk = [b for b in sh.state.data["backups"] if glob_match(b["node"], o.get("node", "*")) and ("backup-type" not in o or b["type"] == o["backup-type"])]
    bk = sorted(bk, key=lambda b: b["created"], reverse=True)
    if not bk:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Node", "<"), ("Backup Name", "<"), ("Type", "<"), ("Created", "<"), ("Age", ">"), ("Size(MB)", ">"), ("Version", "<")],
                                 [[b["node"], b["name"], b["type"], b["created"], ago(b["created"]), b["size_mb"], b["version"]] for b in bk])
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))
    sh.write("[SIM] 학습용 더미 메타데이터입니다. 실제 백업 파일은 존재하지 않습니다.")


@command("system configuration backup create", mutating=True, kind="ontap",
         help="Create a MOCK backup metadata entry (no real backup file is created)", options=[
    Opt("node", "Node", "<nodename>", required=True), Opt("backup-name", "Backup Name", "<text>", required=True),
    Opt("backup-type", "Backup Type", "<cluster|node>", choices=("cluster", "node"), required=True)])
def backup_create(sh, o):
    st = sh.state
    node = st.valid_node(o["node"])
    name = o["backup-name"]
    if not re.match(r"^[A-Za-z0-9._-]+\.7z$", name):
        raise CliError('invalid value for -backup-name: use letters/digits/._- and a ".7z" suffix')
    if any(b["name"] == name for b in st.data["backups"]):
        raise CliError(f'command failed: Backup "{name}" already exists.')
    now = datetime.now()
    st.data["backups"].append({"name": name, "type": o["backup-type"], "node": node, "schedule": "manual", "created": now.strftime(ISO),
                               "size_mb": 38 if o["backup-type"] == "cluster" else 4, "version": st.data["upgrade"]["current"],
                               "integrity": "ok", "sim": True})
    st.add_event(node, "NOTICE", "sim.backup.created", f"MOCK configuration backup metadata {name} ({o['backup-type']}) recorded.")
    sh.write("[SIM] 모의 백업 메타데이터만 기록했습니다. 실제 구성 백업 파일은 생성되지 않았습니다.")


@command("system configuration backup delete", mutating=True, kind="approx",
         help="Delete a configuration backup metadata entry (simulated)", options=[
    Opt("node", "Node", "<nodename>", required=True), Opt("backup", "Backup Name", "<text>", required=True)])
def backup_delete(sh, o):
    st = sh.state
    b = next((b for b in st.data["backups"] if b["name"] == o["backup"] and b["node"] == st.valid_node(o["node"])), None)
    if b is None:
        raise CliError(f'command failed: Backup "{o["backup"]}" not found on {o["node"]}.')
    if not sh.confirm(f'Warning: backup metadata {b["name"]} will be deleted.'):
        return
    st.data["backups"].remove(b)
    st.add_event(b["node"], "NOTICE", "sim.backup.deleted", f'Backup metadata {b["name"]} deleted.')


def _audit_rows(st):
    now = datetime.now()
    cl = sorted([b for b in st.data["backups"] if b["type"] == "cluster"], key=lambda b: b["created"])
    rows = []
    if not cl:
        rows.append(["cluster 백업", "FAIL", "클러스터 백업 없음"])
    else:
        hours = (now - parse_iso(cl[-1]["created"])).total_seconds() / 3600
        rows.append(["최근 cluster 백업 경과", "PASS" if hours <= 24 else ("WARN" if hours <= 72 else "FAIL"),
                     f'{hours:.0f}시간 전 ({cl[-1]["name"]}) 기준: 24h 이내 PASS / 72h 이내 WARN'])
    for n in st.nodes:
        nb = [b for b in st.data["backups"] if b["type"] == "node" and b["node"] == n]
        if not nb:
            rows.append([f"{n} node 백업", "WARN", "노드 구성 백업 없음"])
        else:
            h = (now - parse_iso(max(b["created"] for b in nb))).total_seconds() / 3600
            rows.append([f"{n} node 백업", "PASS" if h <= 72 else "WARN", f"{h:.0f}시간 전"])
    bad = [b["name"] for b in st.data["backups"] if b["integrity"] != "ok"]
    rows.append(["무결성(모의 검사)", "FAIL" if bad else "PASS", ", ".join(bad) if bad else "이상 없음"])
    return rows


@command("sim backup audit", kind="sim", help="Detect missing/stale backups and integrity problems (learning model)")
def sim_backup_audit(sh, o):
    header, lines = render_table([("Check", "<"), ("Result", "<"), ("Detail", "<")], _audit_rows(sh.state))
    sh.emit(lines, header=header)
    sh.write("[SIM] 기준 시간(24h/72h)은 학습용 모델입니다. 운영 기준은 조직 정책/NetApp 권고를 따르세요.")


def _find_backup(st, name):
    b = next((b for b in st.data["backups"] if b["name"] == name), None)
    if b is None:
        raise CliError(f'command failed: Backup "{name}" not found. Use "system configuration backup show".')
    return b


@command("sim backup verify", kind="sim", help="Mock integrity check of a backup entry (metadata checksum only)",
         options=[Opt("name", "Backup name", "<text>", required=True)], positional="name")
def sim_backup_verify(sh, o):
    b = _find_backup(sh.state, o["name"])
    ok = b["integrity"] == "ok"
    crc = f"{zlib.crc32(b['name'].encode()) & 0xffffffff:08x}"
    sh.write(f'[SIM] 모의 무결성 검사 {b["name"]}: ' + ("PASS" if ok else "FAIL (checksum-mismatch)") + f" (dummy crc {crc})")
    sh.state.add_event(b["node"], "INFORMATIONAL" if ok else "ERROR", "sim.backup.verify",
                       f'Backup {b["name"]} integrity {"ok" if ok else "FAILED"} (mock check).')
    sh.state.save()


@command("sim backup restore-checklist", kind="sim", help="Pre-restore checklist for a backup (nothing is restored)",
         options=[Opt("name", "Backup name", "<text>", required=True)], positional="name")
def sim_restore_checklist(sh, o):
    st = sh.state
    b = _find_backup(st, o["name"])
    d = st.data
    ha = d["cluster"]["ha_configured"] and all(d["failover"][n]["possible"] is True for n in st.nodes)
    checks = [("백업 무결성", b["integrity"] == "ok", b["integrity"]),
              ("백업 버전 = 현재 ONTAP 버전", b["version"] == d["upgrade"]["current"], f'backup {b["version"]} / current {d["upgrade"]["current"]}'),
              ("대상 노드가 클러스터에 존재", b["node"] in st.nodes, b["node"]),
              ("HA 정상 (복구 작업 전제)", ha, "storage failover show"),
              ("승인된 변경 기록", bool(d["change"]), d["change"]["ticket"] if d["change"] else "없음 (sim change approve)"),
              ("복원 절차서 확인(수동)", None, "NetApp 공식 복구 절차서 확인 필요 -- 시뮬레이터가 판정할 수 없음")]
    header, lines = render_table([("Pre-restore check", "<"), ("Result", "<"), ("Detail", "<")],
                                 [[c[0], "MANUAL" if c[1] is None else ("PASS" if c[1] else "FAIL"), c[2]] for c in checks])
    sh.emit(lines, header=header)
    sh.write("[SIM] 구성 복원은 모의 상태에서도 수행하지 않습니다(체크리스트 전용). 실제 복원은 공식 절차서와 지원센터 지침을 따르세요.")
