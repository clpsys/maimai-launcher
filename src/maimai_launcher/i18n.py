from __future__ import annotations

import gettext
import re
from pathlib import Path
from typing import Any

LANGUAGES = ("zh_CN", "zh_TW", "en", "ja")
LANGUAGE_NAMES = {
    "zh_CN": "简体中文",
    "zh_TW": "繁體中文",
    "en": "English",
    "ja": "日本語",
}
DEFAULT_LANGUAGE = "zh_CN"

LOCALE_DIR = Path(__file__).resolve().parent / "locale"
DOMAIN = "maimai-launcher"

_CURRENT = DEFAULT_LANGUAGE
_TRANSLATION: gettext.GNUTranslations | None = None
_PATTERNS: list[tuple[str, str, int, re.Pattern[str]]] | None = None


def normalize_language(value: str | None) -> str:
    value = (value or "").strip().replace("-", "_").lower()
    aliases = {
        "zh": "zh_CN",
        "zh_cn": "zh_CN",
        "zh_hans": "zh_CN",
        "zh_sg": "zh_CN",
        "cht": "zh_TW",
        "zh_tw": "zh_TW",
        "zh_hant": "zh_TW",
        "zh_hk": "zh_TW",
        "en_us": "en",
        "en_gb": "en",
        "ja_jp": "ja",
        "jp": "ja",
    }
    if value in LANGUAGES:
        return value
    return aliases.get(value, DEFAULT_LANGUAGE)


def language() -> str:
    return _CURRENT


def _load_translation(lang: str) -> gettext.GNUTranslations | None:
    if lang == "zh_CN":
        return None
    path = LOCALE_DIR / lang / "LC_MESSAGES" / f"{DOMAIN}.mo"
    if not path.is_file():
        return None
    try:
        with path.open("rb") as handle:
            return gettext.GNUTranslations(handle)
    except OSError:
        return None


def set_language(value: str | None) -> str:
    global _CURRENT, _TRANSLATION, _PATTERNS
    _CURRENT = normalize_language(value)
    _TRANSLATION = _load_translation(_CURRENT)
    _PATTERNS = None
    return _CURRENT


def _exact(text: str) -> str:
    if _TRANSLATION is None:
        return text
    try:
        translated = _TRANSLATION.gettext(text)
    except (AttributeError, KeyError):
        return text
    return translated or text


def _patterns() -> list[tuple[str, str, int, re.Pattern[str]]]:
    global _PATTERNS
    if _PATTERNS is None:
        patterns: list[tuple[str, str, int, re.Pattern[str]]] = []
        if _TRANSLATION is not None:
            catalog = getattr(_TRANSLATION, "_catalog", {})
            for msgid, msgstr in catalog.items():
                if not isinstance(msgid, str) or not isinstance(msgstr, str):
                    continue
                if msgstr == msgid or not re.search(r"\{\d+\}", msgid):
                    continue
                pieces = re.split(r"(\{\d+\})", msgid)
                regex_parts: list[str] = []
                count = 0
                for piece in pieces:
                    if re.fullmatch(r"\{\d+\}", piece):
                        count += 1
                        regex_parts.append("(.*?)")
                    else:
                        regex_parts.append(re.escape(piece))
                if count == 0:
                    continue
                try:
                    pattern = re.compile("^" + "".join(regex_parts) + "$", re.S)
                except re.error:
                    continue
                patterns.append((msgid, msgstr, count, pattern))
        patterns.sort(key=lambda item: len(item[0]), reverse=True)
        _PATTERNS = patterns
    return _PATTERNS


def _translate_formatted(text: str) -> str:
    for _msgid, msgstr, count, pattern in _patterns():
        match = pattern.match(text)
        if not match:
            continue
        args = [_exact(match.group(index + 1)) for index in range(count)]
        try:
            return msgstr.format(*args)
        except (IndexError, KeyError, ValueError):
            continue
    return text


def tr(text: str) -> str:
    """把源语言文案转换为当前语言；支持已格式化动态文本的模板匹配。"""

    if not text or _CURRENT == "zh_CN" or not isinstance(text, str):
        return text
    exact = _exact(text)
    if exact != text:
        return exact
    stripped = text.strip()
    if stripped and stripped != text:
        translated = _exact(stripped)
        if translated != stripped:
            leading = text[: len(text) - len(text.lstrip())]
            trailing = text[len(text.rstrip()):]
            return f"{leading}{translated}{trailing}"
    return _translate_formatted(text)


def tr_format(template: str, *args: object) -> str:
    """翻译带 {0} 占位符的模板并格式化。"""

    localized = _exact(template)
    try:
        return localized.format(*(tr(str(arg)) for arg in args))
    except (IndexError, KeyError, ValueError):
        return localized


def translate_parts(parts: list[str], values: list[object]) -> str:
    """兼容分段拼接消息接口：parts 为源语言片段，values 为占位值。"""

    template = "".join(
        part + (f"{{{index}}}" if index < len(values) else "")
        for index, part in enumerate(parts)
    )
    return tr_format(template, *values)


class TrMixin:
    """为 Qt 控件记录源语言文案，切换语言时重新翻译而不丢失原文。"""

    def _retranslate_mixin(self) -> None:
        tooltip = getattr(self, "_i18n_tooltip_source", None)
        if tooltip is not None:
            super().setToolTip(tr(tooltip))
        accessible = getattr(self, "_i18n_accessible_source", None)
        if accessible is not None and hasattr(self, "setAccessibleName"):
            super().setAccessibleName(tr(accessible))

    def setToolTip(self, text: str) -> None:  # noqa: N802
        self._i18n_tooltip_source = text
        super().setToolTip(tr(text))

    def setAccessibleName(self, text: str) -> None:  # noqa: N802
        self._i18n_accessible_source = text
        super().setAccessibleName(tr(text))

    def retranslate(self) -> None:
        self._retranslate_mixin()


def _ui_classes():
    from PyQt6.QtWidgets import (
        QCheckBox,
        QComboBox,
        QLabel,
        QLineEdit,
        QPlainTextEdit,
        QPushButton,
    )

    return QCheckBox, QComboBox, QLabel, QLineEdit, QPlainTextEdit, QPushButton


def _install_widget_classes() -> None:
    try:
        QCheckBox, QComboBox, QLabel, QLineEdit, QPlainTextEdit, QPushButton = _ui_classes()
    except ImportError:
        return

    class TrLabel(TrMixin, QLabel):
        def __init__(self, text: str = "", parent=None) -> None:
            self._i18n_text_source = text
            super().__init__(tr(text), parent)

        def setText(self, text: str) -> None:  # noqa: N802
            self._i18n_text_source = text
            super().setText(tr(text))

        def retranslate(self) -> None:
            self._retranslate_mixin()
            super().setText(tr(self._i18n_text_source))

    class TrButton(TrMixin, QPushButton):
        def __init__(self, text: str = "", parent=None) -> None:
            self._i18n_text_source = text
            super().__init__(tr(text), parent)

        def setText(self, text: str) -> None:  # noqa: N802
            self._i18n_text_source = text
            super().setText(tr(text))

        def retranslate(self) -> None:
            self._retranslate_mixin()
            super().setText(tr(self._i18n_text_source))

    class TrCheckBox(TrMixin, QCheckBox):
        def __init__(self, text: str = "", parent=None) -> None:
            self._i18n_text_source = text
            super().__init__(tr(text), parent)

        def setText(self, text: str) -> None:  # noqa: N802
            self._i18n_text_source = text
            super().setText(tr(text))

        def retranslate(self) -> None:
            self._retranslate_mixin()
            super().setText(tr(self._i18n_text_source))

    class TrLineEdit(TrMixin, QLineEdit):
        def __init__(self, text: str = "", parent=None) -> None:
            super().__init__(text, parent)
            self._i18n_placeholder_source = self.placeholderText() or ""

        def setPlaceholderText(self, text: str) -> None:  # noqa: N802
            self._i18n_placeholder_source = text
            super().setPlaceholderText(tr(text))

        def retranslate(self) -> None:
            self._retranslate_mixin()
            super().setPlaceholderText(tr(self._i18n_placeholder_source))

    class TrPlainTextEdit(TrMixin, QPlainTextEdit):
        def __init__(self, parent=None) -> None:
            super().__init__(parent)
            self._i18n_placeholder_source = ""

        def setPlaceholderText(self, text: str) -> None:  # noqa: N802
            self._i18n_placeholder_source = text
            super().setPlaceholderText(tr(text))

        def retranslate(self) -> None:
            self._retranslate_mixin()
            super().setPlaceholderText(tr(self._i18n_placeholder_source))

    class TrComboBox(TrMixin, QComboBox):
        def __init__(self, parent=None) -> None:
            self._i18n_item_sources: list[str] = []
            super().__init__(parent)

        def addItem(self, text: str, userData=None) -> None:  # noqa: N802
            self._i18n_item_sources.append(text)
            if userData is None:
                super().addItem(tr(text))
            else:
                super().addItem(tr(text), userData)

        def insertItem(self, index: int, text: str, userData=None) -> None:  # noqa: N802
            self._i18n_item_sources.insert(index, text)
            if userData is None:
                super().insertItem(index, tr(text))
            else:
                super().insertItem(index, tr(text), userData)

        def setItemText(self, index: int, text: str) -> None:  # noqa: N802
            while len(self._i18n_item_sources) <= index:
                self._i18n_item_sources.append("")
            self._i18n_item_sources[index] = text
            super().setItemText(index, tr(text))

        def clear(self) -> None:
            super().clear()
            self._i18n_item_sources.clear()

        def retranslate(self) -> None:
            self._retranslate_mixin()
            for index, source in enumerate(self._i18n_item_sources):
                if index < super().count():
                    super().setItemText(index, tr(source))

    globals().update(
        {
            "TrLabel": TrLabel,
            "TrButton": TrButton,
            "TrCheckBox": TrCheckBox,
            "TrLineEdit": TrLineEdit,
            "TrPlainTextEdit": TrPlainTextEdit,
            "TrComboBox": TrComboBox,
        }
    )


_install_widget_classes()


def retranslate_widget_tree(root: Any) -> None:
    """刷新控件树里所有翻译感知控件的显示文本。"""

    from PyQt6.QtWidgets import QWidget

    widgets = [root]
    if isinstance(root, QWidget):
        widgets.extend(root.findChildren(QWidget))
    for widget in widgets:
        retranslate = getattr(widget, "retranslate", None)
        if callable(retranslate):
            retranslate()


set_language(DEFAULT_LANGUAGE)
