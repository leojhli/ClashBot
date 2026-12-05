# ClashBot

A Clash of Clans automation experiment. It reads an Android emulator's screen with OCR and template matching, then upgrades your base and farms resources on a schedule.

> Running bots breaks Supercell's Terms of Service and can get the account banned.

## What it does each cycle

1. **Home:** reconnects if the game timed out, zooms to a fixed scale, and collects resource bubbles and the Loot Cart. It skips any resource whose storage is full.
2. **Reads status:** gold, elixir and dark elixir, how full each storage is, and free builders.
3. **Upgrades:** opens the in-game Build menu, reads every option (name, cost, resource, time) and starts the best affordable one for each free builder.
4. **Laboratory:** when the lab is idle, opens the lab tab of the Build menu and starts the best affordable research: the troops and spells in `lab_focus` first, then whatever spends the fullest resource.
5. **Hero equipment:** every few hours, opens the Blacksmith tab, reads your ore and spends it on equipped items: `equipment_focus` first, then other epics, then the cheapest commons. These upgrades are instant.
6. **Builder Base** (every few hours, or when a BB builder or the Star Lab frees up): takes the boat over, collects gold, elixir and the gem mine, starts the Clock Tower's free boost (never the paid potion), upgrades and researches, then attacks while battles pay loot. Battles are two-stage. The Battle Machine goes in first just outside the base's red line, then the troops bunch up behind it. Then it takes the boat back.
7. **Clan Capital** (every 12 hours): finds the airship and the Forge next to it, and collects finished Capital Gold. It never uses the Craft slots, which tie up a builder for days. Then it flies to the Capital and checks Raid Weekend. Only a leader, co-leader or elder can sign the clan up, and raid attacks themselves aren't automated yet. It contributes Capital Gold to upgrades already in progress in the districts, found by their yellow progress bars. It never starts a new upgrade, since clans usually pick those together.
8. **Achievements** (every 12 hours): opens your profile and walks the achievement lists of the home village, Builder Base and Clan Capital, claiming any finished reward (gems and XP).
9. **Spare magic items** (`magic_items: spare`, every 6 hours): uses only items held over their cap (7/5 means 2 spare), and only where they help. That means a Research Potion while the lab is busy, a Builder Potion while every builder is busy, and Power and Hero Potions just before an attack. Books, hammers, runes, other potions and anything at or under its cap are never used.
10. **Clan War** (opt-in, `clan_war: true`): reads the war screen: the phase, time left and your attacks remaining. On battle day with an attack left, the war attack comes before farming. The bot finds your position in the lineup and steps through the enemy bases, reading how many stars your clan already has on each. It then attacks the base with the fewest stars taken at or below your position, mirror first, or the nearest one above if those are all three-starred. Works for regular wars and Clan War League. It never starts a war, signs up for the league or touches the lineup.
11. **Army and star bonus:** opens Battle → Find a Match and reads the army count and the star bonus timer.
12. **Farms:** attacks only if the army is full and some storage has room. Each base is scored only on loot that would fit, and the bot keeps pressing Next until one is worth it.
13. **Clan Castle request:** opens clan chat and sends a troop request whenever it's off cooldown. It sends the troops, spells and message saved in your in-game request. On cooldown the button offers a gem skip ("Request Now!"); the bot never taps it then, and closes that offer if it ever appears.
14. **Sleeps** until the next builder or the lab frees up, the star bonus resets, a war phase ends, the troop request is off cooldown, or the next army check (default 15 min), whichever comes first.

## Upgrade strategy

Priorities come from late-2026 community guides ([TrophyCoach upgrade priority](https://trophycoach.com/clash-of-clans/guides/upgrade-priority-guide), [Blueprint CoC TH13 guide](https://blueprintcoc.com/blogs/town-hall-13/best-th13-upgrade-guide)):

1. Heroes (Archer Queen, Grand Warden, Royal Champion, Minion Prince, Barbarian King) and the Hero Hall
2. Laboratory, Blacksmith, Pet House
3. Offense buildings: Army Camps, Clan Castle, Barracks, Spell Factory, Workshop
4. Key defenses: Scattershot, Eagle Artillery, Inferno Towers, X-Bows, Air Defenses, then the rest
5. Storages, then collectors and traps
6. Walls last, as filler

Rules from the same guides:
- Keep every builder busy. If the top upgrade is unaffordable, start the next best one.
- Upgrade only one hero at a time, so you can still attack.
- Max the base before upgrading the Town Hall (`strategy: max`).

`strategy: rush` puts the Town Hall first and pushes defenses down. The table is in `clashbot/strategy.py`.

## Setup

1. Run an emulator at **1600x900** landscape with ADB enabled. MuMuPlayer, BlueStacks 5 and LDPlayer 9 all work.
2. Install the dependencies:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Set `adb_serial` and `adb_path` in `config.yaml`, then check the connection:
   ```
   python -m clashbot --screenshot shot.png
   ```
4. Do a dry run. It reads everything and logs its decisions, but never confirms an upgrade or attacks:
   ```
   python -m clashbot --dry-run --cycles 1
   ```
5. Run it: `python -m clashbot` (or `--cycles N`).

The emulator window can sit behind other windows. ADB talks to the emulator directly, not to your screen or mouse.

## Files

| Path | Role |
|---|---|
| `clashbot/bot.py` | The cycle, the upgrade and attack flows, and the scheduler |
| `clashbot/strategy.py` | Upgrade priorities, Build-menu parsing, attack and loot rules |
| `clashbot/screens.py` | Identifies which screen is showing (home, menus, battle, disconnect, exit dialog) |
| `clashbot/ocr.py` | RapidOCR wrapper; storage-bar fill |
| `clashbot/attack.py` | Troop bar cards and deploy points |
| `clashbot/builder_base.py` | Builder Base: travel, collect, Clock Tower boost, upgrades, Star Lab, two-stage battles |
| `clashbot/capital.py` | Clan Capital: Forge, Raid Weekend status, Capital Gold contributions; the Loot Cart |
| `clashbot/clan_castle.py` | Clan Castle troop requests from clan chat |
| `clashbot/items.py` | Uses spare magic items (over their cap) where they help |
| `clashbot/rewards.py` | Claims finished achievement rewards from the profile |
| `clashbot/war.py` | Clan War and Clan War League: war status, lineup position, target choice, war attacks |
| `clashbot/ui.py` | Screen coordinates for 1600x900 |
| `clashbot/adb.py` | Screenshots, taps, pinch-zoom over ADB |
| `templates/collect/`, `templates/bb/` | Collect-bubble icons (home village, Builder Base) |
| `templates/travel/` | The two boats |
| `templates/clan/` | The clan chat's request button when it's ready (no cooldown) |
| `templates/capital/` | The airship to the Clan Capital, and the Loot Cart's "Collect" label |
| `debug/` | Screenshots the bot saves when something goes wrong, plus each attack's deploy and results |

## Tests

```
pytest
```
The tests run against real screenshots in `tests/fixtures/`.
