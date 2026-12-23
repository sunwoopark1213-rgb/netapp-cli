"""system health ... / system service-processor ... / version."""
from __future__ import annotations

import ipaddress
import textwrap
from datetime import datetime

from ..core import CliError, Opt, command, entries_msg, glob_match


# ------------------------------------------------------------------ health alert
def _field(label: str, text: str) -> list:
    """'    Label: 값' 형태. label 이 비어 있으면 이어지는 줄(콜론 없이 들여쓰기만)."""
    width = 18
    parts = textwrap.wrap(text, 80 - width - 2) or [""]
    pad = " " * (width + 2)
    first = f"{label:>{width}}: {parts[0]}" if label else pad + parts[0]
    return [first] + [pad + p for p in parts[1:]]


@command("system health alert show", help="Display health monitor alerts")
def alert_show(sh, o):
    alerts = sh.state.data["alerts"]
    if not alerts:
        sh.write("There are no entries matching your query.")
        return
    lines = []
    for a in alerts:
        when = datetime.strptime(a["time"], "%Y-%m-%d %H:%M:%S").strftime("%a %b %d %H:%M:%S %Y")
        lines += _field("Node", a["node"]) + _field("Monitor", a["monitor"])
        lines += _field("Alert ID", a["id"]) + _field("Resource", a["resource"])
        lines += _field("Severity", a["severity"]) + _field("Indication Time", when)
        lines += _field("Suppress", str(a["suppress"]).lower())
        lines += _field("Acknowledge", str(a["ack"]).lower())
        lines += _field("Probable Cause", a["cause"]) + _field("Possible Effect", a["effect"])
        for i, act in enumerate(a["actions"], 1):
            lines += _field("Corrective Actions" if i == 1 else "", f"{i}. {act}")
        lines.append("")
    sh.emit(lines[:-1])


@command("system health subsystem show", help="Display subsystem health")
def subsystem_show(sh, o):
    subs = sh.state.data["subsystems"]
    w = max(17, *(len(k) for k in subs))
    rows = [f"{k:<{w}} {v}" for k, v in subs.items()]
    sh.emit(rows, header=[f"{'Subsystem':<{w}} Health", f"{'-' * w} {'-' * 18}"],
            footer=entries_msg(len(rows)))


# ------------------------------------------------------------------ service-processor
@command("system service-processor network show", help="Display SP network configuration")
def sp_show(sh, o):
    h = ["                       Address",
         "Node       Status      Family   Link State  IP Address    Netmask       Gateway",
         "---------- ----------- -------- ----------- ------------- ------------- -------------"]
    rows = []
    for node in sh.state.nodes:
        s = sh.state.data["sp"][node]
        rows.append(f'{node:<10} {s["status"]:<11} {s["family"]:<8} {s["link"]:<11} '
                    f'{s["ip"]:<13} {s["netmask"]:<13} {s["gateway"]}')
    sh.emit(rows, header=h, footer=entries_msg(len(rows)))


def _ipv4(opt: str, value: str) -> str:
    try:
        return str(ipaddress.IPv4Address(value))
    except ValueError:
        raise CliError(f'invalid value "{value}" for -{opt}: not a valid IPv4 address')


@command("system service-processor network modify", mutating=True,
         help="Modify the SP network configuration", options=[
    Opt("node", "Node", "<nodename>", required=True),
    Opt("address-family", "IP Address Family", "<IPv4|IPv6>", choices=("IPv4", "IPv6")),
    Opt("enable", "Interface Enabled", "<true|false>", choices=("true", "false")),
    Opt("dhcp", "DHCP Status", "<v4|none>", choices=("v4", "none")),
    Opt("ip-address", "IP Address", "<IP Address>"),
    Opt("netmask", "Netmask", "<IP Address>"),
    Opt("gateway", "Gateway", "<IP Address>"),
])
def sp_modify(sh, o):
    st = sh.state
    node = st.valid_node(o["node"])
    sp = st.data["sp"][node]
    if o.get("enable") == "false":
        sp.update(status="disabled", link="down", ip="-", netmask="-", gateway="-")
        st.sync_health()
        return
    if o.get("dhcp") == "v4":
        sp.update(status="online", link="down", ip="-", netmask="-", gateway="-")
        st.add_event(node, "ERROR", "sp.dhcp.failure",
                     "Service Processor cannot obtain network configuration using DHCP.")
        st.sync_health()
        sh.write("Warning: DHCP request sent but no lease was obtained (simulated).")
        return
    if "ip-address" not in o:
        raise CliError("missing parameter(s): -ip-address (required when DHCP is not used)")
    ip = _ipv4("ip-address", o["ip-address"])
    mask = _ipv4("netmask", o.get("netmask", "255.255.255.0"))
    gw = _ipv4("gateway", o["gateway"]) if "gateway" in o else "-"
    sp.update(status="online", link="up", ip=ip, netmask=mask, gateway=gw)
    st.add_event(node, "NOTICE", "sp.network.configured",
                 f"Service Processor network configured: IP {ip}, netmask {mask}.")
    st.sync_health()


# ------------------------------------------------------------------ version
@command("version", help="Display version information")
def version(sh, o):
    up = sh.state.data.get("upgrade")
    sh.write(f'NetApp Release {up["current"]} (simulated)' if up else sh.state.data["cluster"]["version"])


# ------------------------------------------------------------------ system node show
@command("system node show", help="Display node information")
def node_show(sh, o):
    st = sh.state
    info = st.data["node_info"]
    h = [f"{'Node':<12} {'Health':<6} {'Eligibility':<11} {'Uptime':<14} {'Model':<10} Serial",
         f"{'-' * 12} {'-' * 6} {'-' * 11} {'-' * 14} {'-' * 10} {'-' * 14}"]
    rows = []
    now = datetime.now()
    for node in st.nodes:
        boot = datetime.strptime(info[node]["boot"], "%Y-%m-%d %H:%M:%S")
        delta = now - boot
        up = f"{delta.days} days {delta.seconds // 3600:02}:{delta.seconds % 3600 // 60:02}"
        health = "false" if st.data["failover"][node]["state"].startswith("Waiting") else "true"
        rows.append(f"{node:<12} {health:<6} {'true':<11} {up:<14} {info[node]['model']:<10} "
                    f"{info[node]['serial']}")
    sh.emit(rows, header=h, footer=entries_msg(len(rows)))


# ------------------------------------------------------------------ vserver show
@command("vserver show", help="Display Vservers", options=[Opt("vserver", "Vserver", "<vserver>")],
         positional="vserver")
def vserver_show(sh, o):
    vs = [v for v in sh.state.data["vservers"] if glob_match(v["name"], o.get("vserver", "*"))]
    if not vs:
        sh.write("There are no entries matching your query.")
        return
    h = [f"{'':11} {'':7} {'':10} {'Admin':<10} {'Operational':<11} {'Root':<10}",
         f"{'Vserver':<11} {'Type':<7} {'Subtype':<10} {'State':<10} {'State':<11} {'Volume':<10} Aggregate",
         f"{'-' * 11} {'-' * 7} {'-' * 10} {'-' * 10} {'-' * 11} {'-' * 10} {'-' * 10}"]
    rows = [f"{v['name']:<11} {v['type']:<7} {v['subtype']:<10} {v['admin']:<10} "
            f"{v['oper']:<11} {v['root']:<10} {v['aggr']}" for v in vs]
    sh.emit(rows, header=h, footer=entries_msg(len(rows)))
