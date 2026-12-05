"""Builder Base screens (tests/fixtures/bb_*.jpg, 1600x900 from MuMuPlayer)."""
from pathlib import Path

import cv2
import pytest

from clashbot import ui
from clashbot.attack import find_cards
from clashbot.builder_base import card_is_grey, cluster, drop_point
from clashbot.ocr import TextReader
from clashbot.screens import Screen, identify, in_builder_base
from clashbot.strategy import bb_choose_upgrade, bb_priority, classify_resource_icon, parse_build_menu
from clashbot.vision import TemplateLibrary

FIX = Path(__file__).parent / "fixtures"


def img(name):
    # Most fixtures are JPEG; ones where exact colours matter (the dim red
    # deploy line) are PNG, as the bot's own screenshots are.
    png = FIX / f"{name}.png"
    return cv2.imread(str(png if png.exists() else FIX / f"{name}.jpg"))


@pytest.fixture(scope="module")
def reader():
    return TextReader()


@pytest.mark.parametrize("name,screen", [
    ("bb_home", Screen.HOME), ("bb_attack_menu", Screen.BB_BATTLE_MENU), ("bb_battle_prep", Screen.BATTLE),
    ("bb_stage2", Screen.BATTLE), ("bb_build_menu", Screen.BUILD_MENU), ("bb_lab_tab", Screen.BUILD_MENU),
])
def test_identify_bb_screens(reader, name, screen):
    assert identify(reader, img(name)) is screen


def test_which_village():
    assert in_builder_base(img("bb_home"))
    for name in ("home", "build_menu", "lab_tab", "battle_menu"):
        assert not in_builder_base(img(name)), name


def test_bb_numbers(reader):
    h = img("bb_home")
    assert reader.read_int(h, ui.GOLD) == 1580004
    assert reader.read_int(h, ui.ELIXIR) == 281237
    assert reader.read_fraction(h, ui.BUILDERS) == (0, 3)


def test_bb_bubbles():
    lib = TemplateLibrary("templates/bb", threshold=0.8)
    h = img("bb_home")
    assert len(lib.find_all(h, "gold")) == 1
    assert len(lib.find_all(h, "elixir")) == 2
    assert len(lib.find_all(h, "gem")) == 1
    assert lib.find(h, "clock") is not None
    home = img("home")
    assert all(not lib.find_all(home, n) for n in lib.templates)


@pytest.mark.slow
def test_bb_build_menu(reader):
    im = img("bb_build_menu")
    busy, options = parse_build_menu(reader.lines(im, ui.BUILD_PANEL))
    assert len(busy) == 3
    for o in options:
        if o.cost_line is not None:
            o.resource = classify_resource_icon(im, min(1592, o.cost_line.x + o.cost_line.w + 15), o.cost_line.center[1])
    by = {o.name.lower().replace(" ", ""): o for o in options}
    assert by["roaster"].resource == "gold" and by["roaster"].cost == 1_400_000
    assert by["starlaboratory"].resource == "elixir" and by["starlaboratory"].seconds == 4 * 86400
    # Battle Machine outranks the Star Lab; with 1.6M+ elixir it is picked first.
    pick = bb_choose_upgrade(options, {"gold": 1_580_004, "elixir": 2_000_000}, busy)
    assert "machine" in pick.name.lower()
    pick = bb_choose_upgrade(options, {"gold": 1_580_004, "elixir": 281_237}, busy)
    assert pick.name.lower() == "roaster"


def test_bb_priorities():
    assert bb_priority("Battle Machine") > bb_priority("Star Laboratory") > bb_priority("Roaster")
    assert bb_priority("Double Cannon") > bb_priority("Gold Mine") > bb_priority("Builder Hall") > bb_priority("Wall")
    assert bb_priority("Gem Mine") > bb_priority("Gold Mine")


def test_bb_cards_and_grey():
    im = img("bb_stage2")
    xs = find_cards(im)
    assert len(xs) == 8
    grey = [card_is_grey(im, x) for x in xs]
    assert grey == [False, True, True, False, False, False, False, False]


@pytest.mark.parametrize("name,line_x", [
    ("bb_stage1_dim_line", 1168),   # far-side boundary is dim red
    ("bb_stage1_wide", 1025),       # base reaching close to the field edge
])
def test_bb_drop_point_is_past_the_red_line(name, line_x):
    x, y = drop_point(img(name), side=0)
    assert line_x + 15 < x < line_x + 80
    assert 380 < y < 460


def test_bb_drop_point_none_without_a_line():
    assert drop_point(img("bb_stage2"), side=0) is None


def test_cluster_is_tight():
    pts = cluster((1000, 400), 7)
    assert len(pts) == 7 and all(abs(x - 1000) <= 12 and abs(y - 400) <= 12 for x, y in pts)


@pytest.mark.slow
@pytest.mark.parametrize("name,cost,x_range", [
    ("upgrade_popup", 61000, (1000, 1220)),       # home village building / hero
    ("lab_popup", 50000, (1000, 1220)),           # laboratory (a "Confirm Hammer" button sits left of it)
    ("bb_upgrade_popup", 1400000, (660, 950)),    # Builder Base: one centred button
])
def test_confirm_button_found_by_cost(name, cost, x_range):
    import yaml

    from clashbot.bot import Bot

    bot = Bot(yaml.safe_load(open("config.yaml")))
    btn = bot.confirm_button(img(name), cost)
    assert btn is not None
    assert x_range[0] < btn.center[0] < x_range[1] and btn.center[1] > 740


def test_boats_found_by_template():
    lib = TemplateLibrary("templates/travel", threshold=0.75)
    assert lib.find(img("bb_home"), "boat_bb") is not None
    assert lib.find(img("bb_home"), "boat_home") is None
    assert lib.find(img("home"), "boat_home") is not None
    assert lib.find(img("home"), "boat_bb") is None
