"""A. 데이터 보호: snapmirror / volume snapshot policy / volume modify / sim snapshot retention.

복제는 모의 처리입니다. 실제 데이터 복제나 DR 전환(break/failover)을 수행하지 않습니다.
"""
from __future__ import annotations

from datetime import datetime

from .. import faults, perf
from ..core import CliError, Opt, ago, command, entries_msg, glob_match, render_table

ISO = "%Y-%m-%d %H:%M:%S"
DST = Opt("destination-path", "Destination Path", "<path>")


def _rels(sh, o):
    out = []
    for r in sh.state.data["snapmirror"]["relationships"]:
        if "destination-path" in o and not glob_match(r["dst"], o["destination-path"]):
            continue
        if "source-path" in o and not glob_match(r["src"], o["source-path"]):
            continue
        if "policy" in o and not glob_match(r["policy"], o["policy"]):
            continue
        if "healthy" in o and str(r["healthy"]).lower() != o["healthy"]:
            continue
        out.append(r)
    return out


def _one(sh, o):
    if "destination-path" not in o:
        raise CliError("missing parameter(s): -destination-path")
    hits = [r for r in sh.state.data["snapmirror"]["relationships"] if r["dst"].lower() == o["destination-path"].lower()]
    if not hits:
        raise CliError(f'command failed: SnapMirror relationship with destination "{o["destination-path"]}" not found.')
    return hits[0]


def _license_ok(st, pkg):
    for l in st.data["licenses"]:
        if l["package"] == pkg:
            return not (l["expiration"] and l["expiration"] < datetime.now().strftime("%Y-%m-%d"))
    return False


def _dst_vol(st, rel):
    vs, name = rel["dst"].split(":")
    return next(v for v in st.data["volumes"] if v["vserver"] == vs and v["name"] == name)


def _src_vol(st, rel):
    vs, name = rel["src"].split(":")
    return next(v for v in st.data["volumes"] if v["vserver"] == vs and v["name"] == name)


# ------------------------------------------------------------------ snapmirror show
@command("snapmirror show", help="Display a list of SnapMirror relationships", options=[
    Opt("destination-path", "Destination Path", "<path>"), Opt("source-path", "Source Path", "<path>"),
    Opt("policy", "SnapMirror Policy", "<sm policy>"),
    Opt("healthy", "Healthy", "<true|false>", choices=("true", "false")),
    Opt("instance", "Show all fields", flag=True)], positional="destination-path")
def sm_show(sh, o):
    rels = _rels(sh, o)
    if not rels:
        sh.write("There are no entries matching your query.")
        return
    if o.get("instance"):
        lines = []
        for r in rels:
            lt = r["last_transfer"]
            kv = [("Source Path", r["src"]), ("Destination Path", r["dst"]), ("Relationship Type", r["type"]),
                  ("Relationship Group Type", "none"), ("SnapMirror Policy", r["policy"]), ("Schedule", r["schedule"]),
                  ("Mirror State", r["state"]), ("Relationship Status", r["status"]),
                  ("Healthy Relationship", str(r["healthy"]).lower()), ("Unhealthy Reason", r["unhealthy_reason"]),
                  ("Lag Time", ago(r["last_success"])), ("Newest Snapshot", r["common_snapshot"] or "-"),
                  ("Pending Changes (GB, sample)", f'{r["pending_gb"]}'), ("Last Transfer Time", lt["time"]),
                  ("Last Transfer Size (GB)", str(lt["size_gb"])), ("Last Transfer Duration (s)", str(lt["duration_s"])),
                  ("Last Transfer Result", lt["result"]), ("Last Transfer Error", lt["error"])]
            lines += [f"{k:>32}: {v}" for k, v in kv] + [""]
        sh.emit(lines[:-1], footer=entries_msg(len(rels)))
        return
    cols = [("Source Path", "<"), ("Type", "<"), ("Destination Path", "<"), ("Mirror State", "<"),
            ("Relationship Status", "<"), ("Healthy", "<"), ("Lag Time", ">")]
    header, rows = render_table(cols, [[r["src"], r["type"], r["dst"], r["state"], r["status"],
                                        str(r["healthy"]).lower(), ago(r["last_success"])] for r in rels])
    sh.emit(rows, header=header, footer=entries_msg(len(rels)))


# ------------------------------------------------------------------ snapmirror update / resync
def _record_success(st, rel, kind):
    now = datetime.now()
    src, dst = _src_vol(st, rel), _dst_vol(st, rel)
    snaps = st.data["snapshots"]
    snaps[:] = [x for x in snaps if not (x["volume"] == src["name"] and x.get("owner") == "snapmirror")]
    new = f"snapmirror.sim-{src['name'].lower()}_{now:%Y-%m-%d_%H%M%S}"
    snaps.append({"vserver": src["vserver"], "volume": src["name"], "name": new, "size_gb": 0.0,
                  "created": now.strftime(ISO), "owner": "snapmirror", "ext": True})
    sent = rel["pending_gb"]
    dst["used_gb"] = round(min(dst["total_gb"], dst["used_gb"] + sent) if kind == "update" else min(dst["total_gb"], src["used_gb"]), 2)
    rel.update(last_success=now.strftime(ISO), healthy=True, unhealthy_reason="-", status="Idle",
               state="Snapmirrored", common_snapshot=new, pending_gb=0.4)
    rel["last_transfer"] = {"time": now.strftime(ISO), "size_gb": sent, "duration_s": 120,
                            "result": "success", "error": "-"}
    st.add_event(st.nodes[1], "INFORMATIONAL", "sim.snapmirror.transfer.completed",
                 f"SnapMirror {kind} of {rel['dst']} completed ({sent} GB).")


@command("snapmirror update", mutating=True, help="Start an incremental transfer (simulated)", options=[
    Opt("destination-path", "Destination Path", "<path>", required=True)], positional="destination-path")
def sm_update(sh, o):
    st = sh.state
    rel = _one(sh, o)
    sh.write(f'Operation is queued: snapmirror update of destination "{rel["dst"]}".')
    err = None
    if not _license_ok(st, "SnapMirror"):
        err = "SnapMirror license is not installed or has expired"
    elif not rel["common_snapshot"]:
        err = "No common snapshot between source and destination; resync required"
    else:
        dst = _dst_vol(st, rel)
        avail = dst["total_gb"] - dst["used_gb"]
        if avail < rel["pending_gb"]:
            err = f"Destination volume out of space (need {rel['pending_gb']} GB, {avail:g} GB available)"
    if err:
        faults._fail_transfer(st, rel, err, hours=None)
        sh.write(f"[SIM] 모의 전송 결과: FAILED - {err}")
        sh.write('[SIM] 확인: "snapmirror show -instance", "event log show -event *snapmirror*"')
        return
    _record_success(st, rel, "update")
    sh.write("[SIM] 모의 전송 결과: SUCCESS (실제 데이터 복제는 수행되지 않았습니다)")


@command("snapmirror resync", mutating=True, help="Re-establish a relationship (simulated)", options=[
    Opt("destination-path", "Destination Path", "<path>", required=True)], positional="destination-path")
def sm_resync(sh, o):
    st = sh.state
    rel = _one(sh, o)
    if not _license_ok(st, "SnapMirror"):
        raise CliError("command failed: SnapMirror license is not installed or has expired.")
    src, dst = _src_vol(st, rel), _dst_vol(st, rel)
    if dst["total_gb"] < src["used_gb"]:
        raise CliError(f'command failed: Destination volume {rel["dst"]} ({dst["total_gb"]} GB) is smaller than '
                       f'the source used space ({src["used_gb"]} GB).')
    if not sh.confirm("Warning: snapmirror resync can cause data loss on the destination volume because it can "
                      "remove snapshot copies newer than the common snapshot."):
        return
    sh.write(f'Operation is queued: snapmirror resync to destination "{rel["dst"]}".')
    rel["pending_gb"] = max(rel["pending_gb"], 1.0)
    _record_success(st, rel, "resync")
    sh.write("[SIM] 모의 resync 완료 (실제 데이터 복제/DR 전환은 수행되지 않았습니다)")


@command("snapmirror policy show", kind="approx", help="Show SnapMirror policies",
         options=[Opt("policy", "Policy Name", "<sm policy>")], positional="policy")
def sm_policy_show(sh, o):
    pols = [p for p in sh.state.data["snapmirror"]["policies"] if glob_match(p["name"], o.get("policy", "*"))]
    if not pols:
        sh.write("There are no entries matching your query.")
        return
    header, rows = render_table([("Policy Name", "<"), ("Type", "<"), ("Rules / Retention", "<")],
                                [[p["name"], p["type"], p["rules"]] for p in pols])
    sh.emit(rows, header=header, footer=entries_msg(len(rows)))


# ------------------------------------------------------------------ snapshot policy / volume modify
@command("volume snapshot policy show", kind="approx", help="Show snapshot policies",
         options=[Opt("policy", "Policy Name", "<snapshot policy>")], positional="policy")
def snap_policy_show(sh, o):
    pols = [p for p in sh.state.data["snap_policies"] if glob_match(p["name"], o.get("policy", "*"))]
    rows = [[p["name"], str(p["enabled"]).lower(),
             ", ".join(f"{s} x{c}" for s, c in p["schedules"]) or "-", p["comment"]] for p in pols]
    header, lines = render_table([("Policy", "<"), ("Enabled", "<"), ("Schedules (keep)", "<"), ("Comment", "<")], rows)
    sh.emit(lines, header=header, footer=entries_msg(len(lines)))


@command("volume modify", mutating=True, kind="approx",
         help="Modify volume attributes (snapshot-policy, export policy, qos-policy-group)", options=[
    Opt("vserver", "Vserver Name", "<vserver name>", required=True),
    Opt("volume", "Volume Name", "<volume name>", required=True),
    Opt("snapshot-policy", "Snapshot Policy", "<snapshot policy>"),
    Opt("policy", "Export Policy", "<text>"),
    Opt("qos-policy-group", "QoS Policy Group (use 'none' to detach)", "<text>")])
def volume_modify(sh, o):
    st = sh.state
    vol = next((v for v in st.data["volumes"] if v["vserver"] == o["vserver"] and v["name"] == o["volume"]), None)
    if vol is None:
        raise CliError(f'command failed: Volume "{o["vserver"]}:{o["volume"]}" not found.')
    if not any(k in o for k in ("snapshot-policy", "policy", "qos-policy-group")):
        raise CliError("missing parameter(s): at least one of -snapshot-policy, -policy, -qos-policy-group")
    if "snapshot-policy" in o:
        if o["snapshot-policy"] not in {p["name"] for p in st.data["snap_policies"]}:
            raise CliError(f'command failed: Snapshot policy "{o["snapshot-policy"]}" does not exist.')
        vol["snap_policy"] = o["snapshot-policy"]
        st.add_event(st.nodes[0], "NOTICE", "sim.snapshot.policy.changed",
                     f'Volume {vol["vserver"]}:{vol["name"]} snapshot policy set to {o["snapshot-policy"]}.')
    if "policy" in o:
        if not any(p["svm"] == vol["vserver"] and p["name"] == o["policy"] for p in st.data["nas"]["export_policies"]):
            raise CliError(f'command failed: Export policy "{o["policy"]}" does not exist in Vserver {vol["vserver"]}.')
        vol["export_policy"] = o["policy"]
        st.add_event(st.nodes[0], "NOTICE", "sim.nas.export.policy.assigned",
                     f'Volume {vol["vserver"]}:{vol["name"]} export policy set to {o["policy"]}.')
    if "qos-policy-group" in o:
        pf = st.data["perf"]["volumes"].get(vol["name"])
        if pf is None:
            raise CliError(f'command failed: Volume {vol["name"]} is not part of the performance sample data set.')
        name = o["qos-policy-group"]
        if name.lower() in ("none", "-"):
            pf["qos"] = None
        elif any(p["name"] == name for p in st.data["perf"]["qos_policies"]):
            pf["qos"] = name
        else:
            raise CliError(f'command failed: QoS policy group "{name}" does not exist.')
        st.add_event(st.nodes[0], "NOTICE", "sim.qos.volume.assigned",
                     f'Volume {vol["name"]} QoS policy group set to {pf["qos"] or "none"}.')
        perf.record(st)


# ------------------------------------------------------------------ sim snapshot retention
def _label(name):
    for lab in ("hourly", "daily", "weekly", "monthly"):
        if name.startswith(lab + "."):
            return lab
    return "snapmirror" if name.startswith("snapmirror.") else "manual"


@command("sim snapshot retention", kind="sim", help="Analyze snapshots against the snapshot policy (analysis only)",
         options=[Opt("vserver", "Vserver", "<vserver>"), Opt("volume", "Volume", "<volume>", required=True)],
         positional="volume")
def sim_retention(sh, o):
    st = sh.state
    vols = [v for v in st.data["volumes"] if glob_match(v["name"], o["volume"]) and glob_match(v["vserver"], o.get("vserver", "*"))]
    if not vols:
        raise CliError(f'command failed: Volume "{o["volume"]}" not found.')
    rows = []
    for v in vols:
        pol = next((p for p in st.data["snap_policies"] if p["name"] == v.get("snap_policy", "none")), None)
        keep = {s: c for s, c in pol["schedules"]} if pol else {}
        snaps = sorted([x for x in st.data["snapshots"] if x["vserver"] == v["vserver"] and x["volume"] == v["name"]],
                       key=lambda x: x["created"], reverse=True)
        seen = {}
        for x in snaps:
            lab = _label(x["name"])
            seen[lab] = seen.get(lab, 0) + 1
            if x.get("owner") == "snapmirror":
                verdict = "PROTECTED (SnapMirror 사용 중, 삭제 금지)"
            elif lab in keep and seen[lab] <= keep[lab]:
                verdict = "KEEP (정책 보존 범위)"
            elif lab in keep:
                verdict = "CANDIDATE (정책 보존 개수 초과)"
            else:
                verdict = "REVIEW (정책 외 스냅샷, 담당자 확인)"
            rows.append([f'{v["vserver"]}:{v["name"]}', v.get("snap_policy", "none"), x["name"], lab, verdict])
    header, lines = render_table([("Volume", "<"), ("Policy", "<"), ("Snapshot", "<"), ("Label", "<"), ("Analysis", "<")], rows)
    sh.emit(lines, header=header)
    sh.write("[SIM] 분석 전용입니다. 삭제는 백업/DR 의존성 확인 후 `volume snapshot delete` 로 직접 수행하세요.")
