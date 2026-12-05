"""The Builder Base: travel there by boat, collect, boost, upgrade, research, attack.

One visit:
  1. take the boat from the home village (and check it arrived)
  2. zoom all the way out, tap the gold / elixir / gem mine bubbles
  3. if the Clock Tower's free boost is ready, use it (never the paid potion)
  4. start the best upgrade for each free builder, and research if the Star Lab is idle
  5. attack while battles still pay loot and the storages have room
  6. take the boat back

Builder Base battles have two stages. Troops that survive stage one, plus any
not yet deployed, fight again on a second base. Each stage starts with a
"Battle starts in" countdown.
"""
from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

import cv2
import numpy as np

from . import ui
from .attack import find_cards
from .ocr import bar_fill, parse_int
from .screens import Screen, in_builder_base
from .strategy import bb_choose_upgrade, bb_priority, choose_research
from .vision import TemplateLibrary

if TYPE_CHECKING:
    from .bot import Bot, HomeStatus

log = logging.getLogger("clashbot")


def card_is_grey(img: np.ndarray, cx: int) -> bool:
    """A dead troop's card is greyed out."""
    y0, y1 = ui.TROOP_BAND_Y
    patch = img[y0 + 20 : y1 - 20, max(0, cx - 45) : cx + 45]
    sat = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)[:, :, 1]
    return float(sat.mean()) < 45


def red_boundary(img: np.ndarray) -> np.ndarray:
    """The red line around the enemy base: troops can't be dropped inside it."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[:, :, i].astype(int) for i in range(3))
    # The line is dim on the far side of the base (value ~100), so the cut-off is low.
    m = ((h <= 8) | (h >= 165)) & (s > 120) & (v > 85)
    m[:120] = False   # names, timer
    m[720:] = False   # troop bar
    return m


def drop_point(img: np.ndarray, side: int = 0, margin: int = 40) -> tuple[int, int] | None:
    """Just outside the base on one side: walk out from the middle of the field
    toward that side and step `margin` px past the last red boundary pixel.
    None if no boundary is drawn (stage two, at night, shows none)."""
    m = red_boundary(img)
    d = np.array(ui.BB_SIDES[side % len(ui.BB_SIDES)], float)
    d /= np.linalg.norm(d)
    c = np.array(ui.BB_FIELD_CENTER, float)
    last = None
    for r in range(0, 700, 2):
        x, y = (c + d * r).astype(int)
        if not (0 <= x < img.shape[1] and 0 <= y < img.shape[0]):
            break
        if m[max(0, y - 2) : y + 3, max(0, x - 2) : x + 3].any():
            last = r
    if last is None:
        return None
    x, y = (c + d * (last + margin)).astype(int)
    return int(x), int(y)


def cluster(point: tuple[int, int], n: int, jitter: int = 12) -> list[tuple[int, int]]:
    """n drop spots bunched around `point`, so the troops move in as one group."""
    offs = [(0, 0), (0, -jitter), (0, jitter), (-jitter, 0), (jitter, 0), (-jitter, -jitter), (jitter, jitter)]
    return [(point[0] + offs[i % len(offs)][0], point[1] + offs[i % len(offs)][1]) for i in range(n)]


class BuilderBase:
    def __init__(self, bot: "Bot"):
        self.bot = bot
        self.cfg = bot.cfg
        self.state = bot.state
        self.bubbles = TemplateLibrary(self.cfg.get("bb_templates", "templates/bb"), threshold=0.8)
        self.boats = TemplateLibrary(self.cfg.get("travel_templates", "templates/travel"), threshold=0.75)

    # ---- schedule ---------------------------------------------------------------------
    def due(self) -> bool:
        return self.cfg.get("builder_base", True) and self.state.get("bb_next_at", 0) <= time.time()

    def _schedule(self) -> None:
        now = time.time()
        times = [now + self.cfg.get("bb_check_minutes", 180) * 60]
        for key in ("bb_builder_free", "bb_lab_free_at"):
            t = self.state.get(key)
            if t and t > now:
                times.append(t + 30)
        self.state["bb_next_at"] = min(times)

    # ---- travel -------------------------------------------------------------------------
    def _arrive(self, want_bb: bool, timeout: float = 25) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            img = self.bot.screen()
            if self.bot.where(img) is Screen.HOME and in_builder_base(img) == want_bb:
                return True
            self.bot.wait(2)
        return False

    @staticmethod
    def spiral(step: int = 300, rings: int = 3) -> list[tuple[int, int]]:
        """Drags that walk the camera in a growing square spiral: right 1, up 1,
        left 2, down 2, right 3, ... so every direction gets looked at."""
        moves, n = [], 1
        dirs = [(1, 0), (0, -1), (-1, 0), (0, 1)]
        for i in range(rings * 2):
            dx, dy = dirs[i % 4]
            moves += [(dx * step, dy * step)] * n
            if i % 2:
                n += 1
        return moves

    def find_boat(self, name: str):
        """The boat on screen. If the camera was moved away (the Build menu pans to
        whatever building it shows, and the map scrolls out into the scenery),
        walk the camera in a spiral until the boat shows up."""
        m = self.boats.find(self.bot.screen(), name)
        for dx, dy in self.spiral():
            if m is not None and not any(
                x <= m.x < x + w and y <= m.y < y + h for x, y, w, h in ui.HOME_UI_MASKS
            ):
                return m
            # Drag the map; the drag starts mid-screen, clear of the buttons.
            # Slow, so the map doesn't keep sliding after the finger lifts.
            self.bot.adb.swipe(800 - dx // 2, 450 - dy // 2, 800 + dx // 2, 450 + dy // 2, 1200)
            self.bot.wait(0.8)
            m = self.boats.find(self.bot.screen(), name)
        return None

    def travel_to_bb(self) -> bool:
        if not self.bot.go_home():
            return False
        if in_builder_base(self.bot.screen()):
            return True
        self.bot.zoom_home()
        boat = self.find_boat("boat_home")
        if boat is None:
            log.warning("could not find the boat to the Builder Base")
            self.bot.dump("bb_no_boat")
            return False
        self.bot.tap((boat.x, boat.y), wait=4)
        if self._arrive(True):
            log.info("arrived at the Builder Base")
            return True
        log.warning("boat to the Builder Base did not work")
        self.bot.dump("bb_travel_failed")
        self.bot.go_home()
        return False

    def travel_home(self) -> bool:
        if not self.bot.go_home():
            return False
        if not in_builder_base(self.bot.screen()):
            return True
        self.bot.adb.pinch_in(self.cfg.get("touch_device", "/dev/input/event0"))
        self.bot.wait(1.5)
        boat = self.find_boat("boat_bb")
        if boat is None:
            log.warning("could not find the boat back to the home village")
            self.bot.dump("bb_no_boat")
            return False
        self.bot.tap((boat.x, boat.y), wait=4)
        if self._arrive(False):
            log.info("back in the home village")
            return True
        log.warning("boat back to the home village did not work")
        self.bot.dump("bb_return_failed")
        return False

    # ---- one visit ---------------------------------------------------------------------
    def visit(self) -> None:
        if not self.travel_to_bb():
            self.state["bb_next_at"] = time.time() + 30 * 60
            return
        try:
            self.bot.adb.pinch_in(self.cfg.get("touch_device", "/dev/input/event0"))
            self.bot.wait(1.5)
            img = self.bot.screen()
            status = self.status(img)
            self.collect(img, status.fill)
            self.clock_boost()
            status = self.status(self.bot.screen())
            log.info("builder base: %s", status)
            self.upgrades(status)
            self.lab(status)
            self.attacks()
        finally:
            self.travel_home()
            self._schedule()
            self.bot._save_state()

    def status(self, img) -> "HomeStatus":
        from .bot import HomeStatus

        r = self.bot.reader
        resources = {"gold": r.read_int(img, ui.GOLD) or 0, "elixir": r.read_int(img, ui.ELIXIR) or 0}
        fill = {k: bar_fill(img, k, ui.BAR_ROWS[k], ui.BAR_X[k]) for k in resources}
        frac = r.read_fraction(img, ui.BUILDERS)
        return HomeStatus(resources, fill, frac[0] if frac else None, frac[1] if frac else None)

    def collect(self, img, fill: dict[str, float]) -> None:
        taps = 0
        for name in ("gold", "elixir", "gem"):
            if fill.get(name, 0) >= self.bot.full_at:
                continue
            for m in self.bubbles.find_all(img, name):
                if any(x <= m.x < x + w and y <= m.y < y + h for x, y, w, h in ui.HOME_UI_MASKS):
                    continue
                self.bot.tap((m.x, m.y), wait=0.3)
                taps += 1
        if taps:
            log.info("collected %d Builder Base bubbles", taps)
            self.bot.wait(2)
            self.bot.clear_selection()

    def clock_boost(self) -> None:
        """Use the Clock Tower's free boost (10x speed, once a day). Its other
        button spends a Clock Tower Potion; that one is never pressed."""
        m = self.bubbles.find(self.bot.screen(), "clock")
        if m is None:
            return
        self.bot.tap((m.x, m.y), wait=1.5)
        free = self.bot.reader.find(self.bot.screen(), ui.BB_CLOCK_BUTTONS, ("free",))
        if free is None:
            log.info("clock tower: no free boost button")
            self.bot.clear_selection()
            return
        self.bot.tap(free.center, wait=1.5)
        title = self.bot.reader.read(self.bot.screen(), ui.BB_FREE_BOOST_TITLE).lower()
        if "free" not in title:
            log.warning("expected the Free Boost dialog, saw %r", title)
            self.bot.go_home()
            return
        if self.bot.dry_run:
            log.info("[dry run] would start the Clock Tower's free boost")
            self.bot.go_home()
            return
        self.bot.tap(ui.BB_FREE_BOOST_CONFIRM, wait=1.5)
        log.info("started the Clock Tower's free boost")
        self.bot.clear_selection()

    # ---- builders and Star Lab ----------------------------------------------------------
    def upgrades(self, status) -> None:
        if status.free_builders == 0 and (self.state.get("bb_builder_free") or 0) > time.time():
            return
        resources = dict(status.resources)
        for _ in range(4):
            img, busy, options = self.bot.read_build_menu("builders", ui.BB_BUILD_TABS)
            if img is None:
                break
            times = [b.seconds_left for b in busy if b.seconds_left]
            if times:
                self.state["bb_builder_free"] = time.time() + min(times)
            log.info("BB builders busy: %s", ", ".join(b.name for b in busy) or "none")
            for o in sorted(options, key=lambda o: -bb_priority(o.name)):
                log.info("  BB option %-24s prio %3d  cost %s %s", o.name, bb_priority(o.name),
                         f"{o.cost:,}" if o.cost else "?", o.resource or "?")
            if status.total_builders and len(busy) >= status.total_builders:
                log.info("no free BB builder")
                break
            choice = bb_choose_upgrade(options, resources, busy)
            if choice is None:
                log.info("no BB upgrade affordable")
                break
            log.info("chose BB upgrade %s for %s %s", choice.name, f"{choice.cost:,}", choice.resource)
            if not self.bot.start_upgrade(choice, resources):
                break
            resources[choice.resource] -= choice.cost
            self.state.pop("bb_builder_free", None)
            self.bot.go_home()
        self.bot.go_home()

    def lab(self, status) -> None:
        due = self.state.get("bb_lab_free_at")
        if due and due > time.time():
            return
        img, busy, options = self.bot.read_build_menu("lab", ui.BB_BUILD_TABS)
        if img is None:
            self.bot.go_home()
            return
        if busy:
            b = busy[0]
            log.info("Star Lab busy: %s", b.name)
            if b.seconds_left:
                self.state["bb_lab_free_at"] = time.time() + b.seconds_left
            self.bot.go_home()
            return
        self.state.pop("bb_lab_free_at", None)
        choice = choose_research(options, status.resources, status.fill, self.cfg.get("bb_lab_focus", []))
        if choice is None:
            log.info("Star Lab idle, but no research is affordable")
        else:
            log.info("chose Star Lab research %s for %s %s", choice.name, f"{choice.cost:,}", choice.resource)
            if self.bot.start_upgrade(choice, dict(status.resources)) and choice.seconds:
                self.state["bb_lab_free_at"] = time.time() + choice.seconds
        self.bot.go_home()

    # ---- attacks -----------------------------------------------------------------------
    def attacks(self) -> None:
        if self.bot.dry_run:
            log.info("[dry run] skipping Builder Base attacks")
            return
        if self.state.get("bb_no_loot_until", 0) > time.time():
            log.info("Builder Base battles pay no loot right now; skipping attacks")
            return
        for _ in range(self.cfg.get("bb_attacks_per_visit", 3)):
            st = self.status(self.bot.screen())
            if all(st.fill.get(k, 0) >= self.bot.full_at for k in ("gold", "elixir")):
                log.info("Builder Base storages full; not attacking")
                return
            loot = self.attack()
            if loot is None:
                return
            if loot < 0:
                continue
            if loot == 0:
                hours = self.cfg.get("bb_no_loot_hours", 6)
                log.info("that battle paid no loot; pausing Builder Base attacks for %dh", hours)
                self.state["bb_no_loot_until"] = time.time() + hours * 3600
                return

    def attack(self) -> int | None:
        """One two-stage battle. Returns the gold reward, or None if it didn't run."""
        bot = self.bot
        bot.tap(ui.BATTLE_BUTTON, wait=2)
        img = bot.screen()
        if bot.where(img) is not Screen.BB_BATTLE_MENU:
            log.warning("Builder Base attack popup did not open")
            bot.go_home()
            return None
        log.info("BB %s", bot.reader.read(img, ui.BB_STAR_BONUS))
        bot.tap(ui.BB_FIND_NOW, wait=3)
        # Matchmaking ("Searching for opponents...") can take a few minutes.
        end = time.time() + self.cfg.get("bb_search_timeout_seconds", 180)
        while time.time() < end and bot.where() is not Screen.BATTLE:
            bot.wait(3)
        if bot.where() is not Screen.BATTLE:
            log.warning("no Builder Base opponent found; cancelling the search")
            bot.dump("bb_no_opponent")
            bot.tap(ui.BB_SEARCH_CANCEL, wait=3)
            bot.go_home()
            return None
        stage, deployed_at, running, side = 1, time.time(), False, 0
        placed = self._deploy(stage, side)
        abilities = 0
        end = time.time() + 7 * 60
        while time.time() < end:
            bot.wait(3)
            img = bot.screen()
            label = bot.reader.read(img, ui.BATTLE_TIMER_LABEL).lower()
            if "battle" in label and placed == 0:
                # Nothing went down last time (no cards seen); try again.
                placed = self._deploy(stage, side)
                deployed_at = time.time()
                continue
            if "ends" in label:
                running = True
            elif "starts" in label and not running and time.time() - deployed_at > 12:
                side += 1
                log.warning("BB stage %d: troops did not land; trying another side", stage)
                placed = self._deploy(stage, side)
                deployed_at = time.time()
                continue
            elif "starts" in label and stage == 1 and running:
                stage, deployed_at, abilities, running, side = 2, time.time(), 0, False, 0
                log.info("stage 2")
                placed = self._deploy(stage, side)
                continue
            if "battle" in label:
                # Hero ability: tap the hero card again once it has recharged.
                if abilities < 3 and time.time() - deployed_at > 12 + 18 * abilities:
                    xs = find_cards(img)
                    if xs:
                        bot.tap((xs[0], ui.CARD_TAP_Y), wait=0)
                    abilities += 1
                continue
            home = bot.reader.find(img, ui.RESULTS_AREA, ("return home", "return"))
            if home is not None:
                reward = [parse_int(l.text) for l in bot.reader.lines(img, ui.BB_REWARDS)]
                gold = next((v for v in reward if v is not None), 0)
                damage = parse_int(bot.reader.read(img, ui.BB_DAMAGE)) or 0
                log.info("BB battle over (%d stage%s, %d%% damage): +%s gold",
                         stage, "s" if stage > 1 else "", damage, f"{gold:,}")
                bot.dump("bb_result", img)
                bot.tap(home.center, wait=4)
                if gold == 0 and damage < 50:
                    return -1  # a bad battle, not proof that battles pay nothing
                return gold
        log.warning("BB battle did not finish in time")
        bot.go_home()
        return 0

    def _deploy(self, stage: int, side: int = 0) -> int:
        """Let the opening camera move finish and zoom fully out, then drop the hero
        just outside the base and, after a short pause so it draws the defenses'
        fire, every other live card bunched up right behind it."""
        bot = self.bot
        bot.wait(5)
        bot.adb.pinch_in(self.cfg.get("touch_device", "/dev/input/event0"))
        bot.wait(1.5)
        img = bot.screen()
        xs = [x for x in find_cards(img) if not card_is_grey(img, x)]
        if not xs:
            log.info("BB stage %d: no cards to deploy", stage)
            return 0
        point = drop_point(img, side)
        if point is None:
            fallback = ui.BB_FALLBACK_DROP[stage]
            point = fallback[side % len(fallback)]
        log.info("BB stage %d: deploying %d cards at %s", stage, len(xs), point)
        spots = cluster(point, len(xs))
        bot.tap((xs[0], ui.CARD_TAP_Y), wait=0.2)
        bot.tap(spots[0], wait=2)
        for x, pt in zip(xs[1:], spots[1:]):
            bot.tap((x, ui.CARD_TAP_Y), wait=0.2)
            bot.tap(pt, wait=0.25)
        bot.dump(f"bb_stage{stage}")
        return len(xs)
