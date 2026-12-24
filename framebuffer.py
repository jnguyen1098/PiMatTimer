"""Optional 480x320 Pi 4 SPI output. Tk and the GPIO callbacks never wait for SPI."""

import mmap
import os
import signal
import stat
import struct
import sys
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread

from PIL import Image, ImageChops

SIZE = (480, 320)
STRIDE = SIZE[0] * 2
LENGTH = STRIDE * SIZE[1]

# Each Pillow lookup runs in C. LA interleaves the low and high bytes without
# relying on host integer endianness or adding another runtime dependency.
_RED = [v & 0xF8 for v in range(256)]
_GREEN_HI = [v >> 5 for v in range(256)]
_GREEN_LO = [(v & 28) << 3 for v in range(256)]
_BLUE = [v >> 3 for v in range(256)]


def rgb565(image):
    red, green, blue = image.split()
    low = ImageChops.add(green.point(_GREEN_LO), blue.point(_BLUE))
    high = ImageChops.add(red.point(_RED), green.point(_GREEN_HI))
    return Image.merge("LA", (low, high)).tobytes()


def check_format(var, stride):
    """Linux fb_var_screeninfo, including offsets, channel order and transparency."""
    if (
        len(var) < 80
        or struct.unpack_from("=20I", var)
        != (480, 320, 480, 320, 0, 0, 16, 0, 11, 5, 0, 5, 6, 0, 0, 5, 0, 0, 0, 0)
        or stride != STRIDE
    ):
        raise ValueError("Expected an unpanned 480x320 RGB565 framebuffer with stride 960")


def check_image(image):
    if image.size != SIZE or image.mode != "RGB":
        raise ValueError("The panel needs a dedicated 480x320 RGB display")


def spans(previous, current, center_first):
    """Find the changed RGB scan lines without allocating a full difference image."""
    stride = SIZE[0] * 3
    rows = [
        offset // stride
        for offset in range(0, len(current), stride)
        if previous[offset : offset + stride] != current[offset : offset + stride]
    ]
    first, stop = rows[0], rows[-1] + 1
    middle = SIZE[1] // 2
    if center_first and first < middle < stop and stop - first > SIZE[1] // 3:
        # A modified page covers up to six rows. Keep short gaps in one transfer.
        groups: list[tuple[int, int]] = []
        for y in rows:
            if not groups or y - groups[-1][1] >= 14:
                groups.append((y, y + 1))
            else:
                groups[-1] = (groups[-1][0], y + 1)
        for i, (top, bottom) in enumerate(groups):
            if top <= middle < bottom and 0 < i < len(groups) - 1:
                return [(top, bottom), (first, groups[i - 1][1]), (groups[i + 1][0], stop)]
    return [(first, stop)]


class Renderer:
    """Compare against the last completed copy. No timer coordinates are hard-coded."""

    def __init__(self, write, *, read=None, partial=True, center_first=True):
        self.write = write
        self.read = read
        self.partial = partial
        self.center_first = center_first
        self.previous: bytes | None = None
        self.expected = bytearray(LENGTH) if read is not None else None
        self.corrected = False

    def present(self, image):
        check_image(image)
        current = image.tobytes()
        regions = []
        if current != self.previous:
            if self.previous is not None and self.partial:
                regions = spans(self.previous, current, self.center_first)
            else:
                regions = [(0, SIZE[1])]
        # A failed write, flush or read forces a complete redraw on the next attempt.
        self.previous = None
        for first, stop in regions:
            band = image if stop - first == SIZE[1] else image.crop((0, first, SIZE[0], stop))
            offset, data = first * STRIDE, rgb565(band)
            self.write(offset, data)
            if self.expected is not None:
                self.expected[offset : offset + len(data)] = data
        self.corrected = self._repair()
        self.previous = current
        return bool(regions) or self.corrected

    def _repair(self):
        """The framebuffer console can still draw a cursor while Tk is idle."""
        if self.expected is None:
            return False
        actual = self.read()
        if len(actual) != LENGTH:
            raise ValueError("Incomplete framebuffer reading")
        if actual == self.expected:
            return False
        changed = [
            start
            for start in range(0, LENGTH, STRIDE)
            if actual[start : start + STRIDE] != self.expected[start : start + STRIDE]
        ]
        # One attempt per poll, even if another writer immediately changes it again.
        first, end = changed[0], changed[-1] + STRIDE
        self.write(first, bytes(self.expected[first:end]))
        return True


class Mirror:
    """One outstanding notification, regardless of how many Tk updates a flush spans."""

    def __init__(self, renderer, grab):
        self.renderer = renderer
        self.grab = grab
        self._wake = Event()
        self._stop = Event()
        self._error: Exception | None = None
        self._thread = Thread(target=self._run, name="PiMatTimer display")

    def __enter__(self):
        self._thread.start()
        return self

    def _run(self):
        try:
            while not self._stop.is_set():
                self._wake.clear()
                self.renderer.present(self.grab())
                # Catch menus, popups and other changes that are not timer ticks.
                self._wake.wait(0.1)
        except Exception as error:
            self._error = error

    @property
    def failed(self):
        return self._error is not None

    def notify(self):
        self._wake.set()

    def check(self):
        if self._error is not None:
            raise RuntimeError(f"Panel output stopped: {self._error}") from self._error

    def __exit__(self, kind, error, traceback):
        self._stop.set()
        self._wake.set()
        self._thread.join()
        if kind is None:
            self.check()


def select_panel(report):
    """Never fall back to the first framebuffer or another model of Pi."""
    if not (report["device"] or "").startswith("Raspberry Pi 4 Model B"):
        raise ValueError("Panel output requires a Raspberry Pi 4 Model B")
    if report["copy_processes"]:
        raise ValueError("Stop the existing framebuffer copier before using panel output")
    if report["power"] and report["power"]["now"]:
        raise ValueError("Resolve the Pi power or temperature warning before driving the LCD")
    if report["spi"].get("spi0.0", {}).get("driver") != "fb_ili9486":
        raise ValueError("Expected the fb_ili9486 LCD on SPI0 CE0")
    matches = [
        name
        for name, fb in report["framebuffers"].items()
        if fb["driver"] == "fb_ili9486" and fb["virtual_size"] == list(SIZE) and fb["bpp"] == 16
    ]
    if len(matches) != 1:
        raise ValueError("Expected exactly one 480x320 16-bit fb_ili9486 display")
    return matches[0]


@contextmanager
def mapped_output(memory, flush):
    """fbtft dirties every row on write(2). mmap tracks the modified pages."""
    original = bytes(memory)
    dirty = False

    def write(offset, data):
        nonlocal dirty
        end = offset + len(data)
        if offset < 0 or offset % STRIDE or not data or end > LENGTH or end % STRIDE:
            raise ValueError("Expected complete rows within the panel")
        dirty = True
        memory[offset:end] = data
        flush()

    try:
        yield write
    finally:
        if dirty:
            memory[:] = original
            flush()


@contextmanager
def panel_buffer():
    """Explicit physical mode only. Require the real SPI parent and kernel pixel layout."""
    if not sys.platform.startswith("linux"):
        raise ValueError("Pi panel output requires Linux")
    import fcntl

    from diagnostics import panel

    name = select_panel(panel())
    sysfs = Path("/sys/class/graphics") / name
    device = Path("/sys/bus/spi/devices/spi0.0").resolve(strict=True)
    if device not in sysfs.resolve(strict=True).parents:
        raise ValueError("LCD is not connected to SPI0 CE0")
    with (Path("/dev") / name).open("r+b", buffering=0) as output:
        fd = output.fileno()
        actual = os.fstat(fd)
        expected = os.makedev(*map(int, (sysfs / "dev").read_text().split(":")))
        if not stat.S_ISCHR(actual.st_mode) or actual.st_rdev != expected:
            raise ValueError("Framebuffer device identity changed")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        var = fcntl.ioctl(fd, 0x4600, bytes(160))  # FBIOGET_VSCREENINFO
        check_format(var, int((sysfs / "stride").read_text()))
        with mmap.mmap(fd, LENGTH, access=mmap.ACCESS_WRITE) as memory:
            with mapped_output(memory, lambda: os.fsync(fd)) as write:
                yield write, lambda: bytes(memory)


def capture():
    """Capture a dedicated X display from the worker without calling any Tcl/Tk methods."""
    from PIL import ImageGrab

    display = os.getenv("DISPLAY")
    if not display:
        raise ValueError("Start panel mode in a dedicated 480x320 X11 session")
    return ImageGrab.grab(xdisplay=display)


class _Health:
    """Only Tk owns this callback. A self-referencing closure would retain the whole window."""

    def __init__(self, root, worker, stopping):
        self.root = root
        self.worker = worker
        self.stopping = stopping
        self.pending = root.after(250, self.poll)

    def poll(self):
        if self.worker.failed or (self.stopping is not None and self.stopping()):
            self.root.quit()
        else:
            self.pending = self.root.after(250, self.poll)


@contextmanager
def mirror_app(app, renderer, *, grab=capture, stopping=None):
    """Run the same copier in wired mode and on the isolated development mat."""
    from tkinter import TclError

    with Mirror(renderer, grab) as worker:
        monitor = _Health(app.root, worker, stopping)
        app.panel = worker
        try:
            yield worker
        finally:
            app.panel = None
            try:
                app.root.after_cancel(monitor.pending)
            except TclError:
                pass  # Closing the window already destroyed Tk.


@contextmanager
def _termination():
    """Ask Tk to leave its loop. Never interrupt a save or an SPI flush in a signal handler."""
    requested = False

    def stop(signum, frame):
        nonlocal requested
        requested = True

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        yield lambda: requested
    finally:
        signal.signal(signal.SIGTERM, previous)


def run_panel(factory):
    """Opt in before opening the timer's GPIO, session or network export."""
    with _termination() as stopping, panel_buffer() as (write, read):
        check_image(capture())
        app = factory(keyboard=False)
        try:
            app.root.update_idletasks()
            with mirror_app(app, Renderer(write, read=read), stopping=stopping):
                app.root.mainloop()
        finally:
            app.exit()
