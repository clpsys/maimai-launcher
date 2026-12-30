from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from maimai_launcher import i18n
from maimai_launcher.models import AppConfig


class I18nTests(unittest.TestCase):
    def tearDown(self) -> None:
        i18n.set_language("zh_CN")

    def test_languages_and_normalization(self) -> None:
        self.assertEqual(i18n.LANGUAGES, ("zh_CN", "zh_TW", "en", "ja"))
        self.assertEqual(i18n.normalize_language("zh-Hant"), "zh_TW")
        self.assertEqual(i18n.normalize_language("en-US"), "en")
        self.assertEqual(i18n.normalize_language("ja-JP"), "ja")
        self.assertEqual(i18n.normalize_language("fr"), "zh_CN")

    def test_chinese_traditional_and_english_translations(self) -> None:
        expected = {
            "zh_CN": "启动游戏",
            "zh_TW": "啟動遊戲",
            "en": "Launch game",
            "ja": "ゲームを起動",
        }
        for language, text in expected.items():
            i18n.set_language(language)
            self.assertEqual(i18n.tr("启动游戏"), text)

    def test_dynamic_template_translation(self) -> None:
        i18n.set_language("en")
        self.assertEqual(
            i18n.tr_format(
                "已读取 {0} · 20 位 · 按 Enter 可在受付画面刷卡", "aime.txt"
            ),
            "Loaded aime.txt · 20 digits · press Enter at reception to swipe",
        )
        self.assertEqual(
            i18n.tr("检测到正在运行的游戏进程（PID 123）"),
            "Running game process detected (PID 123)",
        )

    def test_language_names_are_translated(self) -> None:
        i18n.set_language("en")
        self.assertEqual(i18n.tr("简体中文"), "Simplified Chinese")
        self.assertEqual(i18n.tr("繁體中文"), "Traditional Chinese")
        i18n.set_language("zh_TW")
        self.assertEqual(i18n.tr("简体中文"), "簡體中文")

    def test_locale_catalogs_exist(self) -> None:
        for language in ("en", "zh_TW", "ja"):
            mo = i18n.LOCALE_DIR / language / "LC_MESSAGES" / "maimai-launcher.mo"
            po = mo.with_suffix(".po")
            self.assertTrue(mo.is_file(), mo)
            self.assertTrue(po.is_file(), po)

    def test_config_language_roundtrip_and_validation(self) -> None:
        config = AppConfig.from_dict({"language": "en"})
        self.assertEqual(config.language, "en")
        self.assertEqual(AppConfig.from_dict({"language": "xx"}).language, "zh_CN")

    def test_update_locales_check_passes(self) -> None:
        script = Path(__file__).resolve().parents[1] / "scripts" / "update-locales.py"
        result = subprocess.run(
            [sys.executable, str(script), "--check"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_english_ui_strings_are_available(self) -> None:
        i18n.set_language("en")
        for chinese, english in {
            "项目主页": "Project homepage",
            "Proton 说明": "About Proton",
            "语言": "Language",
            "启动方式": "Launch mode",
        }.items():
            self.assertEqual(i18n.tr(chinese), english)


if __name__ == "__main__":
    unittest.main()
