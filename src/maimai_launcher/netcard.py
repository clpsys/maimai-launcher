from __future__ import annotations

import os
import re
import socket
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

from .detect import expand
from .models import AppConfig, CheckResult

PROTOCOLS = ("auto", "lite", "poweron")
CARD_HEX_LEN = 20

DEFAULT_NET = {
    "server": "at.sys-allnet.cn",
    "protocol": "auto",
    "keychip_id": "A63E-01E00000000",
    "board_id": "A63E-01E00000000",
    "game_id": "SDGB",
    "title_ver": "1.60",
    "region_code": "2",
    "ssl_verify": "false",
    "timeout_sec": "15",
}
DEFAULT_AIMEDB_HOST = "aime.mumur.net"
DEFAULT_AIMEDB_PORT = "22345"


class NetConfigError(ValueError):
    """网络配置或卡号校验失败。"""


@dataclass
class NetConfig:
    server: str = DEFAULT_NET["server"]
    protocol: str = DEFAULT_NET["protocol"]
    keychip_id: str = DEFAULT_NET["keychip_id"]
    board_id: str = DEFAULT_NET["board_id"]
    game_id: str = DEFAULT_NET["game_id"]
    title_ver: str = DEFAULT_NET["title_ver"]
    region_code: int = 2
    ssl_verify: bool = False
    timeout_sec: int = 15

    def as_ini_values(self) -> dict[str, str]:
        return {
            "server": self.server,
            "protocol": self.protocol,
            "keychip_id": self.keychip_id,
            "board_id": self.board_id,
            "game_id": self.game_id,
            "title_ver": self.title_ver,
            "region_code": str(self.region_code),
            "ssl_verify": "true" if self.ssl_verify else "false",
            "timeout_sec": str(self.timeout_sec),
        }


def package_dir(config: AppConfig) -> Optional[Path]:
    """返回当前启动方式对应的游戏 Package 目录（net_config.ini 所在处）。"""

    if config.mode == "native":
        root = expand(config.native_root)
    else:
        root = expand(config.game_root)
        if root:
            root = str(Path(root) / "Package")
    if not root:
        return None
    path = Path(root)
    return path if path.is_dir() else None


def net_config_path(package: Path) -> Path:
    return package / "net_config.ini"


def aime_path(package: Path) -> Path:
    """按原生运行层规则读取 segatools.ini [AIME] aimePath；默认 DEVICE/aime.txt。"""

    segatools = package / "segatools.ini"
    value = ""
    if segatools.is_file():
        section = ""
        try:
            for raw in segatools.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith(("#", ";")):
                    continue
                if line.startswith("[") and line.endswith("]"):
                    section = line[1:-1].strip().lower()
                    continue
                if section != "aime" or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                if key.strip().lower() == "aimepath":
                    value = val.strip()
                    break
        except OSError:
            value = ""
    if not value:
        return package / "DEVICE" / "aime.txt"
    normalized = value.replace("\\", "/")
    candidate = Path(normalized)
    if not candidate.is_absolute():
        candidate = package / candidate
    return candidate


def normalize_serial(value: str) -> str:
    """与 amdaemon_api.c 的 normalize_serial 对齐。

    - 1–11 位字母数字视为短机台号，原样保留（转大写）；
    - 15 位纯字母数字会自动在第 4 位后插入连字符；
    - 已经带连字符的输入保留连字符形式；
    - 其余长度拒绝，避免写入运行层不会正确解析的值。
    """

    clean = re.sub(r"[^0-9A-Za-z]", "", value).upper()
    if not clean:
        raise NetConfigError("机台号不能为空")
    if len(clean) <= 11:
        return clean
    if "-" in value:
        if len(clean) != 15:
            raise NetConfigError("机台号需要 11 位短格式或 15 位格式（例如 A63E-01E00000000）")
        return f"{clean[:4]}-{clean[4:]}"
    if len(clean) == 15:
        return f"{clean[:4]}-{clean[4:]}"
    raise NetConfigError("机台号需要 11 位短格式或 15 位格式（例如 A63E-01E00000000）")


def normalize_card(value: str) -> str:
    """Aime 卡号为 20 个十六进制字符（10 字节）；允许输入空格、连字符与换行。"""

    clean = re.sub(r"[^0-9A-Fa-f]", "", value).upper()
    if len(clean) != CARD_HEX_LEN:
        raise NetConfigError(f"卡号需要 {CARD_HEX_LEN} 位十六进制字符，当前为 {len(clean)} 位")
    return clean


def validate_net(config: NetConfig) -> NetConfig:
    server = config.server.strip()
    if not server:
        raise NetConfigError("服务器地址不能为空")
    if any(ch.isspace() for ch in server):
        raise NetConfigError("服务器地址不能包含空白字符")
    if not re.fullmatch(r"[0-9A-Za-z._\-:/]+", server):
        raise NetConfigError("服务器地址只能包含主机名、IP、端口、路径与 http(s):// 前缀")
    protocol = config.protocol.strip().lower()
    if protocol not in PROTOCOLS:
        raise NetConfigError("协议只能是 auto、lite 或 poweron")
    game_id = config.game_id.strip().upper()
    if not re.fullmatch(r"[0-9A-Z]{4}", game_id):
        raise NetConfigError("游戏 ID 需要 4 位字母或数字（例如 SDEZ / SDGB）")
    title_ver = config.title_ver.strip()
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", title_ver):
        raise NetConfigError("版本号格式应类似 1.66 或 1.66.1")
    if config.region_code not in (1, 2, 3):
        raise NetConfigError("区域代码只能是 1（日本）、2（中国）或 3（海外）")
    if not 1 <= int(config.timeout_sec) <= 30:
        raise NetConfigError("超时时间需要在 1–30 秒之间")
    return NetConfig(
        server=server,
        protocol=protocol,
        keychip_id=normalize_serial(config.keychip_id),
        board_id=normalize_serial(config.board_id),
        game_id=game_id,
        title_ver=title_ver,
        region_code=int(config.region_code),
        ssl_verify=bool(config.ssl_verify),
        timeout_sec=int(config.timeout_sec),
    )


def _parse_flat_ini(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw
        for marker in ("#", ";"):
            pos = line.find(marker)
            if pos >= 0:
                line = line[:pos]
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key:
            values[key] = value.strip()
    return values


def _update_flat_ini(text: str, updates: dict[str, str]) -> str:
    """原地替换已知键，保留注释、顺序与其他键；缺失的键追加到末尾。"""

    remaining = dict(updates)
    lines: list[str] = []
    pattern = re.compile(r"^(\s*)([A-Za-z0-9_]+)(\s*)=")
    for raw in text.splitlines():
        stripped = raw.lstrip()
        if stripped.startswith(("#", ";")):
            lines.append(raw)
            continue
        match = pattern.match(raw)
        if match:
            key = match.group(2)
            if key in remaining:
                lines.append(f"{key} = {remaining.pop(key)}")
                continue
        lines.append(raw)
    if text and lines and lines[-1].strip():
        pass
    for key, value in remaining.items():
        lines.append(f"{key} = {value}")
    return "\n".join(lines).rstrip("\n") + "\n"


def load_net_config(package: Path) -> tuple[NetConfig, bool]:
    path = net_config_path(package)
    defaults = NetConfig()
    if not path.is_file():
        return defaults, False
    try:
        raw = _parse_flat_ini(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return defaults, False
    return (
        NetConfig(
            server=raw.get("server") or defaults.server,
            protocol=(raw.get("protocol") or defaults.protocol).lower(),
            keychip_id=raw.get("keychip_id") or defaults.keychip_id,
            board_id=raw.get("board_id") or defaults.board_id,
            game_id=(raw.get("game_id") or defaults.game_id).upper(),
            title_ver=raw.get("title_ver") or defaults.title_ver,
            region_code=_to_int(raw.get("region_code"), defaults.region_code),
            ssl_verify=_to_bool(raw.get("ssl_verify"), defaults.ssl_verify),
            timeout_sec=_to_int(raw.get("timeout_sec"), defaults.timeout_sec),
        ),
        True,
    )


def save_net_config(package: Path, config: NetConfig) -> Path:
    validated = validate_net(config)
    path = net_config_path(package)
    existing = ""
    if path.is_file():
        try:
            existing = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            existing = ""
    if not existing:
        existing = (
            "# maimai DX Linux 联网与机台配置（由舞萌启动器维护）\n"
            "# server 支持域名、IP:端口或完整 URL；protocol 为 auto / lite / poweron\n"
        )
    updated = _update_flat_ini(existing, validated.as_ini_values())
    atomic_write_text(path, updated)
    return path


def _to_int(value: Optional[str], default: int) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _to_bool(value: Optional[str], default: bool) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"true", "1", "yes", "on"}


def atomic_write_text(path: Path, text: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            current_mode = path.stat().st_mode & 0o777
        except OSError:
            current_mode = mode
        os.chmod(tmp, current_mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        finally:
            raise


def load_card(package: Path) -> tuple[str, Path, bool]:
    """返回 (规范卡号, 文件路径, 是否有效)；文件缺失或内容无效时卡号为空。"""

    path = aime_path(package)
    if not path.is_file():
        return "", path, False
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "", path, False
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", text).upper()
    if len(cleaned) < CARD_HEX_LEN:
        return "", path, False
    return cleaned[:CARD_HEX_LEN], path, True


def save_card(package: Path, value: str) -> Path:
    card = normalize_card(value)
    path = aime_path(package)
    atomic_write_text(path, card + "\n")
    return path


def load_aimedb(package: Path) -> tuple[str, int, bool]:
    segatools = package / "segatools.ini"
    host = DEFAULT_AIMEDB_HOST
    port = int(DEFAULT_AIMEDB_PORT)
    exists = segatools.is_file()
    if not exists:
        return host, port, False
    section = ""
    try:
        lines = segatools.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return host, port, False
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().lower()
        value = value.strip()
        if section == "dns" and key == "aimedb" and value:
            host = value
        elif section == "aime" and key == "aimedbport":
            try:
                port = int(value)
            except ValueError:
                pass
    return host, port, True


def _update_ini_section(text: str, section: str, updates: dict[str, str]) -> str:
    """更新 [section] 内的键；保留其他节与注释；节不存在则追加。"""

    wanted = section.lower()
    remaining = dict(updates)
    lines = text.splitlines()
    out: list[str] = []
    current = ""
    section_found = False
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            current = stripped[1:-1].strip().lower()
            if current == wanted:
                section_found = True
            out.append(raw)
            continue
        if current == wanted and not stripped.startswith(("#", ";")):
            if "=" in stripped:
                key, _, _ = stripped.partition("=")
                key = key.strip()
                lower_keys = {k.lower(): k for k in remaining}
                if key.lower() in lower_keys:
                    original_key = lower_keys[key.lower()]
                    out.append(f"{key} = {remaining.pop(original_key)}")
                    continue
        out.append(raw)
    if remaining:
        if not section_found:
            if out and out[-1].strip():
                out.append("")
            out.append(f"[{section}]")
        # 插到该节末尾：重新构造，追加在最后一个该节键之后更复杂，这里放在文件末尾的同节块里不可取，
        # 因此若节已存在则在该节最后一个非空行后插入。
        if section_found:
            result: list[str] = []
            insert_index = len(out)
            cur = ""
            for idx, line in enumerate(out):
                s = line.strip()
                if s.startswith("[") and s.endswith("]"):
                    cur = s[1:-1].strip().lower()
                if cur == wanted and s and not s.startswith("["):
                    insert_index = idx + 1
            result = out[:insert_index] + [f"{k} = {v}" for k, v in remaining.items()] + out[insert_index:]
            out = result
        else:
            out.extend(f"{k} = {v}" for k, v in remaining.items())
    return "\n".join(out).rstrip("\n") + "\n"


def save_aimedb(package: Path, host: str, port: int) -> Path:
    host = host.strip()
    if not host or any(ch.isspace() for ch in host):
        raise NetConfigError("AimeDB 主机名不能为空或包含空白")
    if not 1 <= int(port) <= 65535:
        raise NetConfigError("AimeDB 端口需要在 1–65535 之间")
    path = package / "segatools.ini"
    existing = ""
    if path.is_file():
        try:
            existing = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            existing = ""
    if not existing:
        existing = "[AIME]\nEnable=1\n"
    updated = _update_ini_section(existing, "DNS", {"AimeDB": host})
    updated = _update_ini_section(updated, "AIME", {"AimeDBPort": str(int(port))})
    atomic_write_text(path, updated)
    return path


def probe_target(server: str, protocol: str) -> tuple[str, int, str]:
    """推导连通性测试的 host、port 与展示用地址。"""

    server = server.strip()
    if not server:
        raise NetConfigError("服务器地址为空")
    if "://" not in server:
        scheme_default = "https" if _guess_lite(server, protocol) else "http"
        url = f"{scheme_default}://{server}"
    else:
        url = server
    parts = urlsplit(url)
    host = parts.hostname
    if not host:
        raise NetConfigError("无法从服务器地址解析主机名")
    if parts.port:
        port = parts.port
    else:
        port = 443 if parts.scheme.lower() == "https" else 80
    return host, port, f"{host}:{port}"


def _guess_lite(server: str, protocol: str) -> bool:
    proto = (protocol or "auto").lower()
    if proto == "lite":
        return True
    if proto == "poweron":
        return False
    return (
        "sys-allnet" in server
        or "sys-all.cn" in server
        or "/net/initialize" in server
        or server.startswith("https://")
    )


def probe_server(server: str, protocol: str, timeout: float = 3.0) -> tuple[bool, str]:
    """只做 TCP 连通性测试，不代替游戏自身的 ALL.Net 认证。"""

    host, port, target = probe_target(server, protocol)
    start = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            elapsed = (time.monotonic() - start) * 1000
            return True, f"TCP {target} 可连接（{elapsed:.0f} ms）"
    except OSError as exc:
        return False, f"TCP {target} 连接失败：{exc}"


def network_checks(config: AppConfig) -> list[CheckResult]:
    checks: list[CheckResult] = []
    package = package_dir(config)
    if package is None:
        return checks
    net, exists = load_net_config(package)
    if not exists:
        checks.append(CheckResult("net_config", "联网配置", "warn", "尚未生成 net_config.ini，启动时游戏会使用默认值"))
    else:
        try:
            validate_net(net)
            checks.append(CheckResult("net_config", "联网配置", "ok", f"{net.server} · {net.protocol} · {net.game_id} {net.title_ver}"))
        except NetConfigError as exc:
            checks.append(CheckResult("net_config", "联网配置", "error", f"net_config.ini 无效：{exc}"))
    card, path, valid = load_card(package)
    if valid:
        checks.append(CheckResult("aime_card", "Aime 卡号", "ok", f"{card[:6]}…{card[-4:]} · {path.name}"))
    elif path.is_file():
        checks.append(CheckResult("aime_card", "Aime 卡号", "warn", f"{path.name} 内容不是 20 位十六进制，刷卡会失败"))
    else:
        checks.append(CheckResult("aime_card", "Aime 卡号", "warn", f"未找到 {path}，可在“网络与卡号”中填写"))
    return checks
