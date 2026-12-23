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


RESERVES = tuple("resources/scrambles" + str(i) * 3 + ".txt" for i in range(2, 8))

# The management checkout may predate the delivery protocol. Send this receiver
# with the existing SSH bootstrap, and never execute an unverified archive.
RECEIVER = (
    "RESERVES = "
    + repr(RESERVES)
    + "\n"
    + r"""
import gzip, io, json, hashlib, sys
from pathlib import Path

def unpack(payload, root):
    if not payload.startswith(b"PM1"):
        return payload
    plan, body = gzip.decompress(payload[3:]).split(b"\n",1)
    pos = 0
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf,mode="wb",mtime=0,compresslevel=2) as stream:
        for gap, name, size in json.loads(plan):
            if name not in RESERVES or gap < 0 or pos + gap > len(body):
                raise ValueError("Invalid resource plan")
            stream.write(body[pos:pos+gap])
            pos += gap
            path = root / name
            if path.resolve() != path or not path.is_file():
                raise ValueError("Missing original resource")
            raw = path.read_bytes()
            if len(raw) != size and raw.isascii() and b"\x00" not in raw:
                raw = raw.replace(b"\r\n",b"\n")
                if len(raw) != size:
                    raw = raw.replace(b"\n",b"\r\n")
            if len(raw) != size:
                raise ValueError("Different resource length")
            stream.write(raw)
        stream.write(body[pos:])
    return buf.getvalue()

def receive(packet, expected):
    try:
        data = unpack(packet, Path.cwd())
        if hashlib.sha256(data).hexdigest() == expected:
            return data
    except (OSError, ValueError, EOFError):
        pass
    if packet.startswith(b"PM1"):
        print("Could not reuse the Pi's reserves. Sending the full package.", file=sys.stderr)
        sys.exit(75)
    sys.exit("Transfer did not match the source package.")
"""
)


def pack(data):
    """Omit the bodies of large scramble files without changing the candidate identity."""
    if len(data) < 65536 or not data.startswith(b"\x1f\x8b"):
        return data
    raw = gzip.decompress(data)
    chunks = []
    holes = []
    pos = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tar:
        for item in tar:
            if item.name not in RESERVES or not item.isfile() or item.size < 65536:
                continue
            start = item.offset_data
            chunks.append(raw[pos:start])
            holes.append([start - pos, item.name, item.size])
            pos = start + item.size
    if not holes:
        return data
    chunks.append(raw[pos:])
    plain = json.dumps(holes).encode() + b"\n" + b"".join(chunks)
    return b"PM1" + gzip.compress(plain, compresslevel=5, mtime=0)


def transfer(data, send):
    """Only a pre-launch reconstruction miss can request a second upload."""
    packet = pack(data)
    try:
        return send(packet)
    except subprocess.CalledProcessError as error:
        if error.returncode != 75 or packet is data:
            raise
    return send(data)


# Use the installed interpreter, but run only the uploaded candidate. HOME and
# XDG_DATA_HOME belong to the temporary checkout. Git supplies the pinned baseline.
BOOT = (
    RECEIVER
    + """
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
packet = sys.stdin.buffer.read(header["bytes"])
if len(packet) != header["bytes"]:
    sys.exit("Candidate transfer was incomplete.")
data = receive(packet, sys.argv[2])
digest = hashlib.sha256(data).hexdigest()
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
)


def remote(ssh, target, data, action, scenario=None):
    if action not in ("suite", "latency", "replay", "panel", "panel-record"):
        raise ValueError("Unknown candidate check")
    digest = hashlib.sha256(data).hexdigest()
    cmd = "cd ~/PiMatTimer && exec python3 -B -c " + shlex.quote(BOOT) + f" {action} {digest}"

    def send(packet):
        header = json.dumps({"bytes": len(packet)}).encode() + b"\n"
        return subprocess.run(
            [*ssh, target, cmd],
            input=header + packet + json.dumps(scenario).encode(),
            stdout=subprocess.PIPE,
            timeout=400,
            check=True,
        )

    result = transfer(data, send)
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
