#!/usr/bin/env python3
"""Extract source strings, merge gettext catalogs, and compile .mo files.

Usage:
    python3 scripts/update-locales.py            # scan source, merge, compile
    python3 scripts/update-locales.py --check    # verify catalogs are complete and current
    python3 scripts/update-locales.py --compile-only

The generated format is standard GNU gettext:
    src/maimai_launcher/locale/<lang>/LC_MESSAGES/maimai-launcher.po
    src/maimai_launcher/locale/<lang>/LC_MESSAGES/maimai-launcher.mo

Maintain .po files with Poedit, Weblate, or any gettext editor. This script only
uses the Python standard library, so it also works in the release build env.
"""

from __future__ import annotations

import argparse
import ast
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "maimai_launcher"
LOCALE_ROOT = PACKAGE / "locale"
DOMAIN = "maimai-launcher"
LANGUAGES = ("en", "zh_TW", "ja")
HEADER = {
    "Project-Id-Version": "maimai-launcher 0.1.7",
    "Report-Msgid-Bugs-To": "https://github.com/clpsys/maimai-launcher/issues",
    "MIME-Version": "1.0",
    "Content-Type": "text/plain; charset=UTF-8",
    "Content-Transfer-Encoding": "8bit",
    "Plural-Forms": "nplurals=2; plural=(n != 1);",
}


def _has_chinese(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def _docstring_ids(tree: ast.AST) -> set[int]:
    result: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                if isinstance(body[0].value.value, str):
                    result.add(id(body[0].value))
    return result


def extract_messages() -> list[str]:
    """Return Chinese source literals and f-string templates in stable order."""

    ids: set[str] = set()
    for path in sorted(PACKAGE.glob("*.py")):
        if path.name == "i18n.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        skip = _docstring_ids(tree)

        def join_fstring(node: ast.JoinedStr) -> None:
            pieces: list[str] = []
            index = 0
            for value in node.values:
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    pieces.append(value.value)
                else:
                    pieces.append("{%d}" % index)
                    index += 1
            text = "".join(pieces)
            if _has_chinese(text):
                ids.add(text)

        fstring_parts: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr):
                for value in node.values:
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        fstring_parts.add(id(value))
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr):
                join_fstring(node)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if id(node) in skip or id(node) in fstring_parts:
                    continue
                if node.value.startswith("# maimai DX Linux 联网"):
                    # Configuration file comments are user-visible but not UI text.
                    continue
                if _has_chinese(node.value):
                    ids.add(node.value)
    return sorted(ids)


def _unquote(raw: str) -> str:
    return (
        raw.replace("\\n", "\n")
        .replace("\\r", "\r")
        .replace("\\t", "\t")
        .replace('\\"', '"')
        .replace("\\\\", "\\")
    )


def _quote(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def parse_po(path: Path) -> dict[str, str]:
    """Parse a single-form gettext catalog into msgid -> msgstr."""

    result: dict[str, str] = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    msgid: str | None = None
    msgstr: str | None = None
    field: str | None = None

    def flush() -> None:
        nonlocal msgid, msgstr, field
        if msgid is not None and msgid != "":
            result[msgid] = msgstr or ""
        msgid = msgstr = None
        field = None

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush()
            continue
        if stripped.startswith("#"):
            continue
        if stripped.startswith("msgid "):
            flush()
            raw = stripped[len("msgid "):].strip()
            msgid = _unquote(raw[1:-1]) if raw.startswith('"') and raw.endswith('"') else raw
            field = "id"
        elif stripped.startswith("msgstr "):
            raw = stripped[len("msgstr "):].strip()
            msgstr = _unquote(raw[1:-1]) if raw.startswith('"') and raw.endswith('"') else raw
            field = "str"
        elif stripped.startswith('"') and stripped.endswith('"'):
            value = _unquote(stripped[1:-1])
            if field == "id" and msgid is not None:
                msgid += value
            elif field == "str" and msgstr is not None:
                msgstr += value
    flush()
    return result


def write_po(path: Path, language: str, messages: dict[str, str], source_ids: list[str]) -> None:
    blocks: list[str] = []
    header_lines = [
        "# maimai-launcher translation catalog.",
        "# Maintained as standard GNU gettext PO; edit with Poedit or Weblate.",
        "# Run scripts/update-locales.py after changing source strings.",
        "msgid \"\"",
        "msgstr \"\"",
    ]
    for key, value in HEADER.items():
        header_lines.append(f'"{key}: {value}\\n"')
    header_lines.append(f'"Language: {language}\\n"')
    blocks.append("\n".join(header_lines))
    for message_id in source_ids:
        translation = messages.get(message_id, "")
        blocks.append(
            f'msgid "{_quote(message_id)}"\nmsgstr "{_quote(translation)}"'
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def bytes_data(language: str, messages: dict[str, str]) -> bytes:
    """Build a GNU MO catalog in memory using only the standard library."""

    catalog: dict[bytes, bytes] = {}
    header = "\n".join(
        [f"{key}: {value}" for key, value in HEADER.items()]
        + [f"Language: {language}"]
    )
    catalog[b""] = (header + "\n").encode("utf-8")
    for msgid, msgstr in messages.items():
        if msgstr:
            catalog[msgid.encode("utf-8")] = msgstr.encode("utf-8")

    keys = sorted(catalog)
    count = len(keys)
    header_size = 28 + count * 8 * 2
    originals = bytearray()
    translations = bytearray()
    orig_entries: list[tuple[int, int]] = []
    trans_entries: list[tuple[int, int]] = []
    for key in keys:
        orig_entries.append((len(key), header_size + len(originals)))
        originals.extend(key + b"\0")
    trans_start = header_size + len(originals)
    for key in keys:
        value = catalog[key]
        trans_entries.append((len(value), trans_start + len(translations)))
        translations.extend(value + b"\0")

    output = bytearray()
    output.extend(struct.pack("<7I", 0x950412DE, 0, count, 28, 28 + count * 8, 0, 0))
    for length, position in orig_entries:
        output.extend(struct.pack("<2I", length, position))
    for length, position in trans_entries:
        output.extend(struct.pack("<2I", length, position))
    output.extend(originals)
    output.extend(translations)
    return bytes(output)


def write_mo(path: Path, language: str, messages: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes_data(language, messages))


def update(check: bool = False, compile_only: bool = False) -> int:
    source_ids = extract_messages()
    status = 0
    for language in LANGUAGES:
        po_path = LOCALE_ROOT / language / "LC_MESSAGES" / f"{DOMAIN}.po"
        mo_path = po_path.with_suffix(".mo")
        existing = parse_po(po_path) if po_path.is_file() else {}
        # Keep translated entries that are built dynamically (for example language
        # names from LANGUAGE_NAMES) instead of dropping them during extraction.
        merged = dict(existing)
        for msgid in source_ids:
            merged.setdefault(msgid, "")
        ordered = list(dict.fromkeys([*source_ids, *sorted(existing)]))
        missing = [msgid for msgid in ordered if not merged.get(msgid)]
        if not compile_only:
            write_po(po_path, language, merged, ordered)
        mo_data = bytes_data(language, merged)
        if check:
            if not po_path.is_file() or not mo_path.is_file() or mo_path.read_bytes() != mo_data:
                print(f"{language}: .mo is out of date", file=sys.stderr)
                status = 1
            if missing:
                print(f"{language}: {len(missing)} untranslated message(s)", file=sys.stderr)
                for item in missing[:20]:
                    print("  - " + item.replace("\n", "\\n"), file=sys.stderr)
                status = 1
            else:
                print(f"{language}: ok ({len(source_ids)} messages)")
        else:
            mo_path.parent.mkdir(parents=True, exist_ok=True)
            mo_path.write_bytes(mo_data)
            print(f"{language}: {len(source_ids)} messages, {len(missing)} untranslated")
    return status


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify catalogs without writing files")
    parser.add_argument("--compile-only", action="store_true", help="compile existing .po without extracting")
    args = parser.parse_args()
    return update(check=args.check, compile_only=args.compile_only)


if __name__ == "__main__":
    raise SystemExit(main())
