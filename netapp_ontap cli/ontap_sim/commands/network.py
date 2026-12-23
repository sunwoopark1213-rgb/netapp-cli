"""network interface show / revert."""
from __future__ import annotations

from ..core import CliError, Opt, command, entries_msg, glob_match

ORDER = {"Cluster": 0}


@command("network interface show", help="Display logical interfaces", options=[
    Opt("vserver", "Vserver", "<vserver>"), Opt("lif", "Logical Interface Name", "<lif-name>")])
def lif_show(sh, o):
    lifs = [l for l in sh.state.data["lifs"]
            if glob_match(l["vserver"], o.get("vserver", "*")) and glob_match(l["lif"], o.get("lif", "*"))]
    if not lifs:
        sh.write("There are no entries matching your query.")
        return
    h = ["            Logical    Status     Network            Current       Current Is",
         "Vserver     Interface  Admin/Oper Address/Mask       Node          Port    Home",
         "----------- ---------- ---------- ------------------ ------------- ------- ----"]
    rows, last = [], None
    for l in sorted(lifs, key=lambda x: (ORDER.get(x["vserver"], 1), x["vserver"])):
        if l["vserver"] != last:
            rows.append(l["vserver"])
            last = l["vserver"]
        home = str(l["current_node"] == l["home_node"] and l["current_port"] == l["home_port"]).lower()
        port = sh.state.port(l["current_node"], l["current_port"])
        oper = "down" if port and port["link"] == "down" else "up"
        tail = f'{l.get("admin", "up") + "/" + oper:<10} {l["address"]:<18} {l["current_node"]:<13} {l["current_port"]:<7} {home}'
        if len(l["lif"]) > 10:
            rows.append(f'{"":11} {l["lif"]}')
            rows.append(f'{"":11} {"":10} {tail}')
        else:
            rows.append(f'{"":11} {l["lif"]:<10} {tail}')
    sh.emit(rows, header=h, footer=entries_msg(len(lifs)))


@command("network interface revert", mutating=True, help="Revert a LIF to its home node/port",
         options=[Opt("vserver", "Vserver", "<vserver>", required=True),
                  Opt("lif", "Logical Interface Name", "<lif-name>", required=True)])
def lif_revert(sh, o):
    hits = [l for l in sh.state.data["lifs"]
            if glob_match(l["vserver"], o["vserver"]) and glob_match(l["lif"], o["lif"])]
    if not hits:
        raise CliError("command failed: no matching logical interface found.")
    for l in hits:
        port = sh.state.port(l["home_node"], l["home_port"])
        if port and port["link"] == "down":
            raise CliError(f'command failed: Home port {l["home_port"]} on node '
                           f'{l["home_node"]} is down; LIF "{l["lif"]}" cannot be reverted.')
    for l in hits:
        l["current_node"], l["current_port"] = l["home_node"], l["home_port"]


@command("network port show", help="Display network port attributes", options=[
    Opt("node", "Node", "<nodename>"), Opt("port", "Port", "<netport>")])
def port_show(sh, o):
    ports = [p for p in sh.state.data["ports"]
             if glob_match(p["node"], o.get("node", "*")) and glob_match(p["port"], o.get("port", "*"))]
    if not ports:
        sh.write("There are no entries matching your query.")
        return
    lines, last = [], None
    for p in ports:
        if p["node"] != last:
            if last is not None:
                lines.append("")
            lines += [f"Node: {p['node']}",
                      f"{'':9} {'':12} {'Broadcast':<16} {'':4} {'':5} {'Speed(Mbps)':<12}",
                      f"{'Port':<9} {'IPspace':<12} {'Domain':<16} {'Link':<4} {'MTU':>5} {'Admin/Oper':<12}",
                      f"{'-' * 9} {'-' * 12} {'-' * 16} {'-' * 4} {'-' * 5} {'-' * 12}"]
            last = p["node"]
        cluster = p["role"] == "cluster"
        lines.append(f"{p['port']:<9} {'Cluster' if cluster else 'Default':<12} "
                     f"{'Cluster' if cluster else 'Default':<16} {p['link']:<4} {p['mtu']:>5} "
                     f"auto/{p['speed'] if p['link'] == 'up' else '-'}")
    sh.emit(lines, footer=entries_msg(len(ports)))


@command("network interface modify", mutating=True, kind="approx",
         help="Modify LIF attributes (administrative status)", options=[
    Opt("vserver", "Vserver", "<vserver>", required=True), Opt("lif", "Logical Interface Name", "<lif-name>", required=True),
    Opt("status-admin", "Administrative Status", "<up|down>", choices=("up", "down"), required=True)])
def lif_modify(sh, o):
    hits = [l for l in sh.state.data["lifs"]
            if glob_match(l["vserver"], o["vserver"]) and glob_match(l["lif"], o["lif"])]
    if not hits:
        raise CliError("command failed: no matching logical interface found.")
    if o["status-admin"] == "down" and any(l["vserver"] == "Cluster" for l in hits):
        if not sh.confirm("Warning: setting cluster LIFs down can disrupt cluster communication."):
            return
    for l in hits:
        l["admin"] = o["status-admin"]
        sh.state.add_event(l["current_node"], "NOTICE", "sim.network.lif.admin.changed",
                           f'LIF {l["vserver"]}:{l["lif"]} administrative status set to {o["status-admin"]}.')
