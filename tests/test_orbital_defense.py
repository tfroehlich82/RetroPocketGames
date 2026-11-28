from __future__ import annotations

import os
import unittest

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame

from pocket_games.core.input import InputManager
from pocket_games.games.orbital_defense import OrbitalDefenseGame


class MockEngine:
    def __init__(self) -> None:
        self.screen = pygame.Surface((320, 240))
        self.input = InputManager()
        self.highscores = type("MockHighScores", (), {"submit_score": lambda s, n, sc: None})()
        self.audio = type("MockAudio", (), {"play": lambda s, name: None})()
        self.settings = type("MockSettings", (), {"language": "English"})()


class TestOrbitalDefenseGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        pygame.init()
        pygame.display.set_mode((320, 240))

    def test_orbital_defense_initialization(self) -> None:
        engine = MockEngine()
        game = OrbitalDefenseGame(engine)
        self.assertEqual(game.level, 1)
        self.assertEqual(game.angle, 0.0)
        self.assertEqual(len(game.meteors), 0)

    def test_orbital_defense_level_scaling(self) -> None:
        engine = MockEngine()
        game = OrbitalDefenseGame(engine)
        game.add_score(300)  # Übersteigt Level 2 Schwelle (250)
        self.assertEqual(game.level, 2)

    def test_render_with_meteors_goodies_shields_and_low_hp(self) -> None:
        engine = MockEngine()
        game = OrbitalDefenseGame(engine)
        game.showing_intro = False
        game.meteors.append(
            {"x": 250.0, "y": 60.0, "angle": 0.7, "size": 8, "rot": 2.0,
             "rot_phase": 1.0, "smart": False, "heavy": False, "damage": 1, "speed": 70.0}
        )
        game.meteors.append(
            {"x": 60.0, "y": 180.0, "angle": 3.9, "size": 12, "rot": 2.5,
             "rot_phase": 0.3, "smart": True, "heavy": True, "damage": 2, "speed": 80.0}
        )
        game.goodies.append({"x": 100.0, "y": 60.0, "angle": 1.0, "speed": 50.0})
        game.impact_flashes.append({"x": 160.0, "y": 78.0, "life": 0.2})
        game.reactor_hp = 1  # cracks + low-HP tint
        game.shake_timer = 0.2
        game.hit_flash = 0.2
        surface = pygame.Surface((320, 240))
        game.render(surface)  # smoke: backdrop, plasma core, shields, meteors, HUD


if __name__ == "__main__":
    unittest.main()
