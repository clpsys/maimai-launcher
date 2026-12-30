from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtWidgets import QApplication, QMessageBox
except ImportError:  # pragma: no cover - PyQt6 缺失时跳过
    QApplication = None  # type: ignore[assignment]
    QMessageBox = None  # type: ignore[assignment]

from maimai_launcher.models import AppConfig
from maimai_launcher.vcruntime import VC_RUNTIME_DLLS


@unittest.skipIf(QApplication is None or QMessageBox is None, "PyQt6 不可用")
class VCRuntimeUiTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.compat = self.root / "compatdata"
        self.prefix = self.compat / "pfx"
        (self.prefix / "drive_c" / "windows" / "system32").mkdir(parents=True)
        self.config = AppConfig(
            mode="proton",
            engine="proton",
            compat_data=str(self.compat),
            steam_dir=str(self.root / "Steam"),
            proton_path=str(self.root / "proton"),
            language="zh_CN",
        )

    def _window(self):
        from maimai_launcher.config import save_config
        from maimai_launcher.ui import LauncherWindow

        config_path = self.root / "config.json"
        save_config(self.config, config_path)
        window = LauncherWindow(config_path)
        self.addCleanup(window.close)
        return window

    def _wait(self, predicate, timeout: float = 5.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.01)
        self.app.processEvents()
        return predicate()

    def test_missing_runtime_prompts_and_cancel_blocks_launch(self) -> None:
        window = self._window()
        captured = {}

        def fake_exec(box):
            captured["title"] = box.windowTitle()
            captured["text"] = box.text()
            captured["info"] = box.informativeText()
            return QMessageBox.StandardButton.No

        with mock.patch.object(QMessageBox, "exec", fake_exec):
            result = window._ensure_vc_runtime_before_launch()
        self.assertFalse(result)
        self.assertEqual(captured["title"], "缺少 VC++ 运行库")
        self.assertIn("msvcr110.dll", captured["text"])
        self.assertIn("微软官方", captured["info"])
        self.assertFalse(window._vc_installing)

    def test_confirm_installs_then_resumes_launch(self) -> None:
        window = self._window()
        calls = {}

        def fake_install(prefix, **kwargs):
            calls["prefix"] = prefix
            calls["kwargs"] = kwargs

        with mock.patch.object(
            QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
        ), mock.patch(
            "maimai_launcher.ui.install_vc_runtime", side_effect=fake_install
        ), mock.patch.object(window, "_launch") as relaunch:
            result = window._ensure_vc_runtime_before_launch()
            self.assertFalse(result)
            self.assertTrue(window._vc_installing)
            self.assertTrue(self._wait(lambda: not window._vc_installing))
            self.assertTrue(
                self._wait(lambda: relaunch.call_count == 1),
                "运行库安装完成后应自动继续启动",
            )
        self.assertEqual(calls["prefix"], self.prefix)
        self.assertEqual(calls["kwargs"]["engine"], "proton")

    def test_install_failure_shows_error_and_does_not_launch(self) -> None:
        window = self._window()

        def fake_install(prefix, **kwargs):
            raise RuntimeError("boom")

        with mock.patch.object(
            QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
        ), mock.patch(
            "maimai_launcher.ui.install_vc_runtime", side_effect=fake_install
        ), mock.patch.object(window, "_launch") as relaunch:
            window._ensure_vc_runtime_before_launch()
            self.assertTrue(self._wait(lambda: not window._vc_installing))
            self.app.processEvents()
            relaunch.assert_not_called()
        self.assertIsNotNone(window._notice_override)
        self.assertEqual(window._notice_override[1], "error")

    def test_complete_prefix_skips_prompt(self) -> None:
        for name in VC_RUNTIME_DLLS:
            (self.prefix / "drive_c" / "windows" / "system32" / name).write_bytes(b"dll")
        window = self._window()
        with mock.patch.object(QMessageBox, "exec") as exec_mock:
            self.assertTrue(window._ensure_vc_runtime_before_launch())
            exec_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
