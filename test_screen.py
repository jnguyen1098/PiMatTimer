"""Mini-screen checks use a private Xvfb server and disposable mock pads."""

import base64
import os
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from PIL import Image

from miniscreen import check_layout
from preview import FILES, write_report
from screen_live import create_app
from test_display import release_tk_windows


class ScreenChecks(unittest.TestCase):
    def test_offscreen_and_overlapping_widgets_are_failures(self):
        self.assertFalse(check_layout({"digits": (145, 101, 190, 92)}, timer=True))
        issues = check_layout({"digits": (384, 260, 192, 92)}, timer=True)
        self.assertTrue(any("outside" in x for x in issues))
        self.assertTrue(any("centre" in x for x in issues))
        self.assertTrue(check_layout({"pad": (2, 10, 90, 30), "net": (50, 24, 50, 40)}))
        self.assertFalse(check_layout({"a": (0, 0, 100, 30), "b": (100, 0, 30, 30)}))
        self.assertTrue(check_layout({}, timer=True))

    def test_pixel_check_detects_a_single_changed_pixel_and_missing_frames(self):
        from unittest.mock import patch

        from miniscreen import compare_original

        original = Image.new("RGB", (480, 320), "#bfbfbf")
        changed = original.copy()
        changed.putpixel((8, 17), (191, 191, 190))
        data = BytesIO()
        changed.save(data, "PNG")
        frame: dict = dict(name="idle", png=base64.b64encode(data.getvalue()), issues=[])
        with patch("benchmark.original_screens", return_value={"idle": original}):
            compare_original([frame])
            self.assertIn("(8, 17, 9, 18)", frame["issues"][0])
            with self.assertRaises(AssertionError):
                compare_original([])

    def test_exact_comparison_records_zero_and_rejects_a_short_frame(self):
        from unittest.mock import patch

        from miniscreen import compare_original

        original = Image.new("RGB", (480, 320), "white")

        def capture(image):
            data = BytesIO()
            image.save(data, "PNG")
            return dict(name="idle", png=base64.b64encode(data.getvalue()), issues=[])

        with patch("benchmark.original_screens", return_value={"idle": original}):
            full = capture(original)
            compare_original([full])
            self.assertEqual(full["changed_pixels"], 0)
            self.assertEqual(full["issues"], [])
            # ImageChops alone compares just the common rectangle.
            short = capture(original.crop((0, 0, 479, 320)))
            with self.assertRaisesRegex(AssertionError, "size"):
                compare_original([short])
            self.assertNotIn("changed_pixels", short)

    def test_only_replay_accepts_a_frame_without_a_reference_check(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            data = BytesIO()
            Image.new("RGB", (480, 320), "white").save(data, "PNG")
            frame = dict(name="idle", title="Idle", png=base64.b64encode(data.getvalue()).decode())
            self.assertEqual(write_report(out, [{**frame, "issues": []}], "abc", replay=True), 0)
            self.assertIn("No historical", (out / "replay.html").read_text(encoding="utf-8"))
            self.assertEqual(write_report(out, [{**frame, "issues": []}], "abc"), 1)
            self.assertIn("Missing pixel comparison", (out / "index.html").read_text(encoding="utf-8"))
            self.assertEqual(write_report(out, [{**frame, "issues": [], "changed_pixels": 1}], "abc"), 1)

    def test_review_is_self_contained_and_preserves_native_pixels(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            png = BytesIO()
            Image.new("RGB", (480, 320), "#142223").save(png, format="PNG")
            image = base64.b64encode(png.getvalue()).decode()
            frames = [
                dict(
                    name="timing",
                    title="Timer <running>",
                    png=image,
                    state="running",
                    issues=["digits outside screen"],
                    changed_pixels=0,
                )
            ]
            self.assertEqual(write_report(out, frames, "123456789abc"), 1)
            self.assertEqual((out / "timing.png").read_bytes(), png.getvalue())
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn("Timer &lt;running&gt;", html)
            self.assertIn("data:image/png;base64," + image, html)
            self.assertIn("digits outside screen", html)
            self.assertNotIn("https://", html)
            frames[0]["issues"] = []
            self.assertEqual(write_report(out, frames, "223456789abc"), 0)
            self.assertIn(
                "digits outside screen", (out / "last-failure.html").read_text(encoding="utf-8")
            )

    def test_only_panel_live_requests_a_display_from_the_preview(self):
        from unittest.mock import patch

        from manage import main, ssh_options

        with patch("preview.run", return_value=0) as run:
            for args, mode in [
                (["screen"], "screen"),
                (["preview"], "preview"),
                (["panel", "live"], "panel"),
            ]:
                self.assertEqual(main(args), 0)
                run.assert_called_with(mode, ssh_options("pimat4.local", None), "pimat4.local")
            with self.assertRaises(ValueError):
                main(["panel", "live", "pi", "not-an-address"])
            self.assertEqual(run.call_count, 3)
        self.assertIn("framebuffer.py", FILES)

    def test_live_panel_keeps_the_preview_on_loopback_and_supplies_the_explicit_mode(self):
        from unittest.mock import patch

        from preview import run

        with (
            patch("preview.bundle", return_value=b"demo"),
            patch("preview.subprocess.Popen") as launch,
            patch("builtins.print"),
        ):
            child = launch.return_value.__enter__.return_value
            child.wait.return_value = 0
            for mode in ("screen", "panel"):
                self.assertEqual(run(mode, ["ssh"], "board"), 0)
                command = launch.call_args.args[0]
                self.assertIn("127.0.0.1:18766:127.0.0.1:18766", command)
                self.assertEqual(command[-1].split()[-2], mode)
                child.stdin.write.assert_called_with(b"4\n" + b"demo")
            with self.assertRaises(ValueError):
                run("invalid", ["ssh"], "board")
            self.assertEqual(launch.call_count, 2)

    def test_only_app_source_and_reserves_leave_the_working_tree(self):
        self.assertIn("timer.py", FILES)
        for name in ("logo", "bar", "settingsicon", "infoicon", "recordicon", "pb", "empty"):
            self.assertIn(f"resources/{name}.gif", FILES)
        self.assertIn("resources/scrambles777.txt", FILES)
        self.assertTrue(
            all(
                not f.startswith(("solves/", "scratch/", "previews/", ".git"))
                and "settings.txt" not in f
                and ".." not in f
                for f in FILES
            )
        )

    def test_live_controls_are_local_and_limited_to_the_virtual_device(self):
        submit = Mock(return_value={"state": "idle"})
        app = create_app(submit, "123456789abc")
        c = app.test_client()
        headers = {"X-Screen-Token": app.config["TOKEN"]}
        pad = dict(action="pad", pad=1, down=True)
        self.assertEqual(c.get("/", base_url="http://example.invalid").status_code, 403)
        self.assertEqual(c.get("/trace.json").status_code, 403)
        self.assertEqual(c.post("/input", json=pad).status_code, 403)
        self.assertEqual(
            c.post(
                "/input", headers={**headers, "Origin": "https://example.invalid"}, json=pad
            ).status_code,
            403,
        )
        for payload in (
            dict(action="shutdown"),
            dict(action="tap", x=480, y=100),
            dict(action="tap", x=0, y=-1),
            dict(action="pad", pad=True, down=True),
            dict(action="pad", pad=1, down=1),
            {},
            None,
        ):
            self.assertEqual(c.post("/input", headers=headers, json=payload).status_code, 400)
        submit.assert_not_called()
        self.assertEqual(c.post("/input", headers=headers, json=pad).status_code, 200)
        submit.assert_called_once_with(pad)
        self.assertEqual(c.get("/trace.json", headers=headers).status_code, 200)
        submit.assert_called_with({"action": "trace"})


@unittest.skipUnless(os.environ.get("PIMAT_TEST_DISPLAY") == "1", "use isolated Xvfb")
class PhysicalLayoutTests(unittest.TestCase):
    def test_preview_releases_tk_objects_on_the_display_thread(self):
        """A write can trigger cyclic GC on a worker. Tk objects cannot die there."""
        import gc
        import weakref

        from miniscreen import virtual_mat

        def open_and_close(menu_pending, folder):
            with virtual_mat(solves=folder) as mat:
                moves = mat.app.session.scramble
                if menu_pending:
                    # Request the menu in the same tick, before Tk collects the save.
                    for i, held in enumerate((True, False, True, False)):
                        for pad in (0, 1):
                            mat.app.session.edge(pad, held, i * 1_000_000_000)
                    mat.app.view_solves()
                    self.assertTrue(mat.app.session.saving)
                refs = {
                    "window": weakref.ref(mat.root),
                    "image": weakref.ref(mat.app.logoImage),
                    "variable": weakref.ref(mat.app.selectedCube),
                }
            if menu_pending:
                self.assertEqual((folder / "solves3x3x3.txt").read_bytes(), f"1.00 - {moves}\n".encode())
            return refs

        enabled = gc.isenabled()
        try:
            gc.disable()
            retained: list[tuple[bool, str]] = []
            for pending in (False, True):
                with TemporaryDirectory() as folder:
                    refs = open_and_close(pending, Path(folder))
                retained.extend((pending, name) for name, ref in refs.items() if ref() is not None)
        finally:
            gc.collect()
            if enabled:
                gc.enable()
        self.assertEqual(retained, [])

    def test_mirror_does_not_retain_tk_for_collection_by_a_background_thread(self):
        import gc
        import weakref

        from framebuffer import Renderer, mirror_app
        from miniscreen import virtual_mat

        def session():
            with virtual_mat() as mat, mirror_app(mat.app, Renderer(lambda offset, data: None)):
                mat.pump(0.3)
                return [
                    weakref.ref(item)
                    for item in (mat.root, mat.app, mat.app.logoImage, mat.app.selectedCube)
                ]

        enabled = gc.isenabled()
        try:
            gc.disable()
            refs = session()
            self.assertTrue(all(ref() is None for ref in refs), "The mirror retained Tk after shutdown")
        finally:
            gc.collect()
            if enabled:
                gc.enable()

    def test_reopen_preview_with_an_in_memory_panel(self):
        from contextlib import ExitStack
        from threading import Event
        from time import monotonic
        from unittest.mock import patch

        from framebuffer import rgb565
        from screen_live import fresh

        writes = []
        ready = Event()
        memory = bytearray(307200)

        def write(offset, data):
            memory[offset : offset + len(data)] = data
            writes.append((offset, len(data)))
            ready.set()

        with patch("framebuffer.panel_buffer", side_effect=AssertionError("real panel")):
            with ExitStack() as stack:
                mat, _, mirror = fresh(stack)
                self.assertIsNone(mirror)
                self.assertIsNone(mat.app.panel)
            for _ in range(2):
                ready.clear()
                with ExitStack() as stack:
                    mat, recorder, mirror = fresh(stack, write, lambda: bytes(memory))
                    self.assertTrue(ready.wait(3))
                    self.assertEqual(writes[-1], (0, 307200))
                    self.assertEqual(memory, rgb565(mat.capture()[0]))
                    ready.clear()
                    memory[64 * 960] ^= 0x80
                    self.assertTrue(ready.wait(3))
                    self.assertEqual(writes[-1], (64 * 960, 960))
                    self.assertEqual(memory, rgb565(mat.capture()[0]))
                    ready.clear()
                    mat.touch_button("Settings")
                    limit = monotonic() + 3
                    while monotonic() < limit:
                        mat.pump(0.01)
                        mirror.check()
                        if ready.is_set() and memory == rgb565(mat.capture()[0]):
                            break
                    self.assertTrue(ready.is_set())
                    self.assertEqual(memory, rgb565(mat.capture()[0]))
                    self.assertFalse(mat.app.session.history.entries)
                self.assertTrue(mat.closed)

    def test_simulated_device_actions_and_exit_are_contained(self):
        from unittest.mock import patch

        import timer
        from miniscreen import virtual_mat

        with patch.object(timer, "call") as system, virtual_mat() as mat:
            self.assertEqual(mat.state, "idle")
            mat.touch_button("Settings")
            self.assertEqual(mat.state, "menu")
            mat.touch_button("Sleep")
            mat.touch_button("Shutdown")
            system.assert_not_called()
            self.assertFalse(mat.closed)
            mat.touch_button("Exit")
            self.assertTrue(mat.closed)

    @release_tk_windows()
    def test_real_fullscreen_walkthrough(self):
        from miniscreen import walkthrough

        frames = self.frames = walkthrough()
        names = {f["name"] for f in frames}
        self.assertTrue(
            {
                "idle",
                "armed",
                "running",
                "minute",
                "stopped",
                "reset",
                "solves",
                "records",
                "settings",
                "inspection",
                "inspect-ready",
                "expiry",
                "cube7",
            }
            <= names
        )
        from framebuffer import Renderer, mapped_output, rgb565

        memory = bytearray(307200)
        with mapped_output(memory, lambda: None) as writer:
            renderer = Renderer(writer)
            for frame in frames:
                with Image.open(BytesIO(base64.b64decode(frame["png"]))) as captured:
                    rgb = captured.convert("RGB")
                    renderer.present(rgb)
                    self.assertEqual(bytes(memory), rgb565(rgb), frame["name"])

        for frame in frames:
            with self.subTest(frame=frame["name"]):
                with Image.open(BytesIO(base64.b64decode(frame["png"]))) as image:
                    self.assertEqual(image.size, (480, 320))
                    self.assertIsNotNone(image.getbbox())
                self.assertEqual(frame["issues"], [])
                self.assertEqual(frame["changed_pixels"], 0)


@unittest.skipUnless(os.environ.get("PIMAT_TEST_BROWSER") == "1", "use the browser check")
class ViewerTests(unittest.TestCase):
    def test_offline_lcd_recording_uses_readbacks_and_aligns_the_stop(self):
        from playwright.sync_api import sync_playwright

        from framebuffer import LENGTH
        from panel_lab import encode_frames
        from preview import write_panel_review

        black, red = bytes(LENGTH), b"\x00\xf8" * (LENGTH // 2)

        def trial(method, start, lag):
            rows = [{"readback_ms": start - 300}, {"readback_ms": start + lag}]
            stream = encode_frames(rows, [(black, 0, black), (red, 0, red)])
            return dict(
                method=method,
                writes=rows,
                frames_zlib_xor_b64=stream,
                edges_ms={"stopped": start},
                stop_ms=lag,
                stop_complete_ms=lag,
                fps=10.0,
            )

        report = dict(
            ok=True,
            candidate="a" * 64,
            clock_setting="core_freq_fixed=0",
            trials=[trial("full", 4100, 215), trial("center", 5800, 55)],
        )
        with TemporaryDirectory() as tmp, sync_playwright() as pw:
            path = Path(tmp) / "review.html"
            write_panel_review(path, report)
            browser = pw.chromium.launch(downloads_path=tmp)
            try:
                page = browser.new_page()
                page.context.set_offline(True)
                page.goto(path.resolve().as_uri())
                page.wait_for_selector("body[data-ready='1']")
                readings = page.locator("canvas").evaluate_all(
                    "cs=>cs.map(c=>[c.width,c.height,c.getContext('2d').getImageData(0,0,1,1).data[0]])"
                )
                self.assertEqual(readings, [[480, 320, 0], [480, 320, 255]])
                page.click("#slow")
                self.assertEqual(page.locator("#speed").input_value(), "0.125")
                page.wait_for_function(
                    "()=>document.querySelector('#clock').textContent.includes('after stop')"
                )
                page.locator("#time").fill("0")
                self.assertEqual(page.locator("#play").inner_text(), "Play")
                # Reflow can precede the resize event, including when a scrollbar appears.
                for width in (240, 620):
                    marker = page.locator(".track").evaluate(
                        """(track, width) => {
                            track.style.width = width + "px";
                            return track.querySelector("#edge").offsetLeft;
                        }""",
                        width,
                    )
                    # This fixture runs from -300 through +815 ms, with an 8 px thumb radius.
                    self.assertAlmostEqual(marker, 8 + (width - 16) * 300 / 1115, delta=1)
                page.locator(".track").evaluate("track => track.style.removeProperty('width')")
                page.set_viewport_size({"width": 375, "height": 710})
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            finally:
                browser.close()

    def test_keyboard_tap_png_and_webm(self):
        from threading import Thread

        from playwright.sync_api import sync_playwright
        from werkzeug.serving import make_server

        from screen_live import Quiet

        image = BytesIO()
        Image.new("RGB", (480, 320), "#142223").save(image, "PNG")
        events = []

        def submit(event):
            if event["action"] == "frame":
                return image.getvalue(), "running"
            events.append(event)
            return dict(ended=event["action"] == "end")

        app = create_app(submit, "123456789abc")
        server = make_server("127.0.0.1", 0, app, request_handler=Quiet)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, args=(0.04,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        with TemporaryDirectory() as tmp, sync_playwright() as pw:
            browser = pw.chromium.launch(downloads_path=tmp)
            try:
                p = browser.new_page(viewport={"width": 1200, "height": 860})
                errors = []
                p.on("pageerror", lambda e: errors.append(str(e)))
                p.set_default_timeout(5000)
                p.goto(f"http://127.0.0.1:{server.server_port}")
                p.wait_for_selector("#connection:has-text('Live')")
                screen = p.locator("#screen")
                rect = screen.bounding_box()
                assert rect is not None
                self.assertEqual((rect["width"], rect["height"]), (480, 320))
                p.click("#record")
                for key in ("f", "j"):
                    p.keyboard.down(key)
                p.keyboard.up("j")
                p.keyboard.up("f")
                screen.click(position={"x": 283, "y": 291})
                p.wait_for_timeout(450)
                p.click("#record")
                p.wait_for_selector("#download")
                with p.expect_download() as clip:
                    p.click("#download")
                self.assertTrue(clip.value.path().read_bytes().startswith(bytes.fromhex("1a45dfa3")))
                with p.expect_download() as png:
                    p.click("#save")
                self.assertEqual(png.value.path().read_bytes(), image.getvalue())
                self.assertEqual([event.get("pad") for event in events[:4]], [0, 1, 1, 0])
                self.assertEqual(events[4], {"action": "tap", "x": 283, "y": 291})
                p.set_viewport_size({"width": 375, "height": 710})
                self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                rect = screen.bounding_box()
                assert rect is not None
                screen.click(position={"x": rect["width"] / 2, "y": rect["height"] / 2})
                p.click("#end")
                p.wait_for_selector("#connection:has-text('Preview ended')")
                self.assertAlmostEqual(events[5]["x"], 240, delta=2)
                self.assertAlmostEqual(events[5]["y"], 160, delta=2)
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_offline_review_uses_the_same_coordinates_and_clears_the_form(self):
        from playwright.sync_api import sync_playwright

        from hardware.cad import fit

        with TemporaryDirectory() as tmp, sync_playwright() as session:
            report = fit.review(Path(tmp))
            browser = session.chromium.launch()
            try:
                page = browser.new_page(offline=True)
                page.goto(report.as_uri())
                blank = ["Unmeasured"] * 17
                self.assertEqual(page.locator("output strong").all_inner_texts(), blank)
                for key, val in {
                    "h": 3,
                    "stack": 28.3,
                    "low": 1,
                    "high": 10,
                    "cx": 40.3,
                    "cy": 28.9,
                    "w": 73.44,
                    "d": 48.96,
                    "p0right": 9,
                    "p1left": 7,
                }.items():
                    page.locator("#" + key).fill(str(val))

                def readings(section):
                    return page.locator("#" + section + " output strong").all_inner_texts()

                self.assertEqual(readings("gaps"), ["+1.600 mm", "-0.900 mm", "-0.300 mm", "-0.530 mm"])
                self.assertEqual(readings("edges"), ["+0.780 mm"] * 2 + ["+0.770 mm"] * 2)
                self.assertEqual(readings("adjacent"), ["-1.200 mm", "Unmeasured", "Unmeasured"])
                # A one-millimetre shift obscures the top and right only.
                page.locator("#cx").fill("41.3")
                page.locator("#cy").fill("29.9")
                self.assertEqual(readings("edges"), ["+1.780 mm", "-0.220 mm", "+1.770 mm", "-0.230 mm"])
                self.assertEqual(page.locator("#edges output.contact").count(), 2)
                # The glass can touch even when the active pixels are all visible.
                page.locator("#cx").fill("40.3")
                page.locator("#cy").fill("28.9")
                page.locator("#stack").fill("26")
                page.locator("#tl").fill("28.3")
                page.locator("#tr").fill("28")
                page.locator("#br").fill("27")
                self.assertEqual(
                    readings("corners"), ["-0.300 mm", "0.000 mm", "Unmeasured", "+1.000 mm"]
                )
                self.assertEqual(page.locator("#corners output.contact").count(), 2)
                self.assertEqual(readings("gaps")[2], "-0.300 mm")
                self.assertEqual(page.locator("#edges output.clear").count(), 4)
                # Moving the board can trade a socket collision for a trapped card.
                for key, reading in (("end", "86.8"), ("reach", "88"), ("recess", "4.7")):
                    page.locator("#" + key).fill(reading)
                self.assertEqual(readings("ends"), ["-1.200 mm", "Unmeasured"])
                page.locator("#card").fill("4")
                self.assertEqual(readings("ends"), ["-1.200 mm", "+0.700 mm"])
                page.locator("#end").fill("88.3")
                page.locator("#recess").fill("3.2")
                self.assertEqual(readings("ends"), ["+0.300 mm", "-0.800 mm"])
                page.locator("#card").fill("0")
                self.assertEqual(readings("ends"), ["+0.300 mm", "+3.200 mm"])
                page.locator("#recess").fill("-1")
                self.assertEqual(readings("ends"), ["+0.300 mm", "Unmeasured"])
                page.set_viewport_size({"width": 375, "height": 750})
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                page.get_by_role("button", name="Clear measurements").click()
                page.wait_for_function("!document.querySelector('.contact')", timeout=3000)
                self.assertEqual(page.locator("output strong").all_inner_texts(), blank)
            finally:
                browser.close()
