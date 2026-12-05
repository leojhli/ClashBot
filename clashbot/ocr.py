"""Reading text off the screen with RapidOCR (ONNX models, runs on the CPU).

Two ways to read:
- `read(img, box)`: recognition only, for a box that holds one line of text
  at a known place (resources, loot, buttons). About 0.1 s.
- `lines(img, box)`: finds every line of text in a region first, then reads
  each one. Used for lists like the Build menu. Several seconds.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import cv2
import numpy as np

_DURATION = re.compile(r"(\d+)\s*([dhms])", re.IGNORECASE)
_UNIT = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_int(text: str | None) -> int | None:
    digits = re.sub(r"\D", "", text or "")
    return int(digits) if digits else None


def parse_fraction(text: str | None) -> tuple[int, int] | None:
    m = re.search(r"(\d+)\s*/\s*(\d+)", text or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def parse_duration(text: str | None) -> int | None:
    """'3d 6h' -> seconds, '13H7M' -> seconds. None if no time is found."""
    # OCR often reads a lone "1" before a unit as I, l or | ("Id 12h" is "1d 12h").
    text = re.sub(r"(?<![\w])[Il|](?=\s*[dhmDHM]\b)", "1", text or "")
    parts = _DURATION.findall(text)
    if not parts:
        return None
    return sum(int(n) * _UNIT[u.lower()] for n, u in parts)


@dataclass
class Line:
    x: int
    y: int
    w: int
    h: int
    text: str

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2


class TextReader:
    def __init__(self) -> None:
        self._engine = None

    @property
    def engine(self):
        if self._engine is None:
            from rapidocr_onnxruntime import RapidOCR

            self._engine = RapidOCR()
        return self._engine

    def read(self, img: np.ndarray, box: tuple[int, int, int, int], pad: int = 8, scale: float = 1.0) -> str:
        """`scale=2` helps small text where the model merges characters (e.g. '11h' -> '1h')."""
        x, y, w, h = box
        crop = img[max(0, y) : y + h, max(0, x) : x + w]
        if crop.size == 0:
            return ""
        if scale != 1.0:
            crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        crop = cv2.copyMakeBorder(crop, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
        res, _ = self.engine(crop, use_det=False, use_cls=False)
        return res[0][0].strip() if res else ""

    def read_int(self, img, box) -> int | None:
        return parse_int(self.read(img, box))

    def read_fraction(self, img, box) -> tuple[int, int] | None:
        return parse_fraction(self.read(img, box))

    def read_duration(self, img, box) -> int | None:
        return parse_duration(self.read(img, box, scale=2))

    def lines(self, img: np.ndarray, box: tuple[int, int, int, int], scale: float = 0.75) -> list[Line]:
        """Every line of text in `box`, top to bottom, with absolute positions."""
        x0, y0, w, h = box
        region = img[y0 : y0 + h, x0 : x0 + w]
        small = cv2.resize(region, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        boxes, _ = self.engine(small, use_det=True, use_cls=False, use_rec=False)
        out: list[Line] = []
        for b in boxes or []:
            pts = np.array(b) / scale
            bx0, by0 = pts.min(0).astype(int)
            bx1, by1 = pts.max(0).astype(int)
            text = self.read(region, (bx0 - 3, by0 - 3, bx1 - bx0 + 6, by1 - by0 + 6), pad=6)
            if text:
                out.append(Line(x0 + bx0, y0 + by0, bx1 - bx0, by1 - by0, text))
        out.sort(key=lambda ln: (ln.y, ln.x))
        return out

    def find(self, img, box, words: tuple[str, ...]) -> Line | None:
        """First line in `box` whose text contains one of `words` (case-insensitive)."""
        for ln in self.lines(img, box):
            t = ln.text.lower()
            if any(w in t for w in words):
                return ln
        return None


def bar_fill(img: np.ndarray, resource: str, row_y: int, x_range: tuple[int, int]) -> float:
    """How full a storage bar is (0..1). Bars fill from the right."""
    x0, x1 = x_range
    hsv = cv2.cvtColor(img[row_y - 8 : row_y + 8, x0:x1], cv2.COLOR_BGR2HSV)
    s, v = hsv[:, :, 1].astype(int), hsv[:, :, 2].astype(int)
    if resource == "gold":
        filled = (s > 120) & (v > 190)
    elif resource == "elixir":
        filled = (s > 110) & (v > 170)
    else:  # dark elixir: the filled part is a brighter grey-purple than the empty part
        filled = (v > 85) & (s < 150)
    col = filled.mean(0) > 0.5
    # Fill starts at the first column where a run of 12 filled columns begins.
    # (White digits sit on top of the bar, so the run test skips over them.)
    run = np.convolve(col.astype(int), np.ones(12, int), mode="valid")
    starts = np.nonzero(run >= 10)[0]
    if len(starts) == 0:
        return 0.0
    return round((x1 - x0 - starts[0]) / (x1 - x0), 3)
