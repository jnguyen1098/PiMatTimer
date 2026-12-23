"""Use the pinned Python tools without changing the timer's runtime environment."""

import json
import os
import shutil
import subprocess
import sys
from importlib import metadata
from time import perf_counter

from practice import BASE


def mismatches():
    missing = []
    for line in (BASE / "requirements-dev.txt").read_text(encoding="utf-8").splitlines():
        if "==" not in line:
            continue
        requirement, _, marker = line.partition(";")
        if marker and f'"{sys.platform}"' not in marker:
            continue
        name, expected = requirement.split("==")
        try:
            if metadata.version(name) == expected:
                continue
        except metadata.PackageNotFoundError:
            pass
        missing.append(requirement)
    return missing


def ensure(args):
    """Return the subprocess status or None if this interpreter is already pinned."""
    missing = mismatches()
    if not missing and sys.version_info[:2] == (3, 13):
        return None
    if not shutil.which("uv") or os.getenv("PIMAT_TOOL_ENV"):
        raise RuntimeError(
            "Use Python 3.13 with requirements-dev.txt or install uv. Check " + ", ".join(missing)
        )
    return subprocess.call(
        [
            "uv",
            "run",
            "--no-project",
            "--python",
            "3.13",
            "--with-requirements",
            "requirements-dev.txt",
            "python",
            "-B",
            "manage.py",
            *args,
        ],
        cwd=BASE,
        env={**os.environ, "PIMAT_TOOL_ENV": "1"},
    )


def prepare():
    return subprocess.call(
        [sys.executable, "-B", "-m", "playwright", "install", "--only-shell", "chromium"], cwd=BASE
    )


def quality():
    """Lint all first-party Python. Gradually extend formatting and typing from the tooling."""
    import tomllib

    config = tomllib.loads((BASE / "pyproject.toml").read_text(encoding="utf-8"))
    legacy = set(config["tool"]["ruff"]["lint"]["per-file-ignores"])
    sources = sorted(p.name for p in BASE.glob("*.py"))
    sources.extend(sorted(p.relative_to(BASE).as_posix() for p in (BASE / "hardware/cad").glob("*.py")))
    checked = [name for name in sources if name not in legacy]
    py = [sys.executable, "-B", "-m"]
    checks = {
        "lint": [
            *py,
            "ruff",
            "check",
            "--no-cache",
            *sources,
            "webserver",
        ],
        "format": [*py, "ruff", "format", "--check", "--no-cache", *checked],
        "types": [*py, "mypy", "--no-incremental", "--cache-dir", os.devnull, *checked],
        "javascript": ["node", "--check", "webserver/static/screen.js"],
        "panel javascript": ["node", "--check", "webserver/static/panel.js"],
    }
    if sys.platform.startswith("linux"):
        checks["installer"] = ["bash", "-n", "install.sh"]
    results = {}
    for label, command in checks.items():
        start = perf_counter()
        try:
            proc = subprocess.run(
                command,
                cwd=BASE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                timeout=180,
            )
            results[label] = {"ok": proc.returncode == 0, "output": proc.stdout.strip()}
        except (OSError, subprocess.SubprocessError) as exc:
            results[label] = {"ok": False, "output": str(exc)}
        results[label]["seconds"] = round(perf_counter() - start, 2)
    return {"ok": all(item["ok"] for item in results.values()), "checks": results, "typed": checked}


def show_quality():
    report = quality()
    print(json.dumps(report, indent=2))
    return int(not report["ok"])
