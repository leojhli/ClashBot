"""The bot: read the game, decide, act, then sleep until the next thing is due.

One cycle:
  1. go to the home screen, zoom out, collect resource bubbles and the Loot Cart
  2. read resources, storage fill and free builders
  3. if a builder is free (or we don't know when one frees up), open the
     Build menu, read every option, and start the best affordable upgrade(s)
  4. if the lab is free, start the best research (Build menu -> lab tab)
  5. every few hours, spend ore on equipped hero equipment (Blacksmith tab)
  6. visit the Builder Base and the Clan Capital when due (builder_base.py, capital.py)
  7. every 12h, claim finished achievement rewards from the profile (rewards.py);
     every 6h, use spare magic items (over their cap) where they help (items.py)
  8. if Clan War is on (opt-in), read the war screen (see war.py)
  9. open Battle -> Find a Match to check the army and the star bonus timer
 10. with the army ready: use a waiting war attack first, else farm if some
     storage has room for loot
 11. request Clan Castle troops from clan chat when the request is off cooldown
     (clan_castle.py)
 12. sleep until the next builder or lab frees up or the next army check is due
"""
from __future__ import annotations

import json
import re
import logging
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from . import ui
from .adb import ADB
from .builder_base import BuilderBase
from .capital import ClanCapital
from .clan_castle import ClanCastle
from .attack import Card, classify_cards, edge_points, find_cards, parse_count, path_points
from .ocr import TextReader, bar_fill, parse_duration, parse_int
from .screens import Screen, identify, in_builder_base
from .strategy import (
    Busy,
    choose_equipment,
    choose_research,
    choose_upgrade,
    classify,
    classify_resource_icon,
    loot_threshold,
    loot_value,
    parse_build_menu,
    parse_equipment,
    priority,
    should_attack,
)
from .vision import TemplateLibrary
from .items import MagicItems
from .rewards import Achievements
from .war import ClanWar

log = logging.getLogger("clashbot")


@dataclass
class HomeStatus:
    resources: dict[str, int]
    fill: dict[str, float]
    free_builders: int | None
    total_builders: int | None

    def __str__(self) -> str:
        res = ", ".join(f"{k} {v:,} ({self.fill.get(k, 0):.0%} full)" for k, v in self.resources.items())
        return f"{res}; builders free {self.free_builders}/{self.total_builders}"


class Bot:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.adb = ADB(cfg.get("adb_serial"), cfg.get("adb_path", "adb"))
        self.reader = TextReader()
        self.bubbles = TemplateLibrary(cfg.get("collect_templates", "templates/collect"), threshold=0.8)
        self.dry_run = bool(cfg.get("dry_run", False))
        self.strategy = cfg.get("strategy", "max")
        self.ui_wait = cfg.get("ui_wait_seconds", 1.5)
        self.full_at = cfg.get("storage_full_at", 0.95)
        self.debug_dir = Path(cfg.get("debug_dir", "debug"))
        self.state_path = Path(cfg.get("state_path", "data/state.json"))
        self.state = self._load_state()
        self.bb = BuilderBase(self)
        self.war = ClanWar(self)
        self.capital = ClanCapital(self)
        self.clan = ClanCastle(self)
        self.achievements = Achievements(self)
        self.items = MagicItems(self)

    # ---- basics ------------------------------------------------------------------
    def _load_state(self) -> dict:
        try:
            return json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            return {}

    def _save_state(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=2))

    def wait(self, seconds: float | None = None) -> None:
        """Let animations and loading finish before reading the screen again."""
        time.sleep(self.ui_wait if seconds is None else seconds)

    def screen(self):
        return self.adb.screenshot()

    def tap(self, xy: tuple[int, int], wait: float | None = None) -> None:
        self.adb.tap(int(xy[0]), int(xy[1]))
        if wait != 0:
            self.wait(wait)

    def where(self, img=None) -> Screen:
        return identify(self.reader, self.screen() if img is None else img)

    def dump(self, tag: str, img=None) -> None:
        self.debug_dir.mkdir(exist_ok=True)
        cv2.imwrite(str(self.debug_dir / f"{time.strftime('%Y%m%d-%H%M%S')}_{tag}.png"), self.screen() if img is None else img)

    def wait_for(self, screen: Screen, timeout: float = 15) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if self.where() is screen:
                return True
            self.wait(1)
        return False

    def zoom_out(self) -> None:
        """Battle view: zoom all the way out so the whole enemy base is visible."""
        self.adb.pinch_in(self.cfg.get("touch_device", "/dev/input/event0"))
        self.wait(1)

    def zoom_home(self) -> None:
        """Home view: the game lets you zoom far out into the scenery, so zoom all the
        way out and then back in 3x. That lands on the same scale every time, with the
        whole base on screen at the size the collect-bubble templates were cut at."""
        dev = self.cfg.get("touch_device", "/dev/input/event0")
        self.adb.pinch_in(dev)
        self.wait(1)
        self.center_village(ui.VILLAGE_CENTER_OUT)
        self.adb.pinch(150, 450, dev)
        self.wait(1.5)
        self.center_village(ui.VILLAGE_CENTER, tol=30)

    def center_village(self, target: tuple[int, int], tries: int = 3, tol: int = 15) -> None:
        """Zooming keeps whatever is under the screen centre, so a camera moved by the
        Build menu stays off-centre. Fully zoomed out, drag the base (found by its
        orange walls) to the spot that puts it in the middle after zooming in."""
        for _ in range(tries):
            c = wall_centroid(self.screen())
            if c is None:
                return
            dx, dy = target[0] - c[0], target[1] - c[1]
            if abs(dx) < tol and abs(dy) < tol:
                return
            # A slow drag, so the map doesn't keep sliding after the finger lifts.
            self.adb.swipe(800 - dx // 2, 450 - dy // 2, 800 + dx // 2, 450 + dy // 2, 1200)
            self.wait(1)

    def find_scrolling(self, lib, name: str):
        """A template on the map. If the camera was moved away (the Build menu pans to
        whatever building it shows, and the map scrolls out into the scenery), walk the
        camera in a spiral until it shows up. Matches under the HUD don't count."""
        def visible(m):
            return m is not None and not any(
                x <= m.x < x + w and y <= m.y < y + h for x, y, w, h in ui.HOME_UI_MASKS)
        m = lib.find(self.screen(), name)
        for dx, dy in BuilderBase.spiral():
            if visible(m):
                return m
            # Drag the map; the drag starts mid-screen, clear of the buttons.
            # Slow, so the map doesn't keep sliding after the finger lifts.
            self.adb.swipe(800 - dx // 2, 450 - dy // 2, 800 + dx // 2, 450 + dy // 2, 1200)
            self.wait(0.8)
            m = lib.find(self.screen(), name)
        return m if visible(m) else None

    # ---- getting home --------------------------------------------------------------
    def go_home(self, attempts: int = 6) -> bool:
        for _ in range(attempts):
            img = self.screen()
            s = self.where(img)
            if s is Screen.HOME:
                return True
            log.info("not home (%s), backing out", s.name)
            if s is Screen.EXIT_DIALOG:
                self.tap(ui.EXIT_CANCEL)
            elif s is Screen.DISCONNECTED:
                self.reconnect(img)
            elif s is Screen.UPGRADE_POPUP:
                self.tap(ui.UPGRADE_CLOSE)
                if self.where() is Screen.UPGRADE_POPUP:   # Clan Capital popups close further left
                    self.tap(ui.CAPITAL_POPUP_CLOSE)
            elif s is Screen.BUILD_MENU:
                self.tap(ui.BUILD_MENU_CLOSE)
            elif s is Screen.ARMY:
                self.tap(ui.ARMY_CLOSE)
            elif s is Screen.BATTLE_MENU:
                self.adb.back()
                self.wait()
            elif s is Screen.BB_BATTLE_MENU:
                self.tap(ui.BB_ATTACK_CLOSE)
            elif s is Screen.WAR:
                self.tap(ui.WAR_RETURN_HOME, wait=3)
            elif s is Screen.CAPITAL:
                self.tap(ui.CAPITAL_MAP_BUTTON, wait=4)   # district -> overview -> home
            elif s in (Screen.SCOUT, Screen.BATTLE):
                # "End Battle" sits lower in the home village than "Surrender" in the Builder Base.
                if not self._tap_text(("end battle", "surrender"), (0, 580, 300, 110)):
                    self.tap(ui.END_BATTLE)
                self._tap_text(("okay", "surrender", "return home"))
            else:
                # Often just a loading screen (flying home from the Capital, a boat trip):
                # give it a moment before pressing anything.
                self.wait(3)
                if self.where() is not Screen.UNKNOWN:
                    continue
                if not self._tap_text(("return home", "okay", "close", "reload", "try again")):
                    self.adb.back()
                    self.wait()
        self.dump("lost")
        return self.where() is Screen.HOME

    def reconnect(self, img) -> None:
        """Handle the game's disconnect dialog."""
        text = " ".join(ln.text for ln in self.reader.lines(img, ui.DIALOG_AREA)).lower()
        if "another device" in text:
            # You're playing on another device; reloading now would kick you off it.
            minutes = self.cfg.get("other_device_wait_minutes", 15)
            log.info("another device is using the account; waiting %d min before reloading", minutes)
            time.sleep(minutes * 60)
        log.info("game disconnected (%s); reloading", text[:60])
        if not self._tap_text(("reload", "try again", "okay"), ui.DIALOG_AREA):
            self.adb.back()
        self.wait(15)  # the game takes a while to load back in

    def _tap_text(self, words: tuple[str, ...], box=(0, 0, 1600, 900)) -> bool:
        line = self.reader.find(self.screen(), box, words)
        if line is None:
            return False
        log.info("tapping %r", line.text)
        self.tap(line.center, wait=2)
        return True

    # ---- home ---------------------------------------------------------------------------
    def collect_resources(self, img, fill: dict[str, float]) -> int:
        """Tap collector bubbles. Skips resources whose storage is full: tapping a
        collector that can't empty just selects the building."""
        taps = 0
        for name in ("gold", "elixir", "dark"):
            if fill.get(name, 0) >= self.full_at:
                continue
            for m in self.bubbles.find_all(img, name):
                if any(x <= m.x < x + w and y <= m.y < y + h for x, y, w, h in ui.HOME_UI_MASKS):
                    continue
                self.tap((m.x, m.y), wait=0.3)
                taps += 1
        if taps:
            log.info("collected %d resource bubbles", taps)
            self.wait(3)  # let the counters finish rolling up before reading them
            self.clear_selection()
        return taps

    def clear_selection(self) -> None:
        """Deselect any building by opening and closing the Build menu.
        (Android Back would open the game's quit dialog instead.)"""
        self.tap(ui.BUILD_BUTTON, wait=1.5)
        if self.where() is Screen.BUILD_MENU:
            self.tap(ui.BUILD_MENU_CLOSE)

    def home_status(self, img) -> HomeStatus:
        resources = {
            "gold": self.reader.read_int(img, ui.GOLD) or 0,
            "elixir": self.reader.read_int(img, ui.ELIXIR) or 0,
            "dark": self.reader.read_int(img, ui.DARK) or 0,
        }
        fill = {k: bar_fill(img, k, y, ui.BAR_X[k]) for k, y in ui.BAR_ROWS.items()}
        # The dark elixir bar's filled and empty parts are nearly the same colour, so
        # where a capacity is configured, amount / capacity is used instead.
        for k, cap in (self.cfg.get("storage_capacity") or {}).items():
            if cap and k in resources:
                fill[k] = round(min(1.0, resources[k] / cap), 3)
        frac = self.reader.read_fraction(img, ui.BUILDERS)
        return HomeStatus(resources, fill, frac[0] if frac else None, frac[1] if frac else None)

    # ---- upgrades -----------------------------------------------------------------------
    def open_build_tab(self, tab: str = "builders", tabs: dict | None = None):
        """Open the Build menu on one of its tabs; returns the screenshot or None."""
        self.tap(ui.BUILD_BUTTON, wait=2)
        if tab != "builders":
            if self.where() is not Screen.BUILD_MENU:
                log.warning("build menu did not open")
                return None
            self.tap((tabs or ui.BUILD_TABS)[tab], wait=2)
        img = self.screen()
        if self.where(img) is not Screen.BUILD_MENU:
            log.warning("build menu (%s tab) did not open", tab)
            return None
        return img

    def read_build_menu(self, tab: str = "builders", tabs: dict | None = None):
        img = self.open_build_tab(tab, tabs)
        if img is None:
            return None, [], []
        busy, options = parse_build_menu(self.reader.lines(img, ui.BUILD_PANEL))
        for o in options:
            if o.cost_line is not None:
                icon_x = min(1592, o.cost_line.x + o.cost_line.w + 15)
                o.resource = classify_resource_icon(img, icon_x, o.cost_line.center[1])
        return img, busy, options

    def upgrade_pass(self, status: HomeStatus) -> None:
        """Start the best affordable upgrades for every free builder."""
        resources = dict(status.resources)
        free = status.free_builders
        for _ in range(8):  # bound: walls are instant, so a builder can do several
            img, busy, options = self.read_build_menu()
            if img is None:
                break
            self._remember_builders(busy)
            log.info("builders busy: %s", ", ".join(f"{b.name} ({_fmt(b.seconds_left)})" for b in busy) or "none")
            for o in sorted(options, key=lambda o: -priority(o.name, self.strategy)):
                log.info("  option %-28s prio %3d  cost %s %s  time %s", o.name, priority(o.name, self.strategy),
                         f"{o.cost:,}" if o.cost else "?", o.resource or "?", _fmt(o.seconds))
            if free is not None and free <= 0:
                log.info("no free builder")
                break
            choice = choose_upgrade(options, resources, busy, self.strategy, self.cfg.get("max_heroes_upgrading", 1))
            if choice is None:
                log.info("nothing affordable worth starting")
                break
            log.info("chose %s (prio %d) for %s %s", choice.name, priority(choice.name, self.strategy),
                     f"{choice.cost:,}", choice.resource)
            if not self.start_upgrade(choice, resources):
                break
            resources[choice.resource] -= choice.cost
            free = None if free is None else free - 1
            self.state.pop("next_builder_free", None)  # timers changed; re-read next pass
            self.go_home()
            img2 = self.screen()
            status2 = self.home_status(img2)
            resources, free = dict(status2.resources), status2.free_builders
        self.go_home()

    def start_upgrade(self, option, resources: dict[str, int]) -> bool:
        self.tap(option.tap, wait=2)
        img = self.screen()
        title = self.reader.read(img, ui.UPGRADE_TITLE)
        if "upgrade" not in title.lower():
            log.warning("expected an upgrade popup after tapping %s, saw %r", option.name, title)
            self.dump("no_upgrade_popup", img)
            self.go_home()
            return False
        want, got = classify(option.name), classify(title)
        if want and got and want != got:
            log.warning("popup is for %r, not %r; skipping", title, option.name)
            self.tap(ui.UPGRADE_CLOSE)
            return False
        # The Confirm button is the one showing the cost. Its place differs between
        # popups (home village, lab, Builder Base); the button beside it that spends
        # a magic hammer shows no number, so it is never picked.
        button = self.confirm_button(img, option.cost)
        if button is None:
            log.warning("no Confirm button showing the cost of %s; skipping", option.name)
            self.dump("no_confirm_button", img)
            self.go_home()
            return False
        cost = parse_int(button.text)
        if option.resource and cost > resources.get(option.resource, 0):
            log.warning("popup cost %s is more than we have; skipping", cost)
            self.go_home()
            return False
        if self.dry_run:
            log.info("[dry run] would confirm: %s", title)
            self.tap(ui.UPGRADE_CLOSE)
            return False
        self.tap(button.center, wait=2)
        after = self.where()
        if after in (Screen.UPGRADE_POPUP, Screen.UNKNOWN):
            # Something else popped up (e.g. an offer to finish a builder with gems). Never accept it.
            log.warning("upgrade of %s did not start cleanly (%s); closing", option.name, after.name)
            self.dump("upgrade_blocked")
            self.go_home()
            return False
        log.info("started upgrade: %s", title)
        return True

    # ---- laboratory ---------------------------------------------------------------------
    def lab_pass(self, status: HomeStatus) -> None:
        """Start the best affordable research if the lab is idle."""
        due = self.state.get("lab_free_at")
        if due and due > time.time():
            return
        img, busy, options = self.read_build_menu("lab")
        if img is None:
            self.go_home()
            return
        if busy:
            b = busy[0]
            log.info("lab busy: %s (%s)", b.name, _fmt(b.seconds_left))
            if b.seconds_left:
                self.state["lab_free_at"] = time.time() + b.seconds_left
            self.go_home()
            return
        self.state.pop("lab_free_at", None)
        focus = self.cfg.get("lab_focus", [])
        for o in options:
            log.info("  research %-24s cost %s %s  time %s", o.name, f"{o.cost:,}" if o.cost else "?",
                     o.resource or "?", _fmt(o.seconds))
        choice = choose_research(options, status.resources, status.fill, focus)
        if choice is None:
            log.info("lab idle, but no research is affordable")
        else:
            log.info("chose research %s for %s %s", choice.name, f"{choice.cost:,}", choice.resource)
            if self.start_upgrade(choice, dict(status.resources)) and choice.seconds:
                self.state["lab_free_at"] = time.time() + choice.seconds
        self.go_home()

    # ---- hero equipment -------------------------------------------------------------------
    def read_ore(self, img) -> dict[str, int]:
        return {k: self.reader.read_int(img, box) or 0 for k, box in ui.ORE.items()}

    def equipment_pass(self, max_upgrades: int = 6) -> None:
        """Spend ore on equipped hero equipment. Upgrades are instant."""
        every = self.cfg.get("equipment_check_hours", 6) * 3600
        if time.time() - self.state.get("equipment_checked_at", 0) < every:
            return
        focus = self.cfg.get("equipment_focus", [])
        for _ in range(max_upgrades):
            img = self.open_build_tab("smith")
            if img is None:
                break
            ore = self.read_ore(img)
            items = parse_equipment(self.reader.lines(img, ui.BUILD_PANEL), img)
            log.info("ore: %s", ", ".join(f"{k} {v:,}" for k, v in ore.items()))
            for i in items:
                log.info("  equipment %-18s %s %s", i.name, "epic  " if i.epic else "common",
                         ", ".join(f"{v:,} {k}" for k, v in i.costs.items()))
            choice = choose_equipment(items, ore, focus)
            if choice is None:
                log.info("no equipment upgrade affordable")
                break
            if not self.start_equipment_upgrade(choice):
                break
            self.go_home()
        if not self.dry_run:
            self.state["equipment_checked_at"] = time.time()
        self.go_home()

    def start_equipment_upgrade(self, item) -> bool:
        self.tap(item.tap, wait=2)
        img = self.screen()
        title = self.reader.read(img, ui.UPGRADE_TITLE)
        if "upgrade" not in title.lower():
            log.warning("expected an equipment popup after tapping %s, saw %r", item.name, title)
            self.dump("no_equipment_popup", img)
            return False
        if self.dry_run:
            log.info("[dry run] would confirm: %s", title)
            self.tap(ui.UPGRADE_CLOSE)
            return False
        self.tap(ui.EQUIP_CONFIRM, wait=2.5)
        after = self.screen()
        new_title = self.reader.read(after, ui.UPGRADE_TITLE)
        if new_title == title:
            # The same popup is still up: the upgrade didn't go through, or a prompt
            # (e.g. buy missing ore with gems) appeared. Never accept those.
            log.warning("equipment upgrade %s did not go through", item.name)
            self.dump("equipment_blocked", after)
            return False
        log.info("upgraded equipment: %s", title)
        return True

    def confirm_button(self, img, expected: int | None):
        """The text line in the popup's bottom row that is the expected cost (or, if
        that wasn't read, the largest number there)."""
        nums = [(parse_int(l.text), l) for l in self.reader.lines(img, ui.POPUP_BUTTON_ROW)
                if re.fullmatch(r"[\d\s,.]+", l.text.strip())]
        nums = [(v, l) for v, l in nums if v and v >= 100]
        if not nums:
            return None
        if expected:
            exact = [l for v, l in nums if v == expected]
            if exact:
                return exact[0]
        return max(nums, key=lambda t: t[0])[1]

    def _remember_builders(self, busy: list[Busy]) -> None:
        times = [b.seconds_left for b in busy if b.seconds_left]
        if times:
            self.state["next_builder_free"] = time.time() + min(times)

    # ---- army and star bonus ------------------------------------------------------------
    def open_army(self) -> tuple[bool, int | None]:
        """Battle -> Find a Match. Returns (army ready, seconds until star bonus; 0 = available)."""
        self.tap(ui.BATTLE_BUTTON, wait=2)
        img = self.screen()
        if self.where(img) is not Screen.BATTLE_MENU:
            log.warning("battle menu did not open")
            return False, None
        star_text = self.reader.read(img, ui.STAR_BONUS_NEXT, scale=2)
        star = parse_duration(star_text) if "next" in star_text.lower() else 0
        self.tap(ui.FIND_MATCH, wait=2)
        img = self.screen()
        if self.where(img) is not Screen.ARMY:
            log.warning("army screen did not open")
            return False, star
        troops = self.reader.read_fraction(img, ui.ARMY_COUNT)
        spells = self.reader.read_fraction(img, ui.SPELL_COUNT)
        ready = bool(troops and troops[0] >= troops[1] > 0)
        log.info("army %s, spells %s, star bonus %s", troops, spells,
                 "available now" if star == 0 else f"in {_fmt(star)}" if star else "unknown")
        if star is not None:
            self.state["star_bonus_at"] = time.time() + star
        return ready, star

    # ---- farming --------------------------------------------------------------------------
    def farm(self, status: HomeStatus, star_ready: bool) -> bool:
        """From the army screen: search for a base worth hitting and attack it."""
        if self.dry_run:
            log.info("[dry run] would press Attack! and search")
            return False
        self.tap(ui.ARMY_ATTACK, wait=0)
        threshold = loot_threshold(self.cfg.get("min_loot", 1_500_000), star_ready)
        for i in range(self.cfg.get("max_nexts", 40)):
            if not self.wait_for(Screen.SCOUT, timeout=20):
                log.warning("search screen did not appear")
                self.go_home()
                return False
            loot = self.read_loot()
            value = loot_value(loot, status.fill, self.full_at, self.cfg.get("dark_weight", 60))
            log.info("base %d: gold %s elixir %s dark %s -> usable value %s (need %s)", i + 1,
                     f"{loot['gold']:,}", f"{loot['elixir']:,}", f"{loot['dark']:,}", f"{value:,}", f"{threshold:,}")
            if value >= threshold:
                return self.attack()
            self.tap(ui.NEXT, wait=0)
        log.info("no base good enough after %d searches", self.cfg.get("max_nexts", 40))
        self.go_home()
        return False

    def read_loot(self, tries: int = 4) -> dict[str, int]:
        """The enemy's available loot. The scout screen shows up a moment before its loot
        numbers do; a read of all zeros is usually that, so look again before moving on."""
        loot = {}
        for attempt in range(tries):
            img = self.screen()
            loot = {
                "gold": self.reader.read_int(img, ui.LOOT_GOLD) or 0,
                "elixir": self.reader.read_int(img, ui.LOOT_ELIXIR) or 0,
                "dark": self.reader.read_int(img, ui.LOOT_DARK) or 0,
            }
            if any(loot.values()):
                break
            if attempt < tries - 1:
                self.wait(0.8)
        return loot

    def attack(self) -> bool:
        self.zoom_out()
        img = self.screen()
        y0 = ui.CARD_LABEL_Y[0]
        cards = [Card(cx, parse_count(self.reader.read(img, (cx - 5, y0, 60, 30)))) for cx in find_cards(img)]
        classify_cards(cards)
        log.info("cards: %s", ", ".join(f"{c.kind}{'x' + str(c.count) if c.count else ''}@{c.cx}" for c in cards))
        troops = [c for c in cards if c.kind == "troop"]
        singles = [c for c in cards if c.kind == "single"]
        spells = [c for c in cards if c.kind == "spell"]
        if not troops and not singles:
            log.warning("no troops found in the bar; ending")
            self.dump("no_troops", img)
            self.go_home()
            return False

        for c in troops:
            self.tap((c.cx, ui.CARD_TAP_Y), wait=0.2)
            for p in edge_points(c.count or 1):
                self.tap(p, wait=0)
        hero_spots = edge_points(len(singles), start=0.4, end=0.6) if singles else []
        for c, p in zip(singles, hero_spots):
            self.tap((c.cx, ui.CARD_TAP_Y), wait=0.2)
            self.tap(p, wait=0)
        self.redeploy_leftovers(troops)
        self.dump("deployed")
        self.wait(6)
        if spells:
            first = spells[0]
            self.tap((first.cx, ui.CARD_TAP_Y), wait=0.2)
            for p in path_points(first.count or 1):
                self.tap(p, wait=0)
        self.wait(4)
        for c in singles:  # second tap on a deployed hero uses its ability
            self.tap((c.cx, ui.CARD_TAP_Y), wait=0.2)
        self.wait(8)
        for c in spells[1:]:
            self.tap((c.cx, ui.CARD_TAP_Y), wait=0.2)
            for p in path_points(c.count or 1, 0.55, 0.75):
                self.tap(p, wait=0)
        return self.finish_battle()

    def redeploy_leftovers(self, troops: list[Card]) -> None:
        """Taps that land in the enemy's red zone deploy nothing (the red zone grows with
        their layout). Re-read each troop card and drop what's left further out."""
        for offset in (60, 100):
            img = self.screen()
            y0 = ui.CARD_LABEL_Y[0]
            left = [(c, parse_count(self.reader.read(img, (c.cx - 5, y0, 60, 30))) or 0) for c in troops]
            left = [(c, n) for c, n in left if n > 0]
            if not left:
                return
            log.info("redeploying %s further out (%dpx)", ", ".join(f"x{n}@{c.cx}" for c, n in left), offset)
            for c, n in left:
                self.tap((c.cx, ui.CARD_TAP_Y), wait=0.2)
                for p in edge_points(n, offset=offset):
                    self.tap(p, wait=0)

    def finish_battle(self, timeout: float = 200) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            self.wait(5)
            img = self.screen()
            if self.where(img) is Screen.BATTLE:
                continue
            line = self.reader.find(img, ui.RESULTS_AREA, ("return home", "home"))
            if line:
                self.dump("results", img)
                log.info("battle over; returning home")
                self.tap(line.center, wait=4)
                return True
        log.info("battle timed out; ending it")
        self.go_home()
        return True

    # ---- the loop -----------------------------------------------------------------------
    def cycle(self) -> tuple[float, str]:
        """One full pass. Returns (seconds to sleep, why)."""
        if not self.go_home():
            return 60, "could not reach the home screen"
        if in_builder_base(self.screen()) and not self.bb.travel_home():
            return 300, "stuck in the Builder Base"
        self.zoom_home()
        img = self.screen()
        status = self.home_status(img)
        if self.collect_resources(img, status.fill):
            status = self.home_status(self.screen())
        if self.capital.loot_cart(status.fill):
            status = self.home_status(self.screen())
        log.info("home: %s", status)

        builder_due = self.state.get("next_builder_free")
        if (status.free_builders or 0) > 0 or status.free_builders is None or not builder_due or builder_due <= time.time():
            self.upgrade_pass(status)
            status = self.home_status(self.screen())
        self.lab_pass(status)
        self.equipment_pass()
        if self.bb.due():
            self.bb.visit()
            self.go_home()
            self.zoom_home()
        if self.capital.due():
            self.capital.visit()
            self.zoom_home()
        if self.achievements.due():
            self.achievements.visit()
        if self.items.due():
            self.items.visit()
        status = self.home_status(self.screen())
        war_waiting = self.war.check() if self.war.due() else False

        ready, star = self.open_army()
        if ready and self.state.get("spare_battle_potions") and (
                war_waiting or should_attack(ready, status.fill, self.full_at)[0]):
            # A spare Power/Hero Potion lasts an hour: drink it just before attacking.
            self.go_home()
            self.items.use_battle_potions()
            ready, star = self.open_army()
        if war_waiting and ready:
            log.info("attack? war attack first (army ready)")
            self.go_home()
            attacked = self.war.attack()
        else:
            go, why = should_attack(ready, status.fill, self.full_at)
            log.info("attack? %s (%s)", "yes" if go else "no", why)
            attacked = self.farm(status, star == 0) if go else False
        self.go_home()
        if self.clan.due():
            self.clan.request()
            self.go_home()

        now = time.time()
        army_every = self.cfg.get("army_check_minutes", 15) * 60
        candidates = [(army_every, "next army check")]
        if self.state.get("next_builder_free"):
            candidates.append((self.state["next_builder_free"] - now + 30, "next builder frees up"))
        if self.cfg.get("builder_base", True) and self.state.get("bb_next_at"):
            candidates.append((self.state["bb_next_at"] - now, "Builder Base visit"))
        # A waiting war attack keeps war_next_at at 0; the army check then sets the pace.
        if self.war.enabled() and self.state.get("war_next_at", 0) > now:
            candidates.append((self.state["war_next_at"] - now, "Clan War check"))
        if self.cfg.get("clan_capital", True) and self.state.get("capital_next_at"):
            candidates.append((self.state["capital_next_at"] - now, "Clan Capital visit"))
        if self.cfg.get("clan_castle_request", True) and self.state.get("cc_request_next_at"):
            candidates.append((self.state["cc_request_next_at"] - now, "Clan Castle request"))
        if self.state.get("lab_free_at"):
            candidates.append((self.state["lab_free_at"] - now + 30, "lab frees up"))
        if star and star > 0:
            candidates.append((star + 30, "star bonus resets"))
        if attacked:
            candidates.append((60, "collect after attack"))
        secs, reason = min(candidates)
        secs = max(60, min(secs, self.cfg.get("max_sleep_minutes", 60) * 60))
        self.state["last_cycle"] = now
        self._save_state()
        return secs, reason

    def run(self, cycles: int | None = None) -> None:
        self.adb.connect()
        done = 0
        while cycles is None or done < cycles:
            try:
                secs, why = self.cycle()
            except Exception:
                log.exception("cycle failed")
                try:
                    self.dump("error")
                except Exception:
                    log.warning("could not save an error screenshot either")
                secs, why = 120, "retry after error"
            done += 1
            if cycles is not None and done >= cycles:
                break
            log.info("sleeping %s (%s)", _fmt(int(secs)), why)
            time.sleep(secs)


def wall_centroid(img) -> tuple[int, int] | None:
    """Middle of the home village's orange walls (median, so stray orange elsewhere
    barely moves it)."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    m = (hsv[:, :, 0] >= 10) & (hsv[:, :, 0] <= 28) & (hsv[:, :, 1] > 150) & (hsv[:, :, 2] > 170)
    for x, y, w, h in ui.HOME_UI_MASKS:
        m[y : y + h, x : x + w] = False
    ys, xs = m.nonzero()
    if len(xs) < 500:
        return None
    return int(np.median(xs)), int(np.median(ys))


def _fmt(seconds: int | float | None) -> str:
    if seconds is None:
        return "?"
    s = int(seconds)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return " ".join(f"{v}{u}" for v, u in ((d, "d"), (h, "h"), (m, "m")) if v) or f"{s}s"
