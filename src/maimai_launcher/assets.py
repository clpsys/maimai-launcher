from __future__ import annotations

import filecmp
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .compat import find_native_assets_root

# 原生安装会原地改写这些 Unity 资产；Proton/Wine 需要 .orig 中的 Windows D3D 版本。
SHADER_ASSETS = (
    "Sinmai_Data/Resources/unity_builtin_extra",
    "Sinmai_Data/Resources/unity default resources",
    "Sinmai_Data/globalgamemanagers.assets",
    "Sinmai_Data/resources.assets",
)
NATIVE_SHADER_MARKER = ".maimai-native-shaders-patched"
LINUX_MOD_NAME = "LinuxQrFix.dll"
WINDOWS_MOD_NAME = "ADXHIDIOMod.dll"
# 原生安装会新建 Plugins/x86_64 并只放 Linux .so。Proton/Wine 下 Windows
# 版 Unity 会优先按这个子目录找原生插件，找不到就报 DllNotFoundException；
# 所以 Windows 兼容层运行前必须把这个子目录隐藏，原生模式再恢复。
LINUX_PLUGIN_DIR = "Sinmai_Data/Plugins/x86_64"
LINUX_PLUGIN_DIR_DISABLED = "Sinmai_Data/Plugins/x86_64.linux-disabled"


class AssetSwitchError(RuntimeError):
    pass


def _atomic_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(f".{destination.name}.launcher-tmp")
    try:
        shutil.copy2(source, temp)
        os.replace(temp, destination)
    finally:
        temp.unlink(missing_ok=True)


def _switch_mods(package: Path, to_windows: bool, notes: list[str]) -> None:
    mods = package / "Mods"
    if not mods.is_dir():
        return
    linux_mod = mods / LINUX_MOD_NAME
    linux_disabled = mods / f"{LINUX_MOD_NAME}.linux-disabled"
    windows_mod = mods / WINDOWS_MOD_NAME
    windows_disabled = mods / f"{WINDOWS_MOD_NAME}.windows-disabled"

    if to_windows:
        if linux_mod.is_file() and not linux_disabled.exists():
            linux_mod.rename(linux_disabled)
            notes.append("已停用 LinuxQrFix（Windows 兼容层不需要）")
        if windows_disabled.is_file() and not windows_mod.exists():
            windows_disabled.rename(windows_mod)
            notes.append("已恢复 Windows 端 AdxHidIoMod")
    else:
        if windows_mod.is_file() and not windows_disabled.exists():
            windows_mod.rename(windows_disabled)
            notes.append("已停用 Windows 端 AdxHidIoMod（原生模式使用 LinuxQrFix）")
        if linux_disabled.is_file() and not linux_mod.exists():
            linux_disabled.rename(linux_mod)
            notes.append("已恢复 LinuxQrFix")


def _switch_plugin_dir(package: Path, to_windows: bool, notes: list[str]) -> None:
    live = package / LINUX_PLUGIN_DIR
    disabled = package / LINUX_PLUGIN_DIR_DISABLED
    if to_windows:
        if not live.is_dir() or disabled.exists():
            return
        # 只隐藏纯 Linux 插件目录；若其中本来就有 Windows DLL，保持原样避免误伤。
        if any(p.suffix.lower() == ".dll" for p in live.iterdir() if p.is_file()):
            return
        live.rename(disabled)
        notes.append("已停用 Linux 插件目录 Plugins/x86_64（Proton 改用 Plugins 下的 Windows DLL）")
    else:
        if disabled.is_dir() and not live.exists():
            disabled.rename(live)
            notes.append("已恢复 Linux 插件目录 Plugins/x86_64")


def shader_assets_are_patched(package: Path) -> bool:
    marker = package / NATIVE_SHADER_MARKER
    if not marker.is_file():
        return False
    for rel in SHADER_ASSETS:
        live = package / rel
        original = package / f"{rel}.orig"
        if live.is_file() and original.is_file() and not filecmp.cmp(original, live, shallow=False):
            return True
    return False


def restore_windows_assets(package: Path) -> list[str]:
    """把原生模式转译过的 Shader 资产恢复为 Windows 原始版本。

    只在 `.orig` 与当前文件不同时写盘；没有 `.orig` 且没有原生标记时完全不改动游戏。
    这一步是 Proton/Wine 避免粉屏的关键：原生 GLSL 资产不能被 D3D11 使用。
    """

    package = Path(package)
    notes: list[str] = []
    marker = package / NATIVE_SHADER_MARKER
    restored: list[str] = []
    missing: list[str] = []

    # 不以标记作为唯一依据：原生转译被中断时可能已改写资产却没写标记。
    # `.orig` 就是原始 Windows 文件，只要 live 与它不同就恢复。
    for rel in SHADER_ASSETS:
        live = package / rel
        original = package / f"{rel}.orig"
        if not original.is_file():
            if marker.is_file() and not live.is_file():
                missing.append(rel)
            continue
        if not live.is_file() or not filecmp.cmp(original, live, shallow=False):
            _atomic_copy(original, live)
            restored.append(rel)

    if missing:
        raise AssetSwitchError(
            "缺少原始着色器备份，无法确认资产状态："
            + "、".join(missing)
            + "。请重新安装游戏或从备份还原这些文件。"
        )
    if restored:
        notes.append(f"已恢复 Windows 着色器资产（{len(restored)} 个），避免 Proton 粉屏")
    if marker.is_file():
        marker.unlink()
        notes.append("已移除原生 Shader 补丁标记")

    # 即使没有 Shader 标记，原生安装留下的 Mod 与插件目录也必须切回 Windows 兼容状态。
    _switch_plugin_dir(package, to_windows=True, notes=notes)
    _switch_mods(package, to_windows=True, notes=notes)
    return notes


def _find_tool(core: Optional[Path], names: tuple[str, ...]) -> Optional[str]:
    if core is not None:
        for name in names:
            candidate = core / "build" / name
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def _build_core_tools(core: Path) -> Optional[str]:
    """核心包缺少 build/dxbc2spv 时尝试执行 `make tools`，成功返回错误信息 None。"""

    makefile = core / "Makefile"
    source = core / "src" / "tools" / "dxbc2spv.c"
    if not makefile.is_file() or not source.is_file():
        return "核心包缺少 Makefile 或 src/tools/dxbc2spv.c，无法自动构建 dxbc2spv"
    make = shutil.which("make")
    if make is None:
        return "未找到 make，无法在核心包中执行 `make tools`"
    try:
        result = subprocess.run(
            [make, "tools"],
            cwd=str(core),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        return "核心包 `make tools` 超时（120 秒）"
    except OSError as exc:
        return f"无法执行 make tools：{exc}"
    if result.returncode != 0:
        tail = "\n".join((result.stdout or "").splitlines()[-8:])
        return "核心包 `make tools` 失败：\n" + (tail or f"退出码 {result.returncode}")
    return None


def ensure_native_assets(package: Path, core_root: Optional[Path] = None) -> list[str]:
    """确保原生模式使用 GLSL Shader；必要时调用核心包的 patch_game.py 重新转译。"""

    package = Path(package)
    notes: list[str] = []
    marker = package / NATIVE_SHADER_MARKER
    # 原生运行所需的目录/Mod 切换独立于 Shader 状态：即使尚未转译或
    # 缺少核心包，只要游戏目录里存在原生适配库，就先恢复它们。
    _switch_plugin_dir(package, to_windows=False, notes=notes)
    _switch_mods(package, to_windows=False, notes=notes)
    if shader_assets_are_patched(package):
        return notes
    if marker.is_file():
        # 标记存在但 live 资产已与 .orig 相同（例如手动还原过），说明标记过期。
        marker.unlink()

    core = Path(core_root) if core_root else find_native_assets_root()
    if core is None:
        raise AssetSwitchError(
            "当前游戏资产是 Windows 原始 Shader，而原生模式需要先转译。"
            "请安装 maimai-native-runtime 运行时包，或把 maimai-native-core "
            "放到启动器同级目录，也可设置 MAIMAI_NATIVE_CORE / MAIMAI_NATIVE_RUNTIME。"
        )
    patch_game = core / "tools" / "patch_game.py"
    if not patch_game.is_file():
        raise AssetSwitchError(f"原生核心包缺少 Shader 转译脚本：{patch_game}")

    dxbc2spv = _find_tool(core, ("dxbc2spv",))
    spirv_cross = _find_tool(core, ("spirv-cross",))
    if dxbc2spv is None:
        # 只有源码树（含 Makefile）才能 make tools；系统运行时包应自带预编译产物。
        if not (core / "Makefile").is_file():
            raise AssetSwitchError(
                "运行时包缺少 build/dxbc2spv，且该目录不是源码树无法编译："
                + str(core)
            )
        notes.append("未找到 dxbc2spv，正在核心包中执行 `make tools`…")
        build_error = _build_core_tools(core)
        if build_error is None:
            dxbc2spv = _find_tool(core, ("dxbc2spv",))
            if dxbc2spv is not None:
                notes.append(f"已构建 dxbc2spv：{dxbc2spv}")
        if dxbc2spv is None:
            detail = build_error or "make tools 完成后仍未找到 build/dxbc2spv"
            raise AssetSwitchError(
                "未找到 dxbc2spv，自动构建未成功：" + detail + "\n核心包：" + str(core)
            )
    if spirv_cross is None:
        raise AssetSwitchError("未找到 spirv-cross，请安装后重试")

    env = os.environ.copy()
    env["DXBC2SPV_PATH"] = dxbc2spv
    env["SPIRV_CROSS_PATH"] = spirv_cross
    lib_dir = core / "build" / "lib"
    if lib_dir.is_dir():
        env["LD_LIBRARY_PATH"] = f"{lib_dir}:{env.get('LD_LIBRARY_PATH', '')}".rstrip(":")
    notes.append("正在为原生模式转译 Shader（首次可能需要几分钟）…")
    result = subprocess.run(
        [sys.executable, str(patch_game), str(package)],
        cwd=str(core),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        tail = "\n".join((result.stdout or "").splitlines()[-12:])
        raise AssetSwitchError(
            "原生 Shader 转译失败：\n" + (tail or f"退出码 {result.returncode}")
        )
    # patch_game 成功后会写出 GLSL 资产；标记必须最后写入。
    (package / NATIVE_SHADER_MARKER).touch()
    notes.append("已完成原生 Shader 转译")
    return notes
