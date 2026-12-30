from __future__ import annotations

import os
import shlex
import signal
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from . import APP_ID
from .detect import expand
from .models import AppConfig
from .planner import LaunchPlan


def default_log_dir() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME") or (Path.home() / ".local/state"))
    return base / APP_ID / "logs"


def ensure_y_mapping(game_root: str, pfx: str | Path) -> Optional[str]:
    """把 pfx/dosdevices/y: 指向 <game_root>/Package；仅在发生变化时返回说明。"""

    package = Path(expand(game_root)) / "Package"
    dosdevices = Path(expand(str(pfx))) / "dosdevices"
    if not package.is_dir():
        raise RuntimeError(f"找不到 Package 目录：{package}")
    if not dosdevices.is_dir():
        raise RuntimeError(f"找不到 dosdevices 目录：{dosdevices}")
    link = dosdevices / "y:"
    expected = package.resolve()
    if link.is_symlink():
        try:
            actual = link.resolve(strict=False)
        except OSError:
            actual = Path("")
        if actual == expected:
            return None
        link.unlink()
        link.symlink_to(package, target_is_directory=True)
        return f"已修复 Y: 盘映射 → {package}"
    if link.exists():
        raise RuntimeError(f"Y: 盘映射被普通文件或目录占用：{link}")
    link.symlink_to(package, target_is_directory=True)
    return f"已创建 Y: 盘映射 → {package}"


def prepare_launch(config: AppConfig, plan: LaunchPlan) -> list[str]:
    notes: list[str] = []
    from .assets import ensure_native_assets, restore_windows_assets
    from .bundled import ensure_bundled_scripts

    package = Path(plan.cwd) / "Package" if plan.is_windows else Path(plan.cwd)
    # 登录器内置的 start.bat / run_game.sh 在游戏目录缺少对应脚本时自动补写；
    # 游戏自带的脚本优先，已有文件绝不覆盖。
    notes.extend(ensure_bundled_scripts(config))
    if plan.is_windows:
        # Proton/Wine 只能使用 Windows DXBC 着色器；若此前跑过原生模式，
        # 必须先从 .orig 恢复原始资产，否则 D3D11 会渲染成粉屏。
        notes.extend(restore_windows_assets(package))
        if config.auto_repair_y_drive and plan.wine_prefix:
            note = ensure_y_mapping(plan.cwd, plan.wine_prefix)
            if note:
                notes.append(note)
    else:
        notes.extend(ensure_native_assets(package))
    return notes


GAME_PROCESS_NAMES = frozenset({"sinmai.exe", "amdaemon.exe", "sinmai.x86_64"})


def find_game_processes(proc_root: str = "/proc") -> list[tuple[int, str]]:
    """查找正在运行的 Sinmai / amdaemon 进程；不匹配启动器自身。"""

    names = GAME_PROCESS_NAMES
    self_pids = {os.getpid(), os.getppid()}
    found: list[tuple[int, str]] = []
    base = Path(proc_root)
    try:
        entries = list(base.iterdir())
    except OSError:
        return found
    for entry in entries:
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid in self_pids:
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if not raw:
            continue
        parts = [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part]
        for part in parts[:1] + parts[1:]:
            base_name = os.path.basename(part).lower()
            if base_name in names:
                found.append((pid, " ".join(parts)))
                break
    return found


def is_game_started() -> bool:
    """是否已经出现真正的游戏进程，而不是只有 Proton/Wine 包装进程。"""

    return bool(find_game_processes())


class GameAlreadyRunning(RuntimeError):
    pass


class GameRunner:
    """以子进程方式运行启动计划，流式转发输出并在退出时回调。"""

    def __init__(self, log_dir: Path | str | None = None) -> None:
        self.log_dir = Path(log_dir) if log_dir else default_log_dir()
        self._lock = threading.RLock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._plan: Optional[LaunchPlan] = None
        self._session_log: Optional[Path] = None

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    @property
    def session_log(self) -> Optional[Path]:
        return self._session_log

    def start(
        self,
        plan: LaunchPlan,
        on_line: Optional[Callable[[str], None]] = None,
        on_exit: Optional[Callable[[int], None]] = None,
    ) -> Path:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                raise GameAlreadyRunning("游戏已经在运行。")
            self.log_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            log_path = self.log_dir / f"session-{stamp}.log"
            serial = 1
            while log_path.exists():
                serial += 1
                log_path = self.log_dir / f"session-{stamp}-{serial}.log"
            env = os.environ.copy()
            env.update(plan.env_overrides)
            header = [
                f"[launcher] 会话开始：{datetime.now().isoformat(timespec='seconds')}",
                f"[launcher] 模式：{plan.engine} · {plan.title}",
                f"[launcher] 工作目录：{plan.cwd}",
                f"[launcher] 命令：{shlex.join(plan.argv)}",
            ]
            for key in sorted(plan.env_overrides):
                header.append(f"[launcher] env {key}={plan.env_overrides[key]}")
            try:
                with log_path.open("w", encoding="utf-8") as handle:
                    handle.write("\n".join(header) + "\n")
                offset = log_path.stat().st_size
                log_handle = log_path.open("ab")
            except OSError as exc:
                raise RuntimeError(f"创建日志文件失败：{exc}") from exc
            try:
                proc = subprocess.Popen(
                    plan.argv,
                    cwd=plan.cwd,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            except OSError as exc:
                log_handle.close()
                with log_path.open("a", encoding="utf-8") as handle:
                    handle.write(f"[launcher] 启动失败：{exc}\n")
                raise RuntimeError(f"无法执行启动命令：{exc}") from exc
            finally:
                try:
                    log_handle.close()
                except OSError:
                    pass
            self._proc = proc
            self._plan = plan
            self._session_log = log_path
        thread = threading.Thread(
            target=self._tail,
            args=(proc, log_path, offset, on_line, on_exit),
            name="maimai-game-output",
            daemon=True,
        )
        thread.start()
        return log_path

    def _tail(
        self,
        proc: subprocess.Popen,
        log_path: Path,
        offset: int,
        on_line: Optional[Callable[[str], None]],
        on_exit: Optional[Callable[[int], None]],
    ) -> None:
        exit_code = -1
        try:
            with log_path.open("r", encoding="utf-8", errors="replace") as handle:
                handle.seek(offset)
                try:
                    while True:
                        line = handle.readline()
                        if line:
                            if on_line is not None:
                                on_line(line.rstrip("\r\n"))
                            continue
                        if proc.poll() is not None:
                            # 进程结束时再做一次收尾读取，捕获最后未换行的输出。
                            tail = handle.read()
                            if tail:
                                for extra in tail.rstrip("\r\n").split("\n"):
                                    if on_line is not None:
                                        on_line(extra.rstrip("\r"))
                            break
                        time.sleep(0.05)
                except (OSError, UnicodeError) as exc:
                    message = f"[launcher] 读取游戏输出失败：{exc}"
                    if on_line is not None:
                        on_line(message)
                exit_code = proc.wait()
            try:
                with log_path.open("a", encoding="utf-8") as handle:
                    handle.write(f"\n[launcher] 进程结束，退出码 {exit_code}\n")
            except OSError:
                # 工作目录或日志目录可能已被清理；退出回调仍需送达。
                pass
        finally:
            with self._lock:
                if self._proc is proc:
                    self._proc = None
                    self._plan = None
            if on_exit is not None:
                on_exit(exit_code)

    def stop(self, timeout: float = 3.0, wait: bool = False) -> bool:
        with self._lock:
            proc = self._proc
            plan = self._plan
        if proc is None or proc.poll() is not None:
            return False
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        if plan is not None and plan.uses_wineserver and plan.wineserver_path and plan.wine_prefix:
            if wait:
                self._kill_wineserver(plan.wineserver_path, plan.wine_prefix)
            else:
                threading.Thread(
                    target=self._kill_wineserver,
                    args=(plan.wineserver_path, plan.wine_prefix),
                    name="maimai-wineserver",
                    daemon=True,
                ).start()
        if wait:
            self._escalate(proc, timeout)
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass
            return True
        threading.Thread(
            target=self._escalate,
            args=(proc, timeout),
            name="maimai-stop-escalate",
            daemon=True,
        ).start()
        return True

    @staticmethod
    def _kill_wineserver(wineserver: str, prefix: str) -> None:
        env = os.environ.copy()
        env["WINEPREFIX"] = prefix
        try:
            subprocess.run(
                [wineserver, "-k"],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    @staticmethod
    def _escalate(proc: subprocess.Popen[str], timeout: float) -> None:
        try:
            proc.wait(timeout=timeout)
            return
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
