"""Working out which game screen is showing, from text at known places."""
from __future__ import annotations

from enum import Enum, auto

from . import ui
from .ocr import TextReader


class Screen(Enum):
    EXIT_DIALOG = auto()    # "Confirm Exit: Do you want to quit the game?"
    DISCONNECTED = auto()   # "Anyone there?", "Another device is connected", maintenance, ...
    HOME = auto()
    BUILD_MENU = auto()
    UPGRADE_POPUP = auto()
    BATTLE_MENU = auto()
    ARMY = auto()
    SCOUT = auto()
    BATTLE = auto()
    UNKNOWN = auto()


# Checked in order: overlays (popups, menus) before the screens under them.
CHECKS: list[tuple[Screen, tuple[int, int, int, int], tuple[str, ...]]] = [
    (Screen.EXIT_DIALOG, ui.EXIT_TEXT, ("quit the game", "quit")),
    (Screen.DISCONNECTED, ui.DIALOG_TITLE,
     ("anyone there", "disconnected", "connection", "another device", "maintenance", "break", "update")),
    (Screen.UPGRADE_POPUP, ui.UPGRADE_TITLE, ("upgrade",)),
    # Header per tab: "Buildings & Heroes", "Army Upgrades" (lab), "Hero Equipment" (blacksmith)
    (Screen.BUILD_MENU, ui.BUILD_PANEL_HEADER, ("buildings", "heroes", "upgrades", "equipment")),
    (Screen.ARMY, ui.ARMY_HEADER, ("my army", "army")),
    (Screen.SCOUT, ui.NEXT_LABEL, ("next",)),
    (Screen.BATTLE, ui.BATTLE_TIMER_LABEL, ("battle ends", "ends in")),
    (Screen.BATTLE_MENU, ui.BATTLE_MENU_LABEL, ("find a match", "match")),
    (Screen.HOME, ui.HOME_BUILD_LABEL, ("build",)),
]


def identify(reader: TextReader, img) -> Screen:
    for screen, box, words in CHECKS:
        text = reader.read(img, box).lower()
        if any(w in text for w in words):
            return screen
    return Screen.UNKNOWN
