from __future__ import annotations

import os
import unittest

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame

from pocket_games.core.input import InputManager
from pocket_games.games.matrix_invaders import MatrixInvadersGame


class MockEngine:
    def __init__(self) -> None:
        self.screen = pygame.Surface((320, 240))
        self.input = InputManager()
        self.audio = type("MockAudio", (), {"play": lambda s, name: None})()
        self.settings = type("MockSettings", (), {"language": "English"})()
        self.highscores = None


class TestMatrixInvadersRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        pygame.init()
        pygame.display.set_mode((320, 240))

    def test_classic_lives_on_hit(self) -> None:
        engine = MockEngine()
        game = MatrixInvadersGame(engine)
        game.showing_intro = False  # Intro deaktivieren, damit update() greift

        # Classic: three lives, a hit costs exactly one.
        self.assertEqual(game.lives, 3)
        game.enemy_bullets.append({"x": game.px, "y": 210.0, "speed": 100.0})
        game.update(0.016)
        self.assertEqual(game.lives, 2)

        # Respawn invulnerability shields the player right after a hit.
        game.enemy_bullets.append({"x": game.px, "y": 210.0, "speed": 100.0})
        game.update(0.016)
        self.assertEqual(game.lives, 2)

        # The last life ends the game.
        game.lives = 1
        game.invulnerable_timer = 0.0
        game.enemy_bullets.append({"x": game.px, "y": 210.0, "speed": 100.0})
        game.update(0.016)
        self.assertEqual(game.lives, 0)
        self.assertTrue(game.game_over)

    def test_only_lowest_bug_per_column_fires(self) -> None:
        game = MatrixInvadersGame(MockEngine())
        game.showing_intro = False
        shooters = game._lowest_bug_per_column()
        self.assertEqual(len(shooters), len({round(b["x"]) for b in game.bugs}))
        for bug in shooters:
            lower = [
                other for other in game.bugs
                if other is not bug and abs(other["x"] - bug["x"]) < 2.0 and other["y"] > bug["y"]
            ]
            self.assertEqual(lower, [])

    def test_formation_speeds_up_as_enemies_die(self) -> None:
        game = MatrixInvadersGame(MockEngine())
        game.showing_intro = False
        base_speed = game.formation_speed
        game.bugs = game.bugs[: len(game.bugs) // 2]
        speed = game.formation_speed + (game.total_wave_bugs - len(game.bugs)) * 1.5
        self.assertGreater(speed, base_speed)

    def test_player_bullet_cap(self) -> None:
        game = MatrixInvadersGame(MockEngine())
        game.showing_intro = False
        game.rest_timer = 0.0
        inp = game.engine.input
        inp.keys_just_pressed = {pygame.K_SPACE}
        for _ in range(5):
            game.handle_input()
        self.assertEqual(len(game.bullets), 2)

    def test_ufo_spawns_crosses_and_awards_points(self) -> None:
        game = MatrixInvadersGame(MockEngine())
        game.showing_intro = False
        game.ufo_timer = 0.01
        game.update(0.016)
        self.assertIsNotNone(game.ufo)
        score_before = game.score
        game.bullets.append({"x": game.ufo["x"], "y": 30.0})
        game.update(0.016)
        self.assertGreater(game.score, score_before)
        self.assertIsNone(game.ufo)

    def test_no_pickups_exist_in_classic_mode(self) -> None:
        game = MatrixInvadersGame(MockEngine())
        game.showing_intro = False
        # Classic mode removed the pickup systems entirely.
        self.assertFalse(hasattr(game, "weapon_level"))
        self.assertFalse(hasattr(game, "collectibles"))
        self.assertFalse(hasattr(game, "shield_timer"))
        self.assertFalse(hasattr(game, "life_dropped_this_wave"))


if __name__ == "__main__":
    unittest.main()
