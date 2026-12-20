"""Fault controls, deterministic replays and end-to-end storage. No real hardware."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lab import assess, load_scenario, profile_for, validate


class Controls(unittest.TestCase):
    def test_arming_delay_and_incomplete_trials_fail(self):
        profile = profile_for("Raspberry Pi 4 Model B Rev 1.1")
        self.assertEqual(profile["id"], "pi4")
        self.assertEqual(profile_for("Raspberry Pi 3 Model B Plus Rev 1.3")["id"], "pi3bplus")
        self.assertEqual(profile_for("other")["id"], "virtual")
        samples = {phase: [10.0] * 30 for phase in ("armed", "running", "stopped", "idle")}
        self.assertTrue(assess(samples, profile)["ok"])
        samples["armed"][-1] = 250.0
        self.assertFalse(assess(samples, profile)["ok"])
        samples["armed"] = [10.0] * 29
        self.assertFalse(assess(samples, profile)["ok"])
        del samples["idle"]
        self.assertFalse(assess(samples, profile)["ok"])
        self.assertFalse(assess({}, profile)["ok"])

    def test_replay_rejects_unsafe_or_ambiguous_events(self):
        for event in (
            {"tap": [480, 1]},
            {"pad": True, "down": True},
            {"pad": 1, "down": 0},
            {"command": "poweroff"},
            {"tap": [1, -2]},
            {"pad": 0, "down": True, "tap": [1, 2]},
            {"expect": {"bogus": 1}},
        ):
            with self.subTest(event=event), self.assertRaises(ValueError):
                validate({"events": [{"ms": 0, **event}]})
        with self.assertRaises(ValueError):
            validate({"events": [{"ms": 2, "tap": [0, 0]}, {"ms": 1, "tap": [1, 1]}]})
        for name in ("../settings", "", "C:/solves", "abc.json"):
            with self.assertRaises(ValueError):
                load_scenario(name)
        self.assertGreater(len(load_scenario("inspection")["events"]), 5)

    def test_report_attributes_slow_saves_without_discounting_the_stall(self):
        from lab import stop_breakdown

        row = stop_breakdown([50.0, 278.4], [[10.0], [265.0, 8.9]])
        self.assertEqual(row, {"fsync_at_slowest_ms": 273.9, "max_outside_fsync_ms": 40.0})
        with self.assertRaises(ValueError):
            stop_breakdown([10.0], [])
        with self.assertRaises(ValueError):
            stop_breakdown([10.0], [[11.0]])

    def test_safe_deterministic_offsets(self):
        from lab import Recorder

        stamps = iter([1_000_000, 2_000_000, 6_000_000])
        record = Recorder(lambda: next(stamps))
        record.capture({"action": "pad", "pad": 1, "down": True})
        record.capture({"action": "release"})
        self.assertEqual(
            record.data()["events"],
            [
                {"ms": 1, "pad": 1, "down": True},
                {"ms": 5, "pad": 0, "down": False},
                {"ms": 5, "pad": 1, "down": False},
            ],
        )


@unittest.skipUnless(os.getenv("PIMAT_TEST_DISPLAY") == "1", "use isolated Xvfb")
class LabTests(unittest.TestCase):
    def test_real_clock_from_mock_gpio_to_visible_digits(self):
        from lab import measure

        self.latency = measure()
        self.assertTrue(self.latency["ok"], self.latency["phases"])
        self.assertIn("filesystem", self.latency)
        self.assertEqual(self.latency["release_storage"], bool(os.getenv("PIMAT_LATENCY_PARENT")))
        writes = self.latency["stop_fsync_ms"]
        self.assertEqual(len(writes), self.latency["profile"]["samples"])
        self.assertTrue(all(sum(row) > 0 for row in writes))

    def test_delayed_arm_is_visible_to_the_real_clock_probe(self):
        from time import sleep

        from lab import edge_to_pixels
        from miniscreen import virtual_mat

        with virtual_mat() as mat:
            pad = mat.pad

            def delayed(index, down):
                pad(index, down)
                if index == 1:
                    sleep(0.25)

            with patch.object(mat, "pad", side_effect=delayed):
                measured = edge_to_pixels(mat, "armed", (0, 128, 0), True, 1)
        self.assertGreaterEqual(measured, 245)
        profile = profile_for("Raspberry Pi 4 Model B")
        samples = {phase: [10.0] * 30 for phase in ("armed", "running", "stopped", "idle")}
        samples["armed"][-1] = measured
        self.assertFalse(assess(samples, profile)["ok"])

    def test_repeat_inspection_and_fail_on_a_wrong_expectation(self):
        from lab import replay

        script = load_scenario("inspection")
        first = replay(script)
        self.assertTrue(first["ok"], first.get("error"))
        self.assertEqual(first["solves"], 1)
        self.assertEqual(first["outcome"], replay(script)["outcome"])
        self.assertTrue(
            {"gpio", "state", "display", "save", "scramble"} <= {e["kind"] for e in first["log"]}
        )
        script["events"].append({"ms": 20000, "expect": {"state": "running"}})
        failed = replay(script)
        self.assertFalse(failed["ok"])
        self.assertIn("state", failed["error"])
        self.assertTrue(failed["frames"][-1]["issues"])

    def test_rollover_replays_from_the_captured_moves(self):
        from lab import replay

        first = replay(load_scenario("minute"))
        self.assertTrue(first["ok"], first.get("error"))
        self.assertEqual(first["outcome"]["digits"], "1:02.34")
        second = replay(first["script"])
        self.assertTrue(second["ok"], second.get("error"))
        self.assertEqual(first["outcome"], second["outcome"])
        self.assertEqual(first["frames"][-1]["png"], second["frames"][-1]["png"])
        first["script"]["reserves"]["3x3x3"].append("U")
        diverged = replay(first["script"])
        self.assertFalse(diverged["ok"])
        self.assertIn("consumption", diverged["error"])
        self.assertIn(diverged["error"], diverged["frames"][-1]["issues"])

    def test_solve_restart_delete_duplicate_and_export(self):
        from contextlib import closing
        from http.client import HTTPConnection
        from threading import Thread

        from werkzeug.serving import make_server

        from miniscreen import bounds, virtual_mat
        from webserver import server

        now = 0
        with TemporaryDirectory() as folder:
            base = Path(folder)
            solves = base / "solves"
            with virtual_mat(lambda: now, solves=solves) as mat:
                for _ in range(2):
                    for down in (True, False, True, False):
                        mat.pad(0, down)
                        mat.pad(1, down)
                        mat.pump()
                        now += 1_234_000_000
                history = mat.app.session.history
                self.assertEqual([s.value for s in history.entries], [123, 123])
                raw = history.path.read_bytes().splitlines(keepends=True)
                self.assertEqual(len(raw), 2)
                self.assertNotEqual(raw[0], raw[1])
                mat.touch_button("Settings")
                mat.choose(mat.app.inspectionDropdown, "Yes")
                mat.touch_button("Back")
            with virtual_mat(lambda: now, solves=solves) as mat:
                self.assertTrue(mat.app.session.inspection)
                mat.touch_button("Solves")
                x, y, _, _ = bounds(mat.app.solvesList)
                mat.tap(x + 12, y + 10)
                mat.pump()
                x, y, w, h = bounds(mat.app.removeSelected)
                mat.tap(x + w // 2, y + h // 2)
                mat.pump()
                self.assertEqual(len(mat.app.session.history.entries), 1)
            with patch.object(server, "BASE", base), make_server("127.0.0.1", 0, server.app) as web:
                thread = Thread(target=web.serve_forever, args=(0.04,), daemon=True)
                thread.start()
                try:
                    with closing(HTTPConnection("127.0.0.1", web.server_port, timeout=4)) as http:
                        http.request("GET", "/solves3x3x3.txt")
                        with http.getresponse() as response:
                            self.assertEqual(response.status, 200)
                            self.assertEqual(response.read(), raw[0])
                        http.request("GET", "/solves2x2x2.txt")
                        with http.getresponse() as response:
                            self.assertEqual(response.status, 404)
                finally:
                    web.shutdown()
                    thread.join()
