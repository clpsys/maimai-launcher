from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any

MODES = ("proton", "native")
ENGINES = ("proton", "wine", "native")
DEFAULT_APP_ID = "991166"


@dataclass
class AppConfig:
    """启动器配置；所有路径均以用户可读的形式保存（允许 ~ 与环境变量）。"""

    mode: str = "proton"
    engine: str = "proton"
    game_root: str = ""
    proton_path: str = ""
    compat_data: str = ""
    steam_dir: str = ""
    app_id: str = DEFAULT_APP_ID
    wine_bin: str = ""
    wine_prefix: str = ""
    native_root: str = ""
    native_use_script: bool = True
    native_extra_args: str = ""
    auto_repair_y_drive: bool = True
    language: str = "zh_CN"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Any) -> "AppConfig":
        if not isinstance(raw, dict):
            return cls()
        defaults = cls()
        valid = {f.name: f for f in fields(cls)}
        result = cls()
        for name, spec in valid.items():
            if name not in raw:
                continue
            value = raw[name]
            default = getattr(defaults, name)
            if isinstance(default, bool):
                if isinstance(value, bool):
                    setattr(result, name, value)
                elif isinstance(value, str) and value.lower() in {"1", "true", "yes", "on"}:
                    setattr(result, name, True)
                elif isinstance(value, str) and value.lower() in {"0", "false", "no", "off"}:
                    setattr(result, name, False)
            elif isinstance(default, str) and isinstance(value, (str, int)):
                setattr(result, name, str(value))
        if result.mode not in MODES:
            result.mode = defaults.mode
        if result.engine not in ENGINES:
            result.engine = defaults.engine
        if result.language not in ("zh_CN", "zh_TW", "en", "ja"):
            result.language = defaults.language
        if not result.app_id.strip():
            result.app_id = DEFAULT_APP_ID
        return result


@dataclass(frozen=True)
class CheckResult:
    key: str
    label: str
    level: str  # ok | warn | error
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.level == "ok"

    @property
    def is_error(self) -> bool:
        return self.level == "error"

    @property
    def is_warning(self) -> bool:
        return self.level == "warn"


def has_errors(checks: list[CheckResult]) -> bool:
    return any(check.is_error for check in checks)
