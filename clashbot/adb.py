"""Thin wrapper around ADB for screenshots and input on an Android emulator."""
from __future__ import annotations

import subprocess
import time

import cv2
import numpy as np


class ADB:
    def __init__(self, serial: str | None = None, adb_path: str = "adb"):
        self.adb_path = adb_path
        self.serial = serial

    def _cmd(self, *args: str) -> list[str]:
        base = [self.adb_path]
        if self.serial:
            base += ["-s", self.serial]
        return base + list(args)

    def connect(self) -> None:
        if self.serial and ":" in self.serial:
            subprocess.run([self.adb_path, "connect", self.serial], check=True, capture_output=True)

    def screenshot(self, tries: int = 4) -> np.ndarray:
        """Return the current screen as a BGR image. The emulator now and then fails a
        capture or sends a cut-off PNG; retry, reconnecting in between."""
        for attempt in range(tries):
            try:
                raw = subprocess.run(
                    self._cmd("exec-out", "screencap", "-p"), check=True, capture_output=True, timeout=20
                ).stdout
                img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                if img is not None:
                    return img
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                if attempt == tries - 1:
                    raise
            time.sleep(2 * (attempt + 1))
            try:
                self.connect()
            except subprocess.SubprocessError:
                pass
        raise RuntimeError("Failed to decode screenshot from ADB")

    def tap(self, x: int, y: int) -> None:
        subprocess.run(self._cmd("shell", "input", "tap", str(x), str(y)), check=True)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 300) -> None:
        subprocess.run(
            self._cmd("shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(ms)),
            check=True,
        )

    def back(self) -> None:
        subprocess.run(self._cmd("shell", "input", "keyevent", "4"), check=True)

    def pinch(self, gap_from: int, gap_to: int, device: str = "/dev/input/event0", steps: int = 20) -> None:
        """Two-finger pinch about the screen centre. Fingers closing (gap_to <
        gap_from) zooms the game out; opening zooms in, by about gap_to/gap_from.

        `input` can't do multi-touch, so this writes raw multi-touch events to
        the emulator's touchscreen. The fingers move along the portrait Y axis
        through the centre, which is the landscape X axis either way round.
        """
        cx, cy = 450, 800  # centre in the touchscreen's portrait coordinates
        script = ["d=" + device, "s(){ sendevent $d $1 $2 $3; }"]
        for i in range(steps + 1):
            gap = gap_from + (gap_to - gap_from) * i / steps
            a, b = int(cy - gap / 2), int(cy + gap / 2)
            if i == 0:
                script += [f"s 3 47 0; s 3 57 201; s 3 53 {cx}; s 3 54 {a}",
                           f"s 3 47 1; s 3 57 202; s 3 53 {cx}; s 3 54 {b}", "s 1 330 1; s 0 0 0"]
            else:
                script.append(f"s 3 47 0; s 3 54 {a}; s 3 47 1; s 3 54 {b}; s 0 0 0")
        script.append("s 3 47 0; s 3 57 -1; s 3 47 1; s 3 57 -1; s 1 330 0; s 0 0 0")
        subprocess.run(self._cmd("shell", "\n".join(script)), check=True)

    def pinch_in(self, device: str = "/dev/input/event0") -> None:
        """Zoom the game all the way out."""
        self.pinch(900, 100, device)
