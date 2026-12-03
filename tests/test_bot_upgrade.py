"""Upgrade tap flow against a fake emulator."""
import numpy as np
import pytest
import yaml

from clashbot.bot import Bot
from clashbot.planner import Upgrade
from clashbot.vision import Match

BUTTONS = {"upgrade_button": (900, 1000), "upgrade_confirm": (960, 700), "close_x": (1500, 100)}


class FakeGame:
    """Pretends to be both the ADB link and the template library."""

    def __init__(self, enough_resources=True, building=(600, 450)):
        self.visible: set[str] = set()
        self.taps: list[tuple[int, int]] = []
        self.enough = enough_resources
        self.building = building

    # ADB side
    def screenshot(self):
        return np.zeros((10, 10, 3), np.uint8)

    def tap(self, x, y):
        self.taps.append((x, y))
        if (x, y) == self.building:
            self.visible = {"upgrade_button"}
        elif (x, y) == BUTTONS["upgrade_button"]:
            self.visible = {"upgrade_confirm"}
        elif (x, y) == BUTTONS["upgrade_confirm"]:
            self.visible = set() if self.enough else {"not_enough", "close_x"}
        else:
            self.visible = set()

    def connect(self):
        pass

    # template side
    def find(self, screen, name):
        if name in self.visible:
            x, y = BUTTONS.get(name, (1, 1))
            return Match(name, x, y, 1.0)
        return None


@pytest.fixture
def bot(tmp_path, monkeypatch):
    csv = tmp_path / "upgrades.csv"
    csv.write_text("building,to_level,resource,cost,hours,priority\nmine,3,gold,10,1,1\n")
    cfg = {
        "upgrades_csv": str(csv),
        "templates_dir": str(tmp_path),
        "digits_dir": str(tmp_path),
        "layout_path": str(tmp_path / "layout.yaml"),
        "progress_path": str(tmp_path / "progress.json"),
        "debug_dir": str(tmp_path / "debug"),
        "ui_wait_seconds": 0,
        "neutral_point": [5, 5],
    }
    b = Bot(cfg)
    monkeypatch.setattr(b, "dump", lambda tag: None)
    return b


def attach(bot, game):
    bot.adb = game
    bot.ui = game
    return game


def test_upgrade_success_taps_building_upgrade_confirm(bot):
    g = attach(bot, FakeGame())
    assert bot.upgrade_one(Upgrade("mine", 3, "gold", 10, 1, 1), (600, 450)) is True
    assert g.taps == [(600, 450), BUTTONS["upgrade_button"], BUTTONS["upgrade_confirm"], (5, 5)]


def test_upgrade_not_enough_resources_closes_popup(bot):
    g = attach(bot, FakeGame(enough_resources=False))
    assert bot.upgrade_one(Upgrade("mine", 3, "gold", 10, 1, 1), (600, 450)) is False
    assert BUTTONS["close_x"] in g.taps


def test_wrong_position_gives_up(bot):
    g = attach(bot, FakeGame(building=(1, 1)))
    assert bot.upgrade_one(Upgrade("mine", 3, "gold", 10, 1, 1), (600, 450)) is False
    assert BUTTONS["upgrade_confirm"] not in g.taps


def test_on_upgrade_records_progress(bot, tmp_path):
    (tmp_path / "layout.yaml").write_text(
        yaml.safe_dump({"anchor": "anchor_townhall", "buildings": {"mine": [100, 50]}})
    )
    from clashbot.layout import BaseLayout

    bot.layout = BaseLayout.load(tmp_path / "layout.yaml")
    g = FakeGame(building=(600, 450))
    attach(bot, g)
    bot.total_builders = 1
    bot.read = lambda screen, key: 1000  # plenty of every resource
    orig_find = g.find
    g.find = lambda s, n: Match(n, 500, 400, 1.0) if n == "anchor_townhall" else orig_find(s, n)

    bot.on_upgrade()
    assert "mine" in bot.progress.running
    assert (tmp_path / "progress.json").exists()
