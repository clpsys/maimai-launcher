from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from .models import DEFAULT_APP_ID
from .planner import WINE_DLL_OVERRIDES

# 游戏与 AMDaemon 依赖的 VC++ 2012 x64 原生运行库（与主前缀实测一致）。
VC_RUNTIME_DLLS = ("msvcr110.dll", "msvcp110.dll", "vcomp110.dll")

# Microsoft Visual C++ 2012 Update 4 (x64)，微软官方下载地址。
VC_REDIST_URL = (
    "https://download.microsoft.com/download/1/6/B/"
    "16B06F60-3B20-4FF2-B699-5E9B7962F9AE/VSU_4/vcredist_x64.exe"
)
VC_REDIST_SHA256 = "681be3e5ba9fd3da02c09d7e565adfa078640ed66a0d58583efad2c1e3cc4064"
VC_REDIST_FILENAME = "vcredist_x64.exe"


class VCRuntimeInstallError(RuntimeError):
    pass


def default_cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return base / "maimai-launcher" / "vcredist"


def prefix_system32(prefix: str | Path) -> Path:
    return Path(prefix).expanduser() / "drive_c" / "windows" / "system32"


def missing_vc_runtime_dlls(prefix: str | Path) -> list[str]:
    """返回当前前缀 system32 中缺少的 VC++ 2012 运行库文件名。"""

    system32 = prefix_system32(prefix)
    if not (Path(prefix).expanduser() / "drive_c").is_dir():
        return list(VC_RUNTIME_DLLS)
    return [name for name in VC_RUNTIME_DLLS if not (system32 / name).is_file()]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_vc_runtime_installer(
    cache_dir: Optional[Path] = None,
    *,
    url: str = VC_REDIST_URL,
    expected_sha256: str = VC_REDIST_SHA256,
    progress: Optional[Callable[[int, int], None]] = None,
    timeout: float = 60.0,
) -> Path:
    """下载并校验微软 VC++ 2012 x64 安装包；已存在且校验通过时直接复用。"""

    if not expected_sha256 or len(expected_sha256) != 64:
        raise VCRuntimeInstallError("VC++ 运行库校验值无效")
    target_dir = Path(cache_dir).expanduser() if cache_dir else default_cache_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    installer = target_dir / VC_REDIST_FILENAME
    if installer.is_file() and _sha256(installer).lower() == expected_sha256.lower():
        return installer

    staging = Path(tempfile.mkdtemp(prefix=".vcredist-", dir=str(target_dir)))
    temp_file = staging / VC_REDIST_FILENAME
    try:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "maimai-launcher-vcredist"},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            with temp_file.open("wb") as handle:
                while True:
                    chunk = response.read(1024 * 128)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    if progress is not None:
                        progress(done, total)
        actual = _sha256(temp_file)
        if actual.lower() != expected_sha256.lower():
            raise VCRuntimeInstallError(
                f"VC++ 运行库 SHA256 不匹配：期望 {expected_sha256}，实际 {actual}"
            )
        os.replace(temp_file, installer)
        return installer
    except urllib.error.URLError as exc:
        raise VCRuntimeInstallError(f"下载 VC++ 运行库失败：{exc}") from exc
    except OSError as exc:
        raise VCRuntimeInstallError(f"下载 VC++ 运行库失败：{exc}") from exc
    finally:
        temp_file.unlink(missing_ok=True)
        try:
            staging.rmdir()
        except OSError:
            pass


def build_install_command(
    installer: Path,
    prefix: str | Path,
    *,
    engine: str,
    proton_script: str = "",
    compat_data: str = "",
    steam_dir: str = "",
    wine_bin: str = "",
    app_id: str = DEFAULT_APP_ID,
) -> tuple[list[str], dict[str, str]]:
    """构造静默安装命令和环境变量（不实际执行）。"""

    prefix_value = str(prefix)
    env = os.environ.copy()
    if engine == "proton":
        if not proton_script:
            raise VCRuntimeInstallError("缺少 Proton 脚本，未安装运行库")
        data_path = compat_data or str(Path(prefix_value).parent)
        argv = [proton_script, "run", str(installer), "/quiet", "/norestart"]
        env.update({
            "STEAM_COMPAT_CLIENT_INSTALL_PATH": steam_dir,
            "STEAM_COMPAT_DATA_PATH": data_path,
            "STEAM_COMPAT_APP_ID": app_id or DEFAULT_APP_ID,
            "WINEDEBUG": "-all",
        })
    elif engine == "wine":
        if not wine_bin:
            raise VCRuntimeInstallError("缺少 Wine 可执行文件，未安装运行库")
        argv = [wine_bin, str(installer), "/quiet", "/norestart"]
        env.update({
            "WINEPREFIX": prefix_value,
            "WINEDEBUG": "-all",
            "WINEDLLOVERRIDES": WINE_DLL_OVERRIDES,
        })
    else:
        raise VCRuntimeInstallError(f"未知的启动引擎：{engine}")
    return argv, env


def install_vc_runtime(
    prefix: str | Path,
    *,
    engine: str,
    proton_script: str = "",
    compat_data: str = "",
    steam_dir: str = "",
    wine_bin: str = "",
    app_id: str = DEFAULT_APP_ID,
    installer: Optional[Path] = None,
    cache_dir: Optional[Path] = None,
    stage: Optional[Callable[[str], None]] = None,
    timeout: float = 600.0,
) -> None:
    """下载并在指定 Proton/Wine 前缀中静默安装 VC++ 2012 运行库。

    这是阻塞调用，供后台线程使用；调用方必须在用户确认后调用。
    """

    missing = missing_vc_runtime_dlls(prefix)
    if not missing:
        return
    if installer is None:
        if stage is not None:
            stage("正在下载 VC++ 2012 运行库…")
        installer = ensure_vc_runtime_installer(cache_dir)
    argv, env = build_install_command(
        installer,
        prefix,
        engine=engine,
        proton_script=proton_script,
        compat_data=compat_data,
        steam_dir=steam_dir,
        wine_bin=wine_bin,
        app_id=app_id,
    )
    if stage is not None:
        stage("正在安装 VC++ 2012 运行库到前缀…")
    try:
        result = subprocess.run(
            argv,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise VCRuntimeInstallError(
            f"安装 VC++ 运行库超时（{exc.timeout} 秒）"
        ) from exc
    except OSError as exc:
        raise VCRuntimeInstallError(f"启动 VC++ 运行库安装进程失败：{exc}") from exc
    remaining = missing_vc_runtime_dlls(prefix)
    if remaining:
        tail = (result.stdout or "").strip()[-600:]
        detail = f"，退出码 {result.returncode}" if result.returncode else ""
        suffix = f"：{tail}" if tail else ""
        raise VCRuntimeInstallError(
            f"安装 VC++ 运行库后仍缺少 {', '.join(remaining)}{detail}{suffix}"
        )
