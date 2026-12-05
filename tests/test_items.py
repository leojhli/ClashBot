"""Magic items: spare counts and item popups (tests/fixtures, 1600x900)."""
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import pytest

from clashbot import ui
from clashbot.items import MagicItems, confirm_spends_potion, item_kind, parse_count
from clashbot.ocr import TextReader

FIX = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(FIX / f"{name}.jpg"))


@pytest.fixture(scope="module")
def reader():
    return TextReader()


def items(reader, **state):
    return MagicItems(SimpleNamespace(cfg={}, state=dict(state), reader=reader))


def test_parse_count():
    assert parse_count("7/5") == (7, 5)
    assert parse_count(" 1/1") == (1, 1)
    assert parse_count("17h59m") is None


def test_spare_slots(reader):
    slots = items(reader).spare_slots(img("magic_items"))
    # Power Potion 7/5, Clock Tower Potion 6/5, Research Potion 6/5; nothing else is over its cap.
    assert [(x // 10, spare) for (x, _), spare in sorted(slots)] == [(20, 2), (60, 1), (100, 1)]
    for (x, y), _ in slots:
        assert abs(y - 340) <= 15


def test_item_kind():
    assert item_kind("ReseaRCH PtioON") == "research potion"
    assert item_kind("Clock ToweR Potion") is None      # Builder Base only: left alone
    assert item_kind("PoweR Potion") == "power potion"
    assert item_kind("HeRO POtiON") == "hero potion"
    assert item_kind("RsouRce PtioN") is None
    assert item_kind("Book of Heroes") is None
    assert item_kind("Hammer of Building") is None


@pytest.mark.parametrize("name,kind", [("item_power_potion", "power potion"), ("item_research_potion", "research potion")])
def test_item_popup(reader, name, kind):
    im = img(name)
    it = items(reader)
    assert item_kind(reader.read(im, ui.ITEM_TITLE)) == kind
    assert it.popup_open(im)
    use = it._use_button(im)
    assert use is not None and use.center[0] > 900      # the green Use, never the red Sell
    assert not it.popup_open(img("magic_items"))


def test_wanted(reader):
    now = time.time()
    it = items(reader, lab_free_at=now + 69 * 3600, bb_builder_free=now + 5 * 3600)
    assert it._wanted("research potion", battle=False)
    assert not it._wanted("builder potion", battle=False)      # no builder timer known
    assert not it._wanted("power potion", battle=False)        # only just before an attack
    assert it._wanted("power potion", battle=True)
    assert not it._wanted("research potion", battle=True)
    assert not items(reader, lab_free_at=now + 600)._wanted("research potion", battle=False)


def test_battle_potion_not_twice_in_an_hour(reader):
    it = items(reader, spare_battle_potions=["power potion"], battle_potion_until=time.time() + 1800)
    assert it.use_battle_potions() == []


@pytest.mark.parametrize("name", ["item_confirm_research", "item_confirm_power"])
def test_confirm_button(reader, name):
    it = items(reader)
    im = img(name)
    assert "?" in reader.read(im, ui.ITEM_CONFIRM_TITLE)
    assert confirm_spends_potion(im, it.confirm_label(im))


@pytest.mark.parametrize("name", ["cc_request_gems", "magic_items", "item_research_potion", "home"])
def test_confirm_button_never_elsewhere(reader, name):
    # Never the gem offer ("Request Now!" 22 gems), the bare panel or an item popup.
    im = img(name)
    assert not confirm_spends_potion(im, items(reader).confirm_label(im))


def test_count_at(reader):
    it = items(reader)
    assert it._count_at(img("magic_items"), (1005, 340)) == (6, 5)
    assert it._count_at(img("magic_items"), (205, 340)) == (7, 5)
