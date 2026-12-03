"""Reading numbers (resources, loot, builders) off the screen.

The game font is stylised, so generic OCR is unreliable. The approach here is
symbol template matching: crop each digit 0-9 once from a screenshot and save
as templates/digits/<d>.png. Add templates/digits/slash.png to read builder
counts like "2/5". Regions to read are configured in config.yaml as
[x, y, w, h] boxes at your emulator resolution.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

# Template file stems that stand for non-digit symbols.
SYMBOLS = {"slash": "/"}


class DigitReader:
    def __init__(self, folder: str | Path, threshold: float = 0.8):
        self.threshold = threshold
        self.symbols: dict[str, np.ndarray] = {}
        for p in Path(folder).glob("*.png"):
            img = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                self.symbols[SYMBOLS.get(p.stem, p.stem)] = img

    def read_text(self, screen: np.ndarray, region: list[int]) -> str:
        """Return the symbols found in the region, left to right (e.g. "2/5")."""
        if not self.symbols:
            return ""
        x, y, w, h = region
        crop = screen[y : y + h, x : x + w]
        if crop.ndim == 3:
            crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        hits: list[tuple[int, str, float]] = []
        for sym, tpl in self.symbols.items():
            if tpl.shape[0] > crop.shape[0] or tpl.shape[1] > crop.shape[1]:
                continue
            res = cv2.matchTemplate(crop, tpl, cv2.TM_CCOEFF_NORMED)
            for yy, xx in zip(*np.where(res >= self.threshold)):
                hits.append((int(xx), sym, float(res[yy, xx])))
        if not hits:
            return ""
        # Non-max suppression along x: keep the best symbol per column cluster.
        hits.sort()
        chosen: list[tuple[int, str, float]] = []
        min_gap = max(1, min(t.shape[1] for t in self.symbols.values()) // 2)
        for h_ in hits:
            if chosen and h_[0] - chosen[-1][0] < min_gap:
                if h_[2] > chosen[-1][2]:
                    chosen[-1] = h_
            else:
                chosen.append(h_)
        return "".join(s for _, s, _ in chosen)

    def read(self, screen: np.ndarray, region: list[int]) -> int | None:
        digits = "".join(c for c in self.read_text(screen, region) if c.isdigit())
        return int(digits) if digits else None

    def read_fraction(self, screen: np.ndarray, region: list[int]) -> tuple[int, int] | None:
        """Read "a/b" (e.g. free builders "2/5"). None if it isn't in that shape."""
        text = self.read_text(screen, region)
        a, sep, b = text.partition("/")
        if not sep or not a.isdigit() or not b.isdigit():
            return None
        return int(a), int(b)
