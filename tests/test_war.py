"""Clan War screens (tests/fixtures/war_*.jpg: a Clan War League battle day, 1600x900)."""
from pathlib import Path
from types import SimpleNamespace

import cv2
import pytest

from clashbot import ui
from clashbot.ocr import TextReader
from clashbot.screens import Screen, identify
from clashbot.war import ClanWar, WarBase, button_lit, choose_target, norm_name, parse_label, popup_stars

FIX = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(FIX / f"{name}.jpg"))


@pytest.fixture(scope="module")
def reader():
    return TextReader()


@pytest.fixture(scope="module")
def war(reader):
    return ClanWar(SimpleNamespace(cfg={}, state={}, reader=reader))


@pytest.mark.parametrize("name", ["war_map", "war_map_own", "war_popup_0star", "war_popup_new",
                                  "war_popup_3star", "war_popup_2star"])
def test_identify_war(reader, name):
    assert identify(reader, img(name)) is Screen.WAR


def test_other_screens_are_not_war(reader):
    for name in ("home", "battle_menu", "bb_attack_menu", "scout", "battle"):
        assert identify(reader, img(name)) is not Screen.WAR, name


def test_status(war):
    st = war.read_status(img("war_map"))
    assert st.phase == "battle"
    assert st.attacks_left == 0
    assert st.seconds_left == 19 * 3600 + 50 * 60


@pytest.mark.parametrize("name,rank,stars,pct", [
    ("war_popup_0star", 15, 0, 26),     # attacked, no stars
    ("war_popup_new", 14, 0, None),     # never attacked
    ("war_popup_3star", 3, 3, 100),
    ("war_popup_2star", 1, 2, 90),
])
def test_popup(war, name, rank, stars, pct):
    r, base = war.read_popup(img(name))
    assert (r, base.stars, base.percent) == (rank, stars, pct)


@pytest.mark.parametrize("name", ["war_popup_0star", "war_popup_new", "war_popup_2star"])
def test_attack_button_grey_when_used(reader, name):
    im = img(name)
    line = reader.find(im, ui.WAR_POPUP_BUTTONS, ("attack",))
    assert line is not None
    assert not button_lit(im, line)


def test_popup_stars_alone():
    assert popup_stars(img("war_popup_3star")) == 3
    assert popup_stars(img("war_map")) == 0


def test_map_labels_find_own_base(war):
    ours, theirs = war.map_labels(img("war_map_own"))
    assert any(r == 15 and norm_name(n) == "leo" for r, n, _ in ours)
    assert any(r == 15 and norm_name(n) == "osvi" for r, n, _ in theirs)
    assert all(ln.center[0] < 790 for _, _, ln in ours)


def test_player_name_on_home(reader):
    assert norm_name(reader.read(img("home"), ui.PROFILE_NAME)) == "leo"


def test_parse_label():
    assert parse_label("15. leo") == (15, "leo")
    assert parse_label("2.kanadaerik") == (2, "kanadaerik")
    assert parse_label("Attacks remaining") is None
    assert norm_name("1eo") == "leo"


def b(rank, stars):
    return WarBase(rank, stars)


def test_target_mirror_first():
    assert choose_target([b(r, 0) for r in range(1, 16)], 10).rank == 10


def test_target_fewest_stars_at_or_below():
    assert choose_target([b(10, 1), b(11, 0), b(12, 0), b(9, 0)], 10).rank == 11


def test_target_above_when_below_done():
    bases = [b(13, 3), b(14, 3), b(15, 3), b(12, 2), b(11, 1)]
    assert choose_target(bases, 13).rank == 11      # fewest stars beats distance
    assert choose_target(bases + [b(1, 0)], 13).rank == 1


def test_target_none_when_all_three_starred():
    assert choose_target([b(1, 3), b(2, 3)], 1) is None


def test_target_without_own_rank_takes_weakest():
    assert choose_target([b(1, 0), b(15, 0), b(14, 1)], None).rank == 15
