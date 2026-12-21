"""Migration and recovery tests use only disposable histories."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile


def tiny_reserves(root):
    """Keep repeated backup and restore tests from rewriting megabytes to the SD card."""
    from storage import RESERVES

    bundled = root / "bundled"
    (bundled / "resources").mkdir(parents=True)
    for name in RESERVES:
        (bundled / name).write_bytes(b"R U\nF2 L\nD U\n")
    return patch("storage.BASE", bundled)


class StorageTests(unittest.TestCase):
    def setUp(self):
        from storage import Library

        self.temp = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(tiny_reserves(self.temp))
        self.home = self.temp / "local data"
        self.old = self.temp / "old timer"
        self.files = {
            "solves/solves3x3x3.txt": b"11.22 - R U\r\n" * 41 + bytes(65),
            "solves/solves3x3x3.before-repair.txt": b"\x00broken\n",
            "solves/solves4x4x4.txt": b"1:01.01 - Rw2 U\n",
            "resources/settings.txt": b"3x3x3\r\nNo\r\n3x3x3=4\r\n",
            "resources/scrambles333.txt": b"R U\nF2 L\nD U\n",
        }
        for name, data in self.files.items():
            file = self.old / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        self.library = Library(self.home, "wired")

    def assert_intact(self, root):
        for name, data in self.files.items():
            self.assertEqual((root / name).read_bytes(), data, name)

    def test_import_exactly_once_with_raw_tail_and_offline_position(self):
        lib = self.library
        active = lib.ensure(self.old)
        self.assert_intact(active)
        self.assert_intact(self.old)
        self.assertEqual(lib.ensure(self.old), active)
        self.assertEqual(len(list(lib.backups())), 1)
        game = lib.session(live=False)
        try:
            assert game.history is not None
            self.assertEqual(len(game.history.entries), 41)
            self.assertEqual(game.history.excluded, 1)
            self.assertEqual(game.scramble, "F2 L")
            self.assertEqual(game.history.path.parent, active / "solves")
            self.assertEqual(game.settings, active / "resources/settings.txt")
        finally:
            game.close()
        self.assert_intact(self.old)

    def test_restore_makes_a_recoverable_copy_before_switching(self):
        lib = self.library
        old_root = lib.ensure(self.old)
        original = lib.backup()
        changed = b"2.34 - R U\n"
        (old_root / "solves/solves3x3x3.txt").write_bytes(changed)
        before = set(lib.backups())
        lib.restore(original)
        self.assertNotEqual(lib.current(), old_root)
        self.assert_intact(lib.current())
        (recovery,) = set(lib.backups()) - before
        lib.restore(recovery)
        self.assertEqual((lib.current() / "solves/solves3x3x3.txt").read_bytes(), changed)

    def test_bad_or_modified_archives_and_failed_switch_leave_live_bytes(self):
        lib = self.library
        active = lib.ensure(self.old)
        backup = lib.backup()
        for member in ("../escape", "solves/solves3x3x3.txt", "C:/x", "solves/..\\escape"):
            with self.subTest(member=member):
                bad = self.temp / "bad.zip"
                with ZipFile(backup) as source, ZipFile(bad, "w") as target:
                    for name in source.namelist():
                        if name != member:
                            target.writestr(name, source.read(name))
                    target.writestr(member, b"not the original")
                with self.assertRaises(ValueError):
                    lib.restore(bad)
                self.assertEqual(lib.current(), active)
                self.assert_intact(active)
        with (
            patch("storage.replace_bytes", side_effect=OSError("power cut")),
            self.assertRaises(OSError),
        ):
            lib.restore(backup)
        self.assertEqual(lib.current(), active)
        self.assert_intact(active)

    def test_migration_cannot_replace_a_different_history(self):
        lib = self.library
        active = lib.ensure(self.old)
        (self.old / "solves/solves3x3x3.txt").write_bytes(b"0.01 - R\n")
        with self.assertRaisesRegex(ValueError, "history"):
            lib.migrate(self.old)
        self.assert_intact(active)

    def test_desktop_import_stays_separate_from_wired_exports(self):
        from storage import Library
        from webserver import server

        original = self.home / "solves"
        original.mkdir(parents=True)
        (original / "solves3x3x3.txt").write_bytes(b"0.20 - U\n")
        (original / "settings.txt").write_bytes(b"4x4x4\nYes\n")
        wire = self.library.ensure(self.old)
        desktop = Library(self.home, "desktop")
        other = desktop.ensure()
        self.assertEqual((other / "resources/settings.txt").read_bytes(), b"4x4x4\nYes\n")
        self.assertEqual((other / "solves/solves3x3x3.txt").read_bytes(), b"0.20 - U\n")
        self.assertNotEqual(other, wire)
        with self.assertRaisesRegex(ValueError, "profile"):
            desktop.restore(self.library.backup())
        with (
            patch.object(server, "BASE", self.temp),
            patch.dict(server.app.config, SOLVES=wire / "solves"),
        ):
            with server.app.test_client() as client:
                with client.get("/solves3x3x3.txt") as response:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.data, self.files["solves/solves3x3x3.txt"])

    def test_wired_start_never_changes_checkout_or_bundled_reserves(self):
        import timer
        from storage import Library

        clean = self.temp / "fresh"
        (clean / "resources").mkdir(parents=True)
        (clean / "resources/settings.txt").write_bytes(b"3x3x3\nNo")
        lib = Library(self.home, "wired")
        active = lib.ensure(clean)
        before = (active / "resources/scrambles333.txt").read_bytes()
        with (
            patch.object(timer, "BASE", clean),
            patch.object(timer, "data_home", return_value=self.home),
        ):
            game = timer.open_session(keyboard=False, live=False)
            self.assertEqual(game.solves, active / "solves")
            game.close()
        self.assertEqual((clean / "resources/settings.txt").read_bytes(), b"3x3x3\nNo")
        self.assertFalse((clean / "solves").exists())
        self.assertEqual((active / "resources/scrambles333.txt").read_bytes(), before)

    def test_broken_selection_never_creates_an_empty_replacement(self):
        lib = self.library
        active = lib.ensure(self.old)
        lib.pointer.write_text("../unknown\n")
        with self.assertRaises(ValueError):
            lib.ensure()
        self.assert_intact(active)

    def test_missing_reserve_cannot_be_mistaken_for_a_healthy_installation(self):
        lib = self.library
        active = lib.ensure(self.old)
        (active / "resources/scrambles777.txt").unlink()
        with self.assertRaisesRegex(ValueError, "missing"):
            lib.current()
        self.assert_intact(active)
