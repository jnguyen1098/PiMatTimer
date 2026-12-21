"""Real-clock display measurements and deterministic traces for the disposable Tk mat."""

import json
import math
import os
import re
import subprocess
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic_ns, perf_counter_ns, sleep
from unittest.mock import patch

from diagnostics import snapshot
from miniscreen import HEIGHT, WIDTH, bounds, virtual_mat
from practice import BASE, PUZZLES
from scrambles import valid_moves

PHASES = ("armed", "running", "stopped", "idle")


def hardware():
    spec = json.loads((BASE / "hardware/profiles.json").read_text(encoding="utf-8"))
    if spec["display"] != {"width": WIDTH, "height": HEIGHT} or spec["pins"] != [19, 26]:
        raise ValueError("Profile conflicts with the fixed timer display or pad wiring")
    return spec


def profile_for(model):
    return next(p for p in hardware()["profiles"] if model.startswith(p["prefix"]))


def assess(samples, profile):
    """Fail on missing samples, sustained slowness or a single long stall."""
    phases = {}
    for phase in PHASES:
        values = samples.get(phase, [])
        if len(values) != profile["samples"] or not all(math.isfinite(x) and x > 0 for x in values):
            phases[phase] = {"ok": False, "count": len(values)}
            continue
        p95 = sorted(values)[math.ceil(0.95 * len(values)) - 1]
        phases[phase] = {
            "ok": p95 <= profile["p95_ms"] and max(values) <= profile["max_ms"],
            "median_ms": round(median(values), 3),
            "p95_ms": round(p95, 3),
            "max_ms": round(max(values), 3),
            "count": len(values),
        }
    return {"ok": all(row["ok"] for row in phases.values()), "phases": phases}


def edge_to_pixels(mat, phase, rgb, down, trial):
    from PIL import ImageGrab

    mat.pad(0, down)
    mat.pump(0.011 + ((trial * 7) % 13) * 0.001)
    start = perf_counter_ns()
    mat.pad(1, down)
    while perf_counter_ns() - start < 2_000_000_000:
        mat.pump(0)
        if mat.state == phase:
            screen = ImageGrab.grab(xdisplay=os.environ["DISPLAY"])
            elapsed = perf_counter_ns() - start
            if screen.size != (WIDTH, HEIGHT):
                raise RuntimeError("Unexpected display size")
            x, y, w, h = bounds(mat.app.display)
            colors = screen.crop((x, y, x + w, y + h)).getcolors(65536)
            if colors and any(color == rgb and count > 50 for count, color in colors):
                return elapsed / 1e6
        sleep(0.001)
    raise RuntimeError(f"No {phase} digits in two seconds")


def stop_breakdown(stops, writes):
    """Storage and drawing overlap. Never subtract one duration from the other."""
    if not stops or len(stops) != len(writes) or not all(writes):
        raise ValueError("Missing storage timings")
    if any(not math.isfinite(ms) or ms <= 0 for row in writes for ms in row):
        raise ValueError("Invalid storage timings")
    waits = [sum(row) for row in writes]
    return {
        "fsync_at_slowest_ms": round(waits[stops.index(max(stops))], 3),
        "max_fsync_ms": round(max(waits), 3),
    }


def filesystem(folder):
    try:
        return (
            subprocess.check_output(
                ["findmnt", "-no", "FSTYPE", "-T", folder],
                text=True,
                timeout=3,
                stderr=subprocess.DEVNULL,
            ).strip()
            or None
        )
    except (OSError, subprocess.SubprocessError):
        return None


def measure():
    device = snapshot()
    profile = profile_for(device["device"])
    samples: dict[str, list[float]] = {phase: [] for phase in PHASES}
    stop_writes: list[list[float]] = []
    syncs: list[float] = []
    real_fsync = os.fsync

    def timed_sync(fd):
        start = perf_counter_ns()
        try:
            return real_fsync(fd)
        finally:
            syncs.append((perf_counter_ns() - start) / 1e6)

    # Only instrument the isolated test process. Every flush still reaches storage.
    parent = os.getenv("PIMAT_LATENCY_PARENT") or None
    with (
        TemporaryDirectory(dir=parent) as fixture,
        virtual_mat(solves=Path(fixture) / "solves") as mat,
        patch.object(os, "fsync", timed_sync),
    ):
        storage = filesystem(fixture)
        for trial in range(profile["samples"] + 1):
            syncs.clear()
            for phase, color, down in (
                ("armed", (0, 128, 0), True),
                ("running", (0, 0, 0), False),
                ("stopped", (255, 0, 0), True),
                ("idle", (0, 0, 0), False),
            ):
                duration = edge_to_pixels(mat, phase, color, down, trial)
                if trial:  # One complete warm-up solve.
                    samples[phase].append(duration)
            # Keep both the stop and release measurements independent of storage.
            mat.wait_for_saves()
            if trial:
                stop_writes.append(syncs.copy())
        if len(mat.app.session.history.entries) != profile["samples"] + 1:
            raise RuntimeError("Latency trials lost a solve")
    result = assess(samples, profile)
    result["phases"]["stopped"].update(stop_breakdown(samples["stopped"], stop_writes))
    return {
        **result,
        "stop_fsync_ms": stop_writes,
        "filesystem": storage,
        "release_storage": bool(parent),
        "profile": profile,
        "samples_ms": samples,
        "before": device,
        "after": snapshot(),
        "method": "mock GPIO to Xvfb RGB",
    }


def validate(script):
    """Reject ambiguous steps before generating any Tk events."""
    if not isinstance(script, dict) or set(script) - {"events", "version", "reserves"}:
        raise ValueError("Expected an events object")
    events = script.get("events")
    if not isinstance(events, list) or not 1 <= len(events) <= 1000:
        raise ValueError("Expected 1 to 1000 events")
    moves = script.get("reserves", {})
    if not isinstance(moves, dict) or not all(
        name in PUZZLES
        and isinstance(lines, list)
        and 1 <= len(lines) <= 1001
        and all(
            isinstance(row, str)
            and row.isascii()
            and row.isprintable()
            and len(row) <= 4096
            and valid_moves(row, name)
            for row in lines
        )
        for name, lines in moves.items()
    ):
        raise ValueError("Invalid recorded scramble sequence")
    if "version" in script and (
        not isinstance(script["version"], str) or not re.fullmatch(r"[a-f0-9]{12}", script["version"])
    ):
        raise ValueError("Invalid source fingerprint")
    previous = 0
    for index, event in enumerate(events):
        ms = event.get("ms") if isinstance(event, dict) else None
        if type(ms) is not int or not previous <= ms <= 86_400_000:
            raise ValueError(f"Check the timestamp at step {index + 1}")
        previous = ms
        keys = set(event) - {"ms"}
        if keys == {"pad", "down"}:
            if type(event["pad"]) is int and event["pad"] in (0, 1) and type(event["down"]) is bool:
                continue
        elif keys == {"tap"}:
            point = event["tap"]
            if (
                isinstance(point, list)
                and len(point) == 2
                and all(type(i) is int for i in point)
                and 0 <= point[0] < WIDTH
                and 0 <= point[1] < HEIGHT
            ):
                continue
        elif keys == {"choose", "value"}:
            if (event["choose"] == "inspection" and event["value"] in ("Yes", "No ")) or (
                event["choose"] == "puzzle" and event["value"] in PUZZLES
            ):
                continue
        elif keys == {"expect"}:
            fields = {"state": str, "count": int, "puzzle": str, "digits": str, "inspection": bool}
            expect = event["expect"]
            if (
                isinstance(expect, dict)
                and expect
                and all(type(v) is fields.get(k) for k, v in expect.items())
            ):
                continue
        raise ValueError(f"Invalid action at step {index + 1}")
    return script


def load_scenario(name, root=BASE):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,47}", name):
        raise ValueError("Use a scenario name such as inspection")
    path = root / ("previews/recording.json" if name == "recording" else f"scenarios/{name}.json")
    if path.resolve() != path or path.stat().st_size > 512_000:
        raise ValueError("Expected a small local recording")
    return validate(json.loads(path.read_text(encoding="utf-8")))


class Recorder:
    """Capture virtual pad edges and taps. Resetting the mat starts a new trace."""

    def __init__(self, clock=monotonic_ns):
        self.clock = clock
        self.origin = clock()
        self.events = []
        self.reserves = {}
        self.overflow = False

    def attach(self, session):
        self.reserves = {session.puzzle: [session.scramble]}
        take = session.scrambles.take

        def recorded(puzzle):
            result = take(puzzle)
            self.reserves.setdefault(puzzle, []).append(result)
            return result

        session.scrambles.take = recorded

    def capture(self, event):
        if len(self.events) + (2 if event["action"] == "release" else 1) > 1000:
            self.overflow = True
            return
        ms = (self.clock() - self.origin) // 1_000_000
        if event["action"] == "pad":
            self.events.append(dict(ms=ms, pad=event["pad"], down=event["down"]))
        elif event["action"] == "tap":
            self.events.append(dict(ms=ms, tap=[event["x"], event["y"]]))
        elif event["action"] == "release":
            self.events.extend(dict(ms=ms, pad=i, down=False) for i in (0, 1))

    def data(self):
        if self.overflow:
            return {"error": "Trace exceeds 1000 events. Reset the preview and record a shorter run."}
        return {
            "events": self.events.copy(),
            "reserves": {k: v.copy() for k, v in self.reserves.items()},
        }


def replay(script):
    events = validate(script)["events"]
    log, frames, error = [], [], ""
    ms = 0
    started = perf_counter_ns()

    def record(kind, **data):
        log.append({"ms": ms, "elapsed_us": (perf_counter_ns() - started) // 1000, "kind": kind, **data})

    with TemporaryDirectory() as folder:
        source = None
        if script.get("reserves"):
            source = Path(folder)
            for key, lines in script["reserves"].items():
                reserve = source / ("scrambles" + key.replace("x", "") + ".txt")
                reserve.write_text("".join(row + "\n" for row in lines), encoding="ascii")
        with virtual_mat(lambda: ms * 1_000_000, resources=source) as mat:
            session = mat.app.session
            previous: dict = {}
            capture = Recorder(lambda: ms * 1_000_000)
            capture.attach(session)
            outcome = {}
            for index, event in enumerate(events, 1):
                ms = event["ms"]
                try:
                    if "pad" in event:
                        record("gpio", pin=hardware()["pins"][event["pad"]], down=event["down"])
                        mat.pad(event["pad"], event["down"])
                    elif "tap" in event:
                        record("tap", pixels=event["tap"])
                        mat.tap(*event["tap"])
                    elif "choose" in event:
                        widget = (
                            mat.app.cubeDropdown
                            if event["choose"] == "puzzle"
                            else mat.app.inspectionDropdown
                        )
                        record("choose", control=event["choose"], value=event["value"])
                        mat.choose(widget, event["value"])
                    mat.pump()
                    if mat.closed:
                        raise ValueError("Timer closed during replay")
                    mat.wait_for_saves()
                    outcome = dict(
                        state=mat.state,
                        digits=str(mat.app.display.cget("text")),
                        puzzle=session.puzzle,
                        inspection=session.inspection,
                        count=len(session.history.entries),
                    )
                    if outcome["state"] != previous.get("state"):
                        record("state", state=mat.state)
                    if outcome["digits"] != previous.get("digits"):
                        record("display", digits=outcome["digits"])
                    if mat.state == "stopped" and previous.get("state") != "stopped":
                        if session.warning:
                            raise ValueError(session.warning)
                        record("save", count=outcome["count"], cs=session.timer.result)
                    if session.scramble != previous.get("scramble"):
                        record("scramble", puzzle=session.puzzle, moves=session.scramble)
                    previous = {**outcome, "scramble": session.scramble}
                    for key, expected in event.get("expect", {}).items():
                        if expected != outcome[key]:
                            raise AssertionError(f"{key} expected {expected!r}, got {outcome[key]!r}")
                except (AssertionError, RuntimeError, ValueError, OSError) as exc:
                    error = f"Step {index} at {ms} ms: {exc}"
                    record("error", message=error)
                if not mat.closed and (error or "expect" in event or index == len(events)):
                    frame = mat.snapshot(
                        f"step-{index}", f"Step {index} at {ms} ms", session.timer.state
                    )
                    if error:
                        frame["issues"].append(error)
                    frames.append(frame)
                    if frame["issues"]:
                        error = frame["issues"][0]
                if error:
                    break
            if not error and script.get("reserves") and script["reserves"] != capture.reserves:
                error = "Scramble consumption differed from the recording"
                record("error", message=error)
                if frames:
                    frames[-1]["issues"].append(error)
            return {
                "ok": not error,
                "error": error,
                "frames": frames,
                "log": log,
                "solves": len(session.history.entries),
                "outcome": outcome,
                "script": {"events": events, "reserves": capture.reserves},
            }
