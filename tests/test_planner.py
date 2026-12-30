from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from maimai_launcher.models import AppConfig
from maimai_launcher.planner import LaunchPlanError, build_plan


def _touch_executable(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    path.chmod(0o755)


class PlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.game_root = self.root / "SDEZ"
        (self.game_root / "Package").mkdir(parents=True)
        (self.game_root / "start.bat").write_text("@echo off\n", encoding="utf-8")
        (self.game_root / "Package" / "Sinmai.exe").write_bytes(b"MZ")
        self.proton = self.root / "Proton - Experimental" / "proton"
        _touch_executable(self.proton)
        self.compat = self.root / "compatdata" / "991166"
        (self.compat / "pfx").mkdir(parents=True)
        self.steam = self.root / "Steam"
        (self.steam / "steamapps").mkdir(parents=True)

    def test_proton_command_and_environment(self) -> None:
        config = AppConfig(
            mode="proton",
            engine="proton",
            game_root=str(self.game_root),
            proton_path=str(self.proton),
            compat_data=str(self.compat),
            steam_dir=str(self.steam),
        )
        plan = build_plan(config, base_env={"WINEDEBUG": "-fixme"})
        self.assertEqual(plan.engine, "proton")
        self.assertTrue(plan.is_windows)
        self.assertEqual(
            plan.argv, [str(self.proton), "run", "cmd.exe", "/c", "start.bat"]
        )
        self.assertEqual(plan.cwd, str(self.game_root))
        self.assertEqual(plan.env_overrides["STEAM_COMPAT_DATA_PATH"], str(self.compat))
        self.assertEqual(plan.env_overrides["STEAM_COMPAT_APP_ID"], "991166")
        self.assertEqual(plan.env_overrides["WINEDEBUG"], "-fixme")
        self.assertEqual(plan.env_overrides["OPENSSL_ia32cap"], ":~0x20000000")
        self.assertIn("msvcr110=n,b", plan.env_overrides["WINEDLLOVERRIDES"])
        self.assertTrue(plan.uses_wineserver)

    def test_wine_command_uses_wineprefix(self) -> None:
        wine = self.root / "wine64"
        _touch_executable(wine)
        prefix = self.root / "wine-prefix"
        (prefix / "drive_c").mkdir(parents=True)
        config = AppConfig(
            mode="proton",
            engine="wine",
            game_root=str(self.game_root),
            wine_bin=str(wine),
            wine_prefix=str(prefix),
        )
        plan = build_plan(config)
        self.assertEqual(plan.argv, [str(wine), "cmd.exe", "/c", "start.bat"])
        self.assertEqual(plan.env_overrides["WINEPREFIX"], str(prefix))
        self.assertNotIn("STEAM_COMPAT_DATA_PATH", plan.env_overrides)
        self.assertNotIn("STEAM_COMPAT_CLIENT_INSTALL_PATH", plan.env_overrides)
        self.assertEqual(plan.wine_prefix, str(prefix))

    def test_native_prefers_run_game_script(self) -> None:
        native = self.game_root / "Package"
        (native / "Sinmai_Data" / "Managed").mkdir(parents=True)
        player = native / "Sinmai.x86_64"
        _touch_executable(player)
        script = native / "run_game.sh"
        _touch_executable(script)
        config = AppConfig(
            mode="native",
            engine="native",
            native_root=str(native),
            native_extra_args="--music 8 --name 'two words'",
        )
        plan = build_plan(config)
        self.assertEqual(plan.engine, "native")
        self.assertEqual(
            plan.argv, [str(script), "--music", "8", "--name", "two words"]
        )
        self.assertEqual(plan.env_overrides, {"MAIMAI_NO_COLOR": "1"})
        self.assertFalse(plan.is_windows)

    def test_native_direct_launch_sets_runtime_environment(self) -> None:
        native = self.game_root / "Package"
        (native / "Sinmai_Data" / "Managed").mkdir(parents=True)
        (native / "MelonLoader" / "net35").mkdir(parents=True)
        plugins = native / "Sinmai_Data" / "Plugins" / "x86_64"
        plugins.mkdir(parents=True)
        (plugins / "libv4l2_filter.so").write_bytes(b"")
        player = native / "Sinmai.x86_64"
        _touch_executable(player)
        config = AppConfig(
            mode="native",
            engine="native",
            native_root=str(native),
            native_use_script=False,
        )
        plan = build_plan(
            config, base_env={"LD_LIBRARY_PATH": "/old/lib", "LD_PRELOAD": "/old/pre.so"}
        )
        self.assertEqual(plan.argv[0], str(player))
        self.assertIn("-force-glcore", plan.argv)
        self.assertIn("--melonloader.disablestartscreen", plan.argv)
        self.assertIn(str(plugins), plan.env_overrides["LD_LIBRARY_PATH"])
        self.assertTrue(plan.env_overrides["LD_LIBRARY_PATH"].endswith(":/old/lib"))
        self.assertTrue(
            plan.env_overrides["LD_PRELOAD"].startswith(str(plugins / "libv4l2_filter.so"))
        )
        self.assertTrue(plan.env_overrides["LD_PRELOAD"].endswith(":/old/pre.so"))
        self.assertIn(str(native / "Mods"), plan.env_overrides["MONO_PATH"])

    def test_native_missing_script_targets_bundled_script_path(self) -> None:
        native = self.game_root / "Package"
        (native / "Sinmai_Data" / "Managed").mkdir(parents=True)
        _touch_executable(native / "Sinmai.x86_64")
        config = AppConfig(
            mode="native",
            engine="native",
            native_root=str(native),
            native_use_script=True,
        )
        plan = build_plan(config)
        self.assertEqual(plan.argv[0], str(native / "run_game.sh"))

    def test_native_direct_without_preload_does_not_set_it(self) -> None:
        native = self.game_root / "Package"
        (native / "Sinmai_Data" / "Managed").mkdir(parents=True)
        _touch_executable(native / "Sinmai.x86_64")
        config = AppConfig(
            mode="native",
            engine="native",
            native_root=str(native),
            native_use_script=False,
        )
        plan = build_plan(config)
        self.assertNotIn("LD_PRELOAD", plan.env_overrides)

    def test_missing_required_values_raise(self) -> None:
        with self.assertRaises(LaunchPlanError):
            build_plan(AppConfig())
        with self.assertRaises(LaunchPlanError):
            build_plan(AppConfig(mode="native", engine="native"))

    def test_unparseable_extra_args_raise(self) -> None:
        native = self.game_root / "Package"
        _touch_executable(native / "Sinmai.x86_64")
        config = AppConfig(
            mode="native",
            engine="native",
            native_root=str(native),
            native_extra_args="'unclosed",
        )
        with self.assertRaises(LaunchPlanError):
            build_plan(config)

    def test_expands_user_in_paths(self) -> None:
        config = AppConfig(
            mode="proton",
            engine="proton",
            game_root="~/does-not-exist",
            proton_path="~/missing-proton",
            compat_data="~/missing-compat",
            steam_dir="~/missing-steam",
        )
        with self.assertRaises(LaunchPlanError):
            build_plan(config)


if __name__ == "__main__":
    unittest.main()
