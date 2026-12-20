"""Read-only checks for the checkout and the active development Pi interpreter."""

import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

from benchmark import ORIGINAL
from diagnostics import snapshot
from practice import BASE, data_home
from releases import Releases


def command(*args):
    result = subprocess.run(
        args,
        cwd=BASE,
        stdin=subprocess.DEVNULL,
        text=True,
        timeout=20,
        capture_output=True,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"{args[0]} returned {result.returncode}")
    return result.stdout.rstrip()


def source():
    def git(*args):
        try:
            return command("git", "--no-replace-objects", *args)
        except (RuntimeError, OSError, subprocess.SubprocessError):
            return None

    commit = git("rev-parse", "HEAD")
    pinned = git("rev-parse", "--verify", ":pyTwistyScrambler")
    module = git("-C", "pyTwistyScrambler", "rev-parse", "HEAD")
    status = git("status", "--porcelain", "--untracked-files=all")
    return {
        "commit": commit,
        "dirty": bool(status) if status is not None else None,
        "baseline": git("cat-file", "-e", f"{ORIGINAL}:timer.py") is not None,
        "original": ORIGINAL,
        "pinned": pinned,
        "submodule": module,
        "submodule_ok": bool(
            pinned and module == pinned and git("-C", "pyTwistyScrambler", "status", "--porcelain") == ""
        ),
    }


def environment():
    packages: dict[str, str | None] = {}
    for package in ("Flask", "Pillow", "gpiozero", "playwright", "ruff", "mypy"):
        try:
            packages[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            packages[package] = None
    try:
        import tkinter

        tk = str(tkinter.TkVersion)
    except ImportError:
        tk = None
    try:
        from PIL import features

        xcb = features.check("xcb")
    except ImportError:
        xcb = False
    try:
        node = command("node", "--version")
    except (RuntimeError, OSError, subprocess.SubprocessError):
        node = None
    return {
        "os": platform.system(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "packages": packages,
        "tk": tk,
        "xcb": xcb,
        "node": node,
        "tools": {key: bool(shutil.which(key)) for key in ("git", "ssh", "uv", "Xvfb", "xauth")},
    }


def inspect_checkout(board=False):
    env = environment()
    repo = source()
    checks = {
        "python": sys.version_info >= (3, 11),
        "tk": bool(env["tk"]),
        "node": bool(env["node"]),
        "history": repo["baseline"],
        "checkout": bool(repo["commit"]) and repo["dirty"] is not None,
        "submodule": repo["submodule_ok"],
        "flask": bool(env["packages"]["Flask"]),
        "pillow": bool(env["packages"]["Pillow"]),
    }
    report = {"environment": env, "source": repo, "checks": checks}
    if board:
        import tkinter

        from gpiozero.pins.mock import MockFactory
        from PIL import ImageGrab

        store = Releases(data_home(), BASE)
        active, previous = store.read()
        if active:
            store.check_source(active)
        checks["release"] = bool(active)
        root = tkinter.Tk()
        try:
            root.withdraw()
            size = ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).size
            checks["display"] = size == (480, 320)
        finally:
            root.destroy()
        factory = MockFactory()
        try:
            checks["mock_gpio"] = all(factory.pin(pin) is not None for pin in (19, 26))
        finally:
            factory.close()
        report.update(
            active=active,
            previous=previous,
            device=snapshot(),
            virtual_display=size,
            gpio_devices=sorted(p.name for p in Path("/dev").glob("gpiochip*")),
            framebuffer_devices=sorted(p.name for p in Path("/dev").glob("fb[0-9]*")),
            management_drift=repo["commit"] != active or repo["dirty"],
        )
    return {**report, "ok": all(checks.values())}


BOOT = """
from pathlib import Path
import os, sys
from practice import data_home
from releases import Releases
store = Releases(data_home(), Path.cwd())
active, _ = store.read()
if not active:
    sys.exit("No active interpreter. Check the Pi setup and deploy a first release.")
_, python = store.paths(active)
os.execvp("xvfb-run", ["xvfb-run", "-a", "-s", "-screen 0 480x320x24 -nolisten tcp", str(python), "-B", "-"])
"""


def diagnose(ssh=None, target=None):
    report = inspect_checkout()
    if ssh:
        cmd = "cd ~/PiMatTimer && exec python3 -B -c " + shlex.quote(BOOT)
        try:
            result = subprocess.run(
                [*ssh, target, cmd],
                input=Path(__file__).read_bytes(),
                capture_output=True,
                timeout=50,
                check=True,
            )
            pi = json.loads(result.stdout)
            from lab import profile_for

            pi["profile"] = profile_for(pi["device"]["device"])
            pi["deployment_drift"] = pi["active"] != report["source"]["commit"]
            report["pi"] = pi
            report["ok"] = report["ok"] and pi["ok"]
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            detail = (
                error.stderr.decode(errors="replace")
                if isinstance(error, subprocess.CalledProcessError)
                else str(error)
            )
            report.update(ok=False, pi={"ok": False, "error": detail})
    print(json.dumps(report, indent=2))
    return int(not report["ok"])


if __name__ == "__main__":
    print(json.dumps(inspect_checkout(board=True)))
