"""Clan Capital, Forge and Loot Cart screens (tests/fixtures/capital_*.jpg and others, 1600x900)."""
from pathlib import Path
from types import SimpleNamespace

import cv2
import pytest

from clashbot import ui
from clashbot.capital import ClanCapital, progress_bars
from clashbot.ocr import TextReader, parse_fraction
from clashbot.screens import Screen, identify
from clashbot.vision import TemplateLibrary

FIX = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(FIX / f"{name}.jpg"))


@pytest.fixture(scope="module")
def reader():
    return TextReader()


@pytest.fixture(scope="module")
def lib():
    return TemplateLibrary("templates/capital", threshold=0.85)


@pytest.mark.parametrize("name,screen", [
    ("capital_overview", Screen.CAPITAL), ("capital_district", Screen.CAPITAL),
    ("capital_district_none", Screen.CAPITAL), ("capital_contribute", Screen.UPGRADE_POPUP),
])
def test_identify_capital(reader, name, screen):
    assert identify(reader, img(name)) is screen


def test_war_and_home_are_not_capital(reader):
    for name in ("war_map", "home", "bb_home", "battle_menu"):
        assert identify(reader, img(name)) is not Screen.CAPITAL, name


def test_progress_bar_found():
    spots = progress_bars(img("capital_district"))
    assert len(spots) == 1
    x, y = spots[0]
    assert abs(x - 515) <= 20 and abs(y - 335) <= 12   # the Air Defense under the bar


@pytest.mark.parametrize("name", ["capital_district_none", "capital_overview", "home", "home_zoomed_out"])
def test_no_progress_bar(name):
    assert progress_bars(img(name)) == []


def test_loot_cart_label(lib):
    for name in ("home_loot_cart", "home"):
        assert lib.find(img(name), "loot_cart") is not None, name
    for name in ("bb_home", "battle_menu", "build_menu", "war_map"):
        assert lib.find(img(name), "loot_cart") is None, name


def test_airship(lib):
    m = lib.find(img("home_zoomed_out"), "airship")
    assert m is not None and abs(m.x - 890) < 10 and abs(m.y - 821) < 10


def test_forge_title(reader):
    assert "forge" in reader.read(img("forge"), ui.FORGE_TITLE).lower()


def test_raid_not_joined(reader):
    text = " ".join(ln.text for ln in reader.lines(img("capital_raid_not_joined"), ui.RAID_DIALOG)).lower()
    assert "leader" in text and "ends in" in text


def test_contribute_popup(reader):
    im = img("capital_contribute")
    assert parse_fraction(reader.read(im, ui.CONTRIBUTE_PROGRESS)) == (19418, 24000)
    assert reader.find(im, ui.CONTRIBUTE_BUTTON, ("contribute",)) is not None


def test_capital_gold_and_districts(reader):
    cap = ClanCapital(SimpleNamespace(cfg={}, state={}, reader=reader))
    im = img("capital_overview")
    assert cap.capital_gold(im) == 500
    names = [n for n, _ in cap.district_labels(im)]
    for want in ("capital peak", "barbarian camp", "wizard valley", "balloon lagoon"):
        assert want in names, names
