"""原生 Unity 运行时的自动补齐：下载官方 Linux Playback Support 并在本机补丁。

Unity 的 LinuxPlayer 与运行库属于 Unity Technologies 的私有版权物，不能随
本项目分发。这里在用户本机从 Unity 官方 CDN 下载，然后调用 core 包里的
patch_linux_player.py 生成 Sinmai.x86_64，并部署运行库到游戏目录。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional

from .compat import UNITY_BYTES, UNITY_VERSION, find_native_assets_root, unity_support_present

StageCallback = Callable[[str], None]


class UnitySetupError(RuntimeError):
    pass


def unity_cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return base / "maimai-native" / f"unity-{UNITY_VERSION}-linux"


def _support_root(path: Path) -> Path:
    """把缓存目录归一化到含 LinuxPlayer 的那个子目录。"""

    variation = path / "Variations" / "linux64_withgfx_nondevelopment_mono"
    if variation.is_dir():
        return variation
    return path


def fetch_unity_support(stage: Optional[StageCallback] = None) -> Path:
    """下载并解压 Unity Linux Playback Support，返回含 LinuxPlayer 的目录。"""

    core = find_native_assets_root()
    if core is None:
        raise UnitySetupError(
            "未找到原生运行时包或核心包，无法获取 Unity 下载脚本。"
            "请先安装 maimai-native-runtime 运行时包。"
        )
    fetch = core / "tools" / "fetch_unity_linux_support.py"
    if not fetch.is_file():
        raise UnitySetupError(f"缺少 Unity 下载脚本：{fetch}")

    cache = unity_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    if stage:
        stage(f"正在从 Unity 官方 CDN 下载 {UNITY_VERSION} Linux Playback Support（约 {UNITY_BYTES // (1024 * 1024)} MB）…")

    result = subprocess.run(
        [sys.executable, str(fetch), "--out-dir", str(cache)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        tail = "\n".join((result.stdout or "").splitlines()[-10:])
        raise UnitySetupError("下载 Unity 运行库失败：\n" + (tail or f"退出码 {result.returncode}"))

    support = _support_root(cache)
    if not (support / "LinuxPlayer").is_file():
        raise UnitySetupError(f"下载完成但未找到 LinuxPlayer：{support}")
    return support


def install_unity_runtime(game_dir: str | Path, stage: Optional[StageCallback] = None) -> list[str]:
    """把 Unity 运行库部署到游戏目录，缺失时自动下载。

    尽量调用运行时包自带的 install.sh，这样行为与命令行安装完全一致。
    返回给用户看的说明行。
    """

    root = Path(game_dir).expanduser()
    if not root.is_dir():
        raise UnitySetupError(f"原生游戏目录不存在：{root}")
    assets = find_native_assets_root()
    if assets is None:
        raise UnitySetupError(
            "未找到原生运行时包或核心包。请先安装 maimai-native-runtime。"
        )

    notes: list[str] = []
    if unity_support_present(str(root)):
        notes.append("游戏目录已包含原生 Unity 运行时，跳过下载。")
        return notes

    installer = assets / "install.sh"
    if installer.is_file():
        if stage:
            stage("正在下载并部署 Unity 运行库…")
        result = subprocess.run(
            ["bash", str(installer), "--download-unity", str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            tail = "\n".join((result.stdout or "").splitlines()[-15:])
            raise UnitySetupError("部署 Unity 运行库失败：\n" + (tail or f"退出码 {result.returncode}"))
        notes.append("Unity 运行库已部署完成。")
        return notes

    # 没有 install.sh 时退回直接下载 + 补丁。
    support = fetch_unity_support(stage)
    patcher = assets / "tools" / "patch_linux_player.py"
    if not patcher.is_file():
        raise UnitySetupError(f"缺少 LinuxPlayer 补丁脚本：{patcher}")
    if stage:
        stage("正在为 Unity LinuxPlayer 打补丁…")
    target = root / "Sinmai.x86_64"
    result = subprocess.run(
        [sys.executable, str(patcher), str(support / "LinuxPlayer"), str(target)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        tail = "\n".join((result.stdout or "").splitlines()[-10:])
        raise UnitySetupError("补丁 LinuxPlayer 失败：\n" + (tail or f"退出码 {result.returncode}"))
    target.chmod(0o755)

    data = support / "Data"
    plugins = data / "Plugins" / "x86_64" / "ScreenSelector.so"
    dest_plugins = root / "Sinmai_Data" / "Plugins" / "x86_64"
    if plugins.is_file():
        dest_plugins.mkdir(parents=True, exist_ok=True)
        shutil.copy2(plugins, dest_plugins / plugins.name)

    mono_src = data / "MonoBleedingEdge" / "x86_64"
    mono_dst = root / "Sinmai_Data" / "MonoBleedingEdge" / "x86_64"
    if mono_src.is_dir():
        mono_dst.mkdir(parents=True, exist_ok=True)
        for so in mono_src.glob("*.so"):
            shutil.copy2(so, mono_dst / so.name)

    notes.append("Unity 运行库已部署完成。")
    return notes
