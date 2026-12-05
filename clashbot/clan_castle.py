"""Clan Castle troop requests, sent from clan chat.

The chat's castle button sends a request with your saved troops, spells and
message (set them in the game; the bot never edits them). After sending, the
button shows a cooldown timer and a gem price: tapping it then opens a
"Request Now!" offer to skip the wait for gems, so the bot only taps the button
when it shows the plain "+" bubble, and closes that offer if it ever shows up.
"""
from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from . import ui
from .ocr import parse_duration
from .vision import TemplateLibrary

if TYPE_CHECKING:
    from .bot import Bot

log = logging.getLogger("clashbot")


class ClanCastle:
    def __init__(self, bot: "Bot"):
        self.bot = bot
        self.cfg = bot.cfg
        self.state = bot.state
        self.reader = bot.reader
        self.lib = TemplateLibrary(self.cfg.get("clan_templates", "templates/clan"), threshold=0.92)

    def due(self) -> bool:
        return bool(self.cfg.get("clan_castle_request", True)) and self.state.get("cc_request_next_at", 0) <= time.time()

    def _schedule(self, seconds: float) -> None:
        self.state["cc_request_next_at"] = time.time() + seconds

    def _retry(self) -> None:
        self._schedule(self.cfg.get("cc_request_retry_minutes", 30) * 60)

    def ready(self, img) -> bool:
        """The request button shows the plain "+" bubble (no cooldown, no gem price)."""
        return self.lib.find(img, "request_ready") is not None

    def cooldown(self, img) -> int | None:
        return parse_duration(self.reader.read(img, ui.CHAT_REQUEST_TIMER, scale=2))

    def request(self) -> bool:
        """Open clan chat and send a troop request if the button is ready. True if sent."""
        try:
            return self._request()
        finally:
            self._close_chat()

    def _request(self) -> bool:
        self.bot.tap(ui.CHAT_OPEN, wait=2.5)
        img = self.bot.screen()
        if not self.chat_open(img):
            log.info("clan castle: clan chat did not open")
            self._retry()
            return False
        if not self.ready(img):
            left = self.cooldown(img)
            if left:
                log.info("clan castle: request on cooldown (%sm left)", left // 60)
                self._schedule(left + 15)
            else:
                log.info("clan castle: the request button isn't available")
                self.bot.dump("cc_request_unavailable", img)
                self._retry()
            return False
        self.bot.tap(ui.CHAT_REQUEST, wait=2)
        img = self.bot.screen()
        title = self.reader.read(img, ui.REQUEST_TITLE).lower()
        if "reinforcement" not in title:
            # Never pay: anything else (like "Request Now!", which costs gems) gets closed.
            log.warning("clan castle: unexpected dialog %r; closing it", title)
            self.bot.dump("cc_request_dialog", img)
            self._retry()
            return False
        send = self.reader.find(img, ui.REQUEST_BUTTONS, ("send",))
        if send is None or self.bot.dry_run:
            log.info("[dry run] would send a troop request" if send else "clan castle: no Send button")
            self.bot.tap(ui.REQUEST_CANCEL, wait=1.5)
            self._retry()
            return False
        self.bot.tap(send.center, wait=2)
        left = self.cooldown(self.bot.screen())
        log.info("clan castle: sent a troop request (next in %s)", f"{left // 60}m" if left else "?")
        self._schedule((left or 600) + 15)
        return True

    def _close_chat(self) -> None:
        img = self.bot.screen()
        if "request now" in self.reader.read(img, ui.GEM_OFFER_TITLE).lower():
            self.bot.tap(ui.GEM_OFFER_CLOSE, wait=1.5)
            img = self.bot.screen()
        if "reinforcement" in self.reader.read(img, ui.REQUEST_TITLE).lower():
            self.bot.tap(ui.REQUEST_CANCEL, wait=1.5)
            img = self.bot.screen()
        if self.chat_open(img):
            self.bot.tap(ui.CHAT_CLOSE, wait=1.5)

    def chat_open(self, img) -> bool:
        text = self.reader.read(img, ui.CHAT_INPUT).lower()   # "Clan Message..." (often "Clan Messae.")
        return "clan" in text and "mess" in text
