"""Exercise the old-OS bridge without touching a physical mat, its pins or its files."""

import ast
import hashlib
import json
import os
import shlex
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from zipfile import ZipFile

import armhf
from storage import RESERVES, Library

COMMIT = "a" * 40
SOLVES = "solves/solves3x3x3.txt"


def original(user):
    source = user / "PiMatTimer"
    (user / "Desktop").mkdir(parents=True)
    (user / "Desktop/run-timer").write_bytes(b"old launcher\n")
    data = {name: b"R U\nF2 L\nD U\n" for name in RESERVES}
    data["resources/settings.txt"] = b"3x3x3\nNo"
    data[SOLVES] = b"11.22 - R U\r\n"
    data["solves/solves3x3x3.before-repair.txt"] = data[SOLVES] + bytes(65)
    for name, content in data.items():
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return data


def entry(user):
    desktop = user / "Desktop/PiMatTimer Modern.desktop"
    line = next(s for s in desktop.read_text().splitlines() if s.startswith("Exec="))
    return shlex.split(line[5:])


class BridgeTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.user = root / "test user"
        self.data = original(self.user)
        self.home = self.user / ".local/share/PiMatTimer"
        self.library = Library(self.home, "wired")
        self.bundle = root / "test.zip"
        self.check = Mock()
        self.archive()
        self.start = self.enterContext(patch.object(armhf, "seed", side_effect=self.seed))

    def seed(self, release, stage, source):
        self.assertTrue((release / "app/timer.py").is_file())
        self.assertFalse((self.home / "wired").exists())
        armhf.copy_data(stage, source)

    def archive(self, name="app/timer.py", content=b"test", checksum=None):
        with ZipFile(self.bundle, "w") as archive:
            archive.writestr(name, content)
            digest = checksum or hashlib.sha256(content).hexdigest()
            archive.writestr("manifest.json", json.dumps({"revision": COMMIT, "files": {name: digest}}))

    def install(self):
        armhf.install(self.bundle, self.user, self.check)

    def test_standalone_program_parses_on_legacy_python(self):
        ast.parse(Path(armhf.__file__).read_text(encoding="utf-8"), feature_version=(3, 7))

    def test_publishes_independent_bytes_and_keeps_original_launcher(self):
        self.install()
        self.assertGreaterEqual(self.check.call_count, 2)
        current = self.library.current()
        for name, data in self.data.items():
            self.assertEqual((current / name).read_bytes(), data)
            self.assertFalse((current / name).samefile(self.user / "PiMatTimer" / name))
        (backup,) = self.library.backups()
        self.assertEqual(self.library._read_archive(backup), self.data)
        launcher = self.home / "bin/run-timer-modern"
        self.assertEqual(entry(self.user), [launcher.as_posix()])
        script = launcher.read_text()
        self.assertIn(COMMIT, script)
        self.assertIn("ld-linux-armhf.so.3", script)
        self.assertNotIn(str(self.start.call_args.args[1]), script)
        self.assertEqual((self.user / "Desktop/run-timer").read_bytes(), b"old launcher\n")
        (current / SOLVES).write_bytes(b"new result\n")
        with self.assertRaises(FileExistsError):
            self.install()
        self.assertEqual((current / SOLVES).read_bytes(), b"new result\n")
        self.assertEqual((self.user / "PiMatTimer" / SOLVES).read_bytes(), self.data[SOLVES])
        self.start.assert_called_once()

    def test_unsafe_or_damaged_bundle_does_not_publish(self):
        for name, digest in [
            ("app/../../escape", None),
            ("runtime/lib/x", "0" * 64),
            ("/absolute", None),
        ]:
            with self.subTest(name=name):
                self.archive(name, checksum=digest)
                with self.assertRaises(ValueError):
                    self.install()
                self.assert_unpublished()
        self.start.assert_not_called()

    def assert_unpublished(self):
        self.assertFalse((self.home / "wired").exists())
        self.assertFalse((self.home / "bin/run-timer-modern").exists())
        self.assertFalse((self.user / "Desktop/PiMatTimer Modern.desktop").exists())

    def test_failed_migration_and_low_power_never_publish(self):
        self.start.side_effect = RuntimeError("migration failed")
        with self.assertRaisesRegex(RuntimeError, "migration"):
            self.install()
        self.assert_unpublished()
        self.check.side_effect = RuntimeError("low voltage")
        with self.assertRaisesRegex(RuntimeError, "voltage"):
            self.install()
        self.assert_unpublished()

    def test_conflicting_launcher_stops_before_copy(self):
        existing = self.user / "Desktop/PiMatTimer Modern.desktop"
        existing.write_bytes(b"unrelated")
        with self.assertRaises(FileExistsError):
            self.install()
        self.assertEqual(existing.read_bytes(), b"unrelated")
        self.start.assert_not_called()

    def test_last_power_check_and_desktop_failure_leave_no_partial_install(self):
        self.check.side_effect = [None, None, RuntimeError("voltage")]
        with self.assertRaisesRegex(RuntimeError, "voltage"):
            self.install()
        self.assert_unpublished()
        self.check.side_effect = None
        link = os.link

        def refuse_entry(source, target):
            if target.name == armhf.DESKTOP:
                raise OSError("desktop unavailable")
            link(source, target)

        with patch("armhf.os.link", side_effect=refuse_entry):
            with self.assertRaisesRegex(OSError, "desktop unavailable"):
                self.install()
        self.assert_unpublished()
        self.install()
        self.assertEqual((self.library.current() / SOLVES).read_bytes(), self.data[SOLVES])

    def test_in_memory_capture_keeps_the_original_download_and_skips_scrot(self):
        from webserver import server

        with patch.dict(server.app.config, CAPTURE_PNG=lambda: b"synthetic png"):
            with patch.object(server, "check_output", side_effect=AssertionError("legacy scrot")):
                response = server.app.test_client().get("/screenshot")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, b"synthetic png")
                self.assertEqual(response.mimetype, "image/png")
                self.assertIn("screenschot.png", response.headers["Content-Disposition"])
                response.close()

    def test_power_needs_consecutive_clear_samples_and_ignores_history(self):
        with (
            patch("armhf.time.sleep"),
            patch("armhf.power", side_effect=[0xD0000, 0xD0005, 0xD0000, 0xD0000]) as read,
        ):
            armhf.wait_power()
            self.assertEqual(read.call_count, 4)
        with patch("armhf.time.sleep"), patch("armhf.power", return_value=0xD0008):
            with self.assertRaises(RuntimeError):
                armhf.wait_power()

    def test_package_contains_program_and_artwork_never_working_data(self):
        source = self.user / "PiMatTimer"
        for filename in armhf.PROGRAM:
            path = source / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"test app")
        (source / "resources/logo.gif").write_bytes(b"artwork")
        (source / "private.py").write_bytes(b"unrelated")
        runtime = self.user / "runtime"
        for path in (runtime / armhf.LOADER, runtime / armhf.PYTHON):
            path.parent.mkdir(parents=True)
            path.write_bytes(b"test binary")
        armhf.bundle(source, COMMIT, runtime, [], self.bundle)
        with ZipFile(self.bundle) as package:
            names = set(package.namelist())
            self.assertTrue({"app/resources/logo.gif", "__main__.py", "manifest.json"} <= names)
            for key in (*self.data, "private.py"):
                self.assertNotIn("app/" + key, names)
            self.assertEqual(package.read("app/armhf.py"), package.read("__main__.py"))
            manifest = json.loads(package.read("manifest.json"))
            self.assertEqual(COMMIT, manifest["revision"])
            for member, digest in manifest["files"].items():
                self.assertEqual(hashlib.sha256(package.read(member)).hexdigest(), digest)

    def test_command_uses_builder(self):
        import manage

        with patch.object(armhf, "package", return_value=0) as make:
            self.assertEqual(manage.main(["package", "armhf"]), 0)
        make.assert_called_once_with()


# Only the disposable copy gets this fixture. The production launcher and timer stay byte-identical.
SITE = """
import os, sys, struct, traceback
from pathlib import Path
try:
    sys.path.insert(0, os.getcwd())
    import timer
    from gpiozero import Device
    from gpiozero.pins.mock import MockFactory
    from webserver import server
    Device.pin_factory = MockFactory()
    timer.Stopwatch.connect_webserver = lambda *a: None
    timer.Stopwatch.sleep_display = timer.Stopwatch.shutdown = lambda *a: None
    original = timer.Stopwatch.__init__
    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.root.update_idletasks()
        assert (self.root.winfo_width(), self.root.winfo_height()) == (480, 320)
        assert self.session.pool is None and len(self.session.history.entries) == 1
        assert self.session.solves.is_relative_to(Path.home() / ".local/share/PiMatTimer/wired/data")
        assert struct.calcsize("P") == 4 and sys.version_info[:2] == (3, 11)
        from io import BytesIO
        from PIL import Image
        client = server.app.test_client()
        assert client.get("/").status_code == 200
        server.app.config["SOLVES"] = self.session.solves
        with client.get("/solves3x3x3.txt") as response:
            assert response.data == b"11.22 - R U\\r\\n"
        with client.get("/screenshot") as response:
            assert response.status_code == 200 and response.mimetype == "image/png"
            with Image.open(BytesIO(response.data)) as frame:
                assert frame.size == (480, 320) and frame.format == "PNG"
                frame.verify()
        assert isinstance(Device.pin_factory, MockFactory)
        print("armhf 480x320 ready", flush=True)
        self.root.after(100, self.exit)
    timer.Stopwatch.__init__ = init
except BaseException:
    traceback.print_exc()
    sys.exit(1)
"""


def rehearse(package, user):
    """The release build must open the full installed Tk timer under Xvfb twice."""
    data = original(user)
    armhf.install(package, user, lambda: None)
    home = user / ".local/share/PiMatTimer"
    (release,) = (home / "wired/releases").iterdir()
    hook = release / "runtime/usr/lib/python3/dist-packages/sitecustomize.py"
    with hook.open("x") as file:
        file.write(SITE)
    env = {
        "HOME": str(user),
        "PATH": os.environ["PATH"],
        # xvfb-run passes its authorization file to xauth without quoting embedded spaces.
        "TMPDIR": str(user.parent),
        "GPIOZERO_PIN_FACTORY": "mock",
        "LANG": "C.UTF-8",
    }
    for _ in range(2):
        args = [
            "xvfb-run",
            "-a",
            "-e",
            "/dev/stderr",
            "-s",
            "-screen 0 480x320x24 -nolisten tcp",
            *entry(user),
        ]
        result = subprocess.run(args, cwd=user / "Desktop", env=env, capture_output=True, timeout=60)
        if result.returncode or b"armhf 480x320 ready" not in result.stdout:
            log = home / "wired/last-error.log"
            detail = log.read_bytes() if log.exists() else b""
            raise RuntimeError((result.stderr + detail).decode(errors="replace"))
    for name, value in data.items():
        if (user / "PiMatTimer" / name).read_bytes() != value:
            raise ValueError("Rehearsal changed the original timer data")
    print("Installed, opened and reopened at 480x320 with mock pins and disposable history")
