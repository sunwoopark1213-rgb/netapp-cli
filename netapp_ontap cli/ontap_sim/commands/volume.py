"""volume show / volume size / df."""
from __future__ import annotations

import re

from ..core import CliError, Opt, command, entries_msg, fmt_gb, glob_match

_SIZE = re.compile(r"^([+-]?)(\d+(?:\.\d+)?)([kmgt])b?$", re.I)
_TO_GB = {"k": 1 / 1048576, "m": 1 / 1024, "g": 1, "t": 1024}


def _vols(sh, vserver="*", volume="*", aggr="*"):
    vols = [v for v in sh.state.data["volumes"]
            if glob_match(v["vserver"], vserver) and glob_match(v["name"], volume)
            and glob_match(v["aggr"], aggr)]
    return sorted(vols, key=lambda v: (v["vserver"] == "NAS", v["vserver"], v["name"]))


@command("volume show", positional="volume", help="Display a list of volumes", options=[
    Opt("vserver", "Vserver Name", "<vserver name>"),
    Opt("volume", "Volume Name", "<volume name>"),
    Opt("aggregate", "Aggregate Name", "<aggregate name>"),
])
def volume_show(sh, o):
    vols = _vols(sh, o.get("vserver", "*"), o.get("volume", "*"), o.get("aggregate", "*"))
    if not vols:
        sh.write("There are no entries matching your query.")
        return
    nw = max(12, *(len(v["name"]) for v in vols))
    aw = max(12, *(len(v["aggr"]) for v in vols))
    h = [f"{'Vserver':<10} {'Volume':<{nw}} {'Aggregate':<{aw}} {'State':<7} {'Type':<4} "
         f"{'Size':>9} {'Available':>9} Used%",
         f"{'-' * 10} {'-' * nw} {'-' * aw} {'-' * 7} {'-' * 4} {'-' * 9} {'-' * 9} {'-' * 5}"]
    rows = []
    for v in vols:
        total, used = v["total_gb"], v["used_gb"]
        pct = f"{int(used / total * 100)}%" if total else "0%"
        rows.append(f'{v["vserver"]:<10} {v["name"]:<{nw}} {v["aggr"]:<{aw}} {v["state"]:<7} '
                    f'{v["type"]:<4} {fmt_gb(total):>9} {fmt_gb(total - used):>9} {pct:>5}')
    sh.emit(rows, header=h, footer=entries_msg(len(vols)))


@command("volume size", mutating=True, help="Set or display volume size", options=[
    Opt("vserver", "Vserver Name", "<vserver name>", required=True),
    Opt("volume", "Volume Name", "<volume name>", required=True),
    Opt("new-size", "[+|-]<number>[k|m|g|t]", "<text>"),
])
def volume_size(sh, o):
    st = sh.state
    hits = _vols(sh, o["vserver"], o["volume"])
    if len(hits) != 1:
        raise CliError(f'command failed: Volume "{o["vserver"]}:{o["volume"]}" not found.')
    v = hits[0]
    if "new-size" not in o:
        sh.write(f'vol size: Volume "{v["vserver"]}:{v["name"]}" has size {v["total_gb"]:g}g.')
        return
    m = _SIZE.match(o["new-size"])
    if not m:
        raise CliError(f'invalid value "{o["new-size"]}" for -new-size: use e.g. 500g, +1t, -100g')
    sign, num, unit = m.group(1), float(m.group(2)), m.group(3).lower()
    amount = num * _TO_GB[unit]
    new_total = v["total_gb"] + amount if sign == "+" else v["total_gb"] - amount if sign == "-" else amount
    delta = new_total - v["total_gb"]
    if new_total < v["used_gb"]:
        raise CliError(f'command failed: New size {new_total:g}g is smaller than used space '
                       f'{v["used_gb"]}g.')
    a = st.aggr(v["aggr"])
    if delta > a["avail_gb"]:
        raise CliError(f'command failed: Not enough free space in aggregate {a["name"]}: '
                       f'need {delta:g}g, available {a["avail_gb"]:.0f}g.')
    v["total_gb"] = round(new_total, 2)
    a["avail_gb"] -= delta
    sh.write(f'vol size: Volume "{v["vserver"]}:{v["name"]}" size set to {v["total_gb"]:g}g.')


# ------------------------------------------------------------------ df
@command("df", help="Display file system space usage", options=[
    Opt("k", "Show in kilobytes", flag=True), Opt("m", "Show in megabytes", flag=True),
    Opt("g", "Show in gigabytes", flag=True), Opt("h", "Human readable", flag=True),
])
def df(sh, o):
    def conv(gb):
        if o.get("g"):
            return f"{int(gb)}GB"
        if o.get("m"):
            return f"{int(gb * 1024)}MB"
        if o.get("h"):
            return fmt_gb(gb)
        return str(int(gb * 1048576))                     # 기본: 1K 블록

    rows = []
    for v in sorted(sh.state.data["volumes"], key=lambda v: (v["name"] != "vol0", v["vserver"] if v["name"] == "vol0" else "", v["name"])):
        mount = v["mount"]
        for suffix, total, used, mnt in (
            ("/", v["total_gb"], v["used_gb"], mount),
            ("/.snapshot", v["snap_total_gb"], v["snap_used_gb"], "---" if mount == "---" else mount + "/.snapshot"),
        ):
            cap = f"{int(used / total * 100)}%" if total else "0%"
            rows.append((f'/vol/{v["name"]}{suffix}', conv(total), conv(used), conv(total - used),
                         cap, mnt, v["vserver"]))
    fw = max(10, *(len(r[0]) for r in rows))
    mw = max(10, *(len(r[5]) for r in rows))
    unit_hdr = "kbytes" if not (o.get("g") or o.get("m") or o.get("h")) else "total"
    h1 = f"{'Filesystem':<{fw}} {unit_hdr:>10} {'used':>10} {'avail':>10} {'capacity':>8}  {'Mounted on':<{mw}} Vserver"
    lines = [f"{r[0]:<{fw}} {r[1]:>10} {r[2]:>10} {r[3]:>10} {r[4]:>8}  {r[5]:<{mw}} {r[6]}" for r in rows]
    sh.emit(lines, header=[h1], footer=entries_msg(len(rows)))


# ------------------------------------------------------------------ snapshot
def _snaps(sh, vserver="*", volume="*"):
    return [x for x in sh.state.data["snapshots"]
            if glob_match(x["vserver"], vserver) and glob_match(x["volume"], volume)]


@command("volume snapshot show", help="Display snapshots", options=[
    Opt("vserver", "Vserver Name", "<vserver name>"), Opt("volume", "Volume Name", "<volume name>")])
def snapshot_show(sh, o):
    snaps = _snaps(sh, o.get("vserver", "*"), o.get("volume", "*"))
    if not snaps:
        sh.write("There are no entries matching your query.")
        return
    nw = max(8, *(len(x["volume"]) for x in snaps))
    sw = max(24, *(len(x["name"]) for x in snaps))
    h = [f"{'Vserver':<10} {'Volume':<{nw}} {'Snapshot':<{sw}} {'Size':>9} {'Created':<19} Owners",
         f"{'-' * 10} {'-' * nw} {'-' * sw} {'-' * 9} {'-' * 19} {'-' * 10}"]
    rows = [f'{x["vserver"]:<10} {x["volume"]:<{nw}} {x["name"]:<{sw}} {x["size_gb"]:>7.2f}GB {x["created"]} '
            f'{x.get("owner", "-")}' for x in snaps]
    sh.emit(rows, header=h, footer=entries_msg(len(rows)))


@command("volume snapshot delete", mutating=True, help="Delete a snapshot", options=[
    Opt("vserver", "Vserver Name", "<vserver name>", required=True),
    Opt("volume", "Volume Name", "<volume name>", required=True),
    Opt("snapshot", "Snapshot Name", "<snapshot name>", required=True)])
def snapshot_delete(sh, o):
    hits = _snaps(sh, o["vserver"], o["volume"])
    hits = [x for x in hits if glob_match(x["name"], o["snapshot"])]
    if not hits:
        raise CliError(f'command failed: Snapshot "{o["snapshot"]}" not found in '
                       f'{o["vserver"]}:{o["volume"]}.')
    busy = [x for x in hits if x.get("owner") == "snapmirror"]
    if busy:
        raise CliError(f'command failed: Snapshot "{busy[0]["name"]}" is in use by SnapMirror (busy) and cannot '
                       "be deleted; deleting a SnapMirror common snapshot forces a resync (simulated message).")
    names = ", ".join(x["name"] for x in hits)
    if not sh.confirm(f"Warning: deleting snapshot(s) is irreversible (backup/DR copies may depend "
                      f"on them): {names}"):
        return
    st = sh.state
    for x in hits:
        st.data["snapshots"].remove(x)
        for v in st.data["volumes"]:
            if v["vserver"] == x["vserver"] and v["name"] == x["volume"]:
                v["snap_used_gb"] = max(0, round(v["snap_used_gb"] - x["size_gb"], 2))
    node = st.nodes[0]
    st.add_event(node, "NOTICE", "wafl.snap.deleted",
                 f'{len(hits)} snapshot(s) deleted from {o["vserver"]}:{o["volume"]} by administrator.')
    sh.write(f"[Job] {len(hits)} snapshot(s) deleted.")
