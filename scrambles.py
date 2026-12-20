"""Reuse one background Node solver, with a read-only reserve for every puzzle."""

import logging
from pathlib import Path
import re
import subprocess
from threading import Lock, Timer

logger = logging.getLogger(__name__)
LIB = Path(__file__).resolve().parent / "pyTwistyScrambler/pyTwistyScrambler/js_resources"

# Same script order, entry points and default lengths as the pinned Python wrappers.
# Load only the selected puzzle. Each request is a blank line, never program text.
WORKER = r"""
const fs = require("fs");
const path = require("path");
const [root, size] = process.argv.slice(1);
const base = ["mathlib", "scramble", "scramble_333_edit"];
const mega = [...base, "megascramble"];
const [names, expression] = {
  2: [["mathlib", "2x2x2"], "scramble_222.getRandomScramble()"],
  3: [["mathlib", "scramble", "cross", "scramble_333_edit"], "scramble_333.getRandomScramble()"],
  4: [[...base, "scramble_444"], "scramble_444.getRandomScramble()"],
  5: [mega, "megaScrambler.get555WCAScramble(60)"],
  6: [mega, "megaScrambler.get666WCAScramble(80)"],
  7: [mega, "megaScrambler.get777WCAScramble(100)"]
}[size];
const source = names.map(n => fs.readFileSync(path.join(root, n + ".js"), "utf8")).join("\n");
const next = new Function(source + "\nreturn () => " + expression)();
require("readline").createInterface({ input: process.stdin, terminal: false })
  .on("line", () => process.stdout.write(next() + "\n"));
"""


class Solver:
    """One caller (the prefetch thread). The UI can interrupt a slow solve on exit."""

    def __init__(self, puzzle):
        if puzzle not in {f"{n}x{n}x{n}" for n in range(2, 8)}:
            raise ValueError("Unsupported puzzle")
        self.puzzle = puzzle
        self.lock = Lock()
        self.closed = False
        self.child = None

    def _stop(self):
        if self.child is not None:
            self.child.kill()
            self.child.wait()
            self.child.stdin.close()
            self.child.stdout.close()
            self.child = None

    def close(self):
        with self.lock:
            self.closed = True
            self._stop()

    def next(self):
        with self.lock:
            if self.closed:
                raise RuntimeError("Solver closed")
            if self.child is not None and self.child.poll() is not None:
                self._stop()
            if not self.child:
                self.child = subprocess.Popen(
                    ["node", "-e", WORKER, LIB, self.puzzle[0]],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            proc = self.child
        deadline = Timer(45, proc.kill)
        deadline.start()
        try:
            proc.stdin.write(b"\n")
            proc.stdin.flush()
            line = proc.stdout.readline(4096)
            value = line.decode("ascii").rstrip("\r\n")
            if not line.endswith(b"\n") or not valid_moves(value, self.puzzle):
                raise ValueError("No valid scramble from Node")
            return value
        except (OSError, ValueError):
            with self.lock:
                self._stop()
            raise
        finally:
            deadline.cancel()


def valid_moves(text, puzzle):
    moves = text.split()
    pattern = r"[URFDLB][2']?" if puzzle[0] in "23" else r"3?[URFDLB]w?[2']?"
    return bool(moves) and all(re.fullmatch(pattern, move) for move in moves)


def read_next(stream, offset, puzzle="3x3x3"):
    stream.seek(offset)
    if offset > 0:
        stream.seek(offset - 1)
        if stream.read(1) != b"\n":
            # The file was replaced or line endings changed. Never use a partial move.
            stream.seek(0)
    for _ in range(2):
        for line in stream:
            if line.isascii() and b"\x00" not in line:
                text = line.decode("ascii").rstrip("\r\n")
                if valid_moves(text, puzzle):
                    return text, stream.tell()
        logger.warning("End of offline scramble reserve, restarting from the beginning")
        stream.seek(0)
    raise ValueError("Empty scramble reserve")


class Scrambles:
    def __init__(self, resources, pool, offsets):
        self.resources = Path(resources)
        self.pool = pool
        self.offsets = offsets
        self.solver = None
        self.pending = None

    def buffered(self, puzzle):
        name = "scrambles" + puzzle.replace("x", "") + ".txt"
        with (self.resources / name).open("rb") as stream:
            value, self.offsets[puzzle] = read_next(stream, self.offsets.get(puzzle, 0), puzzle)
        return value

    def close(self):
        if self.pending:
            self.pending.cancel()
        if self.solver:
            self.solver.close()

    def take(self, puzzle):
        if self.pool is None:
            return self.buffered(puzzle)
        if self.solver is None or self.solver.puzzle != puzzle:
            self.close()
            self.solver = Solver(puzzle)
            self.pending = None
        value = None
        if self.pending is None or self.pending.done():
            if self.pending is not None and not self.pending.cancelled():
                error = self.pending.exception()
                if error is None:
                    value = self.pending.result()
                else:
                    logger.warning("Live scrambler failed for %s, using reserve: %s", puzzle, error)
            self.pending = self.pool.submit(self.solver.next)
        return value or self.buffered(puzzle)
