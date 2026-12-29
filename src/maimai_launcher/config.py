from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from . import APP_ID
from .models import AppConfig


def default_config_path() -> Path:
    override = os.environ.get("MAIMAI_LAUNCHER_CONFIG", "").strip()
    if override:
        return Path(override).expanduser()
    base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / APP_ID / "config.json"


def load_config(path: Path | str | None = None) -> AppConfig:
    target = Path(path).expanduser() if path else default_config_path()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return AppConfig()
    except (OSError, UnicodeError, json.JSONDecodeError):
        return AppConfig()
    return AppConfig.from_dict(raw)


def save_config(config: AppConfig, path: Path | str | None = None) -> Path:
    target = Path(path).expanduser() if path else default_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(config.to_dict(), ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
    )
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        finally:
            raise
    return target
