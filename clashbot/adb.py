"""Thin wrapper around ADB for screenshots and input on an Android emulator."""
from __future__ import annotations

import subprocess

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

    def screenshot(self) -> np.ndarray:
        """Return the current screen as a BGR image."""
        raw = subprocess.run(
            self._cmd("exec-out", "screencap", "-p"), check=True, capture_output=True
        ).stdout
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise RuntimeError("Failed to decode screenshot from ADB")
        return img

    def tap(self, x: int, y: int) -> None:
        subprocess.run(self._cmd("shell", "input", "tap", str(x), str(y)), check=True)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 300) -> None:
        subprocess.run(
            self._cmd("shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(ms)),
            check=True,
        )

    def back(self) -> None:
        subprocess.run(self._cmd("shell", "input", "keyevent", "4"), check=True)
