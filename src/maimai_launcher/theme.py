from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QWidget

RESOURCE_DIR = Path(__file__).resolve().parent / "resources"

LIGHT = {
    "canvas": "#F5F5F7",
    "canvas_top": "#FAFAFC",
    "sidebar": "#F2F2F7",
    "surface": "#FFFFFF",
    "surface2": "#F2F2F7",
    "field": "#F2F2F7",
    "ink": "#1D1D1F",
    "ink2": "#6E6E73",
    "ink3": "#8E8E93",
    "line": "#D1D1D6",
    "line_strong": "#C7C7CC",
    "hairline": "rgba(0, 0, 0, 18)",
    "hairline_strong": "rgba(0, 0, 0, 28)",
    "accent": "#007AFF",
    "accent_hover": "#0071E3",
    "accent_pressed": "#0062C4",
    "accent_soft": "#E5F1FF",
    "accent_text": "#007AFF",
    "ok": "#248A3D",
    "ok_soft": "#E8F8EC",
    "warn": "#B25000",
    "warn_soft": "#FFF3E0",
    "error": "#D70015",
    "error_soft": "#FFEBE9",
    "log_bg": "#F5F5F7",
    "log_ink": "#1D1D1F",
    "log_dim": "#AEAEB2",
    "sidebar_hover": "rgba(0, 0, 0, 13)",
    "sidebar_checked": "rgba(0, 122, 255, 31)",
    "sidebar_pressed": "rgba(0, 0, 0, 24)",
    "selection": "#B3D7FF",
    "selection_ink": "#1D1D1F",
}

DARK = {
    "canvas": "#1C1C1E",
    "canvas_top": "#242426",
    "sidebar": "#232325",
    "surface": "#2C2C2E",
    "surface2": "#3A3A3C",
    "field": "#3A3A3C",
    "ink": "#F5F5F7",
    "ink2": "#AEAEB2",
    "ink3": "#8E8E93",
    "line": "#48484A",
    "line_strong": "#5A5A5E",
    "hairline": "rgba(255, 255, 255, 22)",
    "hairline_strong": "rgba(255, 255, 255, 34)",
    "accent": "#0A84FF",
    "accent_hover": "#2E95FF",
    "accent_pressed": "#006EDB",
    "accent_soft": "#0F2F55",
    "accent_text": "#64B5FF",
    "ok": "#30D158",
    "ok_soft": "#163B22",
    "warn": "#FF9F0A",
    "warn_soft": "#4A3211",
    "error": "#FF453A",
    "error_soft": "#4A1B19",
    "log_bg": "#000000",
    "log_ink": "#F2F2F7",
    "log_dim": "#AEAEB2",
    "sidebar_hover": "rgba(255, 255, 255, 18)",
    "sidebar_checked": "rgba(10, 132, 255, 52)",
    "sidebar_pressed": "rgba(255, 255, 255, 28)",
    "selection": "#0A4F9A",
    "selection_ink": "#FFFFFF",
}

FONT_FAMILIES = [
    "SF Pro Text",
    "SF Pro Display",
    ".AppleSystemUIFont",
    "Noto Sans CJK SC",
    "Noto Sans SC",
    "Noto Sans",
    "DejaVu Sans",
]
DISPLAY_FAMILIES = [
    "SF Pro Display",
    "SF Pro Text",
    ".AppleSystemUIFont",
    "Noto Sans CJK SC",
    "Noto Sans SC",
    "Noto Sans",
    "DejaVu Sans",
]
MONO_FAMILIES = [
    "SF Mono",
    "Menlo",
    "Noto Sans Mono",
    "DejaVu Sans Mono",
    "Liberation Mono",
]

_ACTIVE_DARK = False


def is_dark() -> bool:
    return _ACTIVE_DARK


def ui_font(pixel_size: int = 13, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPixelSize(pixel_size)
    font.setWeight(weight)
    return font


def display_font(
    pixel_size: int = 30, weight: QFont.Weight = QFont.Weight.Bold
) -> QFont:
    font = QFont()
    font.setFamilies(DISPLAY_FAMILIES)
    font.setPixelSize(pixel_size)
    font.setWeight(weight)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -0.4)
    return font


def mono_font(pixel_size: int = 12) -> QFont:
    font = QFont()
    font.setFamilies(MONO_FAMILIES)
    font.setPixelSize(pixel_size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def add_shadow(
    widget: QWidget,
    blur: int = 28,
    offset_y: int = 8,
    alpha: int | None = None,
) -> None:
    """给卡片加柔和的层级阴影，靠材质与层级区分而不是边框堆叠。"""

    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset_y)
    if alpha is None:
        alpha = 72 if _ACTIVE_DARK else 20
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)


def _detect_dark(app: QApplication) -> bool:
    override = os.environ.get("MAIMAI_LAUNCHER_THEME", "").strip().lower()
    if override in {"dark", "light"}:
        return override == "dark"
    try:
        hints = app.styleHints()
        return hints.colorScheme() == Qt.ColorScheme.Dark
    except (AttributeError, TypeError):
        return False


def apply_app_style(app: QApplication) -> None:
    global _ACTIVE_DARK
    _ACTIVE_DARK = _detect_dark(app)
    tokens = DARK if _ACTIVE_DARK else LIGHT
    app.setStyle("Fusion")
    app.setFont(ui_font())
    palette = app.palette()
    for role, key in (
        (QPalette.ColorRole.Window, "canvas"),
        (QPalette.ColorRole.Base, "surface"),
        (QPalette.ColorRole.WindowText, "ink"),
        (QPalette.ColorRole.Text, "ink"),
        (QPalette.ColorRole.PlaceholderText, "ink3"),
        (QPalette.ColorRole.Button, "surface"),
        (QPalette.ColorRole.ButtonText, "ink"),
        (QPalette.ColorRole.Highlight, "accent"),
        (QPalette.ColorRole.HighlightedText, None),
        (QPalette.ColorRole.ToolTipBase, "ink"),
        (QPalette.ColorRole.ToolTipText, "surface"),
    ):
        value = tokens[key] if key is not None else "#FFFFFF"
        palette.setColor(role, QColor(value))
    app.setPalette(palette)
    app.setStyleSheet(build_stylesheet(_ACTIVE_DARK))


def build_stylesheet(dark: bool = False) -> str:
    t = DARK if dark else LIGHT
    suffix = "-dark" if dark else ""
    check_off = (RESOURCE_DIR / f"check-off{suffix}.svg").as_posix()
    check_on = (RESOURCE_DIR / f"check-on{suffix}.svg").as_posix()
    return f"""
QWidget {{
    color: {t['ink']};
    font-size: 13px;
}}
QMainWindow, QWidget#root {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 {t['canvas_top']}, stop: 1 {t['canvas']}
    );
}}
QWidget#mainPane, QWidget#header {{
    background: transparent;
}}
QFrame#sidebar {{
    background: {t['sidebar']};
    border: none;
    border-right: 1px solid {t['hairline']};
}}
QLabel#brandTitle {{
    color: {t['ink']};
    font-size: 15px;
    font-weight: 700;
}}
QLabel#brandSubtitle {{
    color: {t['ink3']};
    font-size: 11px;
}}
QLabel#headerTitle {{
    color: {t['ink']};
    font-size: 24px;
    font-weight: 700;
}}
QLabel#headerSubtitle {{
    color: {t['ink2']};
    font-size: 12px;
}}
QLabel#sectionLabel, QLabel#sidebarSection {{
    color: {t['ink3']};
    font-size: 11px;
    font-weight: 600;
}}
QPushButton#sideButton {{
    background: transparent;
    color: {t['ink']};
    border: none;
    border-radius: 9px;
    padding: 0 12px;
    min-height: 40px;
    max-height: 40px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}}
QPushButton#sideButton:hover {{
    background: {t['sidebar_hover']};
}}
QPushButton#sideButton:pressed {{
    background: {t['sidebar_pressed']};
}}
QPushButton#sideButton:checked {{
    background: {t['sidebar_checked']};
    color: {t['accent_text']};
    font-weight: 600;
}}
QPushButton#sideButton:focus {{
    border: 1px solid {t['accent']};
}}
QPushButton#sideButton:disabled {{
    color: {t['ink3']};
    background: transparent;
}}
QFrame#hero {{
    background: {t['surface']};
    border: 1px solid {t['hairline']};
    border-radius: 18px;
}}
QLabel#heroEyebrow {{
    color: {t['accent_text']};
    font-size: 11px;
    font-weight: 700;
}}
QLabel#heroTitle {{
    color: {t['ink']};
    font-size: 30px;
    font-weight: 700;
}}
QLabel#heroPath {{
    color: {t['ink2']};
    font-size: 12px;
}}
QLabel#heroHint {{
    color: {t['ink2']};
    font-size: 12px;
}}
QLabel#shortcutHint {{
    color: {t['ink3']};
    font-size: 11px;
}}
QLabel#heroNotice {{
    color: {t['error']};
    font-size: 12px;
    font-weight: 500;
}}
QLabel#heroNotice[level="warn"] {{ color: {t['warn']}; }}
QLabel#heroNotice[level="ok"] {{ color: {t['ok']}; }}
QLabel#heroNotice[level="info"] {{ color: {t['ink2']}; }}
QLabel#heroPill {{
    border-radius: 11px;
    padding: 4px 11px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#heroPill[state="ok"] {{ background: {t['ok_soft']}; color: {t['ok']}; }}
QLabel#heroPill[state="warn"] {{ background: {t['warn_soft']}; color: {t['warn']}; }}
QLabel#heroPill[state="error"] {{ background: {t['error_soft']}; color: {t['error']}; }}
QLabel#heroPill[state="run"] {{ background: {t['accent_soft']}; color: {t['accent_text']}; }}
QLabel#heroPill[state="idle"] {{ background: {t['surface2']}; color: {t['ink2']}; }}
QPushButton#launchButton {{
    background: {t['accent']};
    color: #FFFFFF;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 0 20px;
    min-height: 40px;
    max-height: 40px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#launchButton:hover {{ background: {t['accent_hover']}; }}
QPushButton#launchButton:pressed {{ background: {t['accent_pressed']}; }}
QPushButton#launchButton:focus {{ border-color: {t['ink']}; }}
QPushButton#launchButton:disabled {{
    background: {t['surface2']};
    color: {t['ink3']};
    border-color: transparent;
}}
QPushButton#stopButton {{
    background: transparent;
    color: {t['ink']};
    border: 1px solid {t['line_strong']};
    border-radius: 10px;
    padding: 0 16px;
    min-height: 40px;
    max-height: 40px;
    font-size: 13px;
    font-weight: 500;
}}
QPushButton#stopButton:hover {{
    background: {t['surface2']};
}}
QPushButton#stopButton:pressed {{
    background: {t['line']};
}}
QPushButton#stopButton:focus {{ border-color: {t['accent']}; }}
QPushButton#stopButton:disabled {{
    color: {t['ink3']};
    border-color: {t['line']};
}}
QFrame#card {{
    background: {t['surface']};
    border: 1px solid {t['hairline']};
    border-radius: 16px;
}}
QLabel#cardTitle {{
    color: {t['ink']};
    font-size: 15px;
    font-weight: 600;
}}
QLabel#fieldLabel {{
    color: {t['ink2']};
    font-size: 12px;
    font-weight: 500;
}}
QLabel#fieldHint {{
    color: {t['ink3']};
    font-size: 12px;
}}
QLabel#fieldHint[level="ok"] {{ color: {t['ok']}; }}
QLabel#fieldHint[level="warn"] {{ color: {t['warn']}; }}
QLabel#fieldHint[level="error"] {{ color: {t['error']}; }}
QLabel#fieldHint[level="info"] {{ color: {t['ink2']}; }}
QLabel#pageHint {{
    color: {t['ink2']};
    font-size: 12px;
}}
QLabel#summaryBadge {{
    border-radius: 10px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#summaryBadge[level="ok"] {{ background: {t['ok_soft']}; color: {t['ok']}; }}
QLabel#summaryBadge[level="warn"] {{ background: {t['warn_soft']}; color: {t['warn']}; }}
QLabel#summaryBadge[level="error"] {{ background: {t['error_soft']}; color: {t['error']}; }}
QLabel#checkState {{
    font-size: 11px;
    font-weight: 600;
}}
QLabel#checkState[level="ok"] {{ color: {t['ok']}; }}
QLabel#checkState[level="warn"] {{ color: {t['warn']}; }}
QLabel#checkState[level="error"] {{ color: {t['error']}; }}
QLabel#checkTitle {{
    color: {t['ink']};
    font-size: 13px;
    font-weight: 500;
}}
QLabel#checkDetail {{
    color: {t['ink3']};
    font-size: 11px;
}}
QFrame#checkRow {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {t['hairline']};
}}
QLineEdit#fieldInput {{
    background: {t['field']};
    color: {t['ink']};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 0 10px;
    min-height: 32px;
    max-height: 32px;
    font-size: 12px;
    selection-background-color: {t['selection']};
    selection-color: {t['selection_ink']};
}}
QLineEdit#fieldInput:hover {{ border-color: {t['line_strong']}; }}
QLineEdit#fieldInput:focus {{
    border-color: {t['accent']};
    background: {t['surface']};
}}
QLineEdit#fieldInput[invalid="true"] {{
    border-color: {t['error']};
    background: {t['error_soft']};
}}
QLineEdit#fieldInput:read-only {{
    color: {t['ink2']};
    background: {t['surface2']};
}}
QPushButton#browseButton {{
    background: {t['surface2']};
    color: {t['ink']};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 0;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#browseButton:hover {{
    background: {t['line']};
}}
QPushButton#browseButton:pressed {{ background: {t['line_strong']}; }}
QPushButton#browseButton:focus {{ border-color: {t['accent']}; }}
QPushButton#browseButton:disabled {{
    color: {t['ink3']};
    background: {t['surface2']};
}}
QPushButton#ghostButton {{
    background: {t['surface']};
    color: {t['ink']};
    border: 1px solid {t['line_strong']};
    border-radius: 8px;
    padding: 6px 12px;
    min-height: 20px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#ghostButton:hover {{ background: {t['surface2']}; }}
QPushButton#ghostButton:pressed {{ background: {t['line']}; }}
QPushButton#ghostButton:focus {{ border-color: {t['accent']}; }}
QPushButton#ghostButton:disabled {{ color: {t['ink3']}; border-color: {t['line']}; }}
QPushButton#miniButton {{
    background: transparent;
    color: {t['ink2']};
    border: 1px solid {t['line']};
    border-radius: 8px;
    padding: 4px 10px;
    min-height: 18px;
    font-size: 11px;
    font-weight: 500;
}}
QPushButton#miniButton:hover {{
    background: {t['surface2']};
    color: {t['ink']};
}}
QPushButton#miniButton:pressed {{ background: {t['line']}; }}
QPushButton#miniButton:focus {{ border-color: {t['accent']}; }}
QPushButton#miniButton:disabled {{ color: {t['ink3']}; border-color: {t['line']}; }}
QPushButton#miniButton:checked {{
    background: {t['ink']};
    color: {t['surface']};
    border-color: {t['ink']};
}}
QPushButton#miniButton:checked:hover {{ background: {t['ink2']}; }}
QPushButton#disclosureButton {{
    background: transparent;
    color: {t['ink2']};
    border: none;
    text-align: left;
    padding: 6px 2px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#disclosureButton:hover {{ color: {t['ink']}; }}
QCheckBox {{
    color: {t['ink2']};
    font-size: 12px;
    spacing: 8px;
    background: transparent;
}}
QCheckBox:hover {{ color: {t['ink']}; }}
QCheckBox:focus {{ color: {t['accent_text']}; }}
QCheckBox:disabled {{ color: {t['ink3']}; }}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border: none;
    background: transparent;
}}
QCheckBox::indicator:unchecked {{ image: url({check_off}); }}
QCheckBox::indicator:checked {{ image: url({check_on}); }}

QFrame#netDivider {{
    background: {t['hairline']};
    border: none;
}}
QComboBox {{
    background: {t['field']};
    color: {t['ink']};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 0 8px;
    min-height: 32px;
    max-height: 32px;
    font-size: 12px;
}}
QComboBox:hover {{ border-color: {t['line_strong']}; }}
QComboBox:focus {{ border-color: {t['accent']}; background: {t['surface']}; }}
QComboBox:disabled {{ color: {t['ink3']}; background: {t['surface2']}; }}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox#languageSelector {{
    padding: 0 12px;
    min-height: 38px;
    max-height: 38px;
    font-size: 13px;
}}
QComboBox QAbstractItemView {{
    background: {t['surface']};
    color: {t['ink']};
    border: 1px solid {t['line']};
    border-radius: 8px;
    selection-background-color: {t['accent_soft']};
    selection-color: {t['ink']};
    outline: none;
}}

QFrame#callout {{
    background: {t['surface2']};
    border: 1px solid transparent;
    border-radius: 12px;
}}
QLabel#calloutTitle {{
    color: {t['ink2']};
    font-size: 11px;
    font-weight: 600;
}}
QLabel#calloutText {{
    color: {t['ink2']};
    font-size: 12px;
}}
QPlainTextEdit#logView {{
    background: {t['log_bg']};
    color: {t['log_ink']};
    border: 1px solid {t['hairline']};
    border-radius: 12px;
    padding: 10px;
    selection-background-color: {t['selection']};
    selection-color: {t['selection_ink']};
}}
QStackedWidget {{ background: transparent; }}
QScrollArea#checksScroll {{
    background: transparent;
    border: none;
}}
QScrollArea#checksScroll > QWidget > QWidget {{
    background: transparent;
}}
QScrollArea#checksScroll QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 0;
}}
QScrollArea#checksScroll QScrollBar::handle:vertical {{
    background: {t['line_strong']};
    border-radius: 3px;
    min-height: 22px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 0;
}}
QScrollBar::handle:vertical {{
    background: {t['line_strong']};
    border-radius: 4px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{ background: {t['ink3']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
    background: transparent;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 0 2px;
}}
QScrollBar::handle:horizontal {{
    background: {t['line_strong']};
    border-radius: 4px;
    min-width: 28px;
}}
QScrollBar::handle:horizontal:hover {{ background: {t['ink3']}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
    background: transparent;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
QToolTip {{
    background: {t['ink']};
    color: {t['surface']};
    border: none;
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 12px;
}}
QMessageBox {{
    background: {t['surface']};
}}
QMessageBox QLabel {{
    color: {t['ink']};
    font-size: 13px;
}}
QMessageBox QPushButton {{
    background: {t['surface']};
    color: {t['ink']};
    border: 1px solid {t['line_strong']};
    border-radius: 8px;
    padding: 6px 14px;
    min-width: 72px;
    min-height: 22px;
}}
QMessageBox QPushButton:hover {{ background: {t['surface2']}; }}
QMessageBox QPushButton:default {{
    background: {t['accent']};
    color: #FFFFFF;
    border-color: {t['accent']};
}}
"""


def repolish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
