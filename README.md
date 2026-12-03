# ClashBot

A Clash of Clans automation experiment. It uses computer vision to read the screen of an Android emulator and a state machine to collect resources, plan upgrades, train troops and farm.

> Running bots breaks Supercell's Terms of Service and can get the account banned. Use an alt account.

## How it works

```
Emulator ──screenshots (ADB)──► Perception ──► Game state ──► Decision engine ──taps (ADB)──► Emulator
                                (templates,                    (state machine,
                                 digit OCR,                     upgrade planner,
                                 optional YOLO)                 loot threshold)
```

| Module | Role |
|---|---|
| `clashbot/adb.py` | Screenshots, taps and swipes over ADB |
| `clashbot/vision.py` | Template matching for UI buttons; optional YOLO building detector |
| `clashbot/ocr.py` | Reads numbers (resources, loot, builders) with digit templates |
| `clashbot/planner.py` | Greedy upgrade scheduler over `data/upgrades.csv` |
| `clashbot/bot.py` | Main loop: HOME → COLLECT → UPGRADE → TRAIN → SEARCH → ATTACK, with RECOVER on errors |

## Setup

1. Install an emulator (BlueStacks or LDPlayer), enable ADB in its settings, install Clash of Clans.
2. Install [platform-tools](https://developer.android.com/tools/releases/platform-tools) so `adb` is on PATH.
3. Install the Python dependencies:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Set `adb_serial` in `config.yaml`, then take a screenshot:
   ```
   python -m clashbot --screenshot shot.png
   ```
5. Crop UI templates and digits from that screenshot into `templates/` (see `templates/README.md`) and fill in `regions` in `config.yaml`.
6. Fill `data/upgrades.csv` with real costs and times for your town hall level.
7. Run one cycle: `python -m clashbot --cycles 1`

## Roadmap

- [x] ADB control, template matching, digit reader, upgrade planner, state machine skeleton
- [ ] Locate buildings and do the upgrade taps (YOLO or a saved base layout)
- [ ] Label screenshots and train a YOLO model for collectors, storages and defenses
- [ ] Smarter troop deployment around detected collectors
- [ ] Imitation learning from recorded manual attacks

## Tests

```
pytest
```
