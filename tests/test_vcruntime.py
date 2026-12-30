from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from maimai_launcher.models import AppConfig
from maimai_launcher.vcruntime import (
    VC_RUNTIME_DLLS,
    VCRuntimeInstallError,
    build_install_command,
    ensure_vc_runtime_installer,
    install_vc_runtime,
    missing_vc_runtime_dlls,
)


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


def _make_prefix(root: Path) -> Path:
    prefix = root / "pfx"
    (prefix / "drive_c" / "windows" / "system32").mkdir(parents=True)
    return prefix


class VCRuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_missing_runtime_dlls_all_for_empty_prefix(self) -> None:
        prefix = _make_prefix(self.root)
        self.assertEqual(missing_vc_runtime_dlls(prefix), list(VC_RUNTIME_DLLS))

    def test_missing_runtime_dlls_partial_and_complete(self) -> None:
        prefix = _make_prefix(self.root)
        system32 = prefix / "drive_c" / "windows" / "system32"
        (system32 / VC_RUNTIME_DLLS[0]).write_bytes(b"dll")
        self.assertEqual(
            missing_vc_runtime_dlls(prefix), list(VC_RUNTIME_DLLS[1:])
        )
        for name in VC_RUNTIME_DLLS[1:]:
            (system32 / name).write_bytes(b"dll")
        self.assertEqual(missing_vc_runtime_dlls(prefix), [])

    def test_installer_download_verifies_sha256_and_reuses_cache(self) -> None:
        payload = b"fake installer payload"
        digest = hashlib.sha256(payload).hexdigest()
        cache = self.root / "cache"
        with mock.patch(
            "maimai_launcher.vcruntime.urllib.request.urlopen",
            return_value=_Response(payload),
        ) as urlopen:
            installer = ensure_vc_runtime_installer(cache, expected_sha256=digest)
            self.assertEqual(installer.read_bytes(), payload)
            again = ensure_vc_runtime_installer(cache, expected_sha256=digest)
            self.assertEqual(again, installer)
            self.assertEqual(urlopen.call_count, 1)

    def test_installer_download_rejects_bad_checksum(self) -> None:
        payload = b"tampered payload"
        cache = self.root / "cache"
        with mock.patch(
            "maimai_launcher.vcruntime.urllib.request.urlopen",
            return_value=_Response(payload),
        ):
            with self.assertRaises(VCRuntimeInstallError):
                ensure_vc_runtime_installer(
                    cache, expected_sha256="0" * 64
                )
        self.assertFalse((cache / "vcredist_x64.exe").exists())

    def test_build_install_command_for_proton(self) -> None:
        installer = self.root / "vcredist_x64.exe"
        argv, env = build_install_command(
            installer,
            "/tmp/compat/pfx",
            engine="proton",
            proton_script="/steam/Proton - Experimental/proton",
            compat_data="/tmp/compat",
            steam_dir="/steam",
            app_id="991166",
        )
        self.assertEqual(argv[1:3], ["run", str(installer)])
        self.assertIn("/quiet", argv)
        self.assertEqual(env["STEAM_COMPAT_DATA_PATH"], "/tmp/compat")
        self.assertEqual(env["STEAM_COMPAT_APP_ID"], "991166")
        self.assertEqual(env["WINEDEBUG"], "-all")

    def test_build_install_command_for_wine(self) -> None:
        installer = self.root / "vcredist_x64.exe"
        argv, env = build_install_command(
            installer,
            "/tmp/wineprefix",
            engine="wine",
            wine_bin="/usr/bin/wine64",
        )
        self.assertEqual(argv[:2], ["/usr/bin/wine64", str(installer)])
        self.assertEqual(env["WINEPREFIX"], "/tmp/wineprefix")
        self.assertIn("WINEDLLOVERRIDES", env)

    def test_install_skips_when_runtime_already_present(self) -> None:
        prefix = _make_prefix(self.root)
        system32 = prefix / "drive_c" / "windows" / "system32"
        for name in VC_RUNTIME_DLLS:
            (system32 / name).write_bytes(b"dll")
        with mock.patch(
            "maimai_launcher.vcruntime.subprocess.run"
        ) as run:
            install_vc_runtime(prefix, engine="proton", proton_script="/x/proton")
            run.assert_not_called()

    def test_install_runs_silent_wine_installer(self) -> None:
        prefix = _make_prefix(self.root)
        installer = self.root / "vcredist_x64.exe"
        installer.write_bytes(b"installer")

        def fake_run(argv, **kwargs):
            system32 = prefix / "drive_c" / "windows" / "system32"
            for name in VC_RUNTIME_DLLS:
                (system32 / name).write_bytes(b"dll")
            return mock.Mock(returncode=0, stdout="")

        with mock.patch(
            "maimai_launcher.vcruntime.subprocess.run", side_effect=fake_run
        ) as run:
            install_vc_runtime(
                prefix, engine="wine", wine_bin="/usr/bin/wine64", installer=installer
            )
            self.assertEqual(run.call_count, 1)
            argv = run.call_args.args[0]
            self.assertEqual(argv[0], "/usr/bin/wine64")
            self.assertIn("/quiet", argv)

    def test_install_reports_failure_when_dlls_still_missing(self) -> None:
        prefix = _make_prefix(self.root)
        installer = self.root / "vcredist_x64.exe"
        installer.write_bytes(b"installer")
        with mock.patch(
            "maimai_launcher.vcruntime.subprocess.run",
            return_value=mock.Mock(returncode=1, stdout="setup failed"),
        ):
            with self.assertRaises(VCRuntimeInstallError):
                install_vc_runtime(
                    prefix,
                    engine="wine",
                    wine_bin="/usr/bin/wine64",
                    installer=installer,
                )

    def test_unknown_engine_rejected(self) -> None:
        installer = self.root / "vcredist_x64.exe"
        with self.assertRaises(VCRuntimeInstallError):
            build_install_command(installer, "/tmp/pfx", engine="native")


if __name__ == "__main__":
    unittest.main()
