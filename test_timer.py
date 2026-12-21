"""Headless regression tests. No GPIO, display, network or real solve history."""

import os
import unittest
from concurrent.futures import Future
from io import BytesIO
from unittest.mock import Mock, patch

from imagegen import cube_after, render
from results import best, format_time, parse_time, remove_solve, trimmed
from scrambles import Scrambles, Solver, read_next
from timing import PadEvents, PadTimer


class ResultsTests(unittest.TestCase):
    def test_tied_extremes_remove_exactly_two(self):
        self.assertEqual(trimmed([1000] * 5), 1000)
        self.assertEqual(trimmed([1000, 1000, 1100, 1200, 1200]), 1100)
        self.assertEqual(trimmed([999] * 12), 999)

    def test_numeric_records_across_minutes(self):
        values = list(map(parse_time, ["1:02.25", "10.00", "9.99"]))
        self.assertEqual(values, [6225, 1000, 999])
        self.assertEqual(best(values, 1), 999)
        self.assertEqual(format_time(6225), "1:02.25")
        self.assertEqual(format_time(6000), "1:00.00")
        self.assertEqual(format_time(5999), "59.99")

    def test_empty_and_short_histories(self):
        for n in (1, 5, 12):
            self.assertIsNone(best([], n))
            self.assertIsNone(best([1000] * (n - 1), n))

    def test_best_uses_contiguous_windows(self):
        self.assertEqual(best([2000, 2000, 1000, 1000, 1000, 1000], 5), 1000)
        self.assertIsNone(best([1000, 1000, None, 1000, 1000, 1000], 5))

    def test_delete_only_selected_duplicate_and_preserve_raw_lines(self):
        raw = [b"10.00 - F\r\n", b"10.00 - R\n", b"110.00 - U\n"]
        self.assertEqual(remove_solve(raw, 2, "10.00"), [raw[0], raw[2]])
        for index, expected in [(0, "10.00"), (4, "10.00"), (3, "10.00")]:
            with self.assertRaises(ValueError):
                remove_solve(raw, index, expected)


class TimingTests(unittest.TestCase):
    def test_no_paints_needed_to_stop_and_release_in_either_order(self):
        timer = PadTimer()
        timer.edge(0, True, 0)
        timer.edge(1, True, 1)
        self.assertEqual(timer.state, "armed")
        timer.edge(1, False, 2)
        self.assertEqual(timer.state, "armed")
        timer.edge(0, False, 1_000_000_000)
        self.assertEqual(timer.state, "running")
        timer.edge(1, True, 13_000_000_000)
        timer.edge(0, True, 13_490_000_000)
        self.assertEqual(timer.result, 1249)
        self.assertEqual(timer.state, "stopped")
        timer.edge(0, False, 14_000_000_000)
        self.assertEqual(timer.state, "stopped")
        timer.edge(1, False, 15_000_000_000)
        self.assertEqual(timer.state, "idle")

    def inspection(self):
        timer = PadTimer()
        for pad in (0, 1):
            timer.edge(pad, True, 0)
        for pad in (0, 1):
            timer.edge(pad, False, 0, inspection=True)
        self.assertEqual(timer.state, "inspection")
        return timer

    def test_inspection_second_release_starts_solve(self):
        timer = self.inspection()
        for pad in (0, 1):
            timer.edge(pad, True, 1_000_000_000)
        for pad in (1, 0):
            timer.edge(pad, False, 2_000_000_000)
        self.assertEqual(timer.state, "running")
        self.assertEqual(timer.elapsed(3_000_000_000), 100)

    def test_inspection_timeout_includes_displayed_zero(self):
        timer = self.inspection()
        timer.advance(15_999_999_999)
        self.assertEqual(timer.state, "inspection")
        timer.advance(17_000_000_000)
        self.assertEqual(timer.elapsed(17_000_000_000), 100)

    def test_capture_timestamps_before_gui_drains_queue(self):
        from unittest.mock import Mock

        pads = [Mock(is_pressed=False), Mock(is_pressed=False)]
        events = PadEvents(pads, clock=iter([17, 29]).__next__)
        pads[0].when_pressed()
        pads[1].when_pressed()
        self.assertEqual(list(events.drain()), [(0, True, 17), (1, True, 29)])
        self.assertEqual(list(events.drain()), [])


class ScrambleTests(unittest.TestCase):
    def test_reuse_one_solver_and_release_it_on_close(self):
        child = Mock()
        child.poll.return_value = None
        child.stdout.readline.side_effect = [b"R U\n", b"L D\n"]
        with patch("scrambles.subprocess.Popen", return_value=child) as launch:
            solver = Solver("3x3x3")
            self.assertEqual(solver.next(), "R U")
            self.assertEqual(solver.next(), "L D")
            self.assertEqual(launch.call_count, 1)
            solver.close()
            solver.close()
            child.kill.assert_called_once()
            child.wait.assert_called_once()
            child.stdout.close.assert_called_once()
            with self.assertRaises(RuntimeError):
                solver.next()

    def test_bad_solver_reply_is_discarded_and_next_request_restarts(self):
        first, second = Mock(), Mock()
        first.stdout.readline.return_value = b"incomplete\n"
        second.stdout.readline.return_value = b"U2 F R\n"
        with patch("scrambles.subprocess.Popen", side_effect=[first, second]):
            worker = Solver("3x3x3")
            with self.assertRaises(ValueError):
                worker.next()
            first.kill.assert_called_once()
            self.assertEqual(worker.next(), "U2 F R")
            worker.close()

    def test_switching_puzzle_cancels_the_unused_worker(self):
        pool = Mock()
        pending = Future()
        pool.submit.side_effect = [pending, Future()]
        queue = Scrambles(".", pool, {})
        with patch.object(queue, "buffered", return_value="R"):
            queue.take("4x4x4")
            old = queue.solver
            queue.take("3x3x3")
            self.assertTrue(pending.cancelled())
            self.assertTrue(old.closed)
            self.assertEqual(queue.solver.puzzle, "3x3x3")
            queue.close()

    def test_moves_reset_each_time_and_invert(self):
        solved = cube_after("")
        for face in "ULFRBD":
            self.assertNotEqual(cube_after(face), solved)
            self.assertEqual(cube_after(f"{face} {face}'"), solved)
            self.assertEqual(cube_after(f"{face}2 {face}2"), solved)
        self.assertEqual(render("R U").size, (120, 90))

    def test_reserve_keeps_spacing_used_by_the_original_tk_label(self):
        stream = BytesIO(b"L2 B U2  \r\n")
        self.assertEqual(read_next(stream, 0), ("L2 B U2  ", len(stream.getvalue())))

    def test_offsets_skip_blanks_without_mutating_source(self):
        data = b"R U\r\n\nF B\n"
        stream = BytesIO(data)
        self.assertEqual(read_next(stream, 0), ("R U", 5))
        self.assertEqual(read_next(stream, 5), ("F B", len(data)))
        self.assertEqual(stream.getvalue(), data)

    def test_prefetched_result_and_pending_fallback(self):
        pool = Mock()
        first = Future()
        pool.submit.side_effect = [first, Future()]
        queue = Scrambles(".", pool, {})
        with patch.object(queue, "buffered", return_value="R") as buffered:
            self.assertEqual(queue.take("3x3x3"), "R")
            self.assertEqual(queue.take("3x3x3"), "R")
            self.assertEqual(pool.submit.call_count, 1)
            first.set_result("B U")
            self.assertEqual(queue.take("3x3x3"), "B U")
            self.assertEqual(buffered.call_count, 2)

    def test_corrupted_rows_are_skipped_without_editing_the_reserve(self):
        raw = b"\x00R U\nF R\n"
        stream = BytesIO(raw)
        self.assertEqual(read_next(stream, 0), ("F R", len(raw)))
        self.assertEqual(stream.getvalue(), raw)

    @unittest.skipUnless(os.environ.get("PIMAT_TEST_LIVE") == "1", "opt in to live scrambles")
    def test_live_scrambles(self):
        from contextlib import closing
        from scrambles import Solver, valid_moves
        from practice import PUZZLES

        for puzzle in PUZZLES:
            with closing(Solver(puzzle)) as solver:
                for _ in range(2):
                    value = solver.next()
                    self.assertTrue(valid_moves(value, puzzle), puzzle)
                    if int(puzzle[0]) >= 5:
                        self.assertEqual(len(value.split()), (int(puzzle[0]) - 2) * 20)


class IntegrationTests(unittest.TestCase):
    def test_shutdown_waits_for_confirmed_solves_before_requesting_poweroff(self):
        from tempfile import TemporaryDirectory

        from practice import Practice
        from timer import Stopwatch

        with TemporaryDirectory() as temp, patch("timer.call") as power:
            game = Stopwatch.__new__(Stopwatch)
            game.keyboard = False
            game.session = Practice(temp, live=False)
            moves = game.session.scramble
            observed = []

            def at_poweroff(command):
                self.assertFalse(game.session.saving)
                observed.append(game.session.history.path.read_bytes())

            power.side_effect = at_poweroff
            try:
                for i, down in enumerate((True, False, True, False)):
                    for pad in (0, 1):
                        game.session.edge(pad, down, i * 1_230_000_000)
                self.assertTrue(game.session.saving)
                game.shutdown()
            finally:
                game.session.close()
            power.assert_called_once_with(["systemctl", "poweroff"])
            self.assertEqual(observed, [f"1.23 - {moves}\n".encode()])

    def test_delayed_gui_saves_timestamped_solve_and_original_scramble(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from practice import Practice
        from timer import Stopwatch

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scrambles333.txt").write_text("R U R'\nF B\n")
            game = Stopwatch.__new__(Stopwatch)
            game.session = Practice(root, root, live=False)
            game.on_timer = True
            game.events = Mock()
            game.events.drain.return_value = [
                (0, True, 0),
                (1, True, 1),
                (0, False, 2),
                (1, False, 1_000_000_000),
                (0, True, 13_000_000_000),
                (1, True, 13_490_000_000),
                (0, False, 14_000_000_000),
                (1, False, 15_000_000_000),
            ]
            game.root = Mock()
            game.display = Mock()
            game.display.cget.return_value = "12.00"
            game.refresh = Mock()
            game.update_averages = Mock()
            game._pending_menu = None
            try:
                game.check_input()
            finally:
                game.session.close()
            self.assertEqual(game.session.history.path.read_bytes(), b"12.49 - R U R'\n")
            game.display.cget.assert_not_called()
            self.assertEqual(game.session.scramble, "F B")
            self.assertEqual(game.session.history.entries[0].value, 1249)
            game.root.after.assert_called_once()

    def test_keyboard_ignores_repeats_and_handles_focus_loss(self):
        from timing import KeyboardEvents

        ticks = iter((5, 10, 15, 20))
        keys = KeyboardEvents(clock=ticks.__next__)
        keys.press("F")
        keys.press("f")
        keys.press("x")
        keys.press("J")
        keys.release("f")
        self.assertEqual(list(keys.drain()), [(0, True, 5), (1, True, 10), (0, False, 15)])
        keys.clear()
        keys.release("j")
        self.assertEqual(list(keys.drain()), [])
        keys.press("j")
        self.assertEqual(list(keys.drain()), [(1, True, 20)])

    def test_inspection_expiry_with_hands_down_does_not_save_a_zero(self):
        timer = PadTimer()
        for pressed in [True, False, True]:
            for pad in (0, 1):
                timer.edge(pad, pressed, 0, inspection=True)
        timer.advance(17_000_000_000)
        self.assertNotEqual(timer.state, "stopped")
        for pad in (0, 1):
            timer.edge(pad, False, 18_000_000_000)
        self.assertEqual(timer.state, "running")


class InstallTests(unittest.TestCase):
    def test_installer_targets_fork_without_global_changes(self):
        from pathlib import Path

        root = Path(__file__).parent
        wrapper = (root / "install.sh").read_text()
        self.assertIn('exec python3 -B "$here/install.py" "$@"', wrapper)
        install = wrapper + (root / "install.py").read_text() + (root / "installation.py").read_text()
        self.assertIn("github.com/jnguyen1098/PiMatTimer", install)
        self.assertIn("venv", install)
        for unwanted in (
            "--break-system-packages",
            "config --global",
            "sudo reboot",
            "/home/pi/",
            "LCD35-show",
        ):
            self.assertNotIn(unwanted, install)
        self.assertIn(
            "https://github.com/mrusse/pyTwistyScrambler", (root / ".gitmodules").read_text()
        )

    def test_original_export_page(self):
        from webserver import server

        with server.app.test_client() as client:
            page = client.get("/").get_data(as_text=True)
            self.assertIn("<title>CubeTimer!</title>", page)
            self.assertIn("<h1>PiMat Webserver</h1>", page)
            self.assertEqual(page.count("<br>"), 10)
            self.assertEqual(page.count("<button"), 8)
            self.assertEqual(client.get("/shutdown").status_code, 405)
            with patch.dict(server.app.config, SERVER=Mock()) as config:
                self.assertEqual(client.post("/shutdown").get_data(as_text=True), "Shutting down...")
                config["SERVER"].shutdown.assert_called_once()

    def test_solve_download_resolves_relative_to_app(self):
        from pathlib import Path

        from webserver import server

        with (
            patch.object(server, "send_file", return_value="download") as send,
            server.app.test_client() as client,
        ):
            for n in range(2, 8):
                filename = f"solves{n}x{n}x{n}.txt"
                self.assertEqual(client.get("/" + filename).status_code, 200)
                self.assertEqual(
                    Path(send.call_args.args[0]), Path(__file__).parent / "solves" / filename
                )

    def test_connected_gear_menu_has_the_original_two_line_export_address(self):
        from timer import Stopwatch

        game = Stopwatch.__new__(Stopwatch)
        game.ipLabel = Mock()
        game.session = Mock(solves="active-session")
        with patch("timer.socket.socket") as sock, patch("timer.server.start") as start:
            sock.return_value.__enter__.return_value.getsockname.return_value = ("192.0.2.10", 0)
            game.connect_webserver(False)
            start.assert_called_once_with("192.0.2.10", "active-session")
        game.ipLabel.config.assert_called_with(
            text="Visit http://192.0.2.10:8080\non your PC to export your solves"
        )

    def test_busy_export_port_keeps_timer_running(self):
        from timer import Stopwatch

        game = Stopwatch.__new__(Stopwatch)
        game.ipLabel = Mock()
        game.session = Mock(solves="active-session")
        with (
            patch("timer.socket.socket"),
            patch("timer.server.make_server", side_effect=SystemExit(1)),
        ):
            game.connect_webserver(False)
        game.ipLabel.config.assert_called_with(text="No internet connection")

    def test_live_failure_falls_back(self):
        pending = Future()
        pending.set_exception(RuntimeError("unavailable"))
        reserve = Scrambles(".", Mock(), {})
        reserve.solver = Solver("2x2x2")
        reserve.pending = pending
        with patch.object(reserve, "buffered", return_value="R F"), self.assertLogs("scrambles"):
            self.assertEqual(reserve.take("2x2x2"), "R F")
