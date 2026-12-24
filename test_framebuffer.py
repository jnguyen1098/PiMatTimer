"""The normal test suite never opens a framebuffer, even on a Pi."""

import struct
import unittest
from threading import Event
from unittest.mock import Mock

from PIL import Image

from framebuffer import Mirror, Renderer, check_format, rgb565


def frame():
    return Image.new("RGB", (480, 320), "#bfbfbf")


class DisplayCopyTests(unittest.TestCase):
    def test_copy_repairs_only_overwritten_rows_even_while_tk_is_idle(self):
        from framebuffer import LENGTH, STRIDE

        memory = bytearray(LENGTH)
        rows = []

        def write(offset, data):
            rows.append((offset // STRIDE, len(data) // STRIDE))
            memory[offset : offset + len(data)] = data

        renderer = Renderer(write, read=lambda: bytes(memory))
        image = frame()
        renderer.present(image)
        self.assertFalse(renderer.present(image))
        for top in (0, 64, 312):
            for y in range(top, top + 8):
                memory[y * STRIDE : y * STRIDE + 16] = bytes(16)
            self.assertTrue(renderer.present(image))
            self.assertTrue(renderer.corrected)
            self.assertEqual(rows[-1], (top, 8))
            self.assertEqual(memory, rgb565(image))
            self.assertFalse(renderer.present(image))
            self.assertFalse(renderer.corrected)
        self.assertEqual(len(rows), 4)
        memory[0] ^= 1
        image.putpixel((120, 135), (0, 0, 0))
        self.assertTrue(renderer.present(image))
        self.assertEqual(rows[-2:], [(135, 1), (0, 1)])
        self.assertEqual(memory, rgb565(image))

    def test_one_repair_per_poll_and_full_redraw_after_a_bad_read(self):
        from framebuffer import LENGTH

        write = Mock()
        image = frame()
        read = Mock(side_effect=[bytes(LENGTH), b"", rgb565(image)])
        renderer = Renderer(write, read=read)
        self.assertTrue(renderer.present(image))
        self.assertEqual(write.call_count, 2, "Never spin against another display writer")
        self.assertEqual(read.call_count, 1)
        with self.assertRaisesRegex(ValueError, "reading"):
            renderer.present(image)
        self.assertTrue(renderer.present(image))
        write.assert_called_with(0, rgb565(image))
        self.assertEqual(write.call_count, 3)

    def test_565_channels_are_little_endian_and_truncate_low_bits(self):
        pixels = [(i, (255 - i), (i * 17) & 255) for i in range(256)]
        pixels += [(255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 0, 0), (255, 255, 255)]
        im = Image.new("RGB", (len(pixels), 1))
        im.putdata(pixels)
        expected = b"".join(
            struct.pack("<H", (r // 8) * 2048 + (g // 4) * 32 + b // 8) for r, g, b in pixels
        )
        self.assertEqual(rgb565(im), expected)

    def test_dirty_band_uses_the_previous_completed_frame(self):
        writes = []
        memory = bytearray(307200)

        def copy(offset, data):
            writes.append((offset, len(data)))
            memory[offset : offset + len(data)] = data

        sink = Renderer(copy)
        image = frame()
        self.assertTrue(sink.present(image))
        self.assertFalse(sink.present(image.copy()))
        for x, y in [(166, 126), (267, 178)]:
            image.putpixel((x, y), (0, 0, 0))
        self.assertTrue(sink.present(image))
        self.assertEqual(memory, rgb565(image))
        self.assertEqual(writes, [(0, 307200), (126 * 960, 53 * 960)])
        # Erase the old digit as well as painting the new one, including changes at both edges.
        self.assertTrue(sink.present(frame()))
        self.assertEqual(memory, rgb565(frame()))
        for x, y in [(0, 0), (479, 319)]:
            image.putpixel((x, y), (255, 0, 0))
        self.assertTrue(sink.present(image))
        self.assertEqual(writes[-1], (0, len(memory)))
        self.assertEqual(memory, rgb565(image))

    def test_same_frames_for_full_copy_control_and_explicit_refresh(self):
        copy = Mock()
        sink = Renderer(copy, partial=False)
        a = frame()
        sink.present(a)
        self.assertFalse(sink.present(a))
        a.putpixel((0, 142), (0, 128, 0))
        sink.present(a)
        self.assertEqual(copy.call_count, 2)
        copy.assert_called_with(0, rgb565(a))

    def test_partial_failure_cannot_turn_the_next_frame_into_a_false_noop(self):
        copy = Mock(side_effect=[None, OSError("failed sync"), None])
        sink = Renderer(copy)
        sink.present(frame())
        modified = frame()
        modified.putpixel((140, 145), (255, 0, 0))
        with self.assertRaisesRegex(OSError, "failed sync"):
            sink.present(modified)
        self.assertTrue(sink.present(frame()))
        copy.assert_called_with(0, rgb565(frame()))

    def test_center_first_finishes_every_changed_row_before_next_frame(self):
        memory = bytearray(307200)
        writes = []

        def write(offset, data):
            memory[offset : offset + len(data)] = data
            writes.append((offset // 960, len(data) // 960))

        renderer = Renderer(write)
        image = frame()
        renderer.present(image)
        for start, end in [(9, 25), (34, 50), (126, 179), (198, 211), (219, 311)]:
            image.paste("red", (75, start, 405, end))
        renderer.present(image)
        self.assertEqual(writes, [(0, 320), (126, 53), (9, 41), (198, 113)])
        self.assertEqual(bytes(memory), rgb565(image))
        self.assertFalse(renderer.present(image))
        image.paste("red", (0, 0, 1, 320))
        renderer.present(image)
        self.assertEqual(writes[-1], (0, 320))
        self.assertEqual(bytes(memory), rgb565(image))

    def test_split_write_failure_requires_an_entire_repair(self):
        sink = Mock(side_effect=[None, None, OSError("error on second strip"), None])
        renderer = Renderer(sink)
        image = frame()
        renderer.present(image)
        for y in (0, 160, 319):
            image.putpixel((0, y), (0, 128, 0))
        with self.assertRaisesRegex(OSError, "second strip"):
            renderer.present(image)
        renderer.present(image)
        sink.assert_called_with(0, rgb565(image))

    def test_each_pixel_survives_sparse_changes_and_unrelated_edges(self):
        from random import Random

        from framebuffer import mapped_output

        rng = Random(4820)
        memory = bytearray(307200)
        with mapped_output(memory, lambda: None) as write:
            renderer = Renderer(write)
            image = frame()
            for _ in range(75):
                for _ in range(rng.randrange(1, 14)):
                    xy = rng.randrange(480), rng.randrange(320)
                    image.putpixel(xy, tuple(rng.randrange(256) for _ in range(3)))
                renderer.present(image)
                self.assertEqual(bytes(memory), rgb565(image))

    def test_wrong_capture_is_never_cropped_or_scaled(self):
        copy = Mock()
        sink = Renderer(copy)
        for image in (Image.new("RGB", (320, 480)), Image.new("RGB", (1920, 1080))):
            with self.assertRaises(ValueError):
                sink.present(image)
        copy.assert_not_called()

    def test_reject_incompatible_device_before_writing(self):
        fields = [480, 320, 480, 320, 0, 0, 16, 0, 11, 5, 0, 5, 6, 0, 0, 5, 0, 0, 0, 0]

        def packed(values):
            return struct.pack("=20I", *values) + bytes(80)

        check_format(packed(fields), 960)
        for pos in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 14, 15, 18):
            broken = fields.copy()
            broken[pos] += 1
            with self.subTest(field=pos), self.assertRaises(ValueError):
                check_format(packed(broken), 960)
        with self.assertRaises(ValueError):
            check_format(packed(fields), 1024)


class WorkerTests(unittest.TestCase):
    def test_slow_panel_never_queues_stale_software_frames(self):
        entered, release, second = Event(), Event(), Event()
        current = [frame()]
        received = []

        def slow_write(offset, data):
            received.append((offset, data))
            if len(received) == 1:
                entered.set()
                if not release.wait(5):
                    raise TimeoutError("presentation blocked new frames")
            else:
                second.set()

        with Mirror(Renderer(slow_write), lambda: current[0].copy()) as mirror:
            try:
                self.assertTrue(entered.wait(2))
                for i in range(1, 100):
                    current[0] = Image.new("RGB", (480, 320), (i, 0, 0))
                    mirror.notify()
            finally:
                release.set()
            self.assertTrue(second.wait(2))
            mirror.check()
        self.assertEqual(len(received), 2)
        self.assertEqual(received[-1], (0, rgb565(current[0])))

    def test_worker_failure_reaches_the_owner_and_does_not_spin(self):
        seen = Event()

        def fail():
            seen.set()
            raise OSError("LCD gone")

        grab = Mock(side_effect=fail)
        with self.assertRaisesRegex(RuntimeError, "LCD gone"):
            with Mirror(Renderer(Mock()), grab):
                self.assertTrue(seen.wait(2))
        self.assertEqual(grab.call_count, 1)


class AttachmentTests(unittest.TestCase):
    def test_termination_exits_via_tk_and_restores_the_previous_display(self):
        import signal
        from contextlib import contextmanager
        from unittest.mock import patch

        from framebuffer import LENGTH, mapped_output, run_panel

        app = Mock(panel=None)
        original = bytes([37]) * LENGTH
        memory = bytearray(original)
        written = Event()
        previous = object()

        @contextmanager
        def buffer():
            with mapped_output(memory, written.set) as write:
                yield write, lambda: bytes(memory)

        def loop():
            self.assertTrue(written.wait(5))
            self.assertNotEqual(memory, original)
            # Use the installed callback, never signal the test runner.
            self.assertTrue(install.called)
            handler = install.call_args.args[1]
            handler(signal.SIGTERM, None)
            app.root.quit.assert_not_called()
            app.root.after.call_args.args[1]()
            app.root.quit.assert_called_once_with()

        app.root.mainloop.side_effect = loop
        with (
            patch("framebuffer.panel_buffer", buffer),
            patch("signal.signal", return_value=previous) as install,
            patch.dict("os.environ", {"DISPLAY": ":99"}),
            patch("PIL.ImageGrab.grab", side_effect=lambda **kwargs: frame()),
        ):
            run_panel(lambda **kwargs: app)
        self.assertEqual(install.call_count, 2)
        install.assert_called_with(signal.SIGTERM, previous)
        app.exit.assert_called_once_with()
        self.assertIsNone(app.panel)
        self.assertEqual(memory, original)

    def test_close_can_race_panel_failure_without_closing_the_session_twice(self):
        from timer import Stopwatch

        app = Stopwatch.__new__(Stopwatch)
        app.root = Mock()
        app._tick = "after#1"
        app.events = Mock(pads=[Mock(), Mock()])
        app.session = Mock()
        app.exit()
        app.exit()
        app.root.destroy.assert_called_once_with()
        app.session.close.assert_called_once_with()
        for pad in app.events.pads:
            pad.close.assert_called_once_with()

    def test_session_drains_even_if_the_display_is_already_gone(self):
        from tkinter import TclError

        from timer import Stopwatch

        app = Stopwatch.__new__(Stopwatch)
        app.root = Mock()
        app.root.destroy.side_effect = TclError("display gone")
        app._tick = "after#1"
        app.events = Mock(pads=[Mock(), Mock()])
        app.session = Mock()
        with self.assertRaisesRegex(TclError, "display gone"):
            app.exit()
        app.exit()
        app.session.close.assert_called_once_with()
        for pad in app.events.pads:
            pad.close.assert_called_once_with()

    def test_reject_wrong_x_display_before_opening_the_wired_session(self):
        from contextlib import nullcontext
        from unittest.mock import patch

        from framebuffer import run_panel

        start = Mock(side_effect=AssertionError("opened GPIO and user session"))
        write = Mock()
        for image in (Image.new("RGB", (481, 320)), Image.new("L", (480, 320))):
            with (
                self.subTest(size=image.size, mode=image.mode),
                patch("framebuffer.panel_buffer", return_value=nullcontext((write, Mock()))),
                patch("framebuffer.capture", return_value=image),
                self.assertRaisesRegex(ValueError, "480x320"),
            ):
                run_panel(start)
        start.assert_not_called()
        write.assert_not_called()

    def test_attach_only_for_context_and_stop_on_error(self):
        from framebuffer import mirror_app

        app = Mock(panel=None)
        app.root.after.return_value = 3
        ready = Event()

        def fail(offset, data):
            ready.set()
            raise OSError("broken display")

        with self.assertRaisesRegex(RuntimeError, "broken display"):
            with mirror_app(app, Renderer(fail), grab=frame) as worker:
                self.assertIs(app.panel, worker)
                self.assertTrue(ready.wait(2))
                worker._thread.join(2)
                app.root.after.call_args.args[1]()
                app.root.quit.assert_called_once_with()
        self.assertIsNone(app.panel)

    def test_benchmark_is_separate_from_read_only_probe_and_verify(self):
        from unittest.mock import patch

        import manage

        with (
            patch("workbench.benchmark_panel", return_value=0) as run,
            patch("manage.subprocess.run") as probe,
        ):
            probe.return_value.returncode = 0
            self.assertEqual(manage.main(["panel", "pi"]), 0)
            probe.assert_called_once()
            run.assert_not_called()
            self.assertEqual(manage.main(["panel", "benchmark"]), 0)
            run.assert_called_once_with(manage.ssh_options("pimat4.local", None), "pimat4.local")
            run.reset_mock()
            self.assertEqual(manage.main(["panel", "record"]), 0)
            run.assert_called_once_with(
                manage.ssh_options("pimat4.local", None), "pimat4.local", record=True
            )
            probe.assert_called_once()
            with self.assertRaises(ValueError):
                manage.main(["panel", "benchmark", "pi", "bad-ip"])
            self.assertEqual(run.call_count, 1)


class MeasurementTests(unittest.TestCase):
    def test_collect_only_received_pad_timestamps_without_changing_the_queue(self):
        from panel_lab import received_pads
        from timing import PadEvents

        events = PadEvents([], clock=iter([1_012, 1_150, 3_000]).__next__)
        events.capture(0, True)
        with self.assertRaisesRegex(ValueError, "abort"):
            with received_pads(events, 1_000) as reads:
                events.capture(1, True)
                self.assertEqual(list(events.drain()), [(0, True, 1_012), (1, True, 1_150)])
                self.assertEqual(list(events.drain()), [])
                raise ValueError("abort")
        events.capture(0, False)
        self.assertEqual(list(events.drain()), [(0, False, 3_000)])
        self.assertEqual(reads, [(0, True, 12), (1, True, 150)])

    def test_pin_time_to_received_edges_and_reopen_the_disposable_solve(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace

        from panel_lab import verify_solve
        from practice import History

        def edges(elapsed):
            # Second release starts. The following second press stops.
            samples = [10, 20, 30, 40, 50, elapsed + 40, elapsed + 50, elapsed + 60]
            return [(i % 2, (i // 2) % 2 == 0, ns) for i, ns in enumerate(samples)]

        with TemporaryDirectory() as tmp:
            history = History(Path(tmp) / "solves.txt")
            history.append(362, "U R")
            timer = SimpleNamespace(result=362)
            app = SimpleNamespace(
                last_result="3.62",
                display={"text": "3.62"},
                session=SimpleNamespace(history=history, timer=timer),
            )
            received = edges(3_615_000_000)
            self.assertEqual(verify_solve(app, received), 3_615_000_000)
            for bad in (received[:-1], received[::-1], edges(3_614_999_999)):
                with self.assertRaises(ValueError):
                    verify_solve(app, bad)
            app.display["text"] = "3.61"
            with self.assertRaises(ValueError):
                verify_solve(app, received)
            app.display["text"] = "3.62"
            app.last_result = "3.61"
            with self.assertRaises(ValueError):
                verify_solve(app, received)
            app.last_result = "3.62"
            timer.result = 361
            with self.assertRaises(ValueError):
                verify_solve(app, received)
            timer.result = 362
            history.path.write_bytes(b"3.61 - U R\n")
            with self.assertRaises(ValueError):
                verify_solve(app, received)

    def test_repair_crossing_digits_is_not_a_new_solve_reading(self):
        from unittest.mock import patch

        import panel_lab
        from framebuffer import LENGTH, STRIDE

        memory = bytearray(LENGTH)

        def write(offset, data):
            memory[offset : offset + len(data)] = data

        image = frame()
        image.paste("red", panel_lab.DIGITS)
        with (
            patch.object(panel_lab, "counter", side_effect=range(10)),
            patch.object(panel_lab, "capture", return_value=image),
        ):
            trace = panel_lab.Trace(write, "center", read=lambda: bytes(memory), record=True)
            trace.present(trace.grab())
            memory[130 * STRIDE] ^= 1
            trace.present(trace.grab())
            trace.present(trace.grab())
        self.assertEqual(len(trace.rows), 2)
        self.assertEqual(trace.rows[0]["digit"], "red")
        self.assertTrue(trace.rows[1]["repair"])
        self.assertIsNone(trace.rows[1]["digit"])
        self.assertIsNone(trace.rows[1]["pixels"])
        self.assertEqual(len(trace.frames), 2)
        self.assertEqual(trace.frames[1][0], rgb565(image))

    def test_recording_reads_the_actual_buffer_and_preserves_each_snapshot(self):
        import base64
        import hashlib
        import zlib

        from framebuffer import LENGTH
        from panel_lab import encode_frames

        first = b"\x1f\x00" * (LENGTH // 2)
        second = bytearray(first)
        second[12:14] = b"\xff\xff"  # A console write outside the intended change.
        second[960:1920] = b"\x00\xf8" * 480
        observations = [(first, 0, first), (bytes(second), 960, second[960:1920])]
        rows: list[dict] = [{}, {}]
        stream = encode_frames(rows, observations)
        raw = zlib.decompress(base64.b64decode(stream, validate=True))
        self.assertEqual(len(raw), 2 * LENGTH)
        self.assertEqual(raw[:LENGTH], first)
        self.assertEqual(bytes(a ^ b for a, b in zip(raw[:LENGTH], raw[LENGTH:])), second)
        self.assertEqual(rows[1]["frame_sha256"], hashlib.sha256(second).hexdigest())
        self.assertNotEqual(rows[1]["expected_sha256"], rows[1]["frame_sha256"])
        self.assertEqual(rows[1]["diff_box"], [6, 0, 6, 0])
        self.assertEqual(rows[0]["diff_pixels"], 0)
        for incomplete in (observations[:1], [observations[0], (b"", 960, b"x")]):
            with self.assertRaises(ValueError):
                encode_frames([{}, {}], incomplete)

    def test_benchmark_never_records_until_requested(self):
        from contextlib import nullcontext
        from unittest.mock import patch

        import panel_lab

        read, write = Mock(), Mock()

        reader = read

        def run(writer, method, duration, *, read, record=False):
            self.assertIs(writer, write)
            self.assertIs(read, reader)
            self.assertIs(record, recording)
            return dict(
                method=method, fps=20, run_bytes=1, run_flush_ms=2, stop_ms=3, stop_complete_ms=4
            )

        with (
            patch.dict("os.environ", PIMAT_TEST_DISPLAY="1"),
            patch.object(
                panel_lab, "panel", return_value={"framebuffers": {"fb0": {}}, "spi": {"spi0.0": {}}}
            ),
            patch.object(panel_lab, "select_panel", return_value="fb0"),
            patch.object(panel_lab, "firmware", return_value="core_freq_fixed=0"),
            patch.object(panel_lab, "check_board", return_value={}),
            patch.object(panel_lab, "panel_buffer", return_value=nullcontext((write, read))),
            patch.object(panel_lab, "trial", side_effect=run),
        ):
            for recording in (False, True):
                result = panel_lab.benchmark(record=recording)
                methods = [t["method"] for t in result["trials"]]
                expected = ["full", "bands", "center"]
                self.assertEqual(methods, ["full", "center"] if recording else expected + expected[::-1])
        write.assert_not_called()
        read.assert_not_called()

    def test_count_distinct_running_frames_only_within_the_solve(self):
        from panel_lab import summarize

        def row(start, end, digit, identity, size):
            return dict(
                start_ms=start,
                done_ms=end,
                digit=digit,
                pixels=identity,
                spi_bytes=size,
                flush_ms=end - start,
                capture_ms=1,
            )

        rows = [
            row(0, 15, "black", "idle", 307222),
            row(20, 90, "green", "armed", 307222),
            row(95, 130, "black", "stale", 307222),
            row(110, 146, "black", "run1", 54742),
            row(165, 197, "black", "run1", 54742),
            row(250, 292, "black", "run2", 54742),
            row(295, 340, "black", "late", 54742),
            row(345, 471, "red", "stop", 307222),
            row(480, 590, "black", "idle2", 307222),
        ]
        edges = {"armed": 19, "running": 100, "stopped": 300, "idle": 478}
        result = summarize(rows, edges)
        self.assertEqual(result["updates"], 2)
        self.assertEqual(result["fps"], 10)
        self.assertEqual(result["stop_ms"], 171)
        self.assertEqual(result["run_bytes"], 54742)
        self.assertEqual(result["arm_ms"], 71)
        self.assertEqual(result["first_ms"], 46)
        for miss in ("red", "green", "black"):
            with self.subTest(missing=miss), self.assertRaises(ValueError):
                summarize([r for r in rows if r["digit"] != miss], edges)
        with self.assertRaises(ValueError):
            summarize([{**r, "spi_bytes": 0} for r in rows], edges)

    def test_report_distinguishes_first_complete_digits_from_last_strip(self):
        from panel_lab import summarize

        rows = [
            dict(
                start_ms=start,
                done_ms=done,
                digit=color,
                pixels=i,
                spi_bytes=54742,
                flush_ms=20,
                capture_ms=2,
            )
            for i, (start, done, color) in enumerate(
                [
                    (5, 25, "green"),
                    (5, 80, "green"),
                    (100, 120, "black"),
                    (300, 320, "red"),
                    (300, 360, "red"),
                    (300, 430, "red"),
                    (500, 525, "black"),
                ]
            )
        ]
        edges = {"armed": 1, "running": 90, "stopped": 290, "idle": 490}
        result = summarize(rows, edges)
        self.assertEqual(result["stop_ms"], 30)
        self.assertEqual(result["stop_complete_ms"], 140)
        self.assertEqual(result["arm_ms"], 24)
        self.assertEqual(result["arm_complete_ms"], 79)

    def test_require_actual_digit_pixels_inside_the_timer(self):
        from panel_lab import digit

        image = frame()
        image.paste("red", (0, 0, 150, 100))
        self.assertIsNone(digit(image))
        for color in ("red", "black", "green"):
            image.paste(color, (150, 140, 275, 150))
            self.assertEqual(digit(image), color)


class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.report: dict = {
            "device": "Raspberry Pi 4 Model B Rev 1.1",
            "power": {"now": [], "since_boot": []},
            "copy_processes": [],
            "spi": {"spi0.0": {"driver": "fb_ili9486"}},
            "framebuffers": {
                "fb0": {"driver": "vc4drmfb", "bpp": 32, "virtual_size": [480, 320]},
                "fb1": {"driver": "fb_ili9486", "bpp": 16, "virtual_size": [480, 320]},
            },
        }

    def test_select_only_the_unique_supported_panel(self):
        from framebuffer import select_panel

        self.assertEqual(select_panel(self.report), "fb1")
        change: dict
        for change in (
            {"device": "Raspberry Pi 3 Model B Plus Rev 1.3"},
            {"copy_processes": ["fbcp"]},
            {"spi": {"spi0.1": {"driver": "ads7846"}}},
            {"power": {"now": ["Undervoltage"], "since_boot": []}},
            {"framebuffers": {}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                select_panel({**self.report, **change})
        fbs = self.report["framebuffers"]
        fbs["fb2"] = fbs["fb1"].copy()
        with self.assertRaises(ValueError):
            select_panel(self.report)
        fbs.pop("fb2")
        for bad in (dict(virtual_size=[320, 480]), dict(bpp=32), dict(driver="vc4drmfb")):
            with self.assertRaises(ValueError):
                select_panel({**self.report, "framebuffers": {"fb1": {**fbs["fb1"], **bad}}})

    def test_exact_rows_and_previous_screen_restored_even_on_error(self):
        from framebuffer import mapped_output

        original = bytes(range(256)) * 1200
        memory = bytearray(original)
        flush = Mock()
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            with mapped_output(memory, flush) as write:
                self.assertEqual(flush.call_count, 0)
                for offset, size in [(-960, 960), (42, 960), (0, 4), (307200, 960), (0, 0)]:
                    with self.assertRaises(ValueError):
                        write(offset, bytes(size))
                self.assertEqual(memory, original)
                self.assertEqual(flush.call_count, 0)
                write(960, bytes(1920))
                self.assertEqual(memory[:960], original[:960])
                self.assertEqual(memory[960:2880], bytes(1920))
                self.assertEqual(memory[2880:], original[2880:])
                flush.assert_called_once_with()
                raise RuntimeError("interrupted")
        self.assertEqual(memory, original)
        self.assertEqual(flush.call_count, 2)

    def test_exit_before_first_frame_does_not_write(self):
        from framebuffer import mapped_output

        flush = Mock()
        with mapped_output(bytearray(307200), flush):
            pass
        flush.assert_not_called()
