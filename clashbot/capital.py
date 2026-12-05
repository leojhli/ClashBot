"""Clan Capital: the Forge, Capital Gold contributions and Raid Weekend status.

One visit (every `capital_check_hours`):
  1. zoomed out at home, find the airship (template; the camera may be anywhere)
     and the Forge next to it; open the Forge and collect any finished Capital Gold
  2. take the airship to the Clan Capital
  3. read Raid Weekend: whether the clan has joined (only leaders can sign up)
  4. contribute Capital Gold to upgrades already in progress in the districts
     (a yellow "19418 / 24000" bar over a building). It never starts new upgrades:
     clans usually choose those together.
  5. Return Home

The Forge's Craft slots are left alone: crafting ties up a builder for days,
which the home village's upgrades need more.

Also here: the Loot Cart (loot lost on defense), collected from the home screen.
"""
from __future__ import annotations

import logging
import re
import time
from typing import TYPE_CHECKING

import cv2
import numpy as np

from . import ui
from .ocr import parse_duration, parse_fraction, parse_int
from .screens import Screen
from .vision import TemplateLibrary

if TYPE_CHECKING:
    from .bot import Bot

log = logging.getLogger("clashbot")


def progress_bars(img: np.ndarray, area=None) -> list[tuple[int, int]]:
    """Upgrades in progress on a district map: a small yellow bar ("19418 / 24000")
    over the building, with the purple Capital Gold icon at its left end. Returns
    the point to tap for each: the building just under its bar."""
    x0, y0, w, h = area or ui.DISTRICT_AREA
    hsv = cv2.cvtColor(img[y0 : y0 + h, x0 : x0 + w], cv2.COLOR_BGR2HSV).astype(int)
    H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    yellow = ((H >= 17) & (H <= 27) & (S > 200) & (V > 170)).astype(np.uint8)
    purple = (H >= 135) & (H <= 155) & (S > 180) & (V > 150)
    n, _, stats, _ = cv2.connectedComponentsWithStats(yellow, connectivity=4)
    out = []
    for bx, by, bw, bh, area_ in stats[1:n]:
        # A thin, mostly solid horizontal strip (its length is the progress) ...
        if not (3 <= bh <= 14 and bw >= 10 and bw >= 2 * bh and area_ >= 0.5 * bw * bh):
            continue
        # ... starting at the Capital Gold icon.
        if purple[max(0, by - 8) : by + bh + 8, max(0, bx - 20) : bx + 15].sum() >= 8:
            out.append((int(x0 + bx + ui.BAR_TO_BUILDING[0]), int(y0 + by + ui.BAR_TO_BUILDING[1])))
    return out


class ClanCapital:
    def __init__(self, bot: "Bot"):
        self.bot = bot
        self.cfg = bot.cfg
        self.state = bot.state
        self.reader = bot.reader
        self.lib = TemplateLibrary(self.cfg.get("capital_templates", "templates/capital"), threshold=0.85)

    # ---- schedule ---------------------------------------------------------------------
    def due(self) -> bool:
        return bool(self.cfg.get("clan_capital", True)) and self.state.get("capital_next_at", 0) <= time.time()

    def _schedule(self, hours: float | None = None) -> None:
        hours = self.cfg.get("capital_check_hours", 12) if hours is None else hours
        self.state["capital_next_at"] = time.time() + hours * 3600

    # ---- Loot Cart ----------------------------------------------------------------------
    def loot_cart(self, fill: dict[str, float]) -> bool:
        """On the zoomed home screen, the Loot Cart shows a "Collect" label above it.
        What doesn't fit stays in the cart (and its label stays up), so skip it while
        every storage is full, and don't retry more than once an hour."""
        if fill and all(v >= self.bot.full_at for v in fill.values()):
            return False
        if self.state.get("loot_cart_next_at", 0) > time.time():
            return False
        m = self.lib.find(self.bot.screen(), "loot_cart")
        if m is None:
            return False
        self.bot.tap((m.x, m.y + ui.LOOT_CART_BELOW_LABEL), wait=1.5)
        line = self.reader.find(self.bot.screen(), ui.SELECTED_BUTTONS, ("collect",))
        if line is None:
            log.info("loot cart: no Collect button after tapping it")
            self.bot.clear_selection()
            return False
        if self.bot.dry_run:
            log.info("[dry run] would collect the Loot Cart")
            self.bot.clear_selection()
            return False
        self.bot.tap(line.center, wait=2)
        self.state["loot_cart_next_at"] = time.time() + 3600
        log.info("collected the Loot Cart")
        self.bot.clear_selection()
        return True

    # ---- one visit ----------------------------------------------------------------------
    def visit(self) -> None:
        try:
            self._visit()
        finally:
            self.bot.go_home()
            self.bot._save_state()

    def _visit(self) -> None:
        if not self.bot.go_home():
            self._schedule(0.5)
            return
        self.bot.zoom_out()
        air = self.bot.find_scrolling(self.lib, "airship")
        if air is None:
            log.warning("capital: could not find the airship")
            self.bot.dump("capital_no_airship")
            self._schedule(1)
            return
        # Drag the airship to a fixed spot so the Forge beside it is on screen too.
        tx, ty = ui.AIRSHIP_SPOT
        self.bot.adb.swipe(800, 450, 800 + tx - air.x, 450 + ty - air.y, 1200)
        self.bot.wait(1)
        air = self.lib.find(self.bot.screen(), "airship") or air
        self.forge((air.x + ui.FORGE_FROM_AIRSHIP[0], air.y + ui.FORGE_FROM_AIRSHIP[1]))

        self.bot.tap((air.x, air.y), wait=4)
        if not self._wait_capital():
            log.warning("capital: the airship did not fly to the Clan Capital")
            self.bot.dump("capital_no_capital")
            self._schedule(1)
            return
        self.raid_status()
        self.contribute()
        self._schedule()

    def _wait_capital(self, timeout: float = 20) -> bool:
        return self.bot.wait_for(Screen.CAPITAL, timeout=timeout)

    # ---- Forge --------------------------------------------------------------------------
    def forge(self, pos: tuple[int, int]) -> None:
        self.bot.tap(pos, wait=2)
        img = self.bot.screen()
        if "forge" not in self.reader.read(img, ui.FORGE_TITLE).lower():
            log.info("capital: the Forge did not open")
            self.bot.go_home()
            self.bot.zoom_out()
            return
        collected = 0
        for _ in range(4):
            line = self.reader.find(img, ui.FORGE_SLOTS, ("collect",))
            if line is None:
                break
            if self.bot.dry_run:
                log.info("[dry run] would collect Capital Gold from the Forge")
                break
            self.bot.tap(line.center, wait=2)
            collected += 1
            img = self.bot.screen()
        busy = [ln.text for ln in self.reader.lines(img, ui.FORGE_SLOTS) if parse_duration(ln.text)]
        log.info("capital: forge %s; crafting %s", f"collected {collected} slot(s)" if collected else "nothing to collect",
                 ", ".join(busy) or "nothing")
        self.bot.tap(ui.FORGE_CLOSE, wait=1.5)

    # ---- Raid Weekend -------------------------------------------------------------------
    def raid_status(self) -> None:
        """Tap Start Raid. If the clan hasn't joined this weekend the game says to ask
        a leader; members can't join it themselves."""
        self.bot.tap(ui.CAPITAL_START_RAID, wait=3)
        img = self.bot.screen()
        text = " ".join(ln.text for ln in self.reader.lines(img, ui.RAID_DIALOG)).lower()
        ends = parse_duration(text.split("ends in")[-1]) if "ends in" in text else None
        if "leader" in text or "elder" in text:
            log.info("capital: Raid Weekend is on (ends in %s) but the clan hasn't joined; only a leader, "
                     "co-leader or elder can", f"{ends // 3600}h" if ends else "?")
            self.bot.tap(ui.RAID_DIALOG_CLOSE, wait=1.5)
        elif "weekend" in text and ends is None:
            log.info("capital: no Raid Weekend right now")
            self.bot.tap(ui.RAID_DIALOG_CLOSE, wait=1.5)
        else:
            # The clan is raiding: a raid map this bot can't play yet. Keep a picture of it.
            if self.state.get("capital_raid_seen", 0) < time.time():
                log.info("capital: the clan is raiding this weekend; raid attacks aren't automated yet")
                self.bot.dump("capital_raid_screen", img)
                self.state["capital_raid_seen"] = time.time() + 3 * 86400
        if self.bot.where() is not Screen.CAPITAL:
            self.bot.adb.back()
            self.bot.wait()
            self._wait_capital(10)

    # ---- contributions ------------------------------------------------------------------
    def capital_gold(self, img=None) -> int | None:
        text = self.reader.read(self.bot.screen() if img is None else img, ui.CAPITAL_GOLD, scale=2)
        return parse_int(re.sub(r"[oO]", "0", text))

    def contribute(self) -> None:
        gold = self.capital_gold()
        log.info("capital: %s Capital Gold", gold)
        if not gold or gold < self.cfg.get("capital_min_contribution", 1):
            return
        done: set[str] = set()
        for _ in range(2):   # the overview, then scrolled down for the lower districts
            for name, ln in self.district_labels():
                if name in done or not gold:
                    continue
                done.add(name)
                self.bot.tap((ln.center[0], ln.y + 70), wait=3)
                if not self._in_district(timeout=10):
                    log.info("capital: %s did not open", name)
                    self._back_to_overview()
                    continue
                gold = self.contribute_in_district(name, gold)
                self._back_to_overview()
            if not gold:
                break
            self.bot.adb.swipe(800, 650, 800, 250, 1200)
            self.bot.wait(1)
        if gold:
            log.info("capital: no upgrade in progress took the %s Capital Gold left", gold)

    def district_labels(self, img=None) -> list[tuple[str, object]]:
        out = []
        for ln in self.reader.lines(self.bot.screen() if img is None else img, ui.CAPITAL_DISTRICTS):
            t = ln.text.strip()
            if len(re.sub(r"[^A-Za-z]", "", t)) >= 5 and not t.lower().startswith(("level", "locked", "start", "raid")):
                out.append((t.lower(), ln))
        return out

    def _in_district(self, timeout: float = 0) -> bool:
        """The "Map" button shows once a district has loaded (the flight there takes a moment)."""
        end = time.time() + timeout
        while True:
            if "map" in self.reader.read(self.bot.screen(), ui.CAPITAL_MAP_LABEL, scale=2).lower():
                return True
            if time.time() >= end:
                return False
            self.bot.wait(1)

    def _back_to_overview(self) -> None:
        if self._in_district():
            self.bot.tap(ui.CAPITAL_MAP_BUTTON, wait=3)
        self._wait_capital(10)

    def contribute_in_district(self, district: str, gold: int) -> int:
        for spot in progress_bars(self.bot.screen()):
            if not gold:
                break
            self.bot.tap(spot, wait=1.5)
            up = self.reader.find(self.bot.screen(), ui.SELECTED_BUTTONS, ("upgrade",))
            if up is None:
                continue
            self.bot.tap(up.center, wait=2)
            img = self.bot.screen()
            title = self.reader.read(img, ui.UPGRADE_TITLE)
            progress = parse_fraction(self.reader.read(img, ui.CONTRIBUTE_PROGRESS))
            button = self.reader.find(img, ui.CONTRIBUTE_BUTTON, ("contribute",))
            if button is None or progress is None:
                self.bot.tap(ui.CAPITAL_POPUP_CLOSE, wait=1.5)
                continue
            if self.bot.dry_run:
                log.info("[dry run] would contribute %s Capital Gold in %s (%s, %s/%s)", gold, district, title, *progress)
                self.bot.tap(ui.CAPITAL_POPUP_CLOSE, wait=1.5)
                return 0
            self.bot.tap(button.center, wait=2.5)
            left = self.capital_gold()
            log.info("capital: contributed %s Capital Gold in %s (%s, was %s/%s)",
                     gold - (left or 0), district, title, *progress)
            gold = left or 0
            if self.bot.where() is Screen.UPGRADE_POPUP:
                self.bot.tap(ui.CAPITAL_POPUP_CLOSE, wait=1.5)
        return gold
