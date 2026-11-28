from __future__ import annotations

import os
import unittest

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame

from pocket_games.core.input import InputManager
from pocket_games.games.chrono_shift import ChronoShiftGame


class MockEngine:
    def __init__(self) -> None:
        self.screen = pygame.Surface((320, 240))
        self.input = InputManager()
        self.highscores = type("MockHighScores", (), {"submit_score": lambda s, n, sc: None})()
        self.audio = type("MockAudio", (), {"play": lambda s, name: None})()
        self.settings = type("MockSettings", (), {"language": "English"})()


class TestChronoShiftGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        pygame.init()
        pygame.display.set_mode((320, 240))

    def test_chrono_shift_initialization(self) -> None:
        engine = MockEngine()
        game = ChronoShiftGame(engine)
        self.assertEqual(game.level, 1)
        self.assertTrue(len(game.fragments) > 0)
        self.assertTrue(len(game.anomalies) >= 2)

    def test_chrono_shift_boundary_collision(self) -> None:
        engine = MockEngine()
        game = ChronoShiftGame(engine)
        game.showing_intro = False
        game.px = 10.0  # Außerhalb der erlaubten Begrenzung
        game.update(0.1)
        self.assertFalse(game.game_over)

    def test_render_all_zones_and_damage_states(self) -> None:
        engine = MockEngine()
        game = ChronoShiftGame(engine)
        game.showing_intro = False
        surface = pygame.Surface((320, 240))
        for zone in (1, 2, 3):
            game.level = zone
            game.px, game.py = 160.0, 120.0
            game.trail = [(150.0, 110.0), (140.0, 100.0)]
            game.hit_flash = 0.2
            game.banner_timer = 1.0
            game.render(surface)  # smoke: zone backdrop, orb, anomalies, banner


if __name__ == "__main__":
    unittest.main()
