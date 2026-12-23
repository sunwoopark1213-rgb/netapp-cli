"""B. NAS 서비스: CIFS/SMB, NFS Export Policy, DNS/AD 상태, 모의 접속 테스트.

실제 AD/DNS/SMB/NFS 클라이언트와 연결하지 않습니다. 사용자/그룹/클라이언트는 학습용 가상 데이터이며,
접속 결과는 SVM, LIF, 볼륨, 라이선스, 정책 상태로부터 판정합니다.
"""
from __future__ import annotations

import ipaddress
from datetime import datetime

from ..core import CliError, Opt, command, entries_msg, glob_match, render_table

PERM_RANK = {"No_access": 0, "Read": 1, "Change": 2, "Full_Control": 3}
SVM = Opt("vserver", "Vserver", "<vserver name>")


def ad_ok(st, svm="NAS"):
    """DNS 서버 중 하나라도 도메인 컨트롤러 목록에 있고 도메인이 일치하면 AD 연결 가능."""
    n = st.data["nas"]
    cfg = n["svms"].get(svm)
    if not cfg:
        return False
    return (bool(set(cfg["dns"]["servers"]) & set(n["dc_servers"]))
            and cfg["cifs"]["domain"] in cfg["dns"]["domains"])


def _lic(st, pkg):
    for l in st.data["licenses"]:
        if l["package"] == pkg:
            return not (l["expiration"] and l["expiration"] < datetime.now().strftime("%Y-%m-%d"))
    return False


def _svm(sh, o):
    name = o.get("vserver", "NAS")
    if name not in sh.state.data["nas"]["svms"]:
        raise CliError(f'command failed: Vserver "{name}" does not have NAS services configured in this simulator.')
    return name


# ------------------------------------------------------------------ CIFS
@command("vserver cifs show", kind="approx", help="Display CIFS servers", options=[SVM])
def cifs_show(sh, o):
    rows = []
    for svm, cfg in sh.state.data["nas"]["svms"].items():
        c = cfg["cifs"]
        rows.append([svm, c["server"], c["domain"], c["admin"], "connected" if ad_ok(sh.state, svm) else "UNREACHABLE"])
    header, lines = render_table([("Vserver", "<"), ("Server Name", "<"), ("Domain", "<"), ("Admin", "<"), ("AD Status (sim)", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("vserver cifs share show", kind="approx", help="Display SMB shares", options=[
    SVM, Opt("share-name", "Share Name", "<share>")], positional="share-name")
def share_show(sh, o):
    shares = [s for s in sh.state.data["nas"]["shares"] if glob_match(s["name"], o.get("share-name", "*"))
              and glob_match(s["svm"], o.get("vserver", "*"))]
    if not shares:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Vserver", "<"), ("Share", "<"), ("Path", "<"), ("Volume", "<")],
                                 [[s["svm"], s["name"], s["path"], s["volume"]] for s in shares])
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("vserver cifs share access-control show", kind="approx", help="Display SMB share ACLs", options=[
    SVM, Opt("share", "Share Name", "<share>")], positional="share")
def acl_show(sh, o):
    rows = []
    for s in sh.state.data["nas"]["shares"]:
        if glob_match(s["name"], o.get("share", "*")) and glob_match(s["svm"], o.get("vserver", "*")):
            rows += [[s["svm"], s["name"], a["who"], a["perm"]] for a in s["acl"]]
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Vserver", "<"), ("Share", "<"), ("User/Group", "<"), ("Permission", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


def _share(sh, o):
    for s in sh.state.data["nas"]["shares"]:
        if s["name"].lower() == o["share"].lower() and s["svm"] == o.get("vserver", "NAS"):
            return s
    raise CliError(f'command failed: Share "{o["share"]}" not found.')


@command("vserver cifs share access-control create", mutating=True, kind="approx",
         help="Add or change an SMB share ACL entry", options=[
    Opt("vserver", "Vserver", "<vserver name>", required=True), Opt("share", "Share Name", "<share>", required=True),
    Opt("user-or-group", "User or Group", "<text>", required=True),
    Opt("permission", "Permission", "<Full_Control|Change|Read|No_access>", choices=tuple(PERM_RANK), required=True)])
def acl_create(sh, o):
    s = _share(sh, o)
    who = o["user-or-group"]
    entry = next((a for a in s["acl"] if a["who"].lower() == who.lower()), None)
    if entry:
        entry["perm"] = o["permission"]
    else:
        s["acl"].append({"who": who, "perm": o["permission"]})
    sh.state.add_event(sh.state.nodes[0], "NOTICE", "sim.nas.share.acl.modified",
                       f'Share {s["svm"]}:{s["name"]} ACL entry {who} set to {o["permission"]}.')


@command("vserver cifs share access-control delete", mutating=True, kind="approx",
         help="Delete an SMB share ACL entry", options=[
    Opt("vserver", "Vserver", "<vserver name>", required=True), Opt("share", "Share Name", "<share>", required=True),
    Opt("user-or-group", "User or Group", "<text>", required=True)])
def acl_delete(sh, o):
    s = _share(sh, o)
    before = len(s["acl"])
    s["acl"] = [a for a in s["acl"] if a["who"].lower() != o["user-or-group"].lower()]
    if len(s["acl"]) == before:
        raise CliError(f'command failed: ACL entry "{o["user-or-group"]}" not found on share {o["share"]}.')
    sh.state.add_event(sh.state.nodes[0], "NOTICE", "sim.nas.share.acl.modified",
                       f'Share {s["svm"]}:{s["name"]} ACL entry {o["user-or-group"]} removed.')


# ------------------------------------------------------------------ DNS / AD
@command("vserver services name-service dns show", kind="approx", help="Display DNS configuration", options=[SVM])
def dns_show(sh, o):
    rows = [[svm, ",".join(c["dns"]["domains"]), ",".join(c["dns"]["servers"])]
            for svm, c in sh.state.data["nas"]["svms"].items() if glob_match(svm, o.get("vserver", "*"))]
    header, lines = render_table([("Vserver", "<"), ("Domains", "<"), ("Name Servers", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("vserver services name-service dns modify", mutating=True, kind="approx",
         help="Modify DNS configuration", options=[
    Opt("vserver", "Vserver", "<vserver name>", required=True), Opt("domains", "Domains", "<text>"),
    Opt("name-servers", "Name Servers (comma separated)", "<IP Address>")])
def dns_modify(sh, o):
    st = sh.state
    svm = _svm(sh, o)
    cfg = st.data["nas"]["svms"][svm]["dns"]
    if "domains" not in o and "name-servers" not in o:
        raise CliError("missing parameter(s): -domains or -name-servers")
    if "name-servers" in o:
        servers = [x.strip() for x in o["name-servers"].split(",") if x.strip()]
        for x in servers:
            try:
                ipaddress.ip_address(x)
            except ValueError:
                raise CliError(f'invalid value "{x}" for -name-servers: not a valid IP address')
        cfg["servers"] = servers
    if "domains" in o:
        cfg["domains"] = [x.strip() for x in o["domains"].split(",") if x.strip()]
    ok = ad_ok(st, svm)
    st.add_event(st.nodes[0], "NOTICE" if ok else "ERROR",
                 "sim.nas.dns.modified" if ok else "sim.nas.ad.unreachable",
                 f"Vserver {svm}: DNS set to servers={','.join(cfg['servers'])} domains={','.join(cfg['domains'])}; "
                 f"domain controller {'reachable' if ok else 'NOT reachable'}.")


@command("vserver cifs domain discovered-servers show", kind="approx",
         help="Display discovered domain controllers", options=[SVM])
def dc_show(sh, o):
    st = sh.state
    rows = []
    for svm, c in st.data["nas"]["svms"].items():
        for ip in c["dns"]["servers"]:
            up = ip in st.data["nas"]["dc_servers"]
            rows.append([svm, c["cifs"]["domain"], ip, "OK" if up else "unreachable (no response)"])
    header, lines = render_table([("Vserver", "<"), ("Domain", "<"), ("DC/DNS Address", "<"), ("Status", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


# ------------------------------------------------------------------ NFS / export policy
@command("vserver nfs show", kind="approx", help="Display NFS servers", options=[SVM])
def nfs_show(sh, o):
    rows = [[svm, "enabled" if c["nfs"]["enabled"] else "disabled", ",".join(c["nfs"]["versions"])]
            for svm, c in sh.state.data["nas"]["svms"].items()]
    header, lines = render_table([("Vserver", "<"), ("NFS", "<"), ("Versions", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("vserver export-policy show", kind="approx", help="Display export policies", options=[SVM])
def policy_show(sh, o):
    st = sh.state
    rows = []
    for p in st.data["nas"]["export_policies"]:
        used = [v["name"] for v in st.data["volumes"] if v["vserver"] == p["svm"] and v.get("export_policy") == p["name"]]
        rows.append([p["svm"], p["name"], len(p["rules"]), ",".join(used) or "-"])
    header, lines = render_table([("Vserver", "<"), ("Policy", "<"), ("Rules", ">"), ("Used by volumes", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("vserver export-policy rule show", kind="approx", help="Display export policy rules", options=[
    SVM, Opt("policyname", "Policy Name", "<text>")], positional="policyname")
def rule_show(sh, o):
    rows = []
    for p in sh.state.data["nas"]["export_policies"]:
        if glob_match(p["name"], o.get("policyname", "*")):
            rows += [[p["svm"], p["name"], r["idx"], r["clientmatch"], r["ro"], r["rw"], r["superuser"]] for r in p["rules"]]
    if not rows:
        sh.write("There are no entries matching your query.")
        return
    header, lines = render_table([("Vserver", "<"), ("Policy", "<"), ("Index", ">"), ("Client Match", "<"),
                                  ("RO Rule", "<"), ("RW Rule", "<"), ("Superuser", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("vserver export-policy rule modify", mutating=True, kind="approx", help="Modify an export policy rule",
         options=[Opt("vserver", "Vserver", "<vserver name>", required=True),
                  Opt("policyname", "Policy Name", "<text>", required=True),
                  Opt("ruleindex", "Rule Index", "<integer>", required=True),
                  Opt("clientmatch", "Client Match", "<text>"), Opt("rorule", "RO Rule", "<sys|never|any>"),
                  Opt("rwrule", "RW Rule", "<sys|never|any>"), Opt("superuser", "Superuser", "<none|sys|any>")])
def rule_modify(sh, o):
    pol = next((p for p in sh.state.data["nas"]["export_policies"]
                if p["svm"] == o["vserver"] and p["name"] == o["policyname"]), None)
    if pol is None:
        raise CliError(f'command failed: Export policy "{o["policyname"]}" not found.')
    rule = next((r for r in pol["rules"] if str(r["idx"]) == o["ruleindex"]), None)
    if rule is None:
        raise CliError(f'command failed: Rule index {o["ruleindex"]} not found in policy {o["policyname"]}.')
    if "clientmatch" in o:
        for part in o["clientmatch"].split(","):
            try:
                ipaddress.ip_network(part.strip(), strict=False)
            except ValueError:
                raise CliError(f'invalid value "{part}" for -clientmatch (simulator accepts IP or CIDR only)')
        rule["clientmatch"] = o["clientmatch"]
    for opt, key in (("rorule", "ro"), ("rwrule", "rw"), ("superuser", "superuser")):
        if opt in o:
            rule[key] = o[opt]
    sh.state.add_event(sh.state.nodes[0], "NOTICE", "sim.nas.export.rule.modified",
                       f'Export policy {o["vserver"]}:{o["policyname"]} rule {o["ruleindex"]} modified: '
                       f'clientmatch={rule["clientmatch"]} ro={rule["ro"]} rw={rule["rw"]}.')


# ------------------------------------------------------------------ 접근 판정
def _lif_for(st, svm, server_ip):
    """server_ip 가 없으면 정상(up/up) LIF 를 우선 사용, 없으면 첫 번째 LIF."""
    cands = [l for l in st.data["lifs"]
             if l["vserver"] == svm and (not server_ip or l["address"].split("/")[0] == server_ip)]
    for l in cands:
        port = st.port(l["current_node"], l["current_port"])
        if l.get("admin", "up") == "up" and not (port and port["link"] == "down"):
            return l
    return cands[0] if cands else None


def _match_rule(policy, client):
    ip = ipaddress.ip_address(client)
    for r in sorted(policy["rules"], key=lambda r: r["idx"]):
        for part in r["clientmatch"].split(","):
            if ip in ipaddress.ip_network(part.strip(), strict=False):
                return r
    return None


def evaluate(st, protocol, client_ip, user=None, share=None, volume=None, server_ip=None, write=False):
    """학습용 접근 판정. [(항목, 통과여부, 상세)] 와 최종 결과를 돌려줌."""
    out = []
    ok = True

    def check(label, passed, detail):
        nonlocal ok
        out.append((label, passed, detail))
        ok = ok and passed
        return passed

    svm = "NAS"
    vs = next((v for v in st.data["vservers"] if v["name"] == svm), None)
    if not check("SVM 상태", bool(vs and vs["oper"] == "running"), f"Vserver {svm} {vs['oper'] if vs else 'not found'}"):
        return out, False
    lif = _lif_for(st, svm, server_ip)
    if lif is None:
        check("데이터 LIF", False, f"서버 주소 {server_ip or '(자동)'} 에 해당하는 {svm} LIF 가 없음")
        return out, False
    port = st.port(lif["current_node"], lif["current_port"])
    oper = "down" if port and port["link"] == "down" else "up"
    check("데이터 LIF", lif.get("admin", "up") == "up" and oper == "up",
          f'{lif["lif"]} {lif["address"]} on {lif["current_node"]}:{lif["current_port"]} admin={lif.get("admin", "up")} oper={oper}')
    if protocol == "smb":
        if not check("CIFS 라이선스", _lic(st, "CIFS"), "CIFS license valid" if _lic(st, "CIFS") else "CIFS license missing/expired"):
            return out, False
        cfg = st.data["nas"]["svms"][svm]["cifs"]
        check("CIFS 서버", cfg["admin"] == "up", f'{cfg["server"]} admin={cfg["admin"]}')
        adok = ad_ok(st, svm)
        check("AD 도메인 연결", adok, f'domain {cfg["domain"]} ' + ("DC reachable" if adok else "DC unreachable (DNS/AD 설정 확인)"))
        sh_ = next((s for s in st.data["nas"]["shares"] if share and s["name"].lower() == share.lower()), None)
        if not check("SMB 공유", sh_ is not None, f"share {share} " + ("found" if sh_ else "not found")):
            return out, False
        vol = next((v for v in st.data["volumes"] if v["vserver"] == svm and v["name"] == sh_["volume"]), None)
        check("볼륨 상태", bool(vol and vol["state"] == "online"), f'volume {sh_["volume"]} {vol["state"] if vol else "missing"}')
        u = next((x for x in st.data["nas"]["users"] if user and x["name"].lower() == user.lower()), None)
        if not check("사용자(가상)", u is not None, f"user {user} " + ("found" if u else "not in simulated directory")):
            return out, False
        perm = max([a["perm"] for a in sh_["acl"] if a["who"] in u["groups"]] or ["No_access"], key=lambda p: PERM_RANK[p])
        need = "Change" if write else "Read"
        check("공유 ACL", PERM_RANK[perm] >= PERM_RANK[need],
              f'effective={perm}, required={need} (groups: {", ".join(u["groups"]) or "none"})')
    else:
        if not check("NFS 라이선스", _lic(st, "NFS"), "NFS license valid" if _lic(st, "NFS") else "NFS license missing/expired"):
            return out, False
        check("NFS 서버", st.data["nas"]["svms"][svm]["nfs"]["enabled"], "NFS enabled")
        vol = next((v for v in st.data["volumes"] if v["vserver"] == svm and volume and v["name"].lower() == volume.lower()), None)
        if not check("볼륨", bool(vol and vol["state"] == "online"), f"volume {volume} " + ("online" if vol else "not found")):
            return out, False
        pol = next((p for p in st.data["nas"]["export_policies"] if p["svm"] == svm and p["name"] == vol.get("export_policy")), None)
        if not check("Export Policy", pol is not None and bool(pol["rules"]),
                     f'policy {vol.get("export_policy")} rules={len(pol["rules"]) if pol else 0}' + ("" if pol and pol["rules"] else " (규칙 없음: 기본 거부)")):
            return out, False
        rule = _match_rule(pol, client_ip)
        if not check("Export 규칙 매칭", rule is not None, f"client {client_ip} " + (f'matches rule {rule["idx"]} ({rule["clientmatch"]})' if rule else "matches no rule")):
            return out, False
        mode = rule["rw"] if write else rule["ro"]
        check("접근 권한", mode != "never", f'{"rw" if write else "ro"} rule = {mode}')
    return out, ok


@command("vserver export-policy check-access", help="Check client access to an export path (simulated judgement)",
         options=[Opt("vserver", "Vserver", "<vserver name>", required=True),
                  Opt("client-ip", "Client IP Address", "<IP Address>", required=True),
                  Opt("volume", "Volume Name", "<volume name>", required=True),
                  Opt("authentication-method", "Authentication Method", "<sys|krb5|krb5i|ntlm>",
                      choices=("sys", "krb5", "krb5i", "ntlm")),
                  Opt("protocol", "Protocol", "<nfs3|nfs4|cifs>", choices=("nfs3", "nfs4", "cifs")),
                  Opt("access-type", "Access Type", "<read|read-write>", choices=("read", "read-write"))])
def check_access(sh, o):
    st = sh.state
    try:
        ipaddress.ip_address(o["client-ip"])
    except ValueError:
        raise CliError(f'invalid value "{o["client-ip"]}" for -client-ip')
    vol = next((v for v in st.data["volumes"] if v["vserver"] == o["vserver"] and v["name"] == o["volume"]), None)
    if vol is None:
        raise CliError(f'command failed: Volume "{o["vserver"]}:{o["volume"]}" not found.')
    pol = next((p for p in st.data["nas"]["export_policies"] if p["svm"] == o["vserver"] and p["name"] == vol.get("export_policy")), None)
    rule = _match_rule(pol, o["client-ip"]) if pol else None
    want_rw = o.get("access-type", "read") == "read-write"
    access = "denied"
    if rule:
        access = ("read-write" if rule["rw"] != "never" else "read") if want_rw else ("read" if rule["ro"] != "never" else "denied")
    header, lines = render_table([("Path", "<"), ("Policy", "<"), ("Rule Index", ">"), ("Access", "<")],
                                 [[vol["mount"] if vol["mount"] != "---" else f'/{vol["name"]}', vol.get("export_policy", "-"),
                                   rule["idx"] if rule else "-", access]])
    sh.emit(lines, header=header)
    sh.write("[SIM] 출력 형식은 근사치이며 export policy 규칙만으로 판정합니다. 종합 판정은 `sim nas test-access` 를 사용하세요.")


@command("sim nas test-access", kind="sim", help="Simulated client access test using SVM/LIF/volume/policy state",
         options=[Opt("protocol", "Protocol", "<smb|nfs>", choices=("smb", "nfs"), required=True),
                  Opt("client-ip", "Client IP (virtual client)", "<IP Address>", required=True),
                  Opt("user", "Virtual user (SMB)", "<text>"), Opt("share", "SMB share name", "<share>"),
                  Opt("volume", "NFS volume name", "<volume>"), Opt("server-ip", "Server data LIF address", "<IP Address>"),
                  Opt("write", "Test write access", flag=True)])
def sim_test(sh, o):
    st = sh.state
    if o["protocol"] == "smb" and not (o.get("user") and o.get("share")):
        raise CliError("missing parameter(s): -user and -share are required for smb")
    if o["protocol"] == "nfs" and not o.get("volume"):
        raise CliError("missing parameter(s): -volume is required for nfs")
    try:
        ipaddress.ip_address(o["client-ip"])
    except ValueError:
        raise CliError(f'invalid value "{o["client-ip"]}" for -client-ip')
    steps, ok = evaluate(st, o["protocol"], o["client-ip"], o.get("user"), o.get("share"), o.get("volume"),
                         o.get("server-ip"), bool(o.get("write")))
    sh.write("[SIM] 가상 클라이언트 접속 테스트 (실제 SMB/NFS/AD/DNS 연결 없음)")
    for label, passed, detail in steps:
        sh.write(f'  [{"PASS" if passed else "FAIL"}] {label}: {detail}')
    first_fail = next((f"{l}: {d}" for l, p, d in steps if not p), None)
    if ok:
        sh.write(f'RESULT: ACCESS GRANTED ({o["protocol"]}, {"write" if o.get("write") else "read"})')
    else:
        sh.write(f"RESULT: ACCESS DENIED - 첫 실패 지점 = {first_fail}")
        st.add_event(st.nodes[0], "NOTICE", "sim.nas.access.denied",
                     f'{o["protocol"]} access from {o["client-ip"]} denied: {first_fail}')
        st.save()


@command("sim nas users", kind="sim", help="Show the virtual users/groups/clients used by access tests")
def sim_users(sh, o):
    n = sh.state.data["nas"]
    header, lines = render_table([("User (virtual)", "<"), ("Groups", "<")],
                                 [[u["name"], ", ".join(u["groups"]) or "-"] for u in n["users"]])
    sh.emit(lines, header=header)
    sh.write("Clients: " + ", ".join(f'{c["name"]}={c["ip"]}' for c in n["clients"]))
