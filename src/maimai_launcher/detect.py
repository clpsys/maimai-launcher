from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from .models import AppConfig, CheckResult, DEFAULT_APP_ID
from .compat import (
    PROTON_RECOMMENDED_NAME,
    UNITY_CHANGESET,
    UNITY_LINUX_SUPPORT_URL,
    UNITY_VERSION,
    inspect_proton,
    unity_support_present,
)
_DLLS = ("msvcr110.dll", "msvcp110.dll", "vcomp110.dll")


def expand(value: str) -> str:
    if not value:
        return ""
    return os.path.expandvars(os.path.expanduser(value.strip()))


def _is_executable_file(value: str) -> bool:
    if not value:
        return False
    path = Path(expand(value))
    return path.is_file() and os.access(path, os.X_OK)


def _is_dir(value: str) -> bool:
    return bool(value) and Path(expand(value)).is_dir()


def _windows_game_root_valid(value: str) -> bool:
    if not value:
        return False
    root = Path(expand(value))
    # start.bat 可以由启动器在首次启动时自动补写；只有游戏本体缺失才算无效。
    return (root / "Package" / "Sinmai.exe").is_file()


def _native_root_valid(value: str) -> bool:
    if not value:
        return False
    root = Path(expand(value))
    return (root / "Sinmai.x86_64").is_file() and (root / "Sinmai_Data" / "Managed").is_dir()


def detect_steam_dir() -> str:
    candidates: list[Path] = []
    env_value = os.environ.get("STEAM_COMPAT_CLIENT_INSTALL_PATH", "").strip()
    if env_value:
        candidates.append(Path(expand(env_value)))
    home = Path.home()
    candidates.extend([home / ".local/share/Steam", home / ".steam/steam", home / ".steam/root"])
    seen: set[Path] = set()
    for candidate in candidates:
        try:
            key = candidate.resolve()
        except OSError:
            key = candidate
        if key in seen:
            continue
        seen.add(key)
        if (candidate / "steamapps").is_dir():
            return str(candidate)
    return ""


def parse_library_folders(vdf_path: str | Path) -> list[str]:
    try:
        text = Path(vdf_path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [match.group(1) for match in re.finditer(r'"path"\s+"([^"]+)"', text)]


def _steam_libraries(steam_dir: str) -> list[Path]:
    if not steam_dir:
        return []
    steam = Path(expand(steam_dir))
    result: list[Path] = []
    seen: set[str] = set()
    for candidate in [steam, *map(Path, parse_library_folders(steam / "steamapps/libraryfolders.vdf"))]:
        try:
            key = str(candidate.resolve())
        except OSError:
            key = str(candidate)
        if key not in seen and candidate.is_dir():
            seen.add(key)
            result.append(candidate)
    return result


def _proton_rank(path: str) -> tuple[int, str]:
    name = Path(path).parent.name.lower()
    if "experimental" in name:
        return (0, name)
    if "ge-proton" in name or "ge_proton" in name:
        return (1, name)
    if "proton" in name:
        return (2, name)
    return (3, name)


def find_proton_installs(steam_dir: str) -> list[str]:
    found: dict[str, str] = {}
    for library in _steam_libraries(steam_dir):
        for glob in ("steamapps/common/*/proton", "compatibilitytools.d/*/proton"):
            for candidate in library.glob(glob):
                if candidate.is_file() and os.access(candidate, os.X_OK):
                    found[str(candidate)] = str(candidate)
    return sorted(found, key=_proton_rank)


def detect_compat_data(steam_dir: str, app_id: str = DEFAULT_APP_ID) -> str:
    if not steam_dir:
        return ""
    base = Path(expand(steam_dir)) / "steamapps" / "compatdata"
    if not base.is_dir():
        return ""
    preferred = base / (app_id or DEFAULT_APP_ID)
    if preferred.is_dir():
        return str(preferred)
    for child in sorted(base.iterdir()):
        if (child / "pfx").is_dir():
            return str(child)
    return str(preferred)


def detect_wine_bin() -> str:
    return shutil.which("wine64") or shutil.which("wine") or ""


def detect_wine_prefix() -> str:
    candidate = Path.home() / ".wine"
    return str(candidate) if candidate.is_dir() else ""


def scan_game_roots() -> list[str]:
    home = Path.home()
    candidates: list[Path] = []
    for base_name in ("disk1", "Games", "games", "Desktop"):
        base = home / base_name
        if base.is_dir():
            try:
                candidates.extend(sorted(p for p in base.iterdir() if p.is_dir()))
            except OSError:
                pass
    for pattern in ("SDEZ*", "SDGB*", "Sinmai*", "maimai*"):
        try:
            candidates.extend(sorted(p for p in home.glob(pattern) if p.is_dir()))
        except OSError:
            pass
    result: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        if _windows_game_root_valid(str(candidate)):
            key = str(candidate)
            if key not in seen:
                seen.add(key)
                result.append(key)
    return result


def scan_native_roots(extra_game_root: str = "") -> list[str]:
    candidates: list[Path] = []
    if extra_game_root:
        candidates.append(Path(expand(extra_game_root)) / "Package")
    for game_root in scan_game_roots():
        candidates.append(Path(game_root) / "Package")
    home = Path.home()
    base = home / "disk1"
    if base.is_dir():
        try:
            for child in sorted(base.iterdir()):
                if child.is_dir():
                    candidates.append(child)
                    candidates.append(child / "Package")
        except OSError:
            pass
    result: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        if _native_root_valid(str(candidate)):
            key = str(candidate)
            if key not in seen:
                seen.add(key)
                result.append(key)
    return result


def autodetect(config: AppConfig, overwrite: bool = False) -> AppConfig:
    """用本机探测结果补齐缺失字段；overwrite=True 时强制替换为探测到的首选值。"""

    updated = AppConfig.from_dict(config.to_dict())

    steam = detect_steam_dir()
    if steam and (overwrite or not _is_dir(updated.steam_dir)):
        updated.steam_dir = steam
    steam_for_lookup = updated.steam_dir or steam

    if steam_for_lookup:
        protons = find_proton_installs(steam_for_lookup)
        if protons and (overwrite or not _is_executable_file(updated.proton_path)):
            updated.proton_path = protons[0]

        compat = detect_compat_data(steam_for_lookup, updated.app_id)
        if compat and (overwrite or not _is_dir(updated.compat_data)):
            updated.compat_data = compat

    if overwrite or not _windows_game_root_valid(updated.game_root):
        games = scan_game_roots()
        if games:
            updated.game_root = games[0]

    wine = detect_wine_bin()
    if wine and (overwrite or not _is_executable_file(updated.wine_bin)):
        updated.wine_bin = wine
    wine_prefix = detect_wine_prefix()
    if wine_prefix and (overwrite or not _is_dir(updated.wine_prefix)):
        updated.wine_prefix = wine_prefix

    if overwrite or not _native_root_valid(updated.native_root):
        natives = scan_native_roots(updated.game_root)
        if natives:
            updated.native_root = natives[0]

    return updated


def inspect_y_prefix(game_root: str, prefix: str) -> tuple[str, str]:
    """返回 Y: 盘映射状态：ok / repairable / conflict / unavailable 与说明。"""

    root = expand(game_root)
    package = Path(root) / "Package"
    prefix_path = Path(prefix)
    if not root or not package.is_dir() or not prefix_path.is_dir():
        return ("unavailable", "兼容前缀或 Package 目录不存在")
    link = prefix_path / "dosdevices" / "y:"
    if not link.parent.is_dir():
        return ("conflict", f"缺少 dosdevices 目录：{link.parent}")
    expected = package.resolve()
    if link.is_symlink():
        try:
            actual = link.resolve(strict=False)
        except OSError:
            actual = Path("")
        if actual == expected:
            return ("ok", f"Y: → {expected}")
        return ("repairable", f"Y: 指向 {actual}，启动时将改为 {expected}")
    if link.exists():
        return ("conflict", f"Y: 已被普通文件或目录占用：{link}")
    return ("repairable", f"尚未创建 Y:，启动时将指向 {expected}")


def inspect_y_link(game_root: str, compat_data: str) -> tuple[str, str]:
    compat = expand(compat_data)
    return inspect_y_prefix(game_root, str(Path(compat) / "pfx") if compat else "")


def validate(config: AppConfig) -> list[CheckResult]:
    if config.mode == "native":
        return _validate_native(config)
    if config.engine == "wine":
        return _validate_wine(config)
    return _validate_proton(config)


def _check(key: str, label: str, ok: bool, ok_detail: str = "", fail_detail: str = "",
           level_on_fail: str = "error") -> CheckResult:
    if ok:
        return CheckResult(key, label, "ok", ok_detail)
    return CheckResult(key, label, level_on_fail, fail_detail or "未配置")


def _game_check(config: AppConfig) -> CheckResult:
    root_value = expand(config.game_root)
    root = Path(root_value) if root_value else None
    if not root_value:
        return CheckResult("game_root", "游戏文件", "error", "请选择包含 Package/Sinmai.exe 的游戏目录")
    ok = _windows_game_root_valid(root_value)
    detail = str(root) if ok else "未找到 Package/Sinmai.exe"
    return _check("game_root", "游戏文件", ok, detail, detail)


def _validate_proton(config: AppConfig) -> list[CheckResult]:
    checks: list[CheckResult] = []
    root_value = expand(config.game_root)
    checks.append(_game_check(config))

    steam_value = expand(config.steam_dir)
    steam_ok = _is_dir(steam_value) and (Path(steam_value) / "steamapps").is_dir()
    checks.append(_check(
        "steam", "Steam 目录", steam_ok, steam_value,
        "未找到 Steam 目录（需要设置 STEAM_COMPAT_CLIENT_INSTALL_PATH）",
    ))

    proton_value = expand(config.proton_path)
    info = inspect_proton(proton_value)
    if info.found:
        level = "ok" if info.recommended else "warn"
        checks.append(CheckResult("proton", "Proton 版本", level, info.detail))
    else:
        checks.append(CheckResult(
            "proton", "Proton 版本", "error",
            f"未找到 Proton。推荐 {PROTON_RECOMMENDED_NAME}（AppID 1493710）；"
            "请选择可执行的 proton 脚本（steamapps/common 或 compatibilitytools.d 下）",
        ))

    compat_value = expand(config.compat_data)
    pfx = Path(compat_value) / "pfx" if compat_value else None
    compat_ok = bool(pfx and pfx.is_dir())
    if compat_ok:
        checks.append(CheckResult("compat", "兼容前缀", "ok", str(pfx)))
        missing = [name for name in _DLLS if not (pfx / "drive_c/windows/system32" / name).is_file()]
        if missing:
            checks.append(CheckResult(
                "compat_runtime", "运行库", "warn",
                f"前缀缺少原生运行库：{', '.join(missing)}；启动游戏时会提示并确认后自动下载补齐",
            ))
        else:
            checks.append(CheckResult(
                "compat_runtime", "运行库", "ok", "msvcr110 / msvcp110 / vcomp110 均已就绪",
            ))
    else:
        checks.append(CheckResult(
            "compat", "兼容前缀", "error",
            "兼容前缀不存在：请先初始化该 compatdata 前缀，或选择已有前缀",
        ))

    if compat_ok and (Path(root_value) / "Package").is_dir():
        state, detail = inspect_y_link(root_value, compat_value)
        if state == "ok":
            checks.append(CheckResult("y_link", "Y: 盘映射", "ok", detail))
        elif state == "repairable":
            if config.auto_repair_y_drive:
                checks.append(CheckResult("y_link", "Y: 盘映射", "ok", detail))
            else:
                checks.append(CheckResult("y_link", "Y: 盘映射", "error", detail + "（自动修复已关闭）"))
        else:
            checks.append(CheckResult("y_link", "Y: 盘映射", "error", detail))
    else:
        checks.append(CheckResult("y_link", "Y: 盘映射", "error", "兼容前缀或游戏目录未就绪"))
    return checks


def _validate_wine(config: AppConfig) -> list[CheckResult]:
    checks: list[CheckResult] = [_game_check(config)]
    wine_value = expand(config.wine_bin)
    checks.append(_check(
        "wine_bin", "Wine 可执行文件", _is_executable_file(wine_value), wine_value,
        "未找到 wine 可执行文件，请选择 wine64 或 wine",
    ))
    prefix_value = expand(config.wine_prefix)
    prefix_ok = _is_dir(prefix_value)
    checks.append(_check(
        "wine_prefix", "Wine 前缀", prefix_ok, prefix_value,
        "Wine 前缀目录不存在（可通过 `wineboot -u` 初始化）",
    ))
    if prefix_ok:
        system32 = Path(prefix_value) / "drive_c/windows/system32"
        missing = [name for name in _DLLS if not (system32 / name).is_file()]
        if missing:
            checks.append(CheckResult(
                "wine_runtime", "运行库", "warn",
                f"前缀缺少 {', '.join(missing)}，必要时请安装对应 VC++ 运行库",
            ))
        else:
            checks.append(CheckResult("wine_runtime", "运行库", "ok", "msvcr110 / msvcp110 / vcomp110 均已就绪"))
    else:
        checks.append(CheckResult("wine_runtime", "运行库", "warn", "前缀未就绪，无法检查运行库"))

    root_value = expand(config.game_root)
    if prefix_ok and (Path(root_value) / "Package").is_dir():
        state, detail = inspect_y_prefix(root_value, prefix_value)
        if state == "ok":
            checks.append(CheckResult("y_link", "Y: 盘映射", "ok", detail))
        elif state == "repairable" and config.auto_repair_y_drive:
            checks.append(CheckResult("y_link", "Y: 盘映射", "ok", detail))
        elif state == "repairable":
            checks.append(CheckResult("y_link", "Y: 盘映射", "error", detail + "（自动修复已关闭）"))
        else:
            checks.append(CheckResult("y_link", "Y: 盘映射", "error", detail))
    else:
        checks.append(CheckResult("y_link", "Y: 盘映射", "error", "Wine 前缀或游戏目录未就绪"))
    return checks


def _validate_native(config: AppConfig) -> list[CheckResult]:
    root_value = expand(config.native_root)
    root = Path(root_value) if root_value else None
    checks: list[CheckResult] = []

    if not root_value:
        checks.append(CheckResult("native_root", "游戏目录", "error", "请选择包含 Sinmai_Data 的原生游戏目录"))
    else:
        ok = (root / "Sinmai_Data" / "Managed").is_dir()
        checks.append(_check(
            "native_root", "游戏目录", ok, str(root),
            "未找到 Sinmai_Data/Managed，请选择原生游戏 Package 目录",
        ))

    player = root / "Sinmai.x86_64" if root else None
    player_ok = bool(player and player.is_file() and os.access(player, os.X_OK))
    if player_ok:
        checks.append(CheckResult("native_player", "可执行文件", "ok", str(player)))
    else:
        checks.append(CheckResult(
            "native_player", "Unity 原生运行时", "error",
            "未检测到 Sinmai.x86_64。请下载 Unity "
            f"{UNITY_VERSION} Linux Playback Support（changeset {UNITY_CHANGESET}）："
            f"{UNITY_LINUX_SUPPORT_URL}",
        ))

    script = root / "run_game.sh" if root else None
    script_exec = bool(script and script.is_file() and os.access(script, os.X_OK))
    if script_exec:
        checks.append(CheckResult("native_script", "启动脚本", "ok", str(script)))
    elif script and script.is_file():
        checks.append(CheckResult(
            "native_script", "启动脚本", "warn",
            "run_game.sh 不可执行；将直接启动 Sinmai.x86_64",
        ))
    else:
        checks.append(CheckResult(
            "native_script", "启动脚本", "warn",
            "未找到 run_game.sh；启动时将写入启动器内置脚本",
        ))

    plugins = (root / "Sinmai_Data" / "Plugins" / "x86_64") if root else None
    required_libs = ("libamdaemon_api.so", "libCake.so")
    if plugins and plugins.is_dir():
        missing = [name for name in required_libs if not (plugins / name).is_file()]
        if missing:
            checks.append(CheckResult(
                "native_libs", "Linux 适配库", "warn",
                f"缺少 {', '.join(missing)}；联网或原生接口可能不可用",
            ))
        else:
            checks.append(CheckResult("native_libs", "Linux 适配库", "ok", "libamdaemon_api.so / libCake.so 已就绪"))
    else:
        checks.append(CheckResult("native_libs", "Linux 适配库", "warn", "未找到 Sinmai_Data/Plugins/x86_64"))

    melon = root / "MelonLoader" / "net35" / "MelonLoader.dll" if root else None
    if melon and melon.is_file():
        checks.append(CheckResult("melon", "MelonLoader", "ok", "net35 运行库已就绪"))
    else:
        checks.append(CheckResult("melon", "MelonLoader", "warn", "未找到 MelonLoader/net35/MelonLoader.dll，Mod 与补丁可能不生效"))
    return checks
