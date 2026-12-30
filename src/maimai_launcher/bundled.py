from __future__ import annotations

import os
import shutil
from pathlib import Path

from .detect import expand
from .models import AppConfig

RESOURCE_DIR = Path(__file__).resolve().parent / "resources"
START_BAT_NAME = "start.bat"
NATIVE_SCRIPT_NAME = "run_game.sh"


class BundledScriptError(RuntimeError):
    pass


def _install_resource(name: str, destination: Path, executable: bool = False) -> None:
    source = RESOURCE_DIR / name
    if not source.is_file():
        raise BundledScriptError(f"启动器缺少内置脚本资源：{source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(f".{destination.name}.launcher-tmp")
    try:
        shutil.copyfile(source, temp)
        if executable:
            os.chmod(temp, 0o755)
        os.replace(temp, destination)
    except OSError as exc:
        temp.unlink(missing_ok=True)
        raise BundledScriptError(f"写入内置脚本失败：{destination}：{exc}") from exc


def ensure_start_bat(game_root: str | Path) -> list[str]:
    """游戏根目录缺少 start.bat 时写入启动器内置版本；已有文件不覆盖。"""

    value = expand(str(game_root))
    if not value:
        raise BundledScriptError("未配置游戏目录，无法写入内置 start.bat")
    root = Path(value)
    target = root / START_BAT_NAME
    if target.is_file():
        return []
    if target.exists():
        raise BundledScriptError(f"start.bat 路径被非普通文件占用，未写入内置脚本：{target}")
    _install_resource(START_BAT_NAME, target)
    return [f"未找到 start.bat，已写入启动器内置版本：{target}"]


def ensure_native_script(native_root: str | Path) -> list[str]:
    """原生游戏目录缺少 run_game.sh 时写入启动器内置版本；已有文件不覆盖。"""

    value = expand(str(native_root))
    if not value:
        raise BundledScriptError("未配置原生游戏目录，无法写入内置 run_game.sh")
    root = Path(value)
    target = root / NATIVE_SCRIPT_NAME
    if target.is_file():
        return []
    if target.exists():
        raise BundledScriptError(f"run_game.sh 路径被非普通文件占用，未写入内置脚本：{target}")
    _install_resource(NATIVE_SCRIPT_NAME, target, executable=True)
    return [f"未找到 run_game.sh，已写入启动器内置版本：{target}"]


def ensure_bundled_scripts(config: AppConfig) -> list[str]:
    if config.mode == "native":
        if not config.native_use_script:
            return []
        return ensure_native_script(config.native_root)
    return ensure_start_bat(config.game_root)
