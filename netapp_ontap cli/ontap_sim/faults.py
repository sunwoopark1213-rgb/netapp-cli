"""장애 주입 카탈로그 (시뮬레이터 전용).

`lab start N` 의 초기 설정과 `debug sim inject -fault NAME`(diag 권한)이 같은 함수를 사용합니다.
모든 장애는 (1) 관련 리소스 상태 (2) 이벤트 (3) 헬스/알림 을 함께 갱신합니다.
초기화: `lab start N`, `debug sim reset`, `python main.py --reset`
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import perf

ISO = "%Y-%m-%d %H:%M:%S"
FAULTS: dict = {}


def fault(name, area, desc):
    def deco(fn):
        FAULTS[name] = (area, desc, fn)
        return fn
    return deco


def inject(st, name):
    if name not in FAULTS:
        raise KeyError(name)
    FAULTS[name][2](st)
    st.sync_health()


def port_down(st, node, port, sfp=None):
    """포트 링크 장애: 링크 down, 이벤트, 데이터 LIF 의 파트너 이동, 헬스 재계산."""
    p = st.port(node, port)
    p["link"] = "down"
    if sfp:
        p["sfp"] = sfp
    st.add_event(node, "ERROR", "netif.linkDown", f"Ethernet {port}: Link down, check cable.")
    partner = st.data["failover"][node]["partner"]
    for l in st.data["lifs"]:
        if l["current_node"] != node or l["current_port"] != port or l["vserver"] == "Cluster":
            continue
        target = st.port(partner, port)
        if target and target["link"] == "up":
            l["current_node"] = partner
            st.add_event(partner, "NOTICE", "vifmgr.lifmoved",
                         f'LIF {l["vserver"]}:{l["lif"]} was moved to {partner}:{port} because the port on {node} is down.')
    st.sync_health()


def _rel(st, vol):
    return next(r for r in st.data["snapmirror"]["relationships"] if r["src"].endswith(":" + vol))


def _vol(st, vserver, name):
    return next(v for v in st.data["volumes"] if v["vserver"] == vserver and v["name"] == name)


def _fail_transfer(st, rel, reason, hours=7):
    if hours is not None:                       # None 이면 마지막 성공 시각 유지(지연 시간은 자연 증가)
        rel["last_success"] = (datetime.now() - timedelta(hours=hours)).strftime(ISO)
    rel["healthy"] = False
    rel["unhealthy_reason"] = reason
    rel["last_transfer"] = {"time": datetime.now().strftime(ISO), "size_gb": 0.0, "duration_s": 12,
                            "result": "failed", "error": reason}
    st.add_event(st.nodes[1], "ERROR", "sim.snapmirror.transfer.failed",
                 f"SnapMirror transfer to {rel['dst']} failed: {reason}")


# ---------------------------------------------------------------- A. 데이터 보호
@fault("snapmirror-dest-full", "A", "SnapMirror 대상 볼륨 공간 부족으로 전송 실패")
def _a1(st):
    rel = _rel(st, "ADMINNAS")
    dst = _vol(st, "NAS_DR", "ADMINNAS_dst")
    dst["used_gb"] = dst["total_gb"] - 2           # 여유 2GB
    rel["pending_gb"] = 24.0
    _fail_transfer(st, rel, "Destination volume out of space (need 24.0 GB, 2 GB available)")


@fault("snapmirror-lost-base", "A", "소스의 공통 스냅샷 삭제 -> update 실패, resync 필요")
def _a2(st):
    rel = _rel(st, "CALLWAS")
    snaps = st.data["snapshots"]
    snaps[:] = [x for x in snaps if x["name"] != rel["common_snapshot"]]
    rel["common_snapshot"] = None
    rel["pending_gb"] = 2.0
    _fail_transfer(st, rel, "No common snapshot between source and destination; resync required", hours=30)


@fault("snapmirror-license", "A", "SnapMirror 라이선스 만료")
def _a3(st):
    for l in st.data["licenses"]:
        if l["package"] == "SnapMirror":
            l["expiration"] = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    st.add_event(st.nodes[0], "ALERT", "sim.license.expired", "License package SnapMirror has expired.")


# ---------------------------------------------------------------- B. NAS
@fault("nas-export-deny", "B", "Export Policy 규칙의 clientmatch 가 잘못되어 NFS 클라이언트 거부")
def _b1(st):
    pol = next(p for p in st.data["nas"]["export_policies"] if p["name"] == "lab_nfs")
    pol["rules"][0]["clientmatch"] = "203.0.113.0/24"
    st.add_event(st.nodes[0], "NOTICE", "sim.nas.export.rule.modified",
                 "Export policy NAS:lab_nfs rule 1 clientmatch changed to 203.0.113.0/24.")


@fault("nas-share-acl", "B", "SMB 공유 ACL 에서 LAB\\NAS-Users 권한 제거")
def _b2(st):
    sh = next(s for s in st.data["nas"]["shares"] if s["name"] == "ADMINNAS")
    sh["acl"] = [a for a in sh["acl"] if a["who"] != "LAB\\NAS-Users"]
    st.add_event(st.nodes[0], "NOTICE", "sim.nas.share.acl.modified",
                 "Share NAS:ADMINNAS ACL entry LAB\\NAS-Users removed.")


@fault("nas-lif-down", "B", "NAS SVM 의 모든 데이터 LIF 를 관리상 down")
def _b3(st):
    for l in st.data["lifs"]:
        if l["vserver"] == "NAS":
            l["admin"] = "down"
    st.add_event(st.nodes[0], "NOTICE", "sim.nas.lif.admin.down", "All data LIFs of Vserver NAS were set administratively down.")


@fault("ad-unreachable", "B", "DNS 설정 오류로 AD 도메인 컨트롤러에 연결 불가 (CIFS/도메인 로그인 영향)")
def _b4(st):
    st.data["nas"]["svms"]["NAS"]["dns"]["servers"] = ["192.0.2.99"]
    st.add_event(st.nodes[0], "ERROR", "sim.nas.ad.unreachable",
                 f"Vserver NAS: cannot contact a domain controller for {st.data['nas']['svms']['NAS']['cifs']['domain']} "
                 "(DNS server 192.0.2.99 did not respond).")


# ---------------------------------------------------------------- C. 성능
@fault("perf-latency-spike", "C", "aggr2 의 FAXTRANSNAS 가 폭주(noisy neighbor) -> 같은 aggr/노드 볼륨 지연 증가")
def _c1(st):
    st.data["perf"]["volumes"]["FAXTRANSNAS"]["demand_iops"] = 26000
    perf.record(st)


@fault("perf-qos-throttle", "C", "pg_cloud QoS 상한이 너무 낮아 cloud 볼륨 처리량 제한")
def _c2(st):
    for p in st.data["perf"]["qos_policies"]:
        if p["name"] == "pg_cloud":
            p["max_iops"] = 800
    st.add_event(st.nodes[1], "NOTICE", "sim.qos.policy.modified", "QoS policy-group pg_cloud max-throughput changed to 800IOPS.")
    perf.record(st)


# ---------------------------------------------------------------- D. 보안
@fault("login-brute-force", "D", "외부 IP 에서 svc_monitor 로 로그인 실패 반복 -> 계정 잠김")
def _d1(st):
    for i in range(8):
        st.add_event(st.nodes[0], "ALERT", "security.invalid.login",
                     "Failed to authenticate login attempt to Vserver: FAS8300, username: svc_monitor, "
                     "application: http, client: 198.51.100.77.")
    for u in st.data["security"]["users"]:
        if u["name"] == "svc_monitor":
            u["locked"] = True
    st.add_event(st.nodes[0], "ALERT", "sim.security.account.locked", "Account svc_monitor locked after repeated failed logins.")


@fault("cert-expiring", "D", "NAS-CIFS 서버 인증서 만료 12일 전")
def _d2(st):
    for c in st.data["security"]["certs"]:
        if c["vserver"] == "NAS":
            c["expires"] = (datetime.now() + timedelta(days=12)).strftime("%Y-%m-%d")


# ---------------------------------------------------------------- E. 하드웨어
def _hw_event(st, node, sev, name, msg):
    st.add_event(node, sev, "sim.hw." + name, msg)


@fault("hw-psu-fail", "E", "FAS8300-01 PSU2 장애 (전원 이중화 저하)")
def _e1(st):
    p = next(x for x in st.data["hw"]["psu"] if x["node"] == "FAS8300-01" and x["id"] == "PSU2")
    p["state"] = "failed"
    _hw_event(st, "FAS8300-01", "ALERT", "psu.failed", "Power supply PSU2 failed; power redundancy degraded.")


@fault("hw-fan-fail", "E", "FAS8300-01 FAN2 장애 + CPU 온도 상승")
def _e2(st):
    f = next(x for x in st.data["hw"]["fans"] if x["node"] == "FAS8300-01" and x["id"] == "FAN2")
    f.update(state="failed", rpm=0)
    for t in st.data["hw"]["temps"]:
        if t["node"] == "FAS8300-01" and t["sensor"] == "CPU":
            t["c"] = 88
    _hw_event(st, "FAS8300-01", "ALERT", "fan.failed", "Fan FAN2 failed.")
    _hw_event(st, "FAS8300-01", "ERROR", "temp.high", "CPU temperature 88C exceeds warning threshold 85C.")


@fault("hw-nvmem-low", "E", "FAS8300-02 NVMEM 배터리 저하")
def _e3(st):
    n = next(x for x in st.data["hw"]["nvmem"] if x["node"] == "FAS8300-02")
    n.update(state="low", battery_pct=18)
    _hw_event(st, "FAS8300-02", "ALERT", "nvmem.battery.low", "NVMEM battery charge is 18% (low).")


@fault("hw-dimm-ecc", "E", "FAS8300-01 DIMM-B1 ECC 오류 증가")
def _e4(st):
    x = next(x for x in st.data["hw"]["dimms"] if x["node"] == "FAS8300-01" and x["slot"] == "DIMM-B1")
    x.update(state="degraded", ecc_corrected=1240, ecc_uncorrected=0)
    _hw_event(st, "FAS8300-01", "ERROR", "dimm.ecc", "DIMM-B1 corrected ECC error count 1240.")


@fault("hw-iom-offline", "E", "쉘프 1.1 IOM B 모듈 오프라인 (single-path)")
def _e5(st):
    s = next(x for x in st.data["hw"]["shelves"] if x["id"] == "1.1")
    s["iom_b"] = "offline"
    _hw_event(st, "FAS8300-02", "ALERT", "shelf.iom.offline", "Shelf 1.1 module B offline; disks are single-path.")


@fault("hw-sfp-fail", "E", "FAS8300-01 a0b 포트 SFP 수신 신호 소실 -> 링크 다운, 데이터 LIF 가 파트너로 이동")
def _e6(st):
    port_down(st, "FAS8300-01", "a0b", {"state": "rx-loss", "rx_dbm": -40.0, "tx_dbm": -2.3})
    _hw_event(st, "FAS8300-01", "ERROR", "sfp.rxloss", "SFP on a0b reports loss of signal (rx -40 dBm).")


# ---------------------------------------------------------------- F. 업그레이드
@fault("upgrade-post-failure", "F", "모의 업그레이드 완료 직후 LIF 홈 이탈/SnapMirror 비정상이 발생하도록 설정")
def _f1(st):
    st.data["upgrade"]["post_fail"] = True


# ---------------------------------------------------------------- G. 라이선스/AutoSupport/백업
@fault("license-expired", "G", "SnapMirror 라이선스 만료")
def _g1(st):
    _a3(st)


@fault("asup-transport-fail", "G", "AutoSupport 메일 서버 설정 오류로 전송 실패")
def _g2(st):
    a = st.data["autosupport"]
    a["mail_hosts"] = ["mail-old.example.local"]
    for n in st.nodes:
        a["history"].append({"seq": max(h["seq"] for h in a["history"]) + 1, "node": n, "subject": "DAILY",
                             "destination": "smtp", "status": "transmission-failed", "attempts": 3,
                             "last_update": datetime.now().strftime(ISO)})
    st.add_event(st.nodes[0], "ERROR", "sim.asup.send.failed",
                 "AutoSupport message DAILY failed: SMTP host mail-old.example.local unreachable.")


@fault("backup-stale", "G", "최근 구성 백업이 없고 마지막 백업이 9일 전")
def _g3(st):
    for b in st.data["backups"]:
        t = datetime.strptime(b["created"], ISO) - timedelta(days=9)
        b["created"] = t.strftime(ISO)
        b["name"] = b["name"].split(".")[0] + f".{b['schedule']}.{t:%Y-%m-%d.%H_%M_%S}.7z"


@fault("backup-corrupt", "G", "가장 최근 클러스터 백업의 무결성 검사 실패(모의)")
def _g4(st):
    cl = sorted([b for b in st.data["backups"] if b["type"] == "cluster"], key=lambda b: b["created"])
    cl[-1]["integrity"] = "checksum-mismatch"
