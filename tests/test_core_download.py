from __future__ import annotations

import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from maimai_launcher.core_download import (
    CORE_DOWNLOAD_SHA256,
    CoreDownloadError,
    default_core_dir,
    download_core_package,
    validate_core_tree,
)


def _make_core_tar(path: Path, top: str = "sinmai-linux-native-0.1.2") -> bytes:
    import tarfile

    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        for rel, content in {
            "Makefile": "all:\n",
            "src/stubs/x.c": "int x;\n",
            "src/mods/LinuxQrFix/LinuxQrFix.cs": "class X {}\n",
            "tools/patch_game.py": "print('ok')\n",
            "scripts/install.sh": "#!/bin/sh\n",
            "README.md": "core\n",
        }.items():
            raw = content.encode()
            info = tarfile.TarInfo(f"{top}/{rel}")
            info.size = len(raw)
            tar.addfile(info, io.BytesIO(raw))
    return data.getvalue()


class _Response:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self.headers = {"Content-Length": str(len(payload))}

    def read(self, size: int = -1) -> bytes:
        if not self._payload:
            return b""
        chunk = self._payload[:size] if size >= 0 else self._payload
        self._payload = self._payload[size:]
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class CoreDownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_downlaod_and_validate(self) -> None:
        payload = _make_core_tar(self.root)
        target = self.root / "installed-core"
        with mock.patch(
            "maimai_launcher.core_download.urllib.request.urlopen",
            return_value=_Response(payload),
        ):
            result = download_core_package(
                target, expected_sha256=hashlib.sha256(payload).hexdigest()
            )
        self.assertEqual(result, target.resolve())
        self.assertTrue(validate_core_tree(result))
        self.assertFalse(list(self.root.glob(".maimai-core-download-*")))

    def test_checksum_mismatch_leaves_no_target(self) -> None:
        payload = _make_core_tar(self.root)
        target = self.root / "bad-core"
        with mock.patch(
            "maimai_launcher.core_download.urllib.request.urlopen",
            return_value=_Response(payload),
        ):
            with self.assertRaises(CoreDownloadError):
                download_core_package(target, expected_sha256="0" * 64)
        self.assertFalse(target.exists())
        self.assertFalse(list(self.root.glob(".maimai-core-download-*")))

    def test_existing_valid_core_is_reused_without_network(self) -> None:
        target = self.root / "installed-core"
        for rel in (
            "Makefile",
            "src/stubs/x.c",
            "src/mods/LinuxQrFix/x.cs",
            "tools/patch_game.py",
            "scripts/install.sh",
        ):
            path = target / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x", encoding="utf-8")
        with mock.patch(
            "maimai_launcher.core_download.urllib.request.urlopen",
            side_effect=AssertionError("should not download"),
        ):
            self.assertEqual(
                download_core_package(target, expected_sha256=CORE_DOWNLOAD_SHA256),
                target.resolve(),
            )

    def test_rejects_path_traversal(self) -> None:
        import tarfile

        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w:gz") as tar:
            info = tarfile.TarInfo("../evil")
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
        archive = self.root / "bad.tar.gz"
        archive.write_bytes(raw.getvalue())
        from maimai_launcher.core_download import _safe_extract

        with self.assertRaises(CoreDownloadError):
            _safe_extract(archive, self.root / "out")

    def test_default_core_dir_uses_data_home(self) -> None:
        with mock.patch.dict("os.environ", {"XDG_DATA_HOME": str(self.root)}):
            self.assertEqual(
                default_core_dir(), self.root / "maimai-launcher" / "maimai-native-core"
            )


if __name__ == "__main__":
    unittest.main()
