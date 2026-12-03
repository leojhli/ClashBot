"""Screen understanding: template matching for UI, YOLO hook for buildings."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class Match:
    name: str
    x: int  # center x
    y: int  # center y
    score: float


class TemplateLibrary:
    """Loads every PNG in templates/ and finds them on screen.

    Crop UI elements (attack button, next button, collect icons, ...) from your
    own emulator screenshots at the resolution you run the bot at, and save them
    as templates/<name>.png.
    """

    def __init__(self, folder: str | Path, threshold: float = 0.85):
        self.threshold = threshold
        self.templates: dict[str, np.ndarray] = {}
        for p in Path(folder).glob("*.png"):
            img = cv2.imread(str(p), cv2.IMREAD_COLOR)
            if img is not None:
                self.templates[p.stem] = img

    def find(self, screen: np.ndarray, name: str) -> Match | None:
        tpl = self.templates.get(name)
        if tpl is None:
            return None
        res = cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(res)
        if score < self.threshold:
            return None
        h, w = tpl.shape[:2]
        return Match(name, loc[0] + w // 2, loc[1] + h // 2, float(score))

    def find_all(self, screen: np.ndarray, name: str, min_dist: int = 20) -> list[Match]:
        tpl = self.templates.get(name)
        if tpl is None:
            return []
        res = cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(res >= self.threshold)
        h, w = tpl.shape[:2]
        matches: list[Match] = []
        for x, y in sorted(zip(xs, ys), key=lambda p: -res[p[1], p[0]]):
            cx, cy = int(x + w // 2), int(y + h // 2)
            if all(abs(cx - m.x) > min_dist or abs(cy - m.y) > min_dist for m in matches):
                matches.append(Match(name, cx, cy, float(res[y, x])))
        return matches


class BuildingDetector:
    """Optional YOLO detector for buildings (collectors, storages, defenses).

    Train with ultralytics on labeled screenshots, then point config.yaml at the
    weights file. Returns an empty list if no model is configured.
    """

    def __init__(self, weights: str | None):
        self.model = None
        if weights and Path(weights).exists():
            from ultralytics import YOLO

            self.model = YOLO(weights)

    def detect(self, screen: np.ndarray, conf: float = 0.4) -> list[Match]:
        if self.model is None:
            return []
        out: list[Match] = []
        for r in self.model(screen, conf=conf, verbose=False):
            for box, cls, score in zip(r.boxes.xyxy, r.boxes.cls, r.boxes.conf):
                x1, y1, x2, y2 = box.tolist()
                out.append(
                    Match(r.names[int(cls)], int((x1 + x2) / 2), int((y1 + y2) / 2), float(score))
                )
        return out
