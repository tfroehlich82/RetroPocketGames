from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"

from pocket_games.core.settings import (
    PIXEL_PLATFORMER_TUNING_FILE,
    TUNING_DIR,
)
from pocket_games.core.tuning import get_number, get_section, load_tuning_file
from pocket_games.games import pixel_platformer as pp


class TestLoadTuningFile(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_none_path_returns_empty_dict(self) -> None:
        self.assertEqual(load_tuning_file(None), {})

    def test_missing_file_returns_empty_dict(self) -> None:
        self.assertEqual(load_tuning_file(self.dir / "missing.json"), {})

    def test_valid_object_is_loaded(self) -> None:
        path = self.dir / "tuning.json"
        path.write_text(json.dumps({"physics": {"gravity": 1.0}}), encoding="utf-8")
        self.assertEqual(load_tuning_file(path), {"physics": {"gravity": 1.0}})

    def test_non_object_json_raises(self) -> None:
        path = self.dir / "list.json"
        path.write_text("[1, 2, 3]", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_tuning_file(path)

    def test_utf8_content_is_read(self) -> None:
        path = self.dir / "utf8.json"
        path.write_text(json.dumps({"name": "Größe"}, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(load_tuning_file(path)["name"], "Größe")


class TestSectionAndNumberHelpers(unittest.TestCase):
    def test_get_section_returns_dict(self) -> None:
        self.assertEqual(get_section({"a": {"b": 1}}, "a"), {"b": 1})

    def test_get_section_missing_returns_empty(self) -> None:
        self.assertEqual(get_section({}, "a"), {})

    def test_get_section_non_dict_returns_empty(self) -> None:
        self.assertEqual(get_section({"a": 5}, "a"), {})

    def test_get_number_uses_value_when_present(self) -> None:
        self.assertEqual(get_number({"speed": 3}, "speed", 1.0), 3.0)

    def test_get_number_uses_default_when_missing(self) -> None:
        self.assertEqual(get_number({}, "speed", 1.5), 1.5)


class TestPixelPlatformerTuningData(unittest.TestCase):
    def setUp(self) -> None:
        self.data = json.loads(PIXEL_PLATFORMER_TUNING_FILE.read_text(encoding="utf-8"))

    def test_tuning_file_lives_in_data_tuning_folder(self) -> None:
        self.assertEqual(PIXEL_PLATFORMER_TUNING_FILE.parent, TUNING_DIR)
        self.assertTrue(PIXEL_PLATFORMER_TUNING_FILE.is_file())

    def test_player_values_match_json(self) -> None:
        player = self.data["player"]
        self.assertEqual(pp.MOVE_SPEED, player["move_speed"])
        self.assertEqual(pp.JUMP_SPEED, player["jump_speed"])
        self.assertEqual(pp.GRAVITY, player["gravity"])

    def test_camera_values_match_json(self) -> None:
        camera = self.data["camera"]
        self.assertEqual(pp.CAM_SPEED, camera["speed"])
        self.assertEqual(pp.CAM_LOOKAHEAD, camera["lookahead"])
        self.assertEqual(pp.CAM_ANCHOR, camera["anchor"])

    def test_timer_values_match_json(self) -> None:
        timer = self.data["timer"]
        self.assertEqual(pp.TIMER_BASE, timer["base"])
        self.assertEqual(pp.TIMER_DECREMENT, timer["decrement"])
        self.assertEqual(pp.TIMER_FLOOR, timer["floor"])
        self.assertEqual(pp.CLOCK_BONUS, timer["clock_bonus"])
        self.assertEqual(pp.LOW_TIME_AT, timer["low_time_at"])

    def test_level_values_match_json(self) -> None:
        level = self.data["level"]
        self.assertEqual(pp.LEVEL_WIDTH_BASE, level["width"])
        self.assertEqual(pp.FINISH_WIDTH, level["finish_width"])
        self.assertEqual(pp.MAX_PIT, level["max_pit"])
        self.assertEqual(pp.GAP_MIN, level["gap_min"])
        self.assertEqual(pp.GAP_REACH, level["gap_reach"])
        self.assertEqual(pp.MAX_RISE, level["max_rise"])

    def test_enemy_values_match_json(self) -> None:
        enemies = self.data["enemies"]
        self.assertEqual(pp.WALKER_SPEED_BASE, enemies["walker_speed_base"])
        self.assertEqual(pp.JUMPER_VY, enemies["jumper_vy"])
        self.assertEqual(pp.CHARGER_MULT, enemies["charger_multiplier"])
        self.assertEqual(pp.CHARGER_RANGE_X, enemies["charger_range_x"])
        self.assertEqual(pp.CHARGER_RANGE_Y, enemies["charger_range_y"])
        self.assertEqual(pp.SPITTER_INTERVAL, enemies["spitter_interval"])
        self.assertEqual(pp.SPITTER_RANGE, enemies["spitter_range"])
        self.assertEqual(pp.SPITTER_SHOT_SPEED, enemies["spitter_shot_speed"])

    def test_item_values_match_json(self) -> None:
        items = self.data["items"]
        self.assertEqual(pp.COIN_SCORE, items["coin_score"])
        self.assertEqual(pp.CLOCK_SCORE, items["clock_bonus_score"])
        self.assertEqual(pp.CLOCK_CHANCE, items["clock_chance"])
        self.assertEqual(pp.MAX_CLOCKS, items["max_clocks"])

    def test_game_loads_tuning_file(self) -> None:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import pygame

        pygame.init()
        pygame.display.set_mode((320, 240))
        from tests.test_pixel_platformer import MockEngine

        game = pp.PixelPlatformerGame(MockEngine())
        self.assertTrue(game.tuning)


if __name__ == "__main__":
    unittest.main()
