from clashbot.ocr import Line, parse_duration, parse_fraction, parse_int
from clashbot.strategy import (
    Busy,
    Option,
    choose_upgrade,
    classify,
    loot_threshold,
    loot_value,
    parse_build_menu,
    priority,
    should_attack,
)


def test_parsers():
    assert parse_duration("3d 6H") == 3 * 86400 + 6 * 3600
    assert parse_duration("13H7M") == 13 * 3600 + 7 * 60
    assert parse_duration("21M-19s") == 21 * 60 + 19
    assert parse_duration("Ido") is None
    assert parse_int("9 883 069") == 9883069
    assert parse_fraction("0/5") == (0, 5)
    assert parse_fraction("071") is None


def test_classify_tolerates_ocr_misreads():
    assert classify("BiacksMitH") == "blacksmith"
    assert classify("ElixiRCollectoRX7") == "elixir collector"
    assert classify("ARCHeR QUeeN") == "archer queen"
    assert classify("TowN Hall") == "town hall"
    assert classify("Dark Elixir Storage") == "dark elixir storage"


def test_priority_order_follows_guides():
    order = ["Archer Queen", "Laboratory", "Army Camp", "Scattershot", "Cannon",
             "Gold Storage", "Elixir Collector x 7", "Wall x 300"]
    scores = [priority(n) for n in order]
    assert scores == sorted(scores, reverse=True)


def test_town_hall_is_late_when_maxing_and_first_when_rushing():
    assert priority("Town Hall", "max") < priority("Cannon", "max")
    assert priority("Town Hall", "max") > priority("Wall", "max")
    assert priority("Town Hall", "rush") > priority("Archer Queen", "rush")
    assert priority("Cannon", "rush") < priority("Cannon", "max")


def L(y, x, text, w=120, h=24):
    return Line(x, y, w, h, text)


# OCR lines as read from the real Build menu (tests/fixtures/build_menu.jpg)
BUILD_MENU_LINES = [
    L(78, 1191, "ARcher Tower"), L(80, 1499, "3H 46M", 70),
    L(128, 1191, "CaNNON"), L(127, 1499, "4H 24M", 70),
    L(176, 1191, "ARcher Tower"), L(176, 1500, "6H 24m", 70),
    L(225, 1191, "TowN Hall"), L(225, 1505, "13H 7M", 70),
    L(271, 1189, "ARMY CaMp"), L(273, 1512, "3d 6H", 60),
    L(312, 1294, "Suggested upgRades", 180),
    L(348, 1244, "BaRbaRiaN KiNg", 160), L(347, 1541, "3de", 30), L(372, 1496, "61 000", 70),
    L(421, 1245, "BlacksMitH"), L(419, 1510, "4d 12H", 60), L(443, 1459, "6 200 000", 100),
    L(492, 1245, "Elixir Collector x 7", 200), L(491, 1541, "6H", 30), L(514, 1474, "800 000", 90),
    L(555, 1314, "OtHeR upgRades", 150),
    L(591, 1244, "ARcHer Queen", 140), L(589, 1516, "2d 6m", 55), L(612, 1491, "45 000", 70), L(624, 1187, "35", 20),
    L(663, 1244, "MiNiON PRiNce", 140), L(659, 1543, "d0", 25), L(684, 1496, "19 000", 70),
    L(734, 1245, "Royal CHaMpioN", 150), L(733, 1534, "10H", 35), L(756, 1498, "15 000", 70),
]


def test_parse_build_menu_splits_busy_and_options():
    busy, options = parse_build_menu(BUILD_MENU_LINES)
    assert [classify(b.name) for b in busy] == ["archer tower", "cannon", "archer tower", "town hall", "army camp"]
    assert busy[3].seconds_left == 13 * 3600 + 7 * 60
    names = [classify(o.name) for o in options]
    assert names == ["barbarian king", "blacksmith", "elixir collector", "archer queen", "minion prince", "royal champion"]
    costs = {classify(o.name): o.cost for o in options}
    assert costs["barbarian king"] == 61000 and costs["blacksmith"] == 6200000 and costs["royal champion"] == 15000


def opt(name, cost, res):
    return Option(name, cost, 3600, (0, 0), None, res)


def test_choose_best_affordable_with_one_hero_at_a_time():
    options = [opt("Archer Queen", 45000, "dark"), opt("Blacksmith", 6200000, "elixir"),
               opt("Elixir Collector", 800000, "gold")]
    res = {"gold": 9_000_000, "elixir": 12_000_000, "dark": 240_000}
    assert classify(choose_upgrade(options, res, []).name) == "archer queen"
    # a hero is already upgrading: skip heroes
    busy = [Busy("Barbarian King", 3600)]
    assert classify(choose_upgrade(options, res, busy).name) == "blacksmith"
    # can't afford the blacksmith: take the next best instead of idling
    poor = {"gold": 9_000_000, "elixir": 100, "dark": 0}
    assert classify(choose_upgrade(options, poor, busy).name) == "elixir collector"
    assert choose_upgrade(options, {"gold": 0, "elixir": 0, "dark": 0}, busy) is None


def test_attack_decisions():
    assert should_attack(False, {"gold": 0.1})[0] is False
    assert should_attack(True, {"gold": 0.99, "elixir": 0.97, "dark": 0.96})[0] is False
    assert should_attack(True, {"gold": 0.7, "elixir": 0.97, "dark": 0.7})[0] is True


def test_loot_value_ignores_full_storages():
    loot = {"gold": 1_000_000, "elixir": 2_000_000, "dark": 10_000}
    fill = {"gold": 0.5, "elixir": 0.99, "dark": 0.5}
    assert loot_value(loot, fill, dark_weight=60) == 1_000_000 + 600_000
    assert loot_threshold(1_000_000, star_bonus_ready=True) == 600_000
    assert loot_threshold(1_000_000, star_bonus_ready=False) == 1_000_000
