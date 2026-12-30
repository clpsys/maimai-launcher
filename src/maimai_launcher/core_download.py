from __future__ import annotations

import hashlib
import os
import shutil
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from .compat import CORE_PACKAGE_NAME, CORE_REPO_URL

# 与 clpsys/sinmai-linux-native 的 GitHub release v0.1.2 对应；更换版本时同步更新。
CORE_DOWNLOAD_VERSION = "v0.1.2"
CORE_DOWNLOAD_URL = (
    f"{CORE_REPO_URL}/archive/refs/tags/{CORE_DOWNLOAD_VERSION}.tar.gz"
)
CORE_DOWNLOAD_SHA256 = "d11c3e8e7fc7817a3f84fd922115e258a6d3cd23dee87cdcfdc897e53dc4a7e6"


class CoreDownloadError(RuntimeError):
    pass


def default_core_dir() -> Path:
    """下载核心包默认放到启动器配置目录下，避免依赖当前工作目录。"""
    base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    return base / "maimai-launcher" / CORE_PACKAGE_NAME


def validate_core_tree(root: Path) -> bool:
    root = Path(root)
    return (
        (root / "Makefile").is_file()
        and (root / "src" / "stubs").is_dir()
        and (root / "src" / "mods").is_dir()
        and (root / "tools" / "patch_game.py").is_file()
        and (root / "scripts" / "install.sh").is_file()
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_extract(archive: Path, destination: Path) -> Path:
    """安全解压 GitHub tarball；拒绝绝对路径、.. 与符号链接。"""

    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        for member in members:
            if member.issym() or member.islnk():
                raise CoreDownloadError(f"核心包归档包含链接，已拒绝解压：{member.name}")
            name = Path(member.name)
            if name.is_absolute() or ".." in name.parts:
                raise CoreDownloadError(f"核心包归档路径不安全：{member.name}")
            if not member.isdir() and not member.isfile():
                raise CoreDownloadError(f"核心包归档包含不支持的类型：{member.name}")
        top_dirs = {Path(m.name).parts[0] for m in members if Path(m.name).parts}
        if len(top_dirs) != 1:
            raise CoreDownloadError("核心包归档结构不符合预期：顶层目录不唯一")
        tar.extractall(destination, members=members)
    children = list(destination.iterdir())
    # 顶层目录是 sinmai-linux-native-<ver>；调用方拿到实际根目录。
    for child in children:
        if child.is_dir():
            return child
    raise CoreDownloadError("核心包归档解压后没有目录")


def download_core_package(
    destination: Optional[Path] = None,
    *,
    url: str = CORE_DOWNLOAD_URL,
    expected_sha256: str = CORE_DOWNLOAD_SHA256,
    progress: Optional[Callable[[int, int], None]] = None,
    timeout: float = 30.0,
) -> Path:
    """下载并解压独立原生核心包；成功返回核心根目录（含 Makefile/src/tools）。

    该函数只负责下载，不会自动安装到游戏目录，也不会修改配置；由调用方在用户确认后调用。
    """

    target = Path(destination).expanduser() if destination else default_core_dir()
    target = target.resolve()
    if validate_core_tree(target):
        return target

    if not expected_sha256 or len(expected_sha256) != 64:
        raise CoreDownloadError("核心包校验值无效；拒绝下载")

    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".maimai-core-download-", dir=str(target.parent)))
    archive = staging / "core.tar.gz"
    try:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "maimai-launcher-core-setup"},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            with archive.open("wb") as handle:
                while True:
                    chunk = response.read(1024 * 128)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    if progress is not None:
                        progress(done, total)
        actual = _sha256(archive)
        if actual.lower() != expected_sha256.lower():
            raise CoreDownloadError(
                f"核心包 SHA256 不匹配：期望 {expected_sha256}，实际 {actual}"
            )
        extracted_parent = staging / "extracted"
        extracted_parent.mkdir()
        core_root = _safe_extract(archive, extracted_parent)
        if not validate_core_tree(core_root):
            raise CoreDownloadError("下载的核心包缺少 Makefile / src / tools，结构不正确")
        # 解压成功后整体替换目标目录；失败时保留旧目录（若有）。
        if target.exists():
            backup = staging / "old-target"
            os.replace(target, backup)
        os.replace(core_root, target)
        return target
    except urllib.error.URLError as exc:
        raise CoreDownloadError(f"下载核心包失败：{exc}") from exc
    except (OSError, tarfile.TarError) as exc:
        raise CoreDownloadError(f"解压核心包失败：{exc}") from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)
