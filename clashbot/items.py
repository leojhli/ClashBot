"""Magic items: use only spare ones.

A spare item is one held over its cap ("7/5": two spare). Items at or under their
cap are never used, nor are books, hammers, runes or anything without a count over
its cap. Spares only go where they help:
  - Research Potion: when the lab is busy for more than an hour
  - Builder Potion: when every builder is busy for more than an hour
  - Power Potion, Hero Potion: right before an attack (they last an hour)
Others are left for you: Resource, Super, Pet and Training potions, and the
Clock Tower Potion, which only works from the Builder Base's Clock Tower (whose
boost button costs gems once the potions run out, so the bot never presses it).

The item popup also has a "Sell" button; only the line reading "Use" is tapped.
"""
from __future__ import annotations

import logging
import re
import time

import cv2
import numpy as np
from difflib import SequenceMatcher
from typing import TYPE_CHECKING

from . import ui
from .screens import Screen

if TYPE_CHECKING:
    from .bot import Bot

log = logging.getLogger("clashbot")

BATTLE = ("power potion", "hero potion")
USEFUL = BATTLE + ("research potion", "builder potion")
POTIONS = USEFUL + ("clock tower potion", "resource potion", "super potion", "pet potion", "training potion")


def parse_count(text: str) -> tuple[int, int] | None:
    """'7/5' -> (7, 5)."""
    m = re.fullmatch(r"\s*(\d{1,2})\s*/\s*(\d{1,2})\s*", text or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def item_kind(title: str) -> str | None:
    """The item popup's title, as OCR reads it ("ReseaRCH PtioON", "POowe PotioN"),
    -> the potion it names. Matched on the first word against every potion, so a
    misread Resource Potion can't pass for a Research Potion."""
    words = re.findall(r"[a-z]+", title.lower())
    if not words or any(w in words for w in ("book", "hammer", "rune", "shovel", "of")):
        return None
    best, score = None, 0.0
    for name in POTIONS:
        r = SequenceMatcher(None, words[0], name.split()[0]).ratio()
        if r > score:
            best, score = name, r
    return best if score >= 0.75 and best in USEFUL else None


def confirm_spends_potion(img, label: str) -> bool:
    """The confirm dialog's button: blue, reading "1" (one potion)."""
    x, y, w, h = ui.ITEM_CONFIRM_BUTTON
    hsv = cv2.cvtColor(img[y : y + h, x : x + w], cv2.COLOR_BGR2HSV).reshape(-1, 3)
    hue, sat = np.median(hsv[:, 0]), np.median(hsv[:, 1])
    return 95 <= hue <= 115 and sat > 100 and label.strip() in ("1", "l", "I", "|")


class MagicItems:
    def __init__(self, bot: "Bot"):
        self.bot = bot
        self.cfg = bot.cfg
        self.state = bot.state
        self.reader = bot.reader

    def enabled(self) -> bool:
        return self.cfg.get("magic_items", "spare") == "spare"

    def due(self) -> bool:
        return self.enabled() and self.state.get("items_next_at", 0) <= time.time()

    # ---- reading the panel ------------------------------------------------------------
    def spare_slots(self, img) -> list[tuple[tuple[int, int], int]]:
        """(where to tap the item, how many are spare) for every count over its cap."""
        out = []
        for ln in self.reader.lines(img, ui.ITEMS_GRID):
            c = parse_count(ln.text)
            if c and c[0] > c[1]:
                out.append(((ln.center[0], ln.y - ui.ITEM_ABOVE_COUNT), c[0] - c[1]))
        return out

    def _wanted(self, kind: str | None, battle: bool) -> bool:
        now = time.time()
        busy = lambda key: self.state.get(key, 0) > now + 3600
        if battle:
            return kind in BATTLE
        if kind == "research potion":
            return busy("lab_free_at")
        if kind == "builder potion":
            return busy("next_builder_free")
        return False

    # ---- one pass -----------------------------------------------------------------------
    def visit(self) -> list[str]:
        """Use spare items that help now; remember which battle potions are spare."""
        return self._pass(battle=False)

    def use_battle_potions(self) -> list[str]:
        if not self.state.get("spare_battle_potions") or self.state.get("battle_potion_until", 0) > time.time():
            return []   # none spare, or the last one is still working
        return self._pass(battle=True)

    def _pass(self, battle: bool) -> list[str]:
        used: list[str] = []
        try:
            used = self._walk(battle)
        finally:
            self._close()
        if not battle:
            self.state["items_next_at"] = time.time() + self.cfg.get("magic_items_check_hours", 6) * 3600
        return used

    def _walk(self, battle: bool) -> list[str]:
        self.bot.tap(ui.ITEMS_OPEN, wait=2.5)
        img = self.bot.screen()
        if "magic" not in self.reader.read(img, ui.ITEMS_TITLE).lower():
            log.info("items: the Magic Items panel did not open")
            return []
        used, battle_spare = [], []
        for pos, spare in self.spare_slots(img):
            self.bot.tap(pos, wait=2)
            popup = self.bot.screen()
            title = self.reader.read(popup, ui.ITEM_TITLE)
            kind = item_kind(title)
            if kind in BATTLE:
                battle_spare.append(kind)
            if not self._wanted(kind, battle):
                log.info("items: %s spare %s, %s", spare, kind or title.strip(),
                         "not needed now" if kind else "left for you")
                self._close_popup()
                continue
            use = self._use_button(popup)
            if use is None:
                log.info("items: no Use button for %s", kind)
                self._close_popup()
                continue
            if self.bot.dry_run:
                log.info("[dry run] would use a spare %s", kind)
                self._close_popup()
                continue
            self.bot.tap(use.center, wait=2.5)
            if not self._confirm(kind):
                self._close_dialogs()
                continue
            after = self._count_at(self.bot.screen(), pos)
            if after is None or after[0] >= after[1] + spare:
                log.warning("items: the %s count didn't drop (%s); not counting it as used", kind, after)
                self.bot.dump(f"item_not_used_{kind.replace(' ', '_')}")
                self._close_dialogs()
                continue
            used.append(kind)
            if kind in BATTLE:
                self.state["battle_potion_until"] = time.time() + 3600
            if kind in battle_spare and spare == 1:
                battle_spare.remove(kind)
            log.info("items: used a spare %s (now %s/%s)", kind, *after)
        self.state["spare_battle_potions"] = battle_spare
        return used

    def _confirm(self, kind: str) -> bool:
        """Use opens a "Speed Up Research?" / "Boost ...?" dialog whose blue button
        spends one potion ("1" and the potion's picture). Gem prices are on green
        buttons; anything that isn't a blue "1" is closed, never pressed."""
        img = self.bot.screen()
        title = self.reader.read(img, ui.ITEM_CONFIRM_TITLE)
        if "?" not in title and not re.search(r"speed|boost", title, re.I):
            log.warning("items: expected a confirm dialog for %s, saw %r", kind, title)
            self.bot.dump("item_confirm_unexpected", img)
            return False
        if not confirm_spends_potion(img, self.confirm_label(img)):
            log.warning("items: the %s confirm button isn't the blue one-potion button; leaving it", kind)
            self.bot.dump("item_confirm_unexpected", img)
            return False
        x, y, w, h = ui.ITEM_CONFIRM_BUTTON
        self.bot.tap((x + w // 2, y + h // 2), wait=2.5)
        return True

    def confirm_label(self, img) -> str:
        """The text on the confirm button. (Recognition alone sometimes misses a lone "1".)"""
        return " ".join(ln.text for ln in self.reader.lines(img, ui.ITEM_CONFIRM_LABEL))

    def _count_at(self, img, pos: tuple[int, int]) -> tuple[int, int] | None:
        """The count under the item that was tapped at `pos`."""
        for ln in self.reader.lines(img, ui.ITEMS_GRID):
            c = parse_count(ln.text)
            if c and abs(ln.center[0] - pos[0]) < 60 and abs(ln.y - ui.ITEM_ABOVE_COUNT - pos[1]) < 30:
                return c
        return None

    def _close_dialogs(self) -> None:
        img = self.bot.screen()
        if "?" in self.reader.read(img, ui.ITEM_CONFIRM_TITLE):
            self.bot.tap(ui.ITEM_CONFIRM_CLOSE, wait=1.5)
        self._close_popup()

    def _use_button(self, img):
        for ln in self.reader.lines(img, ui.ITEM_BUTTONS):
            if ln.text.strip().lower() == "use":
                return ln
        return None

    def popup_open(self, img) -> bool:
        """An item's popup: its "Sell" / "Use" buttons are showing."""
        words = " ".join(ln.text for ln in self.reader.lines(img, ui.ITEM_BUTTONS)).lower()
        return "sell" in words or "use" in words

    def _close_popup(self) -> None:
        # Only when the popup is up: ITEM_CLOSE on the bare panel is next to the Emotes tab.
        if self.popup_open(self.bot.screen()):
            self.bot.tap(ui.ITEM_CLOSE, wait=1.5)

    def _close(self) -> None:
        self._close_dialogs()
        for _ in range(3):
            if "magic" not in self.reader.read(self.bot.screen(), ui.ITEMS_TITLE).lower():
                break
            self.bot.tap(ui.ITEMS_CLOSE, wait=1.5)
        else:
            log.warning("items: the Magic Items panel would not close")
        if self.bot.where() is not Screen.HOME:
            self.bot.go_home()
