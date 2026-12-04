"""Reading real game screenshots (tests/fixtures/*.jpg, 1600x900 from MuMuPlayer)."""
from pathlib import Path

import cv2
import pytest

from clashbot import ui
from clashbot.attack import Card, classify_cards, edge_points, find_cards, parse_count, path_points
from clashbot.ocr import TextReader, bar_fill
from clashbot.screens import Screen, identify
from clashbot.strategy import classify, classify_resource_icon, parse_build_menu
from clashbot.vision import TemplateLibrary

FIX = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(FIX / f"{name}.jpg"))


@pytest.fixture(scope="module")
def reader():
    return TextReader()


@pytest.mark.parametrize("name,screen", [
    ("home", Screen.HOME), ("battle_menu", Screen.BATTLE_MENU), ("army", Screen.ARMY),
    ("scout", Screen.SCOUT), ("battle", Screen.BATTLE), ("build_menu", Screen.BUILD_MENU),
    ("upgrade_popup", Screen.UPGRADE_POPUP), ("disconnected", Screen.DISCONNECTED),
    ("exit_dialog", Screen.EXIT_DIALOG),
])
def test_identify_screens(reader, name, screen):
    assert identify(reader, img(name)) is screen


def test_home_numbers(reader):
    h = img("home")
    assert reader.read_int(h, ui.GOLD) == 9881869
    assert reader.read_int(h, ui.ELIXIR) == 12646137
    assert reader.read_int(h, ui.DARK) == 240000
    assert reader.read_fraction(h, ui.BUILDERS) == (0, 5)


def test_storage_fill():
    h = img("home")
    assert 0.6 < bar_fill(h, "gold", ui.BAR_ROWS["gold"], ui.BAR_X["gold"]) < 0.8
    assert bar_fill(h, "elixir", ui.BAR_ROWS["elixir"], ui.BAR_X["elixir"]) > 0.95
    assert bar_fill(h, "dark", ui.BAR_ROWS["dark"], ui.BAR_X["dark"]) > 0.95


def test_army_loot_and_star_bonus(reader):
    assert reader.read_fraction(img("army"), ui.ARMY_COUNT) == (265, 265)
    s = img("scout")
    assert reader.read_int(s, ui.LOOT_GOLD) == 1979276
    assert reader.read_int(s, ui.LOOT_ELIXIR) == 3722706
    assert reader.read_int(s, ui.LOOT_DARK) == 26600
    assert reader.read_duration(img("battle_menu"), ui.STAR_BONUS_NEXT) == 12 * 3600 + 3 * 60


def test_collect_bubbles_found_outside_ui():
    lib = TemplateLibrary(Path(__file__).parents[1] / "templates" / "collect", threshold=0.8)
    h = img("home")
    found = {n: lib.find_all(h, n) for n in ("gold", "elixir", "dark")}
    assert len(found["gold"]) >= 5 and len(found["elixir"]) >= 5 and len(found["dark"]) == 3


def test_troop_bar_cards(reader):
    b = img("battle")
    xs = find_cards(b)
    assert len(xs) == 11
    cards = classify_cards([Card(x, parse_count(reader.read(b, (x - 5, ui.CARD_LABEL_Y[0], 60, 30)))) for x in xs])
    assert [c.kind for c in cards] == ["troop"] * 3 + ["single"] * 5 + ["spell"] * 3
    assert [c.count for c in cards[:3]] == [30, 13, 1]


def test_empty_card_slots_are_not_cards():
    # Two dashed empty slots sit right of the Freeze card (x ~1295 and ~1415).
    xs = find_cards(img("battle_empty_slots"))
    assert max(xs) < 1240
    assert {555, 676, 797, 1053, 1174} <= set(xs)


def test_deploy_points_are_on_screen_and_outside_base():
    for x, y in edge_points(13):
        assert 0 < x < 1600 and 0 < y < 730
    # edge points lie up-left of the line between the map corners (outside the base)
    (lx, ly), (tx, ty) = ui.MAP_LEFT, ui.MAP_TOP
    for x, y in edge_points(5):
        assert (tx - lx) * (y - ly) - (ty - ly) * (x - lx) < 0
    for x, y in path_points(3):
        assert min(lx, tx) < x < ui.MAP_CENTER[0] + 1


@pytest.mark.slow
def test_build_menu_end_to_end(reader):
    b = img("build_menu")
    busy, options = parse_build_menu(reader.lines(b, ui.BUILD_PANEL))
    assert len(busy) == 5
    by = {classify(o.name): o for o in options}
    assert by["barbarian king"].cost == 61000
    assert by["elixir collector"].cost == 800000
    for o in options:
        o.resource = classify_resource_icon(b, min(1592, o.cost_line.x + o.cost_line.w + 15), o.cost_line.center[1])
    assert by["barbarian king"].resource == "dark"
    assert by["blacksmith"].resource == "elixir"
    assert by["elixir collector"].resource == "gold"


def test_star_bonus_timer_with_double_digit_hours(reader):
    # '11h' is read as '1h' at normal size; read_duration upscales to avoid that
    assert reader.read_duration(img("battle_menu_11h"), ui.STAR_BONUS_NEXT) == 11 * 3600 + 28 * 60
