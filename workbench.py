"""Desktop entry points for candidate checks, screen traces and real-clock measurements."""

import hashlib
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from time import perf_counter

import candidate
from doctor import command, source
from lab import load_scenario, validate
from miniscreen import pixel_changes
from practice import BASE
from preview import PORT, write_report
from results import replace_bytes
from tooling import quality
from verification import coverage, publish, timestamp, write_json

OUT = BASE / "previews"


def fetch_trace():
    """The preview token stays in memory. Never follow redirects or use a system proxy."""

    def get(path, headers=None):
        conn = HTTPConnection("127.0.0.1", PORT, timeout=8)
        try:
            conn.request("GET", path, headers=headers or {})
            response = conn.getresponse()
            body = response.read(512_001)
            if response.status != 200 or len(body) > 512_000:
                raise ValueError("Start a current mini screen with manage.py screen")
            return body.decode("utf-8")
        finally:
            conn.close()

    token = re.search(r'name="screen-token" content="([0-9a-f]{64})"', get("/"))
    if token is None:
        raise ValueError("Could not identify the local mini screen")
    return json.loads(get("/trace.json", {"X-Screen-Token": token[1]}))


def record(out=OUT):
    script = fetch_trace()
    if script.get("error"):
        raise ValueError(script["error"])
    if not script.get("events"):
        raise ValueError("Use the virtual pads or tap the screen before recording")
    validate(script)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "recording.json", script)
    print(f"Recorded {len(script['events'])} events in", out / "recording.json")
    return 0


def identity(data):
    repo = source()
    return {
        "timestamp": timestamp(),
        "commit": repo["commit"],
        "dirty": repo["dirty"],
        "source": repo,
        "candidate": hashlib.sha256(data).hexdigest(),
    }


def attempt(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError):
            return {"ok": False, "error": f"{exc.cmd[0]} exited with status {exc.returncode}"}
        if isinstance(exc, subprocess.TimeoutExpired):
            return {"ok": False, "error": f"{exc.cmd[0]} timed out after {exc.timeout}s"}
        return {"ok": False, "error": str(exc)}


def screen_evidence(report, run, out, *, replay=False):
    frames = run.pop("frames", [])
    if not frames:
        return
    version = report["candidate"][:12]
    issues = write_report(out, frames, version, replay=replay)
    report["review"] = str(out / ("replay.html" if replay else "index.html"))
    report["frames"] = []
    for frame in frames:
        paths = {}
        for key, suffix in (("png", ""), ("diff", "-diff"), ("original", "-original")):
            if key in frame:
                del frame[key]
                paths[key] = str(out / (frame["name"] + suffix + ".png"))
        report["frames"].append({**frame, "files": paths})
    if issues:
        run["ok"] = False


def finish(report, name, started, out):
    report["seconds"] = round(perf_counter() - started, 2)
    if "frames" in report:
        frames = report["frames"]
        counts = [n for frame in frames if (n := pixel_changes(frame)) is not None]
        report["compared_frames"] = len(counts)
        report["pixel_changes"] = sum(counts) if counts and len(counts) == len(frames) else None
    publish(out, report, name)
    summary = {
        k: report[k]
        for k in (
            "ok",
            "commit",
            "dirty",
            "candidate",
            "seconds",
            "review",
            "outcome",
            "error",
            "coverage",
            "compared_frames",
            "pixel_changes",
            "log",
        )
        if k in report
    }
    summary["report"] = str(out / f"{name}.json")
    if "frames" in report:
        summary["frames"] = len(report["frames"])
    if report.get("latency"):
        summary["latency_ms"] = report["latency"]["phases"]
        summary["filesystem"] = report["latency"]["filesystem"]
    for key, run in report.get("runs", {}).items():
        summary[key] = {
            k: run[k]
            for k in ("ok", "failures", "skips", "unexpected", "error", "seconds")
            if run.get(k) or k == "ok"
        }
        summary[key]["passed"] = list(run.get("tests", {}).values()).count("pass")
    if "quality" in report:
        summary["quality"] = {
            k: ("pass" if v["ok"] else v["output"]) for k, v in report["quality"]["checks"].items()
        }
    print(json.dumps(summary, indent=2))
    return int(not report["ok"])


def verify(ssh=None, target=None, out=OUT):
    """Run full Linux CI locally, or split coverage between desktop and Pi."""
    start = perf_counter()
    name = "verification" if ssh else "ci"
    out.mkdir(parents=True, exist_ok=True)
    try:
        return verify_candidate(ssh, target, out, name, start)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        report = {"timestamp": timestamp(), "ok": False, "error": str(exc)}
        return finish(report, name, start, out)


def verify_candidate(ssh, target, out, name, start):
    data = candidate.archive()
    report = identity(data)
    runs = {}
    if ssh:
        # Start the slower Pi first. Keep the local tools off the latency test's CPU.
        with ThreadPoolExecutor(max_workers=1) as pool:
            remote = pool.submit(attempt, candidate.remote, ssh, target, data, "suite")
            report["quality"] = quality()
            runs["desktop"] = attempt(candidate.local, data, display=False)
            runs["pi"] = device = remote.result()
    else:
        report["quality"] = quality()
        runs["linux"] = device = attempt(candidate.local, data, display=True)
    report["runs"] = runs
    screen_evidence(report, device, out)
    report["latency"] = device.pop("latency", None)
    for run in runs.values():
        run.setdefault("tests", {})
    report["coverage"] = coverage(*runs.values())
    repo = report["source"]
    problems = []
    if not repo["commit"] or repo["dirty"] is None or not repo["baseline"] or not repo["submodule_ok"]:
        problems.append("Check the Git history and pinned submodule with manage.py doctor")
    if data != candidate.archive() or (
        repo["commit"] and command("git", "rev-parse", "HEAD") != repo["commit"]
    ):
        problems.append("Source changed during verification. Repeat the check.")
    if not report["quality"]["ok"]:
        problems.append("Static checks failed")
    if not report["coverage"]["ok"]:
        problems.append("Required test coverage failed")
    report["ok"] = not problems
    if problems:
        report["error"] = ". ".join(problems)
    return finish(report, name, start, out)


def experiment(ssh, target, scenario=None, out=OUT):
    start = perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    data = candidate.archive()
    action = "replay" if scenario else "latency"
    script = load_scenario(scenario) if scenario else None
    run = attempt(candidate.remote, ssh, target, data, action, script)
    report = identity(data)
    if scenario:
        screen_evidence(report, run, out, replay=True)
        report["scenario"] = scenario
        if "log" in run:
            log = out / "events.jsonl"
            rows = (json.dumps({"candidate": report["candidate"], **item}) for item in run.pop("log"))
            replace_bytes(log, "".join(row + "\n" for row in rows).encode())
            report["log"] = str(log)
    return finish({**report, **run}, action, start, out)


def benchmark_panel(ssh, target, out=OUT, *, record=False):
    """Separate timed trials from the more expensive readback replay."""
    start = perf_counter()
    data = candidate.archive()
    report = identity(data)
    action = "panel-record" if record else "panel"
    name = action + "-" + report["timestamp"].replace(":", "").replace(".", "")
    report.update(attempt(candidate.remote, ssh, target, data, action))
    if record and report.get("ok"):
        from preview import write_panel_review

        out.mkdir(parents=True, exist_ok=True)
        path = out / f"{name}.html"
        try:
            write_panel_review(path, report)
            report["review"] = str(path)
        except (OSError, KeyError, ValueError) as exc:
            report.update(ok=False, error=str(exc))
    return finish(report, name, start, out)
