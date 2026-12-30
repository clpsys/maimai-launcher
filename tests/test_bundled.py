from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from maimai_launcher.bundled import (
    BundledScriptError,
    ensure_bundled_scripts,
    ensure_native_script,
    ensure_start_bat,
)
from maimai_launcher.models import AppConfig


class BundledScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.game_root = self.root / "SDEZ"
        self.package = self.game_root / "Package"
        self.package.mkdir(parents=True)

    def test_start_bat_written_when_missing(self) -> None:
        notes = ensure_start_bat(self.game_root)
        target = self.game_root / "start.bat"
        self.assertTrue(target.is_file())
        self.assertTrue(any("start.bat" in note for note in notes))
        data = target.read_bytes()
        self.assertIn(b"\r\n", data)
        self.assertIn(b"inject.exe", data)
        self.assertIn(b"Sinmai.exe", data)
        self.assertIn(b"amdaemon.exe", data)

    def test_existing_start_bat_not_overwritten(self) -> None:
        target = self.game_root / "start.bat"
        target.write_text("@echo original\n", encoding="utf-8")
        self.assertEqual(ensure_start_bat(self.game_root), [])
        self.assertEqual(target.read_text(encoding="utf-8"), "@echo original\n")

    def test_native_script_written_and_executable(self) -> None:
        notes = ensure_native_script(self.package)
        target = self.package / "run_game.sh"
        self.assertTrue(target.is_file())
        self.assertTrue(target.stat().st_mode & 0o111)
        self.assertTrue(any("run_game.sh" in note for note in notes))
        text = target.read_text(encoding="utf-8")
        self.assertIn("GAME_DIR", text)
        self.assertIn("--melonloader.disablestartscreen", text)

    def test_existing_native_script_not_overwritten(self) -> None:
        target = self.package / "run_game.sh"
        target.write_text("#!/bin/sh\necho original\n", encoding="utf-8")
        target.chmod(0o755)
        self.assertEqual(ensure_native_script(self.package), [])
        self.assertIn("original", target.read_text(encoding="utf-8"))

    def test_bundled_scripts_dispatch_by_mode(self) -> None:
        ensure_bundled_scripts(
            AppConfig(mode="proton", engine="proton", game_root=str(self.game_root))
        )
        self.assertTrue((self.game_root / "start.bat").is_file())
        self.assertFalse((self.package / "run_game.sh").exists())

        ensure_bundled_scripts(
            AppConfig(
                mode="native",
                engine="native",
                native_root=str(self.package),
                native_use_script=True,
            )
        )
        self.assertTrue((self.package / "run_game.sh").is_file())

    def test_native_direct_mode_does_not_write_script(self) -> None:
        ensure_bundled_scripts(
            AppConfig(
                mode="native",
                engine="native",
                native_root=str(self.package),
                native_use_script=False,
            )
        )
        self.assertFalse((self.package / "run_game.sh").exists())

    def test_native_script_forwards_args_and_keeps_exit_code(self) -> None:
        ensure_native_script(self.package)
        script = self.package / "run_game.sh"
        player = self.package / "Sinmai.x86_64"
        player.write_text(
            "#!/bin/bash\nprintf 'ARGS:%s\\n' \"$*\"\nexit 7\n", encoding="utf-8"
        )
        player.chmod(0o755)
        import subprocess

        env = {
            "PATH": "/usr/bin:/bin",
            "MAIMAI_NO_COLOR": "1",
            "MAIMAI_LOG_FILE": str(self.root / "out.log"),
        }
        result = subprocess.run(
            [str(script), "--music", "8", "--difficulty", "3"],
            capture_output=True,
            text=True,
            env=env,
            cwd=str(self.package),
        )
        # 游戏退出码必须透传，不能被 tee 的成功掩盖
        self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
        self.assertIn("--music 8 --difficulty 3", result.stdout)

    def test_directory_at_target_is_reported(self) -> None:
        (self.game_root / "start.bat").mkdir()
        with self.assertRaises(BundledScriptError):
            ensure_start_bat(self.game_root)


if __name__ == "__main__":
    unittest.main()
