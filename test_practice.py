"""Solve file and timing checks independent of Tk and GPIO."""

import os
import random
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, get_ident
from unittest.mock import patch

import practice
from practice import History, Practice
from results import best
from timing import PadTimer


class SessionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "solves3x3x3.txt"
        self.preferences = self.root / "settings.txt"
        for n in range(2, 8):
            (self.root / f"scrambles{str(n) * 3}.txt").write_text("R U\nF2 B'\nL2\n")

    def open_timer(self):
        session = Practice(self.root, self.root, self.preferences, live=False)
        self.addCleanup(session.close)
        return session

    @staticmethod
    def solve(session, cs, start=0):
        for held, offset in ((True, 0), (False, 10), (True, 10 + cs * 10_000_000),
                             (False, 20 + cs * 10_000_000)):
            for pad in (0, 1):
                session.edge(pad, held, start + offset)

    def test_queued_stops_keep_scrambles_offsets_order_and_drain_on_close(self):
        session = self.open_timer()
        first_write, release, expired = Event(), Event(), Event()
        sync = os.fsync
        calls = []
        preferences = []
        publish = practice.replace_bytes

        def delayed(fd):
            calls.append(get_ident())
            if len(calls) == 1:
                first_write.set()
                if not release.wait(2):
                    expired.set()
            sync(fd)

        def capture(path, data):
            preferences.append(data)
            publish(path, data)

        with patch("os.fsync", delayed), patch("practice.replace_bytes", capture):
            try:
                self.solve(session, 123)
                self.assertTrue(first_write.wait(1))
                self.assertFalse(expired.is_set(), "The caller waited for the slow disk")
                self.assertEqual(session.scramble, "F2 B'")
                self.solve(session, 6234, 2_000_000_000)
                self.assertEqual(session.timer.result, 6234)
                self.assertEqual(session.scramble, "L2")
                self.assertFalse(session.history.entries)
                self.assertEqual(len(calls), 1)
                self.assertFalse(preferences)
            finally:
                release.set()
                session.close()

        self.assertEqual(len(calls), 4)
        self.assertEqual(len(set(calls)), 1)
        self.assertNotIn(get_ident(), calls)
        offsets = [len(line) for line in (self.root / "scrambles333.txt").read_bytes().splitlines(True)]
        expected = [f"3x3x3\nNo\n3x3x3={sum(offsets[:i])}\n".encode() for i in (2, 3)]
        self.assertEqual(preferences, expected)
        self.assertEqual(self.preferences.read_bytes(), expected[-1])
        self.assertEqual(self.file.read_bytes(), b"1.23 - R U\n1:02.34 - F2 B'\n")
        self.assertEqual([s.value for s in History(self.file).entries], [123, 6234])

    def test_failed_sync_keeps_unconfirmed_bytes_and_never_retries_the_append(self):
        session = self.open_timer()
        before = self.preferences.read_bytes()
        with patch("os.fsync", side_effect=OSError("I/O error")) as sync, self.assertLogs("practice"):
            self.solve(session, 321)
            session.close()
        sync.assert_called_once()
        self.assertIn("Could not confirm save for 3.21", session.warning)
        self.assertFalse(session.history.entries)
        self.assertEqual(session.scramble, "R U")
        self.assertEqual(self.preferences.read_bytes(), before)
        self.assertEqual(self.file.read_bytes(), b"3.21 - R U\n")
        self.assertEqual(len(History(self.file).entries), 1)

    def test_settings_failure_after_sync_preserves_solve_and_restores_reserve(self):
        session = self.open_timer()
        before = self.preferences.read_bytes()
        with patch("practice.replace_bytes", side_effect=OSError("full")), self.assertLogs("practice"):
            self.solve(session, 456)
            session.close()
        self.assertIn("Solve saved", session.warning)
        self.assertEqual(self.file.read_bytes(), b"4.56 - R U\n")
        self.assertEqual(self.preferences.read_bytes(), before)
        self.assertEqual(session.scramble, "R U")
        reopened = self.open_timer()
        self.assertEqual(reopened.scramble, "F2 B'")
        self.assertEqual([s.value for s in reopened.history.entries], [456])

    def test_late_failure_cannot_change_the_scramble_of_a_running_solve(self):
        session = self.open_timer()
        with patch.object(session.history, "append", side_effect=OSError("full")):
            self.solve(session, 100)
            self.assertEqual(session.scramble, "F2 B'")
            for held, stamp in ((True, 2_000_000_000), (False, 3_000_000_000)):
                for pad in (0, 1):
                    session.edge(pad, held, stamp)
            self.assertEqual(session.timer.state, "running")
            with self.assertLogs("practice", level="WARNING") as warnings:
                session.flush()
        self.assertIn("Could not confirm save for 1.00", warnings.output[0])
        self.assertFalse(session.history.entries)
        self.assertEqual(session.scramble, "F2 B'")
        for pad in (0, 1):
            session.edge(pad, True, 5_670_000_000)
        session.close()
        self.assertEqual(self.file.read_bytes(), b"2.67 - F2 B'\n")
        self.assertEqual(session.warning, "")

    def test_tail_from_repair_is_preserved_and_new_solve_is_separate(self):
        prefix = b"11.22 - R U\r\n" * 41 + bytes(65)
        self.file.write_bytes(prefix)
        session = self.open_timer()
        self.assertEqual(len(session.history.entries), 41)
        self.assertEqual(session.history.excluded, 1)
        for down, stamp in [(True, 0), (False, 2), (True, 12_490_000_002), (False, 12_500_000_000)]:
            for pad in (1, 0):
                session.edge(pad, down, stamp)
        session.flush()
        self.assertEqual(self.file.read_bytes(), prefix + b"\n12.49 - R U\n")
        self.assertEqual(session.scramble, "F2 B'")
        reopened = self.open_timer()
        self.assertEqual(reopened.scramble, "L2")
        self.assertEqual(len(reopened.history.entries), 42)
        self.assertEqual(reopened.history.entries[-1].value, 1249)
        self.assertEqual(reopened.history.excluded, 1)

    def test_corrupt_records_do_not_count_or_disappear(self):
        raw = (b"2.00 - R\nx\n3.00 - \xff\n1:77.00 - L\n" + b"9" * 6000 +
               b".05 - R\n4.00 - F\n5.00 - U")
        self.file.write_bytes(raw)
        history = History(self.file)
        self.assertEqual([row.value for row in history.entries], [200, 400, 500])
        self.assertEqual(history.excluded, 4)
        history.remove(1)
        self.assertEqual(self.file.read_bytes(), raw.replace(b"4.00 - F\n", b""))
        self.assertEqual(history.records[1], 200)

    def test_changed_history_cannot_remove_another_record(self):
        self.file.write_text("1.00 - R\n1.00 - L\n")
        history = History(self.file)
        other = b"1.00 - B\n1.00 - B\n2.00 - U\n"
        self.file.write_bytes(other)
        with self.assertRaises(ValueError):
            history.remove(0)
        self.assertEqual(self.file.read_bytes(), other)

    def test_damaged_offline_moves_do_not_break_the_diagram(self):
        path = self.root / "scrambles333.txt"
        raw = b"R x?\n\x00\nnot a scramble\nF2 U R\n"
        path.write_bytes(raw)
        session = self.open_timer()
        self.assertEqual(session.scramble, "F2 U R")
        self.assertEqual(path.read_bytes(), raw)

    def test_settings_corruption_and_busy_controls(self):
        self.preferences.write_bytes(b"invalid\n\xff\n3x3x3=" + b"8" * 5000)
        session = self.open_timer()
        session.configure("4x4x4", True)
        session.edge(0, True, 0)
        with self.assertRaises(ValueError):
            session.configure("3x3x3", False)
        session.cancel()
        self.assertTrue(session.idle)
        resume = self.open_timer()
        self.assertTrue(resume.inspection)
        self.assertEqual(resume.puzzle, "4x4x4")
        self.assertFalse(self.file.exists())
        with self.assertRaises(ValueError):
            resume.configure("../invalid", False)

    def test_history_stats_match_reference_after_every_change(self):
        history = History(self.file)
        values = [1234] * 6 + [5999, 6001, 997, 100, 100, 101, 1002, 6000]
        for count, cs in enumerate(values, 1):
            history.append(cs, "R U")
            for k in (1, 5, 12):
                self.assertEqual(history.records[k], best(values[:count], k))
        history.remove(10)
        del values[10]
        self.assertEqual(history.records, {k: best(values, k) for k in (1, 5, 12)})

    def test_bad_new_reserve_or_full_drive_does_not_mix_puzzles(self):
        game = self.open_timer()
        original = self.preferences.read_bytes()
        (self.root / "scrambles222.txt").write_bytes(b"\x00")
        with self.assertRaises(ValueError), self.assertLogs("scrambles", level="WARNING"):
            game.configure("2x2x2", True)
        with patch("practice.replace_bytes", side_effect=OSError("full")):
            with self.assertRaises(OSError):
                game.configure("5x5x5", True)
            with self.assertRaises(OSError):
                game.skip()
        self.assertEqual(self.preferences.read_bytes(), original)
        self.assertEqual((game.puzzle, game.scramble, game.inspection), ("3x3x3", "R U", False))
        self.assertEqual(game.history.path, self.file)
        game.skip()
        self.assertEqual(game.scramble, "F2 B'")

    def test_damaged_next_reserve_cannot_lose_a_completed_solve(self):
        game = self.open_timer()
        (self.root / "scrambles333.txt").write_bytes(bytes(65))
        with self.assertLogs("scrambles", level="WARNING"):
            for i, pressed in enumerate((True, False, True, False)):
                for pad in (0, 1):
                    game.edge(pad, pressed, i * 1_000_000_000)
            with self.assertLogs("practice"):
                game.flush()
        self.assertTrue(game.idle)
        self.assertEqual(self.file.read_bytes(), b"1.00 - R U\n")
        self.assertIn("saved", game.warning)

    def test_large_history_recovers_only_the_intact_rows(self):
        values = [137 * n % 8000 + 11 for n in range(10_000)]
        data = b"".join(f"{v//100}.{v%100:02d} - U R\n".encode() for v in values)
        self.file.write_bytes(data + bytes(65))
        history = History(self.file)
        self.assertEqual(history.excluded, 1)
        self.assertEqual(len(history.entries), len(values))
        self.assertEqual(history.records, {k: best(values, k) for k in (1, 5, 12)})

    def test_failed_write_does_not_claim_a_save(self):
        session = self.open_timer()
        for i in (0, 1):
            session.edge(i, True, 0)
        for i in (1, 0):
            session.edge(i, False, 100)
        with patch.object(session.history, "append", side_effect=OSError("full")):
            for i in (0, 1):
                session.edge(i, True, 2_000_000_100)
            with self.assertLogs("practice"):
                session.flush()
        self.assertEqual(len(session.history.entries), 0)
        self.assertIn("2.00", session.warning)
        self.assertEqual(session.scramble, "R U")


class EdgeStressTests(unittest.TestCase):
    def test_ten_thousand_with_jitter_inspection_and_duplicate_events(self):
        rng = random.Random(240596)
        clock = 0
        timer = PadTimer()
        for index in range(10_000):
            inspection = index % 3 != 0

            def both(pressed, stamp):
                first = rng.randrange(2)
                timer.edge(first, pressed, stamp - 1, inspection)
                timer.edge(first, pressed, stamp - 1, inspection)
                timer.edge(1 - first, pressed, stamp, inspection)

            both(True, clock + 5)
            clock += 500_000_000
            both(False, clock)
            if inspection:
                if index % 3 == 1:
                    both(True, clock + 500_000_000)
                    clock += 1_000_000_000
                    both(False, clock)
                else:
                    clock += 16_000_000_000
                    timer.advance(clock)
            self.assertEqual(timer.state, "running")
            duration = rng.randrange(1, 180_000_000_000)
            clock += duration
            both(True, clock)
            self.assertEqual(timer.state, "stopped")
            self.assertEqual(timer.result, (duration + 5_000_000) // 10_000_000)
            both(False, clock + 10)
            clock += 100_000_000
            self.assertEqual(timer.state, "idle")
