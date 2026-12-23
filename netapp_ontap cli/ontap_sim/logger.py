"""MobaXterm 로그처럼 세션 입출력을 logs/ 폴더에 저장."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path


class NullLogger:
    def write(self, text: str = "") -> None:
        pass

    def close(self) -> None:
        pass


class SessionLogger:
    def __init__(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        self.path = directory / f"session_{now:%Y%m%d_%H%M%S}.log"
        self._f = open(self.path, "a", encoding="utf-8")
        bar = "=~" * 11 + "="
        self.write(f"{bar} ontap-sim log {now:%Y.%m.%d %H:%M:%S}\n{bar}\n")

    def write(self, text: str = "") -> None:
        self._f.write(text + "\n")
        self._f.flush()

    def close(self) -> None:
        self._f.close()
