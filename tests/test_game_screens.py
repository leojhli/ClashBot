"""Reading real game screenshots (tests/fixtures/*.jpg, 1600x900 from MuMuPlayer)."""
from pathlib import Path

import cv2
import pytest

from clashbot import ui
from clashbot.attack import Card, classify_cards, edge_points, find_cards, parse_count, path_points
from clashbot.ocr import TextReader, bar_fill
from clashbot.screens import Screen, identify
from clashbot.strategy import (
    choose_equipment, choose_research, classify, classify_resource_icon, parse_build_menu, parse_equipment,
)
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
    ("exit_dialog", Screen.EXIT_DIALOG), ("lab_tab", Screen.BUILD_MENU), ("smith_tab", Screen.BUILD_MENU),
    ("lab_popup", Screen.UPGRADE_POPUP), ("equipment_popup", Screen.UPGRADE_POPUP),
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


@pytest.mark.slow
def test_lab_tab(reader):
    im = img("lab_tab")
    busy, options = parse_build_menu(reader.lines(im, ui.BUILD_PANEL))
    assert [b.name.lower() for b in busy] == ["dragon"]
    assert busy[0].seconds_left == 3 * 86400 + 5 * 3600
    for o in options:
        o.resource = classify_resource_icon(im, min(1592, o.cost_line.x + o.cost_line.w + 15), o.cost_line.center[1])
    by_name = {o.name.lower(): o for o in options}
    assert by_name["freeze spell"].cost == 7_000_000 and by_name["freeze spell"].resource == "elixir"
    assert by_name["hog rider"].cost == 50_000 and by_name["hog rider"].resource == "dark"
    full = {"gold": 1.0, "elixir": 1.0, "dark": 1.0}
    res = {"gold": 14_000_000, "elixir": 13_000_000, "dark": 240_000}
    # Freeze is in the focus list, so it beats cheaper dark research.
    assert choose_research(options, res, full, ["dragon", "freeze spell"]).name.lower() == "freeze spell"
    # Without focus, the fullest resource wins; all full here, so shortest dark research.
    assert choose_research(options, {**res, "elixir": 0}, full, []).resource == "dark"


@pytest.mark.slow
def test_smith_tab(reader):
    im = img("smith_tab")
    assert {k: reader.read_int(im, b) for k, b in ui.ORE.items()} == {"shiny": 18456, "glowy": 2461, "starry": 101}
    items = {i.name.lower().replace(" ", ""): i for i in parse_equipment(reader.lines(im, ui.BUILD_PANEL), im)}
    assert len(items) == 9
    assert items["darkorb"].costs == {"shiny": 120} and not items["darkorb"].epic
    assert items["frozenarrow"].costs == {"shiny": 2100, "glowy": 400, "starry": 20}
    assert items["frozenarrow"].epic
    ore = {"shiny": 18456, "glowy": 2461, "starry": 101}
    assert choose_equipment(list(items.values()), ore, ["frozen arrow"]).name.lower() == "frozen arrow"
    # No focus: epics first, cheapest shiny first among them (Giant Gauntlet 1,440).
    assert "gauntlet" in choose_equipment(list(items.values()), ore, []).name.lower()
    # Not enough starry ore for Frozen Arrow: it is skipped.
    assert choose_equipment(list(items.values()), {**ore, "starry": 5}, ["frozen arrow"]).name.lower() != "frozen arrow"
