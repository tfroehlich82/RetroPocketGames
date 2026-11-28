# ==========================================
# PIXEL PLATFORMER v3.0 (SCROLLING ADVENTURE)
# Mario-inspired scrolling levels built from difficulty-budgeted chunks,
# a per-level countdown timer, coins, clocks, lives and power-ups,
# and six enemy kinds with different skills.
# ==========================================
from __future__ import annotations

import math
import os
import random

import pygame

from pocket_games.core.physics import apply_gravity
from pocket_games.core.settings import PIXEL_PLATFORMER_TUNING_FILE
from pocket_games.core.tuning import get_number, get_section
from pocket_games.games.base import BaseGame

MAX_LEVELS = 20
SCREEN_W = 320
SCREEN_H = 240
PLAYER_W = 16
PLAYER_H = 20
GROUND_Y = 205
LEVEL_SEED_BASE = 7919

# --- Level sizing ---
TARGET_LEVEL_SECONDS = 60.0      # design target per level
LEVEL_WIDTH_BASE = 6400          # measured gate (plan §3.1): sustained traversal is
                                 # ~160 px/s (walk speed); 60 s would need 9600 px, the
                                 # plan's clamp caps this at 6400 px -> ~40 s of pure
                                 # running plus enemy/platforming overhead for a human
FINISH_WIDTH = 300

# --- Player physics (basis for the level generation invariants) ---
MOVE_SPEED = 160.0
JUMP_SPEED = -420.0
GRAVITY = 950.0

# --- Level generation invariants (see plan §4.4 / finetuning.md) ---
MAX_PIT = 80                     # max ground gap width in px
MAX_RISE = 55                    # max vertical rise between standing surfaces in px
GAP_MIN = 70                     # min edge-to-edge gap between floating platforms in px
GAP_REACH = 140                  # max gap = GAP_REACH - rise (horizontal jump reach)
TIER_HEIGHTS = (150, 125, 100)   # floating platform tiers (top tier capped at 100 px)
STAIR_STEP = 16                  # stair step height in px (requires a jump)
PLATFORM_MIN_W = 48
PLATFORM_MAX_W = 90

# --- Camera ---
CAM_SPEED = 8.0                  # exponential smoothing factor
CAM_LOOKAHEAD = 40.0             # look-ahead offset in facing direction (px)
CAM_ANCHOR = 128.0               # screen x the camera target is centered on

# --- Level timer ---
TIMER_BASE = 80.0
TIMER_DECREMENT = 1.0
TIMER_FLOOR = 55.0
CLOCK_BONUS = 5.0
LOW_TIME_AT = 10.0

# --- Enemies ---
WALKER_SPEED_BASE = 40.0
JUMPER_DEBUT = 4
FLYER_DEBUT = 6
CHARGER_DEBUT = 8
SPITTER_DEBUT = 10
SPIKY_DEBUT = 12
JUMPER_VY = -300.0
JUMPER_INTERVAL_MIN = 1.2
JUMPER_INTERVAL_MAX = 2.0
CHARGER_MULT = 2.2
CHARGER_RANGE_X = 160.0
CHARGER_RANGE_Y = 24.0
CHARGER_COOLDOWN = 1.0
SPITTER_INTERVAL = 2.5
SPITTER_RANGE = 200.0
SPITTER_SHOT_SPEED = 130.0
ENEMY_SHOT_TTL = 4.0
ENEMY_SIZE = 16

# --- Items / power-ups ---
POWERUP_ORDER = ("life", "gun", "star", "life")
STAR_DURATION = 8.0
SPAWN_INVULNERABILITY = 1.5
CLOCK_CHANCE = 0.15
MAX_CLOCKS = 2

COIN_SCORE = 10
STOMP_SCORE = 100
SHOT_SCORE = 150
GUN_SCORE = 200
STAR_SCORE = 250
LIFE_SCORE = 300
CLOCK_SCORE = 50
LEVEL_SCORE = 500

# Chunk table: kind -> (tier, unlock level, min width, max width).
CHUNK_TABLE = {
    "flat": (1, 1, 240, 360),
    "pit": (1, 1, 200, 320),
    "platform_chain": (1, 1, 360, 640),
    "stairs": (1, 1, 200, 320),
    "enemy_arena": (2, 5, 320, 480),
    "spike_corridor": (2, 5, 240, 400),
    "gap_flight": (2, 5, 320, 480),
    "gauntlet": (3, 10, 320, 480),
}
PIT_KINDS = ("platform_chain", "gap_flight")
PARALLAX_W = 480

WORLDS = (
    {
        "name": "GRASS",
        "sky": ((92, 170, 255), (190, 230, 255)),
        "ground": (150, 88, 40),
        "top": (70, 190, 70),
        "brick": (110, 62, 28),
        "accent": (40, 150, 60),
        "decor": "hills",
    },
    {
        "name": "CAVE",
        "sky": ((18, 16, 40), (60, 50, 90)),
        "ground": (96, 86, 100),
        "top": (150, 140, 170),
        "brick": (64, 58, 74),
        "accent": (80, 74, 100),
        "decor": "stalactites",
    },
    {
        "name": "CASTLE",
        "sky": ((70, 12, 24), (150, 50, 40)),
        "ground": (120, 110, 120),
        "top": (210, 70, 60),
        "brick": (84, 74, 90),
        "accent": (60, 50, 66),
        "decor": "pillars",
    },
    {
        "name": "SKY",
        "sky": ((40, 90, 220), (170, 210, 255)),
        "ground": (235, 240, 255),
        "top": (255, 255, 255),
        "brick": (190, 205, 240),
        "accent": (255, 255, 255),
        "decor": "clouds",
    },
)


def _darken(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    """Returns a darkened copy of a color.

    :param color: The RGB color to darken.
    :param factor: Multiplier applied to each channel (0.0 - 1.0).
    :return: The darkened RGB color.
    """
    return tuple(int(c * factor) for c in color)  # type: ignore[return-value]


def _star_points(cx: float, cy: float, outer: float, inner: float) -> list[tuple[int, int]]:
    """Computes the polygon points of a five-pointed star.

    :param cx: X coordinate of the star center.
    :param cy: Y coordinate of the star center.
    :param outer: Outer radius in px.
    :param inner: Inner radius in px.
    :return: The polygon points.
    """
    points = []
    for i in range(10):
        radius = outer if i % 2 == 0 else inner
        angle = -math.pi / 2 + i * math.pi / 5
        points.append((int(cx + math.cos(angle) * radius), int(cy + math.sin(angle) * radius)))
    return points


class PixelPlatformerGame(BaseGame):
    """Scrolling Mario-inspired platformer with chunk-based levels.

    Levels are generated left to right from difficulty-budgeted chunks, the
    camera follows the player through a ~4000 px wide world, and each level
    has a countdown timer that shrinks by one second per level.
    """

    def __init__(self, engine) -> None:
        super().__init__(engine, "Pixel Platformer", tuning_file=PIXEL_PLATFORMER_TUNING_FILE)
        # Tuning sections (defaults match data/tuning/pixel_platformer.json).
        self._ply_t = get_section(self.tuning, "player")
        self._cam_t = get_section(self.tuning, "camera")
        self._tim_t = get_section(self.tuning, "timer")
        self._lvl_t = get_section(self.tuning, "level")
        self._enm_t = get_section(self.tuning, "enemies")
        self._itm_t = get_section(self.tuning, "items")

        self.move_speed = get_number(self._ply_t, "move_speed", MOVE_SPEED)
        self.jump_speed = get_number(self._ply_t, "jump_speed", JUMP_SPEED)
        self.gravity = get_number(self._ply_t, "gravity", GRAVITY)
        self._cam_speed = get_number(self._cam_t, "speed", CAM_SPEED)
        self._cam_lookahead = get_number(self._cam_t, "lookahead", CAM_LOOKAHEAD)
        self._cam_anchor = get_number(self._cam_t, "anchor", CAM_ANCHOR)
        self._timer_base = get_number(self._tim_t, "base", TIMER_BASE)
        self._timer_dec = get_number(self._tim_t, "decrement", TIMER_DECREMENT)
        self._timer_floor = get_number(self._tim_t, "floor", TIMER_FLOOR)
        self._clock_bonus = get_number(self._tim_t, "clock_bonus", CLOCK_BONUS)
        self._low_time_at = get_number(self._tim_t, "low_time_at", LOW_TIME_AT)
        self._level_width_base = int(get_number(self._lvl_t, "width", LEVEL_WIDTH_BASE))
        self._finish_width = int(get_number(self._lvl_t, "finish_width", FINISH_WIDTH))
        self._max_pit = int(get_number(self._lvl_t, "max_pit", MAX_PIT))
        self._gap_min = int(get_number(self._lvl_t, "gap_min", GAP_MIN))
        self._gap_reach = int(get_number(self._lvl_t, "gap_reach", GAP_REACH))
        self._max_rise = int(get_number(self._lvl_t, "max_rise", MAX_RISE))
        self._walker_base = get_number(self._enm_t, "walker_speed_base", WALKER_SPEED_BASE)
        self._jumper_vy = get_number(self._enm_t, "jumper_vy", JUMPER_VY)
        self._jumper_interval_min = get_number(self._enm_t, "jumper_interval_min", JUMPER_INTERVAL_MIN)
        self._jumper_interval_max = get_number(self._enm_t, "jumper_interval_max", JUMPER_INTERVAL_MAX)
        self._charger_mult = get_number(self._enm_t, "charger_multiplier", CHARGER_MULT)
        self._charger_range_x = get_number(self._enm_t, "charger_range_x", CHARGER_RANGE_X)
        self._charger_range_y = get_number(self._enm_t, "charger_range_y", CHARGER_RANGE_Y)
        self._charger_cooldown = get_number(self._enm_t, "charger_cooldown", CHARGER_COOLDOWN)
        self._spitter_interval = get_number(self._enm_t, "spitter_interval", SPITTER_INTERVAL)
        self._spitter_range = get_number(self._enm_t, "spitter_range", SPITTER_RANGE)
        self._spitter_shot_speed = get_number(self._enm_t, "spitter_shot_speed", SPITTER_SHOT_SPEED)
        self._clock_chance = get_number(self._itm_t, "clock_chance", CLOCK_CHANCE)
        self._max_clocks = int(get_number(self._itm_t, "max_clocks", MAX_CLOCKS))

        self.px = 40.0
        self.py = 140.0
        self.pvx = 0.0
        self.pvy = 0.0
        self.cam_x = 0.0
        self.is_grounded = True
        self.lives = 3
        self.level = 1
        self.max_levels = MAX_LEVELS
        self.has_gun = False
        self.star_timer = 0.0
        self.invulnerable_timer = 0.0
        self.anim_time = 0.0
        self.coins_collected = 0
        self.facing = 1
        self.level_time = 0.0
        self.time_limit = self._timer_base
        self.time_remaining = self._timer_base
        self._low_time_warned = False
        self.level_width = self._level_width_base
        self.goal_x = self._level_width_base - 40

        self.ground: list[pygame.Rect] = []
        self.floating: list[pygame.Rect] = []
        self.platforms: list[pygame.Rect] = []
        self.hazards: list[pygame.Rect] = []
        self.enemies: list[dict] = []
        self.coins: list[dict] = []
        self.powerups: list[dict] = []
        self.chunks: list[dict] = []
        self.projectiles: list[dict] = []
        self.enemy_projectiles: list[dict] = []
        self.particles: list[dict] = []

        self._debug_overlay = os.environ.get("POCKET_DEBUG_PLATFORMER") == "1"
        self._clocks_placed = 0
        self._fx_rng = random.Random(LEVEL_SEED_BASE + 7)
        self._setup_level()

    # ------------------------------------------------------------------
    # Level generation
    # ------------------------------------------------------------------

    def _player_rect(self) -> pygame.Rect:
        """Returns the player's collision rectangle in world coordinates.

        :return: The player collision rect.
        """
        return pygame.Rect(int(self.px), int(self.py), PLAYER_W, PLAYER_H)

    @staticmethod
    def _enemy_rect(en: dict) -> pygame.Rect:
        """Returns an enemy's collision rectangle in world coordinates.

        :param en: The enemy state dictionary.
        :return: The enemy collision rect.
        """
        return pygame.Rect(int(en["x"]), int(en["y"]), en["w"], en["h"])

    def _theme(self) -> dict:
        """Returns the world theme of the current level.

        :return: The theme dictionary from WORLDS.
        """
        world_index = min(len(WORLDS) - 1, (self.level - 1) // 5)
        return WORLDS[world_index]

    def _new_chunk(self, kind: str, x: int) -> dict:
        """Creates an empty chunk record starting at world x.

        :param kind: The chunk type name.
        :param x: World x where the chunk begins.
        :return: The empty chunk record.
        """
        return {
            "kind": kind, "x": x, "ground": [], "floating": [], "hazards": [],
            "enemies": [], "coins": [], "powerups": [], "end_x": x,
        }

    def _coin(self, x: float, y: float) -> dict:
        """Creates a coin item with a precomputed collision rect.

        :param x: World x of the coin.
        :param y: World y of the coin.
        :return: The coin state dictionary.
        """
        return {"x": float(x), "y": float(y), "collected": False,
                "rect": pygame.Rect(int(x), int(y), 8, 10)}

    def _item(self, x: float, y: float, type_: str) -> dict:
        """Creates a power-up/clock item with a precomputed collision rect.

        :param x: World x of the item.
        :param y: World y of the item.
        :param type_: The item type (life, gun, star or clock).
        :return: The item state dictionary.
        """
        return {"x": float(x), "y": float(y), "type": type_, "collected": False,
                "rect": pygame.Rect(int(x), int(y), 12, 12)}

    def _make_ground_enemy(self, rng: random.Random, surface: pygame.Rect, kind: str) -> dict:
        """Creates a ground-based enemy patrolling on the given surface.

        ``base_y`` is the surface the enemy stands on (the jumper's landing
        surface); the enemy box rests with its bottom on it.

        :param rng: The seeded level generator RNG.
        :param surface: The platform rect the enemy patrols on.
        :param kind: The enemy kind (walker, jumper, charger, spitter, spiky).
        :return: The enemy state dictionary.
        """
        speed = self._walker_base + self.level * 3.0
        en = {
            "kind": kind, "w": ENEMY_SIZE, "h": ENEMY_SIZE,
            "dir": rng.choice((-1, 1)), "speed": speed,
            "base_y": float(surface.top), "phase": 0.0, "alive": True,
        }
        if kind == "spiky":
            en["speed"] = speed * 0.8
        elif kind == "jumper":
            en["vy"] = 0.0
            en["hop_interval"] = rng.uniform(self._jumper_interval_min, self._jumper_interval_max)
            en["hop_timer"] = en["hop_interval"]
        elif kind == "charger":
            en["rush"] = False
            en["cooldown"] = 0.0
        elif kind == "spitter":
            en["speed"] = 0.0
            en["fire_timer"] = self._spitter_interval
        en["x"] = float(rng.randint(surface.left, max(surface.left, surface.right - ENEMY_SIZE)))
        en["y"] = float(surface.top - ENEMY_SIZE)
        en["min_x"] = float(surface.left)
        en["max_x"] = float(surface.right - ENEMY_SIZE)
        return en

    def _make_flyer(self, rng: random.Random, x: int, width: int) -> dict:
        """Creates a flyer enemy with world-space patrol bounds.

        ``base_y`` is the sine-wave centre of the vertical flight.

        :param rng: The seeded level generator RNG.
        :param x: World x where the flyer's area begins.
        :param width: Width of the flyer's patrol area in px.
        :return: The enemy state dictionary.
        """
        return {
            "kind": "flyer", "w": ENEMY_SIZE, "h": ENEMY_SIZE,
            "dir": rng.choice((-1, 1)), "speed": 50.0 + self.level * 2.5,
            "x": float(rng.randint(x + 20, max(x + 21, x + width - 36))),
            "y": 80.0, "min_x": float(x + 20), "max_x": float(x + width - 36),
            "base_y": float(rng.choice((60, 80, 100))),
            "phase": rng.random() * math.tau, "alive": True,
        }

    def _arena_kinds(self) -> list[str]:
        """Returns the enemy kinds available to enemy arenas at this level.

        :return: List of unlocked enemy kind names.
        """
        kinds = ["walker"]
        if self.level >= JUMPER_DEBUT:
            kinds.append("jumper")
        if self.level >= FLYER_DEBUT:
            kinds.append("flyer")
        if self.level >= CHARGER_DEBUT:
            kinds.append("charger")
        if self.level >= SPITTER_DEBUT:
            kinds.append("spitter")
        return kinds

    def _setup_level(self) -> None:
        """Generates the current level and resets all per-level state."""
        self.px = 40.0
        self.py = 140.0
        self.pvx = 0.0
        self.pvy = 0.0
        self.cam_x = 0.0
        self.star_timer = 0.0
        self.projectiles = []
        self.enemy_projectiles = []
        self.particles = []
        self.time_limit = max(self._timer_floor,
                              self._timer_base - (self.level - 1) * self._timer_dec)
        self.time_remaining = self.time_limit
        self._low_time_warned = False
        self.level_time = 0.0
        self._fx_rng = random.Random(LEVEL_SEED_BASE + self.level * 31 + 7)
        self._clocks_placed = 0

        rng = random.Random(LEVEL_SEED_BASE + self.level)
        # First chunk is always a spawn-safe flat run.
        spawn = self._chunk_flat(rng, 0, spawn=True)
        chunks = [spawn]
        x = spawn["end_x"]

        budget = 6 + self.level // 3
        prev_kind = "flat"
        pedestal_placed = False
        mid_level = (self._level_width_base - self._finish_width) // 2
        while x < self._level_width_base - self._finish_width:
            if not pedestal_placed and x >= mid_level:
                chunk = self._chunk_powerup_pedestal(rng, x)
                pedestal_placed = True
            else:
                kind = self._pick_chunk(rng, budget, prev_kind)
                budget -= CHUNK_TABLE[kind][0] if CHUNK_TABLE[kind][0] > 1 else 0
                chunk = self._build_chunk(rng, kind, x)
            if chunk["kind"] == "powerup_pedestal":
                pedestal_placed = True
            chunks.append(chunk)
            x = chunk["end_x"]
            prev_kind = chunk["kind"]

        x = self._ensure_debut_enemy(rng, chunks, x)
        x = self._ensure_hazards(rng, chunks, x)
        self._ensure_min_enemies(rng, chunks)
        chunks.append(self._chunk_finish(rng, x))

        self.chunks = chunks
        self.level_width = chunks[-1]["end_x"]
        self.goal_x = self.level_width - 40
        self.ground = [g for c in chunks for g in c["ground"]]
        self.floating = [f for c in chunks for f in c["floating"]]
        self.hazards = [h for c in chunks for h in c["hazards"]]
        self.enemies = [e for c in chunks for e in c["enemies"]]
        self.coins = [i for c in chunks for i in c["coins"]]
        self.powerups = [i for c in chunks for i in c["powerups"]]
        self.platforms = self.ground + self.floating
        self._cache_background()

    def _pick_chunk(self, rng: random.Random, budget: int, prev_kind: str) -> str:
        """Picks the next chunk kind from the unlocked pool.

        Higher tiers are weighted more on higher levels. Two pit-crossing
        chunks never follow each other directly so the player always lands
        on ground between them.

        :param rng: The seeded level generator RNG.
        :param budget: The remaining difficulty budget.
        :param prev_kind: The kind of the previously placed chunk.
        :return: The chosen chunk kind name.
        """
        pool = []
        for kind, (tier, unlock, _, _) in CHUNK_TABLE.items():
            if self.level < unlock:
                continue
            if tier > 1 and budget < tier:
                continue
            if kind in PIT_KINDS and prev_kind in PIT_KINDS:
                continue
            pool.append((kind, tier))
        weights = []
        for _, tier in pool:
            if tier == 1:
                weights.append(6)
            elif tier == 2:
                weights.append(2 + self.level // 5)
            else:
                weights.append(1 + self.level // 7)
        return rng.choices([kind for kind, _ in pool], weights=weights, k=1)[0]

    def _build_chunk(self, rng: random.Random, kind: str, x: int) -> dict:
        """Dispatches to the chunk builder for the given kind.

        :param rng: The seeded level generator RNG.
        :param kind: The chunk kind name.
        :param x: World x where the chunk begins.
        :return: The built chunk record.
        """
        return getattr(self, f"_chunk_{kind}")(rng, x)

    def _maybe_clock(self, rng: random.Random, chunk: dict, x: float, y: float) -> None:
        """Adds a clock pickup to the chunk if allowed by the level budget.

        :param rng: The seeded level generator RNG.
        :param chunk: The chunk record to add the clock to.
        :param x: World x of the clock.
        :param y: World y of the clock.
        :return: None.
        """
        if self.level >= 3 and self._clocks_placed < self._max_clocks and rng.random() < self._clock_chance:
            chunk["powerups"].append(self._item(x, y, "clock"))
            self._clocks_placed += 1

    def _chunk_flat(self, rng: random.Random, x: int, spawn: bool = False) -> dict:
        """Builds a flat ground run with coins and up to two walkers.

        :param rng: The seeded level generator RNG.
        :param x: World x where the chunk begins.
        :param spawn: True for the spawn-safe first chunk (no enemies).
        :return: The built chunk record.
        """
        w = rng.randint(*CHUNK_TABLE["flat"][2:4])
        c = self._new_chunk("flat", x)
        c["ground"].append(pygame.Rect(x, GROUND_Y, w, SCREEN_H - GROUND_Y))
        for k in range(w // 60):
            c["coins"].append(self._coin(x + 30 + k * 60, GROUND_Y - 22))
        if not spawn:
            for _ in range(rng.randint(0, 2)):
                c["enemies"].append(self._make_ground_enemy(rng, c["ground"][0], "walker"))
            self._maybe_clock(rng, c, rng.randint(x + 40, x + w - 52), GROUND_Y - 30)
        c["end_x"] = x + w
        return c

    def _chunk_pit(self, rng: random.Random, x: int) -> dict:
        """Builds a ground run with one or two gaps and a coin arc.

        :param rng: The seeded level generator RNG.
        :param x: World x where the chunk begins.
        :return: The built chunk record.
        """
        w = rng.randint(*CHUNK_TABLE["pit"][2:4])
        gap_count = 1 if w < 280 else 2
        max_total = w - 40 * (gap_count + 1)
        widths = []
        for _ in range(gap_count):
            gw = min(self._max_pit, rng.randint(40, max(41, 40 + self.level * 2)),
                     max(41, max_total // gap_count))
            widths.append(int(gw))
        c = self._new_chunk("pit", x)
        cx = x
        for i in range(gap_count + 1):
            piece_w = (w - sum(widths)) // (gap_count + 1)
            if i == gap_count:
                piece_w = x + w - cx
            if piece_w > 0:
                c["ground"].append(pygame.Rect(cx, GROUND_Y, piece_w, SCREEN_H - GROUND_Y))
            cx += piece_w
            if i < gap_count:
                gw = widths[i]
                for t in (0.25, 0.5, 0.75):
                    arc_y = GROUND_Y - 30 - int(math.sin(t * math.pi) * 20)
                    c["coins"].append(self._coin(cx + gw * t - 4, arc_y))
                cx += gw
        if c["ground"][0].width >= 60 and rng.random() < 0.7:
            c["enemies"].append(self._make_ground_enemy(rng, c["ground"][0], "walker"))
        c["end_x"] = x + w
        return c

    def _chunk_platform_chain(self, rng: random.Random, x: int) -> dict:
        """Builds floating platforms over a pit with coins on top.

        The first platform is reachable from the ground seam (rise 55, gap
        40-70); consecutive platforms obey the coupled gap/rise invariant.

        :param rng: The seeded level generator RNG.
        :param x: World x where the chunk begins.
        :return: The built chunk record.
        """
        w = rng.randint(*CHUNK_TABLE["platform_chain"][2:4])
        c = self._new_chunk("platform_chain", x)
        count = rng.randint(2, 4)
        tier = TIER_HEIGHTS[0]
        px_ = x + rng.randint(40, 70)
        for i in range(count):
            width = rng.randint(PLATFORM_MIN_W, PLATFORM_MAX_W)
            if i > 0:
                prev = c["floating"][-1]
                rise = rng.choice((0, 25)) if tier - 25 >= TIER_HEIGHTS[-1] else 0
                gap = rng.randint(self._gap_min, int(min(110, self._gap_reach - rise)))
                px_ = prev.right + gap
                tier = prev.top - rise
            if px_ + width > x + w - 40:
                break
            c["floating"].append(pygame.Rect(px_, tier, width, 12))
            for k in range(3):
                step = (width - 20) // 2
                c["coins"].append(self._coin(px_ + 8 + k * max(1, step), tier - 14))
        if c["floating"]:
            self._maybe_clock(rng, c, c["floating"][-1].left + 20, c["floating"][-1].top - 26)
        c["end_x"] = x + w
        return c

    def _chunk_stairs(self, rng: random.Random, x: int) -> dict:
        """Builds an ascending and descending staircase of solid steps.

        Steps are 16 px high (a jump is required to climb each one).

        :param rng: The seeded level generator RNG.
        :param x: World x where the chunk begins.
        :return: The built chunk record.
        """
        w = rng.randint(*CHUNK_TABLE["stairs"][2:4])
        c = self._new_chunk("stairs", x)
        c["ground"].append(pygame.Rect(x, GROUND_Y, w, SCREEN_H - GROUND_Y))
        step_w = rng.randint(48, 56)
        sx = x + rng.randint(20, 40)
        n_up = rng.randint(2, 4)
        for i in range(n_up):
            top = GROUND_Y - STAIR_STEP * (i + 1)
            c["floating"].append(pygame.Rect(sx, top, step_w, GROUND_Y - top))
            c["coins"].append(self._coin(sx + step_w // 2 - 4, top - 14))
            sx += step_w
        sx += rng.randint(40, 80)
        for i in range(rng.randint(1, n_up)):
            top = GROUND_Y - STAIR_STEP * (n_up - 1 - i)
            c["floating"].append(pygame.Rect(sx, top, step_w, GROUND_Y - top))
            sx += step_w
        c["end_x"] = x + w
        return c

    def _chunk_enemy_arena(self, rng: random.Random, x: int) -> dict:
        """Builds a wide flat section with two to four mixed enemies.

        :param rng: The seeded level generator RNG.
        :param x: World x where the chunk begins.
        :return: The built chunk record.
        """
        w = rng.randint(*CHUNK_TABLE["enemy_arena"][2:4])
        c = self._new_chunk("enemy_arena", x)
        ground = pygame.Rect(x, GROUND_Y, w, SCREEN_H - GROUND_Y)
        c["ground"].append(ground)
        kinds = self._arena_kinds()
        for _ in range(rng.randint(2, 4)):
            kind = rng.choice(kinds)
            if kind == "flyer":
                c["enemies"].append(self._make_flyer(rng, x, w))
            else:
                c["enemies"].append(self._make_ground_enemy(rng, ground, kind))
        for k in range(4):
            c["coins"].append(self._coin(x + 40 + k * 60, GROUND_Y - 22))
        c["end_x"] = x + w
        return c

    def _chunk_spike_corridor(self, rng: random.Random, x: int) -> dict:
        """Builds a ground run with two to four evenly spaced spikes.

        :param rng: The seeded level generator RNG.
        :param x: World x where the chunk begins.
        :return: The built chunk record.
        """
        w = rng.randint(*CHUNK_TABLE["spike_corridor"][2:4])
        c = self._new_chunk("spike_corridor", x)
        c["ground"].append(pygame.Rect(x, GROUND_Y, w, SCREEN_H - GROUND_Y))
        n = rng.randint(2, 4)
        for i in range(n):
            sx = x + int(w * (i + 1) / (n + 1)) + rng.randint(-4, 4)
            c["hazards"].append(pygame.Rect(sx, GROUND_Y - 10, 16, 10))
        c["end_x"] = x + w
        return c

    def _chunk_gap_flight(self, rng: random.Random, x: int) -> dict:
        """Builds a long pit crossed by single-tier floating platforms.

        :param rng: The seeded level generator RNG.
        :param x: World x where the chunk begins.
        :return: The built chunk record.
        """
        w = rng.randint(*CHUNK_TABLE["gap_flight"][2:4])
        c = self._new_chunk("gap_flight", x)
        tier = TIER_HEIGHTS[0]
        px_ = x + rng.randint(40, 70)
        for _ in range(rng.randint(2, 3)):
            width = rng.randint(PLATFORM_MIN_W, PLATFORM_MAX_W)
            if c["floating"]:
                gap = rng.randint(self._gap_min, min(110, self._gap_reach))
                px_ = c["floating"][-1].right + gap
            if px_ + width > x + w - 40:
                break
            c["floating"].append(pygame.Rect(px_, tier, width, 12))
            c["coins"].append(self._coin(px_ + width // 2 - 4, tier - 14))
        c["end_x"] = x + w
        return c

    def _chunk_gauntlet(self, rng: random.Random, x: int) -> dict:
        """Builds a spike run combined with charger/jumper (and spiky) enemies.

        :param rng: The seeded level generator RNG.
        :param x: World x where the chunk begins.
        :return: The built chunk record.
        """
        w = rng.randint(*CHUNK_TABLE["gauntlet"][2:4])
        c = self._new_chunk("gauntlet", x)
        ground = pygame.Rect(x, GROUND_Y, w, SCREEN_H - GROUND_Y)
        c["ground"].append(ground)
        n = rng.randint(2, 3)
        for i in range(n):
            sx = x + int(w * (i + 1) / (n + 1)) + rng.randint(-4, 4)
            c["hazards"].append(pygame.Rect(sx, GROUND_Y - 10, 16, 10))
        kinds = [k for k in self._arena_kinds() if k in ("charger", "jumper")]
        if self.level >= SPIKY_DEBUT:
            c["enemies"].append(self._make_ground_enemy(rng, ground, "spiky"))
        c["enemies"].append(self._make_ground_enemy(rng, ground, rng.choice(kinds or ["walker"])))
        c["end_x"] = x + w
        return c

    def _chunk_powerup_pedestal(self, rng: random.Random, x: int) -> dict:
        """Builds a raised pedestal holding this level's power-up.

        The pedestal top is 55 px above the ground, reachable with one jump.

        :param rng: The seeded level generator RNG.
        :param x: World x where the chunk begins.
        :return: The built chunk record.
        """
        w = rng.randint(120, 200)
        c = self._new_chunk("powerup_pedestal", x)
        c["ground"].append(pygame.Rect(x, GROUND_Y, w, SCREEN_H - GROUND_Y))
        ped_left = x + w // 2 - 30
        c["floating"].append(pygame.Rect(ped_left, GROUND_Y - MAX_RISE, 60, MAX_RISE))
        kind = POWERUP_ORDER[(self.level - 1) % len(POWERUP_ORDER)]
        c["powerups"].append(self._item(ped_left + 24, GROUND_Y - MAX_RISE - 14, kind))
        c["end_x"] = x + w
        return c

    def _chunk_finish(self, rng: random.Random, x: int) -> dict:
        """Builds the enemy-free final run into the goal flag.

        :param rng: The seeded level generator RNG.
        :param x: World x where the chunk begins.
        :return: The built chunk record.
        """
        w = self._finish_width
        c = self._new_chunk("finish", x)
        c["ground"].append(pygame.Rect(x, GROUND_Y, w, SCREEN_H - GROUND_Y))
        for k in range(4):
            c["coins"].append(self._coin(x + 40 + k * 40, GROUND_Y - 22))
        c["end_x"] = x + w
        return c

    def _ensure_debut_enemy(self, rng: random.Random, chunks: list[dict], x: int) -> int:
        """Guarantees that a debut level contains its new enemy kind.

        Appends an appropriate chunk with the debut enemy when the generated
        level happens to not contain it.

        :param rng: The seeded level generator RNG.
        :param chunks: The chunk list built so far (modified in place).
        :param x: The current generator cursor.
        :return: The updated cursor.
        """
        debuts = (
            (JUMPER_DEBUT, "jumper", "enemy_arena"),
            (FLYER_DEBUT, "flyer", "enemy_arena"),
            (CHARGER_DEBUT, "charger", "enemy_arena"),
            (SPITTER_DEBUT, "spitter", "enemy_arena"),
            (SPIKY_DEBUT, "spiky", "gauntlet"),
        )
        for debut_level, kind, chunk_kind in debuts:
            if self.level != debut_level:
                continue
            if any(e["kind"] == kind for c in chunks for e in c["enemies"]):
                continue
            chunk = self._build_chunk(rng, chunk_kind, x)
            if kind == "flyer":
                chunk["enemies"].append(self._make_flyer(rng, x, chunk["end_x"] - x))
            else:
                chunk["enemies"].append(self._make_ground_enemy(rng, chunk["ground"][0], kind))
            chunks.append(chunk)
            x = chunk["end_x"]
        return x

    def _ensure_hazards(self, rng: random.Random, chunks: list[dict], x: int) -> int:
        """Guarantees that levels from the spike debut contain at least one hazard.

        Appends a spike corridor (or a gauntlet from the gauntlet debut) when
        the generated level happens to contain no hazards.

        :param rng: The seeded level generator RNG.
        :param chunks: The chunk list built so far (modified in place).
        :param x: The current generator cursor.
        :return: The updated cursor.
        """
        if self.level >= 5 and not any(c["hazards"] for c in chunks):
            kind = "gauntlet" if self.level >= 10 else "spike_corridor"
            chunk = self._build_chunk(rng, kind, x)
            chunks.append(chunk)
            x = chunk["end_x"]
        return x

    def _ensure_min_enemies(self, rng: random.Random, chunks: list[dict]) -> None:
        """Guarantees a minimum, monotonically growing enemy count per level.

        Adds walkers to wide ground segments until the minimum count is met.
        The spawn-safe first chunk is excluded.

        :param rng: The seeded level generator RNG.
        :param chunks: The chunk list built so far (modified in place).
        :return: None.
        """
        min_enemies = 2 + self.level // 2
        grounds = [g for c in chunks[1:] for g in c["ground"] if g.width >= 60]
        body = chunks[1:]
        idx = 0
        total = sum(len(c["enemies"]) for c in chunks)
        while total < min_enemies and grounds:
            chunk = body[idx % len(body)]
            if any(g.width >= 60 for g in chunk["ground"]):
                surface = max((g for g in chunk["ground"]), key=lambda g: g.width)
                chunk["enemies"].append(self._make_ground_enemy(rng, surface, "walker"))
                total += 1
            idx += 1

    # ------------------------------------------------------------------
    # State resets
    # ------------------------------------------------------------------

    def reset_position(self) -> None:
        """Respawns the player at the level start and resets the camera.

        Restores the level timer, clears the star and grants spawn
        invulnerability.
        """
        self.px = 40.0
        self.py = 140.0
        self.pvx = 0.0
        self.pvy = 0.0
        self.cam_x = 0.0
        self.star_timer = 0.0
        self.time_remaining = self.time_limit
        self._low_time_warned = False
        self.invulnerable_timer = SPAWN_INVULNERABILITY

    def handle_damage(self) -> None:
        """Processes damage to the player, consuming the gun before a life."""
        if self.invulnerable_timer > 0.0 or self.star_timer > 0.0:
            return
        if self.has_gun:
            self.has_gun = False
            self.invulnerable_timer = SPAWN_INVULNERABILITY
            self.play_sound("hit")
            return
        self._lose_life()

    def _lose_life(self) -> None:
        """Removes one life, ending the game when the last life is lost."""
        self.lives -= 1
        self.play_sound("hit")
        if self.lives <= 0:
            self.game_over = True
            self.play_sound("gameover")
        else:
            self.reset_position()

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------

    def handle_input(self) -> None:
        """Reads movement, jump and shoot input for the current frame."""
        super().handle_input()
        if self.game_over:
            return

        inp = self.engine.input

        self.pvx = 0.0
        if inp.is_left_pressed():
            self.pvx = -self.move_speed
            self.facing = -1
        if inp.is_right_pressed():
            self.pvx = self.move_speed
            self.facing = 1

        feet = pygame.Rect(int(self.px), int(self.py) + PLAYER_H, PLAYER_W, 2)
        self.is_grounded = self.pvy >= 0 and any(feet.colliderect(p) for p in self.platforms)

        if (inp.is_action_just_pressed() or inp.is_up_pressed()) and self.is_grounded:
            self.pvy = self.jump_speed
            self.is_grounded = False
            self.play_sound("jump")

        if ((inp.is_key_just_pressed(pygame.K_z)
            or inp.is_key_just_pressed(pygame.K_a) # ToDO !!!
            or inp.is_key_just_pressed(pygame.KMOD_CTRL))
                and self.has_gun):
            self.projectiles.append({"x": self.px + 8, "y": self.py + 8, "vx": 320.0 * self.facing})
            self.play_sound("select")

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    def update(self, dt: float) -> None:
        """Advances the game simulation by one time step.

        Note: ``BaseGame.update`` is already invoked once per frame by the
        state wrapper in ``games/base.py``; it must not be called again here
        or ``elapsed_time`` would advance at twice the real time.

        :param dt: Time step in seconds.
        :return: None.
        """
        if self.game_over or self.paused:
            return

        self.anim_time += dt
        self.level_time += dt
        if self.invulnerable_timer > 0.0:
            self.invulnerable_timer -= dt
        self.star_timer = max(0.0, self.star_timer - dt)

        self._update_camera(dt)

        self.pvy = apply_gravity(self.pvy, self.gravity, dt)
        self._resolve_platforms(dt)
        self.px = max(0.0, min(self.px, self.level_width - PLAYER_W))
        self._update_projectiles(dt)
        self._update_enemy_projectiles(dt)
        self._update_enemies(dt)
        self._update_hazards()
        self._update_particles(dt)
        self._collect_items()

        # The goal is checked before the timer so the winning frame is not
        # scored as a time-out death.
        if self.px > self.goal_x - PLAYER_W:
            self._complete_level()
            return

        self.time_remaining -= dt
        if not self._low_time_warned and self.time_remaining <= self._low_time_at:
            self._low_time_warned = True
            self.play_sound("lowtime")
        if self.time_remaining <= 0.0:
            self._lose_life()
            return

        if self.py > SCREEN_H:
            self._lose_life()

    def _update_camera(self, dt: float) -> None:
        """Moves the camera toward the look-ahead target with dt-independent smoothing.

        :param dt: Time step in seconds.
        :return: None.
        """
        target = self.px + self.facing * self._cam_lookahead - self._cam_anchor
        smooth = 1.0 - math.exp(-self._cam_speed * dt)
        self.cam_x += (target - self.cam_x) * smooth
        self.cam_x = max(0.0, min(self.cam_x, self.level_width - SCREEN_W))

    def _resolve_platforms(self, dt: float) -> None:
        """Moves the player and resolves platform collisions per axis.

        Horizontal movement is resolved first (walls block walking), then
        vertical movement (landing on tops, head bonks on bottoms). This lets
        the player climb tall blocks by jumping alongside them, which the old
        combined resolver prevented.

        :param dt: Time step in seconds.
        :return: None.
        """
        # Horizontal axis: walls stop walking.
        self.px += self.pvx * dt
        rect = self._player_rect()
        for p in self.platforms:
            if not rect.colliderect(p):
                continue
            if self.pvx > 0:
                self.px = p.left - PLAYER_W
            elif self.pvx < 0:
                self.px = p.right
            rect = self._player_rect()

        # Vertical axis: land on tops, bonk on bottoms.
        self.py += self.pvy * dt
        rect = self._player_rect()
        for p in self.platforms:
            if not rect.colliderect(p):
                continue
            if self.pvy >= 0:
                if self.pvy > 220:
                    self._spawn_particles(self.px + PLAYER_W // 2, self.py + PLAYER_H,
                                          (225, 225, 235), 3, 30.0)
                self.py = p.top - PLAYER_H
                self.pvy = 0.0
            else:
                self.py = p.bottom
                self.pvy = 0.0
            rect = self._player_rect()

    def _update_projectiles(self, dt: float) -> None:
        """Moves player fireballs, culls them against the viewport and hits enemies.

        :param dt: Time step in seconds.
        :return: None.
        """
        view_left = self.cam_x - 16
        view_right = self.cam_x + SCREEN_W + 16
        for pr in self.projectiles[:]:
            pr["x"] += pr["vx"] * dt
            if pr["x"] < view_left or pr["x"] > view_right:
                self.projectiles.remove(pr)
                continue
            pr_rect = pygame.Rect(int(pr["x"]), int(pr["y"]), 6, 6)
            for en in self.enemies:
                if en["alive"] and pr_rect.colliderect(self._enemy_rect(en)):
                    en["alive"] = False
                    self.projectiles.remove(pr)
                    self.add_score(SHOT_SCORE)
                    self._spawn_particles(en["x"] + 8, en["y"] + 8, (255, 160, 40), 6, 60.0)
                    self.play_sound("confirm")
                    break

    def _update_enemy_projectiles(self, dt: float) -> None:
        """Moves spitter shots, culls them and applies hits to the player.

        :param dt: Time step in seconds.
        :return: None.
        """
        view_left = self.cam_x - 16
        view_right = self.cam_x + SCREEN_W + 16
        for sp in self.enemy_projectiles[:]:
            sp["ttl"] -= dt
            sp["x"] += sp["vx"] * dt
            sp["y"] += sp["vy"] * dt
            sp_rect = pygame.Rect(int(sp["x"]), int(sp["y"]), 6, 6)
            if (sp["ttl"] <= 0.0 or sp["x"] < view_left or sp["x"] > view_right
                    or any(sp_rect.colliderect(p) for p in self.platforms)):
                self.enemy_projectiles.remove(sp)
                continue
            if sp_rect.colliderect(self._player_rect()):
                self.enemy_projectiles.remove(sp)
                self.handle_damage()

    def _update_enemies(self, dt: float) -> None:
        """Moves all living enemies according to their kind and resolves contact.

        :param dt: Time step in seconds.
        :return: None.
        """
        for en in self.enemies:
            if not en["alive"]:
                continue
            kind = en["kind"]
            if kind == "flyer":
                en["x"] += en["dir"] * en["speed"] * dt
                if en["x"] < en["min_x"]:
                    en["x"] = en["min_x"]
                    en["dir"] = 1
                elif en["x"] > en["max_x"]:
                    en["x"] = en["max_x"]
                    en["dir"] = -1
                en["y"] = en["base_y"] + math.sin(self.anim_time * 2.0 + en["phase"]) * 18.0
            elif kind == "jumper":
                self._update_jumper(en, dt)
            elif kind == "charger":
                self._update_charger(en, dt)
            elif kind == "spitter":
                self._update_spitter(en, dt)
            else:  # walker, spiky
                en["x"] += en["dir"] * en["speed"] * dt
                if en["x"] < en["min_x"]:
                    en["x"] = en["min_x"]
                    en["dir"] = 1
                elif en["x"] > en["max_x"]:
                    en["x"] = en["max_x"]
                    en["dir"] = -1

            player_rect = self._player_rect()
            en_rect = self._enemy_rect(en)
            if not player_rect.colliderect(en_rect):
                continue
            if self.star_timer > 0.0:
                en["alive"] = False
                self.add_score(STOMP_SCORE)
                self._spawn_particles(en["x"] + 8, en["y"] + 8, (255, 220, 60), 6, 60.0)
                self.play_sound("confirm")
            elif kind == "spiky":
                # Spiky cannot be stomped: any contact damages the player.
                self.handle_damage()
                break
            elif self.pvy > 0 and player_rect.bottom - self.pvy * dt <= en_rect.top + 8:
                en["alive"] = False
                self.pvy = -260.0
                self.add_score(STOMP_SCORE)
                self._spawn_particles(en["x"] + 8, en["y"] + 8, (200, 200, 210), 6, 60.0)
                self.play_sound("confirm")
            else:
                self.handle_damage()
                break

    def _update_jumper(self, en: dict, dt: float) -> None:
        """Moves a jumper enemy: patrols and hops back onto its surface.

        :param en: The enemy state dictionary.
        :param dt: Time step in seconds.
        :return: None.
        """
        en["x"] += en["dir"] * en["speed"] * dt
        if en["x"] < en["min_x"]:
            en["x"] = en["min_x"]
            en["dir"] = 1
        elif en["x"] > en["max_x"]:
            en["x"] = en["max_x"]
            en["dir"] = -1
        grounded = en["y"] >= en["base_y"] - en["h"] - 0.5
        if grounded:
            en["y"] = en["base_y"] - en["h"]
            en["vy"] = 0.0
            en["hop_timer"] -= dt
            if en["hop_timer"] <= 0.0:
                en["vy"] = self._jumper_vy
                en["hop_timer"] = en["hop_interval"]
        else:
            en["vy"] = apply_gravity(en["vy"], self.gravity, dt)
        en["y"] = min(en["y"] + en["vy"] * dt, en["base_y"] - en["h"])

    def _update_charger(self, en: dict, dt: float) -> None:
        """Moves a charger enemy: patrols and rushes when the player is level with it.

        :param en: The enemy state dictionary.
        :param dt: Time step in seconds.
        :return: None.
        """
        en["x"] += en["dir"] * en["speed"] * dt
        if en["x"] < en["min_x"]:
            en["x"] = en["min_x"]
            en["dir"] = 1
        elif en["x"] > en["max_x"]:
            en["x"] = en["max_x"]
            en["dir"] = -1
        if en["cooldown"] > 0.0:
            en["cooldown"] = max(0.0, en["cooldown"] - dt)
        dx = (self.px + PLAYER_W / 2) - (en["x"] + en["w"] / 2)
        dy = (self.py + PLAYER_H / 2) - (en["y"] + en["h"] / 2)
        if en["cooldown"] <= 0.0 and abs(dy) <= self._charger_range_y and abs(dx) <= self._charger_range_x:
            en["rush"] = True
            if abs(dx) > 1.0:
                en["dir"] = 1 if dx > 0 else -1
            en["x"] += en["dir"] * en["speed"] * self._charger_mult * dt
        elif en["rush"]:
            en["rush"] = False
            en["cooldown"] = self._charger_cooldown
        en["x"] = max(en["min_x"], min(en["x"], en["max_x"]))

    def _update_spitter(self, en: dict, dt: float) -> None:
        """Moves a spitter enemy: stationary, fires at the player in range.

        :param en: The enemy state dictionary.
        :param dt: Time step in seconds.
        :return: None.
        """
        en["fire_timer"] -= dt
        dx = (self.px + PLAYER_W / 2) - (en["x"] + en["w"] / 2)
        if en["fire_timer"] <= 0.0 and abs(dx) <= self._spitter_range:
            direction = 1.0 if dx > 0 else -1.0
            self.enemy_projectiles.append({
                "x": en["x"] + (en["w"] if direction > 0 else -6),
                "y": en["y"] + 4,
                "vx": self._spitter_shot_speed * direction,
                "vy": 0.0,
                "ttl": ENEMY_SHOT_TTL,
            })
            en["fire_timer"] = self._spitter_interval
            self.play_sound("laser")

    def _update_hazards(self) -> None:
        """Applies spike damage when the player touches a hazard."""
        player_rect = self._player_rect()
        if any(player_rect.colliderect(h) for h in self.hazards):
            self.handle_damage()

    def _spawn_particles(self, x: float, y: float, color: tuple[int, int, int],
                         count: int, spread: float) -> None:
        """Spawns cosmetic particles from the pooled particle list.

        :param x: World x of the particle origin.
        :param y: World y of the particle origin.
        :param color: The particle color.
        :param count: Number of particles to spawn.
        :param spread: Horizontal speed spread in px/s.
        :return: None.
        """
        for _ in range(count):
            if len(self.particles) >= 40:
                return
            self.particles.append({
                "x": x + self._fx_rng.uniform(-4, 4),
                "y": y + self._fx_rng.uniform(-2, 2),
                "vx": self._fx_rng.uniform(-spread, spread),
                "vy": self._fx_rng.uniform(-60.0, -10.0),
                "ttl": self._fx_rng.uniform(0.25, 0.5),
                "color": color,
            })

    def _update_particles(self, dt: float) -> None:
        """Advances and expires cosmetic particles.

        :param dt: Time step in seconds.
        :return: None.
        """
        for p in self.particles[:]:
            p["ttl"] -= dt
            if p["ttl"] <= 0.0:
                self.particles.remove(p)
                continue
            p["vy"] += 200.0 * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt

    def _collect_items(self) -> None:
        """Applies coin and item pickups touched by the player."""
        player_rect = self._player_rect()
        for coin in self.coins:
            if not coin["collected"] and player_rect.colliderect(coin["rect"]):
                coin["collected"] = True
                self.coins_collected += 1
                self.add_score(COIN_SCORE)
                self._spawn_particles(coin["x"] + 4, coin["y"] + 5, (255, 220, 60), 4, 20.0)
                self.play_sound("score")

        for pw in self.powerups:
            if pw["collected"] or not player_rect.colliderect(pw["rect"]):
                continue
            pw["collected"] = True
            if pw["type"] == "gun":
                self.has_gun = True
                self.add_score(GUN_SCORE)
            elif pw["type"] == "star":
                self.star_timer = STAR_DURATION
                self.add_score(STAR_SCORE)
            elif pw["type"] == "clock":
                # Bankable up to one full bonus clock above the level limit.
                self.time_remaining = min(self.time_remaining + self._clock_bonus,
                                          self.time_limit + self._clock_bonus)
                self._low_time_warned = self.time_remaining <= self._low_time_at
                self.add_score(CLOCK_SCORE)
            else:
                self.lives += 1
                self.add_score(LIFE_SCORE)
            self.play_sound("score")

    def _complete_level(self) -> None:
        """Finishes the level, advancing to the next one or winning the game."""
        self.level += 1
        self.add_score(LEVEL_SCORE)
        self.play_sound("confirm")
        if self.level > self.max_levels:
            self.game_won = True
        else:
            self._setup_level()

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def _cache_background(self) -> None:
        """Pre-renders the sky gradient and the two parallax layers.

        Called once per level so ``render`` never allocates surfaces.
        """
        theme = self._theme()
        top, bottom = theme["sky"]
        bg = pygame.Surface((SCREEN_W, SCREEN_H))
        for y in range(0, SCREEN_H, 2):
            t = y / SCREEN_H
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            pygame.draw.rect(bg, color, (0, y, SCREEN_W, 2))
        self._bg = bg
        self._bg_far = self._build_parallax_layer(theme, far=True)
        self._bg_near = self._build_parallax_layer(theme, far=False)

    def _build_parallax_layer(self, theme: dict, far: bool) -> pygame.Surface:
        """Builds one tileable parallax layer for the world theme.

        :param theme: The world theme dictionary.
        :param far: True for the far layer (drawn at 0.2x camera speed).
        :return: The tileable parallax surface.
        """
        layer = pygame.Surface((PARALLAX_W, SCREEN_H), pygame.SRCALPHA)
        rng = random.Random(101 if far else 202)
        accent = theme["accent"]
        color = accent if far else _darken(accent, 0.7)
        deco = theme["decor"]
        if deco == "hills":
            for _ in range(4):
                x, w = rng.randint(0, PARALLAX_W - 130), rng.randint(90, 130)
                y = 150 if far else 170
                for off in (-PARALLAX_W, 0, PARALLAX_W):
                    pygame.draw.ellipse(layer, color, (x + off, y, w, 100))
        elif deco == "stalactites":
            for _ in range(6):
                x, w, h = rng.randint(0, PARALLAX_W - 40), rng.randint(20, 40), rng.randint(30, 80)
                y0 = 0 if far else SCREEN_H
                for off in (-PARALLAX_W, 0, PARALLAX_W):
                    pts = ([(x + off, y0), (x + w + off, y0), (x + w // 2 + off, y0 + h)] if far
                           else [(x + off, y0), (x + w + off, y0), (x + w // 2 + off, y0 - h)])
                    pygame.draw.polygon(layer, color, pts)
        elif deco == "pillars":
            for _ in range(4):
                x, w = rng.randint(0, PARALLAX_W - 30), rng.randint(16, 28)
                for off in (-PARALLAX_W, 0, PARALLAX_W):
                    pygame.draw.rect(layer, color, (x + off, 50 if far else 30, w, 170))
        else:  # clouds
            for _ in range(5):
                x, y = rng.randint(0, PARALLAX_W - 50), rng.randint(20, 100)
                r = 14 if far else 9
                for off in (-PARALLAX_W, 0, PARALLAX_W):
                    pygame.draw.circle(layer, color, (x + 12 + off, y), r)
                    pygame.draw.circle(layer, color, (x + 24 + off, y - 4), r + 2)
                    pygame.draw.circle(layer, color, (x + 36 + off, y), r)
        return layer

    def _blit_parallax(self, surface: pygame.Surface, layer: pygame.Surface, factor: float) -> None:
        """Draws a tileable parallax layer wrapped across the screen.

        :param surface: The target surface.
        :param layer: The tileable parallax surface.
        :param factor: Camera speed factor of the layer.
        :return: None.
        """
        off = -int(self.cam_x * factor) % PARALLAX_W
        surface.blit(layer, (off - PARALLAX_W, 0))
        surface.blit(layer, (off, 0))

    @staticmethod
    def _in_view(rect: pygame.Rect, cam_x: float) -> bool:
        """Checks whether a world rect intersects the culled camera viewport.

        :param rect: The world-space rect.
        :param cam_x: The camera x offset.
        :return: True when the rect should be drawn.
        """
        margin = 32
        return rect.right >= cam_x - margin and rect.left <= cam_x + SCREEN_W + margin

    def render(self, surface: pygame.Surface) -> None:
        """Renders the world, the entities in view, the HUD and the debug overlay.

        :param surface: The target surface (320x240 virtual resolution).
        :return: None.
        """
        theme = self._theme()
        surface.blit(self._bg, (0, 0))
        self._blit_parallax(surface, self._bg_far, 0.2)
        self._blit_parallax(surface, self._bg_near, 0.5)
        off = int(self.cam_x)

        for p in self.platforms:
            if self._in_view(p, self.cam_x):
                self._draw_block(surface, p, theme, off)

        for h in self.hazards:
            if self._in_view(h, self.cam_x):
                pts = [(h.left - off, h.bottom), (h.left - off + h.width // 2, h.top),
                       (h.right - off, h.bottom)]
                pygame.draw.polygon(surface, (200, 200, 215), pts)
                pygame.draw.polygon(surface, (255, 60, 60), pts, 2)

        self._draw_flag(surface, off)

        for coin in self.coins:
            if not coin["collected"] and self._in_view(coin["rect"], self.cam_x):
                self._draw_coin(surface, coin, off)

        for pw in self.powerups:
            if not pw["collected"] and self._in_view(pw["rect"], self.cam_x):
                self._draw_powerup(surface, pw, off)

        for en in self.enemies:
            if en["alive"] and self._in_view(self._enemy_rect(en), self.cam_x):
                self._draw_enemy(surface, en, off)

        self._draw_player(surface, off)

        for pr in self.projectiles:
            pygame.draw.circle(surface, (255, 160, 40), (int(pr["x"]) - off, int(pr["y"])), 3)
            pygame.draw.circle(surface, (255, 240, 120), (int(pr["x"]) - off, int(pr["y"])), 1)
        for sp in self.enemy_projectiles:
            pygame.draw.circle(surface, (170, 90, 255), (int(sp["x"]) - off, int(sp["y"])), 3)
            pygame.draw.circle(surface, (220, 180, 255), (int(sp["x"]) - off, int(sp["y"])), 1)

        for p in self.particles:
            pygame.draw.rect(surface, p["color"],
                             (int(p["x"]) - off, int(p["y"]), 2, 2))

        self._draw_hud(surface, theme)

    def _draw_block(self, surface: pygame.Surface, rect: pygame.Rect,
                    theme: dict, off: int) -> None:
        """Draws one terrain block as an 8 px tile grid with edge highlights.

        The drawing is clipped to the camera viewport.

        :param surface: The target surface.
        :param rect: The world-space terrain rect.
        :param theme: The world theme dictionary.
        :param off: The camera x offset in px.
        :return: None.
        """
        left = rect.left - off
        right = min(rect.right - off, SCREEN_W + 8)
        if right <= 0 or left >= SCREEN_W:
            return
        clip = pygame.Rect(int(left), rect.top, int(right - left), rect.height)
        surface.set_clip(clip)
        pygame.draw.rect(surface, theme["ground"], clip)
        for y in range(rect.top + 8, rect.bottom, 8):
            pygame.draw.line(surface, theme["brick"], (clip.left, y), (clip.right, y))
        for row, y in enumerate(range(rect.top, rect.bottom, 8)):
            offset = 8 if row % 2 else 0
            for x in range(clip.left + offset, clip.right, 16):
                pygame.draw.line(surface, theme["brick"], (x, y), (x, y + 8))
        pygame.draw.rect(surface, theme["top"], (clip.left, clip.top, clip.width, 4))
        pygame.draw.line(surface, _darken(theme["ground"], 0.7),
                         (clip.right - 2, clip.top), (clip.right - 2, clip.bottom))
        surface.set_clip(None)

    def _draw_flag(self, surface: pygame.Surface, off: int) -> None:
        """Draws the goal flag at the end of the level.

        :param surface: The target surface.
        :param off: The camera x offset in px.
        :return: None.
        """
        x = self.goal_x - off
        pygame.draw.rect(surface, (220, 220, 230), (x, 118, 3, GROUND_Y - 118))
        pygame.draw.circle(surface, (255, 215, 0), (x + 1, 116), 3)
        pygame.draw.polygon(surface, (255, 70, 70),
                            [(x + 3, 120), (x + 16, 126), (x + 3, 132)])

    def _draw_coin(self, surface: pygame.Surface, coin: dict, off: int) -> None:
        """Draws one spinning coin.

        :param surface: The target surface.
        :param coin: The coin state dictionary.
        :param off: The camera x offset in px.
        :return: None.
        """
        squash = abs(math.cos(self.anim_time * 5.0 + coin["x"] * 0.1))
        w = max(2, int(8 * squash))
        cx, cy = int(coin["x"]) - off + 4, int(coin["y"]) + 5
        pygame.draw.ellipse(surface, (255, 200, 40), (cx - w // 2, cy - 5, w, 10))
        pygame.draw.ellipse(surface, (255, 240, 150), (cx - w // 2 + 1, cy - 4, max(1, w // 3), 4))

    def _draw_powerup(self, surface: pygame.Surface, pw: dict, off: int) -> None:
        """Draws one power-up or clock item.

        :param surface: The target surface.
        :param pw: The item state dictionary.
        :param off: The camera x offset in px.
        :return: None.
        """
        x, y = int(pw["x"]) - off, int(pw["y"])
        if pw["type"] == "gun":
            pygame.draw.circle(surface, (255, 120, 40), (x + 6, y + 4), 5)
            pygame.draw.circle(surface, (255, 230, 60), (x + 6, y + 4), 3)
            pygame.draw.rect(surface, (40, 200, 80), (x + 5, y + 8, 2, 6))
        elif pw["type"] == "star":
            pygame.draw.polygon(surface, (255, 230, 60), _star_points(x + 6, y + 6, 7, 3))
        elif pw["type"] == "clock":
            pygame.draw.circle(surface, (240, 240, 250), (x + 6, y + 6), 6)
            pygame.draw.circle(surface, (60, 70, 110), (x + 6, y + 6), 6, 2)
            pygame.draw.line(surface, (60, 70, 110), (x + 6, y + 6), (x + 6, y + 2), 1)
            pygame.draw.line(surface, (60, 70, 110), (x + 6, y + 6), (x + 9, y + 7), 1)
        else:
            pygame.draw.ellipse(surface, (235, 40, 50), (x, y, 12, 8))
            pygame.draw.rect(surface, (250, 235, 210), (x + 3, y + 6, 6, 6))
            pygame.draw.circle(surface, (255, 255, 255), (x + 3, y + 3), 1)
            pygame.draw.circle(surface, (255, 255, 255), (x + 8, y + 3), 1)

    def _draw_enemy(self, surface: pygame.Surface, en: dict, off: int) -> None:
        """Draws one enemy with a per-kind silhouette and animation.

        :param surface: The target surface.
        :param en: The enemy state dictionary.
        :param off: The camera x offset in px.
        :return: None.
        """
        x, y = int(en["x"]) - off, int(en["y"])
        kind = en["kind"]
        if kind == "flyer":
            flap = 4 if int(self.anim_time * 10) % 2 else -2
            pygame.draw.ellipse(surface, (170, 90, 255), (x - 4, y + flap, 24, 8))
            pygame.draw.ellipse(surface, (110, 40, 200), (x + 2, y + 3, 12, 11))
            pygame.draw.rect(surface, (255, 255, 255), (x + 4, y + 5, 3, 3))
            pygame.draw.rect(surface, (255, 255, 255), (x + 9, y + 5, 3, 3))
        elif kind == "spiky":
            body = (120, 60, 130)
            for i in range(4):
                sx = x + 2 + i * 4
                pygame.draw.polygon(surface, (200, 200, 215),
                                    [(sx, y + 4), (sx + 3, y + 4), (sx + 1, y)])
            pygame.draw.ellipse(surface, body, (x, y + 3, 16, 13))
            pygame.draw.rect(surface, _darken(body, 0.7), (x, y + 13, 16, 3))
            pygame.draw.rect(surface, (255, 60, 60), (x + 3, y + 6, 3, 3))
            pygame.draw.rect(surface, (255, 60, 60), (x + 10, y + 6, 3, 3))
        elif kind == "jumper":
            squash = 3 if en["y"] >= en["base_y"] - en["h"] - 0.5 else -2
            pygame.draw.ellipse(surface, (60, 160, 90), (x, y + squash // 2, 16, 16 - squash))
            pygame.draw.rect(surface, (255, 255, 255), (x + 3, y + 4, 4, 4))
            pygame.draw.rect(surface, (255, 255, 255), (x + 9, y + 4, 4, 4))
            pygame.draw.rect(surface, (0, 0, 0), (x + 4, y + 5, 2, 2))
            pygame.draw.rect(surface, (0, 0, 0), (x + 10, y + 5, 2, 2))
        elif kind == "charger":
            lean = 2 if en.get("rush") else 0
            pygame.draw.ellipse(surface, (200, 120, 40), (x + lean, y, 16, 12))
            pygame.draw.rect(surface, (140, 80, 25), (x + lean, y + 12, 16, 4))
            pygame.draw.polygon(surface, (240, 220, 200), [(x + 16 + lean, y + 2),
                                                           (x + 16 + lean, y + 8), (x + 12 + lean, y + 5)])
            pygame.draw.rect(surface, (255, 255, 255), (x + 8 + lean, y + 3, 4, 4))
            pygame.draw.rect(surface, (0, 0, 0), (x + 10 + lean, y + 4, 2, 2))
        elif kind == "spitter":
            recoil = 1 if en["fire_timer"] > self._spitter_interval - 0.15 else 0
            pygame.draw.ellipse(surface, (90, 110, 200), (x - recoil, y + 2, 16, 12))
            pygame.draw.circle(surface, (60, 70, 150), (x + 8 - recoil, y + 8), 5)
            pygame.draw.circle(surface, (150, 170, 255), (x + 8 - recoil, y + 8), 2)
        else:  # walker
            pygame.draw.ellipse(surface, (150, 80, 40), (x, y, 16, 12))
            pygame.draw.rect(surface, (90, 50, 25), (x, y + 12, 16, 4))
            pygame.draw.rect(surface, (255, 255, 255), (x + 3, y + 4, 4, 4))
            pygame.draw.rect(surface, (255, 255, 255), (x + 9, y + 4, 4, 4))
            pygame.draw.rect(surface, (0, 0, 0), (x + 4, y + 5, 2, 2))
            pygame.draw.rect(surface, (0, 0, 0), (x + 10, y + 5, 2, 2))

    def _draw_player(self, surface: pygame.Surface, off: int) -> None:
        """Draws the player with walk/jump poses and state colors.

        :param surface: The target surface.
        :param off: The camera x offset in px.
        :return: None.
        """
        visible = self.invulnerable_timer <= 0 or (pygame.time.get_ticks() // 100) % 2 == 0
        if not visible:
            return
        x, y = int(self.px) - off, int(self.py)
        if self.star_timer > 0.0:
            palette = ((255, 60, 60), (255, 220, 40), (60, 255, 120), (60, 200, 255))
            cap = palette[int(self.anim_time * 12) % len(palette)]
            body = (40, 40, 60)
        elif self.has_gun:
            cap = (220, 60, 40)
            body = (250, 250, 250)
        else:
            cap = (220, 40, 40)
            body = (40, 80, 220)
        pygame.draw.rect(surface, cap, (x + 2, y, 12, 4), border_radius=2)
        pygame.draw.rect(surface, (255, 200, 160), (x + 3, y + 4, 10, 6))
        eye = x + 5 if self.facing > 0 else x + 9
        pygame.draw.rect(surface, (0, 0, 0), (eye, y + 6, 2, 2))
        pygame.draw.rect(surface, (0, 0, 0), (eye + 5 * self.facing, y + 6, 2, 2))
        pygame.draw.rect(surface, cap, (x + 2, y + 10, 12, 4))
        pygame.draw.rect(surface, body, (x + 3, y + 14, 10, 6))
        # Simple walk cycle: the legs alternate while moving on the ground.
        stride = 1 if (self.pvx != 0 and self.is_grounded
                       and int(self.anim_time * 10) % 2 == 0) else 0
        pygame.draw.rect(surface, (110, 65, 30), (x + 1, y + 17 + stride, 5, 3 - stride))
        pygame.draw.rect(surface, (110, 65, 30), (x + 10, y + 17 + (1 - stride), 5, 2 + stride))

    def _draw_hud(self, surface: pygame.Surface, theme: dict) -> None:
        """Draws the compact two-row HUD (status row and score row).

        :param surface: The target surface.
        :param theme: The world theme dictionary.
        :return: None.
        """
        pygame.draw.rect(surface, (10, 12, 20), (0, 0, SCREEN_W, 22))
        world_index = min(len(WORLDS) - 1, (self.level - 1) // 5)
        stage = ((self.level - 1) % 5) + 1
        time_color = (255, 80, 80) if self.time_remaining <= self._low_time_at else (200, 220, 255)

        # Status row: world / stage / coin / level info on the left,
        # lives and remaining time right-aligned.
        hud_stage = self.font.render(
            f"{theme['name']} {world_index + 1}-{stage} "
            f"C{self.coins_collected} {self.level}/{self.max_levels}", True, (200, 220, 255))
        surface.blit(hud_stage, (4, 2))

        hud_lives = self.font.render(f"L{self.lives}", True, (200, 220, 255))
        hud_time = self.font.render(
            f"T{max(0, math.ceil(self.time_remaining))}", True, time_color)
        lives_x = SCREEN_W - hud_lives.get_width() - 4
        time_x = lives_x - hud_time.get_width() - 8
        surface.blit(hud_time, (time_x, 2))
        surface.blit(hud_lives, (lives_x, 2))

        # Score: drawn independently (not via BaseGame.render_ui) at bottom-left.
        hud2 = self.font.render(f"SCORE {self.score}", True, (255, 255, 255))
        surface.blit(hud2, (4, SCREEN_H - 14))
        if self.star_timer > 0.0:
            indicator = self.font.render("STAR", True, (255, 230, 60))
        elif self.has_gun:
            indicator = self.font.render("FIRE", True, (255, 120, 40))
        else:
            indicator = None
        if indicator is not None:
            surface.blit(indicator, (SCREEN_W - indicator.get_width() - 4, 11))
        if self._debug_overlay and self.level_time > 0.5:
            speed = self.px / self.level_time
            dbg = self.font.render(
                f"t={self.level_time:.1f}s x={int(self.px)} v={speed:.0f}px/s",
                True, (120, 255, 120))
            surface.blit(dbg, (4, SCREEN_H - 30))
