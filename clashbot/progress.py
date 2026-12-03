"""Tracks which upgrades are finished and which are still running.

Stored in data/progress.json:
  {"levels":  {"laboratory": 7, ...},
   "running": {"army_camp_1": {"to_level": 6, "finish": 1733270000.0}, ...}}
"""
from __future__ import annotations

import json
from pathlib import Path

from .planner import Upgrade


class Progress:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.levels: dict[str, int] = {}
        self.running: dict[str, dict] = {}
        if self.path.exists():
            data = json.loads(self.path.read_text())
            self.levels = {k: int(v) for k, v in data.get("levels", {}).items()}
            self.running = data.get("running", {})

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"levels": self.levels, "running": self.running}, indent=2, sort_keys=True)
        )

    def refresh(self, now: float) -> None:
        """Move upgrades whose timer has run out into the finished levels."""
        for name, r in list(self.running.items()):
            if r["finish"] <= now:
                self.levels[name] = max(self.levels.get(name, 0), int(r["to_level"]))
                del self.running[name]

    def busy_count(self, now: float) -> int:
        self.refresh(now)
        return len(self.running)

    def start(self, u: Upgrade, now: float) -> None:
        self.running[u.building] = {"to_level": u.to_level, "finish": now + u.hours * 3600}

    def candidates(self, upgrades: list[Upgrade], now: float) -> list[Upgrade]:
        """For each idle building, the next upgrade it hasn't had yet."""
        self.refresh(now)
        best: dict[str, Upgrade] = {}
        for u in upgrades:
            if u.building in self.running:
                continue
            if u.to_level <= self.levels.get(u.building, 0):
                continue
            cur = best.get(u.building)
            if cur is None or u.to_level < cur.to_level:
                best[u.building] = u
        return list(best.values())
