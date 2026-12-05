"""Working out which game screen is showing, from text at known places."""
from __future__ import annotations

import cv2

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
    BB_BATTLE_MENU = auto()   # Builder Base "Start Attack" popup
    WAR = auto()              # Clan War / Clan War League map
    CAPITAL = auto()          # Clan Capital overview or a district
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
    # "Battle starts in" is the Builder Base's prep countdown before each stage.
    (Screen.BATTLE, ui.BATTLE_TIMER_LABEL, ("battle ends", "ends in", "battle starts", "starts in")),
    # The Capital overview also has "Return Home" where the war map does: check it first.
    (Screen.CAPITAL, ui.CAPITAL_TITLE, ("clan capital",)),
    (Screen.CAPITAL, ui.CAPITAL_MAP_LABEL, ("map",)),
    # The war map's "Attacks remaining" sits just under the BB "Start Attack" title box.
    (Screen.WAR, ui.WAR_RETURN_LABEL, ("return",)),
    (Screen.BATTLE_MENU, ui.BATTLE_MENU_LABEL, ("find a match", "match")),
    (Screen.BB_BATTLE_MENU, ui.BB_ATTACK_TITLE, ("start attack", "attack")),
    (Screen.HOME, ui.HOME_BUILD_LABEL, ("build",)),
]


def in_builder_base(img) -> bool:
    """The Builder Base shows two resources, so the gem bar's green "+" sits one row
    higher than in the home village (which also shows dark elixir)."""
    x, y = ui.BB_GEM_PLUS
    hsv = cv2.cvtColor(img[y - 5 : y + 5, x - 5 : x + 5], cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    green = (hsv[:, 0] >= 40) & (hsv[:, 0] <= 70) & (hsv[:, 1] > 120) & (hsv[:, 2] > 100)
    return bool(green.mean() > 0.6)


def identify(reader: TextReader, img) -> Screen:
    for screen, box, words in CHECKS:
        text = reader.read(img, box).lower()
        if any(w in text for w in words):
            return screen
    return Screen.UNKNOWN
