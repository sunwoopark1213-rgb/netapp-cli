"""명령어 모듈을 import 하면 @command 데코레이터가 TREE 에 자동 등록됩니다.
새 명령어 파일을 만들면 아래에 이름을 추가하세요."""
from . import (cluster, dataprotect, debug, event, hardware, lab, licensing, nas,  # noqa: F401
               network, performance, security, session, storage, system, upgrade, volume)


# ---------------------------------------------------------------------------
# 명령 종류(kind) 표시의 단일 기준.
#   ontap  : 이름과 주요 옵션을 '업로드한 로그' 또는 'NetApp 공식 CLI 문서(조사 결과)'에서 확인한 실제 명령
#            (출력 형식/오류 문구는 어느 경우든 시뮬레이터 근사)
#   approx : 실제 ONTAP 에 있는 명령으로 알려졌으나 이번 조사에서 개별 확인하지 못했거나 옵션을 단순화한 명령
#   sim    : 시뮬레이터 전용 (실제 ONTAP 에 없음)
# 아래 VERIFIED 에 없는 'ontap' 명령은 자동으로 'approx' 로 내려갑니다.
# ---------------------------------------------------------------------------
from ..core import TREE  # noqa: E402

VERIFIED = {
    # 업로드한 MobaXterm 로그에서 사용된 명령
    "storage disk show": "uploaded log", "storage disk assign": "uploaded log",
    "storage aggregate show": "uploaded log", "df": "uploaded log", "network interface show": "uploaded log",
    "storage failover show": "uploaded log", "cluster ha show": "uploaded log",
    "system health alert show": "uploaded log", "system health subsystem show": "uploaded log",
    "event log show": "uploaded log", "set": "uploaded log",
    # NetApp 공식 CLI 문서 (docs.netapp.com/us-en/ontap-cli) 에서 명령 페이지/목록 확인
    "snapmirror show": "ONTAP CLI ref (snapmirror-show)", "snapmirror resync": "ONTAP CLI ref (snapmirror-resync)",
    "vserver export-policy check-access": "ONTAP CLI ref (vserver-export-policy-check-access)",
    "qos policy-group show": "ONTAP CLI ref (qos commands)", "qos policy-group modify": "ONTAP CLI ref (qos commands)",
    "qos policy-group create": "ONTAP CLI ref (qos commands)",
    "qos statistics volume performance show": "ONTAP CLI ref (qos statistics commands)",
    "qos statistics volume latency show": "ONTAP CLI ref (qos statistics commands)",
    "security login show": "ONTAP CLI ref (security-login-show)",
    "security certificate show": "ONTAP CLI ref (security-certificate-show)",
    "storage shelf show": "ONTAP CLI ref (storage-shelf-show)",
    "system node environment sensors show": "ONTAP CLI ref (system-node-environment-sensors-show)",
    "cluster image validate": "ONTAP CLI ref (cluster-image-validate)",
    "cluster image update": "ONTAP upgrade docs (automated upgrade task)",
}
# exit/logout/top/up/history/rows 등 기본 셸 명령: 개별 문서 확인은 하지 않았지만 ONTAP CLI 의 기본 기능
BUILTIN = {"exit", "logout", "top", "up", "history", "rows", "help"}


def _walk(node):
    for v in node.values():
        if isinstance(v, dict):
            yield from _walk(v)
        else:
            yield v


for _c in _walk(TREE):
    if _c.kind == "ontap" and " ".join(_c.path) not in VERIFIED and " ".join(_c.path) not in BUILTIN:
        object.__setattr__(_c, "kind", "approx")
