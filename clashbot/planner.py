"""Upgrade planner: picks which upgrades to start given resources and free builders.

Upgrade data lives in data/upgrades.csv (fill it from the Clash wiki for your
town hall level). The planner is a greedy scheduler: it scores each affordable
upgrade by priority-weighted value per builder-hour and assigns free builders
to the best ones.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Upgrade:
    building: str
    to_level: int
    resource: str  # "gold" | "elixir" | "dark"
    cost: int
    hours: float
    priority: float  # higher = more important (offense/resources > walls, etc.)


def load_upgrades(path: str | Path) -> list[Upgrade]:
    with open(path, newline="") as f:
        return [
            Upgrade(
                r["building"],
                int(r["to_level"]),
                r["resource"],
                int(r["cost"]),
                float(r["hours"]),
                float(r["priority"]),
            )
            for r in csv.DictReader(f)
        ]


def score(u: Upgrade) -> float:
    # Prefer high-priority, short upgrades so builders cycle faster.
    return u.priority / max(u.hours, 0.25)


def plan(
    candidates: list[Upgrade],
    resources: dict[str, int],
    free_builders: int,
) -> list[Upgrade]:
    """Return the upgrades to start now, best first, respecting budget and builders."""
    budget = dict(resources)
    chosen: list[Upgrade] = []
    taken: set[str] = set()
    for u in sorted(candidates, key=score, reverse=True):
        if len(chosen) >= free_builders:
            break
        if u.building in taken:
            continue
        if budget.get(u.resource, 0) >= u.cost:
            budget[u.resource] -= u.cost
            chosen.append(u)
            taken.add(u.building)
    return chosen
