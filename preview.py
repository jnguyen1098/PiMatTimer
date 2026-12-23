"""Run the working copy on a disposable virtual screen on the development Pi."""

import base64
import hashlib
import json
import re
import shlex
import struct
import subprocess
import tarfile
from html import escape
from io import BytesIO

from candidate import RECEIVER, transfer
from miniscreen import pixel_changes
from practice import BASE

PORT = 18766
FILES = (
    "benchmark.py",
    "diagnostics.py",
    "framebuffer.py",
    "miniscreen.py",
    "screen_live.py",
    "lab.py",
    "timer.py",
    "practice.py",
    "storage.py",
    "timing.py",
    "imagegen.py",
    "results.py",
    "scrambles.py",
    "releases.py",
    "install.py",
    "webserver/server.py",
    "webserver/templates/screen.html",
    "webserver/static/screen.css",
    "webserver/static/screen.js",
    "resources/settingsicon.gif",
    "resources/infoicon.gif",
    "resources/recordicon.gif",
    "resources/logo.gif",
    "resources/pb.gif",
    "resources/bar.gif",
    "resources/empty.gif",
    *(f"resources/scrambles{str(n) * 3}.txt" for n in range(2, 8)),
)

# A size prefix leaves stdin open for the lifetime of an interactive session.
# The Pi supplies the interpreter. Only the uploaded working files run inside Xvfb.
BOOT = (
    RECEIVER
    + """
import hashlib, io, os, subprocess, sys, tarfile, tempfile
from pathlib import Path
from practice import data_home
from releases import Releases
store = Releases(data_home(), Path.cwd())
active, _ = store.read()
if not active:
    sys.exit("Deploy the first Pi release to provide the preview environment.")
_, python = store.paths(active)
length = int(sys.stdin.buffer.readline(20))
packet = sys.stdin.buffer.read(length)
if len(packet) != length:
    sys.exit("Incomplete screen preview upload.")
payload = receive(packet, sys.argv[2])
with tempfile.TemporaryDirectory() as temp:
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
        archive.extractall(temp, filter="data")
    cmd = ["xvfb-run", "-a", "-s", "-screen 0 480x320x24 -nolisten tcp", python, "-B", "-u"]
    if sys.argv[1] in ("screen", "panel"):
        cmd += ["screen_live.py", sys.argv[2][:12], sys.argv[1]]
    else:
        cmd += ["miniscreen.py"]
    env = {**os.environ, "PIMAT_TEST_DISPLAY":"1", "PIMAT_HISTORY_REPO": str(Path.cwd()),
           "XDG_DATA_HOME":temp, "HOME":temp}
    code = subprocess.call(cmd, cwd=temp, env=env)
    sys.exit(1 if code == 75 else code)  # Reserve 75 for a miss before launch.
"""
)


def bundle():
    import gzip

    buf = BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=2) as archive:
        with tarfile.open(fileobj=archive, mode="w|") as tar:
            for filename in FILES:
                source = BASE / filename
                if source.resolve() != source or not source.is_file():
                    raise ValueError(f"Expected regular source file {filename}")
                data = source.read_bytes()
                entry = tarfile.TarInfo(filename)
                entry.size = len(data)
                tar.addfile(entry, BytesIO(data))
    return buf.getvalue()


def write_panel_review(path, report):
    """Make an offline replay from raw RGB565 readings. Leave the benchmark free of readbacks."""
    from results import replace_bytes

    if [t["method"] for t in report["trials"]] != ["full", "center"]:
        raise ValueError("Expected one full and one center-first recording")
    trials, different, count = [], 0, 0
    for trial in report["trials"]:
        rows = trial["writes"]
        times = [round(w["readback_ms"] - trial["edges_ms"]["stopped"], 3) for w in rows]
        if not times or times[0] >= 0 or times[-1] <= 0 or any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError("Missing or unordered LCD readings")
        count += len(rows)
        different += sum(w["diff_pixels"] > 0 for w in rows)
        trials.append(
            {
                "bytes": trial["frames_zlib_xor_b64"],
                "frames": times,
                "first": trial["stop_ms"],
                "all": trial["stop_complete_ms"],
                "fps": trial["fps"],
            }
        )
    details = (
        f"All {count} readings retain the original 480 × 320 RGB565 pixels. "
        f"{different} differed from the timer’s intended bytes. "
        "The console cursor can write to the same memory. "
        f"Source bundle {report['candidate'][:12]}. Clock setting {report['clock_setting']}."
    )
    base = BASE / "webserver"
    page = (base / "templates/panel.html").read_text(encoding="utf8")
    for token, name in (("STYLE", "panel.css"), ("SCRIPT", "panel.js")):
        page = page.replace(f"@@{token}@@", (base / "static" / name).read_text(encoding="utf8"))
    payload = json.dumps({"trials": trials, "details": details}, separators=(",", ":"), allow_nan=False)
    replace_bytes(path, page.replace("@@RECORD@@", payload.replace("<", r"\u003c")).encode("utf8"))


def save_frame(out, name, payload):
    data = base64.b64decode(payload, validate=True)
    if (
        not data.startswith(b"\x89PNG\r\n\x1a\n")
        or len(data) < 24
        or struct.unpack(">II", data[16:24]) != (480, 320)
    ):
        raise ValueError(f"Invalid 480×320 frame for {name}")
    (out / f"{name}.png").write_bytes(data)


def write_report(out, frames, version, *, replay=False):
    """Keep lossless captures. A green rerun retains the preceding red report."""
    if not frames:
        raise ValueError("No frames returned")
    out.mkdir(parents=True, exist_ok=True)
    cards, count = [], 0
    for i, frame in enumerate(frames, 1):
        name = frame["name"]
        if not re.fullmatch("[a-z0-9-]+", name):
            raise ValueError("Invalid frame name")
        save_frame(out, name, frame["png"])
        extra = ""
        if "original" in frame:
            for key, label in (("original", "Original"), ("diff", "Difference in pink")):
                save_frame(out, name + "-" + key, frame[key])
                extra += (
                    f'<p>{label}</p><img width="480" height="320" alt="{label}" '
                    f'src="data:image/png;base64,{frame[key]}">'
                )
            extra = f"<details open><summary>Compare with original</summary>{extra}</details>"
        title = escape(frame["title"])
        if not replay:
            changed = pixel_changes(frame)
            if changed is None and "Missing pixel comparison" not in frame["issues"]:
                frame["issues"].append("Missing pixel comparison")
            elif changed and not frame["issues"]:
                frame["issues"].append(f"{changed} pixels differ from the original")
        bad = bool(frame["issues"])
        count += int(bad)
        issues = "".join(f"<li>{escape(x)}</li>" for x in frame["issues"])
        cards.append(f"""
          <article class="card {"fail" if bad else "pass"}" id="{name}">
            <header><small>{i:02d}</small><h2>{title}</h2>
              <span class="chip">{"Check" if bad else "Pass"}</span></header>
            {"<p>Actual</p>" if extra else ""}
            <img width="480" height="320" src="data:image/png;base64,{frame["png"]}" alt="{title}">
            {extra}
            {"<ul>" + issues + "</ul>" if issues else ""}
          </article>""")
    style = (BASE / "webserver/static/screen.css").read_text(encoding="utf-8")
    description = (
        "Replay checks events, expectations and layout. No historical pixels were compared."
        if replay
        else "Checks cover buttons, timer behaviour and the original screen pixels. "
        "Long scrambles can clip in the original layout."
    )
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PiMatTimer · Screen review</title><style>{style}</style></head>
<body><main class="wrap report">
<div class="top"><strong>PiMatTimer</strong><span>Screen review</span><code>{escape(version)}</code></div>
<div class="heading"><div><h1>Mini screen</h1>
<p>Raspberry Pi · Fullscreen Tk · Virtual 480 × 320 display</p></div>
<div class="totals {"fail" if count else "pass"}"><b>{len(frames) - count} / {len(frames)} passed</b>
<span>{count} with issues</span></div></div>
<p>Captured from the app using simulated pads, screen taps and a controlled clock.
Check readability by eye. {description}</p>
{'<input type="checkbox" id="failures"><label for="failures">Show failures only</label>' if count else ""}
<div class="grid">{"".join(cards)}</div></main></body></html>"""
    (out / ("replay.html" if replay else "index.html")).write_text(page, encoding="utf-8")
    if count:
        (out / "last-failure.html").write_text(page, encoding="utf-8")
    return count


def run(action, ssh, target, out=BASE / "previews"):
    if action not in ("preview", "screen", "panel"):
        raise ValueError("Unknown preview mode")
    data = bundle()
    digest = hashlib.sha256(data).hexdigest()
    version = digest[:12]
    command = [*ssh]
    interactive = action in ("screen", "panel")
    if interactive:
        command += ["-o", "ExitOnForwardFailure=yes", "-L", f"127.0.0.1:{PORT}:127.0.0.1:{PORT}"]
    remote = "cd ~/PiMatTimer && exec python3 -B -c " + shlex.quote(BOOT) + f" {action} {digest}"
    command.extend([target, remote])
    print("Testing working copy", version, flush=True)

    def send(packet):
        payload = str(len(packet)).encode() + b"\n" + packet
        if not interactive:
            return subprocess.run(
                command, input=payload, stdout=subprocess.PIPE, timeout=150, check=True
            )
        with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
            assert proc.stdin is not None
            try:
                proc.stdin.write(payload)
                proc.stdin.flush()
                status = proc.wait()
                if status == 75:
                    raise subprocess.CalledProcessError(status, command)
                return status
            except KeyboardInterrupt:
                proc.stdin.close()
                return proc.wait()

    reply = transfer(data, send)
    if interactive:
        return reply
    frames = json.loads(reply.stdout)
    failures = write_report(out, frames, version)
    for frame in frames:
        if frame["issues"]:
            print(frame["name"], " / ".join(frame["issues"]))
    print(f"{len(frames) - failures}/{len(frames)} frames passed", out / "index.html")
    return int(bool(failures))
