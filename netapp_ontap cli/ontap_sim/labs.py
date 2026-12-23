"""가이드 실습(Lab) 정의.

`lab start N` : 클러스터를 초기 상태로 되돌린 뒤 실습 N 의 장애를 주입합니다 (이전 실습 내용은 사라짐).
같은 실습을 이어서 진행하는 동안에는 상태가 유지됩니다.
`lab check` : 상태와 '실행한 명령'(감사 로그의 해석된 명령 경로)을 근거로 판정합니다.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from . import faults
from .commands import upgrade as upgrade_cmd
from .commands.nas import ad_ok, evaluate
from .health import MANAGED_IDS

ISO = "%Y-%m-%d %H:%M:%S"


# ------------------------------------------------------------------ 판정 헬퍼
def alert_ids(st):
    return {a["id"] for a in st.data["alerts"]}


def ran(st, path, contains=None):
    """실습 시작 이후 성공/실패와 무관하게 해당 명령(해석된 경로)을 실행했는가."""
    lab = st.data.get("lab") or {}
    since = lab.get("started", "")
    for a in st.data["audit"]:
        if a["time"] >= since and a.get("path", "").startswith(path) and (contains is None or contains in a["command"]):
            return True
    return False


def ran_ok(st, path, contains=None):
    lab = st.data.get("lab") or {}
    since = lab.get("started", "")
    return any(a["time"] >= since and a.get("path", "").startswith(path) and a["result"] == "success"
               and (contains is None or contains in a["command"]) for a in st.data["audit"])


def ev_since(st, name):
    since = (st.data.get("lab") or {}).get("started", "")
    return [e for e in st.data["events"] if e["name"] == name and e["time"] >= since]


def rel(st, vol):
    return next(r for r in st.data["snapmirror"]["relationships"] if r["src"].endswith(":" + vol))


def vol(st, vserver, name):
    return next(v for v in st.data["volumes"] if v["vserver"] == vserver and v["name"] == name)


def lif(st, name):
    return next(l for l in st.data["lifs"] if l["lif"] == name)


def lif_home(l):
    return (l["current_node"], l["current_port"]) == (l["home_node"], l["home_port"])


def lat_ok(st, exclude=()):
    from . import perf
    th = st.data["perf"]["thresholds"]["lat_warn_ms"]
    return all(x["lat_ms"] < th for n, x in perf.compute(st.data)["vols"].items() if n not in exclude)


def hw_alerts(st):
    return {a for a in alert_ids(st) if a in MANAGED_IDS and not a.startswith(("SPLink", "Certificate"))}


def prepare_upgrade_ready(st):
    """업그레이드 사전 점검이 통과하도록 SP 설정(차단 요인)을 정리 (실습 26 의 출발점)."""
    sp = st.data["sp"]["FAS8300-01"]
    sp.update(status="online", link="up", ip="1.1.1.20", netmask="255.255.255.0", gateway="1.1.1.1")
    st.sync_health()


@dataclass
class Lab:
    id: int
    area: str
    title: str
    objective: str
    situation: str
    steps: list
    hints: list
    normal: str
    risk: str
    check: Callable
    setup: tuple = ()
    setup_fn: Callable = None


LABS: dict = {}


def lab(**kw):
    L = Lab(**kw)
    LABS[L.id] = L
    return L


# ====================================================================== 기존 시나리오 (0-11)
lab(id=0, area="기초", title="일일 점검", objective="이상 징후 6개를 스스로 찾는다.",
    situation="초기 상태 그대로. 어떤 문제가 숨어 있는지 점검 명령으로 찾아야 합니다.",
    steps=["system health subsystem show", "system health alert show", "storage failover show", "cluster ha show",
           "storage aggregate show", "storage disk show -container-type spare|unassigned|broken", "network interface show",
           "df -g", "event log show -severity alert|error"],
    hints=["Service-Processor 가 degraded 인 이유는 alert show 에 있습니다.", "unassigned 디스크 1개, Is Home=false LIF 1개가 있습니다.",
           "aggr0 는 95%, CATANAS 볼륨은 96% 입니다."],
    normal="subsystem 전부 ok, alert 없음, aggr 80% 미만, RAID normal, LIF Is Home=true", risk="조회 전용 (위험 없음)",
    check=lambda st: [("점검 명령 9개를 모두 실행", all(ran(st, p) for p in (
        "system health subsystem show", "system health alert show", "storage failover show", "cluster ha show",
        "storage aggregate show", "storage disk show", "network interface show", "df", "event log show")), "")])

lab(id=1, area="디스크", title="미할당 디스크를 spare 로", objective="unassigned 디스크 1.2.1 을 FAS8300-02 spare 로 만든다.",
    situation="1.2.1 이 unassigned, diskown.AutoAssign.MultipleOwners 이벤트 반복.",
    steps=["storage disk show -container-type unassigned", "event log show -event *0d.02.1*",
           "storage disk assign -disk 1.2.1 -owner FAS8300-02", "storage disk show -container-type spare"],
    hints=["이벤트에서는 디스크가 0d.02.1 로 표기됩니다.", "이미 소유자가 있는 디스크는 -force 가 필요합니다."],
    normal="1.2.1 spare / FAS8300-02, changingOwner 이벤트 기록", risk="소유자 있는 디스크를 -force 로 재할당 금지",
    check=lambda st: [("1.2.1 이 FAS8300-02 spare", (lambda d: d["container_type"] == "spare" and d["owner"] == "FAS8300-02")(st.disk("1.2.1")), "")])

lab(id=2, area="HA/알림", title="SP 알림 해소", objective="SPLinkDownAlert 를 해소한다.",
    situation="Service-Processor degraded, sp.dhcp.failure 반복.",
    steps=["system health alert show", "system service-processor network show",
           "system service-processor network modify -node FAS8300-01 -address-family IPv4 -dhcp none -ip-address 1.1.1.20 -netmask 255.255.255.0 -gateway 1.1.1.1",
           "system health subsystem show"],
    hints=["실제 장비에서는 먼저 Wrench 포트 케이블/스위치 포트를 점검합니다."], normal="alert 없음, Service-Processor ok",
    risk="원인 확인 없이 노드 재부팅 금지", check=lambda st: [("SPLinkDownAlert 해소", "SPLinkDownAlert" not in alert_ids(st), "")])

lab(id=3, area="디스크", title="디스크 장애 -> 스페어 -> 교체", objective="디스크 장애 후 RAID 를 normal 로 복구한다.",
    situation="초기 상태에서 직접 장애를 만들고 복구합니다 (3-A 스페어 있음 / 3-B 스페어 없음).",
    steps=["storage disk fail -disk 1.0.5", "storage aggregate show -aggregate aggr1", "storage disk show -container-type broken",
           "(3-B) node02 스페어 소진 후 storage disk fail -disk 1.1.15 -> degraded",
           "storage disk removeowner -disk 1.1.15", "storage disk assign -disk 1.1.15 -owner FAS8300-02"],
    hints=["spare 가 없으면 aggregate 가 degraded 로 남습니다.", "교체 디스크가 인식된 상황은 removeowner 로 표현합니다."],
    normal="모든 aggregate raid_dp, normal", risk="degraded 상태에서 추가 디스크 임의 fail 금지",
    check=lambda st: [("disk fail 실행", ran(st, "storage disk fail"), ""),
                      ("모든 aggregate RAID normal", all("normal" in a["raid"] for a in st.data["aggregates"]), "")])

lab(id=4, area="용량", title="용량 부족 대응", objective="CATANAS(96%) 볼륨을 확장한다.",
    situation="aggr0 95%, aggr2 90%, CATANAS 96%.",
    steps=["storage aggregate show", "volume size -vserver NAS -volume CATANAS -new-size +500g", "volume show -volume CATANAS",
           "storage aggregate add-disks -aggregate aggr1 -diskcount 2"],
    hints=["축소/과대 확장 실패 케이스도 직접 시도해 보세요."], normal="CATANAS 사용률 90% 미만", risk="aggr 여유 확인 없이 확장 금지",
    check=lambda st: [("CATANAS 확장", vol(st, "NAS", "CATANAS")["total_gb"] > 5900, ""), ("volume size 실행", ran_ok(st, "volume size"), "")])

lab(id=5, area="네트워크", title="LIF 홈 이탈 복구", objective="N2_cloud 를 홈으로 되돌린다.",
    situation="N2_cloud Is Home=false.", steps=["network interface show -vserver NAS", "network interface revert -vserver NAS -lif N2_cloud",
                                              "network interface show -vserver NAS"],
    hints=["홈 포트가 down 이면 revert 가 거부됩니다."], normal="Is Home=true", risk="원인 해결 전 revert 반복 금지",
    check=lambda st: [("N2_cloud 홈 복귀", lif_home(lif(st, "N2_cloud")), "")])

lab(id=6, area="HA/알림", title="HA takeover / giveback", objective="노드2 점검을 위해 takeover 후 giveback 한다.",
    situation="정상 HA 상태.", steps=["storage failover show", "storage failover takeover -ofnode FAS8300-02", "network interface show",
                                     "storage failover giveback -ofnode FAS8300-02", "storage failover show"],
    hints=["takeover 중에는 파트너로 LIF 가 이동합니다."], normal="Connected to ... / Possible true", risk="운영에서는 승인된 점검 시간에만",
    check=lambda st: [("takeover 수행", bool(ev_since(st, "cf.fsm.takeover.operatorInitiated")), ""),
                      ("giveback 완료", bool(ev_since(st, "cf.fsm.givebackComplete")), ""),
                      ("HA 정상", all(st.data["failover"][n]["possible"] is True for n in st.nodes), "")])

lab(id=7, area="로그/보안", title="이벤트 로그 분석", objective="alert/error 이벤트를 필터링해 원인 단서를 찾는다.",
    situation="초기 이벤트 이력.", steps=["event log show -severity alert", "event log show -node FAS8300-02 -severity error|alert", "event log show -event *disk*"],
    hints=["set diag 후에는 DEBUG 이벤트도 보입니다."], normal="-", risk="조회 전용",
    check=lambda st: [("event log show 를 severity 필터와 함께 실행", ran(st, "event log show", "-severity") or ran(st, "event log show", "-sev"), "")])

lab(id=8, area="네트워크", title="포트 링크 장애 -> LIF 이동 -> 복구", objective="포트 장애의 알림/LIF 이동을 확인하고 복구한다.",
    situation="직접 `set diag` -> `debug sim port-down -node FAS8300-01 -port a0a` 로 장애를 만듭니다.",
    steps=["set diag", "debug sim port-down -node FAS8300-01 -port a0a", "set admin", "network port show -node FAS8300-01", "network interface show -vserver NAS",
           "system health alert show", "set diag", "debug sim port-up -node FAS8300-01 -port a0a", "set admin", "network interface revert -vserver NAS -lif NAS01"],
    hints=["링크 복구 -> 확인 -> revert 순서입니다."], normal="Is Home=true, PortLinkDownAlert 없음", risk="링크가 죽은 채 revert 금지",
    check=lambda st: [("netif.linkDown 이벤트 발생", bool(ev_since(st, "netif.linkDown")), ""), ("NAS01 홈", lif_home(lif(st, "NAS01")), ""),
                      ("PortLinkDownAlert 없음", "PortLinkDownAlert" not in alert_ids(st), "")])

lab(id=9, area="용량", title="스냅샷 정리", objective="DANAS 스냅샷을 정리해 용량을 확보한다.",
    situation="DANAS 스냅샷 영역 68%.", steps=["volume snapshot show -volume DANAS", "sim snapshot retention -volume DANAS",
                                           "volume snapshot delete -vserver NAS -volume DANAS -snapshot daily.*"],
    hints=["삭제 전 백업/DR 의존성을 확인하세요."], normal="DANAS 스냅샷 사용량 감소", risk="와일드카드 삭제 전 show 로 대상 확인",
    check=lambda st: [("DANAS 스냅샷 삭제", not [x for x in st.data["snapshots"] if x["volume"] == "DANAS"], "")])

lab(id=10, area="HA/알림", title="HA 설정 누락 복구", objective="HA 해제 상태를 복구한다.",
    situation="직접 `cluster ha modify -configured false` 로 문제를 만든 뒤 복구합니다.",
    steps=["cluster ha modify -configured false", "cluster ha show", "storage failover show", "cluster ha modify -configured true"],
    hints=["실제 장비에서는 지원센터 지시 없이 HA 를 해제하지 않습니다."], normal="HA configured true / Possible true", risk="HA 해제는 자동 takeover 중단",
    check=lambda st: [("HA 해제 후 재설정", len(ev_since(st, "cf.hwassist.ha.change")) >= 2, ""), ("HA configured", st.data["cluster"]["ha_configured"], "")])

lab(id=11, area="기초", title="작업 전/후 점검 루틴", objective="변경 전후 같은 점검 명령으로 비교한다.",
    situation="초기 상태.", steps=["system node show", "system health subsystem show", "system health alert show", "storage failover show",
                                  "storage aggregate show", "network interface show", "event log show -severity alert|error"],
    hints=["작업 후 history 로 입력 명령을 확인하세요."], normal="-", risk="-",
    check=lambda st: [("점검 명령 실행", all(ran(st, p) for p in ("system node show", "system health subsystem show", "system health alert show",
                                                               "storage failover show", "storage aggregate show", "network interface show")), "")])

# ====================================================================== A. 데이터 보호
lab(id=12, area="A 데이터보호", title="SnapMirror 정상 상태 조회와 전송", objective="관계/정책/스냅샷을 조회하고 정상 전송을 확인한다.",
    situation="3개의 SnapMirror 관계(NAS -> NAS_DR)가 healthy. 지연 시간이 서로 다릅니다.",
    steps=["snapmirror show", "snapmirror show -instance -destination-path NAS_DR:ADMINNAS_dst", "snapmirror policy show", "volume snapshot policy show",
           "volume snapshot show -volume ADMINNAS", "snapmirror update -destination-path NAS_DR:ADMINNAS_dst", "snapmirror show"],
    hints=["Lag Time 이 스케줄(hourly/daily)에 비해 큰 관계가 있는지 보세요.", "update 후 Lag Time 이 0 근처로 줄어듭니다."],
    normal="Mirror State Snapmirrored, Status Idle, Healthy true, Lag 가 스케줄 이내", risk="모의 전송이며 실제 복제/DR 전환이 아님",
    check=lambda st: [("snapmirror show/policy/snapshot policy 조회", all(ran(st, p) for p in ("snapmirror show", "snapmirror policy show", "volume snapshot policy show")), ""),
                      ("ADMINNAS 관계 update 후 지연 10분 이내", ran_ok(st, "snapmirror update") and rel(st, "ADMINNAS")["last_success"] >= _mins_ago(st, 10), "")])

lab(id=13, area="A 데이터보호", title="대상 볼륨 공간 부족으로 전송 실패 -> 복구", objective="전송 실패 원인을 찾아 해결하고 재전송한다.",
    situation="ADMINNAS 복제가 실패했습니다 (대상 볼륨 공간 부족).", setup=("snapmirror-dest-full",),
    steps=["snapmirror show", "snapmirror show -instance -destination-path NAS_DR:ADMINNAS_dst", "event log show -event *snapmirror*",
           "volume show -vserver NAS_DR -volume ADMINNAS_dst", "snapmirror update -destination-path NAS_DR:ADMINNAS_dst   (실패 확인)",
           "volume size -vserver NAS_DR -volume ADMINNAS_dst -new-size +100g", "snapmirror update -destination-path NAS_DR:ADMINNAS_dst", "snapmirror show"],
    hints=["Unhealthy Reason 과 이벤트 메시지를 먼저 읽으세요.", "대상 볼륨 확장에는 aggr2 여유가 필요합니다."],
    normal="Healthy true, Lag 감소, 대상 볼륨 여유 확보", risk="원인 확인 전 반복 update 금지, 대상 공간을 늘릴 때 aggr 여유 확인",
    check=lambda st: [("ADMINNAS 관계 healthy", rel(st, "ADMINNAS")["healthy"], ""), ("대상 볼륨 확장", vol(st, "NAS_DR", "ADMINNAS_dst")["total_gb"] > 500, "")])

lab(id=14, area="A 데이터보호", title="공통 스냅샷 손실 -> resync 와 보존 정책 분석", objective="resync 가 필요한 상황을 분석하고 복구한다.",
    situation="CALLWAS 의 공통 스냅샷이 소스에서 삭제되어 update 가 실패합니다.", setup=("snapmirror-lost-base",),
    steps=["snapmirror show", "snapmirror update -destination-path NAS_DR:CALLWAS_dst   (실패)", "volume snapshot show -volume CALLWAS",
           "sim snapshot retention -volume CALLWAS", "snapmirror resync -destination-path NAS_DR:CALLWAS_dst   (경고 확인 후 y)", "snapmirror show",
           "volume snapshot delete -vserver NAS -volume CALLWAS -snapshot snapmirror.*   (거부 확인)"],
    hints=["공식 문서: 공통 스냅샷이 삭제되어 update 가 실패한 경우가 resync 의 대표 용도입니다.", "resync 는 대상에서 공통 스냅샷 이후 데이터를 잃을 수 있습니다."],
    normal="공통 스냅샷 재설정, Healthy true", risk="resync 는 데이터 손실 가능 -> 확인창, SnapMirror 소유 스냅샷 삭제 금지",
    check=lambda st: [("CALLWAS 관계 복구", rel(st, "CALLWAS")["healthy"] and rel(st, "CALLWAS")["common_snapshot"] is not None, ""),
                      ("resync 실행", ran_ok(st, "snapmirror resync"), ""), ("보존 정책 분석 실행", ran(st, "sim snapshot retention"), "")])

# ====================================================================== B. NAS
lab(id=15, area="B NAS", title="LIF 다운으로 접근 실패 진단", objective="SMB 접근 실패 원인이 LIF 임을 진단하고 복구한다.",
    situation="클라이언트(192.0.2.101, lab_user1)가 ADMINNAS 공유에 접속하지 못합니다.", setup=("nas-lif-down",),
    steps=["sim nas test-access -protocol smb -client-ip 192.0.2.101 -user lab_user1 -share ADMINNAS", "network interface show -vserver NAS",
           "network interface modify -vserver NAS -lif * -status-admin up", "sim nas test-access -protocol smb -client-ip 192.0.2.101 -user lab_user1 -share ADMINNAS",
           "event log show -event *sim.nas*"],
    hints=["test-access 의 첫 FAIL 항목이 원인 계층입니다.", "Status Admin/Oper 가 down/down 인 LIF 를 찾으세요."],
    normal="모든 NAS LIF up/up, ACCESS GRANTED", risk="LIF 를 down 으로 만드는 작업은 서비스 중단",
    check=lambda st: [("NAS LIF 모두 admin up", all(l.get("admin", "up") == "up" for l in st.data["lifs"] if l["vserver"] == "NAS"), ""),
                      ("SMB 접속 성공", evaluate(st, "smb", "192.0.2.101", "lab_user1", "ADMINNAS", None, None, False)[1], "")])

lab(id=16, area="B NAS", title="Export Policy / ACL 오류 진단", objective="NFS/SMB 권한 설정 오류를 찾아 수정하고 변경 전후를 비교한다.",
    situation="NFS 클라이언트가 ADMINNAS 에 접근하지 못하고, SMB 사용자는 쓰기가 거부됩니다.", setup=("nas-export-deny", "nas-share-acl"),
    steps=["sim nas test-access -protocol nfs -client-ip 192.0.2.101 -volume ADMINNAS", "vserver export-policy rule show -policyname lab_nfs",
           "vserver export-policy check-access -vserver NAS -client-ip 192.0.2.101 -volume ADMINNAS -authentication-method sys -protocol nfs3 -access-type read",
           "vserver export-policy rule modify -vserver NAS -policyname lab_nfs -ruleindex 1 -clientmatch 192.0.2.0/24",
           "sim nas test-access -protocol smb -client-ip 192.0.2.101 -user lab_user1 -share ADMINNAS -write", "vserver cifs share access-control show -share ADMINNAS",
           "vserver cifs share access-control create -vserver NAS -share ADMINNAS -user-or-group LAB\\NAS-Users -permission Change", "event log show -event *sim.nas*"],
    hints=["clientmatch 가 클라이언트 대역과 일치하는지 확인하세요.", "SMB 는 사용자의 그룹과 ACL 항목이 맞아야 합니다."],
    normal="NFS/SMB 모두 ACCESS GRANTED", risk="clientmatch 를 0.0.0.0/0 으로 넓히는 식의 과도한 허용 금지",
    check=lambda st: [("NFS 접근 성공", evaluate(st, "nfs", "192.0.2.101", None, None, "ADMINNAS", None, False)[1], ""),
                      ("SMB 쓰기 성공", evaluate(st, "smb", "192.0.2.101", "lab_user1", "ADMINNAS", None, None, True)[1], ""),
                      ("규칙/ACL 변경 이벤트", bool(ev_since(st, "sim.nas.export.rule.modified")) and bool(ev_since(st, "sim.nas.share.acl.modified")), "")])

lab(id=17, area="B NAS", title="AD 연결 실패 분석", objective="DNS 설정 오류로 인한 AD 연결 실패를 진단·복구한다.",
    situation="SMB 접속이 모두 실패하고 도메인 계정 로그인도 안 됩니다.", setup=("ad-unreachable",),
    steps=["vserver cifs show", "vserver services name-service dns show", "vserver cifs domain discovered-servers show", "sim security ext-auth show",
           "sim nas test-access -protocol smb -client-ip 192.0.2.101 -user lab_user1 -share ADMINNAS",
           "vserver services name-service dns modify -vserver NAS -name-servers 192.0.2.53", "sim nas test-access -protocol smb -client-ip 192.0.2.101 -user lab_user1 -share ADMINNAS"],
    hints=["discovered-servers show 에서 unreachable 인 주소를 보세요.", "정상 DC/DNS 는 192.0.2.53 입니다(더미)."],
    normal="AD Status connected, ACCESS GRANTED", risk="DNS 를 임의 변경하면 다른 서비스에 영향",
    check=lambda st: [("AD 연결 복구", ad_ok(st), ""), ("SMB 접속 성공", evaluate(st, "smb", "192.0.2.101", "lab_user1", "ADMINNAS", None, None, False)[1], "")])

# ====================================================================== C. 성능
lab(id=18, area="C 성능", title="지연시간 급증과 병목 후보 구분", objective="지연 급증 볼륨의 병목 후보(노드/aggr/QoS)를 구분하고 조치 전후를 비교한다.",
    situation="aggr2 의 여러 볼륨 지연이 갑자기 증가했습니다. (SAMPLE DATA)", setup=("perf-latency-spike",),
    steps=["sim perf summary", "sim perf analyze REC", "sim perf history FAXTRANSNAS -last 6", "qos statistics volume performance show",
           "qos policy-group create -policy-group pg_fax -vserver NAS -max-throughput 6000iops",
           "volume modify -vserver NAS -volume FAXTRANSNAS -qos-policy-group pg_fax", "sim perf summary"],
    hints=["IOPS 가 가장 크게 증가한 볼륨은 무엇입니까?", "근거 없이 원인을 단정하지 말고 analyze 의 추가 점검 항목을 확인하세요."],
    normal="피해 볼륨 지연 10ms 미만, 노드 CPU/aggr 사용률 기준 이내 (QoS 로 제한한 볼륨 자체는 QoS 대기로 느려질 수 있음)", risk="운영에서는 QoS 상한이 정상 업무를 막을 수 있으므로 영향 검토 후 적용",
    check=lambda st: [("피해 볼륨 지연 정상화 (제한 대상 제외)", lat_ok(st, exclude=("FAXTRANSNAS",)), ""), ("FAXTRANSNAS 에 QoS 적용", st.data["perf"]["volumes"]["FAXTRANSNAS"]["qos"] == "pg_fax", ""),
                      ("analyze 실행", ran(st, "sim perf analyze"), "")])

lab(id=19, area="C 성능", title="QoS 제한에 의한 성능 저하", objective="QoS 상한 때문에 느려졌음을 확인하고 조정한다.",
    situation="cloud 볼륨이 느려졌습니다 (노드 CPU/aggr 은 여유).", setup=("perf-qos-throttle",),
    steps=["sim perf summary", "sim perf analyze cloud", "qos policy-group show", "qos statistics volume latency show -volume cloud",
           "qos policy-group modify -policy-group pg_cloud -max-throughput 6000iops", "sim perf history cloud -last 4"],
    hints=["QoS Max Wait 가 지연의 대부분입니까?"], normal="THROTTLED 없음, cloud 지연 10ms 미만", risk="상한을 INF 로 무제한 해제하기 전 다른 워크로드 영향 검토",
    check=lambda st: [("cloud 지연 정상", lat_ok(st), ""), ("pg_cloud 상한이 요구 IOPS 이상", next(p for p in st.data["perf"]["qos_policies"] if p["name"] == "pg_cloud")["max_iops"] >= 3200, "")])

# ====================================================================== D. 보안
lab(id=20, area="D 보안", title="계정/역할/권한 부족/감사 로그/로그인 실패", objective="권한 변경 전후를 비교하고 로그인 실패를 분석한다.",
    situation="svc_monitor 계정이 외부 IP 의 반복 로그인 실패로 잠겼습니다.", setup=("login-brute-force",),
    steps=["security login show", "security login role show", "sim security failed-logins", "sim security run-as lab_ops",
           "volume size -vserver NAS -volume CATANAS -new-size +10g   (권한 부족 확인)", "sim security run-as admin", "sim security audit show -result denied",
           "security login unlock -username svc_monitor", "security login show -user-or-group-name lab_ops",
           "security login modify -user-or-group-name lab_ops -role backup-ops", "sim security run-as lab_ops", "snapmirror update -destination-path NAS_DR:ADMINNAS_dst"],
    hints=["failed-logins 의 Client 열이 198.51.100.77 인 항목을 보세요.", "readonly 역할은 show 계열만 허용됩니다."],
    normal="잠긴 계정 없음, 권한이 업무에 필요한 최소 범위", risk="역할을 admin 으로 올리는 변경은 확인창과 승인 필요",
    check=lambda st: [("svc_monitor 잠금 해제", not next(u for u in st.data["security"]["users"] if u["name"] == "svc_monitor")["locked"], ""),
                      ("권한 부족 거부 기록", any(a["result"] == "denied" for a in st.data["audit"] if a["time"] >= (st.data["lab"] or {}).get("started", "")), ""),
                      ("lab_ops 역할 변경", next(u for u in st.data["security"]["users"] if u["name"] == "lab_ops")["role"] != "readonly", "")])

lab(id=21, area="D 보안", title="인증서 만료 경고와 외부 인증 장애", objective="인증서를 교체하고 외부(AD) 인증 장애를 해결한다.",
    situation="NAS-CIFS 인증서가 12일 뒤 만료되고 도메인 계정 로그인이 실패합니다.", setup=("cert-expiring", "ad-unreachable"),
    steps=["security certificate show", "system health alert show", "security certificate create -vserver NAS -common-name NAS-CIFS.lab.example.local -type server -expire-days 365",
           "security certificate show -vserver NAS", "security ssl modify -vserver NAS -common-name NAS-CIFS.lab.example.local -serial <새 serial>",
           "sim security ext-auth show", "sim security run-as LAB\\storage-admins   (실패 확인)", "vserver services name-service dns modify -vserver NAS -name-servers 192.0.2.53",
           "sim security run-as LAB\\storage-admins"],
    hints=["새 인증서는 생성만으로 활성화되지 않습니다(ssl modify).", "외부 인증 장애의 원인은 실습 17 과 같은 계층입니다."],
    normal="CertificateExpiringAlert 없음, AD connected", risk="활성 인증서 삭제는 TLS 클라이언트 장애 유발",
    check=lambda st: [("인증서 만료 경고 해소", not {"CertificateExpiringAlert", "CertificateExpiredAlert"} & alert_ids(st), ""), ("외부 인증 복구", ad_ok(st), "")])

# ====================================================================== E. 하드웨어
lab(id=22, area="E 하드웨어", title="PSU 장애 + 팬 고장/온도 상승", objective="전원 이중화 저하와 냉각 문제를 진단하고 현장 조치 후 해소를 확인한다.",
    situation="FAS8300-01 에서 PSU2 장애, FAN2 장애, CPU 온도 88C 경보.", setup=("hw-psu-fail", "hw-fan-fail"),
    steps=["system health subsystem show", "system health alert show", "system node environment sensors show -node FAS8300-01",
           "sim sp sensors -node FAS8300-01", "sim sp events -node FAS8300-01", "sim hw field-action -node FAS8300-01 -component PSU2 -action replace",
           "sim hw field-action -node FAS8300-01 -component FAN2 -action reseat   (효과 없음 확인)", "sim hw field-action -node FAS8300-01 -component FAN2 -action replace",
           "system health alert show"],
    hints=["물리 교체는 CLI 로 해결되지 않습니다 -- field-action 은 현장 작업 기록입니다.", "팬 교체 후 온도 센서 값이 내려옵니다."],
    normal="Environment ok, 환경 알림 없음", risk="온도 경고 중 부하 증가 금지, 전원 이중화 저하 중 추가 작업 금지",
    check=lambda st: [("하드웨어 알림 해소", not hw_alerts(st), ""), ("Environment ok", st.data["subsystems"]["Environment"] == "ok", ""),
                      ("센서/SP 확인", ran(st, "system node environment sensors show") and ran(st, "sim sp"), "")])

lab(id=23, area="E 하드웨어", title="NVMEM 배터리 / DIMM ECC 경보", objective="메모리/NVMEM 경보를 분석하고 조치 후 해소를 확인한다.",
    situation="FAS8300-02 NVMEM 배터리 18%, FAS8300-01 DIMM-B1 ECC 오류 1240건.", setup=("hw-nvmem-low", "hw-dimm-ecc"),
    steps=["system health alert show", "system node environment sensors show -type nvmem", "sim hw dimm", "event log show -event *sim.hw*",
           "sim hw field-action -node FAS8300-02 -component NVMEM -action replace", "sim hw field-action -node FAS8300-01 -component DIMM-B1 -action replace",
           "system health subsystem show"],
    hints=["NVMEM 경보 중 노드 재부팅은 위험합니다.", "DIMM 명령은 이 시뮬레이터의 학습 모델입니다(실제 명령 미검증)."],
    normal="Memory ok", risk="NVMEM/DIMM 경보 중 임의 재부팅 금지 -> 지원센터 에스컬레이션",
    check=lambda st: [("Memory 알림 해소", not ({"NVMEMBatteryLowAlert", "DIMMECCAlert"} & alert_ids(st)), ""), ("Memory ok", st.data["subsystems"]["Memory"] == "ok", "")])

lab(id=24, area="E 하드웨어", title="쉘프 IOM 오프라인 + SFP 링크 다운 + SP 관리망", objective="경로 이중화 상실, 포트 다운, SP 문제를 각각 진단·복구한다.",
    situation="쉘프 1.1 IOM B 오프라인(single-path), FAS8300-01 a0b SFP 신호 소실, SP 네트워크 알림.", setup=("hw-iom-offline", "hw-sfp-fail"),
    steps=["storage shelf show", "system health alert show", "network port show -node FAS8300-01", "sim hw sfp -node FAS8300-01", "network interface show -vserver NAS",
           "sim sp events -node FAS8300-01", "system service-processor network show", "sim hw field-action -node FAS8300-02 -component IOM-B -shelf 1.1 -action reseat",
           "sim hw field-action -node FAS8300-01 -component SFP -port a0b -action replace", "network interface revert -vserver NAS -lif N1_cloud",
           "system service-processor network modify -node FAS8300-01 -address-family IPv4 -dhcp none -ip-address 1.1.1.20 -netmask 255.255.255.0 -gateway 1.1.1.1"],
    hints=["Paths 열이 SINGLE-PATH 이면 남은 경로 하나가 끊기면 디스크 접근이 끊깁니다.", "SFP 교체 후 LIF 는 자동 복귀하지 않습니다."],
    normal="shelf multi-path, 포트 up, LIF 홈, SP 알림 없음", risk="single-path 상태에서 남은 경로 케이블 작업 금지",
    check=lambda st: [("쉘프 multi-path", all(s["iom_a"] == "ok" and s["iom_b"] == "ok" for s in st.data["hw"]["shelves"]), ""),
                      ("포트 링크 복구 + LIF 홈", st.port("FAS8300-01", "a0b")["link"] == "up" and lif_home(lif(st, "N1_cloud")), ""),
                      ("SP 알림 해소", "SPLinkDownAlert" not in alert_ids(st), "")])

# ====================================================================== F. 업그레이드
lab(id=25, area="F 업그레이드", title="사전 점검 실패 -> 차단 -> 조치 -> 승인 -> 모의 실행 -> 검증", objective="점검 실패 시 작업이 중단되고, 조건 충족 후 모의 작업이 진행되는 흐름을 익힌다.",
    situation="SP 알림과 SnapMirror 비정상이 동시에 존재합니다. 호환성은 모두 미검증입니다.", setup=("snapmirror-dest-full",),
    steps=["cluster image show", "cluster image package show-repository", "sim upgrade compat", "cluster image validate -version 9.99.1P1   (blocking 실패 확인)",
           "cluster image update -version 9.99.1P1   (차단 확인)", "(조치) SP 설정 / SnapMirror 대상 볼륨 확장 + update", "cluster image validate -version 9.99.1P1",
           "sim change approve -ticket CHG-1001 -reason test   (compat 미검증으로 거부)", "sim change approve -ticket CHG-1001 -reason test -compat-checked true",
           "cluster image update -version 9.99.1P1 -estimate-only true", "cluster image update -version 9.99.1P1", "sim upgrade verify", "version"],
    hints=["Major 알림과 SnapMirror 건강은 blocking 항목입니다.", "호환성은 시뮬레이터가 판정하지 않습니다 -- 문서 확인 후 -compat-checked true."],
    normal="validate blocking 0건, verify 전부 PASS", risk="blocking 실패 시 작업 중단, 호환성 미확인 상태 승인 금지, 모의 실행임을 잊지 말 것",
    check=lambda st: [("사전 점검 blocking 해소", not upgrade_cmd.blocking_failures(upgrade_cmd.run_prechecks(st)), ""),
                      ("모의 업그레이드 완료", st.data["upgrade"]["state"] == "mock-complete", ""), ("차단 기록(실패한 update 시도)", bool(ev_since(st, "sim.upgrade.blocked")), "")])

lab(id=26, area="F 업그레이드", title="사후 검증 실패 -> 롤백/에스컬레이션 판단", objective="모의 업그레이드 후 이상을 발견하고 조치 또는 에스컬레이션을 판단한다.",
    situation="사전 점검은 통과(경고만)하지만, 모의 업그레이드 직후 NAS01 이 홈을 이탈하고 SnapMirror 가 비정상이 됩니다.", setup=("upgrade-post-failure",), setup_fn=prepare_upgrade_ready,
    steps=["cluster image validate -version 9.99.1P1", "sim change approve -ticket CHG-2002 -reason test -compat-checked true", "cluster image update -version 9.99.1P1",
           "sim upgrade verify   (FAIL 확인)", "sim upgrade rollback-guide", "network interface revert -vserver NAS -lif NAS01",
           "snapmirror update -destination-path NAS_DR:ADMINNAS_dst", "snapmirror resync -destination-path NAS_DR:ADMINNAS_dst   (update 실패 시)", "sim upgrade verify"],
    hints=["복구 가능한 항목과 원인 불명 항목을 분리하세요.", "서비스 영향이 지속되면 임의 되돌리기보다 지원센터에 에스컬레이션합니다."],
    normal="verify 전부 PASS 또는 에스컬레이션 근거 정리", risk="원인 불명 상태에서 임의 revert 금지",
    check=lambda st: [("모의 업그레이드 수행", st.data["upgrade"]["state"] == "mock-complete", ""), ("NAS01 홈 복귀", lif_home(lif(st, "NAS01")), ""),
                      ("SnapMirror 정상", all(r["healthy"] for r in st.data["snapmirror"]["relationships"]), ""), ("롤백 가이드 확인", ran(st, "sim upgrade rollback-guide"), "")])

# ====================================================================== G. 라이선스 / AutoSupport / 백업
lab(id=27, area="G 라이선스/ASUP", title="라이선스 만료와 AutoSupport 전송 실패", objective="기능 사용 불가 원인과 AutoSupport 실패 원인을 분석·복구한다.",
    situation="SnapMirror update 가 실패하고 AutoSupport 전송도 실패합니다.", setup=("license-expired", "asup-transport-fail"),
    steps=["system license show", "system license show-status", "snapmirror update -destination-path NAS_DR:ADMINNAS_dst   (라이선스로 실패)",
           "system license add -license-code DUMMY-SnapMirror-0001", "system node autosupport show", "system node autosupport history show",
           "system node autosupport invoke -node * -type test   (실패)", "system node autosupport modify -node * -mail-hosts mail.example.local",
           "system node autosupport invoke -node * -type test"],
    hints=["실제 라이선스 키를 입력하지 마세요 -- DUMMY- 코드만 허용됩니다.", "history 의 status 열과 Mail Hosts 를 비교하세요."],
    normal="SnapMirror licensed, AutoSupport Delivery OK", risk="실제 라이선스 키 입력 금지(로그/이력에 마스킹되지만 입력 자체를 피하세요)",
    check=lambda st: [("SnapMirror 라이선스 유효", next(l for l in st.data["licenses"] if l["package"] == "SnapMirror")["expiration"] is None, ""),
                      ("AutoSupport 최근 전송 성공", sorted(st.data["autosupport"]["history"], key=lambda h: h["last_update"])[-1]["status"] == "sent-successful", "")])

lab(id=28, area="G 백업", title="백업 누락/오래됨 탐지와 복구 전 체크리스트", objective="오래된 백업과 손상 백업을 찾아 정리하고 복구 전 체크리스트를 수행한다.",
    situation="최근 백업이 9일 전이고 가장 최근 cluster 백업의 무결성 검사가 실패합니다.", setup=("backup-stale", "backup-corrupt"),
    steps=["system configuration backup show", "sim backup audit", "sim backup verify <이름>", "system configuration backup create -node FAS8300-01 -backup-name FAS8300.manual.lab.7z -backup-type cluster",
           "system configuration backup delete -node FAS8300-01 -backup <손상 백업 이름>", "sim backup audit", "sim backup restore-checklist FAS8300.manual.lab.7z"],
    hints=["create 는 모의 메타데이터만 만듭니다(실제 파일 없음).", "복원 절차 확인 항목은 MANUAL 로 남습니다."],
    normal="audit 전부 PASS, checklist 에 FAIL 없음", risk="손상 백업을 유일한 백업인 채로 삭제 금지",
    check=lambda st: [("무결성 FAIL 없음", all(b["integrity"] == "ok" for b in st.data["backups"]), ""), ("최근 cluster 백업 24시간 이내", _latest_cluster_recent(st), ""),
                      ("복구 전 체크리스트 실행", ran(st, "sim backup restore-checklist"), "")])


def _mins_ago(st, m):
    from datetime import timedelta
    return (datetime.now() - timedelta(minutes=m)).strftime(ISO)


def _latest_cluster_recent(st):
    from datetime import timedelta
    cl = [b for b in st.data["backups"] if b["type"] == "cluster"]
    return bool(cl) and max(b["created"] for b in cl) >= (datetime.now() - timedelta(hours=24)).strftime(ISO)


def start(st, number):
    """초기화 + 장애 주입 + 실습 상태 기록 (명령 모듈에서 호출)."""
    L = LABS[number]
    st.reset()
    for name in L.setup:
        faults.inject(st, name)
    if L.setup_fn:
        L.setup_fn(st)
    st.sync_health()
    st.data["lab"] = {"id": number, "started": datetime.now().strftime(ISO), "hints": 0}
    st.save()
    return L
