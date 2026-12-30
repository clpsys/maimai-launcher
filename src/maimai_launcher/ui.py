from __future__ import annotations

import os
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PyQt6.QtCore import QObject, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QFont, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QGridLayout,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, PROJECT_URL
from .config import default_config_path, load_config, save_config
from .detect import autodetect, expand, validate
from .compat import (
    CORE_REPO_URL,
    PROTON_RECOMMENDED_APPID,
    PROTON_RECOMMENDED_NAME,
    PROTON_RECOMMENDED_STORE_URL,
    PROTON_RECOMMENDED_VERSION,
    UNITY_CHANGESET,
    UNITY_LINUX_SUPPORT_URL,
    UNITY_VERSION,
    find_native_assets_root,
    inspect_proton,
    unity_support_present,
)
from .models import AppConfig, CheckResult, has_errors
from .core_download import (
    CORE_DOWNLOAD_SHA256,
    CORE_DOWNLOAD_URL,
    CORE_DOWNLOAD_VERSION,
    CoreDownloadError,
    default_core_dir,
    download_core_package,
)
from .netcard import (
    DEFAULT_AIMEDB_PORT,
    NetConfig,
    NetConfigError,
    aime_path,
    load_aimedb,
    load_card,
    load_net_config,
    network_checks,
    normalize_card,
    package_dir,
    probe_server,
    save_aimedb,
    save_card,
    save_net_config,
    validate_net,
)
from .planner import LaunchPlanError, build_plan
from .runtime import GameAlreadyRunning, GameRunner, find_game_processes, prepare_launch
from .vcruntime import (
    VC_REDIST_SHA256,
    VC_REDIST_URL,
    VCRuntimeInstallError,
    install_vc_runtime,
    missing_vc_runtime_dlls,
)
from .i18n import (
    LANGUAGES,
    LANGUAGE_NAMES,
    TrButton,
    TrCheckBox,
    TrComboBox,
    TrLabel,
    TrLineEdit,
    TrPlainTextEdit,
    retranslate_widget_tree,
    set_language as set_ui_language,
    tr,
    tr_format,
)
from .theme import (
    RESOURCE_DIR,
    add_shadow,
    display_font,
    is_dark,
    mono_font,
    repolish,
    ui_font,
)

MODE_ORDER = [
    ("proton", "proton"),
    ("proton", "wine"),
    ("native", "native"),
]

MODE_COPY = {
    ("proton", "proton"): {
        "length_name": "Proton",
        "eyebrow": "STEAM PROTON  ·  WINDOWS COMPATIBILITY",
        "hint": "Steam 兼容前缀  ·  start.bat",
        "callout": "通过 Steam Proton 启动 Windows 版游戏；支持 Proton Experimental、其它 Proton 与 GE-Proton。自动处理兼容前缀、Y: 盘映射与着色器切换，缺少 start.bat 时自动写入内置版本。",
        "subtitle": "通过 Steam 的兼容层运行 Windows 版游戏",
    },
    ("proton", "wine"): {
        "length_name": "Wine",
        "eyebrow": "WINE  ·  WINDOWS COMPATIBILITY",
        "hint": "独立 Wine 前缀  ·  start.bat",
        "callout": "使用独立 Wine 前缀启动 Windows 版游戏；优先使用游戏目录的 start.bat，缺失时自动写入内置版本。",
        "subtitle": "使用独立的 Wine 前缀运行 Windows 版游戏",
    },
    ("native", "native"): {
        "length_name": "Linux 原生",
        "eyebrow": "LINUX NATIVE  ·  UNITY PLAYER",
        "hint": "Sinmai.x86_64  ·  GLCore",
        "callout": "直接启动 Linux 原生版；优先使用游戏目录的 run_game.sh，缺失时自动写入内置版本。",
        "subtitle": "运行 clpsys/sinmai-linux-native 部署的原生 Unity 运行时",
    },
}

ERROR_FIELD_MAP = {
    "game_root": ["game_root"],
    "steam": ["steam_dir"],
    "proton": ["proton_path"],
    "compat": ["compat_data"],
    "y_link": ["compat_data", "wine_prefix"],
    "wine_bin": ["wine_bin"],
    "wine_prefix": ["wine_prefix"],
    "native_root": ["native_root"],
    "native_player": ["native_root"],
    "native_script": ["native_root"],
}


def set_prop(widget: QWidget, name: str, value: str) -> None:
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    repolish(widget)


class ElidedLabel(QLabel):
    def __init__(
        self,
        text: str = "",
        mode: Qt.TextElideMode = Qt.TextElideMode.ElideMiddle,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._mode = mode
        self._full_text = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(20)
        self.setFullText(text)

    def setFullText(self, text: str) -> None:
        self._full_text = text or ""
        self._apply_elision()

    def fullText(self) -> str:
        return self._full_text

    def retranslate(self) -> None:
        self._apply_elision()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_elision()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == event.Type.FontChange:
            self._apply_elision()

    def _apply_elision(self) -> None:
        width = max(self.width(), 10)
        translated = tr(self._full_text)
        self.setToolTip(translated)
        text = self.fontMetrics().elidedText(translated, self._mode, width)
        super().setText(text)


class CheckRow(QFrame):
    STATE_TEXT = {"ok": "就绪", "warn": "注意", "error": "未通过"}

    def __init__(self, check: CheckResult, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("checkRow")
        self.setFixedHeight(43)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 5, 0, 5)
        layout.setSpacing(10)

        state = TrLabel(self.STATE_TEXT.get(check.level, check.level))
        state.setObjectName("checkState")
        state.setProperty("level", check.level)
        state.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        state.setFixedWidth(44)
        layout.addWidget(state)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(0)
        title = TrLabel(check.label)
        title.setObjectName("checkTitle")
        text_col.addWidget(title)
        detail = ElidedLabel(check.detail or "—")
        detail.setObjectName("checkDetail")
        detail.setFont(ui_font(12))
        text_col.addWidget(detail)
        layout.addLayout(text_col, 1)
        self.setToolTip(f"{check.label}：{check.detail}")


class FieldRow(QWidget):
    def __init__(
        self,
        label: str,
        placeholder: str,
        on_browse: Callable[[], None],
        on_changed: Callable[[str], None],
        tooltip: str = "",
        browse_label: str = "浏览",
        browse_tooltip: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setMinimumHeight(36)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.label = TrLabel(label)
        self.label.setObjectName("fieldLabel")
        self.label.setFixedWidth(122)
        self.label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        if tooltip:
            self.label.setToolTip(tooltip)
        layout.addWidget(self.label)

        self.edit = TrLineEdit()
        self.edit.setObjectName("fieldInput")
        self.edit.setPlaceholderText(placeholder)
        self.edit.setClearButtonEnabled(True)
        self.edit.setMinimumWidth(120)
        if tooltip:
            self.edit.setToolTip(tooltip)
        self.edit.textEdited.connect(on_changed)
        layout.addWidget(self.edit, 1)

        self.browse = TrButton(browse_label)
        self.browse.setObjectName("browseButton")
        self.browse.setFixedSize(56, 34)
        self.browse.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse.setToolTip(browse_tooltip or tooltip or f"选择{label}")
        self.browse.clicked.connect(on_browse)
        layout.addWidget(self.browse)
        self.label.setBuddy(self.edit)


class _RunnerBridge(QObject):
    line_received = pyqtSignal(str)
    game_exited = pyqtSignal(int)


class _ProbeBridge(QObject):
    done = pyqtSignal(bool, str)


class _CoreDownloadBridge(QObject):
    done = pyqtSignal(bool, str)


class _VCRuntimeBridge(QObject):
    stage = pyqtSignal(str)
    done = pyqtSignal(bool, str)


class _UnityRuntimeBridge(QObject):
    stage = pyqtSignal(str)
    done = pyqtSignal(bool, str)


class LauncherWindow(QMainWindow):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__()
        self.config_path = Path(config_path) if config_path else default_config_path()
        self.config = autodetect(load_config(self.config_path), overwrite=False)
        set_ui_language(self.config.language)
        self.current_checks: list[CheckResult] = []
        self._inputs: dict[str, list[QLineEdit]] = {}
        self._browse_buttons: list[QPushButton] = []
        self._checkboxes: list[QCheckBox] = []
        self._sidebar_buttons: list[QPushButton] = []
        self._side_icons: list[tuple[QPushButton, str, str]] = []
        self._net_controls: list[QWidget] = []
        self._net_dirty = False
        self._card_dirty = False
        self._loading_net = False
        self._net_loaded_package: Optional[Path] = None
        self._net_raw: Optional[NetConfig] = None
        self._notice_override: Optional[tuple[str, str]] = None
        self._stopping = False
        self._launching = False
        self._last_active = False
        self._launch_title = ""
        self._pending_log: list[str] = []
        self._log_line_count = 0

        self.runner = GameRunner()
        self._bridge = _RunnerBridge(self)
        self._bridge.line_received.connect(self._on_game_line)
        self._bridge.game_exited.connect(self._on_game_exit)
        self._probe_bridge = _ProbeBridge(self)
        self._probe_bridge.done.connect(self._on_probe_done)
        self._core_bridge = _CoreDownloadBridge(self)
        self._core_bridge.done.connect(self._on_core_download_done)
        self._core_downloading = False
        self._vc_bridge = _VCRuntimeBridge(self)
        self._vc_bridge.stage.connect(self._on_vc_runtime_stage)
        self._vc_bridge.done.connect(self._on_vc_runtime_done)
        self._vc_installing = False
        self._resume_launch_after_vc = False
        self._unity_bridge = _UnityRuntimeBridge(self)
        self._unity_bridge.stage.connect(self._on_unity_runtime_stage)
        self._unity_bridge.done.connect(self._on_unity_runtime_done)
        self._unity_installing = False
        self._resume_launch_after_unity = False

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(350)
        self._save_timer.timeout.connect(self._save_now)

        self._log_flush_timer = QTimer(self)
        self._log_flush_timer.setSingleShot(True)
        self._log_flush_timer.setInterval(70)
        self._log_flush_timer.timeout.connect(self._flush_log)

        # 每秒检查真正的游戏进程（Sinmai.exe / Sinmai.x86_64 / amdaemon.exe），
        # 不把只有 Proton/Wine 包装进程存活误判成“游戏已运行”。
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(1000)
        self._status_timer.timeout.connect(self._poll_game_status)
        self._status_timer.start()

        self._build_ui()
        self._connect_shortcuts()
        self._sync_fields()
        self._set_card_page(0)
        self._refresh()
        self._save_now()

    # ------------------------------------------------------------------ UI 构建
    def _build_ui(self) -> None:
        self.setWindowTitle(tr(APP_NAME))
        icon_path = RESOURCE_DIR / "app-icon.svg"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setMinimumSize(980, 660)
        self.resize(1180, 740)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        shell.addWidget(self._build_sidebar(), 0)

        main = QWidget()
        main.setObjectName("mainPane")
        outer = QVBoxLayout(main)
        outer.setContentsMargins(28, 24, 28, 26)
        outer.setSpacing(16)
        shell.addWidget(main, 1)

        outer.addWidget(self._build_header())
        outer.addWidget(self._build_hero())

        content = QHBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(16)
        content.addWidget(self._build_config_card(), 1)
        content.addWidget(self._build_checks_card(), 0)
        outer.addLayout(content, 1)

        self._setup_tab_order()
        self._refresh_sidebar_icons()

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(228)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 22, 14, 18)
        layout.setSpacing(6)

        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(10)
        icon = TrLabel()
        icon.setPixmap(QIcon(str(RESOURCE_DIR / "app-icon.svg")).pixmap(34, 34))
        icon.setFixedSize(34, 34)
        brand.addWidget(icon)
        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(0)
        title = TrLabel("舞萌启动器")
        title.setObjectName("brandTitle")
        subtitle = TrLabel("maimai DX")
        subtitle.setObjectName("brandSubtitle")
        copy.addWidget(title)
        copy.addWidget(subtitle)
        brand.addLayout(copy)
        brand.addStretch(1)
        layout.addLayout(brand)
        layout.addSpacing(22)

        section = TrLabel("启动方式")
        section.setObjectName("sidebarSection")
        section.setContentsMargins(8, 0, 0, 4)
        layout.addWidget(section)

        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        names = ["Proton", "Wine", "Linux 原生"]
        icon_names = ["proton", "wine", "native"]
        for index, name in enumerate(names):
            button = TrButton(f"  {name}")
            button.setObjectName("sideButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(f"{name} 启动方式  ·  Ctrl+{index + 1}")
            button.setAccessibleName(f"{name} 启动方式")
            self.mode_group.addButton(button, index)
            layout.addWidget(button)
            self._sidebar_buttons.append(button)
            self._side_icons.append((button, icon_names[index], name))
        self.mode_group.idClicked.connect(self._on_mode_clicked)

        layout.addSpacing(14)
        section2 = TrLabel("配置文件")
        section2.setObjectName("sidebarSection")
        section2.setContentsMargins(8, 0, 0, 4)
        layout.addWidget(section2)
        self.config_tab = TrButton("  启动配置")
        self.config_tab.setObjectName("sideButton")
        self.config_tab.setCheckable(True)
        self.config_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.config_tab.setToolTip("编辑启动配置  ·  Alt+1")
        self.config_tab.setAccessibleName("启动配置")
        self.log_tab = TrButton("  运行日志")
        self.log_tab.setObjectName("sideButton")
        self.log_tab.setCheckable(True)
        self.log_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.log_tab.setToolTip("查看实时运行日志  ·  Alt+2")
        self.log_tab.setAccessibleName("运行日志")
        self.net_tab = TrButton("  网络与卡号")
        self.net_tab.setObjectName("sideButton")
        self.net_tab.setCheckable(True)
        self.net_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.net_tab.setToolTip("连接服务器与填写 Aime 卡号  ·  Alt+3")
        self.net_tab.setAccessibleName("网络与卡号")
        tab_group = QButtonGroup(self)
        tab_group.setExclusive(True)
        tab_group.addButton(self.config_tab, 0)
        tab_group.addButton(self.log_tab, 1)
        tab_group.addButton(self.net_tab, 2)
        tab_group.idClicked.connect(self._set_card_page)
        layout.addWidget(self.config_tab)
        layout.addWidget(self.log_tab)
        layout.addWidget(self.net_tab)

        layout.addStretch(1)
        language_label = TrLabel("语言")
        language_label.setObjectName("sidebarSection")
        language_label.setContentsMargins(8, 0, 0, 4)
        layout.addWidget(language_label)
        self.language_combo = TrComboBox()
        self.language_combo.setObjectName("languageSelector")
        self.language_combo.setMinimumHeight(32)
        for code in LANGUAGES:
            self.language_combo.addItem(LANGUAGE_NAMES[code], code)
        index = self.language_combo.findData(self.config.language)
        self.language_combo.setCurrentIndex(max(index, 0))
        self.language_combo.currentIndexChanged.connect(self._on_language_changed)
        layout.addWidget(self.language_combo)
        self.project_button = TrButton("项目主页")
        self.project_button.setObjectName("sideButton")
        self.project_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.project_button.setToolTip(PROJECT_URL)
        self.project_button.clicked.connect(self._open_project_page)
        layout.addWidget(self.project_button)
        return sidebar

    def _refresh_sidebar_icons(self) -> None:
        for button, name, _ in self._side_icons:
            suffix = "-on" if button.isChecked() else ("-dark" if is_dark() else "")
            path = RESOURCE_DIR / f"sidebar-{name}{suffix}.svg"
            if path.is_file():
                button.setIcon(QIcon(str(path)))
                button.setIconSize(button.iconSize().expandedTo(QSize(18, 18)))

    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setObjectName("header")
        row = QHBoxLayout(header)
        row.setContentsMargins(2, 0, 2, 4)
        row.setSpacing(10)

        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(1)
        title = TrLabel("舞萌启动器")
        title.setObjectName("headerTitle")
        title.setFont(display_font(24, QFont.Weight.Bold))
        subtitle = TrLabel("选择一种启动方式，点击启动即可进入游戏")
        subtitle.setObjectName("headerSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        row.addLayout(titles)
        row.addStretch(1)

        self.saved_label = TrLabel("更改会自动保存")
        self.saved_label.setObjectName("brandSubtitle")
        self.saved_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        row.addWidget(self.saved_label)
        return header

    def _build_hero(self) -> QWidget:
        hero = QFrame()
        hero.setObjectName("hero")
        hero.setFixedHeight(192)
        layout = QVBoxLayout(hero)
        layout.setContentsMargins(24, 18, 24, 16)
        layout.setSpacing(2)
        add_shadow(hero)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.hero_eyebrow = TrLabel("")
        self.hero_eyebrow.setObjectName("heroEyebrow")
        top.addWidget(self.hero_eyebrow)
        top.addStretch(1)
        self.hero_pill = TrLabel("已就绪")
        self.hero_pill.setObjectName("heroPill")
        self.hero_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(self.hero_pill)
        layout.addLayout(top)

        self.hero_title = TrLabel("舞萌 DX")
        self.hero_title.setObjectName("heroTitle")
        self.hero_title.setFont(display_font(30, QFont.Weight.Bold))
        layout.addWidget(self.hero_title)

        self.hero_path = ElidedLabel("")
        self.hero_path.setObjectName("heroPath")
        self.hero_path.setFont(ui_font(12))
        layout.addWidget(self.hero_path)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 8, 0, 0)
        bottom.setSpacing(10)
        self.launch_button = TrButton("启动游戏")
        self.launch_button.setObjectName("launchButton")
        self.launch_button.setMinimumWidth(148)
        self.launch_button.setFixedHeight(44)
        self.launch_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launch_button.setToolTip("启动游戏  ·  Ctrl+Enter")
        self.launch_button.clicked.connect(self._launch)
        bottom.addWidget(self.launch_button)

        self.stop_button = TrButton("停止游戏")
        self.stop_button.setObjectName("stopButton")
        self.stop_button.setMinimumWidth(100)
        self.stop_button.setFixedHeight(44)
        self.stop_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_button.setToolTip("停止本次启动的游戏  ·  Esc")
        self.stop_button.clicked.connect(self._stop)
        bottom.addWidget(self.stop_button)

        bottom.addStretch(1)
        hint_col = QVBoxLayout()
        hint_col.setContentsMargins(0, 0, 0, 0)
        hint_col.setSpacing(1)
        self.hero_hint = TrLabel("")
        self.hero_hint.setObjectName("heroHint")
        self.hero_hint.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.shortcut_hint = TrLabel("Ctrl+Enter 启动   ·   Esc 停止   ·   Ctrl 1/2/3 切换")
        self.shortcut_hint.setObjectName("shortcutHint")
        self.shortcut_hint.setAlignment(Qt.AlignmentFlag.AlignRight)
        hint_col.addWidget(self.hero_hint)
        hint_col.addWidget(self.shortcut_hint)
        bottom.addLayout(hint_col)
        layout.addLayout(bottom)

        self.hero_notice = ElidedLabel(" ")
        self.hero_notice.setObjectName("heroNotice")
        self.hero_notice.setFixedHeight(17)
        self.hero_notice.setProperty("level", "error")
        layout.addWidget(self.hero_notice)
        return hero

    def _build_checks_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(398)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        add_shadow(card)

        header = QHBoxLayout()
        title = TrLabel("启动前检查")
        title.setObjectName("cardTitle")
        header.addWidget(title)
        header.addStretch(1)
        self.summary_badge = TrLabel("检查中")
        self.summary_badge.setObjectName("summaryBadge")
        self.summary_badge.setProperty("level", "ok")
        header.addWidget(self.summary_badge)
        layout.addLayout(header)

        self.checks_host = QWidget()
        self.checks_layout = QVBoxLayout(self.checks_host)
        self.checks_layout.setContentsMargins(0, 0, 6, 0)
        self.checks_layout.setSpacing(0)

        self.checks_scroll = QScrollArea()
        self.checks_scroll.setObjectName("checksScroll")
        self.checks_scroll.setWidgetResizable(True)
        self.checks_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.checks_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.checks_scroll.setWidget(self.checks_host)
        self.checks_scroll.setMinimumHeight(0)
        layout.addWidget(self.checks_scroll)
        layout.addStretch(1)

        callout = QFrame()
        callout.setObjectName("callout")
        call_layout = QVBoxLayout(callout)
        call_layout.setContentsMargins(12, 9, 12, 10)
        call_layout.setSpacing(3)
        call_title = TrLabel("启动方式说明")
        call_title.setObjectName("calloutTitle")
        call_layout.addWidget(call_title)
        self.callout_text = TrLabel("")
        self.callout_text.setObjectName("calloutText")
        self.callout_text.setWordWrap(True)
        self.callout_text.setMinimumHeight(34)
        call_layout.addWidget(self.callout_text)
        layout.addWidget(callout)
        return card

    def _build_config_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        add_shadow(card)

        header = QHBoxLayout()
        self.card_title = TrLabel("启动配置")
        self.card_title.setObjectName("cardTitle")
        header.addWidget(self.card_title)
        header.addStretch(1)
        layout.addLayout(header)

        self.card_stack = QStackedWidget()
        layout.addWidget(self.card_stack, 1)
        self.card_stack.addWidget(self._build_config_page())
        self.card_stack.addWidget(self._build_log_page())
        self.card_stack.addWidget(self._build_network_page())
        return card

    def _build_config_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.mode_pages = QStackedWidget()
        self.mode_pages.addWidget(self._build_proton_form())
        self.mode_pages.addWidget(self._build_wine_form())
        self.mode_pages.addWidget(self._build_native_form())
        layout.addWidget(self.mode_pages, 1)

        bottom = QVBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(6)
        hint_row = QHBoxLayout()
        hint_row.setContentsMargins(0, 0, 0, 0)
        self.save_hint = TrLabel("更改会自动保存")
        self.save_hint.setObjectName("fieldHint")
        hint_row.addWidget(self.save_hint)
        hint_row.addStretch(1)
        bottom.addLayout(hint_row)
        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(8)
        action_row.addStretch(1)
        self.quick_card_button = TrButton("快捷填卡号")
        self.quick_card_button.setObjectName("ghostButton")
        self.quick_card_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_card_button.setToolTip("打开网络与卡号页面并聚焦卡号输入框  ·  Alt+3")
        self.quick_card_button.clicked.connect(self._quick_card)
        action_row.addWidget(self.quick_card_button)
        self.detect_button = TrButton("自动检测")
        self.detect_button.setObjectName("ghostButton")
        self.detect_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.detect_button.setToolTip("重新扫描本机 Steam、Proton 与游戏目录并填入首选路径")
        self.detect_button.clicked.connect(self._auto_detect)
        action_row.addWidget(self.detect_button)
        open_config_button = TrButton("打开配置目录")
        open_config_button.setObjectName("ghostButton")
        open_config_button.setCursor(Qt.CursorShape.PointingHandCursor)
        open_config_button.clicked.connect(self._open_config_dir)
        action_row.addWidget(open_config_button)
        bottom.addLayout(action_row)
        layout.addLayout(bottom)
        return page

    @staticmethod
    def _new_form_page() -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setObjectName("checksScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(9)
        scroll.setWidget(body)
        outer.addWidget(scroll)
        return page, layout

    def _add_field(
        self,
        layout: QVBoxLayout,
        attr: str,
        label: str,
        placeholder: str,
        browse: Callable[[], None],
        tooltip: str = "",
        browse_label: str = "浏览",
        browse_tooltip: str = "",
    ) -> QLineEdit:
        row = FieldRow(
            label=label,
            placeholder=placeholder,
            on_browse=browse,
            on_changed=lambda text, a=attr: self._on_field_changed(a, text),
            tooltip=tooltip,
            browse_label=browse_label,
            browse_tooltip=browse_tooltip,
        )
        layout.addWidget(row)
        self._inputs.setdefault(attr, []).append(row.edit)
        self._browse_buttons.append(row.browse)
        return row.edit

    def _build_proton_form(self) -> QWidget:
        page, layout = self._new_form_page()
        self._add_field(
            layout, "game_root", "游戏目录",
            "/path/to/SDEZ_1.66",
            lambda: self._choose_dir("game_root", "选择 Windows 版游戏目录"),
            "包含 Package/Sinmai.exe 的目录；缺少 start.bat 时自动写入内置版本",
        )
        self._add_field(
            layout, "steam_dir", "Steam 目录",
            "~/.local/share/Steam",
            lambda: self._choose_dir("steam_dir", "选择 Steam 目录"),
            "设置 STEAM_COMPAT_CLIENT_INSTALL_PATH",
        )
        self._add_field(
            layout, "proton_path", "Proton 脚本",
            "…/Proton - Experimental/proton",
            lambda: self._choose_file("proton_path", "选择 Proton 脚本", "proton"),
            "Proton 发行版目录下的可执行 proton 脚本",
        )
        self._add_field(
            layout, "compat_data", "Compat 前缀",
            "…/steamapps/compatdata/991166",
            lambda: self._choose_dir("compat_data", "选择 Proton compatdata 目录"),
            "该目录下应包含 pfx（Wine 前缀）",
        )
        options = QHBoxLayout()
        options.setContentsMargins(130, 0, 0, 0)
        self.proton_y_check = TrCheckBox("启动前自动修复 Y: 盘映射")
        self.proton_y_check.setToolTip("把 pfx/dosdevices/y: 指向游戏目录下的 Package")
        self._checkboxes.append(self.proton_y_check)
        self.proton_y_check.toggled.connect(
            lambda checked: self._toggle_bool("auto_repair_y_drive", checked)
        )
        options.addWidget(self.proton_y_check)
        options.addStretch(1)
        layout.addLayout(options)

        self.proton_version_label = TrLabel("")
        self.proton_version_label.setObjectName("fieldHint")
        self.proton_version_label.setWordWrap(True)
        layout.addWidget(self.proton_version_label)

        proton_note = QFrame()
        proton_note.setObjectName("callout")
        note_layout = QVBoxLayout(proton_note)
        note_layout.setContentsMargins(12, 8, 12, 9)
        note_layout.setSpacing(3)
        note_title = TrLabel("Proton 说明")
        note_title.setObjectName("calloutTitle")
        note_layout.addWidget(note_title)
        note_text = TrLabel(
            "支持 Proton Experimental（推荐）、其它 Proton 与 GE-Proton，并自动读取版本。\n"
            "自动设置 Steam Compat 路径、AppID 与兼容前缀。\n"
            "启动前自动修复 Y: 盘映射。\n"
            "自动切换 Windows 着色器与 Linux 适配库，避免切换模式后粉屏或插件缺失。\n"
            "游戏目录缺少 start.bat 时自动写入内置版本。"
        )
        note_text.setObjectName("calloutText")
        note_text.setWordWrap(True)
        note_layout.addWidget(note_text)
        layout.addWidget(proton_note)

        proton_download = QHBoxLayout()
        proton_download.setContentsMargins(130, 0, 0, 0)
        proton_download.setSpacing(8)
        install_text = TrLabel(
            f"需要 Proton 时，请在 Steam 安装 {PROTON_RECOMMENDED_NAME}"
            f"（AppID {PROTON_RECOMMENDED_APPID}，已验证 {PROTON_RECOMMENDED_VERSION}）"
        )
        install_text.setObjectName("fieldHint")
        install_text.setWordWrap(True)
        proton_download.addWidget(install_text, 1)
        self.proton_store_button = TrButton("打开 Steam 页面")
        self.proton_store_button.setObjectName("ghostButton")
        self.proton_store_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.proton_store_button.setToolTip(PROTON_RECOMMENDED_STORE_URL)
        self.proton_store_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(PROTON_RECOMMENDED_STORE_URL))
        )
        proton_download.addWidget(self.proton_store_button)
        layout.addLayout(proton_download)

        hint = TrLabel("启动环境会设置 Steam Compat 路径、WINEDLLOVERRIDES 与 OPENSSL_ia32cap。")
        hint.setObjectName("fieldHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_wine_form(self) -> QWidget:
        page, layout = self._new_form_page()
        self._add_field(
            layout, "game_root", "游戏目录",
            "/path/to/SDEZ_1.66",
            lambda: self._choose_dir("game_root", "选择 Windows 版游戏目录"),
            "包含 Package/Sinmai.exe 的目录；缺少 start.bat 时自动写入内置版本",
        )
        self._add_field(
            layout, "wine_bin", "Wine 可执行文件",
            "/usr/bin/wine64",
            lambda: self._choose_file("wine_bin", "选择 Wine 可执行文件", "wine64 wine"),
            "独立的 wine64 或 wine 可执行文件",
        )
        self._add_field(
            layout, "wine_prefix", "Wine 前缀",
            "~/.wine",
            lambda: self._choose_dir("wine_prefix", "选择 Wine 前缀目录"),
            "包含 drive_c 与 dosdevices 的 WINEPREFIX 目录",
        )
        options = QHBoxLayout()
        options.setContentsMargins(130, 0, 0, 0)
        self.wine_y_check = TrCheckBox("启动前自动修复 Y: 盘映射")
        self.wine_y_check.setToolTip("把前缀 dosdevices/y: 指向游戏目录下的 Package")
        self._checkboxes.append(self.wine_y_check)
        self.wine_y_check.toggled.connect(
            lambda checked: self._toggle_bool("auto_repair_y_drive", checked)
        )
        options.addWidget(self.wine_y_check)
        options.addStretch(1)
        layout.addLayout(options)

        hint = TrLabel("Wine 模式不经过 Steam；通过 WINEPREFIX 与 WINEDLLOVERRIDES 运行 start.bat；缺少时自动写入内置版本。")
        hint.setObjectName("fieldHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_native_form(self) -> QWidget:
        page, layout = self._new_form_page()
        self._add_field(
            layout, "native_root", "原生游戏目录",
            "/path/to/SDEZ_1.66/Package",
            lambda: self._choose_dir("native_root", "选择 Linux 原生游戏目录"),
            "包含 Sinmai.x86_64 与 Sinmai_Data 的目录",
        )
        self._add_field(
            layout, "native_extra_args", "额外启动参数",
            "--music 8 --difficulty 3（可选）",
            lambda: self._clear_field("native_extra_args"),
            "按 shlex 规则分隔，附加到 run_game.sh 或 Sinmai.x86_64 后面",
            browse_label="清空",
            browse_tooltip="清空额外启动参数",
        )
        options = QHBoxLayout()
        options.setContentsMargins(130, 0, 0, 0)
        self.native_script_check = TrCheckBox("优先使用游戏目录内的 run_game.sh")
        self.native_script_check.setToolTip("脚本不存在时自动写入启动器内置版本；关闭时直接启动 Sinmai.x86_64")
        self._checkboxes.append(self.native_script_check)
        self.native_script_check.toggled.connect(
            lambda checked: self._toggle_bool("native_use_script", checked)
        )
        options.addWidget(self.native_script_check)
        options.addStretch(1)
        layout.addLayout(options)

        callout = QFrame()
        callout.setObjectName("callout")
        call_layout = QVBoxLayout(callout)
        call_layout.setContentsMargins(12, 8, 12, 9)
        call_layout.setSpacing(3)
        title = TrLabel("直接启动时的环境")
        title.setObjectName("calloutTitle")
        call_layout.addWidget(title)
        text = TrLabel("MONO_PATH 覆盖 Sinmai_Data/Managed、MelonLoader 与 Mods；LD_LIBRARY_PATH 覆盖 Mono、MonoBleedingEdge 与 Plugins；存在 libv4l2_filter.so 时加入 LD_PRELOAD。")
        text.setObjectName("calloutText")
        text.setWordWrap(True)
        call_layout.addWidget(text)
        layout.addWidget(callout)

        self.native_unity_label = TrLabel("")
        self.native_unity_label.setObjectName("fieldHint")
        self.native_unity_label.setWordWrap(True)
        layout.addWidget(self.native_unity_label)

        unity_links = QHBoxLayout()
        unity_links.setContentsMargins(0, 0, 0, 0)
        unity_links.setSpacing(8)
        self.unity_download_button = TrButton("下载 Unity Linux Support")
        self.unity_download_button.setObjectName("ghostButton")
        self.unity_download_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.unity_download_button.setToolTip(UNITY_LINUX_SUPPORT_URL)
        self.unity_download_button.clicked.connect(self._open_unity_download)
        unity_links.addWidget(self.unity_download_button)
        self.unity_learn_button = TrButton("查看安装文档")
        self.unity_learn_button.setObjectName("ghostButton")
        self.unity_learn_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.unity_learn_button.setToolTip(UNITY_LINUX_SUPPORT_URL)
        self.unity_learn_button.clicked.connect(self._open_unity_guide)
        unity_links.addWidget(self.unity_learn_button)
        unity_links.addStretch(1)
        layout.addLayout(unity_links)
        layout.addStretch(1)
        return page

    def _build_log_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.log_status = ElidedLabel("尚无运行记录")
        self.log_status.setObjectName("fieldHint")
        self.log_status.setFont(ui_font(12))
        top.addWidget(self.log_status, 1)
        open_dir = TrButton("打开日志目录")
        open_dir.setObjectName("miniButton")
        open_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        open_dir.clicked.connect(self._open_log_dir)
        top.addWidget(open_dir)
        clear_view = TrButton("清空显示")
        clear_view.setObjectName("miniButton")
        clear_view.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_view.clicked.connect(self._clear_log_view)
        top.addWidget(clear_view)
        layout.addLayout(top)

        self.log_view = TrPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.log_view.setPlaceholderText("启动游戏后，这里会实时显示输出；完整日志同时写入日志目录。")
        self.log_view.setFont(mono_font(12))
        self.log_view.document().setMaximumBlockCount(4000)
        layout.addWidget(self.log_view, 1)
        return page

    # ------------------------------------------------------------------ 网络与卡号
    def _build_network_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        scroll = QScrollArea()
        scroll.setObjectName("checksScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        form = QVBoxLayout(body)
        form.setContentsMargins(0, 0, 6, 0)
        form.setSpacing(7)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

        intro = TrLabel("写入当前游戏目录的 net_config.ini、DEVICE/aime.txt 与 segatools.ini；重启游戏后生效。")
        intro.setObjectName("fieldHint")
        intro.setWordWrap(True)
        form.addWidget(intro)

        # 卡号区置顶：这是最高频的操作。
        card_title = TrLabel("Aime 卡号")
        card_title.setObjectName("cardTitle")
        form.addWidget(card_title)
        self.card_edit = TrLineEdit()
        self.card_edit.setObjectName("fieldInput")
        self.card_edit.setPlaceholderText("20 位十六进制卡号，例如 5017 6951 7167 5531 5367")
        self.card_edit.setFont(mono_font(13))
        self.card_edit.setToolTip("Aime 卡号 · 20 位十六进制（10 字节）")
        self.card_edit.textEdited.connect(self._on_card_edited)
        self._net_controls.append(self.card_edit)
        form.addWidget(self.card_edit)

        self.card_state = TrLabel("等待读取")
        self.card_state.setObjectName("fieldHint")
        self.card_state.setWordWrap(True)
        self.card_state.setProperty("level", "info")
        form.addWidget(self.card_state)

        card_actions = QHBoxLayout()
        card_actions.setSpacing(8)
        self.card_copy_button = TrButton("从当前文件读取")
        self.card_copy_button.setObjectName("ghostButton")
        self.card_copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.card_copy_button.setToolTip("重新读取当前游戏目录的 aime.txt")
        self.card_copy_button.clicked.connect(self._reload_network)
        card_actions.addWidget(self.card_copy_button)
        self.card_paste_button = TrButton("从剪贴板粘贴")
        self.card_paste_button.setObjectName("ghostButton")
        self.card_paste_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.card_paste_button.setToolTip("读取剪贴板中的卡号并填入")
        self.card_paste_button.clicked.connect(self._paste_card)
        card_actions.addWidget(self.card_paste_button)
        self.card_save_button = TrButton("保存卡号")
        self.card_save_button.setObjectName("ghostButton")
        self.card_save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.card_save_button.clicked.connect(self._save_card_clicked)
        card_actions.addWidget(self.card_save_button)
        card_actions.addStretch(1)
        form.addLayout(card_actions)

        divider = QFrame()
        divider.setObjectName("netDivider")
        divider.setFixedHeight(1)
        form.addWidget(divider)

        server_title = TrLabel("服务器")
        server_title.setObjectName("cardTitle")
        form.addWidget(server_title)

        self.net_server_edit = self._net_line(
            "服务器地址", "例如 play.mumur.net 或 at.sys-allnet.cn"
        )
        self.net_server_edit.setPlaceholderText("play.mumur.net / at.sys-allnet.cn / IP:端口")
        self.net_server_edit.textEdited.connect(self._sync_preset_to_server)
        form.addLayout(self._net_row("服务器地址", self.net_server_edit))

        self.net_preset = TrComboBox()
        self.net_preset.setObjectName("fieldInput")
        self.net_preset.setMinimumHeight(32)
        self.net_preset.addItem("选择常用服务器…", "")
        self.net_preset.addItem("Mumur · play.mumur.net", "play.mumur.net")
        self.net_preset.addItem("国服 Lite · at.sys-allnet.cn", "at.sys-allnet.cn")
        self.net_preset.addItem("自定义…", "__custom__")
        self.net_preset.currentIndexChanged.connect(self._on_net_preset)
        form.addLayout(self._net_row("预设", self.net_preset))

        self.net_protocol = TrComboBox()
        self.net_protocol.setObjectName("fieldInput")
        self.net_protocol.setMinimumHeight(32)
        for label, value in [("自动", "auto"), ("Lite（国服）", "lite"), ("PowerOn", "poweron")]:
            self.net_protocol.addItem(label, value)
        self.net_protocol.currentIndexChanged.connect(self._on_network_changed)
        form.addLayout(self._net_row("协议", self.net_protocol))

        self.net_keychip = self._net_line("keychip", "ID= 中的机台号")
        form.addLayout(self._net_row("keychip", self.net_keychip))
        self.net_board = self._net_line("board", "board_id / serialNo")
        form.addLayout(self._net_row("board_id", self.net_board))
        self.net_game_id = self._net_line("game_id", "SDEZ 或 SDGB")
        self.net_title = self._net_line("title_ver", "例如 1.66")
        id_row = QHBoxLayout()
        id_row.setSpacing(6)
        id_row.addWidget(self._net_inline_label("game_id"))
        id_row.addWidget(self.net_game_id)
        id_row.addSpacing(8)
        id_row.addWidget(self._net_inline_label("title_ver"))
        id_row.addWidget(self.net_title)
        form.addLayout(id_row)

        self.net_aimedb = self._net_line("AimeDB", "AimeDB 主机名")
        self.net_aimedb_port = self._net_line("端口", str(DEFAULT_AIMEDB_PORT))
        self.net_aimedb_port.setMaximumWidth(90)
        aimedb_row = QHBoxLayout()
        aimedb_row.setSpacing(6)
        aimedb_row.addWidget(self._net_inline_label("AimeDB"))
        aimedb_row.addWidget(self.net_aimedb, 1)
        aimedb_row.addWidget(self._net_inline_label("端口", 44))
        aimedb_row.addWidget(self.net_aimedb_port)
        form.addLayout(aimedb_row)
        form.addStretch(1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.net_status = ElidedLabel("")
        self.net_status.setObjectName("fieldHint")
        self.net_status.setFont(ui_font(12))
        footer.addWidget(self.net_status, 1)
        self.net_test_button = TrButton("测试服务器")
        self.net_test_button.setObjectName("ghostButton")
        self.net_test_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.net_test_button.setToolTip("测试服务器 TCP 连通性；不代替游戏内 ALL.Net 认证")
        self.net_test_button.clicked.connect(self._test_server)
        footer.addWidget(self.net_test_button)
        self.net_save_button = TrButton("保存网络设置")
        self.net_save_button.setObjectName("ghostButton")
        self.net_save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.net_save_button.clicked.connect(self._save_network_clicked)
        footer.addWidget(self.net_save_button)
        layout.addLayout(footer)
        return page

    def _net_row(self, label: str, widget: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self._net_inline_label(label))
        row.addWidget(widget, 1)
        return row

    def _net_inline_label(self, text: str, width: int = 96) -> QLabel:
        label = TrLabel(text)
        label.setObjectName("fieldLabel")
        label.setFixedWidth(width)
        label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return label

    def _net_line(self, name: str, placeholder: str) -> QLineEdit:
        edit = TrLineEdit()
        edit.setObjectName("fieldInput")
        edit.setPlaceholderText(placeholder)
        edit.setClearButtonEnabled(True)
        edit.setToolTip(name)
        edit.setProperty("netField", name)
        edit.textEdited.connect(self._on_network_changed)
        self._net_controls.append(edit)
        return edit

    def _setup_tab_order(self) -> None:
        chain: list[QWidget] = list(self.mode_group.buttons())
        chain.extend([self.launch_button, self.stop_button])
        for index in range(3):
            page = self.mode_pages.widget(index)
            for edit in page.findChildren(QLineEdit):
                chain.append(edit)
                browse = edit.parentWidget().findChild(QPushButton) if edit.parentWidget() else None
                if browse is not None:
                    chain.append(browse)
            chain.extend(page.findChildren(QCheckBox))
        chain.extend([self.config_tab, self.log_tab, self.net_tab])
        for widget in (
            self.card_edit, self.card_copy_button, self.card_paste_button,
            self.card_save_button, self.net_server_edit, self.net_preset, self.net_protocol,
            self.net_keychip, self.net_board, self.net_game_id, self.net_title,
            self.net_aimedb, self.net_aimedb_port, self.net_test_button,
            self.net_save_button,
        ):
            chain.append(widget)
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)

    def _connect_shortcuts(self) -> None:
        self._shortcuts: list[QShortcut] = []

        def add(sequence: str, slot: Callable[[], None]) -> None:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(slot)
            self._shortcuts.append(shortcut)

        add("Ctrl+Return", self._launch)
        add("Ctrl+Enter", self._launch)
        add("Escape", self._stop)
        add("Ctrl+1", lambda: self._select_mode(0))
        add("Ctrl+2", lambda: self._select_mode(1))
        add("Ctrl+3", lambda: self._select_mode(2))
        add("Alt+1", lambda: self._set_card_page(0))
        add("Alt+2", lambda: self._set_card_page(1))
        add("Alt+3", lambda: self._set_card_page(2))

    # ------------------------------------------------------------------ 配置与字段
    def _sync_fields(self) -> None:
        for attr, edits in self._inputs.items():
            value = str(getattr(self.config, attr))
            for edit in edits:
                if edit.text() != value:
                    edit.setText(value)
        for widget, value in (
            (self.proton_y_check, self.config.auto_repair_y_drive),
            (self.wine_y_check, self.config.auto_repair_y_drive),
            (self.native_script_check, self.config.native_use_script),
        ):
            widget.blockSignals(True)
            widget.setChecked(value)
            widget.blockSignals(False)

        for button in self.mode_group.buttons():
            index = self.mode_group.id(button)
            mode, engine = MODE_ORDER[index]
            button.setChecked(self.config.mode == mode and self.config.engine == engine)
        self.mode_pages.setCurrentIndex(self._mode_index())
        self._refresh_sidebar_icons()

    def _mode_index(self) -> int:
        wanted = (self.config.mode, self.config.engine)
        for index, item in enumerate(MODE_ORDER):
            if item == wanted:
                return index
        return 0

    def _on_field_changed(self, attr: str, text: str) -> None:
        if getattr(self.config, attr) == text:
            return
        setattr(self.config, attr, text)
        self._notice_override = None
        self._schedule_save()
        self._refresh()

    def _toggle_bool(self, attr: str, checked: bool) -> None:
        if getattr(self.config, attr) == checked:
            return
        setattr(self.config, attr, checked)
        if attr == "auto_repair_y_drive":
            self._sync_fields()
        self._notice_override = None
        self._schedule_save()
        self._refresh()

    def _schedule_save(self) -> None:
        self._save_timer.start()
        self.save_hint.setText("保存中…")

    def _save_now(self) -> None:
        self._save_timer.stop()
        try:
            save_config(self.config, self.config_path)
        except OSError as exc:
            self.save_hint.setText("保存失败")
            self.save_hint.setToolTip(str(exc))
            self._notice_override = (f"无法写入配置：{exc}", "error")
            return
        stamp = datetime.now().strftime("%H:%M")
        self.save_hint.setText(f"已自动保存 · {stamp}")
        self.save_hint.setToolTip(str(self.config_path))
        self.saved_label.setText(f"已自动保存 · {stamp}")
        self.saved_label.setToolTip(str(self.config_path))

    def _clear_field(self, attr: str) -> None:
        self._set_field(attr, "")

    def _set_field(self, attr: str, value: str) -> None:
        setattr(self.config, attr, value)
        self._sync_fields()
        self._notice_override = None
        self._save_now()
        self._refresh()

    def _choose_dir(self, attr: str, title: str) -> None:
        current = expand(str(getattr(self.config, attr)))
        start = current if current and Path(current).is_dir() else str(Path.home())
        selected = QFileDialog.getExistingDirectory(self, tr(title), start)
        if selected:
            self._set_field(attr, selected)

    def _choose_file(self, attr: str, title: str, names: str) -> None:
        current = expand(str(getattr(self.config, attr)))
        start = current if current and Path(current).parent.is_dir() else str(Path.home())
        label = "可执行文件"
        if names == "proton":
            label = "Proton 脚本"
        elif names == "wine64 wine":
            label = "Wine 可执行文件"
        filters = [f"{tr(label)} ({names})", tr("所有文件 (*)")]
        selected, _ = QFileDialog.getOpenFileName(self, tr(title), start, ";;".join(filters))
        if selected:
            self._set_field(attr, selected)

    def _auto_detect(self) -> None:
        self.config = autodetect(self.config, overwrite=True)
        self._sync_fields()
        self._notice_override = None
        self._save_now()
        self._refresh()

    def _open_config_dir(self) -> None:
        path = self.config_path.parent
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _quick_card(self) -> None:
        self._set_card_page(2)
        self.card_edit.setFocus()
        self.card_edit.selectAll()

    def _open_project_page(self) -> None:
        QDesktopServices.openUrl(QUrl(PROJECT_URL))

    def _on_language_changed(self, index: int) -> None:
        code = self.language_combo.itemData(index)
        if not code or code == self.config.language:
            return
        self.config.language = code
        set_ui_language(code)
        self._save_now()
        self._retranslate_ui()

    def _retranslate_ui(self) -> None:
        self.setWindowTitle(tr(APP_NAME))
        retranslate_widget_tree(self)
        self._refresh_requirement_hints()
        self._render_checks(self.current_checks)
        self._render_hero(self.current_checks)
        self._update_log_status()

    def _select_mode(self, index: int) -> None:
        self._on_mode_clicked(index)

    def _open_unity_download(self) -> None:
        """自动下载并部署 Unity 运行库；失败时回退到打开官网页面。"""

        if self._unity_installing:
            self._notice_override = ("正在下载 Unity 运行库，请稍候…", "run")
            self._refresh()
            return
        if self.config.mode == "native":
            root_value = expand(self.config.native_root)
        elif self.config.game_root:
            root_value = str(Path(expand(self.config.game_root)) / "Package")
        else:
            root_value = ""
        if not root_value:
            QDesktopServices.openUrl(QUrl(UNITY_LINUX_SUPPORT_URL))
            return
        root = Path(root_value)
        if not root.is_dir():
            self._notice_override = (f"原生游戏目录不存在：{root}", "error")
            self._refresh()
            return

        self._unity_installing = True
        self._notice_override = ("正在准备下载 Unity 运行库…", "run")
        self._refresh()
        game_dir = str(root)

        def worker() -> None:
            try:
                from .unity_runtime import install_unity_runtime

                install_unity_runtime(game_dir, stage=lambda text: self._unity_bridge.stage.emit(text))
            except Exception as exc:
                self._unity_bridge.done.emit(False, str(exc))
            else:
                self._unity_bridge.done.emit(True, "")

        threading.Thread(target=worker, name="maimai-unity-runtime", daemon=True).start()

    def _on_unity_runtime_stage(self, message: str) -> None:
        self._notice_override = (message, "run")
        self._refresh()

    def _on_unity_runtime_done(self, ok: bool, message: str) -> None:
        self._unity_installing = False
        if not ok:
            self._resume_launch_after_unity = False
            self._notice_override = (f"部署 Unity 运行库失败：{message}", "error")
            self._append_log_line(f"[启动器] 部署 Unity 运行库失败：{message}")
            self._flush_log()
            self._refresh()
            return
        self._append_log_line("[启动器] Unity 运行库已部署")
        self._flush_log()
        self._notice_override = ("Unity 运行库已就绪", "ok")
        self._refresh()
        if self._resume_launch_after_unity:
            self._resume_launch_after_unity = False
            self._launch()

    def _open_unity_guide(self) -> None:
        core = find_native_assets_root()
        target = str(core) if core is not None else UNITY_LINUX_SUPPORT_URL
        QDesktopServices.openUrl(QUrl.fromLocalFile(target) if core is not None else QUrl(target))

    def _refresh_requirement_hints(self) -> None:
        info = inspect_proton(self.config.proton_path)
        if info.found:
            state = "受支持（推荐系列）" if info.recommended else "可尝试，但未列为推荐版本"
            self.proton_version_label.setText(
                f"检测到：{info.version or '版本未知'} · {state}。"
                f"推荐 {PROTON_RECOMMENDED_NAME}（AppID {PROTON_RECOMMENDED_APPID}，"
                f"已验证 {PROTON_RECOMMENDED_VERSION}）。"
            )
            set_prop(self.proton_version_label, "level", "ok" if info.recommended else "warn")
        else:
            self.proton_version_label.setText(
                f"未检测到 Proton。推荐 {PROTON_RECOMMENDED_NAME}"
                f"（AppID {PROTON_RECOMMENDED_APPID}，已验证 {PROTON_RECOMMENDED_VERSION}）。"
            )
            set_prop(self.proton_version_label, "level", "warn")

        if self.config.mode == "native":
            root_value = expand(self.config.native_root)
        elif self.config.game_root:
            root_value = str(Path(expand(self.config.game_root)) / "Package")
        else:
            root_value = ""
        ready = unity_support_present(root_value) if root_value else False
        core = find_native_assets_root()
        if ready:
            self.native_unity_label.setText(
                f"已检测到原生 Unity 运行时（{UNITY_VERSION} Linux Playback Support）。"
            )
            set_prop(self.native_unity_label, "level", "ok")
            self.unity_download_button.setText("重新下载 Unity Linux Support")
        else:
            self.native_unity_label.setText(
                f"缺少原生 Unity：请从 Unity 官方下载 {UNITY_VERSION} Linux Playback Support"
                f"（changeset {UNITY_CHANGESET}，约 264 MB）。"
                "下载后使用核心包安装脚本，它会修补 LinuxPlayer 并部署运行库。"
            )
            set_prop(self.native_unity_label, "level", "warn")
            self.unity_download_button.setText("下载 Unity Linux Support")
        self.unity_download_button.setToolTip(UNITY_LINUX_SUPPORT_URL)
        self.unity_learn_button.setToolTip(UNITY_LINUX_SUPPORT_URL)
        if core is not None:
            self.unity_learn_button.setText("查看核心包位置")
            self.unity_learn_button.setToolTip(str(core))
        else:
            self.unity_learn_button.setText("查看安装文档")
            self.unity_learn_button.setToolTip(CORE_REPO_URL)

    def _on_mode_clicked(self, index: int) -> None:
        if self.mode_group.button(index) is None:
            return
        if self._net_dirty or self._card_dirty:
            if not self._commit_network_drafts():
                self._show_network_page()
                return
        mode, engine = MODE_ORDER[index]
        if (mode, engine) == ("native", "native") and find_native_assets_root() is None:
            if not self._confirm_core_download():
                self._notice_override = ("未切换到原生模式：缺少核心包", "warn")
                self._refresh()
                return
        if (self.config.mode, self.config.engine) != (mode, engine):
            self.config.mode = mode
            self.config.engine = engine
            self._notice_override = None
            self._schedule_save()
        for button_index, button in enumerate(self.mode_group.buttons()):
            button.setChecked(button_index == index)
        self.mode_pages.setCurrentIndex(index)
        self._set_card_page(0)
        self._refresh_sidebar_icons()
        self._refresh()

    # ------------------------------------------------------------------ 渲染与校验
    def _refresh(self) -> None:
        checks = validate(self.config) + network_checks(self.config)
        self.current_checks = checks
        self._refresh_requirement_hints()
        self._render_checks(checks)
        self._render_hero(checks)
        self._mark_invalid_fields(checks)
        self._set_editing_locked(self.runner.is_running or bool(find_game_processes()))

    def _set_editing_locked(self, locked: bool) -> None:
        for button in self.mode_group.buttons():
            button.setEnabled(not locked)
        for edits in self._inputs.values():
            for edit in edits:
                edit.setReadOnly(locked)
        for button in self._browse_buttons:
            button.setEnabled(not locked)
        for checkbox in self._checkboxes:
            checkbox.setEnabled(not locked)
        self.detect_button.setEnabled(not locked)
        for widget in self._net_controls:
            widget.setEnabled(not locked)
        self.net_preset.setEnabled(not locked)
        self.net_protocol.setEnabled(not locked)
        for button in (
            self.card_copy_button, self.card_paste_button, self.card_save_button,
            self.net_test_button, self.net_save_button,
        ):
            button.setEnabled(not locked)

    def _render_checks(self, checks: list[CheckResult]) -> None:
        while self.checks_layout.count():
            item = self.checks_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for check in checks:
            self.checks_layout.addWidget(CheckRow(check))

        errors = sum(1 for c in checks if c.is_error)
        warns = sum(1 for c in checks if c.is_warning)
        if errors:
            level, text = "error", f"{errors} 项待处理"
        elif warns:
            level, text = "warn", f"可启动 · {warns} 项提示"
        else:
            level, text = "ok", "全部就绪"
        self.summary_badge.setText(text)
        set_prop(self.summary_badge, "level", level)

        key = (self.config.mode, self.config.engine)
        self.callout_text.setText(MODE_COPY.get(key, MODE_COPY[("proton", "proton")])["callout"])

    def _render_hero(self, checks: list[CheckResult]) -> None:
        proc_running = self.runner.is_running
        game_processes = find_game_processes()
        running = proc_running or bool(game_processes)
        launching = self._launching and not self._stopping
        key = (self.config.mode, self.config.engine)
        copy = MODE_COPY.get(key, MODE_COPY[("proton", "proton")])
        self.hero_eyebrow.setText(copy["eyebrow"])
        self.hero_hint.setText(copy["hint"])
        if self.config.mode == "native":
            target = expand(self.config.native_root) or "尚未选择原生游戏目录"
        else:
            target = expand(self.config.game_root) or "尚未选择游戏目录"
        self.hero_path.setFullText(target)

        first_error = next((c for c in checks if c.is_error), None)
        first_warning = next((c for c in checks if c.is_warning), None)
        notice_text = " "
        notice_level = "info"

        if self._stopping:
            pill_text, pill_state = "停止中…", "run"
            launch_text, launch_enabled, stop_enabled = "正在停止", False, False
            notice_text, notice_level = "正在请求停止游戏…", "warn"
        elif self._vc_installing:
            pill_text, pill_state = "准备中…", "run"
            launch_text, launch_enabled, stop_enabled = "正在准备运行库", False, False
            notice_text, notice_level = (
                self._notice_override
                if self._notice_override
                else ("正在下载并安装 VC++ 2012 运行库…", "run")
            )
        elif launching:
            pill_text, pill_state = "启动中…", "run"
            launch_text, launch_enabled, stop_enabled = "正在启动", False, True
            notice_text, notice_level = (
                self._notice_override
                if self._notice_override
                else ("正在等待游戏进程出现…", "run")
            )
        elif running:
            pill_text, pill_state = "运行中", "run"
            launch_text, launch_enabled, stop_enabled = "游戏运行中", False, proc_running
            if self._notice_override:
                notice_text, notice_level = self._notice_override
            elif not proc_running:
                notice_text, notice_level = (
                    f"检测到正在运行的游戏进程（PID {', '.join(str(pid) for pid, _ in game_processes[:4])}）",
                    "run",
                )
        elif first_error is not None:
            pill_text, pill_state = "需要处理", "error"
            launch_text, launch_enabled, stop_enabled = "请先完成配置", False, False
            notice_text, notice_level = first_error.detail or first_error.label, "error"
        else:
            pill_text, pill_state = ("可以启动", "warn") if first_warning else ("已就绪", "ok")
            launch_text, launch_enabled, stop_enabled = "启动游戏", True, False
            if self._notice_override:
                notice_text, notice_level = self._notice_override
            elif first_warning is not None:
                notice_text, notice_level = first_warning.detail or first_warning.label, "warn"

        self.hero_pill.setText(pill_text)
        set_prop(self.hero_pill, "state", pill_state)
        self.launch_button.setText(launch_text)
        self.launch_button.setEnabled(launch_enabled)
        self.stop_button.setEnabled(stop_enabled)
        self.hero_notice.setFullText(notice_text)
        set_prop(self.hero_notice, "level", notice_level)

    def _mark_invalid_fields(self, checks: list[CheckResult]) -> None:
        invalid_attrs: set[str] = set()
        for check in checks:
            if check.is_error:
                invalid_attrs.update(ERROR_FIELD_MAP.get(check.key, []))
        for attr, edits in self._inputs.items():
            invalid = attr in invalid_attrs
            for edit in edits:
                set_prop(edit, "invalid", "true" if invalid else "false")

    def _set_card_page(self, index: int, force: bool = False) -> None:
        if index not in (0, 1, 2):
            return
        if index != 2 and not force and (self._net_dirty or self._card_dirty):
            if not self._commit_network_drafts():
                self._show_network_page()
                return
        self.card_stack.setCurrentIndex(index)
        titles = {0: "启动配置", 1: "运行日志", 2: "网络与卡号"}
        self.card_title.setText(titles[index])
        self.config_tab.setChecked(index == 0)
        self.log_tab.setChecked(index == 1)
        self.net_tab.setChecked(index == 2)
        if index == 1:
            self._flush_log()
            self.log_view.ensureCursorVisible()
        elif index == 2:
            # 已经停留在该页时不要重载，避免丢弃尚未保存的卡号或服务器编辑。
            if (
                self._net_loaded_package != self._current_package()
                or not self._net_loaded_package
                or self._loading_net
            ):
                self._load_network(force=True)

    # ------------------------------------------------------------------ 网络与卡号逻辑
    def _current_package(self) -> Optional[Path]:
        return package_dir(self.config)

    def _show_network_page(self) -> None:
        self.card_stack.setCurrentIndex(2)
        self.card_title.setText("网络与卡号")
        self.config_tab.setChecked(False)
        self.log_tab.setChecked(False)
        self.net_tab.setChecked(True)

    def _load_network(self, force: bool = False) -> None:
        package = self._current_package()
        if package is None:
            self._set_net_status("先选择游戏目录", "warn")
            for widget in self._net_controls:
                widget.setEnabled(False)
            self.card_state.setText("尚未选择游戏目录")
            self._net_loaded_package = None
            return
        for widget in self._net_controls:
            widget.setEnabled(True)
        if not force and self._net_loaded_package == package:
            return
        self._loading_net = True
        try:
            net, exists = load_net_config(package)
            self._net_raw = net
            self.net_server_edit.setText(net.server)
            self._select_protocol(net.protocol)
            self.net_keychip.setText(net.keychip_id)
            self.net_board.setText(net.board_id)
            self.net_game_id.setText(net.game_id)
            self.net_title.setText(net.title_ver)
            host, port, _ = load_aimedb(package)
            self.net_aimedb.setText(host)
            self.net_aimedb_port.setText(str(port))
            # 预设匹配
            index = self.net_preset.findData(net.server)
            self.net_preset.setCurrentIndex(index if index >= 0 else self.net_preset.count() - 1)
            self._net_loaded_package = package
            self._net_dirty = False
            self._card_dirty = False
            self.card_edit.setText("")
            self._load_card_into_view(package)
            self._set_net_status(
                ("已读取 net_config.ini" if exists else "未找到 net_config.ini，已填入默认值"),
                "info" if exists else "warn",
            )
        finally:
            self._loading_net = False

    def _select_protocol(self, value: str) -> None:
        index = self.net_protocol.findData(value.lower())
        self.net_protocol.setCurrentIndex(index if index >= 0 else 0)

    def _load_card_into_view(self, package: Path) -> None:
        card, path, valid = load_card(package)
        if valid:
            self.card_edit.setText(card)
            self.card_state.setText(f"已读取 {path.name} · 20 位 · 按 Enter 可在受付画面刷卡")
            set_prop(self.card_state, "level", "ok")
        elif path.is_file():
            self.card_edit.setText("")
            self.card_state.setText(f"{path.name} 内容无效：需要 20 位十六进制卡号")
            set_prop(self.card_state, "level", "warn")
        else:
            self.card_edit.setText("")
            self.card_state.setText("尚无 aime.txt，填写后保存会在游戏目录下创建")
            set_prop(self.card_state, "level", "info")

    def _on_network_changed(self, *_args) -> None:
        if self._loading_net:
            return
        self._net_dirty = True
        self._set_net_status("有未保存的网络设置", "warn")

    def _on_net_preset(self, _index: int) -> None:
        value = self.net_preset.currentData() or ""
        if not value or value == "__custom__":
            return
        self.net_server_edit.setText(value)
        self._net_dirty = True
        # 预设与协议对齐：Mumur 使用 PowerOn，国服使用自动/ Lite。
        if "mumur" in value:
            self._select_protocol("poweron")
        elif "sys-allnet" in value:
            self._select_protocol("auto")
        self._set_net_status("已选择预设，保存后生效", "info")

    def _sync_preset_to_server(self, text: str) -> None:
        """手动编辑服务器地址时，让预设显示“自定义”。"""

        index = self.net_preset.findData(text.strip())
        if index < 0:
            index = self.net_preset.findData("__custom__")
        self.net_preset.blockSignals(True)
        self.net_preset.setCurrentIndex(max(index, 0))
        self.net_preset.blockSignals(False)

    def _on_card_edited(self, text: str) -> None:
        self._card_dirty = True
        cleaned = "".join(ch for ch in text if ch in "0123456789abcdefABCDEF")
        if not cleaned:
            self.card_state.setText("输入 20 位十六进制 Aime 卡号")
            set_prop(self.card_state, "level", "info")
        elif len(cleaned) == 20:
            self.card_state.setText("格式有效 · 点击“保存卡号”写入 DEVICE/aime.txt")
            set_prop(self.card_state, "level", "ok")
        else:
            self.card_state.setText(f"已输入 {len(cleaned)} / 20 位十六进制字符")
            set_prop(self.card_state, "level", "warn")

    def _read_network_fields(self) -> NetConfig:
        try:
            base = self._net_raw or NetConfig()
            net = NetConfig(
                server=self.net_server_edit.text().strip(),
                protocol=str(self.net_protocol.currentData() or "auto"),
                keychip_id=self.net_keychip.text().strip(),
                board_id=self.net_board.text().strip(),
                game_id=self.net_game_id.text().strip(),
                title_ver=self.net_title.text().strip(),
                region_code=base.region_code,
                ssl_verify=base.ssl_verify,
                timeout_sec=base.timeout_sec,
            )
            return validate_net(net)
        except (NetConfigError, ValueError) as exc:
            raise NetConfigError(str(exc)) from exc

    def _save_network_clicked(self) -> None:
        if self._save_network(show_status=True):
            self._refresh()

    def _commit_network_drafts(self) -> bool:
        """在切换启动方式/页面前保存待写入的服务器与卡号设置。"""

        package = self._current_package()
        if self._net_dirty:
            if not self._save_network(show_status=False):
                return False
        elif package is not None and package != self._net_loaded_package:
            # 只改了卡号、游戏目录已切换到另一个 Package：把卡号写回原目录。
            old_package = self._net_loaded_package
            if old_package is not None:
                try:
                    save_card(old_package, normalize_card(self.card_edit.text()))
                except (NetConfigError, OSError) as exc:
                    self.card_state.setText(f"卡号保存失败：{exc}")
                    set_prop(self.card_state, "level", "error")
                    self._show_network_page()
                    return False
        if self._card_dirty:
            target_package = package if package != self._net_loaded_package and package is not None else self._net_loaded_package
            if target_package is not None:
                try:
                    save_card(target_package, normalize_card(self.card_edit.text()))
                    self._card_dirty = False
                except (NetConfigError, OSError) as exc:
                    self.card_state.setText(f"卡号保存失败：{exc}")
                    set_prop(self.card_state, "level", "error")
                    self._show_network_page()
                    return False
        self._refresh()
        return True

    def _save_network(self, show_status: bool = True) -> bool:
        package = self._current_package()
        if package is None:
            self._set_net_status("未选择游戏目录，无法保存网络设置", "error")
            return False
        try:
            net = self._read_network_fields()
            host = self.net_aimedb.text().strip() or "aime.mumur.net"
            try:
                port = int(self.net_aimedb_port.text().strip() or DEFAULT_AIMEDB_PORT)
            except ValueError as exc:
                raise NetConfigError("AimeDB 端口必须是数字") from exc
            # 先完成全部校验，再写盘，避免只写入一半。
            if not re.fullmatch(r"[0-9A-Za-z._\-:\[\]]+", host):
                raise NetConfigError("AimeDB 主机名格式无效")
            if not 1 <= port <= 65535:
                raise NetConfigError("AimeDB 端口需要在 1–65535 之间")
            save_net_config(package, net)
            save_aimedb(package, host, port)
        except (NetConfigError, OSError) as exc:
            self._set_net_status(f"保存失败：{exc}", "error")
            return False
        self._net_dirty = False
        self._net_loaded_package = package
        self._net_raw = net
        self._set_net_status("网络设置已保存到 net_config.ini 与 segatools.ini", "ok")
        return True

    def _save_card_clicked(self) -> None:
        package = self._current_package()
        if package is None:
            self.card_state.setText("未选择游戏目录，无法保存卡号")
            set_prop(self.card_state, "level", "error")
            return
        try:
            card = normalize_card(self.card_edit.text())
            path = save_card(package, card)
        except (NetConfigError, OSError) as exc:
            self.card_state.setText(f"保存失败：{exc}")
            set_prop(self.card_state, "level", "error")
            return
        self.card_edit.setText(card)
        self._card_dirty = False
        self.card_state.setText(f"已写入 {path.name} · 游戏内按住 Enter 刷卡")
        set_prop(self.card_state, "level", "ok")
        self._refresh()

    def _paste_card(self) -> None:
        from PyQt6.QtWidgets import QApplication

        text = QApplication.clipboard().text()
        self.card_edit.setText(text.strip())
        self._on_card_edited(self.card_edit.text())

    def _test_server(self) -> None:
        package = self._current_package()
        if package is None:
            self._set_net_status("未选择游戏目录", "error")
            return
        try:
            net = self._read_network_fields()
        except NetConfigError as exc:
            self._set_net_status(f"服务器地址或机台号无效：{exc}", "error")
            return
        self.net_test_button.setEnabled(False)
        self._set_net_status(f"正在测试 {net.server} …", "info")

        def worker() -> None:
            ok, message = probe_server(net.server, net.protocol)
            self._probe_bridge.done.emit(ok, message)

        threading.Thread(target=worker, name="maimai-network-probe", daemon=True).start()

    def _on_probe_done(self, ok: bool, message: str) -> None:
        self.net_test_button.setEnabled(True)
        self._set_net_status(message, "ok" if ok else "error")

    def _set_net_status(self, message: str, level: str) -> None:
        self.net_status.setFullText(message)
        set_prop(self.net_status, "level", level)

    def _reload_network(self) -> None:
        self._load_network(force=True)

    # ------------------------------------------------------------------ 启动与停止
    def _launch(self) -> None:
        if self.runner.is_running:
            return
        if self._vc_installing:
            return
        if self._net_dirty or self._card_dirty:
            if not self._commit_network_drafts():
                self._show_network_page()
                self._notice_override = ("网络或卡号设置有误，请检查后再启动", "error")
                self._render_hero(self.current_checks)
                return
        checks = validate(self.config) + network_checks(self.config)
        self.current_checks = checks
        self._render_checks(checks)
        if has_errors(checks):
            self._notice_override = (
                next(c.detail or c.label for c in checks if c.is_error),
                "error",
            )
            self._render_hero(checks)
            return

        external = find_game_processes()
        if external:
            pids = ", ".join(str(pid) for pid, _ in external[:4])
            self._notice_override = (
                f"检测到正在运行的 Sinmai / amdaemon 进程（PID {pids}）",
                "error",
            )
            self._render_hero(checks)
            return

        if not self._ensure_vc_runtime_before_launch():
            return

        if not self._ensure_unity_runtime_before_launch():
            return

        try:
            plan = build_plan(self.config)
            notes = prepare_launch(self.config, plan)
        except (LaunchPlanError, RuntimeError, OSError) as exc:
            self._notice_override = (str(exc), "error")
            self._render_hero(checks)
            return

        self._stopping = False
        self._notice_override = None
        try:
            log_path = self.runner.start(
                plan,
                on_line=self._bridge.line_received.emit,
                on_exit=self._bridge.game_exited.emit,
            )
        except (GameAlreadyRunning, RuntimeError, OSError) as exc:
            self._notice_override = (str(exc), "error")
            self._render_hero(checks)
            return

        self.log_view.clear()
        self._pending_log.clear()
        self._log_line_count = 0
        stamp = datetime.now().strftime("%H:%M:%S")
        self._append_log_line(f"[启动器 {stamp}] 启动 {plan.title}")
        self._append_log_line(f"[启动器] 工作目录：{plan.cwd}")
        self._append_log_line(f"[启动器] 命令：{plan.command_string()}")
        for note in notes:
            self._append_log_line(f"[启动器] {note}")
        self._append_log_line(f"[启动器] 日志文件：{log_path}")
        self._flush_log()
        self._launching = True
        self._launch_title = plan.title
        self._notice_override = ("正在等待游戏进程出现…", "run")
        self._append_log_line("[启动器] 正在等待 Sinmai / amdaemon 进程出现…")
        self._flush_log()
        self._refresh()

    def _windows_prefix(self) -> Optional[Path]:
        if self.config.mode != "proton":
            return None
        if self.config.engine == "wine":
            value = expand(self.config.wine_prefix)
        else:
            compat = expand(self.config.compat_data)
            value = str(Path(compat) / "pfx") if compat else ""
        return Path(value) if value else None

    def _ensure_unity_runtime_before_launch(self) -> bool:
        """原生模式缺少 Unity 运行库时，确认后自动下载补齐。返回是否可继续。"""

        if self.config.mode != "native":
            return True
        if self._unity_installing:
            self._notice_override = ("正在部署 Unity 运行库，请稍候…", "run")
            self._render_hero(self.current_checks)
            return False
        root_value = expand(self.config.native_root)
        if not root_value or unity_support_present(root_value):
            return True
        root = Path(root_value)
        if not root.is_dir():
            return True

        box = QMessageBox(self)
        box.setWindowTitle(tr("缺少原生 Unity 运行库"))
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(
            tr(
                "原生模式需要 Unity {version} Linux Playback Support。"
                "该文件属于 Unity 的版权资源，无法随启动器分发，"
                "需要在你的机器上从 Unity 官方 CDN 下载（约 264 MB）并自动打补丁。"
            ).format(version=UNITY_VERSION)
        )
        box.setInformativeText(tr("现在下载并部署吗？"))
        yes = box.addButton(tr("下载并部署"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("取消"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not yes:
            self._notice_override = ("已取消下载 Unity 运行库，未启动游戏", "warn")
            self._render_hero(self.current_checks)
            return False

        self._unity_installing = True
        self._resume_launch_after_unity = True
        self._notice_override = ("正在准备下载 Unity 运行库…", "run")
        self._render_hero(self.current_checks)
        game_dir = str(root)

        def worker() -> None:
            try:
                from .unity_runtime import install_unity_runtime

                install_unity_runtime(game_dir, stage=lambda text: self._unity_bridge.stage.emit(text))
            except Exception as exc:
                self._unity_bridge.done.emit(False, str(exc))
            else:
                self._unity_bridge.done.emit(True, "")

        threading.Thread(target=worker, name="maimai-unity-runtime", daemon=True).start()
        return False

    def _ensure_vc_runtime_before_launch(self) -> bool:
        """启动游戏前检查 VC++ 运行库；缺失时弹窗手动确认后再下载安装。

        返回 True 表示可以继续启动（已就绪、用户拒绝时不会继续）。
        """

        prefix = self._windows_prefix()
        if prefix is None:
            return True
        missing = missing_vc_runtime_dlls(prefix)
        if not missing:
            return True
        box = QMessageBox(self)
        box.setWindowTitle(tr("缺少 VC++ 运行库"))
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(
            tr_format(
                "当前前缀缺少 VC++ 2012 运行库：{0}",
                ", ".join(missing),
            )
        )
        box.setInformativeText(
            tr_format(
                "是否从微软官方下载并安装 Visual C++ 2012 Update 4 x64 运行库到当前前缀？\n"
                "下载地址：{0}\n"
                "安装位置：{1}\n"
                "SHA256：{2}…\n"
                "下载安装需要网络连接，安装完成后才会启动游戏。",
                VC_REDIST_URL,
                prefix,
                VC_REDIST_SHA256[:16],
            )
        )
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        if box.exec() != QMessageBox.StandardButton.Yes:
            self._notice_override = ("已取消安装 VC++ 运行库，未启动游戏", "warn")
            self._render_hero(self.current_checks)
            return False
        self._start_vc_runtime_install(prefix)
        return False

    def _start_vc_runtime_install(self, prefix: Path) -> None:
        self._vc_installing = True
        self._resume_launch_after_vc = True
        self._notice_override = ("正在下载并安装 VC++ 2012 运行库…", "run")
        self._append_log_line(f"[启动器] 检测到缺少 VC++ 运行库，开始下载并安装到 {prefix}")
        self._refresh()
        config = self.config

        def worker() -> None:
            try:
                install_vc_runtime(
                    prefix,
                    engine=config.engine,
                    proton_script=expand(config.proton_path),
                    compat_data=expand(config.compat_data),
                    steam_dir=expand(config.steam_dir),
                    wine_bin=expand(config.wine_bin),
                    app_id=config.app_id,
                    stage=lambda text: self._vc_bridge.stage.emit(text),
                )
            except VCRuntimeInstallError as exc:
                self._vc_bridge.done.emit(False, str(exc))
            except Exception as exc:
                self._vc_bridge.done.emit(False, f"安装 VC++ 运行库失败：{exc}")
            else:
                self._vc_bridge.done.emit(True, "")

        threading.Thread(target=worker, name="maimai-vc-runtime", daemon=True).start()

    def _on_vc_runtime_stage(self, message: str) -> None:
        self._notice_override = (message, "run")
        self._refresh()

    def _on_vc_runtime_done(self, ok: bool, message: str) -> None:
        self._vc_installing = False
        if not ok:
            self._resume_launch_after_vc = False
            self._notice_override = (f"安装 VC++ 运行库失败：{message}", "error")
            self._append_log_line(f"[启动器] 安装 VC++ 运行库失败：{message}")
            self._flush_log()
            self._refresh()
            return
        self._append_log_line("[启动器] VC++ 运行库已安装")
        self._flush_log()
        if self._resume_launch_after_vc:
            self._resume_launch_after_vc = False
            self._notice_override = ("VC++ 运行库已安装，继续启动游戏…", "ok")
            self._refresh()
            self._launch()

    def _confirm_core_download(self) -> bool:
        """原生模式缺少核心包时，弹窗让用户确认是否下载。"""
        target = default_core_dir()
        box = QMessageBox(self)
        box.setWindowTitle(tr("缺少原生核心包"))
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(
            tr_format(
                "未找到原生核心包，是否从 {0} 下载 {1}？",
                CORE_DOWNLOAD_URL,
                CORE_DOWNLOAD_VERSION,
            )
        )
        box.setInformativeText(
            tr_format(
                "下载位置：{0}\n校验：SHA256 {1}…\n"
                "核心包只包含 Linux 原生运行层源码，不包含 Unity 二进制或游戏数据；"
                "下载完成后仍需要 Unity Linux Playback Support 并部署到游戏目录。"
                "下载完成后不会自动启动游戏。",
                target,
                CORE_DOWNLOAD_SHA256[:16],
            )
        )
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        answer = box.exec()
        if answer != QMessageBox.StandardButton.Yes:
            return False
        if self._core_downloading:
            return True
        self._core_downloading = True
        self._notice_override = ("正在下载原生核心包…", "run")
        self._append_log_line(f"[启动器] 开始下载核心包：{CORE_DOWNLOAD_URL}")
        self._refresh()

        def worker() -> None:
            try:
                path = download_core_package()
            except CoreDownloadError as exc:
                self._core_bridge.done.emit(False, str(exc))
            except Exception as exc:  # 下载线程必须把错误交回界面，避免静默卡住。
                self._core_bridge.done.emit(False, f"下载核心包失败：{exc}")
            else:
                self._core_bridge.done.emit(True, str(path))

        threading.Thread(target=worker, name="maimai-core-download", daemon=True).start()
        return True

    def _on_core_download_done(self, ok: bool, message: str) -> None:
        self._core_downloading = False
        if not ok:
            self._notice_override = (f"核心包下载失败：{message}", "error")
            self._append_log_line(f"[启动器] 核心包下载失败：{message}")
            self._flush_log()
            self._refresh()
            return
        self._append_log_line(f"[启动器] 核心包已下载：{message}")
        self._flush_log()
        self._notice_override = ("核心包已下载：原生模式可以继续配置", "ok")
        self._refresh()

    def _poll_game_status(self) -> None:
        """定期确认真正的游戏进程是否已经出现 / 是否仍在运行。"""

        processes = find_game_processes()
        if self._launching:
            if processes:
                self._launching = False
                self._last_active = True
                pids = ", ".join(str(pid) for pid, _ in processes[:4])
                self._append_log_line(f"[启动器] 已检测到游戏进程（PID {pids}）")
                self._flush_log()
                self._notice_override = (f"已启动：{self._launch_title}（PID {pids}）", "ok")
                self._refresh()
                return
            if not self.runner.is_running:
                self._launching = False
                self._append_log_line("[启动器] 启动进程已退出，但未检测到 Sinmai / amdaemon 进程")
                self._flush_log()
                self._notice_override = ("启动失败：未检测到游戏进程", "error")
                self._refresh()
                return
            self._render_hero(self.current_checks)
            return
        # 外部启动或残留进程的状态变化也要反映到界面。
        active = bool(processes) or self.runner.is_running
        was_active = getattr(self, "_last_active", False)
        self._last_active = active
        if active == was_active:
            return
        self._set_editing_locked(active)
        if active:
            pids = ", ".join(str(pid) for pid, _ in processes[:4])
            self._notice_override = (f"检测到正在运行的游戏进程（PID {pids}）", "run")
        elif self._notice_override and self._notice_override[0].startswith(
            ("检测到正在运行的游戏进程", "已启动：")
        ):
            self._notice_override = ("游戏已退出", "info")
        self._refresh()

    def _stop(self) -> None:
        if not self.runner.is_running and not find_game_processes():
            return
        self._launching = False
        self._stopping = True
        self._notice_override = ("正在请求停止游戏…", "warn")
        stopped = self.runner.stop()
        if not stopped:
            # 进程不是本启动器拉起的：只撤销 UI 状态，避免误杀外部会话。
            self._stopping = False
            self._notice_override = ("游戏由外部启动，启动器未接管该进程", "warn")
        else:
            self._append_log_line("[启动器] 收到停止请求，正在终止游戏进程。")
        self._refresh()

    def _on_game_line(self, line: str) -> None:
        self._append_log_line(line)

    def _append_log_line(self, line: str) -> None:
        self._pending_log.append(line)
        self._log_line_count += 1
        if len(self._pending_log) > 600:
            self._flush_log()
        elif not self._log_flush_timer.isActive():
            self._log_flush_timer.start()

    def _flush_log(self) -> None:
        self._log_flush_timer.stop()
        if not self._pending_log:
            return
        chunk = "\n".join(self._pending_log)
        self._pending_log.clear()
        self.log_view.appendPlainText(chunk)
        bar = self.log_view.verticalScrollBar()
        bar.setValue(bar.maximum())
        self._update_log_status()

    def _update_log_status(self, prefix: str = "") -> None:
        log = self.runner.session_log
        if log is None:
            self.log_status.setFullText("尚无运行记录")
            return
        active = self.runner.is_running or bool(find_game_processes())
        label = prefix or ("运行中" if active else "已退出")
        self.log_status.setFullText(
            f"{label}  ·  {self._log_line_count} 行  ·  {log.name}"
        )
        self.log_status.setToolTip(str(log))

    def _clear_log_view(self) -> None:
        self._pending_log.clear()
        self._log_line_count = 0
        self.log_view.clear()
        self._update_log_status("显示已清空")

    def _on_game_exit(self, code: int) -> None:
        was_stopping = self._stopping
        self._stopping = False
        if self._launching:
            # 包装进程退出前轮询可能还没跑到；先确认游戏进程是否已经出现。
            processes = find_game_processes()
            if processes:
                self._launching = False
                self._last_active = True
                pids = ", ".join(str(pid) for pid, _ in processes[:4])
                self._append_log_line(f"[启动器] 已检测到游戏进程（PID {pids}）")
                self._flush_log()
                self._notice_override = (f"已启动：{self._launch_title}（PID {pids}）", "ok")
                self._refresh()
                return
            # 包装进程先退出且始终没有出现游戏进程：启动失败，而不是正常退出。
            self._launching = False
            self._last_active = False
            self._append_log_line(f"[启动器] 启动进程已退出（退出码 {code}），未检测到游戏进程")
            self._flush_log()
            self._notice_override = ("启动失败：未检测到游戏进程", "error")
            self._update_log_status("启动失败")
            self._refresh()
            return
        self._append_log_line(f"[启动器] 游戏进程结束，退出码 {code}")
        self._flush_log()
        if was_stopping:
            self._notice_override = ("游戏已停止", "ok")
        elif code == 0:
            self._notice_override = ("游戏已正常退出", "ok")
        else:
            self._notice_override = (f"游戏异常退出，退出码 {code}", "error")
        self._update_log_status("已退出")
        self._refresh()

    def _open_log_dir(self) -> None:
        path = self.runner.log_dir
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    # ------------------------------------------------------------------ 关闭行为
    def closeEvent(self, event) -> None:  # noqa: N802
        if self.runner.is_running or find_game_processes():
            box = QMessageBox(self)
            box.setWindowTitle(tr("游戏仍在运行"))
            box.setIcon(QMessageBox.Icon.Question)
            box.setText(tr("舞萌仍在运行，关闭启动器时要怎么处理？"))
            box.setInformativeText(tr("仅关闭窗口会保留游戏进程。"))
            stop_button = box.addButton(tr("停止游戏并退出"), QMessageBox.ButtonRole.AcceptRole)
            keep_button = box.addButton(tr("仅关闭窗口"), QMessageBox.ButtonRole.RejectRole)
            box.addButton(tr("取消"), QMessageBox.ButtonRole.NoRole)
            box.setDefaultButton(keep_button)
            box.exec()
            clicked = box.clickedButton()
            if clicked is stop_button:
                self.runner.stop(wait=True)
                self._save_now()
                event.accept()
                return
            if clicked is keep_button:
                event.accept()
                return
            event.ignore()
            return
        self._save_now()
        event.accept()
