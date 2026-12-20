"""Two-pad solve timing. The GUI only consumes timestamped transitions."""

from functools import partial
from queue import Empty, SimpleQueue
from threading import Lock
from time import monotonic_ns


class PadEvents:
    def __init__(self, pads, clock=monotonic_ns):
        self.clock = clock
        self.pending = SimpleQueue()
        self.lock = Lock()
        self.pads = pads
        for index, pad in enumerate(pads):
            pad.when_pressed = partial(self.capture, index, True)
            pad.when_released = partial(self.capture, index, False)
            if pad.is_pressed:
                self.capture(index, True)

    def capture(self, index, pressed):
        with self.lock:
            self.pending.put((index, pressed, self.clock()))

    def drain(self):
        while True:
            try:
                event = self.pending.get_nowait()
            except Empty:
                return
            yield event


class KeyboardEvents(PadEvents):
    """Map independent home-row keys to the same timestamped edges as GPIO."""

    def __init__(self, clock=monotonic_ns):
        super().__init__([], clock)
        self.held = set()

    def press(self, key):
        key = key.lower()
        if key in ("f", "j") and key not in self.held:
            self.held.add(key)
            self.capture(int(key == "j"), True)

    def release(self, key, timestamp=None):
        key = key.lower()
        if key in self.held:
            self.held.remove(key)
            self.pending.put((int(key == "j"), False, self.clock() if timestamp is None else timestamp))

    def clear(self):
        self.held.clear()
        self.pending = SimpleQueue()


class PadTimer:
    def __init__(self):
        self.state = "idle"
        self.down = [False, False]
        self.start = 0
        self.result = 0
        self.waiting_for_release = False

    def elapsed(self, now):
        return (now - self.start + 5_000_000) // 10_000_000

    def advance(self, now):
        # Preserve the original 15, 14, ... 0 countdown.
        if self.state in ("inspection", "ready") and now >= self.deadline:
            self.state = "running"
            self.start = self.deadline
            self.waiting_for_release = all(self.down)

    def edge(self, pad, pressed, now, inspection=False):
        self.advance(now)
        self.down[pad] = pressed
        if self.waiting_for_release:
            self.waiting_for_release = any(self.down)
            return
        if all(self.down):
            if self.state == "idle":
                self.state = "armed"
            elif self.state == "inspection":
                self.state = "ready"
            elif self.state == "running":
                self.result = self.elapsed(now)
                self.state = "stopped"
        elif not any(self.down):
            if self.state == "stopped":
                self.state = "idle"
            elif self.state == "armed" and inspection:
                self.state = "inspection"
                self.deadline = now + 16_000_000_000
            elif self.state in ("armed", "ready"):
                self.start = now
                self.state = "running"
