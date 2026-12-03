"""Where each building sits on your base, relative to an anchor landmark.

The camera position on the home screen shifts slightly between sessions, so
building positions are stored as pixel offsets from an anchor (usually the
town hall), found with template matching each time. Record the layout once
with `python -m clashbot --calibrate`.

Assumes the zoom level is the same as when you calibrated (the game opens at
a consistent default zoom).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class BaseLayout:
    anchor: str
    buildings: dict[str, tuple[int, int]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path) -> BaseLayout | None:
        p = Path(path)
        if not p.exists():
            return None
        data = yaml.safe_load(p.read_text()) or {}
        return cls(
            anchor=data["anchor"],
            buildings={k: (int(v[0]), int(v[1])) for k, v in (data.get("buildings") or {}).items()},
        )

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        data = {"anchor": self.anchor, "buildings": {k: list(v) for k, v in self.buildings.items()}}
        p.write_text(yaml.safe_dump(data, sort_keys=True))

    def add(self, name: str, x: int, y: int, anchor_x: int, anchor_y: int) -> None:
        self.buildings[name] = (x - anchor_x, y - anchor_y)

    def locate(self, anchor_x: int, anchor_y: int) -> dict[str, tuple[int, int]]:
        """Absolute screen positions of every building given the anchor's position."""
        return {k: (anchor_x + dx, anchor_y + dy) for k, (dx, dy) in self.buildings.items()}
