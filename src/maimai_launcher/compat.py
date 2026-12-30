from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


PROTON_RECOMMENDED_NAME = "Proton Experimental"
PROTON_RECOMMENDED_APPID = "1493710"
PROTON_RECOMMENDED_STORE_URL = "https://store.steampowered.com/app/1493710/Proton_Experimental/"
PROTON_RECOMMENDED_VERSION = "experimental-11.0-20261221-x86_64"
PROTON_PAGE_URL = "https://github.com/ValveSoftware/Proton"
PROTON_README_URL = "https://github.com/ValveSoftware/Proton/blob/proton_11.0/README.md"

UNITY_VERSION = "2018.4.7f1"
UNITY_CHANGESET = "b9a993fd1334"
UNITY_LINUX_SUPPORT_URL = (
    "https://download.unity3d.com/download_unity/b9a993fd1334/"
    "MacEditorTargetInstaller/UnitySetup-Linux-Support-for-Editor-2018.4.7f1.pkg"
)
UNITY_EDITOR_ARCHIVE_URL = "https://unity.com/releases/editor/archive"
UNITY_LINUX_DOC_URL = "https://docs.unity3d.com/2018.4/Documentation/Manual/linux.html"
UNITY_MD5 = "a936a7bdc463b424ec8042fd8a24fadf"
UNITY_BYTES = 276715549

def expand(value: str) -> str:
    if not value:
        return ""
    return os.path.expandvars(os.path.expanduser(value.strip()))


CORE_PACKAGE_NAME = "maimai-native-core"
CORE_REPO_DIRS = ("maimai-native-core", "sinmai-linux-native", "sinmai-native-core")
CORE_REPO_URL = "https://github.com/clpsys/sinmai-linux-native"

# 系统级安装的运行时包（Arch/deb 打包安装位置）。它是核心包的可分发子集：
# 没有 Makefile 与 src/，但带有已编译的 build/（dxbc2spv、spirv-cross）与 tools/。
RUNTIME_PACKAGE_NAME = "maimai-native-runtime"
RUNTIME_PACKAGE_ROOTS = (
    Path("/usr/lib") / RUNTIME_PACKAGE_NAME,
    Path("/usr/local/lib") / RUNTIME_PACKAGE_NAME,
    Path("/opt") / RUNTIME_PACKAGE_NAME,
)


@dataclass(frozen=True)
class ProtonInfo:
    found: bool
    path: str
    version: str
    name: str
    recommended: bool
    detail: str


def version_file(proton_script: str | Path) -> Optional[Path]:
    """Proton 发行版的 version 文件位于 proton 脚本同目录。"""

    path = Path(expand(str(proton_script)))
    candidate = path.parent / "version"
    return candidate if candidate.is_file() else None


def read_proton_version(proton_script: str | Path) -> str:
    path = version_file(proton_script)
    if path is None:
        return ""
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    # 形如 "1797844437 experimental-11.0-20261221-x86_64"。
    parts = text.split()
    if not parts:
        return ""
    if len(parts) >= 2 and re.fullmatch(r"\d{9,}", parts[0]):
        return parts[1]
    return text.splitlines()[0].strip()


def proton_name(proton_script: str | Path) -> str:
    return Path(expand(str(proton_script))).parent.name


def inspect_proton(proton_script: str) -> ProtonInfo:
    value = expand(proton_script)
    if not value:
        return ProtonInfo(False, "", "", "", False, f"未配置 Proton。请安装 {PROTON_RECOMMENDED_NAME}")
    path = Path(value)
    if not path.is_file():
        return ProtonInfo(
            False, value, "", "", False,
            f"找不到 Proton 脚本：{value}。推荐 {PROTON_RECOMMENDED_NAME}"
            f"（AppID {PROTON_RECOMMENDED_APPID}）",
        )
    version = read_proton_version(path)
    name = proton_name(path)
    lowered = f"{name} {version}".lower()
    is_experimental = "experimental" in lowered
    is_11 = "11.0" in lowered or "proton_11" in lowered or "proton-11" in lowered
    # 推荐 Proton Experimental（当前本机验证版本 experimental-11.0）；GE/其他 Proton 也允许，
    # 但只要检测到 Experimental 就标记为推荐系列，便于界面给出准确提示。
    recommended = is_experimental and (is_11 or not version)
    if recommended:
        detail = f"{name} · {version or '版本未知'}"
    elif is_experimental:
        detail = f"{name} · {version or '版本未知'}（仍可用，已验证版本为 {PROTON_RECOMMENDED_VERSION}+）"
    else:
        detail = (
            f"{name} · {version or '版本未知'}；推荐改用 {PROTON_RECOMMENDED_NAME}"
            f"（已验证 {PROTON_RECOMMENDED_VERSION}，Steam AppID {PROTON_RECOMMENDED_APPID}）"
        )
    return ProtonInfo(True, value, version, name, recommended, detail)


def unity_support_present(root_value: str) -> bool:
    """检查当前原生游戏目录是否已经放入 Unity Linux 播放器与运行库。"""

    if not root_value:
        return False
    root = Path(expand(root_value))
    candidates = [
        root / "Sinmai.x86_64",
        root / "Sinmai_Data" / "Plugins" / "x86_64" / "ScreenSelector.so",
        root / "Sinmai_Data" / "MonoBleedingEdge" / "x86_64" / "libmonobdwgc-2.0.so",
    ]
    return any(path.is_file() for path in candidates)


def native_missing_message(root_value: str) -> str:
    root = expand(root_value) if root_value else ""
    target = root or "<原生游戏目录>"
    return (
        "未检测到原生 Unity 运行时。请下载 Unity "
        f"{UNITY_VERSION} Linux Playback Support（官方 pkg），"
        "然后运行核心包的安装脚本把 LinuxPlayer 与运行库部署到游戏目录。"
    )


def unity_install_command(core_dir: str | Path, game_dir: str) -> str:
    core = Path(core_dir)
    return (
        f'bash "{core}/scripts/install.sh" --download-unity --patch-shaders "{game_dir}"'
    )


def core_package_candidates() -> list[Path]:
    """启动器可能的部署位置：同级目录与安装目录。"""

    here = Path(__file__).resolve()
    # src/maimai_launcher/compat.py -> 仓/安装根
    roots: list[Path] = []
    if len(here.parents) > 2:
        roots.append(here.parents[2])
    if len(here.parents) > 3:
        roots.append(here.parents[3])
    roots.extend(
        [
            Path.cwd(),
            Path.home() / "maimai-native-core",
            Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
            / "maimai-launcher",
        ]
    )
    env_core = os.environ.get("MAIMAI_NATIVE_CORE", "").strip()
    if env_core:
        roots.append(Path(env_core).expanduser())
    result: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        if not str(root):
            continue
        for name in (*[root / entry for entry in CORE_REPO_DIRS], root):
            if name.is_dir() and (name / "Makefile").is_file() and (name / "src" / "stubs").is_dir():
                key = str(name.resolve())
                if key not in seen:
                    seen.add(key)
                    result.append(name)
    return result


def find_core_package() -> Optional[Path]:
    candidates = core_package_candidates()
    return candidates[0] if candidates else None


def looks_like_runtime_package(root: str | Path) -> bool:
    """系统安装的运行时包：有 build/ 与 tools/，但没有 Makefile/src。"""

    path = Path(root)
    return (
        path.is_dir()
        and (path / "tools" / "patch_game.py").is_file()
        and (path / "scripts" / "run_game.sh").is_file()
        and (path / "build").is_dir()
    )


def runtime_package_candidates() -> list[Path]:
    """查找系统级安装的运行时包；先看系统路径，再看环境变量覆盖。"""

    roots: list[Path] = list(RUNTIME_PACKAGE_ROOTS)
    env_runtime = os.environ.get("MAIMAI_NATIVE_RUNTIME", "").strip()
    if env_runtime:
        roots.insert(0, Path(env_runtime).expanduser())
    result: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        if not str(root) or not looks_like_runtime_package(root):
            continue
        key = str(Path(root).resolve())
        if key not in seen:
            seen.add(key)
            result.append(Path(root))
    return result


def find_runtime_package() -> Optional[Path]:
    candidates = runtime_package_candidates()
    return candidates[0] if candidates else None


def find_native_assets_root() -> Optional[Path]:
    """原生资源根：优先系统运行时包，其次用户自备的核心包源码树。"""

    runtime = find_runtime_package()
    if runtime is not None:
        return runtime
    return find_core_package()
