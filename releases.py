"""On-demand Pi releases. Only the tested revision pointer is switched."""

from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from results import replace_bytes

FORK = "https://github.com/jnguyen1098/PiMatTimer"


@contextmanager
def exclusive(home):
    """One practice writer or release change at a time, including across processes."""
    home.mkdir(parents=True, exist_ok=True)
    with (home / "writer.txt").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            if not handle.tell():
                handle.write(b" ")
                handle.flush()
            handle.seek(0)
        else:
            import fcntl

        try:
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("PiMatTimer is in use. Close practice or finish the update first.") from exc
        yield  # Closing the handle releases the lock, including on process exit.


def git(repo, *args):
    return subprocess.check_output(
        ["git", "-C", repo, *args], text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    ).strip()


def revision(value):
    if not re.fullmatch(r"[a-f0-9]{40}", value):
        raise ValueError("Invalid release revision")
    return value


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
        return folder / "app", folder / "venv" / "bin" / "python"

    def fetch(self):
        if git(self.repo, "remote", "get-url", "origin").removesuffix(".git") != FORK:
            raise ValueError("Expected origin to point to " + FORK)
        git(self.repo, "fetch", "--quiet", "--no-tags", "origin",
            "refs/heads/main:refs/remotes/origin/main")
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
        subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", python.parents[1]],
                       check=True)
        subprocess.run([python, "-B", "-m", "pip", "install", "--disable-pip-version-check",
                        "--quiet", "-r", "requirements.txt"], cwd=app, check=True)

    def check_source(self, commit):
        app, _ = self.paths(commit)
        modules = git(app, "submodule", "status", "--recursive")
        if (git(app, "rev-parse", "HEAD") != commit
                or not modules or any(line.lstrip().startswith(("-", "+", "U"))
                                      for line in modules.splitlines())
                or git(app, "status", "--porcelain", "--untracked-files=all", "--ignored")):
            raise ValueError("Release source changed or incomplete. Leaving active.txt untouched.")

    def verify(self, commit):
        self.check_source(commit)
        app, python = self.paths(commit)
        print("Testing", commit, flush=True)
        subprocess.run([python, "-B", "manage.py", "check", "display", "live"],
                       cwd=app, env={**os.environ, "PIMAT_HISTORY_REPO": str(self.repo)}, check=True, timeout=300)
        self.check_source(commit)

    def _switch(self, candidate, current):
        self.verify(candidate)
        if current != candidate:
            data = candidate + "\n" + (current + "\n" if current else "")
            replace_bytes(self.pointer, data.encode("ascii"))

    def deploy(self):
        with exclusive(self.home):
            current, previous = self.read()
            candidate = self.fetch()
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
            elif action == "benchmark":
                self.check_source(current)
                app, python = self.paths(current)
                # Releases have a shallow Git history. Read the old reference
                # code from the full checkout while measuring the active release.
                subprocess.run([python, "-B", "-u", "benchmark.py"], cwd=app, check=True,
                               env={**os.environ, "PIMAT_HISTORY_REPO": str(self.repo)},
                               timeout=300)
            else:
                raise ValueError("Unknown check")
