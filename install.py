"""Online installer. This file can run standalone from the versioned setup download."""

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

FORK = "https://github.com/jnguyen1098/PiMatTimer"
PIN = ""  # Set to the tested Git revision in the published installer.
MODES = ("wired", "headless", "desktop")


def git_command(*args):
    # Nested release and submodule pack paths can exceed the Windows default.
    config = ["-c", "core.longpaths=true"] if sys.platform == "win32" else []
    return ["git", *config, *args]


def run(*args):
    subprocess.run(args, check=True)


def packages(mode):
    if mode not in MODES:
        raise ValueError("Choose wired, headless or desktop")
    if mode == "desktop":
        return ()
    core = (
        "git",
        "nodejs",
        "python3-venv",
        "python3-tk",
        "python3-gpiozero",
        "python3-pil.imagetk",
        "python3-flask",
        "xvfb",
        "xauth",
    )
    return core + (("scrot", "x11-xserver-utils") if mode == "wired" else ())


def dependencies(mode):
    required = packages(mode)
    if required:
        if not sys.platform.startswith("linux") or not shutil.which("apt-get"):
            raise ValueError("Use Raspberry Pi OS for wired or headless setup, or choose desktop.")
        installed = subprocess.check_output(
            ["dpkg-query", "-W", "-f=" + r"${Package} ${Status}\n"], text=True
        )
        missing = [
            name for name in required if f"{name} install ok installed" not in installed.splitlines()
        ]
        if missing:
            run("sudo", "apt-get", "update")
            run("sudo", "apt-get", "install", "-y", *missing)
    for tool in ("git", "node"):
        if not shutil.which(tool):
            raise ValueError(f"Missing {tool}. Install Git and Node.js, then repeat setup.")
    try:
        import tkinter  # noqa: F401
        import venv  # noqa: F401
    except ImportError as exc:
        raise ValueError("Install Python with Tk and venv support, then repeat setup.") from exc


def home():
    if os.name == "nt":
        folder = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    else:
        folder = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return folder / "PiMatTimer"


def checkout_path(mode):
    if mode not in MODES:
        raise ValueError("Unknown installation profile")
    return Path.home() / "PiMatTimer" if mode == "headless" else home() / mode / "checkout"


def checkout(mode, pin=""):
    """Only fast-forward an existing, clean management checkout from this fork."""
    destination = checkout_path(mode)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        with TemporaryDirectory(dir=destination.parent) as folder:
            clone = Path(folder) / "repo"
            run(*git_command("clone", "--quiet", FORK + ".git", clone))
            if pin:
                run(*git_command("-C", clone, "checkout", "--quiet", "--detach", pin))
            clone.rename(destination)

    def git(*args):
        return subprocess.check_output(
            git_command("-C", destination, *args),
            text=True,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        ).strip()

    if (
        not (destination / ".git").exists()
        or git("remote", "get-url", "origin").removesuffix(".git") != FORK
    ):
        raise ValueError(
            f"Expected an existing PiMatTimer fork checkout at {destination}. Keep it intact."
        )
    if git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError(f"Local changes in {destination}. Keep them safe before updating.")
    branch = git("branch", "--show-current")
    if branch not in ("main", ""):
        raise ValueError(f"Expected main in {destination}. Found {branch}.")
    if not pin or git("rev-parse", "HEAD") != pin:
        git("fetch", "--quiet", "--no-tags", "origin", "refs/heads/main:refs/remotes/origin/main")
        target = pin or git("rev-parse", "origin/main")
        if git("rev-parse", "HEAD") != target:
            git("merge-base", "--is-ancestor", "HEAD", target)
            git("merge", "--ff-only", target)
    if pin and git("rev-parse", "HEAD") != pin:
        raise ValueError("Setup did not get the requested revision")
    return destination


def legacy_path(mode, explicit=None):
    if explicit:
        if mode != "wired":
            raise ValueError("Use 'wired from PATH' to import a wired timer")
        source = Path(explicit).expanduser().resolve(strict=True)
        if not (source / "solves").is_dir() and not (source / "resources/settings.txt").is_file():
            raise ValueError("Choose the old PiMatTimer folder containing solves or settings")
        return source
    if mode != "wired" or (home() / "wired/current-data.txt").exists():
        return None
    candidates = {
        folder.resolve()
        for folder in (Path(__file__).parent, Path.home() / "PiMatTimer")
        if any((folder / "solves").glob("*.txt"))
    }
    if len(candidates) > 1:
        raise ValueError("Found multiple timer histories. Choose one with 'wired from PATH'.")
    return next(iter(candidates), None)


def main(args):
    if sys.version_info < (3, 11):
        raise ValueError("PiMatTimer needs Python 3.11 or newer. No changes made.")
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        raise ValueError("Run setup as the regular user who will use this timer.")
    if not args:
        mode = input("Choose wired, headless or desktop [wired] ").strip().lower() or "wired"
        args = [mode]
    if args[0] not in MODES or not (len(args) == 1 or (len(args) == 3 and args[1] == "from")):
        raise ValueError("Choose wired, wired from PATH, headless or desktop.")
    mode = args[0]
    source = legacy_path(mode, args[2] if len(args) == 3 else None)
    print(f"Set up {mode} on {platform.system()} in {checkout_path(mode)}")
    if packages(mode):
        print("Install missing Pi OS packages and verify with a virtual display.")
    if mode == "wired":
        print("Configure desktop autostart. Display drivers and boot settings stay unchanged.")
    if source:
        print(f"Back up and import {source}. Original files stay in place.")
    if input("Continue? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Cancelled. No changes made.")
        return
    dependencies(mode)
    repo = checkout(mode, PIN)
    command = [sys.executable, "-B", repo / "manage.py", "provision", mode]
    if source:
        command.append(source)
    run(*command)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, EOFError, subprocess.SubprocessError) as error:
        sys.exit(f"Setup stopped. {error}")
