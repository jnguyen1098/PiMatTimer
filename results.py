"""Solve files stay in their original text format. Arithmetic uses centiseconds."""

import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile


def parse_time(text):
    match = re.fullmatch(r"(?:([0-9]{1,8}):)?([0-9]{1,8})\.([0-9]{2})", text)
    if not match:
        return None
    minutes, seconds, hundredths = match.groups()
    if minutes is not None and int(seconds) >= 60:
        return None
    return (int(minutes or 0) * 60 + int(seconds)) * 100 + int(hundredths)


def format_time(value):
    if value is None:
        return ""
    minutes, remainder = divmod(value, 6000)
    seconds, hundredths = divmod(remainder, 100)
    prefix = f"{minutes}:{seconds:02d}" if minutes else str(seconds)
    return f"{prefix}.{hundredths:02d}"


def trimmed(window):
    """Drop one slowest and one fastest. Round half up to a centisecond."""
    if len(window) < 3 or None in window:
        return None
    total = sum(window) - max(window) - min(window)
    count = len(window) - 2
    return (total + count // 2) // count


def best(times, size):
    if size == 1:
        candidates = iter(times)
    else:
        candidates = (trimmed(times[i - size : i]) for i in range(size, len(times) + 1))
    return min((t for t in candidates if t is not None), default=None)


def remove_solve(lines, number, expected):
    if not 1 <= number <= len(lines):
        raise ValueError("No such solve")
    if lines[number - 1].partition(b" - ")[0] != expected.encode("ascii"):
        raise ValueError("Solve has changed")
    return lines[: number - 1] + lines[number:]


def replace_bytes(path, data):
    """Publish one complete file on the same filesystem as the original."""
    path = Path(path)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        try:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            Path(temp.name).replace(path)
        finally:
            temp.close()
            if Path(temp.name).exists():
                Path(temp.name).unlink()
