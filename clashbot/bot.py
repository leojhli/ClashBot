"""Main state machine: home -> collect -> upgrade -> train -> search -> attack -> home."""
from __future__ import annotations

import logging
import time
from enum import Enum, auto
from pathlib import Path

import cv2

from .adb import ADB
from .ocr import DigitReader
from .planner import load_upgrades, plan
from .vision import BuildingDetector, TemplateLibrary

log = logging.getLogger("clashbot")


class State(Enum):
    HOME = auto()
    COLLECT = auto()
    UPGRADE = auto()
    TRAIN = auto()
    SEARCH = auto()
    ATTACK = auto()
    RECOVER = auto()


class Bot:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.adb = ADB(cfg.get("adb_serial"), cfg.get("adb_path", "adb"))
        self.ui = TemplateLibrary(cfg.get("templates_dir", "templates"))
        self.digits = DigitReader(cfg.get("digits_dir", "templates/digits"))
        self.detector = BuildingDetector(cfg.get("yolo_weights"))
        self.upgrades = load_upgrades(cfg.get("upgrades_csv", "data/upgrades.csv"))
        self.regions = cfg.get("regions", {})
        self.ui_wait = cfg.get("ui_wait_seconds", 1.5)
        self.debug_dir = Path(cfg.get("debug_dir", "debug"))
        self.state = State.HOME

    # ---- helpers -----------------------------------------------------------
    def wait(self, seconds: float | None = None) -> None:
        """Give the game time to finish animations / loading before the next read."""
        time.sleep(self.ui_wait if seconds is None else seconds)

    def screen(self):
        return self.adb.screenshot()

    def tap_template(self, name: str) -> bool:
        m = self.ui.find(self.screen(), name)
        if m is None:
            return False
        self.adb.tap(m.x, m.y)
        self.wait()
        return True

    def read(self, screen, key: str) -> int | None:
        region = self.regions.get(key)
        return self.digits.read(screen, region) if region else None

    def dump(self, tag: str) -> None:
        self.debug_dir.mkdir(exist_ok=True)
        cv2.imwrite(str(self.debug_dir / f"{int(time.time())}_{tag}.png"), self.screen())

    # ---- states ------------------------------------------------------------
    def on_home(self) -> State:
        if self.ui.find(self.screen(), "attack_button"):
            return State.COLLECT
        return State.RECOVER

    def on_collect(self) -> State:
        s = self.screen()
        for name in ("collect_gold", "collect_elixir", "collect_dark"):
            for m in self.ui.find_all(s, name):
                self.adb.tap(m.x, m.y)
                self.wait(0.3)
        return State.UPGRADE

    def on_upgrade(self) -> State:
        s = self.screen()
        resources = {
            "gold": self.read(s, "home_gold") or 0,
            "elixir": self.read(s, "home_elixir") or 0,
            "dark": self.read(s, "home_dark") or 0,
        }
        free = self.read(s, "free_builders") or 0
        todo = plan(self.upgrades, resources, free)
        log.info("resources=%s free_builders=%s plan=%s", resources, free, todo)
        # TODO: locate each building (YOLO detector or a saved base layout),
        # tap it, tap the upgrade button, confirm. Left as the next milestone.
        return State.TRAIN

    def on_train(self) -> State:
        # TODO: open army tab, tap "train quick army" template, close.
        if self.tap_template("army_button"):
            self.tap_template("quick_train")
            self.tap_template("train_confirm")
            self.adb.back()
            self.wait()
        return State.SEARCH

    def on_search(self) -> State:
        if not self.tap_template("attack_button") or not self.tap_template("find_match"):
            return State.RECOVER
        min_loot = self.cfg.get("min_loot", 300_000)
        for _ in range(self.cfg.get("max_nexts", 30)):
            self.wait(self.cfg.get("search_load_seconds", 4))
            s = self.screen()
            loot = (self.read(s, "loot_gold") or 0) + (self.read(s, "loot_elixir") or 0)
            log.info("base loot=%s", loot)
            if loot >= min_loot:
                return State.ATTACK
            if not self.tap_template("next_button"):
                return State.RECOVER
        return State.RECOVER

    def on_attack(self) -> State:
        # Heuristic farming deploy: target detected collectors/storages if a
        # model is trained, otherwise deploy along the configured edge points.
        s = self.screen()
        targets = [m for m in self.detector.detect(s) if m.name in ("collector", "storage", "mine")]
        points = [(m.x, m.y) for m in targets] or [tuple(p) for p in self.cfg.get("deploy_points", [])]
        for x, y in points:
            self.adb.tap(x, y)
            self.wait(0.2)
        self.wait(self.cfg.get("battle_seconds", 150))
        self.tap_template("end_battle")
        self.tap_template("return_home")
        return State.HOME

    def on_recover(self) -> State:
        self.dump("recover")
        for name in ("close_x", "okay_button", "return_home", "reload_game"):
            self.tap_template(name)
        self.adb.back()
        self.wait(3)
        return State.HOME

    # ---- loop --------------------------------------------------------------
    def run(self, cycles: int | None = None) -> None:
        self.adb.connect()
        handlers = {
            State.HOME: self.on_home,
            State.COLLECT: self.on_collect,
            State.UPGRADE: self.on_upgrade,
            State.TRAIN: self.on_train,
            State.SEARCH: self.on_search,
            State.ATTACK: self.on_attack,
            State.RECOVER: self.on_recover,
        }
        done = 0
        while cycles is None or done < cycles:
            log.info("state=%s", self.state.name)
            try:
                nxt = handlers[self.state]()
            except Exception:
                log.exception("error in %s", self.state.name)
                nxt = State.RECOVER
            if self.state is State.ATTACK and nxt is State.HOME:
                done += 1
            self.state = nxt
