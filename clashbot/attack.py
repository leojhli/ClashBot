"""Troop bar reading and deploy positions for a farming attack.

Deploy plan (works for air armies like mass Dragons and for ground farming):
troops spread along one edge of the base, heroes and clan castle at the
middle of that edge, the first spell type (e.g. Rage) along the path into
the base, remaining spells near the core, then hero abilities.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import cv2
import numpy as np

from . import ui


@dataclass
class Card:
    cx: int
    count: int | None   # "x13" -> 13; None for heroes / clan castle / siege
    kind: str = ""      # "troop", "single", "spell"


def find_cards(img: np.ndarray) -> list[int]:
    """Centre x of every card in the troop bar (cards are separated by dark gaps)."""
    y0, y1 = ui.TROOP_BAND_Y
    v = cv2.cvtColor(img[y0:y1], cv2.COLOR_BGR2HSV)[:, :, 2]
    dark = v < 70
    gap = dark.mean(0) > 0.8
    spans, start = [], None
    for x in range(v.shape[1]):
        if not gap[x] and start is None:
            start = x
        if gap[x] and start is not None:
            spans.append((start, x))
            start = None
    if start is not None:
        spans.append((start, v.shape[1]))
    # Real cards are ~110px wide and mostly bright. Empty slots (dashed outlines
    # over the dark bar, e.g. an empty clan castle) are wide but mostly dark.
    return [(a + b) // 2 for a, b in spans if 80 <= b - a <= 140 and dark[:, a:b].mean() < 0.5]


def parse_count(label: str) -> int | None:
    m = re.fullmatch(r"\s*[xX×]\s*(\d{1,3})\s*", label or "")
    return int(m.group(1)) if m else None


def classify_cards(cards: list[Card]) -> list[Card]:
    """Counted cards before the first uncounted one are troops; uncounted cards are
    heroes / clan castle / siege ('single'); counted cards after those are spells."""
    seen_single = False
    for c in cards:
        if c.count is None:
            c.kind = "single"
            seen_single = True
        else:
            c.kind = "spell" if seen_single else "troop"
    return cards


def _edge(offset: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    a, b = np.array(ui.MAP_LEFT, float), np.array(ui.MAP_TOP, float)
    d = (b - a) / np.linalg.norm(b - a)
    outward = np.array([d[1], -d[0]])  # perpendicular, pointing away from the base centre
    if np.dot(outward, np.array(ui.MAP_CENTER) - a) > 0:
        outward = -outward
    return a + outward * offset, b + outward * offset, outward


def edge_points(n: int, start: float = 0.12, end: float = 0.88, offset: float = 30) -> list[tuple[int, int]]:
    """n deploy points spread along the top-left edge, just outside the boundary."""
    a, b, _ = _edge(offset)
    if n <= 0:
        return []
    ts = [0.5] if n == 1 else np.linspace(start, end, n)
    return [tuple(int(round(v)) for v in a + (b - a) * t) for t in ts]


def edge_middle(offset: float = 12) -> tuple[int, int]:
    return edge_points(1, offset=offset)[0]


def path_points(n: int, depth_start: float = 0.25, depth_end: float = 0.55) -> list[tuple[int, int]]:
    """Points from the middle of the attack edge toward the base centre."""
    m = np.array(edge_middle(offset=0), float)
    c = np.array(ui.MAP_CENTER, float)
    if n <= 0:
        return []
    ds = [(depth_start + depth_end) / 2] if n == 1 else np.linspace(depth_start, depth_end, n)
    return [tuple(int(round(v)) for v in m + (c - m) * d) for d in ds]
