"""Component benchmarks for the Pi. Run in a full checkout with the old commit."""

import ast
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic_ns, perf_counter, process_time, sleep, time
from types import SimpleNamespace

from diagnostics import snapshot
from results import parse_time
from timing import PadEvents, PadTimer

ROOT = Path(__file__).resolve().parent
ORIGINAL = "97e30a94f4586fbdaafa86ec8bf5cf33e928b82f"


def summarize(samples):
    values = sorted(samples)
    return {
        "n": len(values),
        "median": round(median(values), 4),
        "p95": round(values[math.ceil(len(values) * 0.95) - 1], 4),
    }


def original(filename, *, binary=False):
    return subprocess.check_output(
        ["git", "--no-replace-objects", "show", f"{ORIGINAL}:{filename}"],
        cwd=os.environ.get("PIMAT_HISTORY_REPO", ROOT), text=not binary, encoding=None if binary else "utf-8"
    )


def errors_at_stop(last_label, stop_ns):
    """Replay identical edges with a stale label. Return signed errors in hundredths."""
    pad = PadTimer()
    for pressed, at in ((True, 0), (False, 0), (True, stop_ns)):
        for index in (0, 1):
            pad.edge(index, pressed, at)
    expected = (stop_ns + 5_000_000) // 10_000_000
    # 97e30a9 check_input saves the last displayed string.
    return expected - parse_time(last_label), expected - pad.result


def draw_samples():
    from PIL import Image

    from imagegen import render
    from scrambles import read_next

    samples = {"original_image_ms": [], "image_ms": [], "original_reserve_ms": [], "reserve_ms": []}
    with TemporaryDirectory() as temp:
        base = Path(temp)
        gif = base / "cubelarge.gif"
        old = original("imagegen.py").replace("/home/pi/PiMatTimer/resources/cubelarge.gif", gif.as_posix())
        if "/home/pi" in old:
            raise RuntimeError("Original renderer must write only to the temporary directory")
        source = ROOT / "resources/scrambles333.txt"
        copy = base / "reserve.txt"
        copy.write_bytes(source.read_bytes())
        offset = 0
        for _ in range(20):
            # Reproduce the old head + tail + mv disk operations on an isolated copy.
            t = perf_counter()
            line = subprocess.check_output(["head", "-n", "1", copy])
            with (base / "next.txt").open("wb") as output:
                subprocess.run(["tail", "-n", "+2", copy], stdout=output, check=True)
            subprocess.run(["mv", base / "next.txt", copy], check=True)
            samples["original_reserve_ms"].append((perf_counter() - t) * 1000)
            t = perf_counter()
            with source.open("rb") as stream:
                scramble, offset = read_next(stream, offset)
            samples["reserve_ms"].append((perf_counter() - t) * 1000)
            if line.decode("ascii").rstrip("\r\n") != scramble:
                raise AssertionError("Reserve steps differ")

            t = perf_counter()
            subprocess.run([sys.executable, "-B", "-c", old, scramble], cwd=temp,
                           check=True, timeout=30, stdout=subprocess.DEVNULL)
            samples["original_image_ms"].append((perf_counter() - t) * 1000)
            t = perf_counter()
            net = render(scramble)
            samples["image_ms"].append((perf_counter() - t) * 1000)
            with Image.open(gif) as img:
                ref = img.convert("RGB")
                if ref.tobytes() != net.tobytes() or ref.size != net.size:
                    raise AssertionError(f"Cube diagram differs for {scramble}")
    return {key: summarize(samples[key]) for key in samples}


def original_screens(root):
    """Capture the original Tk screens on the test display using disposable files."""
    # Compile just Stopwatch. Simulate its IO, threads and blocking pad waits.
    from io import StringIO
    import tkinter as tk
    from unittest.mock import Mock, patch
    from PIL import ImageGrab

    resources = root / "resources"
    resources.mkdir()
    (root / "solves").mkdir()
    (resources / "settings.txt").write_text("3x3x3\nNo")
    for name in ("settingsicon", "infoicon", "recordicon", "logo", "bar", "pb", "empty"):
        asset = f"resources/{name}.gif"
        (root / asset).write_bytes(original(asset, binary=True))
    reserves = {}
    for n in range(2, 8):
        name = f"scrambles{str(n) * 3}.txt"
        with (ROOT / "resources" / name).open() as stream:
            reserves[name] = iter([stream.readline() for _ in range(15)])

    def head(command):
        return StringIO(next(reserves[command.rsplit("/", 1)[1]]))

    renderer = original("imagegen.py")

    def system(command):
        if "imagegen.py" in command:
            target = str(resources / "cubelarge.gif")
            code = renderer.replace("/home/pi/PiMatTimer/resources/cubelarge.gif", target)
            if "/home/pi" in code:
                raise ValueError("Unexpected path in original image generator")
            subprocess.run([sys.executable, "-B", "-c", code, command.split('"')[1]],
                           cwd=root, timeout=15, check=True, stdout=subprocess.DEVNULL)

    def start(func, args):
        if func.__name__ in ("get_scramble", "system", "close"):
            func(*args)

    def capture(name):
        app.root.update()
        frames[name] = ImageGrab.grab(xdisplay=os.environ["DISPLAY"])

    now = 0
    frames = {}
    source = original("timer.py").replace("/home/pi/PiMatTimer/", str(root) + "/")
    cls = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef)
               and n.name == "Stopwatch")
    scope = dict(tk=tk, Button=lambda pin: Mock(is_pressed=False), time=lambda: now,
                 os=SimpleNamespace(path=os.path, system=system, popen=head),
                 socket=Mock(), platform=SimpleNamespace(system=lambda: "Linux"),
                 colored=lambda message, color: message,
                 _thread=SimpleNamespace(start_new_thread=start))
    scope["socket"].socket.side_effect = OSError
    exec(compile(ast.Module([cls], type_ignores=[]), "<original.Stopwatch>", "exec"), scope)
    app = scope["Stopwatch"].__new__(scope["Stopwatch"])

    def exercise(root_window):
        nonlocal now
        root_window.geometry("480x320+0+0")  # Xvfb has no fullscreen window manager.

        def pads(held):
            app.button1.is_pressed = app.button2.is_pressed = held

        def press_and_release(frame=None):
            def release():
                if frame:
                    capture(frame)
                pads(False)

            app.button1.wait_for_release.side_effect = release
            pads(True)
            app.check_input()

        def elapsed(seconds, frame=None):
            nonlocal now
            now = app.oldtime + seconds
            app.run_timer()
            if frame:
                capture(frame)

        capture("idle")
        app.button1.is_pressed = True
        app.check_input()
        capture("left")
        press_and_release("armed")
        elapsed(12.34, "running")
        elapsed(59.96, "before-minute")
        elapsed(60.01, "minute")
        app.button2.is_pressed = True
        elapsed(62.34, "one-pad")
        press_and_release("stopped")
        capture("reset")
        for cs in (1521, 1244, 1319, 1467, 1278, 1321, 1210, 1409, 1334, 1287, 1102):
            press_and_release()
            elapsed(cs / 100)
            press_and_release()
        capture("averages")

        for page in ("Solves", "Records", "Settings"):
            getattr(app, "view_" + page.lower())()
            capture(page.lower())
            if page == "Settings":
                app.selectedInspection.set("Yes")
            app.view_timer()
            root_window.update()

        # The original inspection loop blocks. Drive the clock and pads at
        # its update calls. An unexpected extra iteration fails immediately.
        steps = iter([("inspection", 5.01, True), ("inspect-ready", 5.02, False),
                      (None, 15.25, False), ("zero", 16.01, False)])

        def inspection_tick():
            nonlocal now
            frame, seconds, held = next(steps)
            if frame:
                capture(frame)
            now = app.oldtime + seconds
            pads(held)

        app.display.update = inspection_tick
        press_and_release()
        elapsed(3.45, "early")
        press_and_release()
        press_and_release()
        elapsed(.25, "expiry")
        press_and_release()
        for n in (2, 4, 5, 6, 7):
            app.view_settings()
            root_window.update()
            app.selectedCube.set(f"{n}x{n}x{n}")
            app.view_timer()
            capture(f"cube{n}")

    # A recording mock for after() keeps bound Tk callbacks alive on its call list.
    with patch.object(tk.Tk, "mainloop", exercise), patch.object(tk.Misc, "after", lambda *_: None), \
            patch("builtins.print"):
        try:
            app.__init__()
        finally:
            app.root.destroy()
            # Clear the cell shared by the fake pad release and inspection callbacks.
            app = None
    return frames


def display_sample(legacy):
    """One isolated Tk timer label, no window manager, hardware or solve files."""
    import resource
    import tkinter as tk

    from timer import Stopwatch

    root = tk.Tk()
    root.geometry("480x320")
    label = tk.Label(root, font=("Helvetica", 50, "bold"))
    label.pack(expand=True)
    root.update()
    paints = []
    configure = label.config

    def paint(**kwargs):
        paints.append(monotonic_ns())
        configure(**kwargs)

    label.config = paint
    if legacy:
        # Isolate the historical redraw method. Do not run its boot, GPIO or save code.
        source = original("timer.py")
        method = next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef)
                      and n.name == "run_timer")
        namespace = {"time": time}
        exec(compile(ast.Module([method], type_ignores=[]), "<97e30a9.run_timer>", "exec"), namespace)
        obj = SimpleNamespace(display=label, paused=False)
        obj.run_timer = lambda: namespace["run_timer"](obj)
    else:
        obj = Stopwatch.__new__(Stopwatch)
        obj.root, obj.display = root, label
        obj.session = SimpleNamespace(timer=PadTimer())
        obj.session.timer.state = "running"
        obj.events = PadEvents([])
        obj.next_paint = 0
    # Include one 100 ms blocked interval and read the timer before another paint.
    error = []

    def stall():
        sleep(0.1)
        error.extend(errors_at_stop(label.cget("text"), monotonic_ns() - start))

    root.after(1250, stall)
    root.after(3000, root.quit)
    cpu = process_time()
    start = monotonic_ns()
    if legacy:
        obj.oldtime = time()
        obj.run_timer()
    else:
        obj.session.timer.start = start
        obj.check_input()
    root.mainloop()
    seconds = (monotonic_ns() - start) / 1e9
    used = process_time() - cpu
    root.destroy()
    gaps = [(b - a) / 1e6 for a, b in zip(paints, paints[1:])]
    if not gaps or len(error) != 2:
        raise RuntimeError("Tk sample did not complete")
    return {
        "updates_per_s": len(paints) / seconds,
        "p95_gap_ms": summarize(gaps)["p95"],
        "process_cpu_pct_one_core": used / seconds * 100,
        "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        "stall_error_ms": error[int(not legacy)] * 10,
    }


def run():
    if not sys.platform.startswith("linux"):
        raise SystemExit("Run the historical comparison on the Pi with Git, coreutils and Xvfb.")
    from contextlib import closing
    from scrambles import Solver

    print("Before", json.dumps(snapshot()), flush=True)
    print("3x3", json.dumps(draw_samples()), flush=True)
    results = {"original": [], "current": []}
    for order in (("original", "current"), ("current", "original")) * 2:
        for mode in order:
            args = [sys.executable, "-B", str(Path(__file__).resolve()), mode]
            if not os.environ.get("DISPLAY"):
                args = ["xvfb-run", "-a", "-s", "-screen 0 480x320x24", *args]
            out = subprocess.check_output(args, text=True, cwd=ROOT, timeout=30)
            results[mode].append(json.loads(out))
    for mode, rows in results.items():
        print(mode, json.dumps({key: summarize([r[key] for r in rows]) for key in rows[0]}), flush=True)
    times = []
    with closing(Solver("3x3x3")) as solver:
        for _ in range(21):
            t = perf_counter()
            solver.next()
            times.append((perf_counter() - t) * 1000)
    print("Live 3x3 cold (ms)", round(times[0], 3))
    print("Live 3x3 warm (ms)", json.dumps(summarize(times[1:])))
    print("After", json.dumps(snapshot()))


if __name__ == "__main__":
    if sys.argv[1:] in (["original"], ["current"]):
        print(json.dumps(display_sample(sys.argv[1] == "original")))
    else:
        run()
