"""What to upgrade and when to attack.

Upgrade priorities follow community guides current to late 2026:
- TrophyCoach, "What to Upgrade First in Clash of Clans (2026 Order)"
- Blueprint CoC, "TH13 Upgrade Guide 2026"
Both put heroes and the Laboratory first, then offense buildings (army camps,
barracks, spell factory, clan castle), then the key defenses, with storages
and collectors after, and walls last as filler for idle builders. Both also
say: keep every builder busy (if the best upgrade is unaffordable, start the
next best one), upgrade heroes one at a time, and for most players max the
base before upgrading the Town Hall rather than rushing.

`strategy: max` (default) follows that. `strategy: rush` moves the Town Hall
to the top and pushes defenses down, for players who want to climb fast.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

import cv2
import numpy as np

from .ocr import Line, parse_duration, parse_int

# (keyword, priority). Longer / more specific keywords first so that e.g.
# "dark elixir storage" wins over "elixir storage", "seeking air mine" over "gold mine".
PRIORITIES: list[tuple[str, int]] = [
    # heroes and hero buildings
    ("archer queen", 100), ("grand warden", 99), ("royal champion", 98), ("hero hall", 97),
    ("minion prince", 96), ("barbarian king", 95),
    # research and hero equipment / pets
    ("laboratory", 94), ("blacksmith", 90), ("pet house", 90),
    # offense buildings
    ("army camp", 88), ("clan castle", 86), ("dark barracks", 84), ("barracks", 84),
    ("dark spell factory", 82), ("spell factory", 83), ("workshop", 80),
    # key defenses (Blueprint's TH13 order: Scattershot, Eagle, Infernos, X-Bows, Air Defense)
    ("scattershot", 75), ("eagle artillery", 74), ("inferno tower", 73), ("x bow", 70),
    ("xbow", 70), ("air defense", 68), ("monolith", 68), ("spell tower", 66),
    ("wizard tower", 64), ("bomb tower", 60), ("air sweeper", 58), ("hidden tesla", 58),
    ("archer tower", 55), ("mortar", 55), ("cannon", 52), ("builder s hut", 50), ("builders hut", 50),
    # economy
    ("dark elixir storage", 48), ("gold storage", 48), ("elixir storage", 48),
    ("dark elixir drill", 30), ("gold mine", 30), ("elixir collector", 30),
    # traps
    ("seeking air mine", 25), ("giant bomb", 25), ("air bomb", 25), ("spring trap", 25),
    ("skeleton trap", 25), ("tornado trap", 25), ("bomb", 25),
    # filler
    ("wall", 5),
]
TOWN_HALL_MAX = 12      # max strategy: after everything except walls
TOWN_HALL_RUSH = 101    # rush strategy: first
UNKNOWN_PRIORITY = 40
HEROES = ("archer queen", "grand warden", "royal champion", "minion prince", "barbarian king")
DEFENSE_FLOOR, DEFENSE_CEIL = 50, 76


def _norm(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def _matches(name: str, keyword: str, cutoff: float = 0.8) -> bool:
    """Keyword appears in the OCR'd name, allowing a misread letter or two."""
    n, k = _norm(name), _norm(keyword)
    if not k:
        return False
    if k in n:
        return True
    if len(n) < len(k) - 1:
        return False
    best = max(
        (SequenceMatcher(None, n[i : i + len(k)], k).ratio() for i in range(max(1, len(n) - len(k) + 1))),
        default=0.0,
    )
    return best >= cutoff


def classify(name: str) -> str | None:
    """The PRIORITIES keyword (or 'town hall') this building name matches."""
    if _matches(name, "town hall"):
        return "town hall"
    for kw, _ in PRIORITIES:
        if _matches(name, kw):
            return kw
    return None


def priority(name: str, strategy: str = "max") -> int:
    kw = classify(name)
    if kw == "town hall":
        return TOWN_HALL_RUSH if strategy == "rush" else TOWN_HALL_MAX
    score = dict(PRIORITIES).get(kw, UNKNOWN_PRIORITY) if kw else UNKNOWN_PRIORITY
    if strategy == "rush" and DEFENSE_FLOOR <= score <= DEFENSE_CEIL:
        score -= 30
    return score


def is_hero(name: str) -> bool:
    return classify(name) in HEROES


# ---- Build menu ------------------------------------------------------------------


@dataclass
class Busy:
    name: str
    seconds_left: int | None


@dataclass
class Option:
    name: str
    cost: int | None
    seconds: int | None
    tap: tuple[int, int]
    cost_line: Line | None = None
    resource: str | None = None   # filled in from the icon colour


def _is_header(text: str) -> bool:
    t = _norm(text)
    return "suggested" in t or "upgrades" in t or "otherupg" in t


def parse_build_menu(lines: list[Line], name_max_x: int = 1470) -> tuple[list[Busy], list[Option]]:
    """Split Build-menu OCR lines into current jobs and upgrade options.

    Rows are a name on the left with a time (and, for options, a cost) stacked on
    the right. The time can sit a few pixels above the name, so each right-hand
    line goes to the last row whose name starts no more than 15px below it.
    Everything above the first section header is a current job.
    """
    lines = sorted(lines, key=lambda l: (l.y, l.x))
    first_header = next((l.y for l in lines if _is_header(l.text)), 10**9)
    names = [
        l for l in lines
        if not _is_header(l.text) and l.x < name_max_x and len(re.sub(r"[^A-Za-z]", "", l.text)) >= 3
    ]
    rows = [{"name": n.text, "tap": n.center, "y": n.y, "option": n.y > first_header} for n in names]
    for ln in lines:
        if ln in names or _is_header(ln.text):
            continue
        owners = [r for r in rows if r["y"] <= ln.y + 15]
        if not owners or ln.y - owners[-1]["y"] > 45:
            continue
        row = owners[-1]
        is_number = re.fullmatch(r"[\d\s,.]+", ln.text.strip()) is not None
        secs = parse_duration(ln.text)
        if secs is not None and not is_number and "time" not in row:
            row["time"] = secs
        elif is_number and (parse_int(ln.text) or 0) >= 100 and "cost" not in row:
            row["cost"] = parse_int(ln.text)
            row["cost_line"] = ln

    busy = [Busy(r["name"], r.get("time")) for r in rows if not r["option"]]
    options = [
        Option(r["name"], r.get("cost"), r.get("time"), r["tap"], r.get("cost_line"))
        for r in rows
        if r["option"]
    ]
    return busy, options


def classify_resource_icon(img: np.ndarray, x: int, y: int, r: int = 9) -> str | None:
    """Gold / elixir / dark from the colour of the small icon at (x, y)."""
    patch = img[max(0, y - r) : y + r, max(0, x - r) : x + r]
    if patch.size == 0:
        return None
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    h, s, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    gold = ((h >= 15) & (h <= 35) & (s > 120) & (v > 150)).mean()
    elixir = ((h >= 135) & (h <= 170) & (s > 90) & (v > 120)).mean()
    dark = ((v < 70)).mean()
    best = max((gold, "gold"), (elixir, "elixir"), (dark, "dark"))
    return best[1] if best[0] > 0.15 else None


def choose_upgrade(
    options: list[Option],
    resources: dict[str, int],
    busy: list[Busy],
    strategy: str = "max",
    max_heroes_upgrading: int = 1,
) -> Option | None:
    """Highest-priority option we can afford right now."""
    heroes_busy = sum(1 for b in busy if is_hero(b.name))
    ranked = sorted(options, key=lambda o: priority(o.name, strategy), reverse=True)
    for o in ranked:
        if o.cost is None or o.resource is None:
            continue
        if is_hero(o.name) and heroes_busy >= max_heroes_upgrading:
            continue
        if resources.get(o.resource, 0) >= o.cost:
            return o
    return None


# ---- Builder Base ----------------------------------------------------------------------
# Builder Base 2.0 guides (Clash Ninja, Blueprint CoC) agree: heroes and the army first,
# because attacks are where the Builder Base's loot comes from; then the Star Lab,
# Clock Tower (more boost time) and Gem Mine; then defenses; storages, collectors,
# traps and walls last. The Builder Hall goes once the rest of its level is done.
BB_PRIORITIES: list[tuple[str, int]] = [
    ("battle machine", 100), ("battle copter", 99),
    ("star laboratory", 96), ("builder barracks", 95), ("army camp", 94), ("reinforcement camp", 93),
    ("clock tower", 90), ("gem mine", 89), ("healing hut", 85), ("o t t o", 84), ("otto", 84),
    ("crusher", 70), ("roaster", 70), ("giant cannon", 69), ("mega tesla", 69), ("lava launcher", 68),
    ("x bow", 68), ("air bombs", 66), ("multi mortar", 65), ("firecrackers", 65), ("guard post", 64),
    ("hidden tesla", 62), ("archer tower", 60), ("double cannon", 58), ("cannon", 55),
    ("gold storage", 40), ("elixir storage", 40), ("gold mine", 35), ("elixir collector", 35),
    ("mega mine", 25), ("push trap", 25), ("spring trap", 25), ("mine", 25),
    ("builder hall", 20), ("wall", 5),
]
BB_HEROES = ("battle machine", "battle copter")


def bb_classify(name: str) -> str | None:
    for kw, _ in BB_PRIORITIES:
        if _matches(name, kw):
            return kw
    return None


def bb_priority(name: str) -> int:
    kw = bb_classify(name)
    return dict(BB_PRIORITIES).get(kw, UNKNOWN_PRIORITY) if kw else UNKNOWN_PRIORITY


def bb_choose_upgrade(options: list[Option], resources: dict[str, int], busy: list[Busy]) -> Option | None:
    """Highest-priority affordable Builder Base upgrade; one hero at a time, so the
    other one can still fight."""
    hero_busy = any(bb_classify(b.name) in BB_HEROES for b in busy)
    for o in sorted(options, key=lambda o: bb_priority(o.name), reverse=True):
        if o.cost is None or o.resource is None:
            continue
        if hero_busy and bb_classify(o.name) in BB_HEROES:
            continue
        if resources.get(o.resource, 0) >= o.cost:
            return o
    return None


# ---- laboratory ------------------------------------------------------------------------
# Lab guides agree: research the troops and spells of the army you attack with first
# (they decide how much loot you get), then everything else. `lab_focus` in config.yaml
# lists that army. Among the rest, spend the resource that is fullest, then the
# shortest research, so the lab is never idle for long.


def focus_rank(name: str, focus: list[str]) -> int:
    """Index of the first focus keyword `name` matches; len(focus) if none."""
    for i, kw in enumerate(focus):
        if _matches(name, kw):
            return i
    return len(focus)


def choose_research(
    options: list[Option], resources: dict[str, int], fill: dict[str, float], focus: list[str]
) -> Option | None:
    affordable = [o for o in options if o.cost and o.resource and resources.get(o.resource, 0) >= o.cost]
    if not affordable:
        return None
    return min(
        affordable,
        key=lambda o: (focus_rank(o.name, focus), -fill.get(o.resource, 0), o.seconds or 10**9),
    )


# ---- hero equipment (Blacksmith) ------------------------------------------------------
# Equipment upgrades are instant and paid in ore. Guides: put ore into the equipment
# you actually use, epics first (they scale best, and only they take starry ore);
# commons are cheap, so top them up with spare shiny ore. Only equipped items are
# upgraded. `equipment_focus` in config.yaml puts favourites first.
EPIC_EQUIPMENT = (
    "giant gauntlet", "spiky ball", "snake bracelet", "frozen arrow", "magic mirror",
    "action figure", "fireball", "lavaloon puppet", "heroic torch", "electro boots",
    "rocket spear", "dark crown", "meteor staff",
)
ORES = ("shiny", "glowy", "starry")


@dataclass
class Equipment:
    name: str
    tap: tuple[int, int]
    costs: dict[str, int]   # ore -> amount for the next level
    epic: bool = False


def classify_ore_icon(img: np.ndarray, x: int, y: int, r: int = 6) -> str | None:
    """Shiny (blue), glowy (purple) or starry (orange) from the icon at (x, y)."""
    patch = img[max(0, y - r) : y + r, max(0, x - r) : x + r]
    if patch.size == 0:
        return None
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    h, s = hsv[:, 0], hsv[:, 1]
    sat = s > 100
    votes = {
        "shiny": (sat & (h >= 88) & (h <= 112)).mean(),
        "glowy": (sat & (h >= 130) & (h <= 160)).mean(),
        "starry": (sat & (h >= 5) & (h <= 30)).mean(),
    }
    best = max(votes, key=votes.get)
    return best if votes[best] > 0.2 else None


def parse_equipment(lines: list[Line], img: np.ndarray | None = None, name_max_x: int = 1470) -> list[Equipment]:
    """Equipped items from the Blacksmith tab. Each row: name, 'Equipped', then one to
    three ore costs stacked on the right (the stack can start a little above the name)."""
    lines = sorted(lines, key=lambda l: (l.y, l.x))
    stop = next((l.y for l in lines if "unequipped" in _norm(l.text)), 10**9)
    names = [
        l for l in lines
        if l.x < name_max_x and l.y < stop and len(re.sub(r"[^A-Za-z]", "", l.text)) >= 3
        and "equipped" not in _norm(l.text)
    ]
    items = [Equipment(n.text, n.center, {}, any(_matches(n.text, e) for e in EPIC_EQUIPMENT)) for n in names]
    for ln in lines:
        if ln.x < name_max_x or ln.y >= stop or not re.search(r"\d", ln.text):
            continue
        owner = [i for i, n in enumerate(names) if n.y <= ln.y + 15]
        if not owner or ln.y - names[owner[-1]].y > 50:
            continue
        item = items[owner[-1]]
        ore = classify_ore_icon(img, min(img.shape[1] - 7, ln.x + ln.w + 14), ln.center[1]) if img is not None else None
        ore = ore or ORES[min(len(item.costs), 2)]
        amount = parse_int(ln.text)
        if amount and ore not in item.costs:
            item.costs[ore] = amount
    return [i for i in items if i.costs]


def choose_equipment(items: list[Equipment], ore: dict[str, int], focus: list[str]) -> Equipment | None:
    affordable = [i for i in items if all(ore.get(k, 0) >= v for k, v in i.costs.items())]
    if not affordable:
        return None
    return min(affordable, key=lambda i: (focus_rank(i.name, focus), not i.epic, i.costs.get("shiny", 0)))


# ---- attacking -----------------------------------------------------------------------


def storage_room(fill: dict[str, float], full_at: float = 0.95) -> dict[str, bool]:
    return {k: v < full_at for k, v in fill.items()}


def loot_value(loot: dict[str, int], fill: dict[str, float], full_at: float = 0.95, dark_weight: int = 60) -> int:
    """Loot that would actually fit, with dark elixir weighted up to gold/elixir terms."""
    room = storage_room(fill, full_at)
    total = 0
    for res, amount in loot.items():
        if room.get(res, True):
            total += amount * (dark_weight if res == "dark" else 1)
    return total


def should_attack(army_ready: bool, fill: dict[str, float], full_at: float = 0.95) -> tuple[bool, str]:
    if not army_ready:
        return False, "army not ready"
    room = storage_room(fill, full_at)
    if not any(room.values()):
        return False, "all storages full: spend resources before farming"
    return True, "army ready and storage has room for " + ", ".join(k for k, v in room.items() if v)


def loot_threshold(base: int, star_bonus_ready: bool, star_bonus_factor: float = 0.6) -> int:
    """Accept smaller bases while the daily star bonus is up, to collect it sooner."""
    return int(base * star_bonus_factor) if star_bonus_ready else base
