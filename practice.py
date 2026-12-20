"""Solve storage and timing for the Tk timer and its isolated tests."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import os
from pathlib import Path

from results import format_time, parse_time, replace_bytes, trimmed
from scrambles import Scrambles
from timing import PadTimer

PUZZLES = tuple(f"{n}x{n}x{n}" for n in range(2, 8))
BASE = Path(__file__).resolve().parent


def data_home():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return base / "PiMatTimer"


@dataclass(frozen=True)
class Solve:
    value: int
    scramble: str
    line: int


class History:
    """Keep valid rows indexed. Only remove an explicitly selected, unchanged line."""

    def __init__(self, path):
        self.path = Path(path)
        self.load()

    def _stamp(self):
        try:
            st = self.path.stat()
            return st.st_ino, st.st_size, st.st_mtime_ns
        except FileNotFoundError:
            return None

    def load(self):
        self.stamp = self._stamp()
        raw = self.path.read_bytes() if self.stamp else b""
        self.needs_newline = bool(raw and not raw.endswith(b"\n"))
        self.entries = []
        self.excluded = 0
        self.records = {1: None, 5: None, 12: None}
        for number, record in enumerate(raw.splitlines()):
            text, _, moves = record.partition(b" - ")
            value = parse_time(text.decode("ascii", "replace"))
            scramble = moves.decode("ascii", "replace").strip()
            if (value is None or not scramble or not scramble.isascii()
                    or not scramble.isprintable() or b"\x00" in record):
                self.excluded += 1
                continue
            self._add(Solve(value, scramble, number))

    def average(self, n):
        if len(self.entries) >= n:
            return trimmed([s.value for s in self.entries[-n:]])
        return None

    def _add(self, entry):
        self.entries.append(entry)
        for size in self.records:
            score = entry.value if size == 1 else self.average(size)
            current = self.records[size]
            if score is not None and (current is None or score < current):
                self.records[size] = score

    def append(self, value, scramble):
        if self.stamp != self._stamp():
            self.load()
        prefix = b"\n" if self.needs_newline else b""
        data = prefix + f"{format_time(value)} - {scramble}\n".encode("ascii")
        # Keep an interrupted final fragment verbatim and start a fresh line after it.
        with self.path.open("ab") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        self.stamp = self._stamp()
        self.needs_newline = False
        self._add(Solve(value, scramble.strip(), len(self.entries) + self.excluded))

    def remove(self, index):
        if not 0 <= index < len(self.entries) or self.stamp != self._stamp():
            raise ValueError("History changed. Reload before removing a solve.")
        entry = self.entries[index]
        lines = self.path.read_bytes().splitlines(keepends=True)
        value, _, moves = lines[entry.line].partition(b" - ")
        if (parse_time(value.decode("ascii", "replace")) != entry.value
                or moves.decode("ascii", "replace").strip() != entry.scramble):
            raise ValueError("Selected solve changed")
        del lines[entry.line]
        replace_bytes(self.path, b"".join(lines))
        self.load()


class Practice:
    """One writer per practice directory. Input timestamps use one monotonic clock."""

    def __init__(self, solves, resources=BASE / "resources", settings=None, *, live=True):
        self.solves = Path(solves)
        self.solves.mkdir(parents=True, exist_ok=True)
        self.settings = Path(settings) if settings else self.solves / "settings.txt"
        self.timer = PadTimer()
        self.warning = ""
        lines = []
        if self.settings.is_file():
            lines = self.settings.read_text(encoding="ascii", errors="replace").splitlines()
        self.puzzle = lines[0].strip() if lines and lines[0].strip() in PUZZLES else "3x3x3"
        self.inspection = len(lines) > 1 and lines[1].strip() == "Yes"
        offsets = {}
        for line in lines[2:]:
            key, _, value = line.partition("=")
            if key in PUZZLES and value.isdigit() and len(value) <= 16:
                offsets[key] = int(value)
        self.pool = ThreadPoolExecutor(max_workers=1) if live else None
        self.scrambles = Scrambles(resources, self.pool, offsets)
        self.history = None
        self.cube_scramble = None
        try:
            self._change(self.puzzle, self.inspection, advance=True)
        except Exception:
            self.close()
            raise

    @property
    def idle(self):
        return self.timer.state == "idle" and not any(self.timer.down)

    def cancel(self):
        self.timer = PadTimer()

    def _save_preferences(self, puzzle, inspection):
        lines = [puzzle, "Yes" if inspection else "No"]
        lines.extend(f"{key}={val}" for key, val in sorted(self.scrambles.offsets.items()))
        contents = ("\n".join(lines) + "\n").encode("ascii")
        if not self.settings.exists() or self.settings.read_bytes() != contents:
            replace_bytes(self.settings, contents)

    def _change(self, puzzle, inspection, *, advance):
        # Publish the puzzle, history and scramble together. A damaged reserve or
        # failed settings write must never route the next solve to a different file.
        history = self.history
        if history is None or puzzle != self.puzzle:
            history = History(self.solves / f"solves{puzzle}.txt")
        offsets = self.scrambles.offsets.copy()
        try:
            scramble = self.scrambles.take(puzzle) if advance else self.cube_scramble
            self._save_preferences(puzzle, inspection)
        except (OSError, ValueError):
            self.scrambles.offsets = offsets
            raise
        self.puzzle, self.inspection = puzzle, inspection
        self.history, self.scramble = history, scramble
        if puzzle == "3x3x3":
            self.cube_scramble = scramble

    def configure(self, puzzle, inspection):
        if not self.idle or puzzle not in PUZZLES or type(inspection) is not bool:
            raise ValueError("Choose a puzzle and inspection option with both pads released")
        # Back from the gear menu restores the last 3x3 diagram. Other puzzles
        # draw the next reserve line, even when only inspection was changed.
        self._change(puzzle, inspection, advance=puzzle != "3x3x3" or self.cube_scramble is None)

    def skip(self):
        if not self.idle:
            raise ValueError("Release both pads before changing the scramble")
        self._change(self.puzzle, self.inspection, advance=True)

    def edge(self, index, pressed, timestamp):
        previous = self.timer.state
        self.timer.edge(index, pressed, timestamp, self.inspection)
        if previous != "stopped" and self.timer.state == "stopped":
            try:
                self.history.append(self.timer.result, self.scramble)
            except OSError:
                self.warning = f"Could not confirm save for {format_time(self.timer.result)}. Check storage."
                return
            self.warning = ""
            try:
                self._change(self.puzzle, self.inspection, advance=True)
            except (OSError, ValueError):
                self.warning = "Solve saved. Check the scramble files and settings."

    def close(self):
        self.scrambles.close()
        if self.pool:
            self.pool.shutdown(wait=True, cancel_futures=True)
