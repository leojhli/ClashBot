"""Record your base layout by clicking buildings on a screenshot.

    python -m clashbot --calibrate                 # live screenshot from the emulator
    python -m clashbot --calibrate --image shot.png

A window shows the screen with the anchor marked. Click a building, then type
its name in the terminal (it must match the `building` column of
data/upgrades.csv, e.g. gold_mine_1). Keys in the window: u = undo last,
s = save and quit, q = quit without saving.
"""
from __future__ import annotations

import cv2
import numpy as np

from .layout import BaseLayout
from .vision import TemplateLibrary

MAX_WIDTH = 1400  # shrink big screenshots so the window fits on screen


def _draw(screen: np.ndarray, layout: BaseLayout, ax: int, ay: int, scale: float) -> np.ndarray:
    img = screen.copy()
    cv2.drawMarker(img, (ax, ay), (0, 0, 255), cv2.MARKER_CROSS, 40, 3)
    cv2.putText(img, "anchor", (ax + 10, ay - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
    for name, (x, y) in layout.locate(ax, ay).items():
        cv2.circle(img, (x, y), 8, (0, 255, 0), -1)
        cv2.putText(img, name, (x + 10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    if scale != 1.0:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return img


def calibrate(
    screen: np.ndarray,
    ui: TemplateLibrary,
    anchor_name: str,
    layout_path: str,
) -> None:
    anchor = ui.find(screen, anchor_name)
    if anchor is None:
        raise SystemExit(
            f"Anchor template '{anchor_name}' not found. Crop it from this screen into "
            f"templates/{anchor_name}.png first."
        )
    existing = BaseLayout.load(layout_path)
    layout = existing if existing and existing.anchor == anchor_name else BaseLayout(anchor_name)

    scale = min(1.0, MAX_WIDTH / screen.shape[1])
    clicks: list[tuple[int, int]] = []

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            clicks.append((int(x / scale), int(y / scale)))

    win = "ClashBot calibrate (click building, u=undo, s=save, q=quit)"
    cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(win, on_mouse)
    order: list[str] = list(layout.buildings)

    while True:
        cv2.imshow(win, _draw(screen, layout, anchor.x, anchor.y, scale))
        key = cv2.waitKey(50) & 0xFF
        if clicks:
            x, y = clicks.pop(0)
            name = input(f"Name for building at ({x}, {y}) (blank to skip): ").strip()
            if name:
                layout.add(name, x, y, anchor.x, anchor.y)
                order.append(name)
        if key == ord("u") and order:
            removed = order.pop()
            layout.buildings.pop(removed, None)
            print(f"removed {removed}")
        elif key == ord("s"):
            layout.save(layout_path)
            print(f"saved {len(layout.buildings)} buildings to {layout_path}")
            break
        elif key == ord("q"):
            print("quit without saving")
            break
    cv2.destroyAllWindows()
