"""On-demand Pi releases. Only the tested revision pointer is switched."""

import os
import re
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from install import FORK, git_command
from results import replace_bytes


@contextmanager
def exclusive(home):
    """One practice writer or release change at a time, including across processes."""
    home.mkdir(parents=True, exist_ok=True)
    with (home / "writer.txt").open("a+b") as handle:
        if sys.platform == "win32":
            import msvcrt

            if not handle.tell():
                handle.write(b" ")
                handle.flush()
            handle.seek(0)
        else:
            import fcntl

        try:
            if sys.platform == "win32":
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(
                "PiMatTimer is in use. Close practice or finish the update first."
            ) from exc
        yield  # Closing the handle releases the lock, including on process exit.


def git(repo, *args):
    return subprocess.check_output(
        git_command("-C", repo, *args), text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    ).rstrip()


def revision(value):
    if not re.fullmatch(r"[a-f0-9]{40}", value):
        raise ValueError("Invalid release revision")
    return value


def ensure_solver(repo):
    """A plain clone has an empty module even when its separate release is complete."""
    if not (repo / ".gitmodules").is_file():
        return
    status = git(repo, "submodule", "status", "--recursive")
    if any(line.startswith(("+", "U")) for line in status.splitlines()):
        raise ValueError("Scrambler differs from the pinned revision. Check the submodule first.")
    if any(line.startswith("-") for line in status.splitlines()):
        git(repo, "submodule", "update", "--init", "--recursive")
        status = git(repo, "submodule", "status", "--recursive")
    if not status or any(not line.startswith(" ") for line in status.splitlines()):
        raise ValueError("Missing pinned scrambler. Check the checkout and network.")


class Releases:
    def __init__(self, home, checkout):
        self.home = Path(home)
        self.repo = Path(checkout).resolve()
        self.pointer = self.home / "active.txt"

    def read(self):
        try:
            lines = self.pointer.read_text(encoding="ascii").splitlines()
        except FileNotFoundError:
            return None, None
        if len(lines) not in (1, 2) or len(set(lines)) != len(lines):
            raise ValueError("Invalid release selection in active.txt")
        return revision(lines[0]), revision(lines[1]) if len(lines) == 2 else None

    def paths(self, commit):
        folder = self.home / "releases" / revision(commit)
        binary = "Scripts/python.exe" if os.name == "nt" else "bin/python"
        return folder / "app", folder / "venv" / binary

    def fetch(self):
        if git(self.repo, "remote", "get-url", "origin").removesuffix(".git") != FORK:
            raise ValueError("Expected origin to point to " + FORK)
        git(
            self.repo,
            "fetch",
            "--quiet",
            "--no-tags",
            "origin",
            "refs/heads/main:refs/remotes/origin/main",
        )
        return revision(git(self.repo, "rev-parse", "--verify", "refs/remotes/origin/main^{commit}"))

    def prepare(self, commit):
        app, python = self.paths(commit)
        app.parent.mkdir(parents=True, exist_ok=True)
        if not app.exists():
            # Export just the selected tree, including its pinned submodule. A failed
            # download cannot leave a partial checkout at the final path.
            with TemporaryDirectory(dir=app.parent) as tmp:
                src = Path(tmp) / "app"
                src.mkdir()
                git(src, "init", "--quiet")
                git(src, "fetch", "--quiet", "--no-tags", "--depth=1", self.repo, commit)
                git(src, "checkout", "--quiet", "--detach", commit)
                git(src, "submodule", "update", "--init", "--recursive")
                src.rename(app)
        self.check_source(commit)
        # Create the environment at its final path. Venv entry points are absolute.
        subprocess.run(
            [sys.executable, "-m", "venv", "--system-site-packages", python.parents[1]], check=True
        )
        subprocess.run(
            [
                python,
                "-B",
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--quiet",
                "-r",
                "requirements.txt",
            ],
            cwd=app,
            check=True,
        )

    def check_source(self, commit):
        app, _ = self.paths(commit)
        modules = git(app, "submodule", "status", "--recursive")
        if (
            git(app, "rev-parse", "HEAD") != commit
            or not modules
            or any(line.lstrip().startswith(("-", "+", "U")) for line in modules.splitlines())
            or git(app, "status", "--porcelain", "--untracked-files=all", "--ignored")
        ):
            raise ValueError("Release source changed or incomplete. Leaving active.txt untouched.")

    def _check_layout(self, commit):
        app, python = self.paths(commit)
        folder = app.parent
        if (
            folder.is_symlink()
            or not folder.is_dir()
            or {p.name for p in folder.iterdir()} != {"app", "venv"}
            or any(p.is_symlink() for p in (app, app / ".git", folder / "venv"))
            or not (app / ".git").is_dir()
            or not (app / "timer.py").is_file()
            or not python.is_file()
        ):
            raise ValueError("Unexpected release layout")
        self.check_source(commit)

    def inactive(self, *, archive=False):
        """Review spare-board builds. Only an explicit archive moves an idle app and its venv."""
        with exclusive(self.home):
            root = self.home.resolve()
            builds = self.home / "releases"
            backup = self.home / "backups/releases"
            if (
                self.pointer.is_symlink()
                or builds.resolve() != root / "releases"
                or backup.resolve() != root / "backups/releases"
            ):
                raise ValueError("Keep linked release or backup paths in place.")
            selected = self.read()
            for commit in selected:
                if not commit:
                    raise ValueError("Require both an active release and an offline rollback.")
                self._check_layout(commit)
            report = {}
            for path in sorted(builds.iterdir()):
                name = path.name
                if name in selected:
                    continue
                target = backup / name
                try:
                    self._check_layout(revision(name))
                except (ValueError, OSError, subprocess.CalledProcessError):
                    report[name] = "kept (unknown, incomplete or edited)"
                    continue
                if target.exists() or target.is_symlink():
                    report[name] = "kept (archive already exists)"
                elif archive:
                    if self.read() != selected:
                        raise ValueError("Release selection changed during cleanup.")
                    backup.mkdir(parents=True, exist_ok=True)
                    path.rename(target)
                    report[name] = "archived"
                else:
                    report[name] = "eligible"
            return report

    def verify(self, commit):
        self.check_source(commit)
        app, python = self.paths(commit)
        print("Testing", commit, flush=True)
        if (app / "verification.py").is_file():
            command = [
                "xvfb-run",
                "-a",
                "-s",
                "-screen 0 480x320x24 -nolisten tcp",
                python,
                "-B",
                "verification.py",
                "release",
            ]
        else:
            # Support an offline rollback to the original preview release.
            command = [python, "-B", "manage.py", "check", "display", "live"]
        subprocess.run(
            command,
            cwd=app,
            env={
                **os.environ,
                "PIMAT_HISTORY_REPO": str(self.repo),
                "PIMAT_LATENCY_PARENT": str(self.home / "releases"),
            },
            check=True,
            timeout=300,
        )
        self.check_source(commit)

    def smoke(self, commit):
        """Open the selected release with mock GPIO and save one disposable solve."""
        if self.read()[0] != commit:
            raise RuntimeError("Unexpected release after selection")
        app, python = self.paths(commit)
        # The previous release can predate this command. Only use its virtual mat API.
        probe = """
from miniscreen import virtual_mat
now = 0
with virtual_mat(lambda: now) as mat:
    for down in (True, False, True, False):
        mat.pad(0, down)
        mat.pad(1, down)
        mat.pump()
        now += 1_230_000_000
    if hasattr(mat, "wait_for_saves"):
        mat.wait_for_saves()
    image, _ = mat.capture()
    entries = mat.app.session.history.entries
    if mat.state != "idle" or image.size != (480, 320) or [s.value for s in entries] != [123]:
        raise RuntimeError("Virtual solve or screen did not survive activation")
"""
        with TemporaryDirectory() as temp:
            env = {**os.environ, "PIMAT_TEST_DISPLAY": "1", "HOME": temp, "XDG_DATA_HOME": temp}
            subprocess.run(
                [
                    "xvfb-run",
                    "-a",
                    "-s",
                    "-screen 0 480x320x24 -nolisten tcp",
                    python,
                    "-B",
                    "-c",
                    probe,
                ],
                cwd=app,
                env=env,
                check=True,
                timeout=40,
            )
        self.check_source(commit)

    def _switch(self, candidate, current):
        self.verify(candidate)
        if current == candidate:
            self.smoke(candidate)
            return
        prior = self.pointer.read_bytes() if current else None
        data = candidate + "\n" + (current + "\n" if current else "")
        replace_bytes(self.pointer, data.encode("ascii"))
        try:
            self.smoke(candidate)
        except BaseException:
            if prior is None:
                self.pointer.unlink()
            else:
                replace_bytes(self.pointer, prior)
            raise

    def deploy(self):
        with exclusive(self.home):
            self.install(self.fetch())

    def install(self, candidate):
        """Prepare and select an exact revision while the caller holds the writer lock."""
        current, previous = self.read()
        ensure_solver(self.repo)
        if current and candidate != current:
            git(self.repo, "merge-base", "--is-ancestor", current, candidate)
        if candidate not in (current, previous):
            self.prepare(candidate)
        self._switch(candidate, current)

    def rollback(self):
        with exclusive(self.home):
            current, previous = self.read()
            if not previous:
                raise ValueError("No previous release to roll back to.")
            self._switch(previous, current)

    def run_check(self, action):
        with exclusive(self.home):
            current, _ = self.read()
            if not current:
                raise ValueError("Deploy a release before running checks.")
            if action == "verify":
                self.verify(current)
                self.smoke(current)
            elif action == "benchmark":
                self.check_source(current)
                app, python = self.paths(current)
                # Releases have a shallow Git history. Read the old reference
                # code from the full checkout while measuring the active release.
                subprocess.run(
                    [python, "-B", "-u", "benchmark.py"],
                    cwd=app,
                    check=True,
                    env={**os.environ, "PIMAT_HISTORY_REPO": str(self.repo)},
                    timeout=300,
                )
            else:
                raise ValueError("Unknown check")
