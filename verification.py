"""Run the same unittest inventory on a desktop, a virtual Pi, or a Linux builder."""

import contextlib
import json
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from miniscreen import pixel_changes
from practice import BASE
from results import replace_bytes


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def coverage(*runs):
    """Every machine must see the same tests. Every test needs a genuine pass."""
    inventories = [set(run["tests"]) for run in runs]
    names = set().union(*inventories)
    missing = sorted(name for name in names if not any(run["tests"].get(name) == "pass" for run in runs))
    same = all(seen == names for seen in inventories)
    return {
        "ok": bool(names) and same and not missing and all(run["ok"] for run in runs),
        "unique": len(names),
        "missing": missing,
        "same_inventory": same,
    }


class Evidence(unittest.TestResult):
    """Preserve test failures, timings and the exact frames and samples under test."""

    def __init__(self):
        super().__init__()
        self.tests: dict[str, str] = {}
        self.durations: dict[str, float] = {}
        self.frames: list[dict] = []
        self.latency = None

    def startTest(self, test):
        super().startTest(test)
        self.started = perf_counter()
        self.tests[test.id()] = "fail"

    def addSuccess(self, test):
        self.tests[test.id()] = "pass"
        super().addSuccess(test)

    def addSkip(self, test, reason):
        self.tests[test.id()] = "skip"
        super().addSkip(test, reason)

    def stopTest(self, test):
        self.durations[test.id()] = round(perf_counter() - self.started, 4)
        if hasattr(test, "frames"):
            self.frames = test.frames
        if hasattr(test, "latency"):
            self.latency = test.latency
        super().stopTest(test)


DISPLAY = ("test_screen.PhysicalLayoutTests.", "test_display.DisplayTests.", "test_lab.LabTests.")
BROWSER = "test_screen.ViewerTests."
GENERATOR = "test_timer.ScrambleTests.test_live_scrambles"
VIEWER = BROWSER + "test_keyboard_tap_png_and_webm"


def assess_suite(result, display, browser):
    tests = result.tests
    unexpected = []
    for name, status in tests.items():
        if status == "pass":
            continue
        optional = (not display and name.startswith(DISPLAY)) or (
            not browser and name.startswith(BROWSER)
        )
        if status != "skip" or not optional:
            unexpected.append(name)
    required = [GENERATOR]
    if browser:
        required.append(VIEWER)
    if display:
        required.extend(
            [
                "test_screen.PhysicalLayoutTests.test_real_fullscreen_walkthrough",
                "test_lab.LabTests.test_real_clock_from_mock_gpio_to_visible_digits",
                "test_lab.LabTests.test_solve_restart_delete_duplicate_and_export",
            ]
        )
        if len(result.frames) != 23 or any(pixel_changes(f) != 0 for f in result.frames):
            unexpected.append("Expected 23 exact historical pixel comparisons")
        if not result.latency or not result.latency["ok"]:
            unexpected.append("Missing or unsuccessful latency evidence")
    unexpected.extend(name for name in required if name not in tests)
    return unexpected


def suite():
    from doctor import environment

    start = perf_counter()
    names = sorted(path.stem for path in BASE.glob("test_*.py"))
    result = Evidence()
    with contextlib.redirect_stdout(sys.stderr):
        unittest.defaultTestLoader.loadTestsFromNames(names).run(result)
    display = os.getenv("PIMAT_TEST_DISPLAY") == "1"
    browser = os.getenv("PIMAT_TEST_BROWSER") == "1"
    unexpected = assess_suite(result, display, browser)
    return {
        "ok": result.wasSuccessful() and bool(result.tests) and not unexpected,
        "seconds": round(perf_counter() - start, 3),
        "environment": environment(),
        "tests": result.tests,
        "durations": result.durations,
        "unexpected": unexpected,
        "failures": [
            {"test": test.id(), "trace": detail} for test, detail in result.errors + result.failures
        ],
        "skips": {test.id(): why for test, why in result.skipped},
        "frames": result.frames,
        "latency": result.latency,
    }


def write_json(path: Path, data):
    replace_bytes(path, (json.dumps(data, indent=2) + "\n").encode())


def publish(out, report, name="verification"):
    out.mkdir(exist_ok=True, parents=True)
    write_json(out / f"{name}.json", report)
    if report.get("latency"):
        row = {k: report.get(k) for k in ("timestamp", "commit", "dirty", "candidate", "latency")}
        row.update(check=name, ok=report["ok"])
        with (out / "performance.jsonl").open("a", encoding="utf-8") as history:
            history.write(json.dumps(row) + "\n")


def worker(action):
    if action == "suite":
        return suite()
    if action in ("panel", "panel-record"):
        from panel_lab import benchmark

        return benchmark(record=action == "panel-record")
    from lab import measure, replay

    if action == "latency":
        latency = measure()
        return {"ok": latency["ok"], "latency": latency}
    if action == "replay":
        return replay(json.load(sys.stdin))
    raise ValueError("Unknown test worker")


def release():
    """Use the full display suite for activation, including the expected skip policy."""
    os.environ.update(PIMAT_TEST_DISPLAY="1", PIMAT_TEST_LIVE="1", PIMAT_TEST_BROWSER="0")
    result = suite()
    print(
        json.dumps(
            {
                "ok": result["ok"],
                "seconds": result["seconds"],
                "passed": list(result["tests"].values()).count("pass"),
                "skips": result["skips"],
                "failures": result["failures"],
                "unexpected": result["unexpected"],
                "frames": len(result["frames"]),
                "latency_ms": (result["latency"] or {}).get("phases"),
            },
            indent=2,
        )
    )
    return int(not result["ok"])


if __name__ == "__main__":
    if sys.argv[1] == "release":
        sys.exit(release())
    print(json.dumps(worker(sys.argv[1])))
