"""cluster show / cluster ha show / storage failover ... 명령어."""
from __future__ import annotations

from ..core import CliError, Opt, command, entries_msg

NODE = Opt("ofnode", "Node to Take Over / Give Back", "<nodename>", required=True)


@command("cluster show", help="Display cluster node members")
def cluster_show(sh, o):
    nodes = sh.state.nodes
    rows = [f"{n:<21} {'true':<7} true" for n in nodes]
    sh.emit(rows, header=[f"{'Node':<21} {'Health':<7} Eligibility", f"{'-' * 21} {'-' * 7} {'-' * 12}"],
            footer=entries_msg(len(nodes)))


@command("cluster ha show", help="Show high-availability configuration status")
def ha_show(sh, o):
    sh.write(f"High Availability Configured: {str(sh.state.data['cluster']['ha_configured']).lower()}")


@command("storage failover show", help="Display storage failover status")
def failover_show(sh, o):
    fo = sh.state.data["failover"]
    h = ["                             Takeover          ",
         "Node           Partner        Possible State Description  ",
         "-------------- -------------- -------- -------------------------------------"]
    rows = []
    for node in sh.state.nodes:
        f = fo[node]
        poss = "-" if f["possible"] is None else str(f["possible"]).lower()
        rows.append(f'{node:<14} {f["partner"]:<14} {poss:<8} {f["state"]}')
    sh.emit(rows, header=h, footer=entries_msg(len(rows)))


def _move_lifs(sh, away_from: str, to: str) -> None:
    """takeover 때 홈 노드에 있던 데이터 LIF 를 파트너로 이동 (표시: _takeover)."""
    for l in sh.state.data["lifs"]:
        if (l["home_node"] == away_from and l["current_node"] == away_from
                and l["vserver"] != "Cluster"):
            l["current_node"] = to
            l["_takeover"] = True


@command("storage failover takeover", mutating=True, help="Take over the storage of a node",
         options=[NODE])
def takeover(sh, o):
    st = sh.state
    target = st.valid_node(o["ofnode"])
    fo = st.data["failover"]
    initiator = fo[target]["partner"]
    if fo[initiator]["possible"] is not True or "takeover" in fo[initiator]["state"].lower():
        raise CliError(f"command failed: Takeover is not possible: {initiator} is not ready.")
    if not sh.confirm(f"Warning: {target} will be taken over by {initiator}; "
                      "client access may be briefly interrupted."):
        return
    fo[initiator].update(possible=False, state="In takeover")
    fo[target].update(possible=None, state="Waiting for giveback (HA mode disabled)")
    _move_lifs(sh, target, initiator)
    st.add_event(initiator, "NOTICE", "cf.fsm.takeover.operatorInitiated",
                 f"Takeover of {target} was initiated by the operator.")


@command("storage failover giveback", mutating=True, help="Return storage to its home node",
         options=[NODE])
def giveback(sh, o):
    st = sh.state
    target = st.valid_node(o["ofnode"])
    fo = st.data["failover"]
    initiator = fo[target]["partner"]
    if fo[initiator]["state"] != "In takeover":
        raise CliError(f"command failed: {target} is not in takeover; nothing to give back.")
    fo[initiator].update(possible=True, state=f"Connected to {target}")
    fo[target].update(possible=True, state=f"Connected to {initiator}")
    for l in st.data["lifs"]:
        if l.pop("_takeover", False):                     # takeover 로 옮겨진 LIF 만 복귀
            l["current_node"], l["current_port"] = l["home_node"], l["home_port"]
    st.add_event(initiator, "NOTICE", "cf.fsm.givebackComplete",
                 f"Giveback of {target} completed.")


@command("cluster ha modify", mutating=True, help="Modify high-availability configuration",
         options=[Opt("configured", "HA Configured", "<true|false>", choices=("true", "false"),
                      required=True)])
def ha_modify(sh, o):
    st = sh.state
    cl = st.data["cluster"]
    want = o["configured"] == "true"
    if cl["ha_configured"] == want:
        raise CliError(f"command failed: HA is already {'configured' if want else 'not configured'}.")
    if not want and not sh.confirm("Warning: disabling HA turns off automatic takeover. "
                                   "Do this only when directed by NetApp support."):
        return
    cl["ha_configured"] = want
    fo = st.data["failover"]
    for node in st.nodes:
        if fo[node]["state"] in ("In takeover",) or fo[node]["state"].startswith("Waiting"):
            continue
        if want:
            fo[node].update(possible=True, state=f"Connected to {fo[node]['partner']}")
        else:
            fo[node].update(possible=False, state="HA not configured")
    st.add_event(st.nodes[0], "NOTICE", "cf.hwassist.ha.change",
                 f"HA configuration {'enabled' if want else 'disabled'} by administrator.")
