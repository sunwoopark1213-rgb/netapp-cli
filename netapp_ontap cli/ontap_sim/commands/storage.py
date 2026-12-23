"""storage disk ... / storage aggregate ... 명령어."""
from __future__ import annotations

from ..core import CliError, Opt, command, entries_msg, fmt_gb, glob_match

CONTAINER_TYPES = ("aggregate", "broken", "foreign", "labelmaint", "maintenance",
                   "mediator", "remote", "shared", "spare", "unassigned", "unknown",
                   "unsupported")
GB_PER_ADDED_DATA_DISK = 1433.6      # 디스크 1개 추가 시 늘어나는 용량 (약 1.40TB)

DISK = Opt("disk", "Disk Name", "<disk path name>", required=True)


# ====================================================================== disk show
@command("storage disk show", positional="disk", help="Display a list of disks", options=[
    Opt("disk", "Disk Name", "<disk path name>"),
    Opt("container-type", "Container Type", "<container type>", choices=CONTAINER_TYPES, multi=True),
    Opt("container-name", "Container Name", "<text>"),
    Opt("owner", "Owner", "<nodename>"),
    Opt("broken", "Show only broken disks", flag=True),
])
def disk_show(sh, o):
    if o.get("broken"):
        o["container-type"] = ["broken"]
    sel = []
    for d in sh.state.data["disks"]:
        if "disk" in o and not glob_match(d["name"], o["disk"]):
            continue
        if "container-type" in o and d["container_type"] not in o["container-type"]:
            continue
        if "container-name" in o and not glob_match(d["container_name"], o["container-name"]):
            continue
        if "owner" in o and not glob_match(d["owner"], o["owner"]):
            continue
        sel.append(d)
    if not sel:
        sh.write("There are no entries matching your query.")
        return
    nw = max(9, *(len(d["container_name"]) for d in sel))
    h1 = f"{'':16} {'Usable':>10} {'':5} {'':3} {'Disk':<7} {'Container':<11} {'Container':<{nw}}"
    h2 = f"{'Disk':<16} {'Size':>10} {'Shelf':>5} {'Bay':>3} {'Type':<7} {'Type':<11} {'Name':<{nw}} Owner"
    h3 = f"{'-' * 16} {'-' * 10} {'-' * 5} {'-' * 3} {'-' * 7} {'-' * 11} {'-' * nw} {'-' * 10}"
    rows = []
    for d in sel:
        size = "-" if d["container_type"] == "unassigned" else f'{d["size_tb"]:.2f}TB'
        rows.append(f'{d["name"]:<16} {size:>10} {d["shelf"]:>5} {d["bay"]:>3} {d["type"]:<7} '
                    f'{d["container_type"]:<11} {d["container_name"]:<{nw}} {d["owner"]}')
    sh.emit(rows, header=[h1, h2, h3], footer=entries_msg(len(sel)))


# ====================================================================== disk assign / removeowner
def _auto_repair(sh) -> None:
    """degraded 어그리게이트가 있으면 같은 노드의 spare 로 자동 재구성 (RAID reconstruct)."""
    st = sh.state
    for a in st.data["aggregates"]:
        if "degraded" not in a["raid"]:
            continue
        spare = next((x for x in st.data["disks"]
                      if x["container_type"] == "spare" and x["owner"] == a["node"]), None)
        if not spare:
            continue
        spare.update(container_type="aggregate", container_name=a["name"])
        a["raid"] = "raid_dp, normal"
        st.add_event(a["node"], "NOTICE", "raid.rg.recons.start",
                     f'/{a["name"]}/plex0/rg0: starting reconstruction, using disk {spare["alias"]}')
        st.add_event(a["node"], "NOTICE", "raid.rg.recons.done",
                     f'/{a["name"]}/plex0/rg0: reconstruction completed for {spare["alias"]}')
        sh.write(f'Notice: aggregate {a["name"]} is reconstructing onto {spare["name"]}; '
                 f"status is now \"{a['raid']}\" (simulated).")


@command("storage disk assign", mutating=True, help="Assign ownership of a disk", options=[
    DISK,
    Opt("owner", "Owner", "<nodename>", required=True),
    Opt("force", "Force the assignment even if the disk already has an owner", flag=True),
])
def disk_assign(sh, o):
    st = sh.state
    d = st.disk(o["disk"])
    owner = st.valid_node(o["owner"])
    if d["container_type"] in ("aggregate", "shared"):
        raise CliError(f'command failed: Disk {d["name"]} is in use by aggregate '
                       f'{d["container_name"]} and cannot be reassigned.')
    if d["owner"] != "-" and not o.get("force"):
        raise CliError(f'command failed: Disk {d["name"]} is already owned by {d["owner"]}. '
                       "Use -force to reassign.")
    old = d["owner"]
    old_txt = f'"{old}" (ID {st.node_id(old)}' if old != "-" else '"unowned" (ID 4294967295'
    d.update(owner=owner, container_type="spare", container_name="Pool0")
    st.add_event(owner, "INFORMATIONAL", "diskown.changingOwner",
                 f'Changing ownership of disk {d["alias"]} (S/N {d["serial"]}) from node '
                 f'{old_txt}, DR home ID 4294967295) to node "{owner}" '
                 f'(ID {st.node_id(owner)}, DR home ID 4294967295).')
    _auto_repair(sh)


@command("storage disk removeowner", mutating=True, help="Remove disk ownership", options=[
    DISK,
    Opt("force", "Force removal", flag=True),
])
def disk_removeowner(sh, o):
    st = sh.state
    d = st.disk(o["disk"])
    if d["container_type"] in ("aggregate", "shared"):
        raise CliError(f'command failed: Disk {d["name"]} is in use by aggregate '
                       f'{d["container_name"]}.')
    if d["owner"] == "-":
        raise CliError(f'command failed: Disk {d["name"]} is already unowned.')
    node = d["owner"]
    d.update(owner="-", container_type="unassigned", container_name="-")
    st.add_event(node, "INFORMATIONAL", "diskown.changingOwner",
                 f'Changing ownership of disk {d["alias"]} (S/N {d["serial"]}) from node '
                 f'"{node}" (ID {st.node_id(node)}, DR home ID 4294967295) to node "unowned" '
                 f'(ID 4294967295, DR home ID 4294967295).')


# ====================================================================== disk fail
@command("storage disk fail", mutating=True, help="Fail a disk (simulate disk replacement)",
         options=[DISK, Opt("immediate", "Fail immediately", flag=True)])
def disk_fail(sh, o):
    st = sh.state
    d = st.disk(o["disk"])
    if d["container_type"] in ("broken", "unassigned"):
        raise CliError(f'command failed: Disk {d["name"]} is already {d["container_type"]}.')
    if not sh.confirm(f'Warning: Disk {d["name"]} will be marked failed.'):
        return
    node, was_member, aggr = d["owner"], d["container_type"] == "aggregate", d["container_name"]
    d.update(container_type="broken", container_name="-")
    st.add_event(node, "ERROR", "disk.failed",
                 f'Disk {d["alias"]} (S/N {d["serial"]}) was failed by the administrator.')
    if was_member:
        a = st.aggr(aggr)
        a["raid"] = "raid_dp, degraded"
        st.add_event(node, "ERROR", "raid.aggr.degraded",
                     f"Aggregate {aggr} is degraded because disk {d['alias']} failed.")
        _auto_repair(sh)
        if "degraded" in a["raid"]:
            sh.write(f'Warning: no spare available on {node}; aggregate {aggr} is DEGRADED.')


# ====================================================================== aggregate
def _aggr_rows(sh, aggrs):
    vols = sh.state.data["volumes"]
    nw = max(9, *(len(a["name"]) for a in aggrs))
    h1 = (f"{'Aggregate':<{nw}} {'Size':>8} {'Available':>9} {'Used%':>5} {'State':<7} "
          f"{'#Vols':>6} {'Nodes':<16} RAID Status")
    h2 = f"{'-' * nw} {'-' * 8} {'-' * 9} {'-' * 5} {'-' * 7} {'-' * 6} {'-' * 16} {'-' * 15}"
    rows = []
    for a in aggrs:
        used = int((a["size_gb"] - a["avail_gb"]) / a["size_gb"] * 100 + 0.5)
        n = sum(1 for v in vols if v["aggr"] == a["name"])
        rows.append(f'{a["name"]:<{nw}} {fmt_gb(a["size_gb"]):>8} {fmt_gb(a["avail_gb"]):>9} '
                    f'{str(used) + "%":>5} {a["state"]:<7} {n:>6} {a["node"]:<16} {a["raid"]}')
    return [h1, h2], rows


@command("storage aggregate show", positional="aggregate", help="Display a list of aggregates",
         options=[Opt("aggregate", "Aggregate", "<aggregate name>"),
                  Opt("node", "Node", "<nodename>")])
def aggr_show(sh, o):
    aggrs = [a for a in sh.state.data["aggregates"]
             if glob_match(a["name"], o.get("aggregate", "*")) and glob_match(a["node"], o.get("node", "*"))]
    if not aggrs:
        sh.write("There are no entries matching your query.")
        return
    header, rows = _aggr_rows(sh, aggrs)
    sh.emit(rows, header=header, footer=entries_msg(len(aggrs)))


@command("storage aggregate add-disks", mutating=True, help="Add disks to an aggregate", options=[
    Opt("aggregate", "Aggregate", "<aggregate name>", required=True),
    Opt("diskcount", "Number of Disks", "<integer>", required=True),
])
def aggr_add_disks(sh, o):
    st = sh.state
    a = st.aggr(o["aggregate"])
    if not o["diskcount"].isdigit() or int(o["diskcount"]) < 1:
        raise CliError(f'invalid value "{o["diskcount"]}" for -diskcount: must be a positive integer')
    n = int(o["diskcount"])
    spares = [d for d in st.data["disks"]
              if d["container_type"] == "spare" and d["owner"] == a["node"]]
    if len(spares) < n:
        raise CliError(f'command failed: Only {len(spares)} spare disk(s) are available on '
                       f'{a["node"]}; {n} requested.')
    if not sh.confirm(f'Disks would be added to aggregate "{a["name"]}" on node "{a["node"]}":\n  '
                      + ", ".join(d["name"] for d in spares[:n])):
        return
    for d in spares[:n]:
        d.update(container_type="aggregate", container_name=a["name"])
    a["size_gb"] += n * GB_PER_ADDED_DATA_DISK
    a["avail_gb"] += n * GB_PER_ADDED_DATA_DISK
    st.add_event(a["node"], "NOTICE", "raid.aggr.disks.added",
                 f'{n} disk(s) were added to aggregate {a["name"]}.')
