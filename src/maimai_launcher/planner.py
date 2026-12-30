from __future__ import annotations

import os
import shlex
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from .detect import expand
from .models import AppConfig, DEFAULT_APP_ID

WINE_DLL_OVERRIDES = "msvcr110=n,b;msvcp110=n,b;vcomp110=n,b;version=n,b"
OPENSSL_IA32CAP = ":~0x20000000"


class LaunchPlanError(RuntimeError):
    pass


@dataclass
class LaunchPlan:
    mode: str  # proton | native（windows 兼容层统一归入 proton，通过 engine 区分）
    engine: str  # proton | wine | native
    argv: list[str]
    cwd: str
    env_overrides: dict[str, str] = field(default_factory=dict)
    title: str = ""
    is_windows: bool = False
    uses_wineserver: bool = False
    wineserver_path: str | None = None
    wine_prefix: str | None = None

    def command_string(self) -> str:
        return shlex.join(self.argv)


def _require(value: str, message: str) -> str:
    resolved = expand(value)
    if not resolved:
        raise LaunchPlanError(message)
    return resolved


def _wineserver_near(proton_or_wine: Path) -> str | None:
    candidates = [
        proton_or_wine.parent / "files" / "bin" / "wineserver",
        proton_or_wine.parent / "wineserver",
        proton_or_wine.parent / "bin" / "wineserver",
    ]
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    found = shutil.which("wineserver")
    return found or None


def _windows_common_env(base_env: Mapping[str, str]) -> dict[str, str]:
    return {
        "WINEDLLOVERRIDES": WINE_DLL_OVERRIDES,
        "WINEDEBUG": base_env.get("WINEDEBUG") or "-all",
        "OPENSSL_ia32cap": OPENSSL_IA32CAP,
    }


def build_plan(config: AppConfig, base_env: Mapping[str, str] | None = None) -> LaunchPlan:
    base = os.environ if base_env is None else base_env
    if config.mode == "native":
        return _build_native(config, base)
    if config.engine == "wine":
        return _build_wine(config, base)
    return _build_proton(config, base)


def _build_proton(config: AppConfig, base: Mapping[str, str]) -> LaunchPlan:
    root = _require(config.game_root, "未配置游戏目录")
    proton = _require(config.proton_path, "未配置 Proton 脚本")
    compat = _require(config.compat_data, "未配置 Compat 数据目录")
    steam = _require(config.steam_dir, "未配置 Steam 目录")
    app_id = (config.app_id or DEFAULT_APP_ID).strip() or DEFAULT_APP_ID
    if not (Path(root) / "Package" / "Sinmai.exe").is_file():
        raise LaunchPlanError(f"未找到 Package/Sinmai.exe：{root}")
    # start.bat 可以缺失：prepare_launch 会在启动前写入启动器内置版本。
    if not (Path(proton).is_file() and os.access(proton, os.X_OK)):
        raise LaunchPlanError(f"Proton 脚本不可执行：{proton}")
    env = _windows_common_env(base)
    env.update({
        "STEAM_COMPAT_CLIENT_INSTALL_PATH": steam,
        "STEAM_COMPAT_DATA_PATH": compat,
        "STEAM_COMPAT_APP_ID": app_id,
    })
    prefix = str(Path(compat) / "pfx")
    return LaunchPlan(
        mode="proton",
        engine="proton",
        argv=[proton, "run", "cmd.exe", "/c", "start.bat"],
        cwd=root,
        env_overrides=env,
        title="Proton 兼容层",
        is_windows=True,
        uses_wineserver=True,
        wineserver_path=_wineserver_near(Path(proton)),
        wine_prefix=prefix,
    )


def _build_wine(config: AppConfig, base: Mapping[str, str]) -> LaunchPlan:
    root = _require(config.game_root, "未配置游戏目录")
    wine = _require(config.wine_bin, "未配置 Wine 可执行文件")
    prefix = _require(config.wine_prefix, "未配置 Wine 前缀目录")
    if not (Path(root) / "Package" / "Sinmai.exe").is_file():
        raise LaunchPlanError(f"未找到 Package/Sinmai.exe：{root}")
    # start.bat 可以缺失：prepare_launch 会在启动前写入启动器内置版本。
    if not (Path(wine).is_file() and os.access(wine, os.X_OK)):
        raise LaunchPlanError(f"Wine 可执行文件不可用：{wine}")
    env = _windows_common_env(base)
    env["WINEPREFIX"] = prefix
    return LaunchPlan(
        mode="proton",
        engine="wine",
        argv=[wine, "cmd.exe", "/c", "start.bat"],
        cwd=root,
        env_overrides=env,
        title="Wine 兼容层",
        is_windows=True,
        uses_wineserver=True,
        wineserver_path=_wineserver_near(Path(wine)),
        wine_prefix=prefix,
    )


def _build_native(config: AppConfig, base: Mapping[str, str]) -> LaunchPlan:
    root = _require(config.native_root, "未配置原生游戏目录")
    try:
        extra = shlex.split(config.native_extra_args or "")
    except ValueError as exc:
        raise LaunchPlanError(f"额外启动参数无法解析：{exc}") from exc
    root_path = Path(root)
    script = root_path / "run_game.sh"
    # 脚本缺失时由 prepare_launch 写入启动器内置版本，因此也走脚本启动；
    # 已存在但不可执行的脚本保持原样，退回直接启动 Sinmai.x86_64。
    script_usable = (
        script.is_file() and os.access(script, os.X_OK)
    ) or not script.exists()
    if config.native_use_script and script_usable:
        return LaunchPlan(
            mode="native",
            engine="native",
            argv=[str(script), *extra],
            cwd=root,
            env_overrides={"MAIMAI_NO_COLOR": "1"},
            title="Linux 原生 Unity",
        )

    player = root_path / "Sinmai.x86_64"
    if not (player.is_file() and os.access(player, os.X_OK)):
        raise LaunchPlanError(f"原生播放器不可执行：{player}")
    plugins = root_path / "Sinmai_Data" / "Plugins" / "x86_64"
    mono_paths = [
        root_path / "Sinmai_Data" / "Managed",
        root_path / "MelonLoader" / "net35",
        root_path / "MelonLoader" / "Dependencies" / "SupportModules",
        root_path / "MelonLoader" / "Managed",
        root_path / "Mods",
    ]
    lib_paths = [
        root_path / "Sinmai_Data" / "Mono" / "x86_64",
        root_path / "Sinmai_Data" / "MonoBleedingEdge" / "x86_64",
        plugins,
    ]
    env: dict[str, str] = {"MONO_PATH": ":".join(str(p) for p in mono_paths)}
    existing_ld = base.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = ":".join([*(str(p) for p in lib_paths), *([existing_ld] if existing_ld else [])])
    preload = plugins / "libv4l2_filter.so"
    if preload.is_file():
        existing_preload = base.get("LD_PRELOAD", "")
        env["LD_PRELOAD"] = f"{preload}{':' + existing_preload if existing_preload else ''}"
    argv = [
        str(player),
        "-force-glcore",
        "-screen-fullscreen", "0",
        "-screen-width", "1080",
        "-screen-height", "1920",
        "--melonloader.disablestartscreen",
        *extra,
    ]
    return LaunchPlan(
        mode="native",
        engine="native",
        argv=argv,
        cwd=root,
        env_overrides=env,
        title="Linux 原生 Unity",
    )
