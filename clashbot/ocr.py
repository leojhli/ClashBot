"""Reading numbers (resources, loot, builders) off the screen.

The game font is stylised, so generic OCR is unreliable. The approach here is
digit template matching: crop each digit 0-9 once from a screenshot and save as
templates/digits/<d>.png. Regions to read are configured in config.yaml as
[x, y, w, h] boxes at your emulator resolution.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


class DigitReader:
    def __init__(self, folder: str | Path, threshold: float = 0.8):
        self.threshold = threshold
        self.digits: dict[str, np.ndarray] = {}
        for p in Path(folder).glob("*.png"):
            img = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                self.digits[p.stem] = img

    def read(self, screen: np.ndarray, region: list[int]) -> int | None:
        x, y, w, h = region
        crop = cv2.cvtColor(screen[y : y + h, x : x + w], cv2.COLOR_BGR2GRAY)
        hits: list[tuple[int, str, float]] = []
        for d, tpl in self.digits.items():
            if tpl.shape[0] > crop.shape[0] or tpl.shape[1] > crop.shape[1]:
                continue
            res = cv2.matchTemplate(crop, tpl, cv2.TM_CCOEFF_NORMED)
            for yy, xx in zip(*np.where(res >= self.threshold)):
                hits.append((int(xx), d, float(res[yy, xx])))
        if not hits:
            return None
        # non-max suppression along x: keep best digit per column cluster
        hits.sort()
        chosen: list[tuple[int, str, float]] = []
        min_gap = min(t.shape[1] for t in self.digits.values()) // 2
        for h_ in hits:
            if chosen and h_[0] - chosen[-1][0] < min_gap:
                if h_[2] > chosen[-1][2]:
                    chosen[-1] = h_
            else:
                chosen.append(h_)
        return int("".join(d for _, d, _ in chosen))
