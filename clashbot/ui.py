"""Screen coordinates for a 1600x900 landscape emulator screen.

Measured from MuMuPlayer screenshots of the current game UI. Boxes are
(x, y, w, h); points are (x, y). If you run the emulator at another
resolution, these all need re-measuring.
"""

# ---- taps --------------------------------------------------------------------
BATTLE_BUTTON = (105, 800)        # home: "Battle"
BUILD_BUTTON = (1493, 800)        # home: "Build" (hammer)
FIND_MATCH = (245, 665)           # battle menu: "Find a Match"
ARMY_ATTACK = (1413, 800)         # my-army screen: "Attack!"
ARMY_CLOSE = (1545, 80)           # my-army screen: red X
NEXT = (1455, 640)                # scouting: "Next"
END_BATTLE = (115, 668)           # scouting/battle: "End Battle"
BUILD_MENU_CLOSE = (1572, 28)     # build menu: red X
UPGRADE_CLOSE = (1413, 70)        # upgrade popup: red X
UPGRADE_CONFIRM = (1120, 785)     # upgrade popup: "Confirm <cost>". The button left of it
                                  # ("Confirm Hammer of ...") spends a magic item: never tap it.
EQUIP_CONFIRM = (1250, 785)       # equipment upgrade popup: "Confirm <ore>"

# Tabs along the bottom of the Build menu.
BUILD_TABS = {"builders": (1222, 850), "lab": (1330, 850), "smith": (1438, 850)}

# ---- text boxes ----------------------------------------------------------------
GOLD = (1365, 28, 170, 40)
ELIXIR = (1365, 90, 170, 40)
DARK = (1390, 152, 140, 40)
BUILDERS = (1418, 674, 72, 40)    # "0/5" above the Build button

# Ore counts, shown where gold/elixir/dark are while the Blacksmith tab is open.
ORE = {"shiny": (965, 28, 125, 40), "glowy": (965, 90, 125, 40), "starry": (965, 152, 125, 40)}

ARMY_COUNT = (718, 193, 120, 34)  # "265/265"
SPELL_COUNT = (735, 418, 60, 30)  # "11/11"

LOOT_GOLD = (80, 112, 135, 36)
LOOT_ELIXIR = (80, 163, 135, 36)
LOOT_DARK = (80, 213, 105, 36)

STAR_BONUS_NEXT = (296, 850, 200, 34)   # battle menu: "Next in: 12h 3m"
BUILD_PANEL = (1170, 60, 430, 740)      # build menu list
UPGRADE_TITLE = (400, 40, 800, 50)      # "Upgrade Barbarian King to Level 42?"
UPGRADE_COST = (1035, 775, 170, 45)     # cost on the Confirm button
POPUP_BUTTON_ROW = (560, 730, 900, 110) # bottom row of any upgrade popup, where Confirm shows the cost
DAMAGE = (1500, 655, 85, 40)            # battle: "Overall Damage" percent

# Labels used to tell which screen is showing.
HOME_BUILD_LABEL = (1450, 838, 95, 38)
BATTLE_MENU_LABEL = (125, 625, 240, 40)
ARMY_HEADER = (250, 72, 145, 38)
NEXT_LABEL = (1435, 598, 115, 42)
BATTLE_TIMER_LABEL = (700, 18, 200, 28)
BUILD_PANEL_HEADER = (1280, 14, 220, 32)
RESULTS_AREA = (400, 560, 800, 340)     # where "Return Home" appears after a battle
DIALOG_TITLE = (410, 360, 520, 42)      # Android dialog title, e.g. "Anyone there?"
EXIT_TEXT = (560, 380, 480, 50)         # "Do you want to quit the game?" (Android Back on home)
EXIT_CANCEL = (622, 578)                # its Cancel button. Never tap Okay: that quits the game.
DIALOG_AREA = (380, 330, 840, 250)      # the whole dialog, to find "RELOAD GAME"

# ---- storage bars (fill read from colour) ------------------------------------
BAR_ROWS = {"gold": 46, "elixir": 108, "dark": 170}
# The dark elixir bar is shorter than the other two.
BAR_X = {"gold": (1250, 1540), "elixir": (1250, 1540), "dark": (1340, 1540)}

# ---- troop bar during scouting / battle ----------------------------------------
TROOP_BAND_Y = (760, 870)   # rows used to find the cards
CARD_TAP_Y = 815
CARD_LABEL_Y = (746, 776)   # "x13" count in the card's top-right corner

# ---- enemy map when fully zoomed out ------------------------------------------
# Corners of the deploy diamond (just outside the red boundary).
MAP_LEFT = (183, 410)
MAP_TOP = (790, 72)
MAP_CENTER = (790, 410)

# Where the middle of the base's walls should sit when fully zoomed out, so that
# zooming in 3x leaves the base centred (walls' middle at about (813, 424)).
VILLAGE_CENTER_OUT = (804, 441)
VILLAGE_CENTER = (813, 424)        # and after zooming in

# Home screen areas covered by UI, where collect-bubble matches are ignored.
HOME_UI_MASKS = [
    (1240, 0, 360, 330),   # resource bars
    (0, 0, 330, 320),      # profile and league
    (0, 380, 200, 520),    # left buttons
    (0, 720, 640, 180),    # battle button and bottom-left bar
    (1150, 640, 450, 260), # builders and build button
]

# ---- Builder Base ---------------------------------------------------------------
# Its home screen shares the home village's layout (Battle, Build, resource bars),
# with two resources instead of three.
BB_GEM_PLUS = (1332, 166)          # green "+" of the gem bar: only here in the Builder Base
# The boats are found by template (templates/travel/), since the camera may be panned.
BB_BUILD_TABS = {"builders": (1277, 850), "lab": (1493, 850)}
BB_ATTACK_TITLE = (640, 140, 360, 60)      # "Start Attack" popup title
BB_FIND_NOW = (1188, 590)
BB_ATTACK_CLOSE = (1360, 165)              # its red X
BB_SEARCH_CANCEL = (800, 785)              # "Searching for opponents..." Cancel
BB_STAR_BONUS = (500, 828, 600, 40)        # "Star Bonus available in: 8h 32m"
BB_END_BATTLE = (115, 625)                 # "Surrender" / "End Battle"
BB_REWARDS = (880, 520, 280, 130)          # results: gold reward, then trophies
BB_CLOCK_BUTTONS = (440, 560, 720, 240)    # Clock Tower selected: Info / Upgrade / Free Boost / Boost
BB_FREE_BOOST_TITLE = (560, 190, 480, 60)  # the "Free Boost!" dialog
BB_FREE_BOOST_CONFIRM = (804, 605)
# Deploy lines along the top-left edge of each stage's base, in the default battle zoom.
# Battles are played fully zoomed out. The drop point is found from the red line
# around each base (see builder_base.drop_point): walk out from the field's middle
# toward a side, step past the line. Sides in the order tried; right first, which
# is where this account's player attacks from.
# The "Boost Army" / "Boost Heroes" buttons (y 600-655, x 225-745) spend potions:
# drop points never land there.
BB_FIELD_CENTER = (800, 410)
BB_SIDES = [(1.0, 0.05), (-1.0, 0.05), (0.15, -1.0)]
# Stage two (night) draws no red line; these are open ground on that smaller field.
BB_FALLBACK_DROP = {1: [(1250, 430), (330, 430), (800, 110)], 2: [(1420, 420), (180, 420), (800, 80)]}
BB_DAMAGE = (690, 355, 220, 80)            # results: "Total damage: 58%"

# ---- Clan War --------------------------------------------------------------------
# Home screen: the crossed-swords war button on the left (shows the war's timer),
# and the account's name beside the level badge.
WAR_BUTTON = (85, 580)
PROFILE_NAME = (150, 68, 200, 38)
# War map. Our clan's bases are on the left of the road, the enemy's on the right,
# each with a "15. name" label above it; the map scrolls down the lineup.
WAR_RETURN_LABEL = (30, 805, 145, 45)     # "Return Home" (top word), bottom-left
WAR_RETURN_HOME = (100, 830)
WAR_TIME = (735, 125, 140, 36)            # "19h 50m"
WAR_PHASE = (700, 160, 200, 32)           # "Battle Day" / "Preparation Day"
WAR_ATTACKS_LEFT = (783, 236, 36, 32)     # the digit under "Attacks remaining" (right of the sword)
WAR_MAP_AREA = (0, 260, 1600, 480)        # between the header and the CWL day buttons
# Popup after tapping an enemy base. Its arrows step through the enemy lineup in order.
WAR_POPUP_TITLE = (560, 555, 480, 45)     # "1. Tritzer" in red
WAR_POPUP_PREV = (405, 715)
WAR_POPUP_NEXT = (1195, 715)
WAR_POPUP_STARS = [(520, 740), (578, 740), (637, 740)]   # clan best attack (gold = earned)
WAR_POPUP_BEST = (460, 675, 250, 35)      # "1. blacksun   90%"
WAR_POPUP_BUTTONS = (820, 645, 300, 75)   # "Attack!" (moves with the popup's layout)

# ---- Clan Capital ------------------------------------------------------------------
# Home village, fully zoomed out: the airship to the Capital and the Forge beside it
# (found by template, templates/capital/). The airship is dragged to AIRSHIP_SPOT first.
AIRSHIP_SPOT = (700, 420)
FORGE_FROM_AIRSHIP = (110, 65)
FORGE_TITLE = (640, 100, 320, 50)
FORGE_SLOTS = (140, 230, 1340, 390)       # slot cards: timers, "Craft", "Collect"
FORGE_CLOSE = (1450, 125)
# Buttons under a selected building ("Info", "Upgrade", the Loot Cart's "Collect").
SELECTED_BUTTONS = (300, 700, 1000, 160)
# The Loot Cart is found by its "Collect" label (templates/capital/loot_cart.png);
# the cart itself sits just below the label.
LOOT_CART_BELOW_LABEL = 38
# Capital overview (district map) and district views.
CAPITAL_TITLE = (690, 35, 260, 50)        # "Clan Capital"
CAPITAL_GOLD = (1380, 32, 130, 38)
CAPITAL_DISTRICTS = (250, 260, 1150, 560) # district names on the overview
CAPITAL_START_RAID = (1495, 805)
RAID_DIALOG = (430, 310, 740, 380)        # "Raid Weekend ... Ask a Leader ... ends in: 2d 2h"
RAID_DIALOG_CLOSE = (1212, 355)
CAPITAL_MAP_LABEL = (55, 812, 120, 45)    # "Map" (in a district; back to the overview)
CAPITAL_MAP_BUTTON = (100, 800)           # also where "Return Home" sits on the overview
DISTRICT_AREA = (150, 90, 1300, 690)      # where upgrade progress bars can be
BAR_TO_BUILDING = (35, 25)                # from a bar's top-left (its icon) to the building under it
CONTRIBUTE_PROGRESS = (330, 780, 710, 40) # "19 418 / 24000" in the upgrade popup
CONTRIBUTE_BUTTON = (1070, 750, 250, 100) # "Contribute <all your Capital Gold>"
CAPITAL_POPUP_CLOSE = (1313, 50)

# ---- Clan chat: Clan Castle requests -----------------------------------------------
CHAT_OPEN = (85, 450)                     # the chat button on the home screen
CHAT_CLOSE = (655, 405)                   # the orange "<" tab on the open chat panel
CHAT_INPUT = (20, 825, 280, 55)           # "Clan Message..." (the chat panel is open)
CHAT_REQUEST = (548, 852)                 # castle button: "+" when ready (templates/clan/)
CHAT_REQUEST_TIMER = (535, 838, 70, 40)   # "10m" on the castle button while on cooldown
REQUEST_TITLE = (500, 70, 600, 55)        # "Request Reinforcements"
REQUEST_BUTTONS = (480, 560, 650, 130)    # "Cancel", "Send"
REQUEST_CANCEL = (620, 622)
GEM_OFFER_TITLE = (560, 235, 480, 80)     # "Request Now!" (skip the cooldown for gems: never)
GEM_OFFER_CLOSE = (1126, 272)

# ---- Profile: achievements -----------------------------------------------------------
PROFILE_OPEN = (85, 95)
PROFILE_TABS = {"home village": (390, 160), "builder base": (800, 160), "clan capital": (1210, 160)}
PROFILE_TAB_LABELS = (180, 125, 1240, 70)
PROFILE_LIST = (180, 205, 1250, 650)      # achievement rows ("Claim Reward" when one is done)
PROFILE_CLOSE = (1398, 72)

# ---- Magic Items (the briefcase on the home screen) ------------------------------------
ITEMS_OPEN = (1330, 835)
ITEMS_TITLE = (470, 90, 220, 50)          # "Magic Items" tab
ITEMS_GRID = (90, 250, 1440, 530)         # item counts: "7/5" (over the cap = spare)
ITEM_ABOVE_COUNT = 45                     # from a count's top edge up to the item to tap
ITEMS_CLOSE = (1512, 112)
ITEM_TITLE = (500, 70, 600, 60)           # the item popup: "Research Potion"
ITEM_BUTTONS = (340, 670, 920, 130)       # "Sell" (never) and "Use"
ITEM_CLOSE = (1237, 105)
ITEM_CONFIRM_TITLE = (420, 235, 660, 65)  # "Speed Up Research?" after Use
ITEM_CONFIRM_BUTTON = (655, 505, 280, 120)  # blue: "1" + the potion (spends one potion)
ITEM_CONFIRM_LABEL = (690, 510, 180, 110) # the "1" on that button
ITEM_CONFIRM_CLOSE = (1126, 272)
