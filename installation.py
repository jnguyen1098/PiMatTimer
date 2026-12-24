"""Profile management for the interactive installer and the installed commands."""

import hashlib
import os
import shlex
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile

import install
import launcher
from practice import BASE
from releases import Releases, exclusive, git, revision
from results import replace_bytes
from storage import Library


class Desktop(Releases):
    """The keyboard version has no GPIO, Xvfb, or system package requirements."""

    def verify(self, commit):
        self.check_source(commit)
        app, python = self.paths(commit)
        subprocess.run(
            [python, "-B", "manage.py", "check", "live"],
            cwd=app,
            timeout=300,
            check=True,
            env={**os.environ, "PIMAT_HISTORY_REPO": str(self.repo)},
        )
        self.check_source(commit)

    def smoke(self, commit):
        if self.read()[0] != commit:
            raise RuntimeError("Unexpected release after selection")
        app, python = self.paths(commit)
        probe = """
from timer import open_session
session = open_session(True, live=False)
try:
    for step, down in enumerate((True, False, True, False)):
        for index in (0, 1):
            session.edge(index, down, step * 1_230_000_000)
    session.flush()
    if [row.value for row in session.history.entries] != [123] or session.warning:
        raise RuntimeError("Keyboard solve did not save")
finally:
    session.close()
"""
        with TemporaryDirectory() as temp:
            env = {
                **os.environ,
                "HOME": temp,
                "USERPROFILE": temp,
                "LOCALAPPDATA": temp,
                "XDG_DATA_HOME": temp,
            }
            subprocess.run([python, "-B", "-c", probe], cwd=app, env=env, check=True, timeout=40)
        self.check_source(commit)


def store_for(mode):
    root = launcher.root(install.home(), mode)
    cls = Desktop if mode == "desktop" else Releases
    return cls(root, install.checkout_path(mode))


def _marked(contents: str, *, cmd=False) -> bytes:
    """Detect local edits even when the user left our generated comment in place."""
    marker = "rem" if cmd else "#"
    first, rest = contents.split("\n", 1)
    digest = hashlib.sha256(contents.encode()).hexdigest()
    result = f"{first}\n{marker} PiMatTimer {digest}\n{rest}"
    return (result.replace("\n", "\r\n") if cmd else result).encode()


def _ours(data):
    try:
        first, mark, rest = data.decode().replace("\r\n", "\n").split("\n", 2)
        return data == _marked(first + "\n" + rest, cmd=mark.startswith("rem "))
    except ValueError:
        return False


def entries(mode, windows):
    directory = install.home() / "bin"
    script = directory / "launcher.py"
    commands = {script: (_marked((BASE / "launcher.py").read_text(encoding="utf-8")), False)}
    bootstrap = getattr(sys, "_base_executable", None) or sys.executable
    folder = directory if windows else Path.home() / ".local/bin"
    for name, extra in (("pimattimer", ""), ("run-timer", "start ")):
        if name == "run-timer" and mode == "headless":
            continue
        if windows:
            exe = bootstrap.replace("%", "%%")
            line = f'@echo off\n"{exe}" -B "%~dp0launcher.py" {extra}%*\n'
            commands[folder / (name + ".cmd")] = (_marked(line, cmd=True), False)
        else:
            command = shlex.join([bootstrap, "-B", str(script)])
            line = f'#!/bin/sh\nexec {command} {extra}"$@"\n'
            commands[folder / name] = (_marked(line), True)
    if mode == "wired" and not windows:
        config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        target = str(folder / "run-timer")
        if any(char in target for char in "\n\r"):
            raise ValueError("Autostart requires a single-line path")
        for key, value in (
            ("\\", "\\\\\\\\"),
            ('"', '\\\\"'),
            ("$", "\\\\$"),
            (chr(96), "\\\\" + chr(96)),
            ("%", "%%"),
        ):
            target = target.replace(key, value)
        entry = f'[Desktop Entry]\nType=Application\nName=PiMatTimer\nExec="{target}"\n'
        commands[config / "autostart/timer.desktop"] = (_marked(entry), False)
    return commands


def _save_originals(files):
    folder = install.home() / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"launchers-{uuid4().hex}.zip"
    with ZipFile(path, "x") as archive:
        for name, data in files.items():
            archive.writestr(name.name, data)
    with ZipFile(path) as archive:
        if any(archive.read(name.name) != data for name, data in files.items()):
            raise ValueError("Could not verify the launcher backup")
    print("Original launcher files saved in", path)


@contextmanager
def register(mode, windows):
    commands = entries(mode, windows)
    old: dict[Path, tuple[bytes, int]] = {}
    foreign = {}
    for name, (contents, _) in commands.items():
        if name.is_symlink():
            raise ValueError(f"Keep the linked launcher intact and check {name} before continuing")
        if name.exists():
            data = name.read_bytes()
            old[name] = (data, name.stat().st_mode & 0o777)
            if data != contents and not _ours(data):
                foreign[name] = data
    if foreign:
        print("These files would be replaced after making a backup:", *foreign, sep="\n")
        try:
            answer = input("Replace them? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            raise ValueError("Cancelled. Existing launcher files left intact.")
        _save_originals(foreign)
    replaced = []
    try:
        for name, (contents, executable) in commands.items():
            if name in old and old[name][0] == contents and (not executable or old[name][1] & 0o100):
                continue
            name.parent.mkdir(parents=True, exist_ok=True)
            if (name.read_bytes() if name.exists() else None) != (old[name][0] if name in old else None):
                raise ValueError(f"Launcher changed during install: {name}")
            replace_bytes(name, contents)
            replaced.append(name)
            if executable:
                name.chmod(0o755)
        yield
    except BaseException:
        for name in reversed(replaced):
            if name in old:
                replace_bytes(name, old[name][0])
                name.chmod(old[name][1])
            else:
                name.unlink(missing_ok=True)
        raise


def activate(mode, candidate, source=None, *, windows=None):
    """Keep the old selection if testing, migration or launcher registration fails."""
    store = store_for(mode)
    with exclusive(store.home):
        current, _ = store.read()
        prior = store.pointer.read_bytes() if current else None
        library = Library(install.home(), mode) if mode != "headless" else None
        repair = current == candidate and not store.paths(candidate)[1].is_file()
        if library and current and (current != candidate or repair):
            print("Pre-update backup", library.backup())
        if repair:
            store.prepare(candidate)
        store.install(candidate)
        try:
            with (
                exclusive(install.home() / "bin"),
                register(mode, os.name == "nt" if windows is None else windows),
            ):
                if library:
                    if source:
                        library.migrate(source)
                    else:
                        library.ensure()
        except BaseException:
            if prior is None:
                store.pointer.unlink(missing_ok=True)
            else:
                replace_bytes(store.pointer, prior)
            raise


def status(mode):
    store = store_for(mode)
    current, previous = store.read()
    print("Profile", mode)
    print("Active", current or "none")
    print("Previous", previous or "none")
    if mode != "headless":
        lib = Library(install.home(), mode)
        print("Timer data", lib.current() if lib.pointer.exists() else "not initialized")
        print("Backups", lib.archives)
    return 0


def provision(mode, source=None):
    store = store_for(mode)
    if (
        BASE != store.repo
        or git(BASE, "remote", "get-url", "origin").removesuffix(".git") != install.FORK
    ):
        raise ValueError("Run the installer to prepare the management checkout.")
    if source and mode != "wired":
        raise ValueError("Use wired from PATH to import a timer.")
    candidate = revision(git(BASE, "rev-parse", "HEAD"))
    activate(mode, candidate, source)
    print("Ready. Run pimattimer doctor to check the installation.")
    print("Launchers", install.home() / "bin" if os.name == "nt" else Path.home() / ".local/bin")
    return status(mode)


def operate(mode, args):
    store = store_for(mode)
    if mode == "headless" and args in (["releases"], ["archive"]):
        report = store.inactive(archive=args == ["archive"])
        for name, disposition in report.items():
            print(name, disposition)
        if not report:
            print("No unselected builds.")
        return 0
    if args == ["status"]:
        return status(mode)
    if args == ["doctor"]:
        return diagnose(mode)
    if args == ["update"]:
        repo = install.checkout(mode)
        return subprocess.call([sys.executable, "-B", repo / "manage.py", "provision", mode])
    with exclusive(store.home):
        library = Library(install.home(), mode) if mode != "headless" else None
        if args == ["rollback"]:
            current, previous = store.read()
            if not previous:
                raise ValueError("No previous release to roll back to.")
            if library:
                print("Pre-rollback backup", library.backup())
            store._switch(previous, current)
            return status(mode)
        if library:
            if args == ["backup"]:
                print("Verified backup", library.backup())
                return 0
            if len(args) == 2 and args[0] == "restore":
                print("Restored", library.restore(args[1]))
                return 0
            if len(args) == 2 and args[0] == "migrate" and mode == "wired":
                print("Imported", library.migrate(args[1]))
                return 0
    raise ValueError(launcher.USAGE)


def gpio_access():
    """Check permissions only. Never claim a pin or interrupt a running timer."""
    return any(
        os.access(path, os.R_OK | os.W_OK)
        for pattern in ("gpiochip*", "gpiomem*")
        for path in Path("/dev").glob(pattern)
    )


def diagnose(mode):
    from diagnostics import snapshot

    failed = []

    def problem(message):
        failed.append(message)
        print("Check:", message)

    store = store_for(mode)
    print("Profile", mode, "in", store.home)
    for name in ("git", "node", *(("xvfb-run", "xauth") if mode != "desktop" else ())):
        if not shutil.which(name):
            problem(f"Missing {name}. Install it and repeat setup.")
    try:
        current, previous = store.read()
        print("Active", current or "none", "Previous", previous or "none")
        if not current:
            raise ValueError("No active release. Run setup.")
        app, python = store.paths(current)
        print("Interpreter", python)
        if not python.is_file() or not (app / "timer.py").is_file():
            problem("Missing timer or release interpreter. Try rollback or repeat setup.")
        else:
            imports = "import tkinter, PIL.ImageTk, flask" + (", gpiozero" if mode != "desktop" else "")
            probe = subprocess.run(
                [python, "-B", "-c", imports],
                cwd=app,
                text=True,
                errors="replace",
                capture_output=True,
                timeout=15,
            )
            if probe.returncode:
                problem("Release dependencies failed. Repeat setup. " + probe.stderr.strip()[-500:])
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        problem(str(exc))
    for path, (expected, execute) in entries(mode, mode == "desktop" and os.name == "nt").items():
        try:
            if (
                not path.is_file()
                or path.read_bytes() != expected
                or (execute and not os.access(path, os.X_OK))
            ):
                problem(f"Missing or changed launcher {path}. Repeat setup to repair it.")
        except OSError as exc:
            problem(str(exc))
    if mode != "headless":
        try:
            lib = Library(install.home(), mode)
            print("Data", lib.current())
            print("Verified on creation:", len(lib.backups()), "backups in", lib.archives)
        except (ValueError, OSError) as exc:
            problem(str(exc))
        if sys.platform.startswith("linux") or mode == "wired":
            print("DISPLAY", os.getenv("DISPLAY") or "unset in this shell")
            if not os.getenv("DISPLAY"):
                print("Check the graphical desktop session. SSH may not have its DISPLAY.")
    if mode != "desktop":
        board = snapshot()
        print("Device", board["device"])
        if mode == "wired":
            if not gpio_access():
                problem("No accessible GPIO device. Check group membership and the GPIO backend.")
            else:
                print("GPIO device accessible. Pin state and wiring are untested.")
        power = board["power"]
        if power is None:
            print("Power flags unknown. Check vcgencmd availability.")
        else:
            print("Power now", ", ".join(power["now"]) or "clear")
            print("Power since boot", ", ".join(power["since_boot"]) or "clear")
            if power["now"]:
                problem("Active firmware flags. Check power and cooling.")
    log = store.home / "last-error.log"
    if log.is_file():
        print("Last recorded failure, which may predate this installation:", log)
        print(log.read_bytes()[-2048:].decode(errors="replace"))
    print("Check complete." if not failed else f"{len(failed)} issue(s) found.")
    return int(bool(failed))
