from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from maimai_launcher.detect import (
    detect_compat_data,
    find_proton_installs,
    inspect_y_link,
    inspect_y_prefix,
    parse_library_folders,
    scan_game_roots,
    scan_native_roots,
    validate,
)
from maimai_launcher.models import AppConfig
from maimai_launcher.runtime import ensure_y_mapping


def _touch_executable(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n", encoding="utf-8")
    path.chmod(0o755)


class DetectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.game = self.root / "disk1" / "SDEZ_1.66"
        (self.game / "Package" / "Sinmai_Data" / "Managed").mkdir(parents=True)
        (self.game / "Package" / "Sinmai.x86_64").write_bytes(b"")
        (self.game / "Package" / "Sinmai.x86_64").chmod(0o755)
        (self.game / "start.bat").write_text("@echo off\n", encoding="utf-8")
        (self.game / "Package" / "Sinmai.exe").write_bytes(b"MZ")

    def test_parse_library_folders(self) -> None:
        vdf = self.root / "libraryfolders.vdf"
        vdf.write_text(
            '"libraryfolders" { "0" { "path" "/a/Steam" } "1" { "path" "/b/lib" } }',
            encoding="utf-8",
        )
        self.assertEqual(parse_library_folders(vdf), ["/a/Steam", "/b/lib"])

    def test_find_proton_prefers_experimental(self) -> None:
        steam = self.root / "Steam"
        for name in ("Proton 9.0", "Proton - Experimental", "GE-Proton9-20"):
            _touch_executable(steam / "steamapps" / "common" / name / "proton")
        found = find_proton_installs(str(steam))
        self.assertTrue(found[0].endswith("Proton - Experimental/proton"))

    def test_compat_data_uses_app_id_then_fallback(self) -> None:
        steam = self.root / "Steam"
        (steam / "steamapps" / "compatdata" / "123" / "pfx").mkdir(parents=True)
        # 找不到首选 app_id 时回退到已有的 compatdata 目录。
        self.assertEqual(
            detect_compat_data(str(steam), "991166"),
            str(steam / "steamapps" / "compatdata" / "123"),
        )
        self.assertEqual(
            detect_compat_data(str(steam), "123"),
            str(steam / "steamapps" / "compatdata" / "123"),
        )

    def test_scan_game_and_native_roots(self) -> None:
        with mock.patch("pathlib.Path.home", return_value=self.root):
            self.assertEqual(scan_game_roots(), [str(self.game)])
            self.assertIn(str(self.game / "Package"), scan_native_roots(str(self.game)))

    def test_y_link_states_and_repair(self) -> None:
        compat = self.root / "compat"
        (compat / "pfx" / "dosdevices").mkdir(parents=True)
        state, _ = inspect_y_link(str(self.game), str(compat))
        self.assertEqual(state, "repairable")
        self.assertIsNotNone(ensure_y_mapping(str(self.game), compat / "pfx"))
        state, _ = inspect_y_link(str(self.game), str(compat))
        self.assertEqual(state, "ok")
        self.assertIsNone(ensure_y_mapping(str(self.game), compat / "pfx"))

    def test_y_link_conflict_on_regular_file(self) -> None:
        compat = self.root / "compat"
        (compat / "pfx" / "dosdevices").mkdir(parents=True)
        (compat / "pfx" / "dosdevices" / "y:").write_text("occupied", encoding="utf-8")
        state, _ = inspect_y_link(str(self.game), str(compat))
        self.assertEqual(state, "conflict")
        with self.assertRaises(RuntimeError):
            ensure_y_mapping(str(self.game), compat / "pfx")

    def test_proton_validation_requires_runtime_dlls(self) -> None:
        steam = self.root / "Steam"
        (steam / "steamapps").mkdir(parents=True)
        proton = steam / "Proton - Experimental" / "proton"
        _touch_executable(proton)
        compat = steam / "steamapps" / "compatdata" / "991166"
        (compat / "pfx").mkdir(parents=True)
        (compat / "pfx" / "dosdevices").mkdir(parents=True)
        config = AppConfig(
            mode="proton",
            engine="proton",
            game_root=str(self.game),
            steam_dir=str(steam),
            proton_path=str(proton),
            compat_data=str(compat),
        )
        checks = {c.key: c for c in validate(config)}
        self.assertEqual(checks["game_root"].level, "ok")
        self.assertEqual(checks["compat"].level, "ok")
        self.assertEqual(checks["compat_runtime"].level, "warn")
        self.assertIn("msvcr110.dll", checks["compat_runtime"].detail)
        self.assertEqual(checks["y_link"].level, "ok")

    def test_native_validation_reports_warnings(self) -> None:
        config = AppConfig(
            mode="native", engine="native", native_root=str(self.game / "Package")
        )
        checks = {c.key: c for c in validate(config)}
        self.assertEqual(checks["native_player"].level, "ok")
        self.assertEqual(checks["native_script"].level, "warn")
        self.assertEqual(checks["native_libs"].level, "warn")
        self.assertEqual(checks["melon"].level, "warn")

    def test_autodetect_fills_missing_fields(self) -> None:
        from maimai_launcher.detect import autodetect

        steam = self.root / ".local" / "share" / "Steam"
        (steam / "steamapps").mkdir(parents=True)
        (steam / "steamapps" / "compatdata" / "991166" / "pfx").mkdir(parents=True)
        proton = steam / "steamapps" / "common" / "Proton - Experimental" / "proton"
        _touch_executable(proton)
        env = {"PATH": os.environ.get("PATH", "")}
        with mock.patch("pathlib.Path.home", return_value=self.root), mock.patch.dict(
            os.environ, env, clear=True
        ):
            config = autodetect(AppConfig(), overwrite=True)
        self.assertEqual(config.game_root, str(self.game))
        self.assertEqual(config.steam_dir, str(steam))
        self.assertEqual(config.proton_path, str(proton))
        self.assertEqual(config.native_root, str(self.game / "Package"))


if __name__ == "__main__":
    unittest.main()
