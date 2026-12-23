"""셸 자체 명령어: exit, set, rows, history, top, up, help."""
from __future__ import annotations

from ..core import PRIV_RANK, TREE, CliError, ExitShell, Opt, command


@command("exit", help="Quit the CLI session")
def exit_(sh, o):
    raise ExitShell


@command("logout", help="Quit the CLI session")
def logout(sh, o):
    raise ExitShell


@command("top", help="Go to the top-level directory")
def top(sh, o):
    sh.cwd = []


@command("up", help="Go up one directory")
def up(sh, o):
    sh.cwd = sh.cwd[:-1]


@command("history", help="Show the history of commands for this CLI session")
def history(sh, o):
    for i, line in enumerate(sh.history, 1):
        sh.write(f"{i:>3}  {line}")


@command("rows", positional="rows", help="Show/set the number of rows for paging (0 = no paging)",
         options=[Opt("rows", "Screen Rows", "<integer>")])
def rows(sh, o):
    if "rows" not in o:
        sh.write(str(sh.rows))
        return
    if not o["rows"].isdigit():
        raise CliError(f'invalid value "{o["rows"]}" for -rows')
    sh.rows = int(o["rows"])


_WARN = {
    "advanced": "Warning: These advanced commands are potentially dangerous; use them only "
                "when directed to do so by NetApp personnel.",
    "diagnostic": "Warning: These diagnostic commands are for use by NetApp personnel only.",
}


@command("set", positional="privilege", help="Display/Set CLI session settings", options=[
    Opt("privilege", "Privilege Level", "<admin|advanced|diagnostic>",
        choices=("admin", "advanced", "diagnostic")),
    Opt("confirmations", "Confirmation Messages", "<on|off>", choices=("on", "off")),
])
def set_(sh, o):
    if "confirmations" in o:
        sh.confirmations = o["confirmations"] == "on"
    p = o.get("privilege")
    if p:
        if PRIV_RANK[p] > PRIV_RANK[sh.priv] and not sh.confirm(_WARN[p]):
            return
        sh.priv = p


@command("help", help="Show top-level commands (same as ?)")
def help_(sh, o):
    sh._help_dir(TREE, ())
