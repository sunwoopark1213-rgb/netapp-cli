"""초기 클러스터 데이터. 업로드된 MobaXterm 로그(FAS8300)의 구성을 그대로 옮김.

--reset 또는 `debug sim reset` 을 하면 이 데이터로 되돌아갑니다.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

CLUSTER = "FAS8300"
NODES = ["FAS8300-01", "FAS8300-02"]
NODE_IDS = {"FAS8300-01": 538168058, "FAS8300-02": 538168059}
ISO = "%Y-%m-%d %H:%M:%S"
_BUS = {0: "a", 1: "b", 2: "d", 3: "c"}   # 1.2.1 -> 0d.02.1 처럼 보이는 별칭용


# ------------------------------------------------------------------ 디스크
def _disks() -> list:
    n1, n2 = NODES
    layout = {}
    for shelf, bays in ((0, 24), (1, 24), (2, 24), (3, 6)):
        for bay in range(bays):
            layout[(shelf, bay)] = ("aggregate", "aggr2", n2)
    for bay in range(24):                                   # shelf 0 -> node01
        layout[(0, bay)] = ("aggregate", "aggr1", n1)
    layout[(0, 0)] = ("aggregate", "aggr0_FAS8300_01", n1)
    for bay in (2, 19, 20, 23):
        layout[(0, bay)] = ("spare", "Pool0", n1)
    for bay in range(12):                                   # shelf 1: 앞 12개 node01
        layout[(1, bay)] = ("aggregate", "aggr1", n1)
    for bay in (1, 9):
        layout[(1, bay)] = ("aggregate", "aggr0_FAS8300_01", n1)
    for bay in (0, 2, 16):                                  # shelf 2
        layout[(2, bay)] = ("aggregate", "aggr0_FAS8300_02", n2)
    layout[(2, 1)] = ("unassigned", "-", "-")               # 로그의 미할당 디스크
    for bay in (21, 22, 23):
        layout[(2, bay)] = ("spare", "Pool0", n2)

    rng = random.Random(8300)
    chars = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789"
    out = []
    for (shelf, bay), (ctype, cname, owner) in sorted(layout.items()):
        serial = "W3Z1M03X" if (shelf, bay) == (2, 1) else "".join(rng.choice(chars) for _ in range(8))
        out.append({
            "name": f"1.{shelf}.{bay}", "alias": f"0{_BUS[shelf]}.{shelf:02d}.{bay}",
            "shelf": shelf, "bay": bay, "type": "SAS", "size_tb": 1.63,
            "container_type": ctype, "container_name": cname, "owner": owner,
            "serial": serial,
        })
    return out


# ------------------------------------------------------------------ 어그리게이트 / 볼륨
def _aggregates() -> list:
    n1, n2 = NODES
    def a(name, size_gb, avail_gb, node):
        return {"name": name, "size_gb": size_gb, "avail_gb": avail_gb, "node": node,
                "state": "online", "raid": "raid_dp, normal"}
    return [a("aggr0_FAS8300_01", 1433.6, 69.34, n1), a("aggr0_FAS8300_02", 1433.6, 69.35, n2),
            a("aggr1", 42168.3, 5816.3, n1), a("aggr2", 42168.3, 4065.3, n2)]


# (name, aggr, total_gb, used_gb, snap_total_gb, snap_used_gb, mount)
_NAS_VOLS = [
    ("ADMINNAS", "aggr1", 480, 302, 120, 18, "/ADMINNAS"),
    ("ADMINNAS_clone_273", "aggr1", 480, 247, 120, 0, "/CLONEADMIN1"),
    ("ADMINNAS_clone_959", "aggr1", 480, 251, 120, 0, "/CLONEADMIN"),
    ("APP_BAK1", "aggr1", 1900, 897, 100, 0, "/APP_BAK1"),
    ("CALLWAS", "aggr1", 540, 393, 60, 0, "/CALLWAS"),
    ("CATANAS", "aggr1", 5900, 5703, 655, 0, "/CATANAS"),
    ("CATANAS1", "aggr2", 4136, 112, 459, 0, "/CATANAS1"),
    ("CFSource1", "aggr1", 190, 21, 10, 0, "/CFSource1"),
    ("DANAS", "aggr1", 200, 79, 22, 15, "/DANAS"),
    ("DEVCI", "aggr2", 500, 117, 0, 0, "/DEVCI"),
    ("FAXTRANSNAS", "aggr2", 5120, 1475, 1280, 0, "/FAXTRANSNAS"),
    ("JENNAS", "aggr2", 1900, 897, 100, 0, "/JENNAS"),
    ("KMS_TEST", "aggr2", 1, 0, 0, 0, "/KMS_TEST"),
    ("METANAS", "aggr2", 450, 192, 50, 0, "/METANAS"),
    ("NAS_root", "aggr1", 0, 0, 0, 0, "/"),
    ("NEWCALLWAS", "aggr2", 500, 0, 26, 0, "/NEWCALLWAS"),
    ("REC", "aggr2", 1035, 629, 115, 0, "/REC"),
    ("SYSTEMNAS", "aggr2", 8192, 4858, 2048, 0, "/SYSTEMNAS"),
    ("cloud", "aggr2", 30740, 508, 1617, 164, "/cloud"),
    ("cloud1", "aggr2", 2048, 7, 2048, 9, "/cloud1"),
    ("data1", "aggr2", 475, 150, 25, 5, "/data1"),
    ("imsi2_0727", "aggr2", 50, 10, 2, 0, "/imsi2_0727"),
    ("imsi_0727", "aggr2", 190, 35, 10, 0, "/imsi_0727"),
]


def _volumes() -> list:
    vols = []
    for node, aggr, used, sused in (("FAS8300-01", "aggr0_FAS8300_01", 44, 3),
                                    ("FAS8300-02", "aggr0_FAS8300_02", 43, 3)):
        vols.append({"vserver": node, "name": "vol0", "aggr": aggr, "state": "online",
                     "type": "RW", "total_gb": 1286, "used_gb": used,
                     "snap_total_gb": 67, "snap_used_gb": sused, "mount": "---"})
    for name, aggr, total, used, st, su, mount in _NAS_VOLS:
        vols.append({"vserver": "NAS", "name": name, "aggr": aggr, "state": "online",
                     "type": "RW", "total_gb": total, "used_gb": used,
                     "snap_total_gb": st, "snap_used_gb": su, "mount": mount})
    return vols


# ------------------------------------------------------------------ 네트워크 / 기타
def _lifs() -> list:
    n1, n2 = NODES
    def l(vs, name, addr, hn, hp, cn=None, cp=None):
        return {"vserver": vs, "lif": name, "address": addr, "home_node": hn, "home_port": hp,
                "current_node": cn or hn, "current_port": cp or hp}
    return [
        l("Cluster", "FAS8300-01_clus1", "169.254.71.1/16", n1, "e0c"),
        l("Cluster", "FAS8300-01_clus2", "169.254.120.40/16", n1, "e0d"),
        l("Cluster", "FAS8300-02_clus1", "169.254.27.179/16", n2, "e0c"),
        l("Cluster", "FAS8300-02_clus2", "169.254.144.20/16", n2, "e0d"),
        l("FAS8300", "cluster_mgmt", "1.1.1.12/24", n1, "a0a"),
        l("FAS8300", "node_mgmt", "1.1.1.13/24", n2, "a0a"),
        l("NAS", "N1_cloud", "1.1.2.10/24", n1, "a0b"),
        l("NAS", "N2_cloud", "1.1.2.11/24", n2, "a0b", cn=n1, cp="a0b"),   # Is Home = false
        l("NAS", "NAS01", "1.1.1.10/24", n1, "a0a"),
        l("NAS", "NAS02", "1.1.1.11/24", n2, "a0a"),
    ]


def make_sp_alert(node: str, when: datetime) -> dict:
    return {
        "node": node, "id": "SPLinkDownAlert", "monitor": "controller",
        "resource": "SP Config", "severity": "Major", "time": when.strftime(ISO),
        "suppress": False, "ack": False,
        "cause": f"Service Processor in node {node} has no network connectivity. "
                 "The cable between the Wrench port on the controller and the ethernet "
                 "switch is disconnected.",
        "effect": "You might not be able to use the Service Processor to remotely access, "
                  "monitor, and troubleshoot your storage system.",
        "actions": [
            "Check the connection between the Wrench port and the ethernet switch.",
            "If the cable is properly connected, ensure that the Service Processor's "
            "ethernet interface is configured properly by executing the command "
            "\"system service-processor network show\".",
            "Check for network cable related issues.",
            "Contact the technical support if the alert persists.",
        ],
    }


def make_port_alert(node: str, port: str, role: str, when: datetime) -> dict:
    return {
        "node": node, "id": "PortLinkDownAlert", "monitor": "node-connectivity",
        "resource": port, "severity": "Major", "time": when.strftime(ISO),
        "suppress": False, "ack": False,
        "cause": f"Network port {port} ({role}) on node {node} has no link.",
        "effect": "Clients or cluster peers using this port lose connectivity. Data LIFs "
                  "may have migrated to the partner node; cluster LIFs stay down.",
        "actions": [
            "Check the cable, SFP/transceiver and the switch port connected to this port.",
            "Run \"network port show\" to confirm the link state.",
            "Run \"network interface show\" and look for Is Home = false or up/down LIFs.",
            "After the link is restored, run \"network interface revert\" for migrated LIFs.",
        ],
    }


def _ports() -> list:
    out = []
    for node in NODES:
        for port, role in (("a0a", "data"), ("a0b", "data"), ("e0c", "cluster"), ("e0d", "cluster")):
            out.append({"node": node, "port": port, "role": role, "link": "up",
                        "mtu": 9000 if role == "cluster" else 1500, "speed": 10000})
    return out


def _snapshots(now: datetime) -> list:
    """스냅샷 사용량이 있는 볼륨에 스냅샷 4개씩 (합계 = snap_used_gb)."""
    snaps = []
    weights = (0.1, 0.2, 0.3, 0.4)
    for v in _volumes():
        used = v["snap_used_gb"]
        if not used:
            continue
        sizes = [round(used * w, 2) for w in weights[:-1]]
        sizes.append(round(used - sum(sizes), 2))
        for i, size in enumerate(sizes):
            t = now - timedelta(days=len(sizes) - i)
            snaps.append({"vserver": v["vserver"], "volume": v["name"],
                          "name": f"daily.{t:%Y-%m-%d}_0010", "size_gb": size,
                          "created": t.strftime(ISO)})
    return snaps


def _node_info(now: datetime) -> dict:
    return {
        "FAS8300-01": {"model": "FAS8300", "serial": "721812000101",
                       "boot": (now - timedelta(days=187, hours=4, minutes=12)).strftime(ISO)},
        "FAS8300-02": {"model": "FAS8300", "serial": "721812000102",
                       "boot": (now - timedelta(days=187, hours=4, minutes=9)).strftime(ISO)},
    }


def _vservers() -> list:
    return [
        {"name": "FAS8300", "type": "admin", "subtype": "-", "admin": "-", "oper": "-", "root": "-", "aggr": "-"},
        {"name": "FAS8300-01", "type": "node", "subtype": "-", "admin": "-", "oper": "-", "root": "-", "aggr": "-"},
        {"name": "FAS8300-02", "type": "node", "subtype": "-", "admin": "-", "oper": "-", "root": "-", "aggr": "-"},
        {"name": "NAS", "type": "data", "subtype": "default", "admin": "running", "oper": "running",
         "root": "NAS_root", "aggr": "aggr1"},
    ]


# ------------------------------------------------------------------ 이벤트
def _events(now: datetime) -> list:
    n1, n2 = NODES
    ev = []

    def add(minutes_ago, node, sev, name, msg):
        t = now - timedelta(minutes=minutes_ago)
        ev.append({"time": t.strftime(ISO), "node": node, "severity": sev,
                   "name": name, "message": msg})

    dhcp = "Service Processor cannot obtain network configuration using DHCP."
    for k in range(0, 24 * 60, 5):                       # 24시간 동안 5분 간격 반복
        add(k + 0.5, n2, "ERROR", "sp.dhcp.failure", dhcp)
        add(k + 1.5, n1, "ERROR", "sp.dhcp.failure", dhcp)

    skipped = "The disk 0d.02.1 was skipped because it reported the status disk failed."
    for k in range(4, 45, 5):
        add(k, n2, "NOTICE", "cf.disk.skipped", skipped)
        add(k + 0.2, n1, "NOTICE", "cf.disk.skipped", skipped)

    multi = ("Automatic assigning failed for disk 0d.02.1 (S/N W3Z1M03X) because the disks "
             "on the loop are owned by multiple systems. Automatic assigning failed for "
             "all unowned disks on this loop.")
    add(14.0, n2, "ERROR", "diskown.AutoAssign.MultipleOwners", multi)
    add(14.1, n1, "ERROR", "diskown.AutoAssign.MultipleOwners", multi)
    remind = ("1 disks are currently unowned. Use the \"disk assign\" command to assign "
              "the disks to a system.")
    add(12.0, n1, "INFORMATIONAL", "unowned.disk.reminder", remind)
    add(12.0, n2, "INFORMATIONAL", "unowned.disk.reminder", remind)
    add(20.0, n1, "ALERT", "hm.alert.raised",
        "Alert Id = SPLinkDownAlert , Alerting Resource = SP Config raised by monitor controller")

    # DEBUG 이벤트: set diag 로 올라가야 보임
    disk = ("Disk /aggr1/plex0/rg1/0a.00.14 Shelf 0 Bay 14 [NETAPP   X343_TA15E1T8A10 NA00] "
            "S/N [70K0A0NLF4VR]")
    for i in range(20):
        add(13 * 60 + i * 0.01, n1, "DEBUG", "raid.disk.timeout.recovery.done.range",
            f"Timeout recovery completed for {disk} over block range : start {12346422 + i}, "
            f"end {12346677 + i}")
    add(13 * 60 + 0.5, n1, "NOTICE", "raid.disk.timeout.recovery.read.err",
        f"Read error on {disk}, block #12346550 during aggressive timeout recovery")
    return ev


# ------------------------------------------------------------------ 전체
def build(now: datetime | None = None) -> dict:
    now = (now or datetime.now()).replace(microsecond=0)
    n1, n2 = NODES
    data = {
        "cluster": {"name": CLUSTER, "nodes": NODES, "ha_configured": True,
                    "version": "NetApp Release 9.13.1P4 (simulated)"},
        "disks": _disks(),
        "aggregates": _aggregates(),
        "volumes": _volumes(),
        "lifs": _lifs(),
        "failover": {
            n1: {"partner": n2, "possible": True, "state": f"Connected to {n2}"},
            n2: {"partner": n1, "possible": True, "state": f"Connected to {n1}"},
        },
        "sp": {
            n1: {"status": "online", "family": "IPv4", "link": "down",
                 "ip": "-", "netmask": "-", "gateway": "-"},
            n2: {"status": "online", "family": "IPv4", "link": "up",
                 "ip": "1.1.1.21", "netmask": "255.255.255.0", "gateway": "1.1.1.1"},
        },
        "alerts": [],
        "subsystems": {
            "SAS-connect": "ok", "Environment": "ok", "Memory": "ok",
            "Service-Processor": "degraded", "Switch-Health": "ok", "CIFS-NDO": "ok",
            "Motherboard": "ok", "IO": "ok", "MetroCluster": "ok", "MetroCluster_Node": "ok",
            "FHM-Switch": "ok", "FHM-Bridge": "ok", "SAS-connect_Cluster": "ok",
        },
        "events": _events(now),
        "ports": _ports(),
        "snapshots": _snapshots(now),
        "node_info": _node_info(now),
        "vservers": _vservers(),
    }
    from . import health, seed_ext          # 순환 import 방지를 위해 함수 안에서 import
    seed_ext.extend(data, now)
    when = now - timedelta(minutes=20)
    data["alerts"] = [health.build_alert(sp, when) for sp in health.derive(data, now)]
    return data
