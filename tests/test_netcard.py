from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from maimai_launcher.models import AppConfig
from maimai_launcher.netcard import (
    NetConfig,
    NetConfigError,
    aime_path,
    load_aimedb,
    load_card,
    load_net_config,
    network_checks,
    normalize_card,
    normalize_serial,
    package_dir,
    probe_target,
    save_aimedb,
    save_card,
    save_net_config,
    validate_net,
)


class NetCardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.package = self.root / "Package"
        self.package.mkdir()

    def _sample_net(self) -> str:
        return (
            "# 保留的注释\n"
            "server = play.mumur.net\n"
            "# 中间注释\n"
            "protocol = poweron\n"
            "unknown_key = keep-me\n"
            "keychip_id = A239-79176653437\n"
            "board_id = ACAE-01C12310244\n"
            "game_id = SDEZ\n"
            "title_ver = 1.66\n"
            "region_code = 3\n"
            "ssl_verify = true\n"
            "timeout_sec = 20\n"
        )

    def test_load_and_save_preserve_comments_and_unknown_keys(self) -> None:
        path = self.package / "net_config.ini"
        path.write_text(self._sample_net(), encoding="utf-8")
        net, exists = load_net_config(self.package)
        self.assertTrue(exists)
        self.assertEqual(net.server, "play.mumur.net")
        self.assertEqual(net.protocol, "poweron")
        self.assertEqual(net.region_code, 3)
        self.assertTrue(net.ssl_verify)
        self.assertEqual(net.timeout_sec, 20)

        updated = NetConfig(
            server="example.org",
            protocol="lite",
            keychip_id="A63E01E00000000",
            board_id="ACAE01C12310244",
            game_id="sdez",
            title_ver="1.66.1",
            region_code=3,
            ssl_verify=True,
            timeout_sec=20,
        )
        save_net_config(self.package, updated)
        text = path.read_text(encoding="utf-8")
        self.assertIn("# 保留的注释", text)
        self.assertIn("# 中间注释", text)
        self.assertIn("unknown_key = keep-me", text)
        self.assertIn("server = example.org", text)
        self.assertIn("protocol = lite", text)
        self.assertIn("keychip_id = A63E-01E00000000", text)
        self.assertIn("game_id = SDEZ", text)
        self.assertIn("ssl_verify = true", text)
        self.assertIn("timeout_sec = 20", text)
        reloaded, _ = load_net_config(self.package)
        self.assertEqual(reloaded.server, "example.org")
        self.assertEqual(reloaded.protocol, "lite")

    def test_defaults_when_missing(self) -> None:
        net, exists = load_net_config(self.package)
        self.assertFalse(exists)
        self.assertEqual(net.server, "at.sys-allnet.cn")
        save_net_config(self.package, net)
        text = (self.package / "net_config.ini").read_text(encoding="utf-8")
        self.assertIn("game_id = SDGB", text)

    def test_validation_rejects_bad_values(self) -> None:
        good = NetConfig(
            server="play.mumur.net",
            protocol="poweron",
            keychip_id="A239-79176653437",
            board_id="ACAE-01C12310244",
            game_id="SDEZ",
            title_ver="1.66",
        )
        self.assertEqual(validate_net(good).keychip_id, "A239-79176653437")
        bad_cases = [
            ("server", ""),
            ("server", "has space"),
            ("server", "bad$host"),
            ("protocol", "http"),
            ("game_id", "SD"),
            ("title_ver", "one"),
            ("region_code", 5),
            ("timeout_sec", 0),
            ("keychip_id", "abcdefghijkl"),
        ]
        for field, value in bad_cases:
            with self.subTest(field=field, value=value):
                data = good.__dict__.copy()
                data[field] = value
                with self.assertRaises(NetConfigError):
                    validate_net(NetConfig(**data))

    def test_normalize_serial_and_card(self) -> None:
        # 15 位纯字母数字与 C 侧 normalize_serial 一样在第 4 位后插入连字符。
        self.assertEqual(normalize_serial("a239 79176653437"), "A239-79176653437")
        self.assertEqual(normalize_serial("A23979176653437"), "A239-79176653437")
        self.assertEqual(
            normalize_serial("a239-79176653437"), "A239-79176653437"
        )
        self.assertEqual(normalize_serial("A2397917665"), "A2397917665")
        with self.assertRaises(NetConfigError):
            normalize_serial("")
        with self.assertRaises(NetConfigError):
            normalize_serial("abcdefghijkl")

        self.assertEqual(
            normalize_card("5017 6951-7167 5531 5367"), "50176951716755315367"
        )
        with self.assertRaises(NetConfigError):
            normalize_card("1234")
        with self.assertRaises(NetConfigError):
            normalize_card("zzzzzzzzzzzzzzzzzzzz")

    def test_aime_path_respects_segatools_override(self) -> None:
        self.assertEqual(aime_path(self.package), self.package / "DEVICE" / "aime.txt")
        (self.package / "segatools.ini").write_text(
            "[AIME]\nEnable=1\naimePath=DEVICE/custom.txt\n", encoding="utf-8"
        )
        self.assertEqual(
            aime_path(self.package), self.package / "DEVICE" / "custom.txt"
        )
        (self.package / "segatools.ini").write_text(
            "[AIME]\naimePath=DEVICE\\other.txt\n", encoding="utf-8"
        )
        self.assertEqual(
            aime_path(self.package), self.package / "DEVICE" / "other.txt"
        )

    def test_card_roundtrip_and_checks(self) -> None:
        card, path, valid = load_card(self.package)
        self.assertEqual((card, valid), ("", False))
        self.assertEqual(path, self.package / "DEVICE" / "aime.txt")
        save_card(self.package, "5017 6951 7167 5531 5367")
        self.assertEqual(
            (self.package / "DEVICE" / "aime.txt").read_text(encoding="utf-8"),
            "50176951716755315367\n",
        )
        card, _, valid = load_card(self.package)
        self.assertTrue(valid)
        self.assertEqual(card, "50176951716755315367")

        (self.package / "net_config.ini").write_text(
            "server = play.mumur.net\nprotocol = poweron\n"
            "keychip_id = A239-79176653437\nboard_id = ACAE-01C12310244\n"
            "game_id = SDEZ\ntitle_ver = 1.66\n",
            encoding="utf-8",
        )
        config = AppConfig(mode="native", engine="native", native_root=str(self.package))
        checks = {c.key: c for c in network_checks(config)}
        self.assertEqual(checks["net_config"].level, "ok")
        self.assertEqual(checks["aime_card"].level, "ok")

    def test_aimedb_roundtrip(self) -> None:
        host, port, exists = load_aimedb(self.package)
        self.assertFalse(exists)
        self.assertEqual((host, port), ("aime.mumur.net", 22345))
        (self.package / "segatools.ini").write_text(
            "[AIME]\nEnable=1\n[DNS]\nAimeDB=aime.example\n", encoding="utf-8"
        )
        self.assertEqual(load_aimedb(self.package), ("aime.example", 22345, True))
        save_aimedb(self.package, "db.example", 23456)
        self.assertEqual(load_aimedb(self.package), ("db.example", 23456, True))
        text = (self.package / "segatools.ini").read_text(encoding="utf-8")
        self.assertIn("Enable=1", text)
        self.assertIn("AimeDB = db.example", text)
        self.assertIn("AimeDBPort = 23456", text)
        with self.assertRaises(NetConfigError):
            save_aimedb(self.package, "bad host", 22345)

    def test_probe_target_derivation(self) -> None:
        self.assertEqual(probe_target("play.mumur.net", "poweron")[:2], ("play.mumur.net", 80))
        self.assertEqual(
            probe_target("https://at.sys-allnet.cn", "auto")[:2],
            ("at.sys-allnet.cn", 443),
        )
        self.assertEqual(
            probe_target("192.168.1.50:8080", "poweron")[:2],
            ("192.168.1.50", 8080),
        )
        self.assertEqual(package_dir(AppConfig(mode="native", engine="native")), None)


if __name__ == "__main__":
    unittest.main()
