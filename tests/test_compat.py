from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from maimai_launcher.compat import (
    PROTON_RECOMMENDED_APPID,
    PROTON_RECOMMENDED_NAME,
    UNITY_CHANGESET,
    UNITY_LINUX_SUPPORT_URL,
    UNITY_VERSION,
    find_core_package,
    find_native_assets_root,
    find_runtime_package,
    inspect_proton,
    read_proton_version,
    unity_support_present,
)
from maimai_launcher.detect import validate
from maimai_launcher.models import AppConfig


class CompatTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _proton(self, name: str, version: str) -> Path:
        path = self.root / name / "proton"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n", encoding="utf-8")
        path.chmod(0o755)
        (path.parent / "version").write_text(version, encoding="utf-8")
        return path

    def test_read_version_and_recommend_experimental(self) -> None:
        path = self._proton(
            "Proton - Experimental",
            "1797844437 experimental-11.0-20261221-x86_64\n",
        )
        self.assertEqual(
            read_proton_version(path), "experimental-11.0-20261221-x86_64"
        )
        info = inspect_proton(str(path))
        self.assertTrue(info.found)
        self.assertTrue(info.recommended)
        self.assertEqual(info.name, "Proton - Experimental")

    def test_other_proton_is_allowed_but_not_recommended(self) -> None:
        path = self._proton("Proton 9.0", "1234567890 proton_9.0-1-x86_64\n")
        info = inspect_proton(str(path))
        self.assertTrue(info.found)
        self.assertFalse(info.recommended)
        self.assertIn(PROTON_RECOMMENDED_NAME, info.detail)
        self.assertIn(PROTON_RECOMMENDED_APPID, info.detail)

    def test_missing_proton_message_mentions_recommended(self) -> None:
        info = inspect_proton(str(self.root / "missing" / "proton"))
        self.assertFalse(info.found)
        self.assertIn(PROTON_RECOMMENDED_NAME, info.detail)

    def test_unity_support_detection(self) -> None:
        package = self.root / "Package"
        self.assertFalse(unity_support_present(str(package)))
        package.mkdir()
        (package / "Sinmai.x86_64").write_bytes(b"")
        self.assertTrue(unity_support_present(str(package)))
        (package / "Sinmai.x86_64").unlink()
        (package / "Sinmai_Data" / "Plugins" / "x86_64").mkdir(parents=True)
        (package / "Sinmai_Data" / "Plugins" / "x86_64" / "ScreenSelector.so").write_bytes(b"")
        self.assertTrue(unity_support_present(str(package)))

    def test_missing_native_player_check_has_unity_link(self) -> None:
        package = self.root / "Package"
        (package / "Sinmai_Data" / "Managed").mkdir(parents=True)
        config = AppConfig(
            mode="native", engine="native", native_root=str(package)
        )
        checks = {c.key: c for c in validate(config)}
        self.assertEqual(checks["native_player"].level, "error")
        detail = checks["native_player"].detail
        self.assertIn(UNITY_VERSION, detail)
        self.assertIn(UNITY_CHANGESET, detail)
        self.assertIn(UNITY_LINUX_SUPPORT_URL, detail)

    def test_proton_validation_reports_version(self) -> None:
        steam = self.root / "Steam"
        (steam / "steamapps" / "compatdata" / "991166" / "pfx" / "drive_c").mkdir(parents=True)
        proton = self._proton(
            "Steam/steamapps/common/Proton - Experimental",
            "1797844437 experimental-11.0-20261221-x86_64\n",
        )
        config = AppConfig(
            mode="proton",
            engine="proton",
            steam_dir=str(steam),
            proton_path=str(proton),
            compat_data=str(steam / "steamapps" / "compatdata" / "991166"),
        )
        checks = {c.key: c for c in validate(config)}
        self.assertEqual(checks["proton"].label, "Proton 版本")
        self.assertEqual(checks["proton"].level, "ok")
        self.assertIn("experimental-11.0", checks["proton"].detail)

    def test_find_core_package_near_launcher(self) -> None:
        fake = self.root / "maimai-launcher" / "src" / "maimai_launcher" / "compat.py"
        fake.parent.mkdir(parents=True)
        fake.write_text("", encoding="utf-8")
        core = self.root / "maimai-native-core"
        (core / "src" / "stubs").mkdir(parents=True)
        (core / "Makefile").write_text("all:\n", encoding="utf-8")
        with mock.patch("maimai_launcher.compat.__file__", str(fake)), mock.patch(
            "maimai_launcher.compat.Path.cwd", return_value=self.root
        ), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MAIMAI_NATIVE_CORE", None)
            self.assertEqual(find_core_package(), core)

    def test_find_core_repo_named_sinmai_linux_native(self) -> None:
        fake = self.root / "maimai-launcher" / "src" / "maimai_launcher" / "compat.py"
        fake.parent.mkdir(parents=True)
        fake.write_text("", encoding="utf-8")
        core = self.root / "sinmai-linux-native"
        (core / "src" / "stubs").mkdir(parents=True)
        (core / "Makefile").write_text("all:\n", encoding="utf-8")
        with mock.patch("maimai_launcher.compat.__file__", str(fake)), mock.patch(
            "maimai_launcher.compat.Path.cwd", return_value=self.root
        ), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MAIMAI_NATIVE_CORE", None)
            self.assertEqual(find_core_package(), core)

    def test_no_core_package_returns_none(self) -> None:
        with mock.patch("maimai_launcher.compat.__file__", str(self.root / "src" / "maimai_launcher" / "compat.py")), mock.patch(
            "maimai_launcher.compat.Path.cwd", return_value=self.root
        ), mock.patch("pathlib.Path.home", return_value=self.root), mock.patch.dict(
            os.environ, {}, clear=False
        ):
            os.environ.pop("MAIMAI_NATIVE_CORE", None)
            self.assertIsNone(find_core_package())

    def test_find_runtime_package_via_env(self) -> None:
        runtime = self.root / "maimai-native-runtime"
        (runtime / "build").mkdir(parents=True)
        (runtime / "tools").mkdir(parents=True)
        (runtime / "scripts").mkdir(parents=True)
        (runtime / "tools" / "patch_game.py").write_text("", encoding="utf-8")
        (runtime / "scripts" / "run_game.sh").write_text("", encoding="utf-8")
        with mock.patch.dict(os.environ, {"MAIMAI_NATIVE_RUNTIME": str(runtime)}):
            self.assertEqual(find_runtime_package(), runtime)

    def test_runtime_package_requires_tools_and_build(self) -> None:
        fake = self.root / "not-a-runtime"
        fake.mkdir()
        with mock.patch.dict(os.environ, {"MAIMAI_NATIVE_RUNTIME": str(fake)}), mock.patch(
            "maimai_launcher.compat.RUNTIME_PACKAGE_ROOTS", ()
        ):
            self.assertIsNone(find_runtime_package())

    def test_native_assets_root_prefers_runtime_package(self) -> None:
        runtime = self.root / "maimai-native-runtime"
        (runtime / "build").mkdir(parents=True)
        (runtime / "tools").mkdir(parents=True)
        (runtime / "scripts").mkdir(parents=True)
        (runtime / "tools" / "patch_game.py").write_text("", encoding="utf-8")
        (runtime / "scripts" / "run_game.sh").write_text("", encoding="utf-8")
        with mock.patch.dict(os.environ, {"MAIMAI_NATIVE_RUNTIME": str(runtime)}):
            self.assertEqual(find_native_assets_root(), runtime)

    def test_native_assets_root_falls_back_to_core_package(self) -> None:
        fake = self.root / "maimai-launcher" / "src" / "maimai_launcher" / "compat.py"
        fake.parent.mkdir(parents=True)
        fake.write_text("", encoding="utf-8")
        core = self.root / "maimai-native-core"
        (core / "src" / "stubs").mkdir(parents=True)
        (core / "Makefile").write_text("all:\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("MAIMAI_NATIVE_RUNTIME",)}
        with mock.patch("maimai_launcher.compat.__file__", str(fake)), mock.patch(
            "maimai_launcher.compat.Path.cwd", return_value=self.root
        ), mock.patch("maimai_launcher.compat.RUNTIME_PACKAGE_ROOTS", ()), mock.patch.dict(
            os.environ, env, clear=True
        ):
            self.assertEqual(find_native_assets_root(), core)


if __name__ == "__main__":
    unittest.main()
