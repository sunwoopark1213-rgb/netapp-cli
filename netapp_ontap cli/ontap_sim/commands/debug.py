"""실습 보조용(진짜 ONTAP 에는 없음). set diag 권한에서만 보임."""
from __future__ import annotations

from .. import faults
from ..core import CliError, Opt, command, render_table


@command("debug sim reset", privilege="diagnostic", mutating=True, kind="sim",
         help="Reset the simulated cluster to the initial (log) state")
def sim_reset(sh, o):
    if not sh.confirm("Warning: all changes made so far will be discarded."):
        return
    sh.state.reset()
    sh.write("Simulated cluster reset to initial state.")


@command("debug sim fill-volume", privilege="diagnostic", mutating=True, kind="sim",
         help="Fill a volume to a given percent (capacity practice)", options=[
    Opt("volume", "Volume Name", "<volume name>", required=True),
    Opt("percent", "Used percent", "<0-100>", required=True)])
def sim_fill(sh, o):
    hits = [v for v in sh.state.data["volumes"] if v["name"] == o["volume"]]
    if not hits:
        raise CliError(f'command failed: Volume "{o["volume"]}" not found.')
    if not o["percent"].isdigit() or not 0 <= int(o["percent"]) <= 100:
        raise CliError("invalid value for -percent: must be 0-100")
    v = hits[0]
    v["used_gb"] = round(v["total_gb"] * int(o["percent"]) / 100, 1)
    sh.write(f'Volume {v["name"]} is now {o["percent"]}% full.')


def _port_or_fail(sh, o):
    st = sh.state
    node = st.valid_node(o["node"])
    port = st.port(node, o["port"])
    if not port:
        raise CliError(f'command failed: Port "{o["port"]}" not found on {node}.')
    return node, port


@command("debug sim port-down", privilege="diagnostic", mutating=True, kind="sim",
         help="Simulate a network port link failure (cable pulled)", options=[
    Opt("node", "Node", "<nodename>", required=True),
    Opt("port", "Port", "<netport>", required=True)])
def sim_port_down(sh, o):
    node, port = _port_or_fail(sh, o)
    faults.port_down(sh.state, node, port["port"])
    sh.write(f"Port {port['port']} on {node} is now DOWN.")


@command("debug sim port-up", privilege="diagnostic", mutating=True, kind="sim",
         help="Simulate restoring a network port link", options=[
    Opt("node", "Node", "<nodename>", required=True),
    Opt("port", "Port", "<netport>", required=True)])
def sim_port_up(sh, o):
    st = sh.state
    node, port = _port_or_fail(sh, o)
    port["link"] = "up"
    st.add_event(node, "NOTICE", "netif.linkUp", f"Ethernet {port['port']}: Link up.")
    st.sync_health()
    sh.write(f"Port {port['port']} on {node} is now UP. (Migrated LIFs stay put until you revert them.)")


@command("debug sim faults", privilege="diagnostic", kind="sim", help="List injectable faults")
def sim_faults(sh, o):
    header, lines = render_table([("Fault", "<"), ("Area", "<"), ("Description", "<")],
                                 [[n, a, d] for n, (a, d, _) in faults.FAULTS.items()])
    sh.emit(lines, header=header)


@command("debug sim inject", privilege="diagnostic", mutating=True, kind="sim",
         help="Inject a fault (events, alerts and related resources are updated together)",
         options=[Opt("fault", "Fault name (see 'debug sim faults')", "<text>", required=True)], positional="fault")
def sim_inject(sh, o):
    if o["fault"] not in faults.FAULTS:
        raise CliError(f'command failed: Unknown fault "{o["fault"]}". Use "debug sim faults".')
    faults.inject(sh.state, o["fault"])
    sh.write(f'Fault "{o["fault"]}" injected. Reset with "debug sim reset" or "lab start <n>".')
