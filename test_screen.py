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
        for frame in frames:
            with self.subTest(frame=frame["name"]):
                with Image.open(BytesIO(base64.b64decode(frame["png"]))) as image:
                    self.assertEqual(image.size, (480, 320))
                    self.assertIsNotNone(image.getbbox())
                self.assertEqual(frame["issues"], [])


@unittest.skipUnless(os.environ.get("PIMAT_TEST_BROWSER") == "1", "use the browser check")
class ViewerTests(unittest.TestCase):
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
                self.assertEqual(page.locator("output").count(), 9)
                self.assertEqual(page.locator("output strong").all_inner_texts(), ["Unmeasured"] * 9)
                for key, val in {
                    "h": 3,
                    "stack": 27,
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
                self.assertEqual(
                    page.locator("output strong").all_inner_texts(),
                    [
                        "+1.600 mm",
                        "-0.900 mm",
                        "+1.000 mm",
                        "-0.530 mm",
                        "+0.780 mm",
                        "+0.770 mm",
                        "-1.200 mm",
                        "Unmeasured",
                        "Unmeasured",
                    ],
                )
                self.assertEqual(page.locator("output.contact").count(), 3)
                page.set_viewport_size({"width": 375, "height": 750})
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                page.get_by_role("button", name="Clear measurements").click()
                page.wait_for_function("!document.querySelector('.contact')", timeout=3000)
                self.assertEqual(page.locator("output strong").all_inner_texts(), ["Unmeasured"] * 9)
            finally:
                browser.close()
