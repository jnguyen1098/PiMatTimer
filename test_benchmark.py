"""Small deterministic checks for hardware diagnostics and measurement math."""

import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from benchmark import summarize, errors_at_stop
from diagnostics import decode_flags, snapshot


class MeasurementTests(unittest.TestCase):
    def test_replay_compares_stale_text_against_input_time(self):
        self.assertEqual(errors_at_stop("59.93", 60_010_000_000), (8, 0))
        self.assertEqual(errors_at_stop("0.00", 5_000_000), (1, 0))

    def test_nearest_rank_p95_and_median(self):
        samples = list(range(20, 0, -1))
        self.assertEqual(summarize(samples), {"n": 20, "median": 10.5, "p95": 19})

    def test_separate_power_history_from_current_alarm(self):
        self.assertEqual(decode_flags("throttled=0x0"), {"now": [], "since_boot": []})
        self.assertEqual(decode_flags("throttled=0x50000")["now"], [])
        event = decode_flags("throttled=0x50005")
        self.assertEqual(event["now"], ["Undervoltage", "Throttled"])
        self.assertEqual(event["since_boot"], event["now"])
        for invalid in ("", "something went wrong", "throttled=0xzz"):
            self.assertIsNone(decode_flags(invalid))

    def test_non_pi_is_unknown_instead_of_healthy(self):
        with TemporaryDirectory() as tmp, patch("diagnostics.which", return_value=None):
            status = snapshot(root=Path(tmp))
            self.assertIsNone(status["power"])
            self.assertIsNone(status["temp_c"])
            self.assertIsNone(status["ram_mb"])
            self.assertIsNone(status["cpu_mhz"])
            self.assertIsNone(status["cpu"])

    def test_cpu_excludes_guest_and_counts_iowait_as_idle(self):
        with TemporaryDirectory() as tmp:
            proc = Path(tmp) / "proc"
            proc.mkdir()
            (proc / "stat").write_text("cpu  12 2 7 30 3 1 4 1 9 2\ncpu0 1 1 1 1\n")
            self.assertEqual(snapshot(Path(tmp))["cpu"], [60, 33])
            (proc / "stat").write_text("cpu invalid\n")
            self.assertIsNone(snapshot(Path(tmp))["cpu"])
