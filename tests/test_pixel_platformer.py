from __future__ import annotations

import itertools
import math
import os
import unittest

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame

from pocket_games.core.input import InputManager
from pocket_games.games import pixel_platformer as pp
from pocket_games.games.pixel_platformer import (
    CLOCK_BONUS,
    GAP_MIN,
    GAP_REACH,
    GROUND_Y,
    LOW_TIME_AT,
    MAX_CLOCKS,
    MAX_LEVELS,
    MAX_PIT,
    MAX_RISE,
    PLATFORM_MAX_W,
    PLATFORM_MIN_W,
    SPAWN_INVULNERABILITY,
    STAR_DURATION,
    TIMER_BASE,
    TIMER_DECREMENT,
    TIMER_FLOOR,
    PixelPlatformerGame,
)


class MockEngine:
    def __init__(self) -> None:
        self.screen = pygame.Surface((320, 240))
        self.input = InputManager()
        self.audio = type("MockAudio", (), {"play": lambda s, name: None})()
        self.settings = type("MockSettings", (), {"language": "English"})()
        self.highscores = None


def make_enemy(kind: str, x: float, y: float, **extra) -> dict:
    """Builds an enemy dict with the common defaults plus per-kind fields."""
    en = {
        "kind": kind, "x": x, "y": y, "w": 16, "h": 16, "dir": 1,
        "speed": 40.0, "min_x": 0.0, "max_x": 300.0, "base_y": float(y + 16),
        "phase": 0.0, "alive": True,
    }
    if kind == "jumper":
        en.update({"vy": 0.0, "hop_interval": 1.5, "hop_timer": 1.5})
    elif kind == "charger":
        en.update({"rush": False, "cooldown": 0.0})
    elif kind == "spitter":
        en.update({"speed": 0.0, "fire_timer": 2.5})
    en.update(extra)
    return en


def make_item(x: float, y: float, type_: str) -> dict:
    """Builds a power-up/clock item dict with a precomputed rect."""
    return {"x": x, "y": y, "type": type_, "collected": False,
            "rect": pygame.Rect(int(x), int(y), 12, 12)}


def make_coin(x: float, y: float) -> dict:
    """Builds a coin dict with a precomputed rect."""
    return {"x": x, "y": y, "collected": False,
            "rect": pygame.Rect(int(x), int(y), 8, 10)}


class TestPixelPlatformer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        pygame.init()
        pygame.display.set_mode((320, 240))

    def make_game(self, level: int = 1) -> PixelPlatformerGame:
        game = PixelPlatformerGame(MockEngine())
        game.showing_intro = False
        game.level = level
        game._setup_level()
        game.invulnerable_timer = 0.0
        return game

    # ------------------------------------------------------------------
    # Initial state and basic player physics
    # ------------------------------------------------------------------

    def test_initial_state(self) -> None:
        game = self.make_game()
        self.assertEqual(game.lives, 3)
        self.assertEqual(game.level, 1)
        self.assertEqual(game.max_levels, MAX_LEVELS)
        self.assertFalse(game.has_gun)
        self.assertGreater(len(game.platforms), 0)
        self.assertEqual(game.cam_x, 0.0)
        self.assertEqual(game.time_remaining, TIMER_BASE)

    def test_level_width_matches_generated_chunks(self) -> None:
        game = self.make_game()
        self.assertEqual(game.level_width, game.chunks[-1]["end_x"])
        self.assertGreaterEqual(game.level_width, 3700)
        self.assertLessEqual(game.level_width, pp.LEVEL_WIDTH_BASE + 700)

    def test_goal_is_at_level_end(self) -> None:
        game = self.make_game()
        self.assertEqual(game.goal_x, game.level_width - 40)

    def test_space_key_makes_player_jump_from_ground(self) -> None:
        game = self.make_game()
        game.powerups = []
        game.enemies = []
        game.hazards = []
        game.px, game.py = 40.0, GROUND_Y - 20.0
        game.pvy = 0.0
        game.engine.input.keys_just_pressed = {pygame.K_SPACE}
        game.handle_input()
        self.assertLess(game.pvy, 0.0)
        self.assertFalse(game.is_grounded)

    def test_space_key_jump_works_after_landing(self) -> None:
        game = self.make_game()
        game.powerups = []
        game.enemies = []
        game.hazards = []
        game.px, game.py = 40.0, 140.0
        for _ in range(120):
            game.engine.input.keys_just_pressed = set()
            game.handle_input()
            game.update(0.016)
        self.assertAlmostEqual(game.py, GROUND_Y - 20.0, delta=1.0)
        game.engine.input.keys_just_pressed = {pygame.K_SPACE}
        game.handle_input()
        self.assertLess(game.pvy, 0.0)

    def test_player_can_move_past_the_old_screen_width(self) -> None:
        game = self.make_game()
        game.enemies = []
        game.hazards = []
        game.px = 500.0
        game.py = GROUND_Y - 20.0
        game.update(0.016)
        self.assertEqual(game.px, 500.0)

    def test_level_time_uses_dedicated_counter(self) -> None:
        game = self.make_game()
        game.enemies = []
        game.py = GROUND_Y - 20.0
        for _ in range(10):
            game.update(0.1)
        self.assertAlmostEqual(game.level_time, 1.0, delta=0.001)

    def test_elapsed_time_counts_once_per_update(self) -> None:
        game = self.make_game()
        game.enemies = []
        game.py = GROUND_Y - 20.0
        game.update(0.1)
        self.assertAlmostEqual(game.elapsed_time, 0.1, delta=0.001)

    # ------------------------------------------------------------------
    # Camera
    # ------------------------------------------------------------------

    def test_camera_starts_clamped_at_zero(self) -> None:
        game = self.make_game()
        self.assertEqual(game.cam_x, 0.0)

    def test_camera_follows_player_to_the_right(self) -> None:
        game = self.make_game()
        game.enemies = []
        game.px = 1000.0
        game.py = GROUND_Y - 20.0
        for _ in range(120):
            game.update(0.016)
        self.assertGreater(game.cam_x, 500.0)
        self.assertEqual(game.facing, 1)

    def test_camera_is_clamped_to_level_bounds(self) -> None:
        game = self.make_game()
        game.enemies = []
        game.px = game.level_width - pp.PLAYER_W
        game.py = GROUND_Y - 20.0
        for _ in range(240):
            game.update(0.016)
        self.assertLessEqual(game.cam_x, game.level_width - 320)
        self.assertGreaterEqual(game.cam_x, 0.0)

    def test_camera_resets_on_respawn(self) -> None:
        game = self.make_game()
        game.cam_x = 500.0
        game.px = 500.0
        game.py = 260.0  # fall into a pit
        game.update(0.016)
        self.assertEqual(game.cam_x, 0.0)
        self.assertEqual(game.px, 40.0)

    def test_camera_smoothing_is_dt_independent(self) -> None:
        g1 = self.make_game()
        g2 = self.make_game()
        for game in (g1, g2):
            game.enemies = []
            game.px = 1000.0
            game.py = GROUND_Y - 20.0
        for _ in range(50):
            g1.update(0.08)
        for _ in range(100):
            g2.update(0.04)
        self.assertAlmostEqual(g1.cam_x, g2.cam_x, delta=10.0)

    # ------------------------------------------------------------------
    # Level timer
    # ------------------------------------------------------------------

    def test_time_limit_decreases_by_one_second_per_level(self) -> None:
        self.assertEqual(self.make_game(1).time_limit, TIMER_BASE)
        self.assertEqual(self.make_game(2).time_limit, TIMER_BASE - TIMER_DECREMENT)
        self.assertEqual(self.make_game(20).time_limit, TIMER_BASE - 19 * TIMER_DECREMENT)
        self.assertEqual(self.make_game(20).time_limit, 61.0)

    def test_time_limit_never_drops_below_floor(self) -> None:
        game = self.make_game()
        game.level = 200
        game._setup_level()
        self.assertEqual(game.time_limit, TIMER_FLOOR)

    def test_timer_decrements_with_dt(self) -> None:
        game = self.make_game()
        game.enemies = []
        game.py = GROUND_Y - 20.0
        before = game.time_remaining
        for _ in range(5):
            game.update(0.1)
        self.assertAlmostEqual(game.time_remaining, before - 0.5, delta=0.001)

    def test_timer_expiry_costs_a_life_and_restores_time(self) -> None:
        game = self.make_game()
        game.enemies = []
        game.time_remaining = 0.01
        game.update(0.016)
        self.assertEqual(game.lives, 2)
        self.assertEqual(game.time_remaining, game.time_limit)

    def test_timer_expiry_bypasses_the_gun(self) -> None:
        game = self.make_game()
        game.enemies = []
        game.has_gun = True
        game.time_remaining = 0.01
        game.update(0.016)
        self.assertEqual(game.lives, 2)

    def test_timer_is_frozen_while_paused(self) -> None:
        game = self.make_game()
        game.paused = True
        before = game.time_remaining
        game.update(1.0)
        self.assertEqual(game.time_remaining, before)

    def test_goal_check_happens_before_timer_expiry(self) -> None:
        game = self.make_game()
        game.enemies = []
        game.time_remaining = 0.005
        game.px = game.goal_x - pp.PLAYER_W + 2.0
        game.py = GROUND_Y - 20.0
        game.update(0.016)
        self.assertEqual(game.level, 2)
        self.assertEqual(game.lives, 3)

    def test_low_time_warning_fires_once(self) -> None:
        game = self.make_game()
        game.enemies = []
        game.py = GROUND_Y - 20.0
        game.time_remaining = LOW_TIME_AT + 0.4
        for _ in range(5):
            game.update(0.1)
        self.assertTrue(game._low_time_warned)

    def test_low_time_warning_resets_on_respawn(self) -> None:
        game = self.make_game()
        game._low_time_warned = True
        game.time_remaining = 0.01
        game.update(0.016)
        self.assertFalse(game._low_time_warned)

    # ------------------------------------------------------------------
    # Power-ups and items
    # ------------------------------------------------------------------

    def test_powerup_life_gain(self) -> None:
        game = self.make_game()
        game.powerups = [make_item(game.px, game.py, "life")]
        game.update(0.016)
        self.assertEqual(game.lives, 4)
        self.assertTrue(game.powerups[0]["collected"])

    def test_gun_powerup_enables_shooting(self) -> None:
        game = self.make_game()
        game.powerups = [make_item(game.px, game.py, "gun")]
        game.update(0.016)
        self.assertTrue(game.has_gun)
        game.engine.input.is_key_just_pressed = lambda key: key == pygame.K_z
        game.handle_input()
        self.assertEqual(len(game.projectiles), 1)

    def test_star_powerup_grants_temporary_invulnerability(self) -> None:
        game = self.make_game()
        game.powerups = [make_item(game.px, game.py, "star")]
        game.update(0.016)
        self.assertGreater(game.star_timer, STAR_DURATION - 0.1)
        game.lives = 3
        game.handle_damage()
        self.assertEqual(game.lives, 3)

    def test_star_timer_expires(self) -> None:
        game = self.make_game()
        game.star_timer = 0.5
        game.update(1.0)
        self.assertEqual(game.star_timer, 0.0)

    def test_clock_adds_time_up_to_the_bank_cap(self) -> None:
        game = self.make_game()
        game.powerups = [make_item(game.px, game.py, "clock")]
        game.time_remaining = game.time_limit - 2.0
        game.update(0.016)
        self.assertAlmostEqual(game.time_remaining, game.time_limit + 3.0, delta=0.05)

    def test_clock_is_capped_at_limit_plus_bonus(self) -> None:
        game = self.make_game()
        game.powerups = [make_item(game.px, game.py, "clock")]
        game.time_remaining = game.time_limit
        game.update(0.016)
        self.assertAlmostEqual(game.time_remaining, game.time_limit + CLOCK_BONUS, delta=0.05)

    def test_coins_are_collected(self) -> None:
        game = self.make_game()
        game.powerups = []
        game.coins = [make_coin(100.0, 180.0)]
        coin = game.coins[0]
        game.px, game.py = coin["x"], coin["y"]
        game.update(0.016)
        self.assertTrue(coin["collected"])
        self.assertEqual(game.coins_collected, 1)
        self.assertGreater(game.score, 0)

    # ------------------------------------------------------------------
    # Enemies: walker, flyer, jumper, charger, spitter, spiky
    # ------------------------------------------------------------------

    def test_stomping_enemy_kills_it_and_bounces(self) -> None:
        game = self.make_game()
        game.powerups = []
        game.enemies = [make_enemy("walker", 100.0, 100.0)]
        game.px, game.py = 100.0, 84.0
        game.pvy = 200.0
        game.update(0.016)
        self.assertFalse(game.enemies[0]["alive"])
        self.assertLess(game.pvy, 0.0)
        self.assertEqual(game.lives, 3)

    def test_side_contact_costs_life(self) -> None:
        game = self.make_game()
        game.powerups = []
        game.enemies = [make_enemy("walker", 100.0, 185.0)]
        game.px, game.py = 100.0, 185.0
        game.pvy = 0.0
        game.update(0.016)
        self.assertEqual(game.lives, 2)

    def test_flyer_moves_vertically_in_sine_wave(self) -> None:
        game = self.make_game(level=6)
        flyers = [e for e in game.enemies if e["kind"] == "flyer"]
        self.assertGreater(len(flyers), 0)
        flyer = flyers[0]
        flyer["x"] = 150.0
        flyer["y"] = 80.0
        start_y = flyer["y"]
        game.px, game.py = 0.0, 0.0
        game.anim_time = 0.0
        game.update(0.1)
        self.assertNotEqual(flyer["y"], start_y)

    def test_walker_turns_at_patrol_boundary(self) -> None:
        game = self.make_game()
        game.powerups = []
        game.px, game.py = 0.0, 0.0
        walker = make_enemy("walker", 200.0, 170.0, speed=100.0, min_x=100.0, max_x=210.0)
        game.enemies = [walker]
        game.update(0.2)
        self.assertEqual(walker["dir"], -1)
        self.assertLessEqual(walker["x"], 210.0)

    def test_jumper_hops_periodically(self) -> None:
        game = self.make_game(level=5)
        game.enemies = [make_enemy("jumper", 200.0, GROUND_Y - 16.0,
                                   hop_interval=0.2, hop_timer=0.1)]
        game.powerups = []
        game.px, game.py = 10.0, GROUND_Y - 20.0
        ys = []
        for _ in range(60):
            game.update(0.016)
            ys.append(game.enemies[0]["y"])
        self.assertLess(min(ys), GROUND_Y - 16.0 - 4)
        self.assertAlmostEqual(max(ys), GROUND_Y - 16.0, delta=1.0)

    def test_charger_rushes_toward_level_player(self) -> None:
        game = self.make_game(level=8)
        grounds = sorted(game.ground, key=lambda g: g.width, reverse=True)
        surface = grounds[0]
        self.assertGreaterEqual(surface.width, 180)
        charger = make_enemy("charger", float(surface.left + 40), GROUND_Y - 16.0,
                             min_x=float(surface.left), max_x=float(surface.right - 16))
        game.enemies = [charger]
        game.powerups = []
        game.px = charger["x"] + 100.0
        game.py = GROUND_Y - 20.0
        start = charger["x"]
        game.update(0.2)
        self.assertTrue(charger["rush"])
        self.assertEqual(charger["dir"], 1)
        self.assertGreater(charger["x"], start)

    def test_charger_stops_rushing_when_player_leaves_the_band(self) -> None:
        game = self.make_game(level=8)
        charger = make_enemy("charger", 200.0, GROUND_Y - 16.0, rush=True)
        game.enemies = [charger]
        game.powerups = []
        game.px, game.py = 0.0, 0.0
        game.update(0.016)
        self.assertFalse(charger["rush"])
        self.assertGreater(charger["cooldown"], 0.0)

    def test_charger_stays_within_patrol_bounds(self) -> None:
        game = self.make_game(level=8)
        charger = make_enemy("charger", 290.0, GROUND_Y - 16.0,
                             min_x=100.0, max_x=300.0)
        game.enemies = [charger]
        game.powerups = []
        game.px, game.py = 292.0, GROUND_Y - 20.0
        for _ in range(30):
            game.update(0.016)
        self.assertLessEqual(charger["x"], 300.0)

    def test_spitter_fires_at_player_in_range(self) -> None:
        game = self.make_game(level=10)
        spitter = make_enemy("spitter", 200.0, GROUND_Y - 16.0,
                             speed=0.0, fire_timer=0.01)
        game.enemies = [spitter]
        game.powerups = []
        game.px, game.py = 100.0, GROUND_Y - 20.0
        game.update(0.016)
        self.assertEqual(len(game.enemy_projectiles), 1)
        self.assertEqual(len(game.projectiles), 0)

    def test_spitter_does_not_fire_out_of_range(self) -> None:
        game = self.make_game(level=10)
        spitter = make_enemy("spitter", 250.0, GROUND_Y - 16.0,
                             speed=0.0, fire_timer=0.01)
        game.enemies = [spitter]
        game.powerups = []
        game.px, game.py = 0.0, GROUND_Y - 20.0
        game.update(0.016)
        self.assertEqual(len(game.enemy_projectiles), 0)

    def test_enemy_projectiles_damage_the_player(self) -> None:
        game = self.make_game()
        game.powerups = []
        game.enemies = []
        game.px, game.py = 100.0, 100.0
        game.enemy_projectiles = [{"x": 100.0, "y": 100.0, "vx": 0.0, "vy": 0.0, "ttl": 4.0}]
        game.update(0.016)
        self.assertEqual(game.lives, 2)
        self.assertEqual(len(game.enemy_projectiles), 0)

    def test_spiky_cannot_be_stomped(self) -> None:
        game = self.make_game(level=12)
        spiky = make_enemy("spiky", 100.0, GROUND_Y - 16.0)
        game.enemies = [spiky]
        game.powerups = []
        game.px, game.py = 100.0, GROUND_Y - 34.0
        game.pvy = 200.0
        game.update(0.016)
        self.assertTrue(spiky["alive"])
        self.assertEqual(game.lives, 2)

    def test_spiky_dies_to_gunfire(self) -> None:
        game = self.make_game(level=12)
        spiky = make_enemy("spiky", 100.0, GROUND_Y - 16.0)
        game.enemies = [spiky]
        game.powerups = []
        game.has_gun = True
        game.px, game.py = 40.0, GROUND_Y - 20.0
        game.projectiles = [{"x": 90.0, "y": GROUND_Y - 12.0, "vx": 320.0}]
        game.update(0.016)
        self.assertFalse(spiky["alive"])

    # ------------------------------------------------------------------
    # Damage and hazards
    # ------------------------------------------------------------------

    def test_spike_damage(self) -> None:
        game = self.make_game()
        game.hazards = [pygame.Rect(100, 195, 16, 10)]
        game.px, game.py = 100.0, 185.0
        game.update(0.016)
        self.assertEqual(game.lives, 2)

    def test_falling_into_pit_costs_life(self) -> None:
        game = self.make_game()
        game.px, game.py = 100.0, 260.0
        game.update(0.016)
        self.assertEqual(game.lives, 2)
        self.assertEqual(game.py, 140.0)

    def test_invulnerability_after_respawn(self) -> None:
        game = self.make_game()
        game.px, game.py = 100.0, 260.0
        game.update(0.016)
        self.assertEqual(game.invulnerable_timer, SPAWN_INVULNERABILITY)

    def test_star_is_cleared_on_respawn(self) -> None:
        game = self.make_game()
        game.star_timer = 5.0
        game.px, game.py = 100.0, 260.0
        game.update(0.016)
        self.assertEqual(game.star_timer, 0.0)

    def test_game_over_after_last_life(self) -> None:
        game = self.make_game()
        game.lives = 1
        game.px, game.py = 100.0, 260.0
        game.update(0.016)
        self.assertTrue(game.game_over)
        self.assertEqual(game.lives, 0)

    def test_gun_absorbs_one_hit(self) -> None:
        game = self.make_game()
        game.has_gun = True
        game.handle_damage()
        self.assertFalse(game.has_gun)
        self.assertEqual(game.lives, 3)

    # ------------------------------------------------------------------
    # Level progression
    # ------------------------------------------------------------------

    def test_reaching_flag_advances_level(self) -> None:
        game = self.make_game()
        game.px = game.goal_x - pp.PLAYER_W + 2.0
        game.py = 185.0
        game.update(0.016)
        self.assertEqual(game.level, 2)
        self.assertEqual(game.px, 40.0)

    def test_final_level_completion_wins_game(self) -> None:
        game = self.make_game(level=MAX_LEVELS)
        game.px = game.goal_x - pp.PLAYER_W + 2.0
        game.py = 185.0
        game.update(0.016)
        self.assertTrue(game.game_won)
        self.assertEqual(game.level, MAX_LEVELS + 1)

    # ------------------------------------------------------------------
    # Generator invariants
    # ------------------------------------------------------------------

    def test_all_levels_generate_deterministically(self) -> None:
        for level in range(1, MAX_LEVELS + 1):
            a = self.make_game(level)
            b = self.make_game(level)
            self.assertEqual([list(r) for r in a.ground], [list(r) for r in b.ground], level)
            self.assertEqual([list(r) for r in a.floating], [list(r) for r in b.floating], level)
            self.assertEqual([(e["kind"], int(e["x"])) for e in a.enemies],
                             [(e["kind"], int(e["x"])) for e in b.enemies], level)

    def test_all_entities_stay_within_level_bounds(self) -> None:
        for level in range(1, MAX_LEVELS + 1):
            game = self.make_game(level)
            for rect in game.ground + game.floating + game.hazards:
                self.assertGreaterEqual(rect.left, 0, level)
                self.assertLessEqual(rect.right, game.level_width, level)
            for en in game.enemies:
                self.assertGreaterEqual(en["x"], 0, level)
                self.assertLessEqual(en["x"] + en["w"], game.level_width, level)

    def test_ground_gaps_are_jumpable_or_bridged(self) -> None:
        for level in range(1, MAX_LEVELS + 1):
            game = self.make_game(level)
            for chunk in game.chunks:
                grounds = sorted(chunk["ground"], key=lambda r: r.left)
                if chunk["kind"] not in pp.PIT_KINDS:
                    for a, b in itertools.pairwise(grounds):
                        self.assertLessEqual(b.left - a.right, MAX_PIT, (level, chunk["kind"]))

    def test_platform_chain_invariants(self) -> None:
        for level in range(1, MAX_LEVELS + 1):
            game = self.make_game(level)
            for i, chunk in enumerate(game.chunks):
                floats = sorted(chunk["floating"], key=lambda r: r.left)
                for f in floats:
                    self.assertGreaterEqual(f.width, PLATFORM_MIN_W, (level, i))
                    self.assertLessEqual(f.width, PLATFORM_MAX_W, (level, i))
                if chunk["kind"] in pp.PIT_KINDS:
                    # Entry from the previous ground seam is reachable.
                    entry = floats[0].left - chunk["x"]
                    self.assertLessEqual(entry, 85, (level, i))
                    self.assertGreaterEqual(floats[0].top, 100, (level, i))
                    for a, b in itertools.pairwise(floats):
                        gap = b.left - a.right
                        rise = a.top - b.top
                        self.assertGreaterEqual(gap, GAP_MIN, (level, i))
                        self.assertLessEqual(gap, GAP_REACH - rise, (level, i))
                        self.assertLessEqual(rise, MAX_RISE, (level, i))

    def test_powerup_pedestal_is_reachable_from_ground(self) -> None:
        for level in range(1, MAX_LEVELS + 1):
            game = self.make_game(level)
            pedestals = [c for c in game.chunks if c["kind"] == "powerup_pedestal"]
            self.assertEqual(len(pedestals), 1, level)
            ped = pedestals[0]["floating"][0]
            self.assertLessEqual(GROUND_Y - ped.top, MAX_RISE, level)

    def test_each_level_has_exactly_one_pedestal_powerup(self) -> None:
        for level in range(1, MAX_LEVELS + 1):
            game = self.make_game(level)
            pedestal = [p for p in game.powerups if p["type"] in ("life", "gun", "star")]
            self.assertEqual(len(pedestal), 1, level)

    def test_clocks_are_limited_per_level(self) -> None:
        for level in range(1, MAX_LEVELS + 1):
            game = self.make_game(level)
            clocks = [p for p in game.powerups if p["type"] == "clock"]
            self.assertLessEqual(len(clocks), MAX_CLOCKS, level)

    def test_difficulty_grows_with_level(self) -> None:
        early = self.make_game(1)
        late = self.make_game(MAX_LEVELS)
        self.assertGreaterEqual(len(late.enemies), len(early.enemies))
        self.assertGreater(len(late.hazards), 0)
        kinds = {e["kind"] for e in late.enemies}
        self.assertTrue(kinds & {"flyer", "charger", "spitter", "spiky"})
        early_speed = max(e["speed"] for e in early.enemies)
        late_speed = max(e["speed"] for e in late.enemies)
        self.assertGreater(late_speed, early_speed)

    def test_debut_levels_contain_their_new_enemy(self) -> None:
        debuts = {pp.JUMPER_DEBUT: "jumper", pp.FLYER_DEBUT: "flyer",
                  pp.CHARGER_DEBUT: "charger", pp.SPITTER_DEBUT: "spitter",
                  pp.SPIKY_DEBUT: "spiky"}
        for level, kind in debuts.items():
            game = self.make_game(level)
            self.assertIn(kind, {e["kind"] for e in game.enemies}, level)

    def test_spawn_chunk_has_no_enemies(self) -> None:
        for level in (1, 7, 15):
            game = self.make_game(level)
            self.assertEqual(len(game.chunks[0]["enemies"]), 0, level)
            self.assertEqual(game.chunks[0]["kind"], "flat", level)

    def test_finish_chunk_has_no_enemies(self) -> None:
        game = self.make_game(9)
        self.assertEqual(len(game.chunks[-1]["enemies"]), 0)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def test_render_all_levels_at_multiple_camera_positions(self) -> None:
        surface = pygame.Surface((320, 240))
        for level in (1, 7, 14, MAX_LEVELS):
            game = self.make_game(level)
            game.has_gun = True
            game.star_timer = 1.0
            game.projectiles = [{"x": 50.0, "y": 50.0, "vx": 320.0}]
            game.enemy_projectiles = [{"x": 150.0, "y": 100.0, "vx": 130.0, "vy": 0.0, "ttl": 4.0}]
            game._spawn_particles(100.0, 100.0, (255, 220, 60), 4, 30.0)
            for cam in (0.0, game.level_width // 2, game.level_width - 320):
                game.cam_x = cam
                game.render(surface)

    def test_render_creates_no_new_surfaces(self) -> None:
        game = self.make_game(5)
        surface = pygame.Surface((320, 240))
        real_surface = pygame.Surface
        calls: list[int] = []

        def counting_surface(*args, **kwargs):
            calls.append(1)
            return real_surface(*args, **kwargs)

        pygame.Surface = counting_surface  # type: ignore[misc]
        try:
            game.render(surface)
        finally:
            pygame.Surface = real_surface  # type: ignore[misc]
        self.assertEqual(calls, [])

    def test_render_skips_entities_outside_the_viewport(self) -> None:
        game = self.make_game(9)
        surface = pygame.Surface((320, 240))
        game.cam_x = 0.0
        game.px, game.py = 40.0, GROUND_Y - 20.0
        drawn: list[tuple[tuple[int, ...], pygame.Rect]] = []
        real_rect = pygame.draw.rect

        def spy_rect(dest, color, rect, *args, **kwargs):
            drawn.append((tuple(color), pygame.Rect(rect)))
            return real_rect(dest, color, rect, *args, **kwargs)

        pygame.draw.rect = spy_rect  # type: ignore[assignment]
        try:
            game.render(surface)
        finally:
            pygame.draw.rect = real_rect  # type: ignore[assignment]
        feet_color = (90, 50, 25)
        feet_draws = [r for c, r in drawn if c == feet_color]
        visible_walkers = [
            e for e in game.enemies
            if e["kind"] == "walker" and e["alive"]
            and e["x"] + e["w"] >= -32 and e["x"] <= 320 + 32
        ]
        self.assertEqual(len(feet_draws), len(visible_walkers))

    def test_hud_fits_the_screen_width(self) -> None:
        game = self.make_game(20)
        game.coins_collected = 99
        theme = game._theme()
        world_index = 3
        stage = 5
        # Status row: stage/coin/level info on the left.
        hud_stage = game.font.render(
            f"{theme['name']} {world_index + 1}-{stage} "
            f"C{game.coins_collected} {game.level}/{game.max_levels}", True, (200, 220, 255))
        # Status row: lives and remaining time right-aligned.
        hud_lives = game.font.render(f"L{game.lives}", True, (200, 220, 255))
        hud_time = game.font.render(
            f"T{max(0, math.ceil(game.time_remaining))}", True, (200, 220, 255))
        self.assertLessEqual(4 + hud_stage.get_width(), 320 - 4)
        self.assertLessEqual(hud_lives.get_width() + hud_time.get_width() + 12, 320 - 4)
        # Score sits bottom-left on its own row.
        hud2 = game.font.render(f"SCORE {game.score}", True, (255, 255, 255))
        self.assertLessEqual(4 + hud2.get_width(), 320 - 4)
        # Indicator (STAR/FIRE) sits top-right on its own row.
        fire = game.font.render("FIRE", True, (255, 120, 40))
        self.assertLessEqual(4 + fire.get_width(), 320 - 4)

    def test_render_game_over_and_won_screens(self) -> None:
        surface = pygame.Surface((320, 240))
        game = self.make_game()
        game.game_over = True
        game.render(surface)
        game.game_over = False
        game.game_won = True
        game.render(surface)

    def test_metadata_is_registered_for_game(self) -> None:
        from pocket_games.games.base import GAME_METADATA

        self.assertIn("Pixel Platformer", GAME_METADATA)
        for lang in ("de", "en"):
            self.assertTrue(GAME_METADATA["Pixel Platformer"][lang]["desc"])
            self.assertTrue(GAME_METADATA["Pixel Platformer"][lang]["goal"])
            self.assertTrue(GAME_METADATA["Pixel Platformer"][lang]["controls"])


if __name__ == "__main__":
    unittest.main()
