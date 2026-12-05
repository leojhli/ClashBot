"""Clan War and Clan War League attacks (opt-in: `clan_war: true` in config.yaml).

War attacks count for the whole clan, so the bot only ever:
  - reads the war screen (phase, time left, this account's attacks remaining)
  - on battle day, with an attack left and the army ready, picks a target and attacks
It never taps Start War, league sign-up, or anything in the lineup.

Choosing a target: find this account's position in the lineup (its name on the
left side of the map), open the enemy base opposite it, and step through the
enemy bases with the popup's arrows, reading the clan's best stars on each.
Then attack the base with the fewest stars taken at or below our position
(mirror first), or, if all of those are three-starred, the nearest one above.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

import cv2
import numpy as np

from . import ui
from .ocr import Line, parse_duration, parse_int
from .screens import Screen

if TYPE_CHECKING:
    from .bot import Bot

log = logging.getLogger("clashbot")

_LABEL = re.compile(r"^\s*(\d{1,2})\s*[.,:]\s*(\S.*)$")


@dataclass
class WarBase:
    rank: int
    stars: int        # the clan's best stars on it so far (0-3)
    percent: int | None = None


@dataclass
class WarStatus:
    phase: str                 # "battle", "prep" or "none"
    seconds_left: int | None
    attacks_left: int | None


def norm_name(text: str) -> str:
    """Compare player names the way OCR reads them: 1 vs l, 0 vs o, no punctuation."""
    t = text.lower().replace("0", "o").replace("1", "l").replace("|", "l")
    return re.sub(r"[^a-z0-9]", "", t)


def parse_label(text: str) -> tuple[int, str] | None:
    """'15. leo' -> (15, 'leo')."""
    m = _LABEL.match(text or "")
    return (int(m.group(1)), m.group(2).strip()) if m else None


def parse_status(phase_text: str, time_text: str, attacks_text: str) -> WarStatus:
    p = phase_text.lower()
    phase = "battle" if "battle" in p else "prep" if "prep" in p else "none"
    attacks = parse_int(re.sub(r"[oO]", "0", attacks_text or "")) if phase != "none" else None
    return WarStatus(phase, parse_duration(time_text), attacks)


def popup_stars(img: np.ndarray) -> int:
    """Gold stars in the popup's "Clan best attack" row (grey = not earned)."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    n = 0
    for x, y in ui.WAR_POPUP_STARS:
        p = hsv[y - 20 : y + 20, x - 20 : x + 20].reshape(-1, 3).astype(int)
        gold = (p[:, 0] >= 18) & (p[:, 0] <= 35) & (p[:, 1] > 140) & (p[:, 2] > 200)
        n += gold.mean() > 0.3
    return int(n)


def title_image(img: np.ndarray) -> np.ndarray | None:
    """The popup's title ("1. Tritzer") is red text over a see-through panel, with map
    labels showing behind it. Keep only the red pixels, black on white, cropped tight."""
    x, y, w, h = ui.WAR_POPUP_TITLE
    hsv = cv2.cvtColor(img[y : y + h, x : x + w], cv2.COLOR_BGR2HSV).astype(int)
    red = ((hsv[..., 0] <= 14) | (hsv[..., 0] >= 172)) & (hsv[..., 1] > 120) & (hsv[..., 2] > 150)
    ys, xs = np.nonzero(red)
    if len(xs) < 30:
        return None
    out = np.full(red.shape + (3,), 255, np.uint8)
    out[red] = 0
    out = out[max(0, ys.min() - 6) : ys.max() + 6, max(0, xs.min() - 6) : xs.max() + 6]
    return cv2.copyMakeBorder(out, 20, 20, 40, 40, cv2.BORDER_CONSTANT, value=(255, 255, 255))


def choose_target(bases: list[WarBase], own_rank: int | None) -> WarBase | None:
    """Fewest stars taken first. Among those: at or below our own position, closest to
    the mirror; if every base there is three-starred, the closest one above. Without
    our position, the weakest open base."""
    open_ = [b for b in bases if b.stars < 3]
    if not open_:
        return None
    if own_rank is None:
        return min(open_, key=lambda b: (b.stars, -b.rank))
    below = [b for b in open_ if b.rank >= own_rank]
    pool = below or open_
    return min(pool, key=lambda b: (b.stars, abs(b.rank - own_rank)))


class ClanWar:
    def __init__(self, bot: "Bot"):
        self.bot = bot
        self.cfg = bot.cfg
        self.state = bot.state
        self.reader = bot.reader

    # ---- schedule ---------------------------------------------------------------------
    def enabled(self) -> bool:
        return bool(self.cfg.get("clan_war", False))

    def due(self) -> bool:
        return self.enabled() and self.state.get("war_next_at", 0) <= time.time()

    def _later(self, seconds: float) -> None:
        self.state["war_next_at"] = time.time() + seconds

    # ---- reading ------------------------------------------------------------------------
    def player_name(self) -> str | None:
        name = self.cfg.get("war_player_name") or self.state.get("player_name")
        if not name and self.bot.where() is Screen.HOME:
            # The home screen shows the account's name next to its level badge.
            name = self.reader.read(self.bot.screen(), ui.PROFILE_NAME).strip() or None
            if name:
                self.state["player_name"] = name
        return name

    def open_map(self) -> bool:
        self.bot.tap(ui.WAR_BUTTON, wait=3)
        return self.bot.wait_for(Screen.WAR, timeout=10)

    def read_status(self, img) -> WarStatus:
        return parse_status(
            self.reader.read(img, ui.WAR_PHASE),
            self.reader.read(img, ui.WAR_TIME, scale=2),
            self.reader.read(img, ui.WAR_ATTACKS_LEFT, scale=2),
        )

    def check(self) -> bool:
        """From the home screen: read the war. True if an attack is waiting to be used.
        Leaves the bot back home."""
        self.player_name()
        if not self.open_map():
            log.info("war: the war screen did not open")
            self.bot.go_home()
            self._later(self.cfg.get("war_check_hours", 3) * 3600)
            return False
        st = self.read_status(self.bot.screen())
        log.info("war: %s, %s left, attacks remaining %s", st.phase,
                 f"{st.seconds_left // 60}m" if st.seconds_left else "?", st.attacks_left)
        self.bot.go_home()
        if st.phase == "battle" and st.attacks_left:
            self.state["war_next_at"] = 0   # stays due until the attack is used
            return True
        if st.phase in ("battle", "prep") and st.seconds_left:
            # Next look: when this phase ends (CWL: the next day's battle starts).
            self._later(st.seconds_left + 120)
        else:
            self._later(self.cfg.get("war_check_hours", 3) * 3600)
        return False

    def map_labels(self, img):
        """Base labels on screen: (ours on the left, theirs on the right), each a list
        of (rank, name, line)."""
        ours, theirs = [], []
        for ln in self.reader.lines(img, ui.WAR_MAP_AREA):
            lab = parse_label(ln.text)
            if lab:
                (ours if ln.center[0] < 790 else theirs).append((lab[0], lab[1], ln))
        return ours, theirs

    def find_own(self, name: str | None, screens: int = 8):
        """Scroll down the lineup looking for our own name. Returns (our rank or None,
        enemy labels on the screen where we stopped, our label's line)."""
        want = norm_name(name or "")
        theirs: list = []
        for _ in range(screens):
            ours, theirs = self.map_labels(self.bot.screen())
            for rank, label, ln in ours:
                if want and norm_name(label) == want:
                    return rank, theirs, ln
            self.bot.adb.swipe(800, 700, 800, 250, 1200)
            self.bot.wait(1)
        return None, theirs, None

    def read_popup(self, img) -> tuple[int | None, WarBase | None]:
        t = title_image(img)
        lab = parse_label(self.reader.read(t, (0, 0, t.shape[1], t.shape[0]))) if t is not None else None
        if not lab:
            return None, None
        pct = None
        best = self.reader.find(img, ui.WAR_POPUP_BEST, ("%",))
        if best:
            pct = parse_int(best.text.split("%")[0][-3:])
        return lab[0], WarBase(lab[0], popup_stars(img), pct)

    def step(self, arrow: tuple[int, int], current: int | None):
        """Tap an arrow; returns (rank, base) now shown, or (None, None) at the end."""
        self.bot.tap(arrow, wait=1.2)
        rank, base = self.read_popup(self.bot.screen())
        if rank is None or rank == current:
            return None, None
        return rank, base

    # ---- attacking ----------------------------------------------------------------------
    def attack(self) -> bool:
        """From the home screen with the army ready: pick a target and attack it."""
        if not self.open_map():
            self.bot.go_home()
            return False
        st = self.read_status(self.bot.screen())
        if st.phase != "battle" or not st.attacks_left:
            log.info("war: no attack to use (%s, %s left)", st.phase, st.attacks_left)
            self.bot.go_home()
            self._later(max(st.seconds_left or 0, 600) + 120)
            return False

        name = self.player_name()
        own, theirs, own_line = self.find_own(name)
        log.info("war: %s is #%s in the lineup", name, own if own is not None else "?")
        usable = [t for t in theirs if t[2].y < 640] or theirs
        if not usable:
            log.warning("war: no enemy bases found on the map")
            self.bot.dump("war_no_bases")
            return self._give_up()
        y = own_line.y if own_line is not None else 450
        _rank, _label, ln = min(usable, key=lambda t: abs(t[2].y - y))
        self.bot.tap((ln.center[0], ln.y + 80), wait=2)   # the base sits under its label

        pos, base = self.read_popup(self.bot.screen())
        if pos is None:
            log.warning("war: base popup did not open")
            self.bot.dump("war_no_popup")
            return self._give_up()
        bases = {pos: base}
        # Walk down to the weakest enemy base; walk back up past the start only if
        # nothing at or below our position is left (or we don't know our position).
        for _ in range(60):
            r, b = self.step(ui.WAR_POPUP_NEXT, pos)
            if r is None:
                break
            bases[r], pos = b, r
        target = choose_target(list(bases.values()), own)
        if own is None or target is None or target.rank < own:
            for _ in range(60):
                r, b = self.step(ui.WAR_POPUP_PREV, pos)
                if r is None:
                    break
                bases[r], pos = b, r
            target = choose_target(list(bases.values()), own)
        log.info("war: enemy bases %s",
                 ", ".join(f"#{b.rank} {b.stars}*" for b in sorted(bases.values(), key=lambda b: b.rank)))
        if target is None:
            log.info("war: every enemy base is already three-starred")
            return self._give_up(hours=1)

        arrow = ui.WAR_POPUP_NEXT if target.rank > pos else ui.WAR_POPUP_PREV
        for _ in range(60):
            if pos == target.rank:
                break
            r, _b = self.step(arrow, pos)
            if r is None:
                break
            pos = r
        if pos != target.rank:
            log.warning("war: could not reach base #%d (at #%s)", target.rank, pos)
            return self._give_up()

        img = self.bot.screen()
        button = self.reader.find(img, ui.WAR_POPUP_BUTTONS, ("attack",))
        if button is None or not button_lit(img, button):
            log.info("war: the Attack button is not available on #%d", target.rank)
            self.bot.dump("war_no_attack_button", img)
            return self._give_up(hours=1)
        log.info("war: attacking #%d (%d stars taken so far; we are #%s)", target.rank, target.stars, own)
        if self.bot.dry_run:
            log.info("[dry run] would press Attack!")
            self.bot.go_home()
            return False
        self.bot.tap(button.center, wait=3)
        if not self.bot.wait_for(Screen.BATTLE, timeout=40):
            log.warning("war: the battle did not start")
            self.bot.dump("war_no_battle")
            return self._give_up(hours=0.5)
        self.state["war_next_at"] = 0   # read the war again next time (regular wars give two attacks)
        self.bot.attack()
        self.bot.go_home()
        return True

    def _give_up(self, hours: float = 0.5) -> bool:
        self.bot.go_home()
        self._later(hours * 3600)
        return False


def button_lit(img, line: Line) -> bool:
    """Attack! is grey (no colour at all) when there's no attack to use."""
    x, y = line.center
    patch = cv2.cvtColor(img[max(0, y - 22) : y + 22, max(0, x - 70) : x + 70], cv2.COLOR_BGR2HSV)
    return float(patch[..., 1].mean()) > 40
