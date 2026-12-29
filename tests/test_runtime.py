from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path

from maimai_launcher.planner import LaunchPlan
from maimai_launcher.runtime import GameRunner, find_game_processes, is_game_started


def _wait(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.03)
    return predicate()


class RunnerTests(unittest.TestCase):
    def test_streams_output_to_log_and_callback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runner = GameRunner(tmp)
            lines: list[str] = []
            exits: list[int] = []
            plan = LaunchPlan(
                mode="native",
                engine="native",
                argv=["sh", "-c", "printf 'hello\\nworld\\n'"],
                cwd=tmp,
                env_overrides={"MAIMAI_TEST": "1"},
            )
            log = runner.start(plan, on_line=lines.append, on_exit=exits.append)
            self.assertTrue(_wait(lambda: exits))
            self.assertEqual(exits, [0])
            self.assertTrue(runner.is_running is False)
            self.assertTrue(_wait(lambda: "hello" in lines and "world" in lines))
            text = log.read_text(encoding="utf-8")
            self.assertIn("hello", text)
            self.assertIn("world", text)
            self.assertIn("退出码 0", text)
            self.assertIn("MAIMAI_TEST=1", text)

    def test_stop_terminates_process_group(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runner = GameRunner(tmp)
            lines: list[str] = []
            exits: list[int] = []
            plan = LaunchPlan(
                mode="native",
                engine="native",
                argv=["sh", "-c", "echo started; exec sleep 30"],
                cwd=tmp,
            )
            runner.start(plan, on_line=lines.append, on_exit=exits.append)
            self.assertTrue(_wait(lambda: any("started" in l for l in lines)))
            self.assertTrue(runner.is_running)
            self.assertTrue(runner.stop(timeout=1.0, wait=True))
            self.assertTrue(_wait(lambda: bool(exits)))
            self.assertFalse(runner.is_running)

    def test_start_twice_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runner = GameRunner(tmp)
            plan = LaunchPlan(
                mode="native",
                engine="native",
                argv=["sh", "-c", "exec sleep 10"],
                cwd=tmp,
            )
            runner.start(plan)
            with self.assertRaises(Exception):
                runner.start(plan)
            runner.stop(timeout=1.0, wait=True)

    def test_missing_executable_reports_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runner = GameRunner(tmp)
            plan = LaunchPlan(
                mode="native",
                engine="native",
                argv=["/definitely/not/here"],
                cwd=tmp,
            )
            with self.assertRaises(RuntimeError):
                runner.start(plan)
            self.assertFalse(runner.is_running)

    def test_find_game_processes_matches_target_names_only(self) -> None:
        root = Path(self.tempdir()) if hasattr(self, "tempdir") else None
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            for pid, name in [(100, b"Sinmai.exe\0"), (101, b"wine\0Sinmai.exe\0x"),
                              (102, b"maimai-launcher\0--flag\0")]:
                entry = proc / str(pid)
                entry.mkdir()
                (entry / "cmdline").write_bytes(name)
            found = find_game_processes(str(proc))
            self.assertEqual(sorted(pid for pid, _ in found), [100, 101])

    def test_is_game_started_reports_proc_scan_result(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            from unittest import mock

            with mock.patch("maimai_launcher.runtime.find_game_processes", return_value=[]):
                self.assertFalse(is_game_started())
            with mock.patch(
                "maimai_launcher.runtime.find_game_processes",
                return_value=[(123, "sinmai.exe")],
            ):
                self.assertTrue(is_game_started())


if __name__ == "__main__":
    unittest.main()
