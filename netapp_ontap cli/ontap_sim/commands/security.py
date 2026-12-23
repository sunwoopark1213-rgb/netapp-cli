"""D. 보안 및 계정: 계정/역할 조회·변경, 인증서, 감사 로그, 모의 RBAC, 외부 인증 상태.

비밀번호/토큰/실제 인증서는 저장하지 않습니다. `sim security run-as` 는 비밀번호 없이 '역할만' 전환하는
학습용 기능이며, 기존 로그인(admin/qwer1234) 인증은 변경하지 않습니다.
"""
from __future__ import annotations

import re
import zlib
from datetime import datetime, timedelta

from ..core import CliError, Opt, ago, command, entries_msg, glob_match, parse_iso, render_table
from ..health import cert_days_left
from .nas import ad_ok

ROLE_NAMES = ("admin", "readonly", "backup-ops", "netops")


# ------------------------------------------------------------------ security login
@command("security login show", help="Show user login methods", options=[
    Opt("user-or-group-name", "User Name", "<text>"), Opt("application", "Application", "<text>"),
    Opt("authentication-method", "Authentication Method", "<text>"), Opt("role", "Role Name", "<text>"),
    Opt("locked", "Account Lock Status", "<true|false>", choices=("true", "false"))], positional="user-or-group-name")
def login_show(sh, o):
    rows = []
    for u in sh.state.data["security"]["users"]:
        if not glob_match(u["name"], o.get("user-or-group-name", "*")) or not glob_match(u["role"], o.get("role", "*")):
            continue
        if "application" in o and o["application"] not in u["app"]:
            continue
        if "authentication-method" in o and not glob_match(u["method"], o["authentication-method"]):
            continue
        if "locked" in o and str(u["locked"]).lower() != o["locked"]:
            continue
        rows.append([u["name"], u["app"], u["method"], u["role"], str(u["locked"]).lower()])
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Name", "<"), ("Application", "<"), ("Method", "<"), ("Role Name", "<"), ("Locked", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("security login role show", kind="approx", help="Show roles and their command access", options=[
    Opt("role", "Role Name", "<text>")], positional="role")
def role_show(sh, o):
    rows = []
    for r in sh.state.data["security"]["roles"]:
        if not glob_match(r["name"], o.get("role", "*")):
            continue
        rows.append([r["name"], "DEFAULT", r["default"]])
        rows += [[r["name"], x["path"], x["access"]] for x in r["rules"]]
    header, lines = render_table([("Role Name", "<"), ("Command / Directory", "<"), ("Access Level", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))
    sh.write("[SIM] 역할 규칙은 학습용 모델입니다. 실제 ONTAP 역할은 `security login role` 명령군과 버전 문서를 확인하세요.")


@command("security login modify", mutating=True, kind="approx", help="Modify a login method (role)", options=[
    Opt("user-or-group-name", "User Name", "<text>", required=True),
    Opt("application", "Application", "<text>"), Opt("authentication-method", "Authentication Method", "<text>"),
    Opt("role", "Role Name", "<text>", required=True)], positional="user-or-group-name")
def login_modify(sh, o):
    st = sh.state
    u = next((x for x in st.data["security"]["users"] if x["name"].lower() == o["user-or-group-name"].lower()), None)
    if u is None:
        raise CliError(f'command failed: User "{o["user-or-group-name"]}" not found.')
    if o["role"] not in {r["name"] for r in st.data["security"]["roles"]}:
        raise CliError(f'command failed: Role "{o["role"]}" does not exist.')
    if u["name"] == "admin" and o["role"] != "admin":
        raise CliError("command failed: the built-in admin account must keep the admin role (simulator guard).")
    if o["role"] == "admin" and not sh.confirm(f'Warning: granting the admin role to {u["name"]} gives full cluster access.'):
        return
    old, u["role"] = u["role"], o["role"]
    st.add_event(st.nodes[0], "NOTICE", "sim.security.role.changed", f'Role of {u["name"]} changed {old} -> {o["role"]}.')


@command("security login unlock", mutating=True, kind="approx", help="Unlock a locked user account", options=[
    Opt("username", "User Name", "<text>", required=True)], positional="username")
def login_unlock(sh, o):
    st = sh.state
    u = next((x for x in st.data["security"]["users"] if x["name"].lower() == o["username"].lower()), None)
    if u is None:
        raise CliError(f'command failed: User "{o["username"]}" not found.')
    if not u["locked"]:
        raise CliError(f'command failed: User "{u["name"]}" is not locked.')
    u["locked"] = False
    st.add_event(st.nodes[0], "NOTICE", "sim.security.account.unlocked", f'Account {u["name"]} unlocked by administrator.')


# ------------------------------------------------------------------ certificates
@command("security certificate show", help="Display installed certificates", options=[
    Opt("vserver", "Vserver", "<vserver name>"), Opt("common-name", "Certificate Common Name", "<text>"),
    Opt("serial", "Serial Number of Certificate", "<text>"), Opt("type", "Type of Certificate", "<text>"),
    Opt("ca", "Certificate Authority", "<text>")])
def cert_show(sh, o):
    rows = []
    for c in sh.state.data["security"]["certs"]:
        if not (glob_match(c["vserver"], o.get("vserver", "*")) and glob_match(c["cn"], o.get("common-name", "*"))
                and glob_match(c["serial"], o.get("serial", "*")) and glob_match(c["type"], o.get("type", "*"))
                and glob_match(c["ca"], o.get("ca", "*"))):
            continue
        left = cert_days_left(c)
        state = "EXPIRED" if left < 0 else f"{left}d left"
        rows.append([c["vserver"], c["cn"], c["type"], c["serial"], c["expires"], state, "yes" if c["active"] else "no"])
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Vserver", "<"), ("Common Name", "<"), ("Type", "<"), ("Serial", "<"),
                                  ("Expiration", "<"), ("Status (sim)", "<"), ("Active (sim)", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("security certificate create", mutating=True, kind="approx",
         help="Create a self-signed certificate record (no real crypto)", options=[
    Opt("vserver", "Vserver", "<vserver name>", required=True), Opt("common-name", "Common Name", "<text>", required=True),
    Opt("type", "Type", "<server|client-ca>", choices=("server", "client-ca")),
    Opt("expire-days", "Expiration (days)", "<integer>")])
def cert_create(sh, o):
    st = sh.state
    days = int(o["expire-days"]) if str(o.get("expire-days", "")).isdigit() else 365
    now = datetime.now()
    serial = f"{zlib.crc32((o['common-name'] + now.isoformat()).encode()) & 0xffffffff:08X}"
    st.data["security"]["certs"].append({
        "vserver": o["vserver"], "cn": o["common-name"], "type": o.get("type", "server"), "serial": serial,
        "expires": (now + timedelta(days=days)).strftime("%Y-%m-%d"), "active": False, "ca": o["common-name"]})
    st.add_event(st.nodes[0], "NOTICE", "sim.security.cert.created",
                 f'Certificate {o["common-name"]} (serial {serial}) created, not active. [no real certificate generated]')
    sh.write(f'[SIM] 인증서 레코드 생성: serial {serial} (실제 인증서/키는 생성되지 않았습니다. `security ssl modify` 로 활성화)')


@command("security ssl modify", mutating=True, kind="approx", help="Activate a certificate for SSL (simulated)", options=[
    Opt("vserver", "Vserver", "<vserver name>", required=True), Opt("common-name", "Common Name", "<text>", required=True),
    Opt("serial", "Serial Number", "<text>", required=True)])
def ssl_modify(sh, o):
    st = sh.state
    certs = st.data["security"]["certs"]
    target = next((c for c in certs if c["vserver"] == o["vserver"] and c["cn"] == o["common-name"] and c["serial"] == o["serial"]), None)
    if target is None:
        raise CliError("command failed: certificate not found (check vserver / common-name / serial).")
    if cert_days_left(target) < 0:
        raise CliError("command failed: the selected certificate is already expired.")
    for c in certs:
        if c["vserver"] == target["vserver"] and c["cn"] == target["cn"] and c["type"] == target["type"]:
            c["active"] = False
    target["active"] = True
    st.add_event(st.nodes[0], "NOTICE", "sim.security.ssl.certificate.changed",
                 f'Active certificate for {o["vserver"]} set to {o["common-name"]} (serial {o["serial"]}).')
    st.sync_health()


@command("security certificate delete", mutating=True, kind="approx", help="Delete a certificate record", options=[
    Opt("vserver", "Vserver", "<vserver name>", required=True), Opt("common-name", "Common Name", "<text>", required=True),
    Opt("serial", "Serial Number", "<text>", required=True)])
def cert_delete(sh, o):
    st = sh.state
    certs = st.data["security"]["certs"]
    c = next((c for c in certs if c["vserver"] == o["vserver"] and c["cn"] == o["common-name"] and c["serial"] == o["serial"]), None)
    if c is None:
        raise CliError("command failed: certificate not found.")
    if c["active"] and not sh.confirm("Warning: this certificate is ACTIVE; deleting it may break TLS clients."):
        return
    certs.remove(c)
    st.add_event(st.nodes[0], "NOTICE", "sim.security.cert.deleted", f'Certificate {c["cn"]} (serial {c["serial"]}) deleted.')
    st.sync_health()


# ------------------------------------------------------------------ sim security
@command("sim security run-as", kind="sim",
         help="Switch the session to another simulated account/role (no password; training only)",
         options=[Opt("user", "Simulated user", "<text>", required=True)], positional="user")
def sim_runas(sh, o):
    st = sh.state
    u = next((x for x in st.data["security"]["users"] if x["name"].lower() == o["user"].lower()), None)
    if u is None:
        raise CliError(f'command failed: User "{o["user"]}" not found. Use "security login show".')
    if u["locked"]:
        raise CliError(f'command failed: Account "{u["name"]}" is locked.')
    if u["method"] == "domain" and not ad_ok(st):
        st.add_event(st.nodes[0], "ERROR", "sim.security.ext-auth.failed",
                     f'Domain authentication for {u["name"]} failed: domain controller unreachable.')
        raise CliError(f'command failed: Domain authentication failed for "{u["name"]}" (external auth unreachable). '
                       'See "sim security ext-auth show".')
    old = sh.user
    sh.user, sh.role = u["name"], u["role"]
    st.add_event(st.nodes[0], "INFORMATIONAL", "sim.security.session.switch",
                 f'Session switched from {old} to {u["name"]} (role {u["role"]}) [simulated, no password].')
    sh.write(f'[SIM] 세션 사용자가 {u["name"]} (role: {u["role"]}) 로 전환되었습니다. 돌아가려면: sim security run-as admin')


@command("sim security audit show", kind="sim", help="Show the simulated management audit log", options=[
    Opt("user", "User", "<text>"), Opt("result", "Result", "<success|error|denied>", choices=("success", "error", "denied")),
    Opt("command", "Command text filter (wildcards)", "<text>"), Opt("last", "Show last N entries", "<integer>")])
def sim_audit(sh, o):
    rows = [a for a in sh.state.data["audit"]
            if glob_match(a["user"], o.get("user", "*")) and glob_match(a["command"], o.get("command", "*"))
            and ("result" not in o or a["result"] == o["result"])]
    rows = rows[-int(o["last"]):] if str(o.get("last", "")).isdigit() else rows[-30:]
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Time", "<"), ("User", "<"), ("Role", "<"), ("App", "<"), ("Result", "<"), ("Command", "<")],
                                 [[a["time"], a["user"], a["role"], a["app"], a["result"], a["command"]] for a in rows])
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))
    sh.write("[SIM] 실제 ONTAP 의 관리 감사 로그 조회 방식은 버전/설정에 따라 다르며 이 명령은 학습용 모델입니다.")


@command("sim security failed-logins", kind="sim", help="Summarize failed login events by user and client")
def sim_failed(sh, o):
    pat = re.compile(r"username: (?P<u>[^,]+), application: (?P<a>\w+)(?:, client: (?P<c>[\d.]+))?")
    agg = {}
    for e in sh.state.data["events"]:
        if e["name"] == "security.invalid.login":
            m = pat.search(e["message"])
            if m:
                k = (m["u"], m["a"], m["c"] or "console")
                n, last = agg.get(k, (0, ""))
                agg[k] = (n + 1, max(last, e["time"]))
    if not agg:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("User", "<"), ("Application", "<"), ("Client", "<"), ("Failures", ">"), ("Last", "<")],
                                 [[k[0], k[1], k[2], v[0], v[1]] for k, v in sorted(agg.items(), key=lambda kv: -kv[1][0])])
    sh.emit(lines, header=header)


@command("sim security ext-auth show", kind="sim", help="Show external authentication (AD/domain) status (simulated)")
def sim_extauth(sh, o):
    st = sh.state
    ok = ad_ok(st)
    cfg = st.data["nas"]["svms"]["NAS"]
    affected = [u["name"] for u in st.data["security"]["users"] if u["method"] == "domain"]
    header, lines = render_table(
        [("Provider", "<"), ("Target", "<"), ("Status", "<"), ("DNS servers", "<"), ("Affected accounts", "<")],
        [["AD domain authentication", cfg["cifs"]["domain"], "connected" if ok else "UNREACHABLE",
          ",".join(cfg["dns"]["servers"]), ", ".join(affected)]])
    sh.emit(lines, header=header)
    if not ok:
        sh.write("[SIM] 원인 후보: DNS 서버 설정 오류 / DC 응답 없음. 진단: `vserver services name-service dns show`, "
                 "`vserver cifs domain discovered-servers show`")
