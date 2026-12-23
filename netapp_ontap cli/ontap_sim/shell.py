"""ONTAP 스타일 대화형 셸.

ONTAP CLI 특징을 흉내냅니다.
  * 명령어/옵션을 유일하게 구분되는 앞글자만 써도 됨   (st d s == storage disk show)
  * `?` 로 하위 명령어/옵션 확인
  * `storage disk` 처럼 디렉터리까지만 치면 프롬프트가 바뀜 (top / up 으로 이동)
  * 긴 출력은 페이저( <space> / <return> / q )
"""
from __future__ import annotations

import re
import shlex
import shutil
import sys
import textwrap

from . import commands  # noqa: F401  (import 시 모든 명령어가 TREE 에 등록됨)
from .core import (DIR_HELP, KIND_TAG, PRIV_RANK, TREE, CliError, Command, ExitShell, Opt, redact)
from .logger import NullLogger

PAUSE_MSG = "Press <space> to page down, <return> for next line, or 'q' to quit..."
_NEG_NUM = re.compile(r"^-\d")
# 어느 디렉터리에 있어도 쓸 수 있는 명령어
GLOBAL_CMDS = {"top", "up", "exit", "logout", "history", "rows", "set", "help", "lab", "sim"}
# RBAC(모의) 에서 항상 허용되는 명령 / 읽기 전용 역할이 쓸 수 있는 동사
ALWAYS_ALLOWED = {"exit", "logout", "top", "up", "history", "rows", "set", "help", "lab", "sim", "version"}
READONLY_VERBS = {"show", "show-status", "history", "check-access", "show-repository",
                  "show-update-progress", "version"}


def _visible(node, rank: int) -> bool:
    if isinstance(node, Command):
        return PRIV_RANK[node.privilege] <= rank
    return any(_visible(v, rank) for v in node.values())


def _read_key() -> str:
    """한 글자 입력. 반환: 'page' | 'line' | 'quit'"""
    while True:
        try:
            import msvcrt  # Windows
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                msvcrt.getwch()
                continue
        except ImportError:  # Linux / macOS
            import termios
            import tty
            fd = sys.stdin.fileno()
            old = termios.tcgetattr(fd)
            try:
                tty.setraw(fd)
                ch = sys.stdin.read(1)
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
        if ch in ("\r", "\n"):
            return "line"
        if ch == " ":
            return "page"
        if ch in ("q", "Q", "\x03", "\x04"):
            return "quit"


class Shell:
    def __init__(self, state, user: str = "admin", logger=None, rows=None):
        self.state = state
        self.user = user
        self.logger = logger or NullLogger()
        self.priv = "admin"
        self.role = "admin"            # 모의 RBAC 역할 (sim security run-as 로 변경)
        self.cwd: list = []
        self.history: list = []
        self.confirmations = True
        if rows is None:
            rows = shutil.get_terminal_size((80, 24)).lines
        # 파이프/테스트 등 터미널이 아니면 페이저 끔
        self.rows = rows if sys.stdin.isatty() else 0

    # ------------------------------------------------------------ 출력
    def write(self, text: str = "") -> None:
        print(text)
        self.logger.write(text)

    def emit(self, lines, header=(), footer=None) -> None:
        """표 형태 출력. rows 보다 길면 페이저로 끊어서 보여줌 (헤더 반복)."""
        lines, header = list(lines), list(header)
        total = len(lines) + len(header) + (1 if footer else 0)
        if not self.rows or total < self.rows:
            for line in header + lines:
                self.write(line)
            if footer:
                self.write(footer)
            return
        budget = self.rows - 1
        for h in header:
            self.write(h)
            budget -= 1
        for line in lines:
            if budget <= 0:
                key = self._pause()
                if key == "quit":
                    return
                if key == "line":
                    budget = 1
                else:
                    for h in header:
                        self.write(h)
                    budget = self.rows - 1 - len(header)
            self.write(line)
            budget -= 1
        if footer:
            self.write(footer)

    def _pause(self) -> str:
        print(PAUSE_MSG, end="", flush=True)
        key = _read_key()
        print("\r\033[K", end="", flush=True)   # 안내 줄 지우기
        return key

    def confirm(self, warning=None) -> bool:
        if warning:
            self.write(warning)
        if not self.confirmations:
            return True
        ans = input("Do you want to continue? {y|n}: ").strip().lower()
        self.logger.write(f"Do you want to continue? {{y|n}}: {ans}")
        return ans in ("y", "yes")

    # ------------------------------------------------------------ 프롬프트 / 루프
    def prompt(self) -> str:
        star = "*" if self.priv != "admin" else ""
        path = " ".join(self.cwd)
        return f"{self.state.cluster_name}::{path}{star}> "

    def run(self) -> None:
        while True:
            try:
                prompt = self.prompt()
                line = input(prompt)
            except EOFError:
                print()
                return
            except KeyboardInterrupt:
                print("^C")
                continue
            self.logger.write(prompt + redact(line))
            if not self.execute(line):
                return

    # ------------------------------------------------------------ 명령 실행
    def execute(self, line: str) -> bool:
        """한 줄 실행. 세션을 끝내야 하면 False."""
        line = line.strip()
        if not line:
            return True
        self.history.append(redact(line))
        self._last_path = ""
        result = "success"
        try:
            tokens = self._tokenize(line)
            self._dispatch(tokens)
        except ValueError:
            result = "error"
            self.write("Error: unbalanced quotation marks")
        except CliError as e:
            result = "denied" if str(e).startswith("insufficient privileges") else "error"
            self.write(f"Error: {e}")
        except ExitShell:
            self._audit(line, "success")
            return False
        except KeyboardInterrupt:
            self.write("^C")
        self._audit(line, result)
        return True

    @staticmethod
    def _tokenize(line: str) -> list:
        """따옴표는 지원하되 역슬래시는 그대로 둔다 (LAB\\NAS-Users 같은 도메인\\사용자 입력용)."""
        lex = shlex.shlex(line, posix=True)
        lex.whitespace_split = True
        lex.commenters = ""
        lex.escape = ""
        return list(lex)

    def _audit(self, line: str, result: str) -> None:
        """모의 감사 로그(메모리/JSON). 비밀번호 등 인증 정보는 기록하지 않음."""
        audit = self.state.data.get("audit")
        if audit is None or line.split()[0] in ("history",):
            return
        from datetime import datetime
        audit.append({"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "user": self.user,
                      "role": self.role, "app": "console", "command": redact(line)[:200], "path": self._last_path, "result": result})
        del audit[:-300]

    def _authorize(self, cmd: Command) -> None:
        """모의 RBAC: 역할 규칙에 따라 명령 실행 허용 여부 판정."""
        if self.role == "admin" or cmd.path[0] in ALWAYS_ALLOWED:
            return
        roles = {r["name"]: r for r in self.state.data.get("security", {}).get("roles", [])}
        role = roles.get(self.role)
        if role is None:
            raise CliError(f'insufficient privileges: unknown role "{self.role}" (simulated RBAC)')
        access = role["default"]
        best = -1
        for rule in role["rules"]:
            parts = tuple(rule["path"].split())
            if cmd.path[:len(parts)] == parts and len(parts) > best:
                best, access = len(parts), rule["access"]
        if access == "all" or (access == "readonly" and cmd.path[-1] in READONLY_VERBS):
            return
        raise CliError(f'insufficient privileges: role "{self.role}" cannot run '
                       f'"{" ".join(cmd.path)}" (simulated RBAC message)')

    def _cwd_node(self):
        node = TREE
        for p in self.cwd:
            node = node[p]
        return node

    def _dispatch(self, tokens: list) -> None:
        rank = PRIV_RANK[self.priv]
        help_req = bool(tokens) and tokens[-1] == "?"
        if help_req:
            tokens = tokens[:-1]
        node, path, i = self._cwd_node(), [], 0
        base = tuple(self.cwd)
        if self.cwd and tokens and tokens[0].lower() in GLOBAL_CMDS:
            node, base = TREE, ()

        while isinstance(node, dict) and i < len(tokens) and not tokens[i].startswith("-"):
            tok = tokens[i].lower()
            keys = [k for k, v in node.items() if _visible(v, rank)]
            hits = [tok] if tok in keys else [k for k in keys if k.startswith(tok)]
            if not hits:
                raise CliError(f'"{tokens[i]}" is not a recognized command')
            if len(hits) > 1:
                raise CliError("Ambiguous command.  Possible matches include:\n  "
                               + "\n  ".join(sorted(hits)))
            node = node[hits[0]]
            path.append(hits[0])
            i += 1

        if isinstance(node, dict):                       # 디렉터리
            if help_req:
                self._help_dir(node, base + tuple(path))
            elif i < len(tokens):
                raise CliError(f'invalid argument "{tokens[i]}"')
            else:
                self.cwd = self.cwd + path               # 디렉터리 진입
            return

        cmd: Command = node
        if help_req:
            self._help_cmd(cmd)
            return
        self._last_path = " ".join(cmd.path)
        self._authorize(cmd)
        opts = self._parse_options(cmd, tokens[i:])
        cmd.handler(self, opts)
        if cmd.mutating:
            self.state.save()

    # ------------------------------------------------------------ 옵션 파싱
    def _parse_options(self, cmd: Command, args: list) -> dict:
        by_name = {o.name: o for o in cmd.options}
        opts: dict = {}
        i = 0
        while i < len(args):
            a = args[i]
            if a.startswith("-") and not _NEG_NUM.match(a):
                key = a.lstrip("-").lower()
                if key in by_name:
                    opt = by_name[key]
                else:
                    hits = [n for n in by_name if n.startswith(key)]
                    if not hits:
                        raise CliError(f'invalid argument "{a}"')
                    if len(hits) > 1:
                        raise CliError(f'ambiguous argument "{a}"')
                    opt = by_name[hits[0]]
                i += 1
                if opt.flag:
                    val = True
                    if i < len(args) and args[i].lower() in ("true", "false"):
                        val = args[i].lower() == "true"
                        i += 1
                    opts[opt.name] = val
                    continue
                if i >= len(args) or (args[i].startswith("-") and not _NEG_NUM.match(args[i])):
                    raise CliError(f"missing value for -{opt.name}")
                raw = args[i]
                i += 1
            else:
                if not cmd.positional or cmd.positional in opts:
                    raise CliError(f'invalid argument "{a}"')
                opt, raw = by_name[cmd.positional], a
                i += 1
            opts[opt.name] = self._coerce(opt, raw)
        missing = [o.name for o in cmd.options if o.required and o.name not in opts]
        if missing:
            raise CliError("missing parameter(s): " + ", ".join("-" + m for m in missing))
        return opts

    @staticmethod
    def _coerce(opt: Opt, raw: str):
        if not opt.choices:
            return raw
        values = raw.split("|") if opt.multi else [raw]
        out = []
        for v in values:
            vl = v.lower()
            exact = [c for c in opt.choices if c.lower() == vl]
            pref = [c for c in opt.choices if vl and c.lower().startswith(vl)]
            hit = exact or (pref if len(pref) == 1 else [])
            if not hit:
                msg = f'the value "{v}" is invalid for type <{" | ".join(opt.choices)}>'
                lines = textwrap.wrap(msg, 73)
                raise CliError(("\n      ").join(lines))
            out.append(hit[0])
        return out if opt.multi else out[0]

    # ------------------------------------------------------------ 도움말 ( ? )
    def _help_dir(self, node: dict, path: tuple) -> None:
        rank = PRIV_RANK[self.priv]
        for k in sorted(node):
            v = node[k]
            if not _visible(v, rank):
                continue
            desc = (KIND_TAG[v.kind] + v.help) if isinstance(v, Command) else DIR_HELP.get(" ".join(path + (k,)), "")
            self.write(f"  {k:<28}{desc}")

    def _help_cmd(self, cmd: Command) -> None:
        if cmd.kind != "ontap":
            note = {"approx": "real ONTAP command; options/output approximated (see docs/COMMAND_MAP.md)",
                    "sim": "simulator-only command (does not exist in real ONTAP)"}[cmd.kind]
            self.write(f"  [{cmd.kind}] {note}")
        if not cmd.options:
            self.write("  (no parameters)")
        for o in cmd.options:
            val = "" if o.flag else f" {o.metavar}"
            if o.choices and not o.flag:
                val = " <" + "|".join(o.choices) + ">" if len(o.choices) <= 4 else f" {o.metavar}"
            core = f"-{o.name}{val}"
            if o.name == cmd.positional:
                core = f"[[-{o.name}]{val}]" if not o.required else f"[-{o.name}]{val}"
            elif not o.required:
                core = f"[{core}]"
            self.write(f"  {core:<38}{o.help}")
