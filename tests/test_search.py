"""Reading an enemy base's loot on the scout screen (tests/fixtures/scout.jpg)."""
from pathlib import Path
from types import SimpleNamespace

import cv2

from clashbot import ui
from clashbot.bot import Bot
from clashbot.ocr import TextReader

FIX = Path(__file__).parent / "fixtures"


def test_read_loot_waits_for_the_numbers():
    """The scout screen appears before its loot numbers: an all-zero read is retried."""
    scout = cv2.imread(str(FIX / "scout.jpg"))
    blank = scout.copy()
    for x, y, w, h in (ui.LOOT_GOLD, ui.LOOT_ELIXIR, ui.LOOT_DARK):
        blank[y : y + h, x : x + w] = 0
    frames = iter([blank, blank, scout])
    fake = SimpleNamespace(screen=lambda: next(frames), reader=TextReader(), wait=lambda s=None: None)
    loot = Bot.read_loot(fake)
    assert loot["gold"] > 0 and loot["elixir"] > 0


def test_read_loot_gives_up_on_an_empty_base():
    blank = cv2.imread(str(FIX / "scout.jpg"))
    for x, y, w, h in (ui.LOOT_GOLD, ui.LOOT_ELIXIR, ui.LOOT_DARK):
        blank[y : y + h, x : x + w] = 0
    calls = []
    fake = SimpleNamespace(screen=lambda: calls.append(1) or blank, reader=TextReader(), wait=lambda s=None: None)
    assert Bot.read_loot(fake) == {"gold": 0, "elixir": 0, "dark": 0}
    assert len(calls) == 4
