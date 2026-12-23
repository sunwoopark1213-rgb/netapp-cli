"""가이드 실습: lab list / start / steps / hint / check / info / status.

`lab start N` 은 클러스터를 먼저 초기 상태로 되돌린 뒤 실습 N 의 장애를 주입합니다.
(같은 실습을 계속 진행하는 동안에는 상태가 유지됩니다. 처음부터 다시 하려면 `lab start N` 을 다시 실행)
"""
from __future__ import annotations

import textwrap

from .. import labs
from ..core import CliError, Opt, command, render_table

NUM = Opt("number", "Lab number", "<integer>")


def _current(sh):
    cur = sh.state.data.get("lab")
    if not cur:
        raise CliError('no active lab. Use "lab list" and "lab start <number>".')
    return labs.LABS[cur["id"]], cur


def _wrap(sh, label, text):
    lines = textwrap.wrap(text, 74) or [""]
    sh.write(f"{label}: {lines[0]}")
    for l in lines[1:]:
        sh.write("    " + l)


@command("lab list", kind="sim", help="List guided labs")
def lab_list(sh, o):
    cur = (sh.state.data.get("lab") or {}).get("id")
    header, lines = render_table([("#", ">"), ("Area", "<"), ("Title", "<"), ("Active", "<")],
                                 [[L.id, L.area, L.title, "<== active" if L.id == cur else ""] for L in labs.LABS.values()])
    sh.emit(lines, header=header)
    sh.write("lab start <번호> : 클러스터를 초기화하고 해당 실습을 시작합니다 (이전 실습 내용은 사라집니다).")


@command("lab start", kind="sim", mutating=True, positional="number",
         help="Reset the simulated cluster, inject this lab's faults and start the lab", options=[
    Opt("number", "Lab number", "<integer>", required=True)])
def lab_start(sh, o):
    if not o["number"].isdigit() or int(o["number"]) not in labs.LABS:
        raise CliError(f'command failed: Lab "{o["number"]}" does not exist. Use "lab list".')
    L = labs.start(sh.state, int(o["number"]))
    sh.priv, sh.role, sh.cwd = "admin", "admin", []
    sh.user = "admin"
    sh.write(f"[LAB {L.id}] {L.title}   (영역: {L.area})")
    sh.write("※ 클러스터가 초기 상태로 되돌려진 뒤 이 실습의 장애가 주입되었습니다.")
    _wrap(sh, "목표", L.objective)
    _wrap(sh, "상황", L.situation)
    sh.write('다음: "lab steps" (단계), "lab hint" (힌트), "lab check" (판정), "lab info" (정상 기준/위험 조건)')


@command("lab steps", kind="sim", help="Show the steps of the active lab")
def lab_steps(sh, o):
    L, _ = _current(sh)
    sh.write(f"[LAB {L.id}] {L.title}")
    for i, s in enumerate(L.steps, 1):
        sh.write(f"  {i:>2}. {s}")


@command("lab hint", kind="sim", mutating=True, help="Reveal the next hint of the active lab")
def lab_hint(sh, o):
    L, cur = _current(sh)
    if cur["hints"] >= len(L.hints):
        sh.write("더 이상 힌트가 없습니다. `lab steps` 를 참고하세요.")
        return
    cur["hints"] += 1
    sh.write(f"힌트 {cur['hints']}/{len(L.hints)}: {L.hints[cur['hints'] - 1]}")


@command("lab info", kind="sim", help="Show normal criteria and risk/stop conditions of the active lab")
def lab_info(sh, o):
    L, _ = _current(sh)
    sh.write(f"[LAB {L.id}] {L.title}")
    _wrap(sh, "목표", L.objective)
    _wrap(sh, "시작 상황", L.situation)
    _wrap(sh, "정상 기준", L.normal)
    _wrap(sh, "위험/중단 조건", L.risk)
    sh.write("실제 ONTAP 과의 차이와 운영 장비에서 별도 확인할 사항은 docs/PRACTICE.md 의 해당 실습을 참고하세요.")


@command("lab check", kind="sim", mutating=True, help="Check the active lab against the current cluster state")
def lab_check(sh, o):
    L, cur = _current(sh)
    results = L.check(sh.state)
    header, lines = render_table([("Criterion", "<"), ("Result", "<")], [[d, "PASS" if ok else "FAIL"] for d, ok, _ in results])
    sh.emit(lines, header=header)
    if all(ok for _, ok, _ in results):
        sh.write(f"RESULT: LAB {L.id} COMPLETE (힌트 사용 {cur['hints']}회)")
    else:
        sh.write(f"RESULT: 아직 완료되지 않았습니다 ({sum(1 for _, ok, _ in results if not ok)}개 기준 미충족). `lab hint` 를 사용할 수 있습니다.")


@command("lab status", kind="sim", help="Show the active lab")
def lab_status(sh, o):
    cur = sh.state.data.get("lab")
    if not cur:
        sh.write("활성 실습이 없습니다.")
        return
    L = labs.LABS[cur["id"]]
    sh.write(f"LAB {L.id}: {L.title} (시작 {cur['started']}, 힌트 {cur['hints']}/{len(L.hints)})")
