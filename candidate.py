"""Ship only executable test inputs to a disposable directory on the development Pi."""

import gzip
import hashlib
import io
import json
import shlex
import subprocess
import tarfile
from pathlib import Path

from practice import BASE

PATTERNS = (
    "*.py",
    "requirements*.txt",
    "install.sh",
    "pyproject.toml",
    ".gitmodules",
    "webserver/*.py",
    "webserver/templates/*.html",
    "webserver/static/*.js",
    "webserver/static/*.css",
    "hardware/profiles.json",
    "hardware/cad/fit.py",
    "hardware/cad/trial.py",
    "scenarios/*.json",
    "resources/scrambles[2-7][2-7][2-7].txt",
    "resources/*.gif",
    "pyTwistyScrambler/pyTwistyScrambler/js_resources/*.js",
)


def archive(root=BASE):
    root = root.resolve()
    paths = sorted({p for pattern in PATTERNS for p in root.glob(pattern)}, key=lambda p: p.as_posix())
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=2) as stream:
        with tarfile.open(fileobj=stream, mode="w|") as tar:
            for path in paths:
                if path.resolve() != path or not path.is_file():
                    raise ValueError(f"Expected a regular candidate file: {path}")
                name = path.relative_to(root).as_posix()
                data = path.read_bytes()
                # Match Git's text checkouts. Some .txt reserves contain NULs and are binary.
                text_reserve = (
                    name.startswith("resources/scrambles")
                    and path.suffix == ".txt"
                    and data.isascii()
                    and b"\x00" not in data
                )
                if not name.startswith("resources/") or text_reserve:
                    data = data.replace(b"\r\n", b"\n")
                entry = tarfile.TarInfo(name)
                entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))
    return buf.getvalue()


# Use the installed interpreter, but run only the uploaded candidate. HOME and
# XDG_DATA_HOME belong to the temporary checkout. Git supplies the pinned baseline.
BOOT = """
import hashlib, io, json, os, subprocess, sys, tarfile, tempfile
from pathlib import Path
from practice import data_home
from releases import Releases
store = Releases(data_home(), Path.cwd())
active, _ = store.read()
if not active:
    sys.exit("Deploy a first release to supply the Python environment.")
store.check_source(active)
_, python = store.paths(active)
header = json.loads(sys.stdin.buffer.readline(128))
data = sys.stdin.buffer.read(header["bytes"])
digest = hashlib.sha256(data).hexdigest()
if len(data) != header["bytes"] or digest != sys.argv[2]:
    sys.exit("Candidate transfer was incomplete.")
with tempfile.TemporaryDirectory() as temp:
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        tar.extractall(temp, filter="data")
    cmd = ["xvfb-run", "-a", "-s", "-screen 0 480x320x24 -nolisten tcp",
           python, "-B", "-u", "verification.py", sys.argv[1]]
    env = {**os.environ, "PIMAT_HISTORY_REPO": str(Path.cwd()), "HOME": temp,
           "XDG_DATA_HOME": temp, "PIMAT_TEST_DISPLAY":"1", "PIMAT_TEST_LIVE":"1",
           "PIMAT_TEST_BROWSER":"0", "PYTHONDONTWRITEBYTECODE":"1",
           "PIMAT_LATENCY_PARENT": str(store.home / "releases")}
    result = subprocess.run(cmd, input=sys.stdin.buffer.read(), cwd=temp, env=env,
                            check=True, timeout=360, stdout=subprocess.PIPE)
    report = json.loads(result.stdout)
    print(json.dumps(dict(report, sha256=digest, active=active)))
"""


def remote(ssh, target, data, action, scenario=None):
    if action not in ("suite", "latency", "replay", "panel"):
        raise ValueError("Unknown candidate check")
    digest = hashlib.sha256(data).hexdigest()
    cmd = "cd ~/PiMatTimer && exec python3 -B -c " + shlex.quote(BOOT) + f" {action} {digest}"
    header = json.dumps({"bytes": len(data)}).encode() + b"\n"
    result = subprocess.run(
        [*ssh, target, cmd],
        input=header + data + json.dumps(scenario).encode(),
        stdout=subprocess.PIPE,
        timeout=400,
        check=True,
    )
    report = json.loads(result.stdout)
    if report.get("sha256") != digest:
        raise ValueError("Pi returned the wrong candidate identity")
    return report


def local(data, *, display):
    """Unpack exactly the bytes sent over SSH and keep the real checkout read-only."""
    import os
    import sys
    from tempfile import TemporaryDirectory

    # The browser binary is installed per user. A temporary HOME isolates all test data.
    browser = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if not browser:
        if os.name == "nt":
            cache = Path(os.environ["LOCALAPPDATA"])
        elif sys.platform == "darwin":
            cache = Path.home() / "Library/Caches"
        else:
            cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        browser = str(cache / "ms-playwright")
    with TemporaryDirectory(dir=BASE / "previews") as temp:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            tar.extractall(temp, filter="data")
        env = {
            **os.environ,
            "PIMAT_HISTORY_REPO": str(BASE),
            "HOME": temp,
            "XDG_DATA_HOME": temp,
            "LOCALAPPDATA": temp,
            "PLAYWRIGHT_BROWSERS_PATH": browser,
            "PIMAT_TEST_DISPLAY": str(int(display)),
            "PIMAT_LATENCY_PARENT": "",
            "PIMAT_TEST_LIVE": "1",
            "PIMAT_TEST_BROWSER": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        command = [sys.executable, "-B", "-u", "verification.py", "suite"]
        if display:
            command = ["xvfb-run", "-a", "-s", "-screen 0 480x320x24 -nolisten tcp", *command]
        result = subprocess.run(
            command,
            cwd=temp,
            env=env,
            check=True,
            timeout=360,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
        )
    return {**json.loads(result.stdout), "sha256": hashlib.sha256(data).hexdigest()}
