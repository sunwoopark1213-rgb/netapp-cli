"""클러스터 상태를 JSON 파일(data/cluster_state.json)로 저장/로드."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from . import seed
from .core import CliError


class State:
    def __init__(self, path):
        self.path = Path(path)
        self.data: dict = {}

    # ---------------------------------------------------------- 저장/로드
    def load(self, reset: bool = False) -> None:
        if reset or not self.path.exists():
            self.data = seed.build()
            self.save()
        else:
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)
            if self._migrate():
                self.save()

    def _migrate(self) -> bool:
        """이전 버전 상태 파일에 새 항목(데이터 보호, NAS, 성능, 보안, 하드웨어 등)이 없으면 채움."""
        fresh = seed.build()
        d, changed = self.data, False
        for key, value in fresh.items():
            if key not in d:
                d[key] = value
                changed = True
        if "nas" in fresh and not any(v["name"] == "NAS_DR_root" for v in d["volumes"]):
            have = {(v["vserver"], v["name"]) for v in d["volumes"]}
            d["volumes"] += [v for v in fresh["volumes"] if (v["vserver"], v["name"]) not in have]
            names = {v["name"] for v in d["vservers"]}
            d["vservers"] += [v for v in fresh["vservers"] if v["name"] not in names]
            have_s = {(x["volume"], x["name"]) for x in d["snapshots"]}
            d["snapshots"] += [x for x in fresh["snapshots"] if x.get("ext") and (x["volume"], x["name"]) not in have_s]
            changed = True
        for v in d["volumes"]:
            v.setdefault("export_policy", "default")
            v.setdefault("snap_policy", "default" if v["vserver"] == "NAS" else "none")
        for l in d["lifs"]:
            l.setdefault("admin", "up")
        for p in d["ports"]:
            p.setdefault("sfp", {"state": "ok", "rx_dbm": -3.1, "tx_dbm": -2.2})
        return changed

    def reset(self) -> None:
        self.data = seed.build()
        self.save()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    # ---------------------------------------------------------- 조회 헬퍼
    @property
    def cluster_name(self) -> str:
        return self.data["cluster"]["name"]

    @property
    def nodes(self) -> list:
        return self.data["cluster"]["nodes"]

    def node_id(self, node: str) -> int:
        return seed.NODE_IDS.get(node, 0)

    def valid_node(self, value: str) -> str:
        for n in self.nodes:
            if n.lower() == value.lower():
                return n
        raise CliError(f'command failed: "{value}" is not a valid node name. '
                       f'Valid nodes: {", ".join(self.nodes)}')

    def disk(self, name: str) -> dict:
        for d in self.data["disks"]:
            if d["name"] == name:
                return d
        raise CliError(f'command failed: Disk "{name}" not found.')

    def aggr(self, name: str) -> dict:
        for a in self.data["aggregates"]:
            if a["name"] == name:
                return a
        raise CliError(f'command failed: Aggregate "{name}" not found.')

    def port(self, node: str, name: str):
        for p in self.data.get("ports", []):
            if p["node"] == node and p["port"] == name:
                return p
        return None

    # ---------------------------------------------------------- 변경 헬퍼
    def add_event(self, node: str, severity: str, name: str, message: str) -> None:
        self.data["events"].append({
            "time": datetime.now().strftime(seed.ISO), "node": node,
            "severity": severity, "name": name, "message": message})

    def sync_health(self) -> None:
        """SP/포트/하드웨어/인증서 상태에 맞춰 알림과 서브시스템 상태를 다시 계산."""
        from . import health
        d = self.data
        now = datetime.now()
        specs = health.derive(d, now)
        old = {(a["node"], a["id"], a["resource"]): a for a in d["alerts"]}
        keep = [a for a in d["alerts"] if a["id"] not in health.MANAGED_IDS]
        new = [old.get((s["node"], s["id"], s["resource"])) or health.build_alert(s, now) for s in specs]
        d["alerts"] = keep + new
        d["subsystems"].update(health.subsystems(d, specs))
