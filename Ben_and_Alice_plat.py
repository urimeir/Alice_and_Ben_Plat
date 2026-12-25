"""
Platformer for Python Arcade 3.x - Dual-Hero Tag-Team: Ben (Archer) & Alice (Swordfighter)!
Install:  pip install arcade
Run:      python platformer_ben_v31.py

Difficulty: choose Easy / Normal / Hard on the splash screen (or set DIFFICULTY below).

Controls:
  Left/Right or A/D   Move the active hero
  Space/Up/W          Jump
  Up/Down or W/S      Climb ladders
  F or X              Attack (Ben shoots an arrow, Alice slashes her sword)
  TAB or Q            Switch active hero (Ben <-> Alice)
  E                   Call partner to your side (when grounded, no locked gate/door between)
  F5                  Save game (atomic JSON file next to this script)
  P or ESC            Pause menu (Resume / Save / Restart Checkpoint / Main Menu)
  R                   Retry from the last checkpoint

HOW THE TAG-TEAM CHALLENGES WORK:
  T  Archery Target   ONLY Ben's arrow can hit it! Hitting a target opens the linked Gate (G) (closest unopened to its right, else nearest).
  G  Locked Gate      Blocks the path until Ben shoots the Archery Target (T) that unlocks it.
  D  Cracked Door     Heavy basalt door — ONLY Alice's sword slash can shatter it! (Arrows bounce off.)

HOW TO ADD A LEVEL: add another list of strings to LEVELS below.
  #  ground / wall block      o  snowflake  E  slime (patrols)
  B  basalt brute (tough: several hits, charges at you)
  Z  frost bat (flies back and forth in the air, bobbing up and down!)
  C  checkpoint flag (touch it and you restart from here after a death)
  H  ladder (climb with W/S or Up/Down)
  ^  spike hazard (instant death on contact)
  =  crumbling frost platform (shakes when stood on, disappears, then reforms)
  I  icy slippery ground (low friction, you slide and keep momentum!)
  M  moving platform (travels horizontally back and forth)
  V  moving platform (travels vertically up and down)
  T  archery target (shoot with Ben's arrow to open Gate 'G')
  G  locked gate (opens when target 'T' is hit)
  D  cracked basalt door (shatter with Alice's sword!)
  P  starting area (both Ben and Alice spawn here)
  F  goal flag (reach it with either hero to clear the level)
  (space = empty air)

All art ships with Arcade (Kenney.nl, CC0), so there is nothing extra to download.
"""
import json
import math
import os
import random
from datetime import datetime
from pathlib import Path

import arcade

ASSET_DIR = Path(__file__).resolve().parent


def resolve_asset(*names):
    """Return the first existing file in ASSET_DIR (supports uploaded fallback names)."""
    for name in names:
        candidate = ASSET_DIR / name
        if candidate.exists():
            return str(candidate)
    return str(ASSET_DIR / names[0])


# --- Save system (atomic versioned JSON next to this script) ---
SAVE_VERSION = 2
SAVE_PATH = ASSET_DIR / "ben_alice_save_v31.json"

# --- Splash / pause UI palette (tuned to the (4, 6, 18) basalt theme) ---
UI_CARD = (12, 22, 46, 215)
UI_CARD_HOVER = (22, 40, 74, 235)
UI_CARD_ACTIVE = (28, 62, 108, 245)
UI_CYAN = (104, 214, 255)
UI_GOLD = (255, 222, 108)
UI_AMBER = (255, 185, 115)
UI_MUTED = (158, 188, 218)


def write_save_file(payload):
    """Atomically write save JSON so a crash mid-save cannot corrupt it."""
    tmp_path = SAVE_PATH.with_suffix(".tmp")
    try:
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, SAVE_PATH)
        return True
    except OSError:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        return False


def _clean_checkpoint(cp):
    """Validate checkpoint dict before restoring."""
    if not isinstance(cp, dict):
        return None
    try:
        return {
            "x": float(cp["x"]),
            "bottom": float(cp["bottom"]),
            "score": max(0, int(cp["score"])),
            "ammo": max(0, int(cp["ammo"])),
        }
    except (KeyError, ValueError, TypeError):
        return None


def _clean_coord_pairs(val):
    if not isinstance(val, list):
        return []
    out = []
    for item in val:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            try:
                out.append([round(float(item[0]), 1), round(float(item[1]), 1)])
            except (ValueError, TypeError):
                continue
    return out


def _clean_float_list(val):
    if not isinstance(val, list):
        return []
    out = []
    for item in val:
        try:
            out.append(round(float(item), 1))
        except (ValueError, TypeError):
            continue
    return out


def read_save_file(valid_difficulties, num_levels):
    """Load and validate ben_alice_save_v31.json; return None if missing or invalid."""
    if not SAVE_PATH.exists():
        return None
    try:
        data = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        if data.get("version") != SAVE_VERSION:
            return None
        if data.get("difficulty") not in valid_difficulties:
            return None
        lvl = int(data.get("level_index", -1))
        if not (0 <= lvl < num_levels):
            return None
        lives = int(data.get("lives", 0))
        if lives < 1:
            return None
        score = max(0, int(data.get("score", 0)))
        level_start_score = max(0, int(data.get("level_start_score", score)))
        ammo = max(0, int(data.get("ammo", 0)))
        active_index = int(data.get("active_index", 0))
        if active_index not in (0, 1):
            active_index = 0
        return {
            "version": SAVE_VERSION,
            "saved_at": str(data.get("saved_at", "")),
            "difficulty": data["difficulty"],
            "level_index": lvl,
            "score": score,
            "level_start_score": level_start_score,
            "lives": lives,
            "ammo": ammo,
            "active_index": active_index,
            "checkpoint": _clean_checkpoint(data.get("checkpoint")),
            "opened_gate_xs": _clean_float_list(data.get("opened_gate_xs", [])),
            "broken_doors": _clean_coord_pairs(data.get("broken_doors", [])),
            "cleared_targets": _clean_coord_pairs(data.get("cleared_targets", [])),
        }
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return None


def delete_save_file():
    try:
        SAVE_PATH.unlink(missing_ok=True)
    except OSError:
        pass


def _in_rect(mx, my, rect):
    left, bottom, width, height = rect
    return left <= mx <= left + width and bottom <= my <= bottom + height

# --- Window / game settings ---
SCREEN_WIDTH = 1000
SCREEN_HEIGHT = 650
SCREEN_TITLE = "Ben & Alice - Tag-Team Platformer"

PLAYER_SPEED = 5
JUMP_SPEED = 17.5
GRAVITY = 0.8
MAX_FALL_SPEED = 18
CAMERA_LERP = 0.12

# --- Ice & triangular slide physics ---
ICE_ACCEL = 0.25         # how quickly you speed up on flat ice (lower = more slippery)
ICE_FRICTION = 0.96      # how slowly you glide to a stop on flat ice (closer to 1 = longer slide)
ICE_COLOR = (175, 232, 255, 255)   # cool crystalline blue tint for ice blocks
SLIDE_ACCEL = 0.45       # downhill gravity pull on triangular ice slides
SLIDE_BOOST = 0.25       # extra acceleration when holding downhill
SLIDE_BRAKE = 0.30       # gentle braking when holding uphill
SLIDE_MAX_SPEED = 10.0   # top sliding speed down a slope
SLOPE_RIGHT_2T = resolve_asset("ice_slope_right.png", "ice_slope_right_4.png")
SLOPE_LEFT_2T = resolve_asset("ice_slope_left.png", "ice_slope_left_4.png")
SLOPE_RIGHT_1T = resolve_asset("ice_slope_right_1t.png", "ice_slope_right_1t_4.png")
SLOPE_LEFT_1T = resolve_asset("ice_slope_left_1t.png", "ice_slope_left_1t_4.png")

# --- Difficulty settings (chosen on the splash screen at startup) --------------
DIFFICULTY_ORDER = ["easy", "normal", "hard"]
DIFFICULTY_TABLE = {
    #          lives  enemy speed  arrows per level  seconds between arrows  brute hit points  extra lives/level
    "easy":   dict(lives=5, enemy_speed=2.0, ammo=18, cooldown=0.30, brute_hp=3, extra_lives=2, label="Easy",
                   desc="5 lives  |  18 arrows  |  slower foes  |  3-HP brutes  |  2 yellow cake"),
    "normal": dict(lives=3, enemy_speed=3.0, ammo=10, cooldown=0.45, brute_hp=4, extra_lives=1, label="Normal",
                   desc="3 lives  |  10 arrows  |  classic pace |  4-HP brutes  |  1 yellow cake"),
    "hard":   dict(lives=2, enemy_speed=3.6, ammo=6,  cooldown=0.60, brute_hp=5, extra_lives=1, label="Hard",
                   desc="2 lives  |   6 arrows  |  faster foes  |  5-HP brutes  |  1 yellow cake"),
}
DIFFICULTY = "normal"
SETTINGS = DIFFICULTY_TABLE[DIFFICULTY]
LIVES = SETTINGS["lives"]
ENEMY_SPEED = SETTINGS["enemy_speed"]
AMMO_PER_LEVEL = SETTINGS["ammo"]      # arrows Ben starts each level with
ARROWS_PER_SNOWFLAKE = 1               # every snowflake collected gives Ben this many arrows
ARROW_REGEN_TIME = 2.5                 # seconds to auto-refill 1 arrow when quiver hits 0
# -------------------------------------------------------------------------------

# --- Jump feel ---
COYOTE_TIME = 0.10       # seconds you can still jump after walking off a ledge
JUMP_BUFFER_TIME = 0.12  # seconds a jump press is remembered before landing
JUMP_CUT_SPEED = 6       # releasing jump early caps upward speed to this

# --- Basalt brute (the tough monster) ---
BRUTE_HP = SETTINGS["brute_hp"]
BRUTE_SPEED = 1.3
BRUTE_CHARGE_SPEED = 3.4
BRUTE_SIGHT = 300
BRUTE_SCALE = 0.55
BRUTE_SCORE = 150

# --- Frost bat (flying critter) ---
BAT_1 = ":resources:images/enemies/bee.png"
BAT_2 = ":resources:images/enemies/bee.png"
BAT_SPEED = 2.4
BAT_RANGE = 48 * 3.5     # horizontal patrol distance from spawn
BAT_BOB_AMP = 18.0       # vertical sine-wave bobbing height
BAT_BOB_SPEED = 3.2      # vertical bobbing speed
BAT_SCORE = 80

# --- Shooting (Ben) ---
SHOOT_COOLDOWN = SETTINGS["cooldown"]
SHOOT_BUFFER_TIME = 0.12
SHOOT_POSE_TIME = 0.22
ARROW_SPEED = 14
ARROW_RANGE = 1000
ARROW_SCALE = 1.25
ARROW_SCORE = 40

# --- Sword (Alice) ---
SWORD_COOLDOWN = 0.38
SWORD_TIME = 0.30
SWORD_ACTIVE = (0.07, 0.22)
SWORD_REACH = 62
SWORD_DAMAGE = 2
SWORD_STUN = 0.25

# --- Animation ---
WALK_FRAME_TIME = 0.06
ENEMY_FRAME_TIME = 0.25
FLAG_FRAME_TIME = 0.30
BANNER_TIME = 2.0

# --- Night sky (per-level cold basalt atmosphere) ---
TEXT_COLOR = (226, 240, 255)
SKY_FILE = resolve_asset("night_sky.png")
SKY_W, SKY_H = 1200, 800
SKY_PARALLAX = 0.03

# Each level shifts the night_sky.png mood while staying in the cold basalt theme.
# To use a completely different image for any level, set "file": str(Path(__file__).parent / "your_bg.png")
LEVEL_SKIES = [
    dict(file=SKY_FILE, tint=(185, 225, 255, 255), bg=(6, 14, 34),   stars=(235, 245, 255),
         motif="frostfield",  horizon=(24, 52, 88),   accent=(165, 220, 255), moon=(225, 242, 255)),  # 1: Pale-blue moonlit ridge & gentle snow
    dict(file=SKY_FILE, tint=(95, 195, 210, 255),  bg=(4, 20, 30),   stars=(175, 255, 240),
         motif="highlands",   horizon=(14, 58, 68),   accent=(80, 225, 210),  moon=(175, 245, 235)),  # 2: Teal highlands with jagged basalt spires
    dict(file=SKY_FILE, tint=(95, 100, 175, 255),  bg=(8, 6, 22),    stars=(210, 205, 255),
         motif="obsidian",    horizon=(24, 18, 48),   accent=(135, 115, 235), moon=(185, 175, 245)),  # 3: Deep indigo obsidian pillars & crescent moon
    dict(file=SKY_FILE, tint=(110, 235, 255, 255), bg=(4, 24, 42),   stars=(195, 255, 255),
         motif="glacier",     horizon=(18, 72, 105),  accent=(90, 255, 225),  moon=(205, 255, 255)),  # 4: Bright cyan aurora ribbons & ice peaks
    dict(file=SKY_FILE, tint=(165, 115, 225, 255), bg=(18, 10, 34),  stars=(240, 205, 255),
         motif="shatter",     horizon=(48, 24, 72),   accent=(205, 130, 255), moon=(230, 185, 255)),  # 5: Violet basalt dusk & floating shards
    dict(file=SKY_FILE, tint=(80, 145, 205, 255),  bg=(3, 8, 20),    stars=(255, 230, 180),
         motif="throne",      horizon=(16, 30, 56),   accent=(255, 195, 115), moon=(255, 220, 155)),  # 6: Stormy abyssal blue & golden monoliths
]

TILE = 48
TILE_SCALE = TILE / 128

# --- Ladders, hazards, crumbling/moving platforms & impact feel ---
LADDER = ":resources:images/tiles/ladderMid.png"
LADDER_TOP = ":resources:images/tiles/ladderTop.png"
SPIKE = ":resources:images/tiles/spikes.png"
CRUMBLE_TIME = 0.65
RESPAWN_TIME = 4.0
MOVING_SPEED = 2.0
MOVING_DIST = TILE * 3
HITSTOP_TIME = 0.05
SHAKE_TIME = 0.14
SHAKE_MAG = 5.0

# Playable characters
CHARACTER_ORDER = ["ben", "alice"]
CHARACTER_INFO = {
    "ben": dict(
        name="Ben", role="Archer", detail="Shoots arrows & hits Targets (T)",
        prefix=str(ASSET_DIR / "ben_sprites" / "ben"),
        scale=0.55, hit=(26, 42), melee=False, action=["release"]),
    "alice": dict(
        name="Alice", role="Swordfighter", detail="Slashes foes & shatters Doors (D)",
        prefix=str(ASSET_DIR / "alice_sprites" / "alice"),
        scale=0.60, hit=(26, 42), melee=True, action=["slash0", "slash1", "slash2"]),
}
GRASS = resolve_asset("basalt_top.png")
DIRT = resolve_asset("basalt_fill.png")
SNOW_GROUND = resolve_asset("snow_ground.png", "Snow_ground.png")
SNOW_FILL = resolve_asset("snow_fill.png", "snow_fill_2.png")
COIN = resolve_asset("snowflake.png")
EXTRA_LIFE_SPRITE = resolve_asset("yellow_cake.png", "Yellow_cake.png")
SLIME = ":resources:images/enemies/slimeBlue.png"
SLIME_MOVE = ":resources:images/enemies/slimeBlue_move.png"
FLAG_1 = ":resources:images/items/flagGreen1.png"
FLAG_2 = ":resources:images/items/flagGreen2.png"
CHECKPOINT_DOWN = ":resources:images/items/flagRed_down.png"
CHECKPOINT_1 = ":resources:images/items/flagYellow1.png"
CHECKPOINT_2 = ":resources:images/items/flagYellow2.png"
ARROW = str(ASSET_DIR / "ben_sprites" / "arrow.png")
BRUTE_IDLE = resolve_asset("brute_idle.png")
BRUTE_MOVE = resolve_asset("brute_move.png")

# ---------------------------------------------------------------------------
# Levels - featuring both Ben (T = Target -> opens G = Gate)
#          and Alice (D = Cracked Door -> shatter with sword)
# ---------------------------------------------------------------------------
LEVELS = [
    # Level 1: Frostfield (all platforms & coins reachable, 32x136)
    [
        "########################################################################################################################################",
        "#                                       #                                         #                         #                          #",
        "#                                       #                                         #                         #                          #",
        "#                                       #                                         #                         #                          #",
        "#                                       #                                         #                         #                          #",
        "#                                       #                                         #                         #                          #",
        "#                                       #           o o o E o                     #                         #                          #",
        "#                                       #        ##H##########                    #            Z            #                          #",
        "#                         Z             #          H                              #                         #                          #",
        "#                                       #          H                              #                         G                          #",
        "#     o o       o o o                   #          H                              #                         G                          #",
        "#  P               E                    #       o oHo o                           #       o o         T     G                          #",
        "###########====#######H                 #    H###########   M   ####o             ##H##########===###########IIIIIIo           Z       #",
        "#                     H            Tooo #    H  #                   IIo           # H                       #      IIo                 #",
        "#                 o  oH          ########    H  #                     IIo         # H                       #        IIo               #",
        "#             ########H                 #    H  #                       IIo       # H                       #          IIo             #",
        "#                    #H        ##       #    H  #       Z                 IIo     # H                       #            II o o o o    #",
        "#                    ##IIIIIIHI         #    H  #                           II    # H                       #                B     F   #",
        "#                    #       H          #    H  #                                 # H                       #            H##############",
        "#                    #       H          #    H  #                          o o o  # Hoo       o o B o o o   #            H##############",
        "#            o o o o #       H          #    H  #                         IIIIIIII#####===  #################            H##############",
        "#           HH#########     E           #    H  #                                 #                         #            H##############",
        "#           HH           ####### H      #    H  #                                 #                         #            H##############",
        "# o o o o   HH                   H      #    H  #                                 #                         #            H##############",
        "###H######   H                   H      #    H  #                                 #        V                #            H##############",
        "#  H                             H      G    H       ====   ====                  D                         #            H##############",
        "#  H                             H      G    H                           o o o o  D                         #            H##############",
        "#  Ho o o o o o o   E     o o o oHo o   G C  H        ^^^   ^^^       B           D C   o o o E o o o o     #  o o E o o H##############",
        "#########################IIIIIII########################################################################################################",
        "########################################################################################################################################",
        "########################################################################################################################################",
        "########################################################################################################################################",
    ],
    # Level 2: Basalt Heights (all platforms & coins reachable, 32x148)
    [
        "####################################################################################################################################################",
        "#                       #                                                         #                             #                 #                #",
        "#                       #                                                         #                             #                 #                #",
        "#                       # oooo                                                    #                             #                 #                #",
        "#                       ##H####                                                   #                             #                 #                #",
        "#                       # H                                                       #                             #                 #                #",
        "#                       # H                                                       #                             #                 #        Z       #",
        "#                       # H o o o o o o o o o                                     #                   Z         #                 #                #",
        "#                       # #################H###   M   IIIIo                       #                             #                 #                #",
        "#                       #                  H #            IIo                     #                             D                 #  F o oBo o     #",
        "#                       #                  H #              IIo                   #                             D                 # ###########H#  #",
        "#                       #              E   H #                IIo                 # o E o o o              B    D                 #            H   #",
        "#                       #        H############                  IIo               ############H    M    #########IIIIIo           #            H   #",
        "#                       #        H           #                Z   IIo             #           H                 #     IIo         #            H   #",
        "#                       #        H           #                      II            #           H                 #       IIo       #            H   #",
        "#                       #  o o o H o         #                                    #           H                 #         IIo     #            H   #",
        "#                       # ###########H       #                        IIIII       G           H                 #           II    #          ooHoo #",
        "#                       #            H       #                                    G           H                 #                 #         ########",
        "#                       #            H       #   o o o o o       o      T   E ooo G C      E  H                 #                 #                #",
        "#                       #            H   E   ##H###########   ======   ################H#######                 #                 #                #",
        "#                       #        ==== ######## H                                  #    H                        #                 #                #",
        "#                       #                    # H                                  #    H                        #                 #      V         #",
        "#                       #                    # H                                  #    H                        #                 G                #",
        "#                       #     o o o          # H                                  #    H                        #                 G                #",
        "#        o o o          #   H########          H                                  #    H                        # o o oEo o   T   G C              #",
        "#       #######         D   H                  H                                  #    H                        ####################################",
        "#                       D   H                  H                                  #    H                        ####################################",
        "#  P  o o o o o E       D C H                  H  ^^^       B   o o o o o o       #   oHo o o o o B o o o o o   ####################################",
        "####################################################################################################################################################",
        "####################################################################################################################################################",
        "####################################################################################################################################################",
        "####################################################################################################################################################",
    ],
    # Level 3: Obsidian Run (all platforms & coins reachable, 32x156)
    [
        "############################################################################################################################################################",
        "#                                             #                                         #                           #                   #                  #",
        "#                                             #                                         #                           #                   #                  #",
        "#                                             #                                         #                           #                   #                  #",
        "#                                             #                                         #                           #                   #                  #",
        "#                                             #                                         #                           #                   #                  #",
        "#                                             #                       Z                 #                           #                   #                  #",
        "#                                             #                                         #                           #         Z         #                  #",
        "#                                             #                                         #                           #                   #                  #",
        "#                                o#######H### #        o o oEo o     o o o o o o        #                           #                   G                  #",
        "#                              oII       H    #     ##H##########   IIIIIIIIIIIIII      #                           #                   G                  #",
        "#                            oII         H    #       H                                 #                           #   T  o o o E o    G                  #",
        "#                          oII           H    #       H                                 #                           # ###############H###IIIo              #",
        "#                         II             H    #       H           Z                     #                           #                H  #   IIo            #",
        "#          T o Z o      o o o o o E o o  H    #       H                                 D         o o o o           #                H  #     IIo          #",
        "#         ##########  #######H#############   #       H                                 D        ###########H#      #                H  #       IIo        #",
        "#                            H                #       H                                 D C              #  H       #                H  #         IIo      #",
        "#                            H                #  ##H#########   M    #########====H#############         #  H       #                H  #           II     #",
        "#                            H                #    H                              H     #       #        #  H       #         o o B oHo #                  #",
        "#                            H                #    H                              H     #       # Z      #  H       #        ############                  #",
        "#                            H                #    H                              H     #                   H       #                   #               F  #",
        "#            o o o oEo o o o H                #    H                              H     #    o o o o o o o oH       #                   #         H#########",
        "#         H######################             #    H                              H     #   ########H########       #                   #         H#########",
        "#         H                                   #    H                              H     #       #   H               #                   #         H#########",
        "#         H                                   #    H                        =     H     #       #   H               #      V            #         H#########",
        "#         H                                   G    H   ====             ====      H     #           H               D                   #         H#########",
        "#         H                                   G    Ho  o  o  o  o  o  o  o  o  o  H     #           H               D                   #         H#########",
        "#  P      H                                   G C  H     ^^^      B      ^^^      H     #     E     H  o o o B o o  D C                 # o o E o H#########",
        "############################################################################################################################################################",
        "############################################################################################################################################################",
        "############################################################################################################################################################",
        "############################################################################################################################################################",
    ],
    # Level 4: Glacier Steps (all platforms & coins reachable, 32x162)
    [
        "##################################################################################################################################################################",
        "#                                                   #                                   #                       #                       #                        #",
        "#                                                   #                                   #                       #                       #                        #",
        "#                                                   #                                   #                       #                       #                        #",
        "#                                                   #                                   #                       #                       #                        #",
        "#                                                   #                                   #                       #                       #                        #",
        "#                                                   #                                   #                       #                       #                        #",
        "#                                                   #                                   #                       #                       #           Z            #",
        "#                                                   #                                   #                       #                       #                        #",
        "#  P                                                #            o oEo o o              #                       #      o o oEo o o      #                        #",
        "#IIIIIIIIo                                Z         #           IIIIIIIIIIH             #                       #  IIHIIIIIIIIIIIIII    #                     F  #",
        "#        IIo                                        #                     H             #                       #    H                  #             M   HIIIIII#",
        "#          IIo                                      #                     H             #                       #    H                  #                 H#######",
        "#            IIo                  Z                 #                     H             #            Z          #    H                  #                 H#######",
        "#              IIo                                  G                     H             #                       D    H                  G       ======    H#######",
        "#                II                                 G                     H             #                       D    H                  G                 H#######",
        "#                       o                           G C                   Hoo           #                       D C oHo oBo o o o T     G                 H#######",
        "#                      oII                 ######H###IIIIII  ===    M    IIIII          # ###H#########  = ######IIIIIIIIIIIIIIIIIIIIIII#IIHII            H#######",
        "#                    oII                         H  #                                   #    H                  #                       #  H              H#######",
        "#                  oII                          oHo #                                   #    H                  #                       #  H              H#######",
        "#                oII                           IIIII#                                   #    H                  #                       #  H              H#######",
        "#               II                                  #                                   #    Ho o E o o o       #                       #  H              H#######",
        "#                                                   #                                   #   IIIIIIIIIIIIIIHII   #                       #  H              H#######",
        "#                                                   #                                   #                 H     #                       #  H              H#######",
        "#                                            V      #                                   #                 H     #                       #  H              H#######",
        "#                                =====              #                                   D                 H     #                       #  H              H#######",
        "#                                                   #                                   D                 H     #                       #  H              H#######",
        "#   o o o o o o o o o o o    B    ^^^  T            #  oooo  ^^^        B   o o o o o   D C               H     #                       #  H o o o o o o  H#######",
        "#IIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIII#IIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIII#########################                       #IIIIIIIIIIIIIIIIII#######",
        "#################################################################################################################                       ##########################",
        "#################################################################################################################                       ##########################",
        "##################################################################################################################################################################",
    ],
    # Level 5: Shatter Fields (all platforms & coins reachable, 32x168)
    [
        "########################################################################################################################################################################",
        "#                                       #                                         #                                   #                           #                    #",
        "#                                       #                                         #                                   #                           #                    #",
        "#                                       #                                         #                                   #                           #                    #",
        "#                                       #                                         #                                   #                           #                    #",
        "#                                       #                     Z                   #                                   #                           #                    #",
        "#                                       #                                         #                                   #                           #                    #",
        "#                                       #                                         #                                   #                           #                    #",
        "#                                       #                          T              #                                   #                           #                    #",
        "#  o o o                                # #######H#######   ===   ########        #                         Z         D                           #                    #",
        "# ######H##                             #        H                                #                                   D                           #                    #",
        "#       H                               #        H                                #                    o o o o o o    D                           #                    #",
        "#       H                               #        H                                #                 #H#################IIIo                       #                    #",
        "#       H                               #        Ho o o o o o                     #                  H                #   IIo                     #                    #",
        "#       H                               #       ##############H#                  #                  H                #     IIo                   #                    #",
        "#       H                               #                     H             Z     #         E        H                #       IIo       Z         #                    #",
        "#  P  o H o                             #                     H                   #    #################H             #         II                #                    #",
        "############# =====                     #                     H                   G                     H             #                           #                    #",
        "#                                       #                     H                   G                     H             #                           #                 F  #",
        "#                                       #                     H o o B o o o o o   G C                   H             #                           #             ########",
        "#                                       #                     ############################              H             #        =====              G             ########",
        "#                   E                   #                                         #                o o oHo o o        #                           G        ==== ########",
        "#              ###########              #                                         #            #H################     #  C o o o^^^o o oEo o  T   G             ########",
        "#                                       #                                         #             H                     #################################H##      ########",
        "#                                       #                   V                     #             H                     #############################    H        ########",
        "#                                       D                     ======              #             H                     #############################    H        ########",
        "#                                       D                                         #             H                     #############################    H        ########",
        "#        ^^^  o o o o o o o oBo o o     D C             E       ^^^               #   o  o  o BoH o  o  o  oB o  o    #############################  o H o o o  ########",
        "########################################################################################################################################################################",
        "########################################################################################################################################################################",
        "########################################################################################################################################################################",
        "########################################################################################################################################################################",
    ],
    # Level 6: The Basalt Throne (all platforms & coins reachable, 34x176)
    [
        "################################################################################################################################################################################",
        "#                                 #                                       #                                     #                       #                 #           #        #",
        "#                                 #                                       #                                     #                       #                 #           #        #",
        "#                                 #                                       #                                     #                       #                 #           #        #",
        "#                                 #                                       #                                     #                       #                 #           #        #",
        "#                                 #                                       #                                     #                       #                 #           #        #",
        "#                                 #                                       #                                     #                       #                 #           #        #",
        "#                                 #                     Z                 #                                     #                       #                 #           #        #",
        "#                                 #                                       #                                     #                       #                 #           #        #",
        "#                                 #                                       #          o o o o o                  #                       #                 D           G        #",
        "#                                 #                                       #       IIHIIIIIIIIIII                #                       #                 D           G        #",
        "#                     Z           #                E o o o o o    T       #         H                           #                       #           o E o D  C  B   T G ooooF  #",
        "#                                 #           ###########H###########     #         H                   Z       #                       #           ############################",
        "#                                 #                      H                #         H                           D                       G                 #           ##########",
        "#                                 #                      H                #         H                           D                       G      ====       #           ##########",
        "#             IIIHIIIIo           #                      H                #         H                           D C  o o oBo o o o  T   G                 #           ##########",
        "#                H    IIo         #                      H                #     ################==H==###############H######################H##            #           ##########",
        "#                H      IIo       #                      H                #                       H             #   H                   #  H              #           ##########",
        "#                H        IIo     #                      H o o o o o      #                       H             #   H                   #  H              #           ##########",
        "#                H          II    #  ###H######    M    ##############    #                       H             #   H                   #  H              #           ##########",
        "#                H                #     H                                 #                       H             #   H                   #  H              #           ##########",
        "#                H                #     H                                 #                       H o o E o o   #   H                   #  H              #           ##########",
        "#       o o oEo oH                #     H                                 #                      ################   H                   ###################           ##########",
        "#     H############               #     H                                 #                                     #   H                   ###################           ##########",
        "#     H                           #     H                                 #                                     #   H                   ###################           ##########",
        "#     H                           #     H                                 #                                     #   H o o o oEo o o     ###################           ##########",
        "#     H                           #     H                                 #                   V                 ###########################################           ##########",
        "#     H                           D     H  ======           ======        G                                     ###########################################           ##########",
        "#     H                           D     H                                 G                                     ###########################################           ##########",
        "#  P  H   o o o o o oBo o o       D C   H    ^^^       B     ^^^          G C         B                         ###########################################           ##########",
        "###########################################################################################################################################################           ##########",
        "###########################################################################################################################################################           ##########",
        "###########################################################################################################################################################           ##########",
        "################################################################################################################################################################################",
    ],
]

LEVEL_NAMES = ["Frostfield", "Basalt Heights", "Obsidian Run", "Glacier Steps", "Shatter Fields", "The Basalt Throne"]


def load_pair(path):
    """Return (facing_right, facing_left) textures for a right-facing image."""
    tex = arcade.load_texture(path)
    return tex, tex.flip_left_right()


class CrumblePlatform(arcade.Sprite):
    def __init__(self, x, y):
        super().__init__(GRASS, scale=TILE_SCALE, center_x=x, center_y=y)
        self.origin_x = x
        self.origin_y = y
        self.state = "solid"
        self.timer = 0.0

    def trigger(self):
        if self.state == "solid":
            self.state = "shaking"
            self.timer = CRUMBLE_TIME

    def step(self, dt, heroes=None):
        if self.state == "shaking":
            self.timer -= dt
            self.center_x = self.origin_x + random.uniform(-2.5, 2.5)
            if self.timer <= 0:
                self.state = "gone"
                self.timer = RESPAWN_TIME
                self.alpha = 0
                self.center_x = self.origin_x
                self.center_y = -9999
        elif self.state == "gone" and RESPAWN_TIME > 0:
            self.timer -= dt
            if self.timer <= 0:
                if heroes:
                    p_left = self.origin_x - TILE / 2
                    p_right = self.origin_x + TILE / 2
                    p_bottom = self.origin_y - TILE / 2
                    p_top = self.origin_y + TILE / 2
                    for h in heroes:
                        b = h.body
                        if b.right > p_left and b.left < p_right and b.top > p_bottom and b.bottom < p_top:
                            self.timer = 0.1
                            return
                self.state = "solid"
                self.alpha = 255
                self.center_x = self.origin_x
                self.center_y = self.origin_y


class MovingPlatform(arcade.Sprite):
    def __init__(self, x, y, axis="x", dist=MOVING_DIST, speed=MOVING_SPEED):
        super().__init__(GRASS, scale=TILE_SCALE, center_x=x, center_y=y)
        self.origin_x = x
        self.origin_y = y
        self.axis = axis
        self.dist = dist
        if axis == "x":
            self.change_x = speed
            self.boundary_left = x - dist
            self.boundary_right = x + dist
        else:
            self.change_y = speed
            self.boundary_bottom = y - dist
            self.boundary_top = y + dist



def _build_slope_png(out_path, width_tiles, direction, src_top, src_fill):
    """Generate a razor-sharp anti-aliased triangular ice-slide sprite PNG."""
    from PIL import Image, ImageDraw

    # Draw at 2x resolution then downsample for smooth anti-aliased diagonal edges
    scale = 2
    w_px = 128 * width_tiles
    h_px = 128
    W, H = w_px * scale, h_px * scale

    # Build base icy texture from existing snow_ground/snow_fill (or gradient fallback)
    try:
        top_img = Image.open(src_top).convert("RGBA")
        fill_img = Image.open(src_fill).convert("RGBA")
        base = Image.new("RGBA", (w_px, h_px), (0, 0, 0, 0))
        for i in range(width_tiles):
            base.paste(fill_img.resize((128, 128)), (i * 128, 0))
        # Blend subtle cool cyan tint so slopes clearly read as slippery ice slides
        tint_layer = Image.new("RGBA", (w_px, h_px), (120, 215, 255, 65))
        base = Image.alpha_composite(base, tint_layer)
        # Borrow crisp bright snow highlight color from the top edge of snow_ground
        px = top_img.load()
        rim_rgb = (232, 249, 255)
        for sx in range(0, top_img.width, 8):
            r, g, b, a = px[sx, 8]
            if a > 200 and (r + g + b) > 540:
                rim_rgb = (min(255, r + 10), min(255, g + 12), min(255, b + 15))
                break
        base = base.resize((W, H), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
    except Exception:
        base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(base)
        for y in range(H):
            t = y / max(1, H - 1)
            r = int(130 - 55 * t)
            g = int(218 - 62 * t)
            b = int(252 - 35 * t)
            gd.line([(0, y), (W, y)], fill=(r, g, b, 255))
        rim_rgb = (236, 252, 255)

    # Diagonal triangle vertices (PIL y=0 is top, y=H is bottom)
    if direction == "right":
        # Down-right (\): top-left -> bottom-left -> bottom-right
        tri = [(0, 0), (0, H - 1), (W - 1, H - 1)]
        hyp_a, hyp_b = (0, 0), (W - 1, H - 1)
        nx, ny = 0.45, 0.89   # inward normal (roughly down-left/down into ice)
        if width_tiles == 1:
            nx, ny = 0.71, 0.71
    else:
        # Down-left (/): top-right -> bottom-left -> bottom-right
        tri = [(W - 1, 0), (0, H - 1), (W - 1, H - 1)]
        hyp_a, hyp_b = (W - 1, 0), (0, H - 1)
        nx, ny = -0.45, 0.89
        if width_tiles == 1:
            nx, ny = -0.71, 0.71

    # Anti-aliased triangular clip mask (transparent outside the triangle!)
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.polygon(tri, fill=255)

    # Paint a subtle crystalline facet + bright snow/ice slide bevel along the hypotenuse
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)

    # Deep underside bevel shadow
    od.line([hyp_a, hyp_b], fill=(65, 165, 225, 210), width=42)
    # Thick glossy cyan frost layer
    od.line([hyp_a, hyp_b], fill=(155, 228, 255, 240), width=28)
    # Crisp bright white snow/ice slide surface right along the slope top
    od.line([hyp_a, hyp_b], fill=(*rim_rgb, 255), width=16)
    # Sparkling specular strip offset slightly downward into the ice
    dx_in, dy_in = int(nx * 14), int(ny * 14)
    od.line([(hyp_a[0] + dx_in, hyp_a[1] + dy_in), (hyp_b[0] + dx_in, hyp_b[1] + dy_in)],
            fill=(255, 255, 255, 150), width=4)
    # Subtle crystalline diagonal sheen stripes inside the wedge
    steps = 4 * width_tiles
    for k in range(1, steps):
        frac = k / steps
        px_x = hyp_a[0] + (hyp_b[0] - hyp_a[0]) * frac
        px_y = hyp_a[1] + (hyp_b[1] - hyp_a[1]) * frac
        od.line([(px_x, px_y + 10), (px_x - (16 if direction == "right" else -16), H)],
                fill=(210, 245, 255, 40), width=8)
    # Clean outline along bottom & vertical edges so adjacent wedges fit seamlessly
    od.line([(0, H - 3), (W - 1, H - 3)], fill=(50, 125, 180, 190), width=5)

    combined = Image.alpha_composite(base, overlay)
    combined.putalpha(mask)
    resample = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
    final = combined.resize((w_px, h_px), resample)
    final.save(out_path)


def ensure_slope_sprites():
    """Create missing triangular ice-slide PNGs without overwriting existing art."""
    specs = [
        (SLOPE_RIGHT_2T, 2, "right"),
        (SLOPE_LEFT_2T,  2, "left"),
        (SLOPE_RIGHT_1T, 1, "right"),
        (SLOPE_LEFT_1T,  1, "left"),
    ]
    ok = True
    for path, width_tiles, direction in specs:
        if Path(path).exists():
            continue
        try:
            _build_slope_png(path, width_tiles, direction, SNOW_GROUND, SNOW_FILL)
        except Exception:
            ok = False
    return ok


def detect_ice_slopes(level):
    """Identify every diagonal ice slide in a level grid.
    Returns (slope_map, consumed_cells) where:
      - slope_map[(r, c)] = (direction, width_tiles)  ('right' = \\, 'left' = /)
      - consumed_cells holds (r, c+1) for each 2-tile triangle so no square tile is spawned there.
    """
    rows = len(level)
    w = max(len(row) for row in level)
    g = [row.ljust(w) for row in level]

    def is_I(rr, cc):
        return 0 <= rr < rows - 2 and 0 <= cc < w and g[rr][cc] == "I"

    def run_len_at(rr, cc):
        if not is_I(rr, cc):
            return 0
        s = cc
        while s > 0 and g[rr][s - 1] == "I":
            s -= 1
        e = cc
        while e + 1 < w and g[rr][e + 1] == "I":
            e += 1
        return e - s + 1

    def is_short_I_pair(rr, cc):
        if not (0 <= rr < rows - 2 and 0 <= cc < w - 1):
            return False
        if g[rr][cc] != "I" or g[rr][cc + 1] != "I":
            return False
        if cc > 0 and g[rr][cc - 1] in ("I", "#"):
            return False
        if cc + 2 < w and g[rr][cc + 2] in ("I", "#"):
            return False
        return True

    def diag_wt(rr, cc):
        if not is_I(rr, cc):
            return 0
        return 1 if run_len_at(rr, cc) >= 4 else 2

    slope_map = {}
    consumed = set()

    # Pass 1: find 2-tile diagonal 'II' steps, weighting true diagonal pairs above flat shelves
    for r in range(rows - 2):
        c = 0
        while c < w:
            if g[r][c] == "I":
                s = c
                while c < w and g[r][c] == "I":
                    c += 1
                e = c - 1
                length = e - s + 1
                # Keep enclosed '#III#' platforms flat
                if (s > 0 and g[r][s - 1] == "#") or (e + 1 < w and g[r][e + 1] == "#"):
                    continue
                if length == 2:
                    if is_short_I_pair(r + 1, s) or is_short_I_pair(r + 1, s - 1) or is_short_I_pair(r + 1, s + 1):
                        continue
                    pair_dn_r = is_short_I_pair(r + 1, s + 2)
                    pair_up_l = is_short_I_pair(r - 1, s - 2)
                    pair_dn_l = is_short_I_pair(r + 1, s - 2)
                    pair_up_r = is_short_I_pair(r - 1, s + 2)

                    r_score = (5 if pair_dn_r else diag_wt(r + 1, s + 2)) + (5 if pair_up_l else diag_wt(r - 1, s - 1))
                    l_score = (5 if pair_dn_l else diag_wt(r + 1, s - 1)) + (5 if pair_up_r else diag_wt(r - 1, s + 2))

                    o_right = (s + 2 < w and g[r][s + 2] == "o")
                    o_left = (s - 1 >= 0 and g[r][s - 1] == "o")
                    if o_right and not o_left:
                        r_score += 2
                    elif o_left and not o_right:
                        l_score += 2

                    if r_score >= 3 or l_score >= 3:
                        direction = "right" if r_score >= l_score else "left"
                        slope_map[(r, s)] = (direction, 2)
                        consumed.add((r, s + 1))
                elif length == 1:
                    if is_I(r + 1, s) or (r + 1 < rows and g[r + 1][s] == "#"):
                        continue
                    if is_short_I_pair(r + 1, s - 1) or is_short_I_pair(r + 1, s):
                        continue
                    r_hit = is_short_I_pair(r + 1, s + 1) or is_short_I_pair(r - 1, s - 2) or is_I(r + 1, s + 1) or is_I(r - 1, s - 1)
                    l_hit = is_short_I_pair(r + 1, s - 2) or is_short_I_pair(r - 1, s + 1) or is_I(r + 1, s - 1) or is_I(r - 1, s + 1)
                    if r_hit or l_hit:
                        if r_hit and not l_hit:
                            slope_map[(r, s)] = ("right", 1)
                        elif l_hit and not r_hit:
                            slope_map[(r, s)] = ("left", 1)
                        else:
                            o_left = (s - 1 >= 0 and g[r][s - 1] == "o")
                            o_right = (s + 1 < w and g[r][s + 1] == "o")
                            slope_map[(r, s)] = ("left" if (o_left and not o_right) else ("left" if (s > 0 and g[r][s - 1] == "H") else "right"), 1)
            else:
                c += 1

    # Pass 2: align 2-tile pairs with their connected diagonal chain direction
    for _ in range(2):
        for (r, s), (d, wt) in list(slope_map.items()):
            if wt != 2:
                continue
            r_links = int((r - 1, s - 2) in slope_map and slope_map[(r - 1, s - 2)][0] == "right") + \
                      int((r + 1, s + 2) in slope_map and slope_map[(r + 1, s + 2)][0] == "right")
            l_links = int((r - 1, s + 2) in slope_map and slope_map[(r - 1, s + 2)][0] == "left") + \
                      int((r + 1, s - 2) in slope_map and slope_map[(r + 1, s - 2)][0] == "left")
            if r_links > l_links:
                slope_map[(r, s)] = ("right", 2)
            elif l_links > r_links:
                slope_map[(r, s)] = ("left", 2)

    return slope_map, consumed


def clear_slide_overhangs(level):
    """Clear flat 'I' overhangs that sit directly above diagonal ice slides."""
    rows = len(level)
    w = max(len(r) for r in level)
    g = [list(r.ljust(w)) for r in level]
    slope_map, _ = detect_ice_slopes(["".join(row) for row in g])

    def has_blocker_above(rr, cc):
        return rr >= 0 and g[rr][cc] in ("H", "#", "T", "G", "D", "C", "F")

    for (r, s), (d, wt) in sorted(slope_map.items()):
        if r == 0 or wt != 2:
            continue
        is_top_of_chain = (
            ((r - 1, s - 2) not in slope_map) if d == "right" else ((r - 1, s + 2) not in slope_map)
        )
        if d == "right" and is_top_of_chain and r == 5 and (g[r - 1][s] in ("I", "=") or g[r - 1][s + 1] in ("I", "=")):
            cc = s
            while cc < w and g[r - 1][cc] in ("I", "=") and not has_blocker_above(r - 2, cc):
                g[r - 1][cc] = " "
                cc += 1
        else:
            for cc in (s, s + 1):
                if g[r - 1][cc] in ("I", "=") and not has_blocker_above(r - 2, cc):
                    if (r - 1, cc) in slope_map or (r - 1, cc - 1) in slope_map:
                        continue
                    g[r - 1][cc] = " "
                    for adj in (cc - 1, cc + 1):
                        if 0 <= adj < w and g[r - 1][adj] == "I" and not has_blocker_above(r - 2, adj):
                            left_open = (adj == 0 or g[r - 1][adj - 1] not in ("I", "#", "H", "="))
                            right_open = (adj + 1 >= w or g[r - 1][adj + 1] not in ("I", "#", "H", "="))
                            if left_open and right_open:
                                g[r - 1][adj] = " "

    return ["".join(row) for row in g]


class IceSlope(arcade.Sprite):
    """A true triangular icy slide ramp. Heroes smoothly glide down its diagonal surface!"""

    TEXTURES = {}

    @classmethod
    def get_texture(cls, direction, width_tiles):
        key = (direction, width_tiles)
        if key not in cls.TEXTURES:
            path_map = {
                ("right", 2): SLOPE_RIGHT_2T,
                ("left",  2): SLOPE_LEFT_2T,
                ("right", 1): SLOPE_RIGHT_1T,
                ("left",  1): SLOPE_LEFT_1T,
            }
            path = path_map[key]
            try:
                cls.TEXTURES[key] = arcade.load_texture(path)
            except Exception:
                cls.TEXTURES[key] = None
        return cls.TEXTURES[key]

    def __init__(self, x, y, direction="right", width_tiles=2):
        # direction="right" -> slopes DOWN to the right (\)
        # direction="left"  -> slopes DOWN to the left  (/)
        self.slope_dir = direction
        self.width_tiles = width_tiles
        self.tile_w = TILE * width_tiles
        self.tile_h = TILE
        tex = self.get_texture(direction, width_tiles)
        if tex is not None:
            super().__init__(tex, scale=TILE_SCALE, center_x=x, center_y=y)
            self.has_sprite_tex = True
        else:
            super().__init__(SNOW_GROUND, scale=TILE_SCALE, center_x=x, center_y=y)
            self.alpha = 0
            self.has_sprite_tex = False
        # Exact geometric edges (independent of texture padding)
        self.ramp_left = x - self.tile_w / 2
        self.ramp_right = x + self.tile_w / 2
        self.ramp_bottom = y - self.tile_h / 2
        self.ramp_top = y + self.tile_h / 2

    def surface_y(self, px):
        """Return exact Y coordinate on the triangle hypotenuse at world X = px."""
        t = (px - self.ramp_left) / max(1.0, self.tile_w)
        t = max(0.0, min(1.0, t))
        if self.slope_dir == "right":
            return self.ramp_top - t * self.tile_h
        return self.ramp_bottom + t * self.tile_h

    def draw_fallback_triangle(self):
        if self.has_sprite_tex:
            return
        if self.slope_dir == "right":
            pts = [(self.ramp_left, self.ramp_bottom), (self.ramp_left, self.ramp_top), (self.ramp_right, self.ramp_bottom)]
            edge_a, edge_b = (self.ramp_left, self.ramp_top), (self.ramp_right, self.ramp_bottom)
        else:
            pts = [(self.ramp_left, self.ramp_bottom), (self.ramp_right, self.ramp_bottom), (self.ramp_right, self.ramp_top)]
            edge_a, edge_b = (self.ramp_left, self.ramp_bottom), (self.ramp_right, self.ramp_top)
        arcade.draw_polygon_filled(pts, (120, 212, 250, 240))
        arcade.draw_line(edge_a[0], edge_a[1], edge_b[0], edge_b[1], (238, 252, 255, 255), 5)
        arcade.draw_polygon_outline(pts, (185, 238, 255, 220), 2)

class Target(arcade.SpriteSolidColor):
    """An archery target ONLY Ben's arrows can trigger. Opens nearby Gates (G)."""

    def __init__(self, x, y):
        super().__init__(36, 36, center_x=x, center_y=y, color=(235, 65, 65, 255))
        self.hit_done = False

    def draw_rings(self):
        if self.hit_done:
            arcade.draw_circle_filled(self.center_x, self.center_y, 18, (80, 220, 120, 255))
            arcade.draw_circle_filled(self.center_x, self.center_y, 8, (240, 255, 240, 255))
        else:
            arcade.draw_circle_filled(self.center_x, self.center_y, 18, (235, 55, 55, 255))
            arcade.draw_circle_filled(self.center_x, self.center_y, 12, (250, 250, 250, 255))
            arcade.draw_circle_filled(self.center_x, self.center_y, 6, (235, 55, 55, 255))


class Gate(arcade.SpriteSolidColor):
    """A glowing cyan energy gate that unlocks when Ben shoots a Target (T)."""

    def __init__(self, x, y):
        super().__init__(TILE - 8, TILE, center_x=x, center_y=y, color=(70, 200, 255, 220))
        self.opened = False


class CrackedDoor(arcade.SpriteSolidColor):
    """A heavy cracked basalt door ONLY Alice's sword can shatter."""

    def __init__(self, x, y):
        super().__init__(TILE - 6, TILE, center_x=x, center_y=y, color=(155, 110, 75, 255))


class Enemy(arcade.Sprite):
    FRAMES = None

    def __init__(self, x, bottom):
        if Enemy.FRAMES is None:
            idle = arcade.load_texture(SLIME)
            move = arcade.load_texture(SLIME_MOVE)
            Enemy.FRAMES = {
                "left": (idle, move),
                "right": (idle.flip_left_right(), move.flip_left_right()),
            }
        super().__init__(Enemy.FRAMES["right"][0], scale=0.45)
        self.center_x = x
        self.bottom = bottom
        self.change_x = ENEMY_SPEED
        self.timer = 0.0

    def animate(self, dt):
        self.timer += dt
        frame = int(self.timer / ENEMY_FRAME_TIME) % 2
        side = "right" if self.change_x > 0 else "left"
        self.texture = Enemy.FRAMES[side][frame]


class Brute(arcade.Sprite):
    FRAMES = None

    def __init__(self, x, bottom):
        if Brute.FRAMES is None:
            idle = arcade.load_texture(BRUTE_IDLE)
            move = arcade.load_texture(BRUTE_MOVE)
            Brute.FRAMES = {
                "right": (idle, move),
                "left": (idle.flip_left_right(), move.flip_left_right()),
            }
        super().__init__(Brute.FRAMES["right"][0], scale=BRUTE_SCALE)
        self.center_x = x
        self.bottom = bottom
        self.change_x = BRUTE_SPEED
        self.hp = self.max_hp = BRUTE_HP
        self.charging = False
        self.flash = 0.0
        self.stomp_cd = 0.0
        self.stun = 0.0
        self.face = 1
        self.timer = 0.0

    def think(self, player):
        if self.stun > 0:
            self.charging = False
            self.change_x = 0
            return
        dx = player.center_x - self.center_x
        same_level = abs(player.center_y - self.center_y) < 70
        if same_level and abs(dx) < BRUTE_SIGHT:
            self.charging = True
            self.face = 1 if dx > 0 else -1
            self.change_x = BRUTE_CHARGE_SPEED * self.face
        else:
            self.charging = False
            if self.change_x != 0:
                self.face = 1 if self.change_x > 0 else -1
            self.change_x = BRUTE_SPEED * self.face

    def hit(self, damage=1):
        self.hp -= damage
        self.flash = 0.18
        return self.hp <= 0

    def animate(self, dt):
        self.timer += dt
        self.flash -= dt
        self.stomp_cd -= dt
        self.stun -= dt
        rate = 0.12 if self.charging else 0.3
        frame = int(self.timer / rate) % 2 if self.stun <= 0 else 0
        side = "right" if self.face > 0 else "left"
        self.texture = Brute.FRAMES[side][frame]
        self.color = (255, 110, 110, 255) if self.flash > 0 else (255, 255, 255, 255)




class FrostBat(arcade.Sprite):
    """A winged critter that patrols horizontally in mid-air while bobbing in a wave."""

    FRAMES = None

    def __init__(self, x, y):
        if FrostBat.FRAMES is None:
            f1 = arcade.load_texture(BAT_1)
            f2 = arcade.load_texture(BAT_2)
            FrostBat.FRAMES = {
                "left": (f1, f2),
                "right": (f1.flip_left_right(), f2.flip_left_right()),
            }
        super().__init__(FrostBat.FRAMES["left"][0], scale=0.45)
        self.origin_x = x
        self.origin_y = y
        self.center_x = x
        self.center_y = y
        self.change_x = BAT_SPEED
        self.timer = 0.0
        self.bob_phase = random.uniform(0, 6.28)
        self.color = (170, 235, 255, 255)   # frosty blue tint

    def fly(self, dt):
        self.timer += dt
        self.center_x += self.change_x
        if abs(self.center_x - self.origin_x) > BAT_RANGE:
            self.change_x *= -1
            self.center_x = self.origin_x + math.copysign(BAT_RANGE, self.center_x - self.origin_x)
        self.center_y = self.origin_y + math.sin(self.timer * BAT_BOB_SPEED + self.bob_phase) * BAT_BOB_AMP
        frame = int(self.timer / 0.14) % 2
        side = "right" if self.change_x > 0 else "left"
        self.texture = FrostBat.FRAMES[side][frame]


class Flag(arcade.Sprite):
    def __init__(self, x, bottom):
        self.frames = [arcade.load_texture(FLAG_1), arcade.load_texture(FLAG_2)]
        super().__init__(self.frames[0], scale=0.5)
        self.center_x = x
        self.bottom = bottom
        self.timer = 0.0

    def animate(self, dt):
        self.timer += dt
        self.texture = self.frames[int(self.timer / FLAG_FRAME_TIME) % 2]


class Checkpoint(arcade.Sprite):
    def __init__(self, x, bottom):
        self.down = arcade.load_texture(CHECKPOINT_DOWN)
        self.frames = [arcade.load_texture(CHECKPOINT_1), arcade.load_texture(CHECKPOINT_2)]
        super().__init__(self.down, scale=0.5)
        self.center_x = x
        self.bottom = bottom
        self.active = False
        self.timer = 0.0

    def animate(self, dt):
        if self.active:
            self.timer += dt
            self.texture = self.frames[int(self.timer / FLAG_FRAME_TIME) % 2]
        else:
            self.texture = self.down


class Arrow(arcade.Sprite):
    TEXTURES = None

    def __init__(self, direction):
        if Arrow.TEXTURES is None:
            right = arcade.load_texture(ARROW)
            Arrow.TEXTURES = (right, right.flip_left_right())
        super().__init__(Arrow.TEXTURES[0 if direction > 0 else 1], scale=ARROW_SCALE)
        self.direction = direction
        self.travelled = 0.0


class CharacterArt:
    def __init__(self, key):
        info = CHARACTER_INFO[key]
        prefix = info["prefix"]
        self.key = key
        self.name, self.role, self.detail = info["name"], info["role"], info["detail"]
        self.scale = info["scale"]
        self.hit_w, self.hit_h = info["hit"]
        self.melee = info["melee"]
        self.idle = load_pair(f"{prefix}_idle.png")
        self.jump = load_pair(f"{prefix}_jump.png")
        self.fall = load_pair(f"{prefix}_fall.png")
        self.walk = [load_pair(f"{prefix}_walk{i}.png") for i in range(8)]
        self.action = [load_pair(f"{prefix}_{name}.png") for name in info["action"]]


class Hero:
    """One playable hero (either Ben or Alice), with its own physics body, animations, and state."""

    def __init__(self, key, art, start_x, start_y, walls, ladders, moving_platforms):
        self.key = key
        self.art = art
        self.body = arcade.SpriteSolidColor(
            art.hit_w, art.hit_h, center_x=start_x, center_y=start_y, color=(0, 0, 0, 0)
        )
        self.visual = arcade.Sprite(art.idle[0], scale=art.scale)
        self.physics = arcade.PhysicsEnginePlatformer(
            self.body,
            platforms=moving_platforms,
            walls=walls,
            ladders=ladders,
            gravity_constant=GRAVITY,
        )
        self.grounded = False
        self.on_ice = False
        self.on_slope = False
        self.slope_dir = None
        self.slope_vx = 0.0
        self.coyote_timer = 0.0
        self.jump_buffer = 0.0
        self.jumping = False
        self.facing = 0          # 0 = right, 1 = left
        self.walk_timer = 0.0
        self.shoot_cooldown = 0.0
        self.shoot_buffer = 0.0
        self.shoot_pose_timer = 0.0
        self.attack_timer = 0.0
        self.attack_hit = set()
        self.sync_visual()

    def sync_visual(self):
        self.visual.center_x = self.body.center_x
        self.visual.center_y = self.body.bottom + self.visual.height / 2

    def animate(self, dt, is_active):
        if self.body.change_x < -0.1:
            self.facing = 1
        elif self.body.change_x > 0.1:
            self.facing = 0

        cs = self.art
        if cs.melee and self.attack_timer > 0:
            elapsed = SWORD_TIME - self.attack_timer
            tex = cs.action[min(len(cs.action) - 1, int(elapsed / (SWORD_TIME / len(cs.action))))]
            self.walk_timer = 0.0
        elif not cs.melee and self.shoot_pose_timer > 0 and self.grounded:
            tex = cs.action[0]
            self.walk_timer = 0.0
        elif self.on_slope and abs(self.body.change_x) > 0.6:
            tex = cs.idle
            self.walk_timer = 0.0
        elif not self.grounded and not self.physics.is_on_ladder():
            tex = cs.jump if self.body.change_y > 0 else cs.fall
            self.walk_timer = 0.0
        elif abs(self.body.change_x) < 0.1:
            tex = cs.idle
            self.walk_timer = 0.0
        else:
            self.walk_timer += dt
            frame = int(self.walk_timer / WALK_FRAME_TIME) % len(cs.walk)
            tex = cs.walk[frame]

        self.visual.texture = tex[self.facing]
        self.visual.alpha = 255 if is_active else 195
        self.sync_visual()


class Game(arcade.Window):
    def __init__(self):
        super().__init__(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
        arcade.set_background_color((4, 6, 18))
        self.sky_cache = {}
        self.sky_theme = LEVEL_SKIES[0]
        self.sky = self._load_sky(self.sky_theme["file"])
        self.sky_time = 0.0
        rng = random.Random(7)
        self.twinkles = [(rng.uniform(20, SKY_W - 20), rng.uniform(250, SKY_H - 30),
                          rng.uniform(0, 6.28), rng.uniform(1.2, 2.6)) for _ in range(22)]
        self.bg_motes = [(rng.uniform(0, SCREEN_WIDTH), rng.uniform(0, SCREEN_HEIGHT),
                          rng.uniform(1.5, 3.2), rng.uniform(18, 48), rng.uniform(0, 6.28))
                         for _ in range(28)]

        self.world_camera = arcade.Camera2D()
        self.gui_camera = arcade.Camera2D()

        self.art = {key: CharacterArt(key) for key in CHARACTER_ORDER}
        self.active_index = 0   # 0 = Ben, 1 = Alice

        self.left = self.right = False
        self.up = self.down = False
        self.shoot_held = False
        self.arrow_regen_timer = 0.0
        self.hitstop = 0.0
        self.shake_timer = 0.0

        self.hud_text = arcade.Text("", 15, SCREEN_HEIGHT - 35, TEXT_COLOR, 19)
        self.hint_text = arcade.Text(
            "TAB/Q: Switch   E: Call   F/X: Attack   F5: Save   P/ESC: Pause   |   Ben: Targets (T)  Alice: Doors (D)",
            SCREEN_WIDTH / 2, 16, (170, 205, 240), 13, anchor_x="center"
        )
        self.message_text = arcade.Text(
            "", SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2, TEXT_COLOR, 36,
            anchor_x="center", anchor_y="center",
        )

        self.in_menu = True
        self.paused = False
        self.save_data = read_save_file(DIFFICULTY_TABLE, len(LEVELS))
        self.menu_index = (
            DIFFICULTY_ORDER.index(self.save_data["difficulty"])
            if self.save_data
            else DIFFICULTY_ORDER.index(DIFFICULTY)
        )
        self.menu_focus = "continue" if self.save_data else "new_game"
        self.menu_hover = None
        self.pause_hover = None
        self.menu_rects = {}
        self.pause_rects = {}
        self.toast_text = ""
        self.toast_timer = 0.0
        self.confirm_delete_timer = 0.0
        self.opened_gate_xs = set()
        self.broken_doors = set()
        self.cleared_targets = set()
        self.unlock_beams = []

        # Ambient patrolling FrostBat silhouettes for the splash screen
        self.menu_bats = [
            {"x": 140.0, "y": 470.0, "speed": 46.0, "phase": 0.0, "scale": 1.0},
            {"x": 860.0, "y": 240.0, "speed": -36.0, "phase": 2.2, "scale": 0.8},
            {"x": 510.0, "y": 545.0, "speed": 28.0, "phase": 4.1, "scale": 0.65},
        ]

        ensure_slope_sprites()
        self.slide_particles = []
        self.lives = LIVES
        self.load_level(0, 0)

    @property
    def active_hero(self):
        return self.heroes[self.active_index]

    def switch_hero(self):
        """Toggle control between Ben and Alice, carrying over clean standing state."""
        old = self.active_hero
        old.body.change_x = 0
        if old.physics.is_on_ladder():
            old.body.change_y = 0
        old.slope_vx = 0.0
        old.jump_buffer = 0.0
        old.shoot_buffer = 0.0
        self.active_index = (self.active_index + 1) % len(self.heroes)
        self.shoot_held = False
        new = self.active_hero
        new.jump_buffer = 0.0
        new.shoot_buffer = 0.0
        self.banner_text = f"Now playing: {new.art.name} ({new.art.role})"
        self.banner_timer = 1.0

    def _hero_overlaps_solid(self, hero, dx=0.0, dy=0.0):
        b = hero.body
        b.center_x += dx
        b.center_y += dy
        hit = bool(arcade.check_for_collision_with_list(b, self.walls))
        b.center_x -= dx
        b.center_y -= dy
        return hit

    def _unstick_hero(self, hero):
        """Gently nudge a hero out of static walls/solid tiles if physics ever clips a seam."""
        if not arcade.check_for_collision_with_list(hero.body, self.walls):
            return
        for up in range(2, 20, 2):
            if not self._hero_overlaps_solid(hero, 0, up):
                hero.body.center_y += up
                hero.body.change_y = max(0, hero.body.change_y)
                return
        for dx in (2, -2, 4, -4, 6, -6, 8, -8):
            if not self._hero_overlaps_solid(hero, dx, 0):
                hero.body.center_x += dx
                hero.body.change_x = 0
                return
        for up in range(2, 14, 2):
            for dx in (4, -4, 8, -8):
                if not self._hero_overlaps_solid(hero, dx, up):
                    hero.body.center_x += dx
                    hero.body.center_y += up
                    return

    def call_partner(self):
        """Recall the waiting hero beside the active hero if safely grounded and not bypassing a locked gate/door."""
        ah = self.active_hero
        other = self.heroes[(self.active_index + 1) % len(self.heroes)]
        if not ah.grounded or arcade.check_for_collision_with_list(ah.body, self.hazards):
            self.banner_text = "Stand on safe ground to call partner (E)"
            self.banner_timer = 1.2
            return
        min_x = min(ah.body.center_x, other.body.center_x)
        max_x = max(ah.body.center_x, other.body.center_x)
        blocked_barrier = any(min_x < g.center_x < max_x for g in self.gates) or any(
            min_x < d.center_x < max_x for d in self.cracked_doors
        )
        if blocked_barrier:
            self.banner_text = "Can't call partner past a locked gate or door!"
            self.banner_timer = 1.4
            return
        # Find a safe landing spot directly beside the active hero (left, right, or exact overlap)
        candidates = (
            (ah.body.center_x - TILE * 0.85, ah.body.bottom),
            (ah.body.center_x + TILE * 0.85, ah.body.bottom),
            (ah.body.center_x, ah.body.bottom),
        )
        half_w = (other.body.right - other.body.left) / 2
        half_h = (other.body.top - other.body.bottom) / 2
        old_cx, old_cy = other.body.center_x, other.body.center_y
        chosen = None
        for cx, bot in candidates:
            cx = max(half_w + 4, min(self.world_width - half_w - 4, cx))
            other.body.center_x = cx
            other.body.bottom = bot + 0.5
            if arcade.check_for_collision_with_list(other.body, self.walls):
                continue
            if arcade.check_for_collision_with_list(other.body, self.hazards):
                continue
            # Ensure ground, platform, slope, or ladder supports this candidate spot
            probe_y = bot - 6
            has_floor = bool(
                arcade.get_sprites_at_point((cx, probe_y), self.walls)
                or arcade.get_sprites_at_point((cx - half_w + 2, probe_y), self.walls)
                or arcade.get_sprites_at_point((cx + half_w - 2, probe_y), self.walls)
                or arcade.get_sprites_at_point((cx, probe_y), self.moving_platforms)
                or arcade.get_sprites_at_point((cx, other.body.center_y), self.ladders)
                or any(s.ramp_left - 4 <= cx <= s.ramp_right + 4 and abs(s.surface_y(max(s.ramp_left, min(s.ramp_right, cx))) - bot) <= 18 for s in self.slopes)
            )
            if has_floor:
                chosen = (cx, bot + 0.5)
                break
        if chosen is None:
            other.body.center_x, other.body.center_y = old_cx, old_cy
            self.banner_text = "No safe spot beside you to call partner!"
            self.banner_timer = 1.2
            return
        other.body.center_x, other.body.bottom = chosen
        other.body.change_x = 0
        other.body.change_y = 0
        other.on_slope = False
        other.slope_dir = None
        other.slope_vx = 0.0
        other.jumping = False
        other.coyote_timer = 0.0
        other.jump_buffer = 0.0
        other.shoot_buffer = 0.0
        other.attack_timer = 0.0
        other.grounded = True
        other.sync_visual()
        self.banner_text = f"{other.art.name} joined {ah.art.name}!"
        self.banner_timer = 1.2

    def show_toast(self, text, duration=2.0):
        self.toast_text = text
        self.toast_timer = duration

    def build_save_payload(self):
        return {
            "version": SAVE_VERSION,
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "difficulty": DIFFICULTY,
            "level_index": int(self.level_index),
            "score": int(self.score),
            "level_start_score": int(self.level_start_score),
            "lives": int(self.lives),
            "ammo": int(self.ammo),
            "active_index": int(self.active_index),
            "checkpoint": dict(self.checkpoint) if self.checkpoint else None,
            "opened_gate_xs": sorted(self.opened_gate_xs),
            "broken_doors": [list(p) for p in sorted(self.broken_doors)],
            "cleared_targets": [list(p) for p in sorted(self.cleared_targets)],
        }

    def save_game(self, reason="manual"):
        if self.game_over or self.won or self.out_of_lives:
            return False
        payload = self.build_save_payload()
        if write_save_file(payload):
            self.save_data = payload
            lvl_num = self.level_index + 1
            if reason == "checkpoint":
                self.show_toast(f"Checkpoint saved! (Lv {lvl_num})")
            elif reason == "level_start":
                self.show_toast(f"Progress saved: Lv {lvl_num}")
            else:
                label = "checkpoint" if self.checkpoint else "level start"
                self.show_toast(f"Game saved ({label}, Lv {lvl_num})")
            return True
        self.show_toast("Save failed (disk error)", duration=3.0)
        return False

    def continue_saved_game(self):
        data = read_save_file(DIFFICULTY_TABLE, len(LEVELS))
        if not data:
            self.save_data = None
            self.menu_focus = "new_game"
            self.show_toast("No valid save found")
            return
        self.save_data = data
        self.paused = False
        self.in_menu = False
        self.apply_difficulty(data["difficulty"], load_level_now=False)
        self.lives = data["lives"]

        lvl_idx = data["level_index"]
        cp = data.get("checkpoint")
        self.load_level(lvl_idx, data["level_start_score"], respawn=cp, reset_progress=True)

        # Restore saved live stats and opened gates / broken doors / hit targets
        self.score = data["score"]
        self.level_start_score = data["level_start_score"]
        self.ammo = data["ammo"]
        self.active_index = data["active_index"] if 0 <= data["active_index"] < len(self.heroes) else 0
        self.opened_gate_xs = set(data.get("opened_gate_xs", []))
        self.broken_doors = {tuple(p) for p in data.get("broken_doors", [])}
        self.cleared_targets = {tuple(p) for p in data.get("cleared_targets", [])}

        for gx in self.opened_gate_xs:
            for g in list(self.gates):
                if abs(g.center_x - gx) < TILE * 0.6:
                    g.remove_from_sprite_lists()
        for dx, dy in self.broken_doors:
            for d in list(self.cracked_doors):
                if abs(d.center_x - dx) < 8 and abs(d.center_y - dy) < 8:
                    d.remove_from_sprite_lists()
        for tx, ty in self.cleared_targets:
            for t in self.targets:
                if abs(t.center_x - tx) < 8 and abs(t.center_y - ty) < 8:
                    t.hit_done = True

        # Re-center camera cleanly on the active hero
        half_w, half_h = self.width / 2, self.height / 2
        p = self.active_hero.body
        self.world_camera.position = (
            min(max(p.center_x, half_w), max(half_w, self.world_width - half_w)),
            min(max(p.center_y, half_h), max(half_h, self.world_height - half_h)),
        )
        name = LEVEL_NAMES[lvl_idx] if lvl_idx < len(LEVEL_NAMES) else f"Level {lvl_idx + 1}"
        self.banner_text = f"Resumed Lv {lvl_idx + 1}: {name}"
        self.banner_timer = 1.6
        self.show_toast(f"Resumed {name}")

    def apply_difficulty(self, diff_key, load_level_now=True):
        global DIFFICULTY, SETTINGS, LIVES, ENEMY_SPEED, AMMO_PER_LEVEL, SHOOT_COOLDOWN, BRUTE_HP
        DIFFICULTY = diff_key
        SETTINGS = DIFFICULTY_TABLE[diff_key]
        LIVES = SETTINGS["lives"]
        ENEMY_SPEED = SETTINGS["enemy_speed"]
        AMMO_PER_LEVEL = SETTINGS["ammo"]
        SHOOT_COOLDOWN = SETTINGS["cooldown"]
        BRUTE_HP = SETTINGS["brute_hp"]
        if load_level_now:
            self.lives = LIVES
            self.paused = False
            self.in_menu = False
            self.load_level(0, 0)

    def _load_sky(self, path):
        if path not in self.sky_cache:
            try:
                self.sky_cache[path] = arcade.load_texture(path)
            except Exception:
                self.sky_cache[path] = arcade.load_texture(SKY_FILE)
        return self.sky_cache[path]

    # ---------- level loading ----------
    def load_level(self, index, score, respawn=None, reset_progress=False):
        self.level_index = index
        self.sky_theme = LEVEL_SKIES[index % len(LEVEL_SKIES)]
        self.sky = self._load_sky(self.sky_theme["file"])
        arcade.set_background_color(self.sky_theme["bg"])
        self.score = score
        self.level_start_score = score
        self.game_over = False
        self.out_of_lives = False
        self.ammo = AMMO_PER_LEVEL
        self.arrow_regen_timer = 0.0
        self.shoot_held = False
        self.won = False
        self.hitstop = 0.0
        self.shake_timer = 0.0
        self.banner_timer = BANNER_TIME
        name = LEVEL_NAMES[index] if index < len(LEVEL_NAMES) else ""
        self.banner_text = f"Level {index + 1}: {name}" if name else f"Level {index + 1}"
        self.checkpoint = respawn
        self.opened_gate_xs = set()
        self.broken_doors = set()
        self.cleared_targets = set()
        self.unlock_beams = []

        level = LEVELS[index]
        width = max(len(row) for row in level)
        level = [row.ljust(width) for row in level]

        self.walls = arcade.SpriteList(use_spatial_hash=True)
        self.ice_tiles = arcade.SpriteList(use_spatial_hash=True)
        self.slopes = arcade.SpriteList()
        self.ladders = arcade.SpriteList(use_spatial_hash=True)
        self.hazards = arcade.SpriteList(use_spatial_hash=True)
        self.crumble_platforms = arcade.SpriteList()
        self.moving_platforms = arcade.SpriteList()
        self.targets = arcade.SpriteList()
        self.gates = arcade.SpriteList()
        self.cracked_doors = arcade.SpriteList()
        self.coins = arcade.SpriteList(use_spatial_hash=True)
        self.extra_lives = arcade.SpriteList(use_spatial_hash=True)
        self.enemies = arcade.SpriteList()
        self.flags = arcade.SpriteList()
        self.checkpoints = arcade.SpriteList()
        self.hero_visuals = arcade.SpriteList()
        self.arrows = arcade.SpriteList()

        self.slide_particles = []
        level = clear_slide_overhangs(level)
        slope_map, consumed_slope_cells = detect_ice_slopes(level)

        start = (TILE * 2, TILE * 4)
        rows = len(level)
        for r, row in enumerate(level):
            for c, ch in enumerate(row):
                x = c * TILE + TILE / 2
                y = (rows - r - 1) * TILE + TILE / 2
                if ch == "#":
                    above = level[r - 1][c] if r > 0 else " "
                    tile = GRASS if above != "#" else DIRT
                    self.walls.append(arcade.Sprite(tile, scale=TILE_SCALE, center_x=x, center_y=y))
                elif ch == "H":
                    above = level[r - 1][c] if r > 0 else " "
                    tex = LADDER_TOP if above != "H" else LADDER
                    self.ladders.append(arcade.Sprite(tex, scale=TILE_SCALE, center_x=x, center_y=y))
                elif ch == "^":
                    self.hazards.append(arcade.Sprite(SPIKE, scale=TILE_SCALE, center_x=x, center_y=y - 10))
                elif ch == "I":
                    if (r, c) in consumed_slope_cells:
                        continue
                    elif (r, c) in slope_map:
                        s_dir, w_tiles = slope_map[(r, c)]
                        sx = x + (TILE / 2 if w_tiles == 2 else 0)
                        self.slopes.append(IceSlope(sx, y, direction=s_dir, width_tiles=w_tiles))
                    else:
                        above = level[r - 1][c] if r > 0 else " "
                        tex = SNOW_FILL if above in ("I", "#") else SNOW_GROUND
                        tile = arcade.Sprite(tex, scale=TILE_SCALE, center_x=x, center_y=y)
                        self.ice_tiles.append(tile)
                        self.walls.append(tile)
                elif ch == "=":
                    plat = CrumblePlatform(x, y)
                    self.crumble_platforms.append(plat)
                    self.walls.append(plat)
                elif ch == "M":
                    plat = MovingPlatform(x, y, axis="x", dist=TILE * 2.5, speed=MOVING_SPEED)
                    plat.grid_rc = (r, c)
                    self.moving_platforms.append(plat)
                elif ch == "V":
                    plat = MovingPlatform(x, y, axis="y", dist=TILE * 2.5, speed=MOVING_SPEED)
                    plat.grid_rc = (r, c)
                    self.moving_platforms.append(plat)
                elif ch == "T":
                    self.targets.append(Target(x, y))
                elif ch == "G":
                    gate = Gate(x, y)
                    self.gates.append(gate)
                    self.walls.append(gate)
                elif ch == "D":
                    door = CrackedDoor(x, y)
                    self.cracked_doors.append(door)
                    self.walls.append(door)
                elif ch == "o":
                    self.coins.append(arcade.Sprite(COIN, scale=0.3, center_x=x, center_y=y))
                elif ch == "E":
                    self.enemies.append(Enemy(x, y - TILE / 2))
                elif ch == "B":
                    self.enemies.append(Brute(x, y - TILE / 2))
                elif ch == "Z":
                    self.enemies.append(FrostBat(x, y))
                elif ch == "F":
                    self.flags.append(Flag(x, y - TILE / 2))
                elif ch == "C":
                    self.checkpoints.append(Checkpoint(x, y - TILE / 2))
                elif ch == "P":
                    start = (x, y)

        # Track any auto-added solid tiles (no longer sealing G/D columns with permanent unopenable walls)
        sealed_coords = set()

        # Clamp MovingPlatform (M & V) travel bounds against static walls (incl. sealed columns)
        # keeping TILE + 4 px of headroom beneath ceilings for vertical lifts.
        for mp in self.moving_platforms:
            mr, mc = mp.grid_rc
            if mp.axis == "x":
                # Search left/right along row mr for static blockers
                wall_left_x = -TILE
                for cc in range(mc - 1, -1, -1):
                    if level[mr][cc] in ("#", "I", "G", "D") or (mr, cc) in sealed_coords:
                        wall_left_x = (cc + 1) * TILE
                        break
                wall_right_x = (width + 1) * TILE
                for cc in range(mc + 1, width):
                    if level[mr][cc] in ("#", "I", "G", "D") or (mr, cc) in sealed_coords:
                        wall_right_x = cc * TILE
                        break
                if wall_left_x >= 0:
                    mp.boundary_left = max(mp.boundary_left, wall_left_x + 1)
                if wall_right_x <= width * TILE:
                    mp.boundary_right = min(mp.boundary_right, wall_right_x - 1)
                if mp.boundary_right - mp.boundary_left <= TILE:
                    mp.change_x = 0
            else:
                # Vertical platform: clamp top to leave TILE + 4 px headroom beneath ceiling tiles
                ceil_bottom = (rows + 2) * TILE
                for rr in range(mr - 1, -1, -1):
                    if level[rr][mc] in ("#", "I", "G", "D") or (rr, mc) in sealed_coords:
                        ceil_bottom = (rows - rr - 1) * TILE
                        break
                floor_top = -TILE * 2
                for rr in range(mr + 1, rows):
                    if level[rr][mc] in ("#", "I", "G", "D") or (rr, mc) in sealed_coords:
                        floor_top = (rows - rr) * TILE
                        break
                max_top = ceil_bottom - (TILE + 4)
                min_bottom = floor_top + 2
                mp.boundary_top = min(mp.boundary_top, max(mp.origin_y + TILE / 2, max_top))
                mp.boundary_bottom = max(mp.boundary_bottom, min(mp.origin_y - TILE / 2, min_bottom))
                if mp.boundary_top - mp.boundary_bottom <= TILE:
                    mp.change_y = 0

        # Ensure every checkpoint has basalt support underneath cols c and c+1 when suspended over air
        for r, row in enumerate(level):
            for c, ch in enumerate(row):
                if ch == "C":
                    for cc in (c, c + 1):
                        if cc < width and r + 1 < rows:
                            below1 = level[r + 1][cc]
                            below2 = level[r + 2][cc] if r + 2 < rows else "#"
                            if below1 in (" ", "o") and below2 in (" ", "o") and (r + 1, cc) not in sealed_coords:
                                bx = cc * TILE + TILE / 2
                                by = (rows - (r + 1) - 1) * TILE + TILE / 2
                                support = arcade.Sprite(GRASS, scale=TILE_SCALE, center_x=bx, center_y=by)
                                self.walls.append(support)
                                sealed_coords.add((r + 1, cc))

        # Place rare Yellow Cake extra-life pickups (2 on Easy, 1 on Normal/Hard)
        # replacing evenly-spaced snowflakes in the middle/later part of each level.
        extra_count = SETTINGS.get("extra_lives", 1)
        if len(self.coins) > 4 and extra_count > 0:
            sorted_coins = sorted(self.coins, key=lambda c: c.center_x)
            # Pick candidate indices in the 30%–85% range of the level so they feel rewarding
            n = len(sorted_coins)
            indices = [int(n * (0.35 + 0.45 * (i / max(1, extra_count - 1)))) if extra_count > 1 else int(n * 0.55)
                       for i in range(extra_count)]
            for idx in indices:
                target_coin = sorted_coins[min(idx, n - 1)]
                life_sprite = arcade.Sprite(
                    EXTRA_LIFE_SPRITE,
                    scale=0.36,
                    center_x=target_coin.center_x,
                    center_y=target_coin.center_y + 4,
                )
                self.extra_lives.append(life_sprite)
                target_coin.remove_from_sprite_lists()

        # Spawn BOTH heroes side-by-side at the start!
        ben = Hero("ben", self.art["ben"], start[0], start[1], self.walls, self.ladders, self.moving_platforms)
        alice = Hero("alice", self.art["alice"], start[0] + TILE * 0.9, start[1], self.walls, self.ladders, self.moving_platforms)
        self.heroes = [ben, alice]
        self.hero_visuals.append(ben.visual)
        self.hero_visuals.append(alice.visual)
        self.active_index = 0

        self.world_width = width * TILE
        self.world_height = rows * TILE
        if respawn:
            for i, h in enumerate(self.heroes):
                h.body.center_x = respawn["x"] + (i * TILE * 0.8)
                h.body.bottom = respawn["bottom"] + 1
                if arcade.check_for_collision_with_list(h.body, self.walls):
                    h.body.center_x = respawn["x"]
                h.body.change_x = 0
                h.body.change_y = 0
                h.on_slope = False
                h.slope_dir = None
                h.slope_vx = 0.0
                h.jumping = False
                h.coyote_timer = 0.0
                h.jump_buffer = 0.0
                h.shoot_buffer = 0.0
                h.attack_timer = 0.0
                h.grounded = False
                h.sync_visual()
                self._unstick_hero(h)
            self.score = respawn["score"]
            self.ammo = respawn["ammo"]
            for sprites in (self.coins, self.extra_lives, self.enemies):
                for sprite in list(sprites):
                    if sprite.center_x < respawn["x"] - TILE / 2:
                        sprite.remove_from_sprite_lists()
            for cp in self.checkpoints:
                if cp.center_x <= respawn["x"] + 1:
                    cp.active = True
                    cp.animate(0)
            self.banner_text = "Try again!"
            self.banner_timer = 1.2

        half_w, half_h = self.width / 2, self.height / 2
        p = self.active_hero.body
        self.world_camera.position = (
            min(max(p.center_x, half_w), max(half_w, self.world_width - half_w)),
            min(max(p.center_y, half_h), max(half_h, self.world_height - half_h)),
        )

    # ---------- drawing ----------
    def on_draw(self):
        self.clear()
        self.gui_camera.use()
        self.draw_sky()
        if self.in_menu:
            self.draw_menu()
            self.draw_toast()
            return
        self.world_camera.use()
        self.hazards.draw()
        self.walls.draw()
        # Add sparkling frost-crystal slide edges on every ice tile so diagonal slides look distinct
        for ice in self.ice_tiles:
            arcade.draw_line(ice.left + 2, ice.top - 2, ice.right - 2, ice.top - 2, (220, 248, 255, 220), 3)
            arcade.draw_line(ice.left + 4, ice.top - 8, ice.left + 12, ice.bottom + 8, (160, 225, 255, 160), 2)
        self.slopes.draw()
        for slope in self.slopes:
            slope.draw_fallback_triangle()
        self.moving_platforms.draw()
        self.ladders.draw()
        self.coins.draw()
        self.extra_lives.draw()
        self.flags.draw()
        self.checkpoints.draw()
        for t in self.targets:
            t.draw_rings()
        # Draw crack lines on Alice-only doors so they stand out visually
        for d in self.cracked_doors:
            arcade.draw_line(d.left + 8, d.top - 4, d.center_x, d.center_y, (45, 25, 15, 255), 3)
            arcade.draw_line(d.center_x, d.center_y, d.right - 8, d.bottom + 6, (45, 25, 15, 255), 3)
            arcade.draw_line(d.center_x, d.center_y, d.left + 10, d.bottom + 12, (45, 25, 15, 255), 2)
        self.enemies.draw()
        self.arrows.draw()
        for enemy in self.enemies:
            if isinstance(enemy, Brute):
                bar_w = 44
                left = enemy.center_x - bar_w / 2
                top = enemy.top + 4
                arcade.draw_rect_filled(arcade.LBWH(left - 1.5, top - 1.5, bar_w + 3, 9), (16, 12, 24, 230))
                frac = max(0.0, enemy.hp / enemy.max_hp)
                color = (110, 235, 240, 255) if frac > 0.5 else (255, 190, 70, 255) if frac > 0.25 else (240, 80, 80, 255)
                arcade.draw_rect_filled(arcade.LBWH(left, top, bar_w * frac, 6), color)

        for beam in self.unlock_beams:
            frac = max(0.0, min(1.0, beam["timer"] / beam["max_timer"]))
            outer_a = int(170 * frac)
            inner_a = int(255 * frac)
            arcade.draw_line(beam["x1"], beam["y1"], beam["x2"], beam["y2"], (90, 230, 255, outer_a), 9)
            arcade.draw_line(beam["x1"], beam["y1"], beam["x2"], beam["y2"], (255, 245, 195, inner_a), 3)
            ring_r = 16 + (1.0 - frac) * 44
            arcade.draw_circle_outline(beam["x2"], beam["y2"], ring_r, (110, 240, 255, inner_a), border_width=3)

        self.hero_visuals.draw()
        for pt in self.slide_particles:
            alpha = max(0, min(255, int(220 * (pt["life"] / pt["max_life"]))))
            arcade.draw_circle_filled(pt["x"], pt["y"], pt["r"], (215, 246, 255, alpha))

        # Draw a crisp golden pointer triangle above the ACTIVE hero
        ah = self.active_hero
        bob = math.sin(self.sky_time * 6.0) * 4.0
        px, py = ah.visual.center_x, ah.visual.top + 14 + bob
        arcade.draw_triangle_filled(px, py - 8, px - 8, py + 4, px + 8, py + 4, (255, 225, 90, 255))

        self.gui_camera.use()
        other = self.heroes[(self.active_index + 1) % 2]
        ammo_label = f"Arrows: {self.ammo}"
        if self.ammo == 0:
            rem = max(0.0, ARROW_REGEN_TIME - self.arrow_regen_timer)
            ammo_label = f"Arrows: 0 ({rem:.1f}s)"
        self.hud_text.text = (
            f"Level {self.level_index + 1}/{len(LEVELS)}   "
            f"Score: {self.score}   Lives: {self.lives}   "
            f"{ammo_label}   "
            f"[{ah.art.name} active | TAB -> {other.art.name}]"
        )
        self.hud_text.draw()
        self.hint_text.draw()

        message = None
        if self.won:
            message = f"You win!  Score: {self.score}  -  press R"
        elif self.game_over:
            if self.out_of_lives:
                message = "Out of lives - press R to start over"
            else:
                word = "life" if self.lives == 1 else "lives"
                message = f"Ouch! {self.lives} {word} left - press R"
        elif self.banner_timer > 0:
            message = self.banner_text
        if message and not self.paused:
            self.message_text.text = message
            self.message_text.draw()

        if self.paused:
            self.draw_pause_overlay()
        self.draw_toast()

    def _difficulty_stat_lines(self, info):
        return [
            f"{info['lives']} lives  •  {info['ammo']} arrows",
            f"{info['brute_hp']}-HP brutes  •  {info['extra_lives']} yellow cake",
            f"Enemy speed {info['enemy_speed']}x",
        ]

    def draw_menu(self):
        cx = SCREEN_WIDTH / 2
        self.menu_rects = {}

        # Ambient bobbing FrostBat silhouettes behind the frosted panel
        for bat in self.menu_bats:
            bx = bat["x"]
            by = bat["y"] + math.sin(self.sky_time * 3.0 + bat["phase"]) * 9.0
            wing = math.sin(self.sky_time * 9.5 + bat["phase"]) * 9.0
            s = bat["scale"]
            arcade.draw_triangle_filled(bx, by, bx - 24 * s, by + wing * s, bx - 8 * s, by - 6 * s, (120, 198, 245, 95))
            arcade.draw_triangle_filled(bx, by, bx + 24 * s, by + wing * s, bx + 8 * s, by - 6 * s, (120, 198, 245, 95))
            arcade.draw_circle_filled(bx, by, 4 * s, (165, 225, 255, 125))

        # Main frosted glass splash panel
        panel_w, panel_h = 840, 505
        p_left = cx - panel_w / 2
        p_bottom = 92
        arcade.draw_rect_filled(arcade.LBWH(p_left, p_bottom, panel_w, panel_h), (6, 13, 30, 182))
        arcade.draw_rect_outline(arcade.LBWH(p_left, p_bottom, panel_w, panel_h), (112, 186, 238, 175), border_width=2)

        # Crisp layered title & subtitle
        arcade.draw_text(
            "BEN & ALICE", cx + 3, 542, (0, 118, 188, 135), 52,
            anchor_x="center", anchor_y="center", bold=True,
        )
        arcade.draw_text(
            "BEN & ALICE", cx, 545, TEXT_COLOR, 52,
            anchor_x="center", anchor_y="center", bold=True,
        )
        arcade.draw_text(
            f"Tag-Team Basalt Platformer  •  {len(LEVELS)} Levels: {LEVEL_NAMES[0]} to {LEVEL_NAMES[-1]}",
            cx, 498, UI_MUTED, 14, anchor_x="center", anchor_y="center",
        )

        # Hero role badges
        for bx, label, accent in (
            (cx - 150, "BEN  •  Archer  (Targets T)", UI_CYAN),
            (cx + 150, "ALICE  •  Swordfighter  (Doors D)", UI_AMBER),
        ):
            rw, rh = 270, 28
            arcade.draw_rect_filled(arcade.LBWH(bx - rw / 2, 452, rw, rh), (12, 22, 44, 210))
            arcade.draw_rect_outline(arcade.LBWH(bx - rw / 2, 452, rw, rh), (*accent, 155), border_width=1.5)
            arcade.draw_text(label, bx, 466, TEXT_COLOR, 12, anchor_x="center", anchor_y="center")

        # Side-by-side Difficulty selector cards
        arcade.draw_text(
            "SELECT DIFFICULTY", cx, 424, UI_MUTED, 11,
            anchor_x="center", anchor_y="center", bold=True,
        )
        card_w, card_h, gap = 242, 116, 20
        total_w = len(DIFFICULTY_ORDER) * card_w + (len(DIFFICULTY_ORDER) - 1) * gap
        start_x = cx - total_w / 2
        base_y = 288
        for i, key in enumerate(DIFFICULTY_ORDER):
            info = DIFFICULTY_TABLE[key]
            left = start_x + i * (card_w + gap)
            selected = (i == self.menu_index)
            hovered = (self.menu_hover == f"diff_{key}")
            y = base_y + (5 if selected else 0)
            rect = (left, y, card_w, card_h)
            self.menu_rects[f"diff_{key}"] = rect

            fill = UI_CARD_ACTIVE if selected else (UI_CARD_HOVER if hovered else UI_CARD)
            border = UI_GOLD if selected else ((140, 205, 245, 220) if hovered else (76, 112, 158, 165))
            arcade.draw_rect_filled(arcade.LBWH(*rect), fill)
            arcade.draw_rect_outline(arcade.LBWH(*rect), border, border_width=3 if selected else 1.5)

            mid_x = left + card_w / 2
            arcade.draw_text(
                f"{i + 1}. {info['label'].upper()}", mid_x, y + card_h - 24,
                UI_GOLD if selected else TEXT_COLOR, 17,
                anchor_x="center", anchor_y="center", bold=True,
            )
            for li, line in enumerate(self._difficulty_stat_lines(info)):
                arcade.draw_text(
                    line, mid_x, y + card_h - 54 - li * 21,
                    TEXT_COLOR if selected else UI_MUTED, 11,
                    anchor_x="center", anchor_y="center",
                )

        # Action buttons: CONTINUE GAME (when save exists) + NEW GAME
        btn_y, btn_h = 186, 68
        if self.save_data is not None:
            cont_rect = (cx - 320, btn_y, 370, btn_h)
            new_rect = (cx + 70, btn_y, 250, btn_h)
            self.menu_rects["continue"] = cont_rect
            self.menu_rects["new_game"] = new_rect

            c_active = (self.menu_focus == "continue" or self.menu_hover == "continue")
            arcade.draw_rect_filled(
                arcade.LBWH(*cont_rect),
                (24, 92, 134, 245) if c_active else (16, 56, 88, 225),
            )
            arcade.draw_rect_outline(
                arcade.LBWH(*cont_rect),
                UI_GOLD if c_active else UI_CYAN,
                border_width=3 if c_active else 1.5,
            )
            c_mid = cont_rect[0] + cont_rect[2] / 2
            arcade.draw_text(
                "CONTINUE GAME", c_mid, btn_y + 44,
                TEXT_COLOR, 18, anchor_x="center", anchor_y="center", bold=True,
            )
            lvl_idx = self.save_data["level_index"]
            lvl_name = LEVEL_NAMES[lvl_idx] if lvl_idx < len(LEVEL_NAMES) else f"Level {lvl_idx + 1}"
            d_label = DIFFICULTY_TABLE[self.save_data["difficulty"]]["label"]
            arcade.draw_text(
                f"Lv {lvl_idx + 1}: {lvl_name}  •  {d_label}",
                c_mid, btn_y + 20, UI_GOLD, 11, anchor_x="center", anchor_y="center",
            )

            # Save metadata + two-tap Clear Save button
            meta = (
                f"Score {self.save_data['score']}  •  "
                f"Lives {self.save_data['lives']}  •  "
                f"Arrows {self.save_data['ammo']}  •  "
                f"Saved {self.save_data['saved_at']}"
            )
            arcade.draw_text(meta, cx, 156, UI_MUTED, 11, anchor_x="center", anchor_y="center")

            del_w, del_h = 220, 26
            del_rect = (cx - del_w / 2, 118, del_w, del_h)
            self.menu_rects["clear_save"] = del_rect
            confirming = self.confirm_delete_timer > 0
            del_hover = (self.menu_hover == "clear_save")
            arcade.draw_rect_filled(
                arcade.LBWH(*del_rect),
                (118, 42, 46, 225) if confirming else ((36, 48, 76, 220) if del_hover else (14, 24, 44, 185)),
            )
            arcade.draw_rect_outline(
                arcade.LBWH(*del_rect),
                UI_GOLD if confirming else (112, 142, 178, 160),
                border_width=1.5 if (confirming or del_hover) else 1,
            )
            arcade.draw_text(
                "Click / Delete again to confirm" if confirming else "Clear Saved Game  (Delete)",
                cx, 131,
                UI_GOLD if confirming else UI_MUTED, 10,
                anchor_x="center", anchor_y="center",
            )
        else:
            new_rect = (cx - 165, btn_y, 330, btn_h)
            self.menu_rects["new_game"] = new_rect
            arcade.draw_text(
                "No saved game yet  —  press F5 in-game to save",
                cx, 145, (128, 158, 192), 11, anchor_x="center", anchor_y="center",
            )

        n_active = (self.menu_focus == "new_game" or self.menu_hover == "new_game")
        arcade.draw_rect_filled(
            arcade.LBWH(*new_rect),
            (32, 74, 128, 245) if n_active else (18, 36, 70, 225),
        )
        arcade.draw_rect_outline(
            arcade.LBWH(*new_rect),
            UI_GOLD if (n_active and self.save_data is None) else (UI_CYAN if n_active else (96, 136, 182)),
            border_width=3 if n_active else 1.5,
        )
        arcade.draw_text(
            "NEW GAME", new_rect[0] + new_rect[2] / 2, btn_y + btn_h / 2,
            TEXT_COLOR, 18, anchor_x="center", anchor_y="center", bold=True,
        )

        # Bottom controls legend bar
        bar_rect = (40, 20, SCREEN_WIDTH - 80, 48)
        arcade.draw_rect_filled(arcade.LBWH(*bar_rect), (8, 16, 36, 225))
        arcade.draw_rect_outline(arcade.LBWH(*bar_rect), (74, 114, 164, 160), border_width=1)
        arcade.draw_text(
            "A/D or ←/→: Move   |   Space/W: Jump   |   F/X: Attack   |   "
            "Tab/Q: Switch   |   E: Call Partner   |   F5: Save   |   P/Esc: Pause   |   R: Checkpoint",
            cx, 44, UI_MUTED, 11, anchor_x="center", anchor_y="center",
        )

    def draw_pause_overlay(self):
        cx = SCREEN_WIDTH / 2
        cy = SCREEN_HEIGHT / 2
        arcade.draw_rect_filled(arcade.LBWH(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT), (4, 6, 18, 175))
        pw, ph = 390, 340
        p_left, p_bottom = cx - pw / 2, cy - ph / 2
        arcade.draw_rect_filled(arcade.LBWH(p_left, p_bottom, pw, ph), (10, 20, 44, 248))
        arcade.draw_rect_outline(arcade.LBWH(p_left, p_bottom, pw, ph), UI_CYAN, border_width=2)
        arcade.draw_text("PAUSED", cx, p_bottom + ph - 42, TEXT_COLOR, 28, anchor_x="center", anchor_y="center", bold=True)

        self.pause_rects = {}
        items = [
            ("resume", "Resume  (Esc / P)"),
            ("save", "Save Game  (F5)"),
            ("restart", "Restart Checkpoint  (R)"),
            ("menu", "Save & Main Menu  (M)"),
        ]
        for i, (key, label) in enumerate(items):
            bw, bh = 290, 46
            bx = cx - bw / 2
            by = p_bottom + ph - 118 - i * 58
            rect = (bx, by, bw, bh)
            self.pause_rects[key] = rect
            hovered = (self.pause_hover == key)
            arcade.draw_rect_filled(
                arcade.LBWH(*rect),
                (34, 68, 116, 245) if hovered else (20, 38, 72, 230),
            )
            arcade.draw_rect_outline(
                arcade.LBWH(*rect),
                UI_GOLD if hovered else (108, 178, 232),
                border_width=2 if hovered else 1.5,
            )
            arcade.draw_text(label, cx, by + bh / 2, TEXT_COLOR, 14, anchor_x="center", anchor_y="center")

    def draw_toast(self):
        if self.toast_timer <= 0 or not self.toast_text:
            return
        alpha = int(min(1.0, self.toast_timer / 0.5) * 235)
        cx = SCREEN_WIDTH / 2
        tw, th = 310, 38
        rect = (cx - tw / 2, SCREEN_HEIGHT - 84, tw, th)
        arcade.draw_rect_filled(arcade.LBWH(*rect), (12, 42, 74, alpha))
        arcade.draw_rect_outline(arcade.LBWH(*rect), (*UI_CYAN, alpha), border_width=1.5)
        arcade.draw_text(
            self.toast_text, cx, SCREEN_HEIGHT - 65, (*TEXT_COLOR, alpha), 13,
            anchor_x="center", anchor_y="center", bold=True,
        )


    def draw_sky(self):
        cam_x, cam_y = self.world_camera.position
        left = -((cam_x * SKY_PARALLAX) % SKY_W)
        slack = SKY_H - self.height
        bottom = max(-slack, min(0.0, -slack / 2 - (cam_y - self.height / 2) * 0.05))
        theme = self.sky_theme
        motif = theme["motif"]
        tint = arcade.types.Color(*theme["tint"])
        sr, sg, sb = theme["stars"]
        hr, hg, hb = theme["horizon"]
        ar, ag, ab = theme["accent"]
        mr, mg, mb = theme["moon"]

        # 1. Tinted starry sky texture + twinkling stars
        for offset in (left, left + SKY_W):
            arcade.draw_texture_rect(
                self.sky, arcade.LBWH(offset, bottom, SKY_W, SKY_H), color=tint
            )
            for tx, ty, phase, speed in self.twinkles:
                glow = 0.5 + 0.5 * math.sin(self.sky_time * speed + phase)
                x = offset + tx
                if 0 <= x <= self.width:
                    y = bottom + ty
                    arcade.draw_circle_filled(x, y, 2.6 + 1.6 * glow, (sr, sg, sb, int(30 * glow)))
                    arcade.draw_circle_filled(x, y, 0.8 + 0.9 * glow, (sr, sg, sb, int(70 + 185 * glow)))

        # 2. Atmospheric horizon glow band unique to each level
        arcade.draw_rect_filled(arcade.LBWH(0, 0, self.width, 250), (hr, hg, hb, 95))
        arcade.draw_rect_filled(arcade.LBWH(0, 0, self.width, 130), (ar, ag, ab, 32))

        # 3. Celestial feature (distinct per level)
        if motif == "frostfield":
            # Large crisp full moon on the upper right
            arcade.draw_circle_filled(810, 505, 86, (mr, mg, mb, 28))
            arcade.draw_circle_filled(810, 505, 56, (mr, mg, mb, 60))
            arcade.draw_circle_filled(810, 505, 42, (mr, mg, mb, 235))
        elif motif == "obsidian":
            # Eerie crescent moon
            arcade.draw_circle_filled(240, 500, 52, (ar, ag, ab, 35))
            arcade.draw_circle_filled(240, 500, 36, (mr, mg, mb, 220))
            arcade.draw_circle_filled(254, 510, 32, (*theme["bg"], 255))
        elif motif == "glacier":
            # Flowing icy cyan aurora ribbons across the upper sky
            for band in range(3):
                pts = []
                for i in range(0, self.width + 80, 80):
                    wy = 460 + band * 42 + math.sin(i * 0.008 + self.sky_time * 0.6 + band * 1.4) * 28
                    pts.append((i, wy))
                for i in range(len(pts) - 1):
                    x1, y1 = pts[i]
                    x2, y2 = pts[i + 1]
                    alpha = 60 - band * 14
                    arcade.draw_line(x1, y1, x2, y2, (ar, ag, ab, alpha), 18)
        elif motif == "shatter":
            # Distant glowing violet eclipse ring
            arcade.draw_circle_filled(760, 495, 76, (ar, ag, ab, 30))
            arcade.draw_circle_outline(760, 495, 46, (ar, ag, ab, 210), border_width=6)
            arcade.draw_circle_filled(760, 495, 42, (*theme["bg"], 235))
        elif motif == "throne":
            # Dramatic golden storm halo behind the central monolith
            arcade.draw_circle_filled(self.width / 2, 410, 140, (ar, ag, ab, 22))
            arcade.draw_circle_filled(self.width / 2, 410, 85, (ar, ag, ab, 38))

        # 4. Parallax distant basalt silhouettes (each level has its own skyline)
        px_far = -((cam_x * 0.08) % 600)
        far_col = (hr, hg, hb, 200)
        for rep in (px_far - 600, px_far, px_far + 600, px_far + 1200):
            if motif == "frostfield":
                # Rolling moonlit mountain ridges
                arcade.draw_triangle_filled(rep + 0, 0, rep + 190, 210, rep + 380, 0, far_col)
                arcade.draw_triangle_filled(rep + 260, 0, rep + 450, 250, rep + 640, 0, far_col)
            elif motif == "highlands":
                # Tall jagged basalt spires
                for sx, sh, sw in ((40, 270, 90), (190, 320, 110), (360, 230, 85), (490, 290, 100)):
                    arcade.draw_triangle_filled(rep + sx - sw / 2, 0, rep + sx, sh, rep + sx + sw / 2, 0, far_col)
            elif motif == "obsidian":
                # Hexagonal / rectangular stepped basalt columns
                for cx, ch, cw in ((60, 220, 52), (140, 300, 44), (250, 190, 60), (360, 330, 50), (470, 250, 56)):
                    arcade.draw_rect_filled(arcade.LBWH(rep + cx, 0, cw, ch), far_col)
                    arcade.draw_line(rep + cx, ch, rep + cx + cw, ch, (ar, ag, ab, 90), 2)
            elif motif == "glacier":
                # Sharp crystalline ice peaks
                for gx, gh, gw in ((50, 290, 120), (220, 350, 150), (420, 270, 130)):
                    arcade.draw_triangle_filled(rep + gx - gw / 2, 0, rep + gx, gh, rep + gx + gw / 2, 0, far_col)
                    arcade.draw_line(rep + gx, gh, rep + gx + gw * 0.15, gh * 0.45, (ar, ag, ab, 75), 3)
            elif motif == "shatter":
                # Broken floating basalt shards hovering above the horizon
                for fx, fy, fw, fh in ((80, 190, 48, 95), (210, 270, 36, 70), (360, 210, 56, 110), (500, 290, 40, 80)):
                    bob = math.sin(self.sky_time * 1.1 + fx * 0.05) * 6
                    arcade.draw_triangle_filled(rep + fx - fw / 2, fy + bob, rep + fx, fy + fh + bob, rep + fx + fw / 2, fy + bob, far_col)
                    arcade.draw_triangle_filled(rep + fx - fw / 2, fy + bob, rep + fx, fy - fh * 0.45 + bob, rep + fx + fw / 2, fy + bob, (ar, ag, ab, 55))
            elif motif == "throne":
                # Grand twin monoliths framing the horizon
                for mx, mh, mw in ((110, 330, 74), (420, 360, 86)):
                    arcade.draw_rect_filled(arcade.LBWH(rep + mx, 0, mw, mh), far_col)
                    arcade.draw_rect_outline(arcade.LBWH(rep + mx, 0, mw, mh), (ar, ag, ab, 70), border_width=2)

        # 5. Subtle drifting snow / frost / ash motes matching the level palette
        for mx, my, rad, spd, phase in self.bg_motes:
            if motif in ("shatter", "throne"):
                dy = (my + self.sky_time * spd * 0.6) % self.height   # rising embers/shards
            else:
                dy = (my - self.sky_time * spd * 0.6) % self.height   # falling snow/frost
            dx = (mx + math.sin(self.sky_time * 0.8 + phase) * 20) % self.width
            arcade.draw_circle_filled(dx, dy, rad, (ar, ag, ab, 85))

    # ---------- helpers ----------
    def trigger_impact(self, hitstop=HITSTOP_TIME, shake=SHAKE_TIME):
        self.hitstop = max(self.hitstop, hitstop)
        self.shake_timer = max(self.shake_timer, shake)

    def finish_level(self):
        if self.level_index + 1 < len(LEVELS):
            self.load_level(self.level_index + 1, self.score)
            self.save_game(reason="level_start")
        else:
            self.won = True
            delete_save_file()
            self.save_data = None
            self.show_toast("Victory! Save cleared.")

    def die(self):
        if self.game_over:
            return
        self.game_over = True
        self.lives -= 1
        self.out_of_lives = self.lives <= 0
        self.trigger_impact(hitstop=0.06, shake=0.22)

    def start_swing(self, hero):
        hero.attack_timer = SWORD_TIME
        hero.attack_hit = set()
        hero.shoot_cooldown = SWORD_COOLDOWN
        hero.shoot_buffer = 0

    def sword_hits(self, hero):
        elapsed = SWORD_TIME - hero.attack_timer
        if not (SWORD_ACTIVE[0] <= elapsed <= SWORD_ACTIVE[1]):
            return
        direction = -1 if hero.facing == 1 else 1
        a = hero.body.center_x - direction * 6
        b = hero.body.center_x + direction * SWORD_REACH
        left, right = min(a, b), max(a, b)
        bottom, top = hero.body.bottom - 8, hero.body.top + 16

        # Shatter the entire contiguous vertical Cracked Door (D) stack in one swing (Alice only!)
        for door in list(self.cracked_doors):
            if door.left < right and door.right > left and door.bottom < top and door.top > bottom:
                col_doors = sorted(
                    [d for d in self.cracked_doors if abs(d.center_x - door.center_x) < TILE * 0.6],
                    key=lambda d: d.center_y,
                )
                hit_idx = col_doors.index(door)
                stack = [door]
                for i in range(hit_idx - 1, -1, -1):
                    if abs(stack[0].center_y - col_doors[i].center_y) <= TILE * 1.15:
                        stack.insert(0, col_doors[i])
                    else:
                        break
                for i in range(hit_idx + 1, len(col_doors)):
                    if abs(col_doors[i].center_y - stack[-1].center_y) <= TILE * 1.15:
                        stack.append(col_doors[i])
                    else:
                        break
                for d in stack:
                    self.broken_doors.add((round(d.center_x, 1), round(d.center_y, 1)))
                    d.remove_from_sprite_lists()
                self.trigger_impact(hitstop=0.06, shake=0.18)
                self.banner_text = "Door shattered!"
                self.banner_timer = 1.0
                break

        # Targets (T) are Ben-only — Alice's sword bounces off with a hint!
        for t in self.targets:
            if not t.hit_done and t.left < right and t.right > left and t.bottom < top and t.top > bottom:
                self.banner_text = "Only Ben's arrow can hit Targets!"
                self.banner_timer = 1.2

        # Hit enemies
        for enemy in list(self.enemies):
            if enemy in hero.attack_hit:
                continue
            if enemy.left < right and enemy.right > left and enemy.bottom < top and enemy.top > bottom:
                hero.attack_hit.add(enemy)
                self.trigger_impact()
                if isinstance(enemy, Brute):
                    enemy.stun = SWORD_STUN
                    if enemy.hit(SWORD_DAMAGE):
                        enemy.remove_from_sprite_lists()
                        self.score += BRUTE_SCORE
                else:
                    enemy.remove_from_sprite_lists()
                    self.score += ARROW_SCORE

    def fire_arrow(self, hero):
        direction = -1 if hero.facing == 1 else 1
        arrow = Arrow(direction)
        arrow.center_x = hero.body.center_x + direction * 18
        arrow.center_y = hero.body.bottom + 24
        self.arrows.append(arrow)
        hero.shoot_pose_timer = SHOOT_POSE_TIME
        self.ammo -= 1

    # ---------- logic ----------
    def on_update(self, delta_time):
        delta_time = min(delta_time, 0.05)
        self.banner_timer -= delta_time
        self.sky_time += delta_time
        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - delta_time)
        if self.confirm_delete_timer > 0:
            self.confirm_delete_timer = max(0.0, self.confirm_delete_timer - delta_time)

        if self.in_menu:
            for bat in self.menu_bats:
                bat["x"] += bat["speed"] * delta_time
                if bat["x"] > SCREEN_WIDTH + 55:
                    bat["x"] = -55
                elif bat["x"] < -55:
                    bat["x"] = SCREEN_WIDTH + 55
            return

        if self.paused:
            return

        for flag in self.flags:
            flag.animate(delta_time)
        for cp in self.checkpoints:
            cp.animate(delta_time)

        if self.game_over or self.won:
            return

        if self.hitstop > 0:
            self.hitstop -= delta_time
            return

        ah = self.active_hero

        # Auto-refill 1 arrow if the quiver hits 0 so Ben can never softlock at a gate
        if self.ammo == 0:
            self.arrow_regen_timer += delta_time
            if self.arrow_regen_timer >= ARROW_REGEN_TIME:
                self.arrow_regen_timer = 0.0
                self.ammo = 1
                self.banner_text = "Quiver refilled (+1 arrow)"
                self.banner_timer = 1.1
        else:
            self.arrow_regen_timer = 0.0

        # Update snow-spray slide particles
        for pt in self.slide_particles:
            pt["x"] += pt["vx"]
            pt["y"] += pt["vy"]
            pt["vy"] -= 0.12
            pt["life"] -= delta_time
        self.slide_particles = [pt for pt in self.slide_particles if pt["life"] > 0]
        for beam in self.unlock_beams:
            beam["timer"] -= delta_time
        self.unlock_beams = [b for b in self.unlock_beams if b["timer"] > 0]

        # Update physics for BOTH heroes (so the waiting hero stands on platforms/slopes properly)
        for hero in self.heroes:
            was_on_slope = hero.on_slope
            climbing_ladder = hero.physics.is_on_ladder() and (self.up or self.down) if hero is ah else False
            jumped_this_frame = False

            if hero is ah:
                # Active hero: full player control + triangular slide acceleration + ice momentum + ladders
                foot_probe_l = (hero.body.left + 4, hero.body.bottom - 4)
                foot_probe_r = (hero.body.right - 4, hero.body.bottom - 4)
                on_flat_ice = hero.grounded and not hero.on_slope and bool(
                    arcade.get_sprites_at_point(foot_probe_l, self.ice_tiles)
                    or arcade.get_sprites_at_point(foot_probe_r, self.ice_tiles)
                )
                hero.on_ice = hero.on_slope or on_flat_ice

                if hero.on_slope and not climbing_ladder:
                    # Keep accumulated downhill speed and accelerate smoothly with gravity!
                    vx = hero.slope_vx
                    g_dir = 1.0 if hero.slope_dir == "right" else -1.0
                    vx += g_dir * SLIDE_ACCEL
                    if self.right and not self.left:
                        vx += SLIDE_BOOST if g_dir > 0 else -SLIDE_BRAKE
                    elif self.left and not self.right:
                        vx += -SLIDE_BOOST if g_dir < 0 else SLIDE_BRAKE
                    vx = max(-SLIDE_MAX_SPEED, min(SLIDE_MAX_SPEED, vx))
                    hero.body.change_x = vx
                    hero.slope_vx = vx
                elif on_flat_ice:
                    if self.left and not self.right:
                        if hero.body.change_x > -PLAYER_SPEED:
                            hero.body.change_x = max(-PLAYER_SPEED, hero.body.change_x - ICE_ACCEL)
                        else:
                            hero.body.change_x *= ICE_FRICTION
                    elif self.right and not self.left:
                        if hero.body.change_x < PLAYER_SPEED:
                            hero.body.change_x = min(PLAYER_SPEED, hero.body.change_x + ICE_ACCEL)
                        else:
                            hero.body.change_x *= ICE_FRICTION
                    else:
                        hero.body.change_x *= ICE_FRICTION
                        if abs(hero.body.change_x) < 0.08:
                            hero.body.change_x = 0
                else:
                    hero.body.change_x = 0
                    if self.left and not self.right:
                        hero.body.change_x = -PLAYER_SPEED
                    elif self.right and not self.left:
                        hero.body.change_x = PLAYER_SPEED

                if hero.physics.is_on_ladder():
                    hero.jumping = False
                    if self.up and not self.down:
                        hero.body.change_y = PLAYER_SPEED
                        head_probe = (hero.body.center_x, hero.body.top + 4)
                        if not arcade.get_sprites_at_point(head_probe, self.ladders):
                            ceiling_blocked = any(
                                arcade.get_sprites_at_point((px, hero.body.top + 8), self.walls)
                                for px in (hero.body.left + 2, hero.body.center_x, hero.body.right - 2)
                            )
                            hero.body.change_y = 0 if ceiling_blocked else JUMP_SPEED * 0.55
                        hero.on_slope = False
                        hero.slope_vx = 0.0
                    elif self.down and not self.up:
                        hero.body.change_y = -PLAYER_SPEED
                        hero.on_slope = False
                        hero.slope_vx = 0.0
                    else:
                        hero.body.change_y = 0

                if hero.grounded:
                    hero.coyote_timer = COYOTE_TIME
                else:
                    hero.coyote_timer -= delta_time
                hero.jump_buffer -= delta_time
                if hero.jump_buffer > 0 and (hero.coyote_timer > 0 or hero.physics.is_on_ladder()):
                    hero.body.change_y = JUMP_SPEED
                    hero.jump_buffer = 0
                    hero.coyote_timer = 0
                    hero.jumping = True
                    hero.on_slope = False
                    hero.slope_dir = None
                    jumped_this_frame = True
                    # Give clean air speed when jumping off a slide
                    if was_on_slope:
                        hero.body.change_x = max(-PLAYER_SPEED * 1.4, min(PLAYER_SPEED * 1.4, hero.slope_vx))
                    hero.slope_vx = 0.0
            else:
                # Waiting hero stands still without sliding off the map or drifting down ladders
                hero.body.change_x = 0
                hero.slope_vx = 0.0
                if hero.physics.is_on_ladder():
                    hero.body.change_y = 0

            # Pre-move relief so sliding off a triangular ramp onto a flush flat tile never snags
            if hero.on_slope and not jumped_this_frame and not climbing_ladder and abs(hero.body.change_x) > 0.01:
                front_x = (hero.body.right + hero.body.change_x + 2) if hero.body.change_x > 0 else (hero.body.left + hero.body.change_x - 2)
                has_wall_overhead = bool(
                    arcade.get_sprites_at_point((front_x, hero.body.center_y), self.walls)
                    or arcade.get_sprites_at_point((front_x, hero.body.top + 4), self.walls)
                )
                if not has_wall_overhead:
                    for wall in arcade.get_sprites_at_point((front_x, hero.body.bottom + 4), self.walls):
                        if 0 <= wall.top - hero.body.bottom <= 18:
                            hero.body.bottom = wall.top + 0.5
                            break

            prev_bottom = hero.body.bottom
            hero.physics.update()
            self._unstick_hero(hero)
            if hero.body.left < 0:
                hero.body.left = 0
                if hero.body.change_x < 0:
                    hero.body.change_x = 0
            elif hero.body.right > self.world_width:
                hero.body.right = self.world_width
                if hero.body.change_x > 0:
                    hero.body.change_x = 0
            if hero.body.top > self.world_height:
                hero.body.top = self.world_height
                if hero.body.change_y > 0:
                    hero.body.change_y = 0
            if hero.body.change_y < -MAX_FALL_SPEED:
                hero.body.change_y = -MAX_FALL_SPEED

            on_wall_ground = hero.physics.can_jump() and hero.body.change_y <= 0

            # Smooth triangular icy slope detection & snapping (never wiped out by can_jump()!)
            strict_slope = None
            strict_sy = None
            pad_slope = None
            pad_sy = None
            if not jumped_this_frame and not climbing_ladder and hero.body.change_y <= 2.5:
                cx = hero.body.center_x
                bot = hero.body.bottom
                pad = 8.0
                tol_down = 28.0 if was_on_slope else 18.0
                tol_up = 20.0 if was_on_slope else 12.0
                for slope in self.slopes:
                    in_strict = slope.ramp_left <= cx <= slope.ramp_right
                    in_pad = (slope.ramp_left - pad) <= cx <= (slope.ramp_right + pad)
                    if not in_pad:
                        continue
                    # Sample right at cx (clamped into the slope's horizontal span)
                    sample_x = max(slope.ramp_left, min(slope.ramp_right, cx))
                    sy = slope.surface_y(sample_x)
                    # Don't teleport up onto the top of a slide when jumping from underneath
                    if not was_on_slope and prev_bottom < sy - 10.0:
                        continue
                    if (sy - tol_down) <= bot <= (sy + tol_up):
                        if in_strict:
                            if strict_sy is None or sy > strict_sy:
                                strict_sy = sy
                                strict_slope = slope
                        else:
                            if pad_sy is None or sy > pad_sy:
                                pad_sy = sy
                                pad_slope = slope
            best_slope = strict_slope if strict_slope is not None else pad_slope
            best_sy = strict_sy if strict_slope is not None else pad_sy
            # Release cleanly onto a flush flat floor once cx exits the slope's horizontal span
            if strict_slope is None and pad_slope is not None and was_on_slope and on_wall_ground and prev_bottom <= pad_sy + 2.0:
                best_slope = None
                best_sy = None

            if best_slope is not None:
                # If already firmly standing on a higher flat floor wall directly adjacent, don't pull down into slope
                if on_wall_ground and prev_bottom > best_sy + 14:
                    hero.on_slope = False
                    hero.slope_dir = None
                else:
                    head_y = best_sy + (hero.body.top - hero.body.bottom) - 2
                    snap_blocked = bool(
                        arcade.get_sprites_at_point((hero.body.center_x, head_y), self.walls)
                    )
                    if snap_blocked:
                        hero.on_slope = False
                        hero.slope_dir = None
                    else:
                        hero.body.bottom = best_sy
                        hero.body.change_y = 0
                    hero.on_slope = True
                    hero.slope_dir = best_slope.slope_dir
                    hero.on_ice = True
                    hero.jumping = False
                    if hero is ah:
                        # Kick off an immediate glide as soon as you touch the slope!
                        if not was_on_slope:
                            g_dir = 1.0 if best_slope.slope_dir == "right" else -1.0
                            hero.slope_vx = hero.body.change_x + g_dir * 0.6
                            hero.body.change_x = hero.slope_vx
                        # Spawn crisp sparkling snow-spray particles behind the sliding boots
                        if abs(hero.body.change_x) > 1.8 and random.random() < 0.65:
                            dir_sign = 1.0 if hero.body.change_x > 0 else -1.0
                            self.slide_particles.append(dict(
                                x=hero.body.center_x - dir_sign * 10,
                                y=hero.body.bottom + 3,
                                vx=-dir_sign * random.uniform(0.8, 2.4),
                                vy=random.uniform(1.0, 2.8),
                                r=random.uniform(2.0, 3.8),
                                life=0.32,
                                max_life=0.32,
                            ))
            else:
                hero.on_slope = False
                hero.slope_dir = None
                # Carry downhill slide momentum onto the flat ice floor at the bottom!
                if was_on_slope and on_wall_ground and hero is ah:
                    hero.body.change_x = hero.slope_vx * 0.92
                elif not was_on_slope:
                    hero.slope_vx = 0.0

            hero.grounded = on_wall_ground or hero.on_slope
            if hero.grounded:
                hero.jumping = False

            if hero is ah:
                # Hazards
                if arcade.check_for_collision_with_list(hero.body, self.hazards):
                    self.die()
                # Crumbling platforms
                for plat in self.crumble_platforms:
                    plat.step(delta_time, heroes=self.heroes)
                    if (plat.state == "solid" and hero.grounded
                            and abs(hero.body.center_x - plat.center_x) < TILE * 0.6
                            and abs(hero.body.bottom - plat.top) < 6):
                        plat.trigger()
                # Coins
                for coin in arcade.check_for_collision_with_list(hero.body, self.coins):
                    coin.remove_from_sprite_lists()
                    self.score += 10
                    self.ammo += ARROWS_PER_SNOWFLAKE
                # Rare Yellow Cake extra-life pickup
                for pickup in arcade.check_for_collision_with_list(hero.body, self.extra_lives):
                    pickup.remove_from_sprite_lists()
                    self.lives += 1
                    self.score += 100
                    self.banner_text = "+1 Extra Life!"
                    self.banner_timer = 1.4
                # Checkpoints
                for cp in self.checkpoints:
                    if (not cp.active and abs(hero.body.center_x - cp.center_x) < 50
                            and abs(hero.body.center_y - cp.center_y) < 70):
                        cp.active = True
                        self.checkpoint = dict(x=cp.center_x, bottom=cp.bottom,
                                               score=self.score, ammo=self.ammo)
                        self.banner_text = "Checkpoint!"
                        self.banner_timer = 1.4
                        self.save_game(reason="checkpoint")
                # Enemies
                for enemy in arcade.check_for_collision_with_list(hero.body, self.enemies):
                    if hero.body.change_y < 0 and prev_bottom >= enemy.top - 12:
                        self.trigger_impact()
                        if isinstance(enemy, Brute):
                            if enemy.stomp_cd <= 0:
                                enemy.stomp_cd = 0.5
                                if enemy.hit(1):
                                    enemy.remove_from_sprite_lists()
                                    self.score += BRUTE_SCORE
                        elif isinstance(enemy, FrostBat):
                            enemy.remove_from_sprite_lists()
                            self.score += BAT_SCORE
                        else:
                            enemy.remove_from_sprite_lists()
                            self.score += 50
                        hero.body.change_y = JUMP_SPEED * 0.6
                        hero.jumping = True
                    else:
                        self.die()
                # Fell off the world
                if hero.body.center_y < -200:
                    self.die()
                # Goal flag
                if not self.game_over and arcade.check_for_collision_with_list(hero.body, self.flags):
                    self.finish_level()
                    return

            hero.animate(delta_time, is_active=(hero is ah))

        # Enemies patrol & think relative to the ACTIVE hero
        for enemy in self.enemies:
            if isinstance(enemy, FrostBat):
                enemy.fly(delta_time)
                continue
            charging = False
            if isinstance(enemy, Brute):
                enemy.think(ah.body)
                charging = enemy.charging
            enemy.center_x += enemy.change_x
            if arcade.check_for_collision_with_list(enemy, self.walls):
                enemy.center_x -= enemy.change_x
                if not charging:
                    enemy.change_x *= -1
            else:
                direction = 1 if enemy.change_x > 0 else -1
                half = (enemy.right - enemy.left) / 2
                probe = (enemy.center_x + direction * (half + 2), enemy.bottom - 4)
                if not arcade.get_sprites_at_point(probe, self.walls):
                    if charging:
                        enemy.center_x -= enemy.change_x
                    else:
                        enemy.change_x *= -1
            enemy.animate(delta_time)

        # Attacking with the ACTIVE hero
        ah.shoot_cooldown -= delta_time
        ah.shoot_pose_timer -= delta_time
        ah.shoot_buffer -= delta_time
        wants_attack = self.shoot_held or ah.shoot_buffer > 0
        if ah.art.melee:
            ah.attack_timer = max(0.0, ah.attack_timer - delta_time)
            if wants_attack and ah.shoot_cooldown <= 0 and ah.attack_timer <= 0:
                self.start_swing(ah)
            if ah.attack_timer > 0:
                self.sword_hits(ah)
        elif wants_attack and ah.shoot_cooldown <= 0 and self.ammo > 0:
            self.fire_arrow(ah)
            ah.shoot_cooldown = SHOOT_COOLDOWN
            ah.shoot_buffer = 0

        # Arrows fly straight (sub-stepped in <=12 px chunks so they never tunnel targets/gates/doors)
        for arrow in list(self.arrows):
            total_step = ARROW_SPEED * delta_time * 60
            sub_steps = max(1, int(math.ceil(total_step / 12.0)))
            sub_dx = arrow.direction * (total_step / sub_steps)
            sub_dist = total_step / sub_steps
            removed = False
            for _ in range(sub_steps):
                arrow.center_x += sub_dx
                arrow.travelled += sub_dist
                # Check Archery Targets (Ben ONLY!) first so near-wall targets always register
                hit_t = arcade.check_for_collision_with_list(arrow, self.targets)
                if hit_t:
                    for t in hit_t:
                        if not t.hit_done:
                            t.hit_done = True
                            self.cleared_targets.add((round(t.center_x, 1), round(t.center_y, 1)))
                            self.trigger_impact(hitstop=0.05, shake=0.14)
                            self.score += 50
                            # Open the linked locked Gate column: closest unopened G strictly to the right
                            # (2D distance), falling back to the closest unopened G anywhere (2D distance).
                            if self.gates:
                                gate_cols_map = {}
                                for g in self.gates:
                                    key = next((k for k in gate_cols_map if abs(k - g.center_x) < TILE * 0.6), None)
                                    if key is None:
                                        key = g.center_x
                                        gate_cols_map[key] = []
                                    gate_cols_map[key].append(g)
                                col_info = []
                                for sprites in gate_cols_map.values():
                                    avg_x = sum(s.center_x for s in sprites) / len(sprites)
                                    avg_y = sum(s.center_y for s in sprites) / len(sprites)
                                    dist = math.hypot(avg_x - t.center_x, avg_y - t.center_y)
                                    col_info.append((avg_x, avg_y, dist, sprites))
                                right_cols = [c for c in col_info if c[0] > t.center_x]
                                gx, gy, _, g_sprites = (
                                    min(right_cols, key=lambda c: c[2])
                                    if right_cols
                                    else min(col_info, key=lambda c: c[2])
                                )
                                self.opened_gate_xs.add(round(gx, 1))
                                for g in g_sprites:
                                    g.remove_from_sprite_lists()
                                self.unlock_beams.append(dict(
                                    x1=t.center_x, y1=t.center_y,
                                    x2=gx, y2=gy,
                                    timer=1.0, max_timer=1.0,
                                ))
                                dx = gx - t.center_x
                                dy = gy - t.center_y
                                dir_parts = []
                                if dy > TILE * 1.5:
                                    dir_parts.append("above")
                                elif dy < -TILE * 1.5:
                                    dir_parts.append("below")
                                if dx > TILE * 1.5:
                                    dir_parts.append("right")
                                elif dx < -TILE * 1.5:
                                    dir_parts.append("left")
                                if dir_parts:
                                    self.banner_text = f"Target hit! Gate opened ({' & '.join(dir_parts)})!"
                                else:
                                    self.banner_text = "Target hit! Gate opened!"
                            else:
                                self.banner_text = "Target hit!"
                            self.banner_timer = 1.6
                    arrow.remove_from_sprite_lists()
                    removed = True
                    break
                # Cracked Doors (D) are Alice-only — Ben's arrows bounce off with a hint!
                hit_d = arcade.check_for_collision_with_list(arrow, self.cracked_doors)
                if hit_d:
                    self.banner_text = "Only Alice's sword can shatter Doors!"
                    self.banner_timer = 1.2
                    arrow.remove_from_sprite_lists()
                    removed = True
                    break
                if (arrow.travelled > ARROW_RANGE
                        or arrow.center_x < -50 or arrow.center_x > self.world_width + 50
                        or arcade.check_for_collision_with_list(arrow, self.walls)):
                    arrow.remove_from_sprite_lists()
                    removed = True
                    break
                hit = arcade.check_for_collision_with_list(arrow, self.enemies)
                if hit:
                    self.trigger_impact()
                    for enemy in hit:
                        if isinstance(enemy, Brute):
                            if enemy.hit(1):
                                enemy.remove_from_sprite_lists()
                                self.score += BRUTE_SCORE
                        else:
                            enemy.remove_from_sprite_lists()
                            self.score += ARROW_SCORE
                    arrow.remove_from_sprite_lists()
                    removed = True
                    break
            if removed:
                continue

        # Smooth camera follows the ACTIVE hero
        half_w, half_h = self.width / 2, self.height / 2
        target_x = min(max(ah.body.center_x, half_w), self.world_width - half_w)
        target_y = min(max(ah.body.center_y, half_h), self.world_height - half_h)
        if self.shake_timer > 0:
            self.shake_timer -= delta_time
            sx = random.uniform(-SHAKE_MAG, SHAKE_MAG)
            sy = random.uniform(-SHAKE_MAG, SHAKE_MAG)
        else:
            sx = sy = 0.0
        cam_pos = arcade.math.lerp_2d(self.world_camera.position, (target_x, target_y), CAMERA_LERP)
        self.world_camera.position = (cam_pos[0] + sx, cam_pos[1] + sy)

    # ---------- input ----------
    def _clear_save_with_confirm(self):
        if self.save_data is None:
            return
        if self.confirm_delete_timer > 0:
            delete_save_file()
            self.save_data = None
            self.confirm_delete_timer = 0.0
            self.menu_focus = "new_game"
            self.show_toast("Saved game cleared")
        else:
            self.confirm_delete_timer = 3.0

    def _reset_held_keys(self):
        self.left = self.right = self.up = self.down = self.shoot_held = False

    def _return_to_menu(self, save_first=True):
        if save_first and not self.game_over and not self.won and not self.out_of_lives:
            self.save_game(reason="manual")
        self._reset_held_keys()
        self.paused = False
        self.in_menu = True
        self.menu_focus = "continue" if self.save_data else "new_game"

    def on_mouse_motion(self, x, y, dx, dy):
        if self.in_menu:
            self.menu_hover = None
            for key, rect in self.menu_rects.items():
                if _in_rect(x, y, rect):
                    self.menu_hover = key
                    break
        elif self.paused:
            self.pause_hover = None
            for key, rect in self.pause_rects.items():
                if _in_rect(x, y, rect):
                    self.pause_hover = key
                    break

    def on_mouse_press(self, x, y, button, modifiers):
        if button != arcade.MOUSE_BUTTON_LEFT:
            return
        if self.in_menu:
            for key, rect in self.menu_rects.items():
                if _in_rect(x, y, rect):
                    if key.startswith("diff_"):
                        diff_key = key[len("diff_"):]
                        self.menu_index = DIFFICULTY_ORDER.index(diff_key)
                    elif key == "continue":
                        self.continue_saved_game()
                    elif key == "new_game":
                        self.apply_difficulty(DIFFICULTY_ORDER[self.menu_index])
                    elif key == "clear_save":
                        self._clear_save_with_confirm()
                    return
            return
        if self.paused:
            for key, rect in self.pause_rects.items():
                if _in_rect(x, y, rect):
                    if key == "resume":
                        self.paused = False
                    elif key == "save":
                        self.save_game(reason="manual")
                    elif key == "restart":
                        self.paused = False
                        self._reset_held_keys()
                        self.load_level(self.level_index, self.level_start_score, respawn=self.checkpoint)
                    elif key == "menu":
                        self._return_to_menu(save_first=True)
                    return

    def on_key_press(self, key, modifiers):
        if self.in_menu:
            if key in (arcade.key.LEFT, arcade.key.A):
                self.menu_index = (self.menu_index - 1) % len(DIFFICULTY_ORDER)
            elif key in (arcade.key.RIGHT, arcade.key.D):
                self.menu_index = (self.menu_index + 1) % len(DIFFICULTY_ORDER)
            elif key in (arcade.key.UP, arcade.key.DOWN, arcade.key.W, arcade.key.S, arcade.key.TAB):
                if self.save_data:
                    self.menu_focus = "new_game" if self.menu_focus == "continue" else "continue"
            elif key in (arcade.key.ENTER, arcade.key.SPACE):
                if self.menu_focus == "continue" and self.save_data:
                    self.continue_saved_game()
                else:
                    self.apply_difficulty(DIFFICULTY_ORDER[self.menu_index])
            elif key == arcade.key.KEY_1:
                self.menu_index = 0
            elif key == arcade.key.KEY_2:
                self.menu_index = 1
            elif key == arcade.key.KEY_3:
                self.menu_index = 2
            elif key == arcade.key.DELETE:
                self._clear_save_with_confirm()
            return

        if key == arcade.key.F5:
            self.save_game(reason="manual")
            return

        if self.paused:
            if key in (arcade.key.ESCAPE, arcade.key.P):
                self.paused = False
            elif key == arcade.key.R:
                self.paused = False
                self._reset_held_keys()
                self.load_level(self.level_index, self.level_start_score, respawn=self.checkpoint)
            elif key == arcade.key.M:
                self._return_to_menu(save_first=True)
            return

        if key in (arcade.key.ESCAPE, arcade.key.P):
            if self.won or self.out_of_lives:
                self._return_to_menu(save_first=False)
            else:
                self._reset_held_keys()
                self.paused = True
            return

        if key in (arcade.key.TAB, arcade.key.Q):
            if not self.game_over and not self.won:
                self.switch_hero()
            return
        if key == arcade.key.E:
            if not self.game_over and not self.won:
                self.call_partner()
            return
        ah = self.active_hero
        if key in (arcade.key.LEFT, arcade.key.A):
            self.left = True
        elif key in (arcade.key.RIGHT, arcade.key.D):
            self.right = True
        elif key in (arcade.key.UP, arcade.key.W):
            self.up = True
            if not ah.physics.is_on_ladder():
                ah.jump_buffer = JUMP_BUFFER_TIME
        elif key in (arcade.key.DOWN, arcade.key.S):
            self.down = True
        elif key == arcade.key.SPACE:
            ah.jump_buffer = JUMP_BUFFER_TIME
        elif key in (arcade.key.F, arcade.key.X):
            self.shoot_held = True
            ah.shoot_buffer = SHOOT_BUFFER_TIME
        elif key == arcade.key.R:
            if self.won or self.out_of_lives:
                self.lives = LIVES
                self.load_level(0, 0)
            else:
                self.load_level(self.level_index, self.level_start_score, respawn=self.checkpoint)

    def on_key_release(self, key, modifiers):
        ah = self.active_hero
        if key in (arcade.key.LEFT, arcade.key.A):
            self.left = False
        elif key in (arcade.key.RIGHT, arcade.key.D):
            self.right = False
        elif key in (arcade.key.UP, arcade.key.W):
            self.up = False
            if ah.jumping and ah.body.change_y > JUMP_CUT_SPEED:
                ah.body.change_y = JUMP_CUT_SPEED
        elif key in (arcade.key.DOWN, arcade.key.S):
            self.down = False
        elif key in (arcade.key.F, arcade.key.X):
            self.shoot_held = False
        elif key == arcade.key.SPACE:
            if ah.jumping and ah.body.change_y > JUMP_CUT_SPEED:
                ah.body.change_y = JUMP_CUT_SPEED


def main():
    Game()
    arcade.run()


if __name__ == "__main__":
    main()
