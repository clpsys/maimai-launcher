from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from maimai_launcher.assets import (
    AssetSwitchError,
    NATIVE_SHADER_MARKER,
    SHADER_ASSETS,
    ensure_native_assets,
    restore_windows_assets,
    shader_assets_are_patched,
)


class AssetSwitchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.package = Path(self.tmp.name) / "Package"
        self.package.mkdir()
        for index, rel in enumerate(SHADER_ASSETS):
            original = self.package / f"{rel}.orig"
            original.parent.mkdir(parents=True, exist_ok=True)
            original.write_text(f"ORIGINAL-WINDOWS-{index}", encoding="utf-8")
            live = self.package / rel
            live.write_text(f"PATCHED-NATIVE-GLSL-{index}", encoding="utf-8")
        (self.package / NATIVE_SHADER_MARKER).touch()
        mods = self.package / "Mods"
        mods.mkdir()
        (mods / "LinuxQrFix.dll").write_text("linux", encoding="utf-8")
        (mods / "ADXHIDIOMod.dll.windows-disabled").write_text("win", encoding="utf-8")
        plugins = self.package / "Sinmai_Data/Plugins"
        plugins.mkdir(parents=True)
        for name in ("amdaemon_api.dll", "libadxhid.dll"):
            (plugins / name).write_text("windows dll", encoding="utf-8")
        (plugins / "x86_64").mkdir()
        (plugins / "x86_64/libamdaemon_api.so").write_text("linux so", encoding="utf-8")

    def test_restore_windows_assets_restores_all_and_removes_marker(self) -> None:
        self.assertTrue(shader_assets_are_patched(self.package))
        notes = restore_windows_assets(self.package)
        self.assertTrue(any("避免 Proton 粉屏" in note for note in notes))
        self.assertFalse(shader_assets_are_patched(self.package))
        self.assertFalse((self.package / NATIVE_SHADER_MARKER).exists())
        for index, rel in enumerate(SHADER_ASSETS):
            self.assertEqual(
                (self.package / rel).read_text(encoding="utf-8"),
                f"ORIGINAL-WINDOWS-{index}",
            )
            # 原始备份必须保留，供下一次原生模式重新转译。
            self.assertTrue((self.package / f"{rel}.orig").is_file())
        mods = self.package / "Mods"
        self.assertTrue((mods / "ADXHIDIOMod.dll").is_file())
        self.assertFalse((mods / "ADXHIDIOMod.dll.windows-disabled").exists())
        self.assertTrue((mods / "LinuxQrFix.dll.linux-disabled").is_file())
        self.assertFalse((mods / "LinuxQrFix.dll").exists())
        self.assertTrue((self.package / "Sinmai_Data/Plugins/x86_64.linux-disabled").is_dir())
        self.assertFalse((self.package / "Sinmai_Data/Plugins/x86_64").exists())

    def test_restore_is_idempotent_and_keeps_original_files(self) -> None:
        restore_windows_assets(self.package)
        before = {rel: (self.package / rel).stat().st_mtime_ns for rel in SHADER_ASSETS}
        notes = restore_windows_assets(self.package)
        self.assertEqual(notes, [])
        after = {rel: (self.package / rel).stat().st_mtime_ns for rel in SHADER_ASSETS}
        self.assertEqual(before, after)

    def test_restore_raises_when_original_backup_missing(self) -> None:
        (self.package / SHADER_ASSETS[0]).unlink()
        (self.package / f"{SHADER_ASSETS[0]}.orig").unlink()
        with self.assertRaises(AssetSwitchError):
            restore_windows_assets(self.package)

    def test_restore_handles_partial_patch_without_marker(self) -> None:
        # 转译中断时可能没有标记但 live 已被改写；此时也必须按 .orig 恢复。
        (self.package / NATIVE_SHADER_MARKER).unlink()
        notes = restore_windows_assets(self.package)
        for index, rel in enumerate(SHADER_ASSETS):
            self.assertEqual(
                (self.package / rel).read_text(encoding="utf-8"),
                f"ORIGINAL-WINDOWS-{index}",
            )
        self.assertTrue(any("避免 Proton 粉屏" in note for note in notes))
        self.assertFalse((self.package / "Sinmai_Data/Plugins/x86_64").exists())
        self.assertTrue((self.package / "Mods/ADXHIDIOMod.dll").is_file())
        self.assertFalse((self.package / "Mods/LinuxQrFix.dll").exists())

    def test_restore_is_noop_when_assets_already_original_and_no_marker(self) -> None:
        (self.package / NATIVE_SHADER_MARKER).unlink()
        restore_windows_assets(self.package)
        notes = restore_windows_assets(self.package)
        self.assertEqual(notes, [])

    def test_linux_plugin_dir_kept_when_it_contains_windows_dll(self) -> None:
        (self.package / "Sinmai_Data/Plugins/x86_64/extra.dll").write_text("win", encoding="utf-8")
        restore_windows_assets(self.package)
        self.assertTrue((self.package / "Sinmai_Data/Plugins/x86_64").is_dir())
        self.assertFalse((self.package / "Sinmai_Data/Plugins/x86_64.linux-disabled").exists())

    def _fake_core(self) -> Path:
        core = Path(self.tmp.name) / "maimai-native-core"
        (core / "build").mkdir(parents=True)
        (core / "tools").mkdir(parents=True)
        dxbc = core / "build" / "dxbc2spv"
        dxbc.write_text("#!/bin/sh\n", encoding="utf-8")
        dxbc.chmod(0o755)
        spirv = core / "build" / "spirv-cross"
        spirv.write_text("#!/bin/sh\n", encoding="utf-8")
        spirv.chmod(0o755)
        script = core / "tools" / "patch_game.py"
        script.write_text(
            "import os, sys\n"
            "from pathlib import Path\n"
            "base = Path(sys.argv[1])\n"
            "for rel in [\n"
            "    'Sinmai_Data/Resources/unity_builtin_extra',\n"
            "    'Sinmai_Data/Resources/unity default resources',\n"
            "    'Sinmai_Data/globalgamemanagers.assets',\n"
            "    'Sinmai_Data/resources.assets',\n"
            "]:\n"
            "    p = base / rel\n"
            "    if not p.with_suffix(p.suffix + '.orig').exists():\n"
            "        p.with_suffix(p.suffix + '.orig').write_bytes(p.read_bytes())\n"
            "    p.write_text('PATCHED-BY-FAKE', encoding='utf-8')\n"
            "assert os.environ.get('DXBC2SPV_PATH')\n"
            "assert os.environ.get('SPIRV_CROSS_PATH')\n",
            encoding="utf-8",
        )
        return core

    def _unpatched_package(self) -> None:
        (self.package / NATIVE_SHADER_MARKER).unlink()
        for rel in SHADER_ASSETS:
            original = self.package / f"{rel}.orig"
            (self.package / rel).write_bytes(original.read_bytes())

    def test_ensure_native_builds_missing_dxbc2spv_via_make(self) -> None:
        self._unpatched_package()
        core = self._fake_core()
        (core / "build" / "dxbc2spv").unlink()
        (core / "src" / "tools").mkdir(parents=True)
        (core / "src" / "tools" / "dxbc2spv.c").write_text("int main(void){return 0;}\n", encoding="utf-8")
        (core / "Makefile").write_text(".PHONY: tools\ntools:\n\tmkdir -p build\n\tcp src/tools/dxbc2spv.c build/dxbc2spv\n\tchmod +x build/dxbc2spv\n", encoding="utf-8")
        notes = ensure_native_assets(self.package, core_root=core)
        self.assertTrue((core / "build" / "dxbc2spv").is_file())
        self.assertTrue(any("make tools" in note for note in notes))
        self.assertTrue(any("已构建 dxbc2spv" in note for note in notes))
        self.assertTrue((self.package / NATIVE_SHADER_MARKER).is_file())

    def test_ensure_native_reports_make_failure(self) -> None:
        self._unpatched_package()
        core = self._fake_core()
        (core / "build" / "dxbc2spv").unlink()
        (core / "src" / "tools").mkdir(parents=True)
        (core / "src" / "tools" / "dxbc2spv.c").write_text("int main(void){return 0;}\n", encoding="utf-8")
        (core / "Makefile").write_text(".PHONY: tools\ntools:\n\t@echo build failed; exit 1\n", encoding="utf-8")
        with self.assertRaises(AssetSwitchError) as ctx:
            ensure_native_assets(self.package, core_root=core)
        self.assertIn("make tools", str(ctx.exception))
        self.assertIn("build failed", str(ctx.exception))

    def test_ensure_native_assets_patches_when_marker_missing(self) -> None:
        # 先将 live 设为 Windows 原始，再删标记并按下原生启动。
        for rel in SHADER_ASSETS:
            original = self.package / f"{rel}.orig"
            (self.package / rel).write_bytes(original.read_bytes())
        marker = self.package / NATIVE_SHADER_MARKER
        mods = self.package / "Mods"
        (mods / "LinuxQrFix.dll").rename(mods / "LinuxQrFix.dll.linux-disabled")
        (mods / "ADXHIDIOMod.dll.windows-disabled").rename(mods / "ADXHIDIOMod.dll")
        core = self._fake_core()
        notes = ensure_native_assets(self.package, core_root=core)
        self.assertTrue(any("转译" in note for note in notes))
        self.assertTrue(marker.is_file())
        for rel in SHADER_ASSETS:
            self.assertEqual(
                (self.package / rel).read_text(encoding="utf-8"), "PATCHED-BY-FAKE"
            )
        self.assertTrue((mods / "LinuxQrFix.dll").is_file())
        self.assertFalse((mods / "LinuxQrFix.dll.linux-disabled").exists())
        self.assertTrue((mods / "ADXHIDIOMod.dll.windows-disabled").is_file())
        self.assertFalse((mods / "ADXHIDIOMod.dll").exists())

    def test_ensure_native_assets_with_existing_marker_skips_conversion(self) -> None:
        notes = ensure_native_assets(self.package)
        self.assertEqual(notes, [])

    def test_ensure_native_assets_without_core_raises(self) -> None:
        (self.package / NATIVE_SHADER_MARKER).unlink()
        for rel in SHADER_ASSETS:
            original = self.package / f"{rel}.orig"
            (self.package / rel).write_bytes(original.read_bytes())
        with mock.patch("maimai_launcher.assets.find_native_assets_root", return_value=None):
            with self.assertRaises(AssetSwitchError):
                ensure_native_assets(self.package)

    def test_ensure_native_restores_linux_plugin_dir_before_core_check(self) -> None:
        # Proton 启动会把 Plugins/x86_64 与 LinuxQrFix 停用；即使没有核心包，
        # 原生启动前也必须先恢复这些 Linux 适配库，避免它们永久停在 disabled。
        # 先让 Shader 回到 Windows 原始状态，这样原生启动会走到“缺少核心包”分支。
        (self.package / NATIVE_SHADER_MARKER).unlink()
        for rel in SHADER_ASSETS:
            original = self.package / f"{rel}.orig"
            (self.package / rel).write_bytes(original.read_bytes())
        (self.package / "Sinmai_Data/Plugins/x86_64").rename(
            self.package / "Sinmai_Data/Plugins/x86_64.linux-disabled"
        )
        mods = self.package / "Mods"
        (mods / "LinuxQrFix.dll").rename(mods / "LinuxQrFix.dll.linux-disabled")
        (mods / "ADXHIDIOMod.dll.windows-disabled").rename(mods / "ADXHIDIOMod.dll")
        with mock.patch("maimai_launcher.assets.find_native_assets_root", return_value=None):
            with self.assertRaises(AssetSwitchError):
                ensure_native_assets(self.package)
        self.assertTrue((self.package / "Sinmai_Data/Plugins/x86_64").is_dir())
        self.assertFalse((self.package / "Sinmai_Data/Plugins/x86_64.linux-disabled").exists())
        self.assertTrue((mods / "LinuxQrFix.dll").is_file())
        self.assertFalse((mods / "LinuxQrFix.dll.linux-disabled").exists())


if __name__ == "__main__":
    unittest.main()
