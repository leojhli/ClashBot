"""Achievement rewards (gems and XP), claimed from the profile.

Every `achievements_check_hours`, open the profile and walk the achievement list
of each village tab; a finished achievement shows a "Claim Reward" button.
Nothing here costs anything: the only button tapped is one that says "claim".
"""
from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from . import ui
from .screens import Screen

if TYPE_CHECKING:
    from .bot import Bot

log = logging.getLogger("clashbot")


class Achievements:
    def __init__(self, bot: "Bot"):
        self.bot = bot
        self.cfg = bot.cfg
        self.state = bot.state
        self.reader = bot.reader

    def due(self) -> bool:
        return bool(self.cfg.get("achievements", True)) and self.state.get("achievements_next_at", 0) <= time.time()

    def visit(self) -> int:
        """Claim every finished achievement. Returns how many were claimed."""
        claimed = 0
        try:
            self.bot.tap(ui.PROFILE_OPEN, wait=2.5)
            if not self.profile_open():
                log.info("achievements: the profile did not open")
                return 0
            for tab, pos in ui.PROFILE_TABS.items():
                self.bot.tap(pos, wait=2)
                claimed += self._walk(tab)
            log.info("achievements: claimed %d reward(s)", claimed)
            self.state["achievements_next_at"] = time.time() + self.cfg.get("achievements_check_hours", 12) * 3600
        finally:
            if self.profile_open():
                self.bot.tap(ui.PROFILE_CLOSE, wait=1.5)
            if self.bot.where() is not Screen.HOME:
                self.bot.go_home()
        return claimed

    def profile_open(self, img=None) -> bool:
        """The profile's village tabs ("Home Village", "Builder Base", "Clan Capital")."""
        lines = self.reader.lines(self.bot.screen() if img is None else img, ui.PROFILE_TAB_LABELS)
        text = " ".join(ln.text for ln in lines).lower()
        return sum(w in text for w in ("home", "builder", "capital")) >= 2

    def _walk(self, tab: str, max_pages: int = 25) -> int:
        claimed, last = 0, None
        for _ in range(max_pages):
            img = self.bot.screen()
            lines = self.reader.lines(img, ui.PROFILE_LIST)
            for ln in lines:
                if "claim" not in ln.text.lower():
                    continue
                if self.bot.dry_run:
                    log.info("[dry run] would claim an achievement reward in %s", tab)
                    continue
                self.bot.tap(ln.center, wait=2.5)
                claimed += 1
                log.info("achievements: claimed a reward in %s", tab)
            page = tuple(ln.text for ln in lines)
            if page == last:
                break      # the list stopped moving: the end
            last = page
            self.bot.adb.swipe(800, 750, 800, 300, 900)
            self.bot.wait(1.2)
        return claimed
