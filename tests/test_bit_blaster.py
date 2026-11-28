from __future__ import annotations

import os
import unittest

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame

from pocket_games.core.input import InputManager
from pocket_games.games.bit_blaster import BitBlasterGame


class MockEngine:
    def __init__(self) -> None:
        self.screen = pygame.Surface((320, 240))
        self.input = InputManager()
        self.highscores = type(
            "MockHighScores", (), {"submit_score": lambda s, n, sc: None}
        )()
        self.audio = type("MockAudio", (), {"play": lambda s, name: None})()
        self.settings = type("MockSettings", (), {"language": "English"})()


class TestBitBlasterGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        pygame.init()
        pygame.display.set_mode((320, 240))

    def test_bit_blaster_initialization(self) -> None:
        engine = MockEngine()
        game = BitBlasterGame(engine)
        self.assertEqual(game.level, 1)
        self.assertEqual(game.max_levels, 20)
        self.assertTrue(len(game.blocks) > 0)
        self.assertEqual(game.paddle.rect.width, 100)

    def test_bit_blaster_level_progression(self) -> None:
        engine = MockEngine()
        game = BitBlasterGame(engine)
        game.showing_intro = False  # Intro überspringen, damit update() aktiv wird

        # Simuliere das Räumen aller Blöcke in Level 1
        for blk in game.blocks:
            blk["alive"] = False

        # update aufrufen, um den Levelwechsel auszulösen
        game.update(0.016)

        self.assertEqual(game.level, 2)
        # Überprüfen, dass das Paddle in Level 2 auf 97px angepasst wurde (100 - 3)
        self.assertEqual(game.paddle.rect.width, 97)

    def test_lives_and_levels_come_from_tuning(self) -> None:
        game = BitBlasterGame(MockEngine())
        self.assertEqual(game.lives, 3)
        self.assertEqual(game.tuning["game"]["lives"], 3)

    def test_paddle_width_shrinks_to_minimum(self) -> None:
        game = BitBlasterGame(MockEngine())
        game.level = 50
        self.assertEqual(game._paddle_width(), 45)

    def test_ball_speed_increases_per_level(self) -> None:
        game = BitBlasterGame(MockEngine())
        self.assertAlmostEqual(game._ball_speed(), 100.0)
        game.level = 3
        self.assertAlmostEqual(game._ball_speed(), 114.0)

    def test_brick_rows_grow_and_cap(self) -> None:
        game = BitBlasterGame(MockEngine())
        self.assertEqual(len(game.blocks), 4 * 7)
        game.level = 6
        game._init_blocks()
        self.assertEqual(len(game.blocks), 5 * 7)
        game.level = 30
        game._init_blocks()
        self.assertEqual(len(game.blocks), 6 * 7)

    def test_tough_bricks_start_at_configured_level(self) -> None:
        game = BitBlasterGame(MockEngine())
        self.assertTrue(all(blk["max_hp"] == 1 for blk in game.blocks))
        game.level = 10
        game._init_blocks()
        self.assertEqual(game.blocks[0]["max_hp"], 2)
        self.assertEqual(game.blocks[1]["max_hp"], 1)

    def test_exactly_one_powerup_brick_per_level(self) -> None:
        for level in (1, 7, 15):
            game = BitBlasterGame(MockEngine())
            game.level = level
            game._init_blocks()
            self.assertEqual(
                sum(1 for blk in game.blocks if blk.get("powerup")), 1, level
            )

    def test_powerup_brick_is_single_hit(self) -> None:
        game = BitBlasterGame(MockEngine())
        game.level = 15
        game._init_blocks()
        marked = [blk for blk in game.blocks if blk.get("powerup")]
        self.assertEqual(len(marked), 1)
        self.assertEqual(marked[0]["max_hp"], 1)

    def test_destroying_powerup_brick_spawns_one_capsule(self) -> None:
        game = BitBlasterGame(MockEngine())
        game.showing_intro = False
        marked = next(blk for blk in game.blocks if blk.get("powerup"))
        game.ball.x, game.ball.y = float(marked["rect"].centerx), float(marked["rect"].centery)
        game.ball.update_rect()
        game.update(0.016)
        self.assertFalse(marked["alive"])
        self.assertEqual(len(game.capsules), 1)

    def test_catching_capsule_adds_a_life(self) -> None:
        game = BitBlasterGame(MockEngine())
        game.showing_intro = False
        lives_before = game.lives
        game.capsules.append(
            {"x": float(game.px), "y": 218.0, "type": "life", "vy": 60.0}
        )
        game.update(0.016)
        self.assertEqual(game.lives, lives_before + 1)
        self.assertEqual(len(game.capsules), 0)

    def test_missing_capsule_is_lost_without_life_change(self) -> None:
        game = BitBlasterGame(MockEngine())
        game.showing_intro = False
        lives_before = game.lives
        game.capsules.append(
            {"x": 40.0, "y": 239.5, "type": "life", "vy": 60.0}
        )
        game.update(0.016)
        self.assertEqual(len(game.capsules), 0)
        self.assertEqual(game.lives, lives_before)

    def test_next_level_rearms_the_powerup(self) -> None:
        game = BitBlasterGame(MockEngine())
        game.showing_intro = False
        marked = next(blk for blk in game.blocks if blk.get("powerup"))
        game.ball.x, game.ball.y = float(marked["rect"].centerx), float(marked["rect"].centery)
        game.ball.update_rect()
        game.update(0.016)
        game.capsules.clear()
        for blk in game.blocks:
            blk["alive"] = False
        game.update(0.016)
        self.assertEqual(game.level, 2)
        self.assertEqual(
            sum(1 for blk in game.blocks if blk.get("powerup")), 1
        )


if __name__ == "__main__":
    unittest.main()
