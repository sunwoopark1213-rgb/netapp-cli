"""docs/COMMAND_MAP.md 자동 생성:  python -m ontap_sim.gen_docs

등록된 명령 트리(TREE)를 읽어 명령별 종류(ontap/approx/sim), 권한, 옵션을 표로 만듭니다.
코드와 문서가 어긋나지 않도록 손으로 쓰지 않고 생성합니다.
"""
from __future__ import annotations

from pathlib import Path

from . import commands
from .core import TREE
from .commands import BUILTIN, VERIFIED

HEADER = """# 명령 지도: 실제 ONTAP 명령 vs 시뮬레이터 전용 명령

> 이 파일은 `python -m ontap_sim.gen_docs` 로 자동 생성됩니다 (직접 수정하지 마세요).

## 분류 기준

| 종류 | 의미 | 운영 장비에 적용 시 |
|---|---|---|
| **ontap** | 이름과 주요 옵션을 업로드한 로그 또는 NetApp 공식 CLI 문서에서 확인한 **실제 명령** | 출력 형식/오류 문구는 시뮬레이터 근사입니다. 해당 ONTAP 버전 문서로 옵션 확인 |
| **approx** | 실제 ONTAP 에 있는 명령으로 알려져 있으나 **이번 조사에서 개별 확인하지 못했거나**, 옵션/동작을 학습용으로 단순화한 명령 | 이름·옵션·출력이 다를 수 있음. 반드시 버전별 문서(`man`, docs.netapp.com) 확인 |
| **sim** | **시뮬레이터 전용**. 실제 ONTAP 에 존재하지 않음 | 운영 장비에서 사용할 수 없음 |

도움말(`?`)에서는 approx 는 `[approx]`, sim 은 `[SIM-ONLY]` 로 표시됩니다.

## 조사로 확인한 근거

- 확인한 공식 문서: NetApp ONTAP CLI reference (`https://docs.netapp.com/us-en/ontap-cli-<버전>/<명령을 - 로 이은 이름>.html`)
  - `snapmirror show`, `snapmirror resync`, `vserver export-policy check-access`, `security login show`,
    `security certificate show`, `storage shelf show`, `system node environment sensors show`, `cluster image validate`
  - QoS: `qos policy-group create/modify/show`, `qos statistics volume performance/latency show`, `volume modify -qos-policy-group`
  - 업그레이드: `cluster image validate/update/show/show-update-progress` (공식 문서는 자동 검증 이후 **수동 검증이 별도로 필요**하다고 안내)
- 조사 중 정정된 사항: AutoSupport 명령은 `system autosupport ...` 가 아니라 **`system node autosupport ...`** 입니다.
- **확인하지 못한 항목 (approx 로 표시)**: 관리 감사 로그 조회 명령(`security audit` 계열의 조회 방식), DIMM/ECC 조회 명령,
  `system chassis/controller fru` 계열, `statistics` 명령군, `vserver cifs ...` / `vserver export-policy rule ...` 세부 옵션,
  `security login role/modify/unlock`, `system license show-status`, `system node autosupport show/modify`, `system configuration backup show/delete`.
  이 항목들은 시뮬레이터 전용(sim)이거나 approx 로만 제공하며, 실제 장비에서는 해당 버전 문서로 확인하세요.
- 이벤트 이름: `sim.` 으로 시작하는 이벤트는 **학습용 이름**입니다 (실제 EMS 이벤트 카탈로그와 무관). `netif.linkDown`, `sp.dhcp.failure`,
  `hm.alert.raised`, `security.invalid.login`, `diskown.*`, `raid.*` 등 기존 이벤트 이름은 업로드 로그 기준입니다.

"""


def _walk(node):
    for k, v in node.items():
        if isinstance(v, dict):
            yield from _walk(v)
        else:
            yield v


def build() -> str:
    rows = {"ontap": [], "approx": [], "sim": []}
    for c in _walk(TREE):
        path = " ".join(c.path)
        opts = ", ".join((f"-{o.name}" + ("*" if o.required else "")) for o in c.options) or "-"
        src = VERIFIED.get(path) or ("기본 셸 명령" if path in BUILTIN else "")
        rows[c.kind].append((path, c.privilege, opts, "yes" if c.mutating else "", src))
    out = [HEADER]
    titles = {"ontap": "## ontap: 실제 ONTAP 명령 (확인됨)", "approx": "## approx: 실제 명령이나 근사/미확인",
              "sim": "## sim: 시뮬레이터 전용"}
    for kind in ("ontap", "approx", "sim"):
        items = sorted(rows[kind])
        out.append(f"{titles[kind]}  ({len(items)}개)\n")
        out.append("| 명령 | 권한 | 옵션 (*=필수) | 상태 변경 | 확인 근거 |\n| --- | --- | --- | --- | --- |")
        for path, priv, opts, mut, src in items:
            out.append(f"| `{path}` | {priv} | {opts} | {mut} | {src} |")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    target = Path(__file__).resolve().parent.parent / "docs" / "COMMAND_MAP.md"
    target.write_text(build(), encoding="utf-8")
    print(f"wrote {target}")
