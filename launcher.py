"""Standalone dispatcher copied into the per-user bin directory by setup."""

import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

MODES = ("wired", "desktop", "headless")
USAGE = """pimattimer [wired|desktop|headless] COMMAND
  start                 run the wired timer or keyboard practice
  panel                 run the wired timer with an attached Pi 4 SPI display
  doctor                check this installation
  status                show releases and data location
  update                test and select the latest main
  rollback              retest the previous release offline
  releases              review unselected builds (headless only)
  archive               move intact older builds to backups/releases (headless only)
  backup                write and verify a backup
  restore FILE          back up current data, then switch to a verified ZIP
  migrate FOLDER        import an old wired timer without changing the original
  install PROFILE       run setup for another profile"""


def root(home, mode):
    return home if mode == "headless" else home / mode


def select(home, args):
    if args and args[0] in MODES:
        return args[0], args[1:]
    for mode in MODES:
        if (root(home, mode) / "active.txt").is_file():
            return mode, args
    raise ValueError("No active release. Run the PiMatTimer installer.")


def selected(base):
    lines = (base / "active.txt").read_text(encoding="ascii").splitlines()
    if (
        len(lines) not in (1, 2)
        or len(set(lines)) != len(lines)
        or not all(re.fullmatch("[a-f0-9]{40}", item) for item in lines)
    ):
        raise ValueError("Invalid release selection. Run pimattimer doctor.")
    return base / "releases" / lines[0]


def environment(home):
    key = "LOCALAPPDATA" if os.name == "nt" else "XDG_DATA_HOME"
    return {**os.environ, key: str(home.parent)}


def log_error(base, message):
    path = base / "last-error.log"
    with NamedTemporaryFile(dir=base, delete=False) as temp:
        try:
            temp.write(message[-16384:])
            temp.close()
            Path(temp.name).replace(path)
        finally:
            temp.close()
            Path(temp.name).unlink(missing_ok=True)
    print(f"Timer failed. See {path} or run pimattimer doctor.", file=sys.stderr)


def start(base, command):
    """Keep a bounded tail in memory. A normal session leaves no log writes."""
    tail = bytearray()
    with subprocess.Popen(
        command, env=environment(base.parent), cwd=Path(command[2]).parent, stderr=subprocess.PIPE
    ) as child:
        assert child.stderr is not None
        while chunk := os.read(child.stderr.fileno(), 4096):
            tail.extend(chunk)
            del tail[:-16384]
            sys.stderr.write(chunk.decode(errors="replace"))
        status = child.wait()
    if status:
        log_error(base, bytes(tail) or f"Exit code {status}".encode())
    return status


def dispatch(home, args):
    if not args:
        print(USAGE)
        return 0
    mode, commands = select(home, args)
    base = root(home, mode)
    if not commands:
        print(USAGE)
        return 0
    if commands in (["start"], ["panel"]):
        if commands == ["panel"] and mode != "wired":
            raise ValueError("Panel output requires the wired profile.")
        if mode == "headless":
            raise ValueError("Headless is for tests. Choose wired or desktop to start a timer.")
        try:
            release = selected(base)
            python = release / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            script = release / "app/timer.py"
            if not python.is_file() or not script.is_file():
                raise ValueError("Missing interpreter or timer. Run pimattimer doctor.")
            # The launcher survives rollback, including to versions without the LCD copier.
            if commands == ["panel"] and not (release / "app/framebuffer.py").is_file():
                raise ValueError(
                    "This release has no panel output. Use pimattimer wired start for ordinary "
                    "output or pimattimer wired update to install panel support."
                )
            args = ["keyboard"] if mode == "desktop" else (["panel"] if commands == ["panel"] else [])
            return start(base, [python, "-B", script, *args])
        except (OSError, ValueError) as error:
            if base.is_dir():
                log_error(base, str(error).encode())
            raise

    # Management runs with the bootstrap Python, even if the active venv is broken.
    checkout = Path.home() / "PiMatTimer" if mode == "headless" else base / "checkout"
    manager = checkout / "manage.py"
    if not manager.is_file():
        manager = selected(base) / "app/manage.py"
    if not manager.is_file():
        raise ValueError("Missing management checkout. Repeat setup to recover it.")
    action = commands if commands[0] == "install" else ["installed", mode, *commands]
    return subprocess.call([sys.executable, "-B", manager, *action], env=environment(home))


if __name__ == "__main__":
    try:
        sys.exit(dispatch(Path(__file__).resolve().parents[1], sys.argv[1:]))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
