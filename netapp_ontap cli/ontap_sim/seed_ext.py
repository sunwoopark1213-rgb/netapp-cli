"""신규 영역(A-G)의 더미 데이터. 모두 학습용 가상 값이며 실제 고객/인증 정보가 아닙니다.

기존 FAS8300 2노드 / NAS SVM / 볼륨 / aggr / LIF 와 연결됩니다.
 - IP 는 문서용 예약 대역(192.0.2.0/24, 198.51.100.0/24) 사용
 - 도메인 lab.example.local, 메일 example.invalid 등 실존하지 않는 이름만 사용
 - 비밀번호/토큰/라이선스 실제 키는 어디에도 저장하지 않음 (라이선스는 DUMMY- 코드만 허용)
"""
from __future__ import annotations

from datetime import datetime, timedelta

ISO = "%Y-%m-%d %H:%M:%S"
DOMAIN = "lab.example.local"
DC_IP = "192.0.2.53"            # 정상 도메인 컨트롤러/DNS (더미)
TARGET_VERSION = "9.99.1P1 (DUMMY-TARGET)"


def _t(now, **kw):
    return (now - timedelta(**kw)).strftime(ISO)


# ------------------------------------------------------------------ A. 데이터 보호
def snapmirror(d, now):
    d["vservers"].append({"name": "NAS_DR", "type": "data", "subtype": "default",
                          "admin": "running", "oper": "running", "root": "NAS_DR_root", "aggr": "aggr2"})
    pairs = [("ADMINNAS", 500, 302, "MirrorAllSnapshots", "hourly", 52, 3.2),
             ("CALLWAS", 550, 393, "MirrorAndVault", "daily", 600, 1.1),
             ("APP_BAK1", 1950, 897, "MirrorAllSnapshots", "daily", 780, 6.5)]
    rels = []
    d["volumes"].append(_vol("NAS_DR", "NAS_DR_root", 1, 0, "RW"))
    for name, total, used, policy, sched, lag_min, pending in pairs:
        dst = f"{name}_dst"
        d["volumes"].append(_vol("NAS_DR", dst, total, used, "DP"))
        rels.append({
            "src": f"NAS:{name}", "dst": f"NAS_DR:{dst}", "type": "XDP", "policy": policy,
            "schedule": sched, "state": "Snapmirrored", "status": "Idle", "healthy": True,
            "unhealthy_reason": "-", "last_success": _t(now, minutes=lag_min),
            "pending_gb": pending, "common_snapshot": f"snapmirror.sim-{name.lower()}_{_stamp(now, lag_min)}",
            "last_transfer": {"time": _t(now, minutes=lag_min), "size_gb": round(pending * 0.8, 2),
                              "duration_s": 95, "result": "success", "error": "-"},
        })
    return {
        "relationships": rels,
        "policies": [
            {"name": "MirrorAllSnapshots", "type": "async-mirror", "comment": "Asynchronous SnapMirror policy for mirroring all snapshot copies and the latest active file system.",
             "rules": "sm_created (all source snapshots)"},
            {"name": "MirrorAndVault", "type": "mirror-vault", "comment": "A unified Asynchronous SnapMirror and SnapVault policy for mirroring the latest active file system and daily and weekly snapshot copies.",
             "rules": "sm_created, daily keep 7, weekly keep 52"},
            {"name": "XDPDefault", "type": "vault", "comment": "Vaulting policy with daily and weekly rules.",
             "rules": "daily keep 7, weekly keep 52"},
        ],
    }


def _stamp(now, minutes):
    return (now - timedelta(minutes=minutes)).strftime("%Y-%m-%d_%H%M%S")


def _vol(vserver, name, total, used, vtype):
    return {"vserver": vserver, "name": name, "aggr": "aggr2", "state": "online", "type": vtype,
            "total_gb": total, "used_gb": used, "snap_total_gb": 0, "snap_used_gb": 0,
            "mount": "---", "export_policy": "default", "snap_policy": "none"}


def snapshot_policies():
    return [
        {"name": "default", "enabled": True, "schedules": [["hourly", 6], ["daily", 2], ["weekly", 2]],
         "comment": "Default policy with 6 hourly, 2 daily & 2 weekly schedules."},
        {"name": "default-1weekly", "enabled": True, "schedules": [["hourly", 6], ["daily", 2], ["weekly", 1]],
         "comment": "Default policy with 6 hourly, 2 daily & 1 weekly schedule."},
        {"name": "none", "enabled": True, "schedules": [], "comment": "Policy for no snapshots."},
    ]


def ext_snapshots(d, now):
    """보존 정책 초과(예: hourly 8개/정책 6개) 와 SnapMirror 공통 스냅샷 포함. ext=True 표시."""
    out = []
    for rel in d["snapmirror"]["relationships"]:
        vserver, vol = rel["src"].split(":")
        extra = 8 if vol == "ADMINNAS" else 6
        for i in range(extra):
            t = now - timedelta(hours=extra - i)
            out.append({"vserver": vserver, "volume": vol, "name": f"hourly.{t:%Y-%m-%d_%H}05",
                        "size_gb": 0.0, "created": t.strftime(ISO), "ext": True})
        out.append({"vserver": vserver, "volume": vol, "name": rel["common_snapshot"], "size_gb": 0.0,
                    "created": rel["last_success"], "owner": "snapmirror", "ext": True})
    return out


# ------------------------------------------------------------------ B. NAS
def nas():
    acl = lambda *pairs: [{"who": w, "perm": p} for w, p in pairs]
    shares = []
    for vol in ("ADMINNAS", "CALLWAS", "APP_BAK1"):
        shares.append({"svm": "NAS", "name": vol, "path": f"/{vol}", "volume": vol, "acl": acl(
            ("LAB\\Domain Admins", "Full_Control"), ("LAB\\NAS-Users", "Change"), ("LAB\\NAS-ReadOnly", "Read"))})
    return {
        "svms": {
            "NAS": {"cifs": {"server": "NAS-CIFS", "domain": DOMAIN, "admin": "up"},
                    "nfs": {"enabled": True, "versions": ["nfs3", "nfs4"]},
                    "dns": {"domains": [DOMAIN], "servers": [DC_IP]}},
        },
        "dc_servers": [DC_IP],                       # 도메인 컨트롤러로 응답하는 DNS/DC 주소 (더미 인프라)
        "shares": shares,
        "export_policies": [
            {"svm": "NAS", "name": "default", "rules": []},
            {"svm": "NAS", "name": "lab_nfs", "rules": [
                {"idx": 1, "clientmatch": "192.0.2.0/24", "ro": "sys", "rw": "sys", "superuser": "none", "proto": "nfs"},
                {"idx": 2, "clientmatch": "198.51.100.10", "ro": "sys", "rw": "never", "superuser": "none", "proto": "nfs"}]},
        ],
        "users": [                                    # 가상 사용자/그룹 (실존 계정 아님)
            {"name": "lab_user1", "groups": ["LAB\\NAS-Users"]},
            {"name": "lab_user2", "groups": ["LAB\\NAS-ReadOnly"]},
            {"name": "lab_admin", "groups": ["LAB\\Domain Admins"]},
            {"name": "lab_guest", "groups": []},
        ],
        "clients": [{"ip": "192.0.2.101", "name": "lab-pc1"}, {"ip": "192.0.2.102", "name": "lab-pc2"},
                    {"ip": "198.51.100.77", "name": "outside-host"}],
    }


# ------------------------------------------------------------------ C. 성능 (샘플 데이터)
_DIURNAL = [0.5, 0.45, 0.4, 0.4, 0.45, 0.55, 0.7, 0.85, 1.0, 1.1, 1.05, 1.0,
            0.95, 1.0, 1.05, 1.0, 0.95, 0.9, 0.8, 0.7, 0.65, 0.6, 0.55, 0.5]
# (volume, aggr, demand_iops, read%, io_kb, base_latency_ms, qos)
_PERF = [("ADMINNAS", "aggr1", 1800, 70, 16, 1.4, None), ("CALLWAS", "aggr1", 900, 65, 8, 1.1, None),
         ("CATANAS", "aggr1", 2600, 60, 32, 2.2, None), ("APP_BAK1", "aggr1", 600, 20, 64, 3.0, "pg_backup"),
         ("SYSTEMNAS", "aggr2", 2400, 75, 16, 1.6, None), ("cloud", "aggr2", 3200, 80, 32, 1.8, "pg_cloud"),
         ("cloud1", "aggr2", 400, 60, 16, 1.5, None), ("REC", "aggr2", 700, 30, 64, 2.4, None),
         ("FAXTRANSNAS", "aggr2", 500, 55, 32, 2.0, None)]


def perf(d, now):
    n1, n2 = d["cluster"]["nodes"]
    vols = {}
    for name, aggr, iops, rd, kb, lat, qos in _PERF:
        hist = []
        for h in range(24):
            f = _DIURNAL[(now.hour - 23 + h) % 24]
            i = int(iops * f)
            hist.append({"time": _t(now, hours=23 - h), "iops": i, "mbps": round(i * kb / 1024, 1),
                         "lat_ms": round(lat * (1 + (f - 0.5) * 0.15), 2)})
        vols[name] = {"vserver": "NAS", "aggr": aggr, "node": n1 if aggr == "aggr1" else n2,
                      "demand_iops": iops, "read_pct": rd, "io_kb": kb, "base_lat_ms": lat,
                      "qos": qos, "history": hist}
    return {
        "note": "SAMPLE DATA - 실측값이 아닌 학습용 더미 성능 데이터입니다.",
        "volumes": vols,
        "nodes": {n1: {"cpu_base": 22, "mem_pct": 58}, n2: {"cpu_base": 21, "mem_pct": 61}},
        "aggr_capacity_iops": {"aggr1": 20000, "aggr2": 22000},
        "qos_policies": [
            {"name": "pg_backup", "vserver": "NAS", "max_iops": 2000, "shared": True},
            {"name": "pg_cloud", "vserver": "NAS", "max_iops": 8000, "shared": True}],
        "thresholds": {"lat_warn_ms": 10.0, "cpu_warn": 80, "aggr_util_warn": 85},
        "flagged": [],
    }


# ------------------------------------------------------------------ D. 보안
def security(now):
    rule = lambda p, a: {"path": p, "access": a}
    return {
        "users": [
            {"name": "admin", "app": "console,ssh,http", "method": "password", "role": "admin", "locked": False},
            {"name": "lab_ops", "app": "ssh", "method": "password", "role": "readonly", "locked": False},
            {"name": "lab_backup", "app": "ssh", "method": "password", "role": "backup-ops", "locked": False},
            {"name": "lab_net", "app": "ssh", "method": "password", "role": "netops", "locked": False},
            {"name": "svc_monitor", "app": "http", "method": "password", "role": "readonly", "locked": False},
            {"name": "LAB\\storage-admins", "app": "ssh", "method": "domain", "role": "admin", "locked": False},
        ],
        "roles": [
            {"name": "admin", "default": "all", "rules": []},
            {"name": "readonly", "default": "readonly", "rules": []},
            {"name": "backup-ops", "default": "readonly", "rules": [
                rule("snapmirror", "all"), rule("volume snapshot", "all"), rule("system configuration backup", "all")]},
            {"name": "netops", "default": "readonly", "rules": [rule("network", "all")]},
        ],
        "certs": [
            {"vserver": "FAS8300", "cn": "FAS8300.lab.example.local", "type": "server", "serial": "5A1B2C3D",
             "expires": (now + timedelta(days=210)).strftime("%Y-%m-%d"), "active": True, "ca": "FAS8300.lab.example.local"},
            {"vserver": "NAS", "cn": "NAS-CIFS.lab.example.local", "type": "server", "serial": "6B2C3D4E",
             "expires": (now + timedelta(days=95)).strftime("%Y-%m-%d"), "active": True, "ca": "NAS-CIFS.lab.example.local"},
            {"vserver": "FAS8300", "cn": "LAB-ROOT-CA", "type": "client-ca", "serial": "7C3D4E5F",
             "expires": (now + timedelta(days=1200)).strftime("%Y-%m-%d"), "active": True, "ca": "LAB-ROOT-CA"},
        ],
    }


def audit_seed(now):
    rows = [(1900, "admin", "admin", "storage aggregate show"), (1700, "admin", "admin", "network interface show"),
            (900, "lab_ops", "readonly", "event log show -severity alert"),
            (880, "lab_ops", "readonly", "volume size -vserver NAS -volume CATANAS -new-size +100g"),
            (300, "lab_backup", "backup-ops", "volume snapshot show -volume ADMINNAS"),
            (120, "admin", "admin", "storage disk show -container-type spare")]
    out = []
    for m, user, role, cmd in rows:
        res = "denied" if (role == "readonly" and cmd.startswith("volume size")) else "success"
        out.append({"time": _t(now, minutes=m), "user": user, "role": role, "app": "ssh", "command": cmd, "result": res})
    return out


# ------------------------------------------------------------------ E. 하드웨어 (일반적인 학습용 경보 모델)
def hw(nodes):
    h = {"psu": [], "fans": [], "temps": [], "nvmem": [], "dimms": [], "shelves": []}
    for n in nodes:
        for i in (1, 2):
            h["psu"].append({"node": n, "id": f"PSU{i}", "state": "ok"})
        for i in range(1, 5):
            h["fans"].append({"node": n, "id": f"FAN{i}", "state": "ok", "rpm": 7200})
        h["temps"] += [{"node": n, "sensor": "Inlet", "c": 24, "warn": 42},
                       {"node": n, "sensor": "CPU", "c": 52, "warn": 85}]
        h["nvmem"].append({"node": n, "battery_pct": 100, "state": "ok"})
        for slot in ("A1", "A2", "B1", "B2"):
            h["dimms"].append({"node": n, "slot": f"DIMM-{slot}", "state": "ok", "ecc_corrected": 0, "ecc_uncorrected": 0})
    for sid in ("1.0", "1.1", "1.2", "1.3"):
        h["shelves"].append({"id": sid, "model": "DS224C" if sid != "1.3" else "DS224C(partial)",
                             "state": "online", "iom_a": "ok", "iom_b": "ok"})
    return h


# ------------------------------------------------------------------ F. 업그레이드
def upgrade():
    return {
        "current": "9.13.1P4", "target": TARGET_VERSION, "state": "idle",
        "approval": None, "last_validate": None, "pre_snapshot": None, "post_fail": False,
        "compat_checked": False,
        "compat": [
            {"item": "FAS8300 하드웨어 <-> 목표 버전", "status": "미검증", "source": "NetApp Hardware Universe / Upgrade Advisor(Active IQ)에서 확인"},
            {"item": "현재 버전 -> 목표 버전 업그레이드 경로", "status": "미검증", "source": "NetApp Upgrade Path 문서에서 확인"},
            {"item": "연동 장비(호스트/스위치/백업SW) 호환", "status": "미검증", "source": "NetApp Interoperability Matrix Tool(IMT)에서 확인"},
        ],
    }


# ------------------------------------------------------------------ G. 라이선스 / AutoSupport / 백업
def licenses():
    pk = [("Base", "site", "Cluster Base License"), ("NFS", "license", "NFS License"),
          ("CIFS", "license", "CIFS License"), ("iSCSI", "license", "iSCSI License"),
          ("FCP", "license", "FCP License"), ("SnapRestore", "license", "SnapRestore License"),
          ("SnapMirror", "license", "SnapMirror License"), ("FlexClone", "license", "FlexClone License")]
    return [{"package": p, "type": t, "description": desc, "expiration": None, "serial": "DUMMY-0001"} for p, t, desc in pk]


def autosupport(nodes, now):
    hist = []
    for i, (m, subj) in enumerate([(2900, "WEEKLY_LOG"), (1500, "PERFORMANCE"), (400, "DAILY")]):
        for n in nodes:
            hist.append({"seq": 100 + i * 2 + nodes.index(n), "node": n, "subject": subj, "destination": "smtp",
                         "status": "sent-successful", "attempts": 1, "last_update": _t(now, minutes=m)})
    return {"enabled": True, "transport": "smtp", "mail_hosts": ["mail.example.local"],
            "to": ["dummy-support@example.invalid"], "reachable_hosts": ["mail.example.local", "smtp-relay.example.local"],
            "history": hist}


def backups(nodes, now):
    ver = "9.13.1P4"
    c = nodes[0]
    ents = [("cluster", c, "8hour", 300), ("cluster", c, "8hour", 780), ("cluster", c, "8hour", 1260),
            ("cluster", c, "daily", 1500), ("cluster", c, "weekly", 11000)]
    ents += [("node", n, "8hour", 300) for n in nodes]
    out = []
    for typ, node, sched, m in ents:
        t = now - timedelta(minutes=m)
        base = "FAS8300" if typ == "cluster" else node
        out.append({"name": f"{base}.{sched}.{t:%Y-%m-%d.%H_%M_%S}.7z", "type": typ, "node": node,
                    "schedule": sched, "created": t.strftime(ISO), "size_mb": 38 if typ == "cluster" else 4,
                    "version": ver, "integrity": "ok", "sim": True})
    return out


# ------------------------------------------------------------------ 이벤트 (과거 이력)
def ext_events(d, now):
    n1, n2 = d["cluster"]["nodes"]
    ev = []
    for m in (190, 170, 130):
        ev.append({"time": _t(now, minutes=m), "node": n2, "severity": "ALERT", "name": "security.invalid.login",
                   "message": "Failed to authenticate login attempt to Vserver: FAS8300, username: root, "
                              "application: ssh, client: 198.51.100.77."})
    return ev


def extend(d, now):
    """seed.build() 가 마지막에 호출: 신규 데이터 추가 + 기존 볼륨/LIF 에 필드 보강."""
    nodes = d["cluster"]["nodes"]
    for v in d["volumes"]:
        v.setdefault("export_policy", "default")
        v.setdefault("snap_policy", "default" if v["vserver"] == "NAS" else "none")
    for v in d["volumes"]:
        if v["vserver"] == "NAS" and v["name"] in ("ADMINNAS", "APP_BAK1"):
            v["export_policy"] = "lab_nfs"
    for l in d["lifs"]:
        l.setdefault("admin", "up")
    for p in d["ports"]:
        p.setdefault("sfp", {"state": "ok", "rx_dbm": -3.1, "tx_dbm": -2.2})
    d["snapmirror"] = snapmirror(d, now)
    d["snap_policies"] = snapshot_policies()
    d["snapshots"] += ext_snapshots(d, now)
    d["nas"] = nas()
    d["perf"] = perf(d, now)
    d["security"] = security(now)
    d["audit"] = audit_seed(now)
    d["hw"] = hw(nodes)
    d["upgrade"] = upgrade()
    d["licenses"] = licenses()
    d["autosupport"] = autosupport(nodes, now)
    d["backups"] = backups(nodes, now)
    d["change"] = None
    d["lab"] = None
    d["events"] += ext_events(d, now)
    return d
