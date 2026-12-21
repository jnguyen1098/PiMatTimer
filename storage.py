"""Versioned user data. Callers hold the same profile lock as the running timer."""

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZIP_STORED, BadZipFile, ZipFile

from practice import BASE, Practice
from results import replace_bytes

RESERVES = tuple(f"resources/scrambles{str(n) * 3}.txt" for n in range(2, 8))
SETTINGS = "resources/settings.txt"
REQUIRED = {*RESERVES, SETTINGS}
Files = dict[str, bytes]


def _validate(files: Files) -> None:
    if not REQUIRED <= files.keys() or len({name.casefold() for name in files}) != len(files):
        raise ValueError("Incomplete or ambiguous timer data")
    for name in files:
        if name in REQUIRED:
            continue
        if not re.fullmatch(r"solves/[\w .()'~-]+\.txt", name) or Path(name).stem.upper() in {
            "AUX",
            "CON",
            "PRN",
            "NUL",
            *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10)),
        }:
            raise ValueError(f"Unexpected solve file {name!r}. Keep the original folder intact.")


def _snapshot(root: Path, *, legacy=False, keyboard=False) -> Files:
    solves = root / "solves"
    resources = root / "resources"
    if solves.is_symlink() or resources.is_symlink():
        raise ValueError("Use a regular timer directory, without linked data folders")
    files = {}
    for key in REQUIRED:
        path = root / key
        if keyboard and key == SETTINGS:
            path = solves / "settings.txt"
        if path.is_symlink():
            raise ValueError(f"Unexpected linked file {path}")
        if legacy and not path.exists():
            files[key] = b"3x3x3\nNo" if key == SETTINGS else (BASE / key).read_bytes()
        else:
            files[key] = path.read_bytes()
    if solves.exists():
        for path in solves.iterdir():
            if path.name == ".gitignore" or (keyboard and path.name == "settings.txt"):
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Unexpected item in solve directory: {path}")
            files["solves/" + path.name] = path.read_bytes()
    _validate(files)
    return files


def _hashes(files: Files):
    return {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}


class Library:
    """Only the small pointer changes when a complete snapshot is restored."""

    def __init__(self, home, profile):
        if profile not in ("desktop", "wired"):
            raise ValueError("Choose desktop or wired data")
        self.home = Path(home)
        self.profile = profile
        self.base = self.home / profile
        self.pointer = self.base / "current-data.txt"
        self.versions = self.base / "data"
        self.archives = self.home / "backups"

    def current(self) -> Path:
        name = self.pointer.read_text(encoding="ascii").strip()
        if not re.fullmatch("[0-9a-f]{32}", name):
            raise ValueError("Invalid data selection. Check backups before continuing.")
        active = self.versions / name
        folders = (active, active / "solves", active / "resources")
        if any(path.is_symlink() or not path.is_dir() for path in folders) or any(
            (active / key).is_symlink() or not (active / key).is_file() for key in REQUIRED
        ):
            raise ValueError("Selected timer data is missing. Check backups before continuing.")
        return active

    def _publish(self, files: Files) -> Path:
        _validate(files)
        self.versions.mkdir(parents=True, exist_ok=True)
        target = self.versions / uuid4().hex
        with TemporaryDirectory(dir=self.versions) as staging:
            draft = Path(staging) / "snapshot"
            (draft / "solves").mkdir(parents=True)
            (draft / "resources").mkdir()
            for name, data in files.items():
                replace_bytes(draft / name, data)
            if _snapshot(draft) != files:
                raise ValueError("Staged timer data changed before selection")
            draft.rename(target)
        replace_bytes(self.pointer, (target.name + "\n").encode("ascii"))
        return target

    def ensure(self, legacy=None) -> Path:
        if self.pointer.exists():
            return self.current()
        if self.versions.exists() and any(self.versions.iterdir()):
            raise ValueError("Data exists without a selection. Inspect backups before continuing.")
        if legacy is not None:
            return self.migrate(legacy)
        if self.profile == "desktop" and (self.home / "solves").exists():
            return self.migrate(self.home)
        files = {name: (BASE / name).read_bytes() for name in RESERVES}
        files[SETTINGS] = b"3x3x3\nNo"
        return self._publish(files)

    def migrate(self, source) -> Path:
        root = Path(source).expanduser().resolve(strict=True)
        if not (root / "solves").is_dir() and not (root / SETTINGS).is_file():
            raise ValueError("Expected an old PiMatTimer checkout with solves or settings")
        keyboard = self.profile == "desktop"
        files = _snapshot(root, legacy=True, keyboard=keyboard)
        if self.pointer.exists():
            active = self.current()
            existing = _snapshot(active)
            if existing == files:
                return active
            if any(key.startswith("solves/") for key in existing):
                raise ValueError("This profile already has a different history. Back it up first.")
            self.backup()
        self._archive(files)
        if files != _snapshot(root, legacy=True, keyboard=keyboard):
            raise ValueError("The old timer data changed. Close the timer and retry.")
        return self._publish(files)

    def backups(self):
        return sorted(self.archives.glob(f"{self.profile}-*.zip"))

    def _archive(self, files: Files) -> Path:
        self.archives.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        target = self.archives / f"{self.profile}-{stamp}-{uuid4().hex[:12]}.zip"
        index = {"version": 1, "profile": self.profile, "sha256": _hashes(files)}
        with TemporaryDirectory(dir=self.archives) as staging:
            candidate = Path(staging) / target.name
            with candidate.open("xb") as out:
                with ZipFile(out, "w") as archive:
                    archive.writestr("manifest.json", json.dumps(index, sort_keys=True))
                    for name in sorted(files):
                        archive.writestr(name, files[name])
                out.flush()
                os.fsync(out.fileno())
            if self._read_archive(candidate) != files:
                raise ValueError("Backup verification failed")
            candidate.rename(target)
        return target

    def _read_archive(self, path: Path) -> Files:
        try:
            with ZipFile(path) as archive:
                names = archive.namelist()
                if len(names) != len(set(names)) or any(
                    item.compress_type != ZIP_STORED or item.flag_bits & 1 for item in archive.infolist()
                ):
                    raise ValueError("Expected uncompressed, unique timer files")
                index = json.loads(archive.read("manifest.json"))
                if not isinstance(index, dict) or index.get("version") != 1:
                    raise ValueError("Unknown timer backup version")
                if index.get("profile") != self.profile:
                    raise ValueError("Backup belongs to another profile")
                files = {k: archive.read(k) for k in names if k != "manifest.json"}
        except (KeyError, BadZipFile, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("Not an intact PiMatTimer backup") from exc
        _validate(files)
        if index.get("sha256") != _hashes(files):
            raise ValueError("Backup checksum mismatch")
        return files

    def backup(self) -> Path:
        active = self.current()
        files = _snapshot(active)
        result = self._archive(files)
        if files != _snapshot(active):
            raise ValueError("Data changed during backup. Close the timer and retry.")
        return result

    def restore(self, path) -> Path:
        files = self._read_archive(Path(path).expanduser())
        if self.pointer.exists():
            self.backup()
        return self._publish(files)

    def session(self, *, live=True) -> Practice:
        active = self.current()
        return Practice(active / "solves", active / "resources", active / SETTINGS, live=live)
