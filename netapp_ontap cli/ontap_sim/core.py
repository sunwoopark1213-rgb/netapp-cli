"""공통 타입, 명령어 레지스트리, 출력 헬퍼."""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from typing import Callable, Optional

PRIV_RANK = {"admin": 0, "advanced": 1, "diagnostic": 2}


class CliError(Exception):
    """'Error: ...' 형태로 출력되는 명령 오류."""


class ExitShell(Exception):
    """세션 종료 신호 (exit / logout)."""


@dataclass(frozen=True)
class Opt:
    """명령어 옵션 정의. name 은 앞의 '-' 를 뗀 이름 (예: 'container-type')."""
    name: str
    help: str = ""
    metavar: str = "<text>"
    choices: tuple = ()      # 허용 값 목록 (접두어 매칭 지원)
    flag: bool = False       # -force 처럼 값 없는 옵션
    multi: bool = False      # a|b 형태의 다중 값 허용
    required: bool = False


@dataclass(frozen=True)
class Command:
    path: tuple
    handler: Callable
    options: tuple = ()
    positional: Optional[str] = None   # 옵션 이름 없이 첫 값으로 받을 옵션
    privilege: str = "admin"
    help: str = ""
    mutating: bool = False             # True 면 실행 후 상태를 파일에 저장
    kind: str = "ontap"                # ontap=문서로 확인된 실제 명령 / approx=실제 명령이나 옵션·출력 근사 / sim=시뮬레이터 전용


TREE: dict = {}

# 디렉터리(중간 단계) 설명: '?' 도움말에 쓰임
DIR_HELP = {
    "storage": "Manage physical storage, including disks, aggregates, and failover",
    "storage disk": "Manage physical disks",
    "storage aggregate": "Manage aggregates",
    "storage failover": "Manage storage failover (HA takeover/giveback)",
    "network": "Manage physical and virtual network connections",
    "network interface": "Manage logical interfaces (LIFs)",
    "system": "The system directory",
    "system health": "Display system health information",
    "system health alert": "Manage health monitor alerts",
    "system health subsystem": "Display subsystem health",
    "system service-processor": "Manage the Service Processor (SP)",
    "system service-processor network": "Manage SP network configuration",
    "cluster": "Manage the cluster",
    "cluster ha": "Manage high-availability configuration",
    "event": "Manage system events",
    "event log": "Display the event log",
    "volume": "Manage virtual storage, including volumes",
    "debug": "Simulator-only helpers (diagnostic privilege)",
    "debug sim": "Reset / fault-injection helpers for practice",
    "snapmirror": "Manage SnapMirror relationships",
    "snapmirror policy": "Manage SnapMirror policies",
    "volume snapshot": "Manage volume snapshots",
    "volume snapshot policy": "Manage snapshot policies",
    "vserver": "Manage Vservers (SVMs)",
    "vserver cifs": "Manage CIFS/SMB servers",
    "vserver cifs share": "Manage SMB shares",
    "vserver cifs share access-control": "Manage SMB share ACLs",
    "vserver cifs domain": "Manage CIFS domain configuration",
    "vserver cifs domain discovered-servers": "Show discovered domain controllers",
    "vserver nfs": "Manage NFS servers",
    "vserver export-policy": "Manage export policies",
    "vserver export-policy rule": "Manage export policy rules",
    "vserver services": "Vserver services",
    "vserver services name-service": "Name service configuration",
    "vserver services name-service dns": "DNS configuration",
    "qos": "QoS (Storage Quality of Service)",
    "qos policy-group": "Manage QoS policy groups",
    "qos statistics": "QoS statistics",
    "qos statistics volume": "QoS volume statistics",
    "qos statistics volume performance": "Volume performance",
    "qos statistics volume latency": "Volume latency",
    "security": "Security configuration",
    "security login": "Manage login methods",
    "security login role": "Manage roles",
    "security certificate": "Manage certificates",
    "security ssl": "SSL configuration",
    "storage shelf": "Manage disk shelves",
    "system node": "Manage nodes",
    "system node environment": "Environment information",
    "system node environment sensors": "Environmental sensors",
    "system node autosupport": "AutoSupport (simulated)",
    "system node autosupport history": "AutoSupport message history",
    "system license": "Manage licenses (DUMMY codes only)",
    "system configuration": "Configuration management",
    "system configuration backup": "Configuration backup (simulated metadata)",
    "cluster image": "Cluster software image / update (simulated)",
    "cluster image package": "Software package repository",
    "sim": "SIMULATOR-ONLY tools (not real ONTAP commands)",
    "sim nas": "NAS access test (simulated)",
    "sim perf": "Performance views (SAMPLE DATA)",
    "sim security": "Security training tools",
    "sim hw": "Hardware field actions / views (training model)",
    "sim sp": "Service Processor views (SP shell items, not ONTAP CLI)",
    "sim snapshot": "Snapshot retention analysis",
    "sim backup": "Config backup checks (simulated)",
    "sim upgrade": "Upgrade verification / guides (simulated)",
    "sim change": "Change approval record (simulated)",
    "lab": "SIMULATOR-ONLY: guided labs (lab start N resets the cluster)",
}


KIND_TAG = {"ontap": "", "approx": "[approx] ", "sim": "[SIM-ONLY] "}


def command(path: str, *, options=(), positional=None, privilege="admin",
            help="", mutating=False, kind="ontap"):
    """@command("storage disk show", options=[...]) 처럼 명령어를 트리에 등록."""
    parts = path.split()

    def deco(fn):
        node = TREE
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = Command(tuple(parts), fn, tuple(options), positional,
                                  privilege, help, mutating, kind)
        return fn

    return deco


# ---------------------------------------------------------------- 헬퍼
def glob_match(value: str, pattern: str) -> bool:
    return fnmatch.fnmatchcase(value.lower(), pattern.lower())


def entries_msg(n: int) -> str:
    return "1 entry was displayed." if n == 1 else f"{n} entries were displayed."


def fmt_gb(gb: float) -> str:
    """GB 값을 TB/GB 문자열로. 예: 5900 -> 5.76TB, 177 -> 177GB"""
    if gb >= 1024:
        return f"{gb / 1024:.2f}TB"
    return f"{int(gb)}GB" if float(gb).is_integer() else f"{gb:.2f}GB"


def disp_width(text: str) -> int:
    """터미널 표시 폭 (한글/전각 문자는 2칸)."""
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in str(text))


def _pad(text, width, align):
    gap = max(0, width - disp_width(text))
    return (" " * gap + str(text)) if align == ">" else (str(text) + " " * gap)


def render_table(cols, rows):
    """cols=[(제목, '<' 또는 '>')], rows=[[값...]] -> (header_lines, row_lines). 폭은 자동 계산."""
    rows = [[str(c) for c in r] for r in rows]
    widths = [max([disp_width(t)] + [disp_width(r[i]) for r in rows]) for i, (t, _) in enumerate(cols)]

    def line(vals):
        return " ".join(_pad(v, w, a) for v, (_, a), w in zip(vals, cols, widths)).rstrip()
    header = [line([t for t, _ in cols]), " ".join("-" * w for w in widths)]
    return header, [line(r) for r in rows]


_LICENSE_RE = None


def redact(line: str) -> str:
    """-license-code 값이 로그/이력/감사로그에 남지 않도록 마스킹 (DUMMY- 코드는 그대로 둠)."""
    import re
    return re.sub(r"(-license-code\s+)(?!DUMMY-)(\S+)", r"\1***REDACTED***", line, flags=re.I)


def parse_iso(s):
    from datetime import datetime
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


def ago(s, now=None):
    """ISO 시각 -> '3d 04:12' 형태의 경과 시간 문자열."""
    from datetime import datetime
    delta = (now or datetime.now()) - parse_iso(s)
    sec = max(0, int(delta.total_seconds()))
    return f"{sec // 86400}d {sec % 86400 // 3600:02}:{sec % 3600 // 60:02}"
