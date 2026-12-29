from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from maimai_launcher.config import load_config, save_config
from maimai_launcher.models import AppConfig


class ConfigTests(unittest.TestCase):
    def test_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "config.json"
            config = AppConfig(
                mode="native",
                engine="native",
                game_root="/games/SDEZ",
                native_root="/games/SDEZ/Package",
                native_extra_args="--music 8",
                auto_repair_y_drive=False,
            )
            save_config(config, path)
            loaded = load_config(path)
            self.assertEqual(loaded, config)

    def test_missing_or_broken_file_uses_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            self.assertEqual(load_config(path), AppConfig())
            path.write_text("{broken", encoding="utf-8")
            self.assertEqual(load_config(path), AppConfig())

    def test_from_dict_drops_unknown_and_bad_values(self) -> None:
        config = AppConfig.from_dict(
            {
                "mode": "invalid",
                "engine": "invalid",
                "app_id": "",
                "auto_repair_y_drive": "off",
                "native_use_script": "yes",
                "unknown": "value",
                "game_root": 123,
            }
        )
        self.assertEqual(config.mode, "proton")
        self.assertEqual(config.engine, "proton")
        self.assertEqual(config.app_id, "991166")
        self.assertFalse(config.auto_repair_y_drive)
        self.assertTrue(config.native_use_script)
        self.assertEqual(config.game_root, "123")

    def test_saved_json_is_indented_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            save_config(AppConfig(game_root="/游戏/舞萌"), path)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["game_root"], "/游戏/舞萌")
            self.assertNotIn("\\u", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
