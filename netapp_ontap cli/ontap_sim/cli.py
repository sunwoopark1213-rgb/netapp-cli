"""프로그램 진입점: 로그인 -> 셸 -> (exit 하면) 다시 로그인."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from .auth import login
from .logger import NullLogger, SessionLogger
from .shell import Shell
from .state import State

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="NetApp ONTAP CLI practice simulator")
    ap.add_argument("--reset", action="store_true", help="초기 상태(로그 기준)로 되돌리고 시작")
    ap.add_argument("--state", default=str(ROOT / "data" / "cluster_state.json"),
                    help="상태 저장 파일 경로")
    ap.add_argument("--no-log", action="store_true", help="logs/ 에 세션 로그를 남기지 않음")
    args = ap.parse_args(argv)

    if os.name == "nt":
        os.system("")          # Windows 콘솔에서 ANSI(페이저 줄지우기) 활성화

    state = State(args.state)
    state.load(reset=args.reset)
    logger = NullLogger() if args.no_log else SessionLogger(ROOT / "logs")

    print("[ontap-sim] 로그인 화면에서 Ctrl+C 를 누르면 프로그램이 종료됩니다.\n")
    try:
        while True:
            user = login(state, logger)
            if user is None:
                break
            Shell(state, user, logger).run()
            print()                       # exit 하면 콘솔처럼 다시 login: 으로
    finally:
        logger.close()
    return 0
