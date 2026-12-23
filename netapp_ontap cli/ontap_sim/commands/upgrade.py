"""F. ONTAP 업그레이드/패치 사전 점검 (모의).

실제 업그레이드/재부팅/패치 설치를 수행하지 않습니다. 버전 호환성은 판정하지 않고 '미검증' 으로 표시하며,
공식 문서의 자동 검증(cluster image validate) 뒤에도 수동 검증이 필요하다는 점을 그대로 안내합니다.
점검 항목과 임계값은 학습용 모델이며 실제 `cluster image validate` 결과와 다릅니다.
"""
from __future__ import annotations

from datetime import datetime

from ..core import CliError, Opt, ago, command, entries_msg, parse_iso, render_table

ISO = "%Y-%m-%d %H:%M:%S"
MANUAL_NOTE = ("[SIM] 자동 검증이 끝나도 NetApp 공식 문서의 수동 검증(Upgrade ONTAP: what to check before upgrade)과 "
               "Upgrade Advisor(Active IQ) 확인이 별도로 필요합니다.")


def _alerts(st, sev):
    return [a for a in st.data["alerts"] if a["severity"] == sev]


def run_prechecks(st):
    """[(id, 이름, 수준, 상태, 상세)]  수준: blocking/warning/manual,  상태: Passed/FAILED/Warning/미검증"""
    d, out = st.data, []
    add = lambda i, name, level, status, detail: out.append((i, name, level, status, detail))
    bad = [n for n in st.nodes if d["failover"][n]["state"].startswith("Waiting") or d["failover"][n]["state"] == "In takeover"]
    add(1, "노드 상태 / takeover 아님", "blocking", "FAILED" if bad else "Passed", f"takeover 진행 중: {', '.join(bad)}" if bad else "모든 노드 정상")
    ha_ok = d["cluster"]["ha_configured"] and all(d["failover"][n]["possible"] is True for n in st.nodes)
    add(2, "HA 구성 및 takeover 가능", "blocking", "Passed" if ha_ok else "FAILED",
        "HA configured, Possible=true" if ha_ok else f'HA configured={d["cluster"]["ha_configured"]}, '
        + ", ".join(f'{n}:{d["failover"][n]["state"]}' for n in st.nodes))
    major = _alerts(st, "Major")
    add(3, "활성 Major 헬스 알림 없음", "blocking", "FAILED" if major else "Passed",
        ", ".join(f'{a["id"]}({a["resource"]})' for a in major) if major else "Major 알림 없음")
    deg = [a["name"] for a in d["aggregates"] if "degraded" in a["raid"] or a["state"] != "online"]
    add(4, "RAID/Aggregate 정상", "blocking", "FAILED" if deg else "Passed", ", ".join(deg) if deg else "모든 aggregate online, RAID normal")
    broken = [x["name"] for x in d["disks"] if x["container_type"] == "broken"]
    add(5, "고장(broken) 디스크", "warning", "Warning" if broken else "Passed", ", ".join(broken) if broken else "없음")
    hi = [f'{a["name"]}={int((a["size_gb"] - a["avail_gb"]) / a["size_gb"] * 100 + 0.5)}%' for a in d["aggregates"]
          if (a["size_gb"] - a["avail_gb"]) / a["size_gb"] >= 0.90]
    add(6, "Aggregate 사용률 < 90%", "warning", "Warning" if hi else "Passed", ", ".join(hi) if hi else "모두 90% 미만")
    away = [f'{l["vserver"]}:{l["lif"]}' for l in d["lifs"] if (l["current_node"], l["current_port"]) != (l["home_node"], l["home_port"])]
    add(7, "LIF 홈 위치", "warning", "Warning" if away else "Passed", ", ".join(away) if away else "모든 LIF 홈 위치")
    unh = [r["dst"] for r in d["snapmirror"]["relationships"] if not r["healthy"]]
    add(8, "데이터 보호(SnapMirror) 건강", "blocking", "FAILED" if unh else "Passed", ", ".join(unh) if unh else "모든 관계 healthy")
    cl = sorted([b for b in d["backups"] if b["type"] == "cluster"], key=lambda b: b["created"])
    stale = (not cl) or (datetime.now() - parse_iso(cl[-1]["created"])).total_seconds() > 86400
    add(9, "최근 24시간 내 구성 백업", "warning", "Warning" if stale else "Passed", f'마지막 백업 {cl[-1]["created"]}' if cl else "백업 없음")
    asup = [h for h in d["autosupport"]["history"] if h["status"] != "sent-successful"]
    add(10, "AutoSupport 전송 정상", "warning", "Warning" if asup else "Passed", f"실패 {len(asup)}건" if asup else "최근 전송 정상")
    exp = [l["package"] for l in d["licenses"] if l["expiration"] and l["expiration"] < datetime.now().strftime("%Y-%m-%d")]
    add(11, "라이선스 유효", "warning", "Warning" if exp else "Passed", ", ".join(exp) + " 만료" if exp else "만료 없음")
    certs = [a["resource"] for a in d["alerts"] if a["id"].startswith("Certificate")]
    add(12, "인증서 만료 경고 없음", "warning", "Warning" if certs else "Passed", ", ".join(certs) if certs else "없음")
    for c in d["upgrade"]["compat"]:
        add(13, f'호환성: {c["item"]}', "manual", "미검증", c["source"])
    return out


def blocking_failures(results):
    return [r for r in results if r[2] == "blocking" and r[3] == "FAILED"]


def _show_results(sh, results):
    header, lines = render_table([("#", ">"), ("Validation Check", "<"), ("Level", "<"), ("Status", "<"), ("Detail", "<")],
                                 [[r[0], r[1], r[2], r[3], r[4]] for r in results])
    sh.emit(lines, header=header)


def _version_arg(sh, o):
    up = sh.state.data["upgrade"]
    if o["version"] != up["target"] and o["version"] != up["target"].split(" ")[0]:
        raise CliError(f'command failed: Package "{o["version"]}" is not in the package repository. '
                       'Run "cluster image package show-repository".')
    return up


# ------------------------------------------------------------------ 실제 ONTAP 명령 (모의 동작)
@command("cluster image show", help="Display currently running image information (simulated)")
def image_show(sh, o):
    up = sh.state.data["upgrade"]
    header, lines = render_table([("Node", "<"), ("Current Version", "<"), ("Installation Date", "<")],
                                 [[n, up["current"], up.get("installed", "2026-04-02 03:10:00")] for n in sh.state.nodes])
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("cluster image package show-repository", help="Display packages in the repository (DUMMY target)")
def pkg_show(sh, o):
    up = sh.state.data["upgrade"]
    header, lines = render_table([("Package Version", "<"), ("Package Build Time", "<")], [[up["target"], "2026-10-01 00:00:00"]])
    sh.emit(lines, header=header)
    sh.write("[SIM] 목표 버전은 학습용 더미입니다. 실제 버전 존재/호환 여부는 NetApp 공식 문서에서 확인하세요.")


@command("cluster image validate", mutating=True, help="Validate update eligibility (simulated checks)", options=[
    Opt("version", "Update Version", "<text>", required=True),
    Opt("show-validation-details", "Show all validation details", "<true>", choices=("true",))], positional="version")
def image_validate(sh, o):
    st = sh.state
    up = _version_arg(sh, o)
    results = run_prechecks(st)
    fails = blocking_failures(results)
    up["last_validate"] = {"time": datetime.now().strftime(ISO), "version": up["target"], "blocking_failed": len(fails),
                           "warnings": sum(1 for r in results if r[3] == "Warning")}
    up["pre_snapshot"] = {"alerts": sorted(f'{a["id"]}:{a["resource"]}' for a in st.data["alerts"]),
                          "lifs_away": sorted(r[4] for r in results if r[0] == 7 and r[3] == "Warning")}
    _show_results(sh, results)
    st.add_event(st.nodes[0], "NOTICE" if not fails else "ERROR", "sim.upgrade.validate",
                 f'Validation for {up["target"]}: {len(fails)} blocking failure(s), {up["last_validate"]["warnings"]} warning(s).')
    if fails:
        sh.write(f"RESULT: 검증 실패 (blocking {len(fails)}건) -> 업그레이드 작업 중단. 항목을 해결한 뒤 다시 validate 하세요.")
    else:
        sh.write("RESULT: 자동 검증 blocking 항목 없음 (경고/미검증 항목은 수동 확인 필요)")
    sh.write(MANUAL_NOTE)


@command("cluster image update", mutating=True, help="Perform a MOCK update (no real upgrade/reboot)", options=[
    Opt("version", "Update Version", "<text>", required=True),
    Opt("estimate-only", "Only estimate", "<true>", choices=("true",))], positional="version")
def image_update(sh, o):
    st = sh.state
    up = _version_arg(sh, o)
    if o.get("estimate-only"):
        sh.write("[SIM] Update estimate (simulated): 2 nodes, rolling takeover/giveback, ~90 min. 실제 추정치가 아닙니다.")
        return
    if up["state"] == "mock-complete":
        raise CliError("command failed: the (mock) update to this version is already complete.")
    results = run_prechecks(st)
    fails = blocking_failures(results)
    if fails:
        st.add_event(st.nodes[0], "ERROR", "sim.upgrade.blocked", f"Update blocked: {len(fails)} blocking check(s) failed.")
        st.save()
        _show_results(sh, [r for r in results if r in fails])
        raise CliError("command failed: update BLOCKED by failed validation checks. Resolve them and run "
                       '"cluster image validate" again.')
    if not up["last_validate"] or up["last_validate"]["blocking_failed"]:
        raise CliError('command failed: run "cluster image validate -version <v>" successfully before updating.')
    appr = st.data["change"]
    if not appr or not appr.get("compat_checked"):
        raise CliError('command failed: no approved change record (with compatibility checked). '
                       'Use "sim change approve -ticket <id> -reason <text> -compat-checked true".')
    if not sh.confirm("Warning: this performs a MOCK update only. In real ONTAP an update takes nodes through "
                      "takeover/giveback and reboot."):
        return
    up.update(state="mock-complete", previous=up["current"], current=up["target"].split(" ")[0] + " (MOCK)",
              installed=datetime.now().strftime(ISO))
    st.add_event(st.nodes[0], "NOTICE", "sim.upgrade.completed",
                 f'MOCK update to {up["target"]} completed under change {appr["ticket"]} (no software was installed).')
    if up["post_fail"]:
        for l in st.data["lifs"]:
            if l["lif"] == "NAS01":
                l["current_node"], l["current_port"] = st.nodes[1], l["home_port"]
        rel = st.data["snapmirror"]["relationships"][0]
        rel.update(healthy=False, unhealthy_reason="Transfer failed after update: peer connection not re-established (simulated)")
        st.add_event(st.nodes[1], "ERROR", "sim.upgrade.postcheck.failed", "Post-update anomaly: NAS01 not home, SnapMirror unhealthy.")
    sh.write("[SIM] 모의 업그레이드 완료 (실제 소프트웨어 설치/재부팅 없음). 다음: `sim upgrade verify`")


@command("cluster image show-update-progress", help="Display update progress (simulated)")
def image_progress(sh, o):
    up = sh.state.data["upgrade"]
    sh.write(f'Update state: {up["state"]}')
    sh.write(f'Current: {up["current"]}   Target: {up["target"]}')


# ------------------------------------------------------------------ 시뮬레이터 전용
@command("sim upgrade compat", kind="sim", help="Show compatibility items (always 미검증 in the simulator)")
def sim_compat(sh, o):
    header, lines = render_table([("Item", "<"), ("Status", "<"), ("Where to verify", "<")],
                                 [[c["item"], c["status"], c["source"]] for c in sh.state.data["upgrade"]["compat"]])
    sh.emit(lines, header=header)
    sh.write("[SIM] 시뮬레이터는 버전 호환성을 판정하지 않습니다.")


@command("sim change show", kind="sim", help="Show the (simulated) change approval record")
def sim_change_show(sh, o):
    c = sh.state.data["change"]
    if not c:
        sh.write("승인된 변경 기록이 없습니다.")
        return
    for k in ("ticket", "reason", "approved_at", "compat_checked"):
        sh.write(f"{k:>16}: {c[k]}")


@command("sim change approve", kind="sim", mutating=True,
         help="Record a change approval (organizational step; allowed only if validation has no blocking failure)",
         options=[Opt("ticket", "Change ticket id", "<text>", required=True), Opt("reason", "Reason", "<text>", required=True),
                  Opt("compat-checked", "I verified compatibility in NetApp docs/IMT", "<true|false>", choices=("true", "false"))])
def sim_change_approve(sh, o):
    st = sh.state
    up = st.data["upgrade"]
    results = run_prechecks(st)
    fails = blocking_failures(results)
    if not up["last_validate"]:
        raise CliError('command failed: run "cluster image validate" before requesting approval.')
    if fails:
        raise CliError(f'command failed: approval REFUSED - {len(fails)} blocking check(s) still failing: '
                       + ", ".join(r[1] for r in fails))
    if o.get("compat-checked") != "true":
        raise CliError("command failed: approval REFUSED - compatibility is 미검증. Verify with NetApp Hardware Universe / "
                       "Upgrade Advisor / IMT, then retry with -compat-checked true.")
    st.data["change"] = {"ticket": o["ticket"], "reason": o["reason"], "compat_checked": True,
                         "approved_at": datetime.now().strftime(ISO)}
    st.add_event(st.nodes[0], "INFORMATIONAL", "sim.change.approved", f'Change {o["ticket"]} approved (simulated record).')
    sh.write("[SIM] 모의 승인 기록을 저장했습니다 (조직의 실제 변경 승인 절차를 대체하지 않습니다).")


@command("sim change revoke", kind="sim", mutating=True, help="Remove the change approval record")
def sim_change_revoke(sh, o):
    sh.state.data["change"] = None
    sh.write("변경 승인 기록을 삭제했습니다.")


@command("sim upgrade verify", kind="sim", help="Post-update verification checklist (compares with pre-validate snapshot)")
def sim_verify(sh, o):
    st = sh.state
    up = st.data["upgrade"]
    if up["state"] != "mock-complete":
        raise CliError("command failed: no (mock) update has been performed yet.")
    d = st.data
    pre = up.get("pre_snapshot") or {"alerts": []}
    now_alerts = sorted(f'{a["id"]}:{a["resource"]}' for a in d["alerts"])
    new = [a for a in now_alerts if a not in pre["alerts"]]
    away = [f'{l["lif"]}' for l in d["lifs"] if (l["current_node"], l["current_port"]) != (l["home_node"], l["home_port"])]
    unh = [r["dst"] for r in d["snapmirror"]["relationships"] if not r["healthy"]]
    checks = [("목표 버전 반영 (모의)", up["current"].startswith(up["target"].split(" ")[0]), up["current"]),
              ("노드 정상/HA takeover 가능", d["cluster"]["ha_configured"] and all(d["failover"][n]["possible"] is True for n in st.nodes), "storage failover show"),
              ("업그레이드 이전에 없던 신규 알림 없음", not new, ", ".join(new) or "없음"),
              ("LIF 홈 위치 (이전 상태 대비 악화 없음)", len(away) <= len(pre.get("lifs_away", [])), ", ".join(away) or "모두 홈"),
              ("SnapMirror 관계 healthy", not unh, ", ".join(unh) or "모두 healthy")]
    header, lines = render_table([("Post-update check", "<"), ("Result", "<"), ("Detail", "<")],
                                 [[c[0], "PASS" if c[1] else "FAIL", c[2]] for c in checks])
    sh.emit(lines, header=header)
    failed = [c for c in checks if not c[1]]
    if failed:
        sh.write(f"RESULT: 검증 실패 {len(failed)}건 -> `sim upgrade rollback-guide` 로 롤백/에스컬레이션 판단 기준을 확인하세요.")
    else:
        sh.write("RESULT: 모든 사후 검증 항목 통과 (실제 환경에서는 애플리케이션/클라이언트 확인도 필요)")


@command("sim upgrade rollback-guide", kind="sim", help="Rollback / escalation decision guide (text only; no revert is performed)")
def sim_rollback(sh, o):
    st = sh.state
    up = st.data["upgrade"]
    sh.write("[SIM] 롤백/에스컬레이션 판단 가이드 (모의 환경 기준, 실제 롤백은 수행하지 않음)")
    sh.write("1. 사후 검증 실패 항목을 먼저 분리하세요: 설정/복구 가능(LIF revert, SnapMirror update/resync) vs 원인 불명/서비스 영향.")
    sh.write("2. 서비스 영향이 지속되거나 원인이 불명확하면 임의 되돌리기보다 NetApp 지원센터에 에스컬레이션하세요.")
    sh.write("3. 실제 ONTAP 의 revert/downgrade 가능 여부와 절차는 버전별 공식 문서(Revert ONTAP)를 따라야 합니다.")
    sh.write("4. 에스컬레이션 시 첨부: `system node show`, `cluster image show`, `system health alert show`, "
             "`event log show -severity alert|error`, `sim upgrade verify` 결과, 작업 기록(history/세션 로그).")
    sh.write(f'현재 모의 상태: {up["state"]} (current={up["current"]})')
