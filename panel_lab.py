"""Explicit live LCD experiment. Neither the test suite nor setup drives real hardware."""

import base64
import hashlib
import os
import subprocess
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic_ns, process_time_ns, sleep
from unittest.mock import patch

from diagnostics import panel, snapshot
from framebuffer import LENGTH, SIZE, STRIDE, Renderer, capture, mirror_app, panel_buffer, select_panel
from lab import filesystem
from miniscreen import virtual_mat
from practice import History
from results import format_time

# Only for measuring the 0.00 to 9.99 digit region. The renderer knows no coordinates.
DIGITS = (124, 120, 356, 182)
COLORS = {(255, 0, 0): "red", (0, 128, 0): "green", (0, 0, 0): "black"}
STATS = Path("/sys/bus/spi/devices/spi0.0/statistics")


def digit(image):
    counts = image.crop(DIGITS).getcolors(65536)
    matches = [COLORS[rgb] for n, rgb in counts or [] if n > 50 and rgb in COLORS]
    return matches[0] if len(matches) == 1 else None


def summarize(rows, edges):
    """Count changed times completed inside the window, never submissions or a late flush."""
    arm, start, stop, idle = (edges[phase] for phase in ("armed", "running", "stopped", "idle"))
    if not arm < start < stop < idle or any(r["spi_bytes"] <= 0 for r in rows):
        raise ValueError("Missing transfer or invalid phase order")

    def matching(begin, end, color):
        chosen = [
            r for r in rows if r["digit"] == color and begin <= r["start_ms"] <= r["done_ms"] < end
        ]
        if not chosen:
            raise ValueError(f"Missing completed {color} digits at {begin} ms")
        return chosen

    def complete(frame, edge):
        return round(max(r["done_ms"] for r in rows if r["start_ms"] == frame["start_ms"]) - edge, 3)

    armed = matching(arm, start, "green")
    running = matching(start, stop, "black")
    stopped = matching(stop, idle, "red")
    released = matching(idle, float("inf"), "black")
    unique = [r for i, r in enumerate(running) if not i or r["pixels"] != running[i - 1]["pixels"]]
    return {
        "updates": len(unique),
        "fps": round(1000 * len(unique) / (stop - start), 3),
        "run_bytes": median(r["spi_bytes"] for r in running),
        "run_flush_ms": round(median(r["flush_ms"] for r in running), 3),
        "run_capture_ms": round(median(r["capture_ms"] for r in running), 3),
        "arm_ms": round(armed[0]["done_ms"] - arm, 3),
        "arm_complete_ms": complete(armed[0], arm),
        "stop_complete_ms": complete(stopped[0], stop),
        "first_ms": round(running[0]["done_ms"] - start, 3),
        "stop_ms": round(stopped[0]["done_ms"] - stop, 3),
        "idle_ms": round(released[0]["done_ms"] - idle, 3),
    }


def counter(name):
    return int((STATS / name).read_text())


def firmware(*args):
    return subprocess.check_output(["vcgencmd", *args], text=True, timeout=2).strip()


def check_board():
    sensors = snapshot()
    if not sensors["power"] or any(sensors["power"].values()):
        raise RuntimeError("Power or temperature warnings are present or unavailable")
    if counter("errors") or counter("timedout"):
        raise RuntimeError("The LCD SPI driver reports a transfer failure")
    return sensors


def encode_frames(rows, frames):
    """Compress readbacks after timing. Include console writes and other unexpected pixels."""
    if not frames or len(rows) != len(frames):
        raise ValueError("Missing framebuffer readings")
    prior = 0
    expected = bytearray(LENGTH)
    encoder = zlib.compressobj(5)
    chunks = []
    for row, (frame, offset, block) in zip(rows, frames):
        if len(frame) != LENGTH:
            raise ValueError("Incomplete framebuffer reading")
        expected[offset : offset + len(block)] = block
        row["frame_sha256"] = hashlib.sha256(frame).hexdigest()
        row["expected_sha256"] = hashlib.sha256(expected).hexdigest()
        changed = [
            start // 2 + x
            for start in range(0, LENGTH, STRIDE)
            if frame[start : start + STRIDE] != expected[start : start + STRIDE]
            for x in range(SIZE[0])
            if frame[start + 2 * x : start + 2 * x + 2] != expected[start + 2 * x : start + 2 * x + 2]
        ]
        row["diff_pixels"] = len(changed)
        row["diff_box"] = None
        if changed:
            width = SIZE[0]
            row["diff_box"] = [
                min(i % width for i in changed),
                changed[0] // width,
                max(i % width for i in changed),
                changed[-1] // width,
            ]
        # XOR with the preceding readback. Reset to zero at the start of each trial.
        current = int.from_bytes(frame, "little")
        chunks.append(encoder.compress((current ^ prior).to_bytes(LENGTH, "little")))
        prior = current
    chunks.append(encoder.flush())
    return base64.b64encode(b"".join(chunks)).decode("ascii")


class Trace:
    def __init__(self, write, method, *, read, record=False):
        self.readback = read if record else None
        self.frames: list[tuple[bytes, int, bytes]] = []
        self.output = write
        self.renderer = Renderer(
            self.write, read=read, partial=method != "full", center_first=method == "center"
        )
        self.pending: list[dict] = []
        self.zero = monotonic_ns()
        self.rows: list[dict] = []
        self.clocks: list[tuple[float, int]] = []

    def now(self):
        return round((monotonic_ns() - self.zero) / 1e6, 3)

    def sample_clocks(self, done):
        while not done.is_set():
            hz = int(firmware("measure_clock", "core").split("=")[1])
            self.clocks.append((self.now(), hz))
            done.wait(0.25)

    def grab(self):
        self.start = self.now()
        self.captured = capture()
        self.grabbed = self.now()
        return self.captured

    def present(self, image):
        if self.renderer.present(image):
            if self.renderer.corrected:
                # A console repair is not a new timer reading even if it crosses a digit.
                self.pending[-1].update(repair=True, digit=None, pixels=None)
            # Expose the transition to the pad driver only after every strip completed.
            self.rows.extend(self.pending)
            self.pending.clear()

    def write(self, offset, data):
        tx = counter("bytes_tx")
        before = self.now()
        self.output(offset, data)
        end = self.now()
        sent = counter("bytes_tx") - tx
        if self.readback is not None:
            self.frames.append((self.readback(), offset, data))
            read_at = self.now()
        top, height = offset // STRIDE, len(data) // STRIDE
        digits = top < DIGITS[3] and top + height > DIGITS[1]
        self.pending.append(
            {
                "start_ms": self.start,
                "done_ms": end,
                "capture_ms": round(self.grabbed - self.start, 3),
                "flush_ms": round(end - before, 3),
                "rows": height,
                "top": top,
                "spi_bytes": sent,
                "digit": digit(self.captured) if digits else None,
                "pixels": zlib.crc32(self.captured.crop(DIGITS).tobytes()) if digits else None,
            }
        )
        if self.readback is not None:
            self.pending[-1]["readback_ms"] = read_at


@contextmanager
def received_pads(events, zero):
    """Observe the timestamps consumed by Tk without replacing the clock or GPIO callbacks."""
    captured = []
    drain = events.drain

    def observe():
        for pad, down, ns in drain():
            captured.append((pad, down, ns - zero))
            yield pad, down, ns

    with patch.object(events, "drain", observe):
        yield captured


def verify_solve(app, received):
    """Compare the received pad interval, the result label and a fresh read of the file."""
    expected = [(pad, down) for down in (True, False, True, False) for pad in (0, 1)]
    if [(pad, down) for pad, down, _ in received] != expected:
        raise ValueError("Unexpected pad sequence during disposable solve")
    times = [ns for _, _, ns in received]
    if any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError("Pad timestamps out of order")
    # Second release to second press. Round half up without floating-point conversion.
    interval = times[5] - times[3]
    whole, remainder = divmod(interval, 10_000_000)
    value = whole + int(remainder >= 5_000_000)
    history = app.session.history
    saved = History(history.path)
    if (
        saved.excluded
        or len(saved.entries) != 1
        or saved.entries != history.entries
        or saved.entries[0].value != value
        or app.session.timer.result != value
        or app.last_result != format_time(value)
        or app.display["text"] != app.last_result
    ):
        raise ValueError("Received pad time, timer result and saved solve must agree")
    return interval


def exercise(mat, worker, trace, duration):
    """Run the real event loop, mock only the pins, never wait on SPI in a Tk callback."""
    edges: dict[str, float] = {}
    software: dict[str, float] = {}

    def pump():
        mat.pump(0)
        worker.check()
        sleep(0.001)

    def wait_for(phase, color, edge):
        while trace.now() - edge < 3000:
            pump()
            if mat.state == phase:
                software.setdefault(phase, round(trace.now() - edge, 3))
                if any(
                    row["start_ms"] >= edge and row["digit"] == color for row in reversed(trace.rows)
                ):
                    return
        raise RuntimeError(f"Missing {phase} digits after three seconds, last write {trace.rows[-1:]}")

    wait_for("idle", "black", 0)
    software.clear()
    for phase, color, down in (
        ("armed", "green", True),
        ("running", "black", False),
        ("stopped", "red", True),
        ("idle", "black", False),
    ):
        if phase == "stopped":
            while trace.now() - edges["running"] < duration - 12:
                pump()
        mat.pad(0, down)
        mat.pump(0.011)
        edges[phase] = trace.now()
        mat.pad(1, down)
        wait_for(phase, color, edges[phase])
    mat.wait_for_saves()
    return edges, software, mat.app.session.timer.result


def trial(write, method, duration, *, read, record=False):
    before = check_board()
    parent = os.getenv("PIMAT_LATENCY_PARENT") or None
    with TemporaryDirectory(dir=parent) as folder, virtual_mat(solves=Path(folder) / "solves") as mat:
        storage = filesystem(folder)
        trace = Trace(write, method, read=read, record=record)
        done = Event()
        with ThreadPoolExecutor(max_workers=1) as pool:
            clocks = pool.submit(trace.sample_clocks, done)
            try:
                start = process_time_ns()
                with (
                    received_pads(mat.app.events, trace.zero) as received,
                    mirror_app(mat.app, trace, grab=trace.grab) as worker,
                ):
                    edges, software, solve = exercise(mat, worker, trace, duration)
                cpu = round((process_time_ns() - start) / 1e6, 2)
                elapsed = trace.now()
            finally:
                done.set()
            clocks.result()
        interval = verify_solve(mat.app, received)
    result = {
        "method": method,
        **summarize(trace.rows, edges),
        "before": before,
        "after": check_board(),
        "filesystem": storage,
        "edges_ms": edges,
        "received_pads_ns": received,
        "solve_interval_ns": interval,
        "tk_state_ms": software,
        "result_centiseconds": solve,
        "elapsed_ms": elapsed,
        "process_cpu_ms": cpu,
        "core_hz_at_ms": trace.clocks,
        "writes": trace.rows,
    }
    if record:
        result["frames_zlib_xor_b64"] = encode_frames(trace.rows, trace.frames)
        trace.frames.clear()
    return result


def benchmark(*, record=False):
    if os.getenv("PIMAT_TEST_DISPLAY") != "1":
        raise RuntimeError("Use the isolated panel benchmark")
    report = panel()
    name = select_panel(report)
    fixed = firmware("get_config", "core_freq_fixed")
    trials = []
    with panel_buffer() as (write, read):
        if record:
            for method in ("full", "center"):
                trials.append(trial(write, method, 5000, read=read, record=True))
        else:
            # Reverse the order to expose clock drift and warm-up effects.
            methods = ("full", "bands", "center")
            for method in (*methods, *reversed(methods)):
                trials.append(trial(write, method, 4000, read=read))
    keys = ("method", "fps", "run_bytes", "run_flush_ms", "stop_ms", "stop_complete_ms")
    return {
        "ok": True,
        "driver": report["framebuffers"][name],
        "spi": report["spi"]["spi0.0"],
        "clock_setting": fixed,
        "trials": trials,
        "after_restore": check_board(),
        "outcome": [{k: t[k] for k in keys} for t in trials],
    }
