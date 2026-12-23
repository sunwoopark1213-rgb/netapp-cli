"""event log show."""
from __future__ import annotations

import textwrap

from ..core import Opt, command, entries_msg, glob_match

SEVERITIES = ("EMERGENCY", "ALERT", "ERROR", "NOTICE", "INFORMATIONAL", "DEBUG")


@command("event log show", help="Display the event log", options=[
    Opt("node", "Node", "<nodename>"),
    Opt("severity", "Severity", "<severity>", choices=SEVERITIES, multi=True),
    Opt("event", "Message Name / text (wildcards allowed)", "<text>"),
])
def event_show(sh, o):
    # DEBUG 이벤트는 diagnostic 권한이거나 -severity DEBUG 를 직접 지정했을 때만 표시
    want_debug = sh.priv != "admin" or "DEBUG" in o.get("severity", [])
    evs = sorted(reversed(sh.state.data["events"]), key=lambda e: e["time"], reverse=True)
    sel = []
    for e in evs:
        if e["severity"] == "DEBUG" and not want_debug:
            continue
        if "severity" in o and e["severity"] not in o["severity"]:
            continue
        if "node" in o and not glob_match(e["node"], o["node"]):
            continue
        if "event" in o and not glob_match(f'{e["name"]}: {e["message"]}', o["event"]):
            continue
        sel.append(e)
    if not sel:
        sh.write("There are no entries matching your query.")
        return
    rows = []
    for e in sel:
        t = e["time"]                                    # YYYY-MM-DD HH:MM:SS -> MM/DD/YYYY
        shown = f"{t[5:7]}/{t[8:10]}/{t[0:4]} {t[11:]}"
        line = f'{shown} {e["node"]:<16} {e["severity"]:<13} {e["name"]}: {e["message"]}'
        rows.extend(textwrap.wrap(line, 80))
    header = [f"{'Time':<19} {'Node':<16} {'Severity':<13} Event",
              f"{'-' * 19} {'-' * 16} {'-' * 13} {'-' * 25}"]
    sh.emit(rows, header=header, footer=entries_msg(len(sel)))
