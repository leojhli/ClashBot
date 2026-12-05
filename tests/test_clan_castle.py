"""Clan chat troop requests and the profile's achievements (tests/fixtures, 1600x900)."""
from pathlib import Path
from types import SimpleNamespace

import cv2
import pytest

from clashbot import ui
from clashbot.clan_castle import ClanCastle
from clashbot.ocr import TextReader
from clashbot.rewards import Achievements

FIX = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(FIX / f"{name}.jpg"))


@pytest.fixture(scope="module")
def reader():
    return TextReader()


@pytest.fixture(scope="module")
def cc(reader):
    return ClanCastle(SimpleNamespace(cfg={}, state={}, reader=reader))


@pytest.mark.parametrize("name,ready", [
    ("chat_open", True), ("cc_request_dialog", True),
    ("chat_request_cooldown", False), ("cc_request_gems", False),
    ("home", False), ("war_map", False), ("battle_menu", False),
])
def test_request_button_ready(cc, name, ready):
    assert cc.ready(img(name)) is ready


def test_cooldown_timer(cc):
    assert cc.cooldown(img("chat_request_cooldown")) == 600
    assert cc.cooldown(img("chat_open")) is None


@pytest.mark.parametrize("name,is_open", [
    ("chat_open", True), ("chat_request_cooldown", True), ("home", False), ("battle_menu", False),
])
def test_chat_open(cc, name, is_open):
    assert cc.chat_open(img(name)) is is_open


def test_request_dialog(reader):
    im = img("cc_request_dialog")
    assert "reinforcement" in reader.read(im, ui.REQUEST_TITLE).lower()
    assert reader.find(im, ui.REQUEST_BUTTONS, ("send",)) is not None


def test_gem_offer_is_recognised(reader):
    im = img("cc_request_gems")
    assert "request now" in reader.read(im, ui.GEM_OFFER_TITLE).lower()
    assert "reinforcement" not in reader.read(im, ui.REQUEST_TITLE).lower()


def test_profile_achievements(reader):
    im = img("profile_achievements")
    ach = Achievements(SimpleNamespace(cfg={}, state={}, reader=reader))
    assert ach.profile_open(im)
    for name in ("home", "chat_open", "war_map", "capital_overview"):
        assert not ach.profile_open(img(name)), name
    rows = [ln.text.lower() for ln in reader.lines(im, ui.PROFILE_LIST)]
    assert any("gold grab" in t for t in rows)
    assert not any("claim" in t for t in rows)   # nothing finished on this page
