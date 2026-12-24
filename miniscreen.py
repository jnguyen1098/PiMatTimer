"""Exercise the physical Tk front end under Xvfb, including actual mock-pin callbacks."""

import base64
import os
from contextlib import contextmanager
from io import BytesIO
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

WIDTH, HEIGHT = 480, 320


def check_layout(boxes, *, timer=False):
    """Evaluate screen coordinates, not widget-relative requested sizes."""
    issues = []
    for name, (x, y, w, h) in boxes.items():
        if w < 1 or h < 1 or x < 0 or y < 0 or x + w > WIDTH or y + h > HEIGHT:
            issues.append(f"{name} outside 480×320 at ({x}, {y}), size {w}×{h}")
    for left, right in combinations(boxes, 2):
        x, y, w, h = boxes[left]
        a, b, c, d = boxes[right]
        if x < a + c and a < x + w and y < b + d and b < y + h:
            issues.append(f"{left} overlaps {right}")
    if timer:
        if "digits" not in boxes:
            issues.append("Missing timer digits")
        else:
            x, _, w, _ = boxes["digits"]
            if abs(2 * x + w - WIDTH) > 2:
                issues.append(f"Timer centre at x={x + w / 2:g}, expected {WIDTH // 2}")
    return issues


def bounds(widget):
    return (widget.winfo_rootx(), widget.winfo_rooty(), widget.winfo_width(), widget.winfo_height())


class Mat:
    """Only this thread drives Tk. Touch coordinates are native framebuffer pixels."""

    def __init__(self, app, pins):
        self.app = app
        self.root = app.root
        self.pins = pins
        self.down = [False, False]
        self.errors = []
        self.closed = False
        self.root.bind("<Destroy>", self.destroyed, add="+")
        self.root.report_callback_exception = self.callback_error

    def destroyed(self, event):
        if event.widget is self.root:
            self.closed = True
            # Break root -> bound error handler -> mat -> root on the Tk thread.
            del self.root.report_callback_exception

    @property
    def state(self):
        return self.app.session.timer.state if self.app.on_timer else "menu"

    def callback_error(self, kind, value, traceback):
        self.errors.append(f"Tk callback failed: {kind.__name__}: {value}")

    def pump(self, seconds=0.025):
        until = monotonic() + seconds
        while not self.closed:
            self.root.update()
            if self.errors:
                raise RuntimeError(self.errors[0])
            if monotonic() >= until:
                return
            sleep(0.002)

    def pad(self, index, pressed):
        if pressed != self.down[index]:
            pin = self.pins[index]
            pin.drive_low() if pressed else pin.drive_high()
            self.down[index] = pressed

    def wait_for_saves(self):
        """Settle a disposable history without bypassing the real Tk completion path."""
        deadline = monotonic() + 10
        while self.app.session.saving:
            if self.closed or monotonic() >= deadline:
                raise RuntimeError("Timer did not finish saving")
            self.pump(0.002)
        if self.app.session.warning:
            raise RuntimeError(self.app.session.warning)

    def tap(self, x, y):
        target = self.root.winfo_containing(x, y)
        if target is None:
            return
        pos = dict(x=x - target.winfo_rootx(), y=y - target.winfo_rooty())
        for event in ("<Enter>", "<Motion>", "<ButtonPress-1>", "<ButtonRelease-1>", "<Leave>"):
            if not self.closed and target.winfo_exists():
                target.event_generate(event, **pos)

    def touch_button(self, caption):
        app = self.app
        buttons = {
            "Settings": app.settingsButton,
            "Records": app.recordButton,
            "Solves": app.infoButton,
            "Back": app.backButton,
            "Exit": app.exitButton,
            "Sleep": app.sleepButton,
            "Shutdown": app.shutdownButton,
        }
        widget = buttons[caption]
        if not widget.winfo_ismapped():
            raise AssertionError(f"{caption} is hidden")
        x, y, w, h = bounds(widget)
        self.tap(x + w // 2, y + h // 2)
        self.pump()

    def choose(self, dropdown, choice):
        """Exercise the same Tk OptionMenu as a touchscreen user."""
        x, y, w, h = bounds(dropdown)
        self.tap(x + w // 2, y + h // 2)
        self.pump()
        menu = dropdown["menu"]
        if not menu.winfo_ismapped():
            raise AssertionError("Option menu did not open")
        index = menu.index(choice)
        x, y, w, h = bounds(menu)
        top = menu.yposition(index)
        bottom = h if index == menu.index("end") else menu.yposition(index + 1)
        self.tap(x + w // 2, y + (top + bottom) // 2)
        self.pump()
        if dropdown.cget("text") != choice:
            raise AssertionError(f"Touch did not select {choice!r}")

    def layout(self):
        from tkinter import Button, OptionMenu, Widget

        app = self.app
        boxes, controls, issues = {}, {}, []
        for name, widget in vars(app).items():
            if not isinstance(widget, Widget) or not widget.winfo_ismapped():
                continue
            if widget is app.display:
                name = "digits"
            boxes[name] = bounds(widget)
            # The original layout layers text, images and padding. Test those
            # against the old framebuffer, and check tap targets independently.
            if name == "digits" or isinstance(widget, (Button, OptionMenu)):
                controls[name] = boxes[name]
        if bounds(self.root) != (0, 0, WIDTH, HEIGHT):
            issues.append(f"Unexpected app window {bounds(self.root)}")
        return boxes, issues + check_layout(controls, timer=app.on_timer)

    def capture(self):
        from PIL import ImageGrab

        self.root.update_idletasks()
        image = ImageGrab.grab(xdisplay=os.environ["DISPLAY"])
        if image.size != (WIDTH, HEIGHT):
            raise RuntimeError(f"Expected a 480×320 virtual display, got {image.size}")
        data = BytesIO()
        image.save(data, "PNG", compress_level=1)
        return image, data.getvalue()

    def snapshot(self, name, title, expected, reading=None):
        self.pump()
        self.wait_for_saves()
        boxes, issues = self.layout()
        image, data = self.capture()
        actual = self.app.session.timer.state
        if actual != expected:
            issues.append(f"Expected state {expected}, got {actual}")
        if reading is not None and self.app.display.cget("text") != reading:
            issues.append(f"Expected {reading}, got {self.app.display.cget('text')}")
        if not issues and "digits" in boxes:
            x, y, w, h = boxes["digits"]
            # A mapped label can still be buried underneath another frame.
            if all(lo == hi for lo, hi in image.crop((x, y, x + w, y + h)).getextrema()):
                issues.append("Digit area contains only the background")
        return dict(
            name=name,
            title=title,
            state=actual,
            boxes=boxes,
            issues=issues,
            png=base64.b64encode(data).decode("ascii"),
        )


@contextmanager
def virtual_mat(clock=None, *, solves=None, resources=None):
    from gpiozero import Device
    from gpiozero.pins.mock import MockFactory

    import timer
    from practice import BASE, Practice

    if os.environ.get("PIMAT_TEST_DISPLAY") != "1":
        raise RuntimeError("Launch through the isolated preview or display check")
    # The production widget tree, fonts, button bindings and pad callbacks run unchanged.
    # Prevent all real network exports, screen sleep and power commands.
    factory = MockFactory()
    with (
        TemporaryDirectory() as folder,
        patch.object(Device, "pin_factory", factory),
        patch.object(timer, "socket") as network,
        patch.object(timer, "call"),
        patch.object(timer.Stopwatch, "sleep_display", lambda self: None),
        patch.object(timer.Stopwatch, "shutdown", lambda self: None),
        patch.object(timer, "monotonic_ns", clock or timer.monotonic_ns),
    ):
        # Reusing an exception instance keeps its traceback and the whole Tk app
        # alive until cyclic GC, which can run on a storage or HTTP thread.
        network.socket.side_effect = OSError
        session = Practice(solves or folder, resources or BASE / "resources", live=False)
        app = timer.Stopwatch(keyboard=False, session=session)
        mat = None
        try:
            if clock:
                app.events.clock = clock
            mat = Mat(app, [factory.pin(19), factory.pin(26)])
            mat.pump()
            yield mat
        finally:
            try:
                if app.root.winfo_exists():
                    app.exit()
            except timer.tk.TclError:
                session.close()
            factory.close()
            # On Debian 12 the first mock GPIO import can keep this generator
            # frame alive. Release its Tk references on the display thread.
            del app, mat


def walkthrough():
    """Fast-forward the clock only. Every transition uses pad edges or a Tk touch."""
    now = 1_000_000_000
    frames = []
    with virtual_mat(lambda: now) as mat:

        def advance(cs):
            nonlocal now
            now += cs * 10_000_000
            mat.pump()

        def both(held):
            mat.pad(0, held)
            mat.pad(1, held)
            mat.pump()

        def see(name, title, state="idle", value=None):
            frames.append(mat.snapshot(name, title, state, value))

        see("idle", "Ready to practise", value="0.00")
        mat.pad(0, True)
        see("left", "Left pad alone", value="0.00")
        mat.pad(1, True)
        see("armed", "Both pads held", "armed", "0.00")
        both(False)
        advance(1234)
        see("running", "Timing a solve", "running", "12.34")
        advance(4762)
        see("before-minute", "Just below one minute", "running", "59.96")
        advance(5)
        see("minute", "Across one minute", "running", "1:00.01")
        mat.pad(1, True)
        advance(233)
        see("one-pad", "One hand back", "running", "1:02.34")
        mat.pad(0, True)
        see("stopped", "Second hand stops the timer", "stopped", "1:02.34")
        both(False)
        see("reset", "Ready for another solve", value="1:02.34")
        # Populate both averages through the same pad path.
        for cs in (1521, 1244, 1319, 1467, 1278, 1321, 1210, 1409, 1334, 1287, 1102):
            both(True)
            both(False)
            advance(cs)
            both(True)
            both(False)
        see("averages", "After twelve solves", value="11.02")
        history = mat.app.session.history
        if len(history.entries) != 12 or history.entries[0].value != 6234 or history.average(12) is None:
            frames[-1]["issues"].append("Unexpected saved results after twelve solves")
        for page in ("Solves", "Records", "Settings"):
            mat.touch_button(page)
            see(page.lower(), page)
            if page != "Settings":
                mat.touch_button("Back")
        mat.choose(mat.app.inspectionDropdown, "Yes")
        mat.touch_button("Back")
        both(True)
        both(False)
        see("inspection", "Inspection starts at 15", "inspection", "15")
        advance(500)
        both(True)
        see("inspect-ready", "Start early during inspection", "ready", "10")
        both(False)
        advance(345)
        see("early", "Early start", "running", "3.45")
        both(True)
        both(False)
        both(True)
        both(False)
        advance(1525)
        see("zero", "Last inspection second", "inspection", "0")
        advance(100)
        see("expiry", "Automatic start", "running", "0.25")
        both(True)
        both(False)
        for n in (2, 4, 5, 6, 7):
            mat.touch_button("Settings")
            puzzle = f"{n}x{n}x{n}"
            mat.choose(mat.app.cubeDropdown, puzzle)
            mat.touch_button("Back")
            see(f"cube{n}", f"{n}×{n} scramble")
            if mat.app.session.puzzle != puzzle:
                frames[-1]["issues"].append("Puzzle touch failed")
    compare_original(frames)
    return frames


def pixel_changes(frame) -> int | None:
    """Return a measured count. An ungraded capture is different from an exact match."""
    count = frame.get("changed_pixels")
    if type(count) is int and 0 <= count <= WIDTH * HEIGHT:
        return count
    return None


def compare_original(frames):
    """Run both versions on one X server so fonts and Tk settings match."""
    from PIL import Image, ImageChops, ImageOps

    from benchmark import original_screens

    with TemporaryDirectory() as temp:
        reference = original_screens(Path(temp))
    if not frames or list(reference) != [frame["name"] for frame in frames]:
        raise AssertionError("The walkthrough must cover every original screen in order")
    for frame in frames:
        expected = reference[frame["name"]]
        with Image.open(BytesIO(base64.b64decode(frame["png"]))) as actual:
            if actual.size != expected.size or actual.size != (WIDTH, HEIGHT):
                raise AssertionError(
                    f"Screen size mismatch: expected {expected.size}, got {actual.size}"
                )
            delta = ImageChops.difference(expected, actual)
        if (box := delta.getbbox()) is None:
            frame["changed_pixels"] = 0
        else:
            r, g, b = delta.convert("RGB").split()
            mask = ImageChops.lighter(r, ImageChops.lighter(g, b)).point(lambda v: 255 if v else 0)
            diff = ImageOps.grayscale(expected).point(lambda v: v // 3).convert("RGB")
            diff.paste((255, 0, 128), mask=mask)
            frame["changed_pixels"] = mask.histogram()[255]
            for key, image in (("original", expected), ("diff", diff)):
                output = BytesIO()
                image.save(output, "PNG")
                frame[key] = base64.b64encode(output.getvalue()).decode("ascii")
            frame["issues"].append(f"{frame['changed_pixels']} pixels differ from the original in {box}")


if __name__ == "__main__":
    import json

    print(json.dumps(walkthrough()))
