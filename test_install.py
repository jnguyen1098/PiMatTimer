"""Disposable installation checks. Never invoke the system package manager."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from releases import Releases

REV = "a" * 40


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.home = self.root / "home with spaces"
        self.home.mkdir()
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "HOME": str(self.home),
                    "USERPROFILE": str(self.home),
                    "XDG_CONFIG_HOME": str(self.home / "config"),
                    "XDG_DATA_HOME": str(self.home / "data"),
                    "LOCALAPPDATA": str(self.home / "data"),
                },
            )
        )

    def test_first_deployment_initializes_the_management_clone_as_well_as_the_release(self):
        repo = self.home / "PiMatTimer"
        repo.mkdir()
        (repo / ".gitmodules").write_text('[submodule "pyTwistyScrambler"]')
        calls = []

        def git(folder, *args):
            calls.append((folder, *args))
            if args[:2] == ("submodule", "status"):
                initialized = any(cmd[1:3] == ("submodule", "update") for cmd in calls)
                return (" " if initialized else "-") + REV + " pyTwistyScrambler"
            return ""

        store = Releases(self.home / "data", repo)
        with (
            patch("releases.git", git),
            patch.object(store, "fetch", return_value=REV),
            patch.object(store, "prepare"),
            patch.object(store, "_switch"),
        ):
            store.deploy()
        self.assertIn((repo, "submodule", "update", "--init", "--recursive"), calls)

    def test_windows_git_accepts_deep_paths_without_changing_global_config(self):
        import install
        from releases import git

        with patch("sys.platform", "win32"), patch("subprocess.check_output", return_value="") as output:
            git(self.home, "submodule", "update", "--init", "--recursive")
            command = output.call_args.args[0]
            self.assertEqual(command[:3], ["git", "-c", "core.longpaths=true"])
            self.assertNotIn("--global", command)
            self.assertEqual(install.git_command("clone")[:3], command[:3])
        with patch("sys.platform", "linux"):
            self.assertEqual(install.git_command("clone"), ["git", "clone"])

    def test_git_preserves_leading_space_on_a_healthy_pin(self):
        from releases import git

        line = " " + REV + " pyTwistyScrambler"
        with patch("subprocess.check_output", return_value=line + "\n"):
            self.assertEqual(git(self.home, "submodule", "status"), line)

    def test_setup_selects_desktop_without_touching_apt_or_autostart(self):
        import install

        with patch.object(install, "run") as runner:
            install.dependencies("desktop")
        self.assertFalse(any("apt-get" in call.args for call in runner.call_args_list))
        self.assertFalse((self.home / "config").exists())

    def test_setup_distinguishes_headless_from_wired_dependencies(self):
        import install

        self.assertTrue({"xvfb", "xauth", "python3-tk", "nodejs"} <= set(install.packages("headless")))
        self.assertNotIn("scrot", install.packages("headless"))
        self.assertIn("scrot", install.packages("wired"))
        self.assertIn("python3-gpiozero", install.packages("wired"))
        with self.assertRaises(ValueError):
            install.packages("invalid")

    def test_confirmation_pin_and_source_are_forwarded_for_all_profiles(self):
        import sys
        from contextlib import redirect_stdout
        from io import StringIO

        import install

        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(os, "geteuid", return_value=1000, create=True))
        self.enterContext(patch.object(install, "__file__", str(self.root / "install.py")))
        self.enterContext(patch.object(install, "PIN", REV))
        source = self.home / "old timer"
        (source / "solves").mkdir(parents=True)
        for mode in install.MODES:
            with self.subTest(mode=mode):
                repo = install.checkout_path(mode)
                extra = ["from", str(source)] if mode == "wired" else []
                with (
                    patch.object(install, "dependencies") as packages,
                    patch.object(install, "checkout", return_value=repo) as checkout,
                    patch.object(install, "run") as runner,
                    patch("builtins.input", side_effect=["n", "y"]),
                ):
                    install.main([mode, *extra])
                    packages.assert_not_called()
                    checkout.assert_not_called()
                    runner.assert_not_called()
                    install.main([mode, *extra])
                    packages.assert_called_once_with(mode)
                    checkout.assert_called_once_with(mode, REV)
                    expected = [sys.executable, "-B", repo / "manage.py", "provision", mode]
                    if mode == "wired":
                        expected.append(source.resolve())
                    runner.assert_called_once_with(*expected)

    def test_only_missing_pi_packages_are_requested_and_none_on_rerun(self):
        import install

        def output(packages):
            return "".join(f"{name} install ok installed\n" for name in packages)

        names = install.packages("wired")
        with (
            patch("sys.platform", "linux"),
            patch("install.shutil.which", return_value="/bin/program"),
            patch("install.subprocess.check_output", side_effect=[output(names[:-1]), output(names)]),
            patch("install.run") as fake,
        ):
            install.dependencies("wired")
            self.assertEqual(fake.call_args.args, ("sudo", "apt-get", "install", "-y", names[-1]))
            fake.reset_mock()
            install.dependencies("wired")
            fake.assert_not_called()

    def test_two_old_histories_require_the_owner_to_choose_one(self):
        import install

        for location in (self.home / "PiMatTimer", self.root):
            (location / "solves").mkdir(parents=True)
            (location / "solves/solves3x3x3.txt").write_bytes(b"0.11 - U\n")
        with patch.object(install, "__file__", str(self.root / "setup.py")):
            with self.assertRaisesRegex(ValueError, "multiple"):
                install.legacy_path("wired")
            self.assertEqual(install.legacy_path("wired", self.root), self.root.resolve())
            self.assertIsNone(install.legacy_path("desktop"))
            self.assertIsNone(install.legacy_path("headless"))


class InstalledTests(unittest.TestCase):
    """Exercise real pointers, locks, files and launch commands with fake OS provisioning."""

    def setUp(self):
        import install
        import installation
        import launcher
        from test_storage import tiny_reserves

        self.temp = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(tiny_reserves(self.temp))
        self.home = self.temp / "user's home"
        self.home.mkdir()
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "HOME": str(self.home),
                    "USERPROFILE": str(self.home),
                    "XDG_CONFIG_HOME": str(self.home / "config"),
                    "XDG_DATA_HOME": str(self.home / "storage"),
                    "LOCALAPPDATA": str(self.home / "storage"),
                },
            )
        )
        self.data = install.home()
        self.entry = self.home / "config/autostart/timer.desktop"
        self.manage = installation
        self.launch = launcher
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO

        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.errors = self.enterContext(redirect_stderr(StringIO()))
        self.calls: list[tuple[str, str]] = []

        def stage(store, commit):
            self.calls.append(("prepare", commit))
            app, python = store.paths(commit)
            app.mkdir(parents=True, exist_ok=True)
            (app / "timer.py").touch()
            (app / "manage.py").touch()
            python.parent.mkdir(parents=True, exist_ok=True)
            python.touch()

        def verify(store, commit):
            self.calls.append(("verify", commit))

        def smoke(store, commit):
            self.assertEqual(store.read()[0], commit)
            self.calls.append(("smoke", commit))

        self.enterContext(patch.object(Releases, "prepare", stage))
        self.enterContext(patch.object(Releases, "verify", verify))
        self.enterContext(patch.object(Releases, "smoke", smoke))
        self.enterContext(patch.object(installation.Desktop, "verify", verify))
        self.enterContext(patch.object(installation.Desktop, "smoke", smoke))
        self.enterContext(patch("releases.git", return_value=""))

    def test_only_explicit_wired_panel_adds_the_display_argument(self):
        self.manage.activate("wired", REV, windows=False)
        app, _ = self.manage.store_for("wired").paths(REV)
        (app / "framebuffer.py").touch()
        with patch.object(self.launch, "start", return_value=0) as run:
            self.assertEqual(self.launch.dispatch(self.data, ["wired", "start"]), 0)
            default = run.call_args.args[1]
            self.assertEqual(len(default), 3)
            self.assertEqual(self.launch.dispatch(self.data, ["wired", "panel"]), 0)
            self.assertEqual(run.call_args.args[1], [*default, "panel"])
            for mode in ("desktop", "headless"):
                with self.assertRaisesRegex(ValueError, "wired"):
                    self.launch.dispatch(self.data, [mode, "panel"])
            self.assertEqual(run.call_count, 2)

    def test_launcher_tracks_panel_support_across_offline_rollback(self):
        """The bootstrap launcher is shared. Only the selected app can supply LCD support."""
        newer = "b" * 40
        self.manage.activate("wired", REV, windows=False)
        self.manage.activate("wired", newer, windows=False)
        store = self.manage.store_for("wired")
        app, _ = store.paths(newer)
        (app / "framebuffer.py").touch()
        with patch.object(self.launch, "start", return_value=0) as run:
            self.launch.dispatch(self.data, ["wired", "panel"])
            self.assertEqual(run.call_args.args[1][-1], "panel")
            self.manage.operate("wired", ["rollback"])
            self.assertEqual(store.read(), (REV, newer))
            run.reset_mock()
            with self.assertRaisesRegex(ValueError, "pimattimer wired update"):
                self.launch.dispatch(self.data, ["wired", "panel"])
            run.assert_not_called()
            self.assertEqual(self.launch.dispatch(self.data, ["wired", "start"]), 0)
            old_app, old_python = store.paths(REV)
            self.assertEqual(run.call_args.args[1], [old_python, "-B", old_app / "timer.py"])
            self.manage.operate("wired", ["rollback"])
            self.launch.dispatch(self.data, ["wired", "panel"])
            self.assertEqual(run.call_args.args[1][-2:], [app / "timer.py", "panel"])

    def test_wired_reinstall_preserves_launch_and_data_then_rolls_back_offline(self):
        from storage import Library

        install = self.manage.activate
        install("wired", REV, windows=False)
        first = self.entry.read_bytes()
        self.assertIn(b"run-timer", first)
        lib = Library(self.data, "wired")
        path = lib.current() / "solves/solves3x3x3.txt"
        raw = b"10.00 - R2 U\r\n" + bytes(65)
        path.write_bytes(raw)
        install("wired", REV, windows=False)
        self.assertEqual(self.entry.read_bytes(), first)
        self.assertEqual(self.calls.count(("prepare", REV)), 1)
        self.assertTrue((self.home / ".local/bin/run-timer").is_file())
        self.assertEqual(self.launch.select(self.data, []), ("wired", []))
        second = "b" * 40
        install("wired", second, windows=False)
        self.assertEqual(self.manage.store_for("wired").read(), (second, REV))
        with patch("subprocess.run", side_effect=AssertionError("unexpected network call")):
            self.manage.operate("wired", ["rollback"])

        self.assertEqual(self.manage.store_for("wired").read(), (REV, second))
        self.assertEqual(path.read_bytes(), raw)
        self.assertTrue(list(lib.backups()))

    def test_failed_reinstall_keeps_the_verified_selection_and_launcher(self):
        self.manage.activate("wired", REV, windows=False)
        first = self.entry.read_bytes()
        live = self.manage.store_for("wired")
        before = live.pointer.read_bytes()
        with patch.object(Releases, "smoke", side_effect=RuntimeError("bad startup")):
            with self.assertRaisesRegex(RuntimeError, "bad startup"):
                self.manage.activate("wired", "b" * 40, windows=False)
        self.assertEqual(live.pointer.read_bytes(), before)
        self.assertEqual(self.entry.read_bytes(), first)
        with patch("installation.register", side_effect=OSError("unwritable launcher")):
            with self.assertRaisesRegex(OSError, "unwritable"):
                self.manage.activate("wired", "c" * 40, windows=False)
        self.assertEqual(live.pointer.read_bytes(), before)
        self.assertEqual(self.entry.read_bytes(), first)

    def test_foreign_autostart_requires_consent_and_keeps_original_bytes(self):
        from zipfile import ZipFile

        self.entry.parent.mkdir(parents=True)
        raw = b"custom\r\n"
        self.entry.write_bytes(raw)
        with patch("builtins.input", return_value="n"), self.assertRaisesRegex(ValueError, "ancel"):
            self.manage.activate("wired", REV, windows=False)
        self.assertEqual(self.entry.read_bytes(), raw)
        self.assertEqual(self.manage.store_for("wired").read(), (None, None))
        self.assertFalse((self.data / "wired/current-data.txt").exists())
        with patch("builtins.input", return_value="yes"):
            self.manage.activate("wired", REV, windows=False)
        (backup,) = (self.data / "backups").glob("launchers-*.zip")
        with ZipFile(backup) as archive:
            self.assertIn(raw, [archive.read(name) for name in archive.namelist()])
        self.assertIn(b"run-timer", self.entry.read_bytes())

    def test_headless_does_not_register_an_autostart_or_create_wired_data(self):
        self.manage.activate("headless", REV, windows=False)
        self.assertEqual(self.manage.store_for("headless").read(), (REV, None))
        self.assertFalse(self.entry.exists())
        self.assertFalse((self.home / ".local/bin/run-timer").exists())
        self.assertFalse((self.data / "wired").exists())
        self.assertEqual(self.launch.select(self.data, ["status"]), ("headless", ["status"]))

    def test_desktop_uses_its_own_interpreter_and_records_startup_errors(self):
        self.manage.activate("desktop", REV, windows=True)
        self.assertFalse(self.entry.exists())
        self.assertTrue((self.data / "bin/run-timer.cmd").is_file())
        self.assertTrue((self.data / "bin/pimattimer.cmd").is_file())
        app, python = self.manage.store_for("desktop").paths(REV)
        with patch("launcher.start", return_value=0) as start:
            self.assertEqual(self.launch.dispatch(self.data, ["start"]), 0)
        args = start.call_args.args
        self.assertEqual(args[0], self.data / "desktop")
        self.assertEqual(args[1], [python, "-B", app / "timer.py", "keyboard"])
        python.unlink()
        with self.assertRaisesRegex(ValueError, "interpreter"):
            self.launch.dispatch(self.data, ["start"])

    def test_repeat_setup_recovers_a_deleted_timer_interpreter(self):
        self.manage.activate("desktop", REV)
        store = self.manage.store_for("desktop")
        _, python = store.paths(REV)
        python.unlink()
        self.manage.activate("desktop", REV)
        self.assertTrue(python.is_file())
        self.assertEqual(store.read(), (REV, None))
        self.assertEqual(self.calls.count(("prepare", REV)), 2)

    def test_rollback_cannot_start_while_timer_owns_wired_data(self):
        from releases import exclusive

        self.manage.activate("wired", REV, windows=False)
        with exclusive(self.data / "wired"), self.assertRaisesRegex(RuntimeError, "in use"):
            self.manage.operate("wired", ["rollback"])

    def test_real_failed_child_captures_only_a_bounded_diagnostic_tail(self):
        import sys

        base = self.data / "desktop"
        base.mkdir(parents=True)
        test_child = self.temp / "broken timer.py"
        test_child.write_text("import sys\nsys.exit('x'*25000+'missing display')\n")
        self.assertEqual(self.launch.start(base, [sys.executable, "-B", test_child]), 1)
        error = (base / "last-error.log").read_bytes()
        self.assertLessEqual(len(error), 16384)
        self.assertIn(b"missing display", error)
        self.assertIn("pimattimer doctor", self.errors.getvalue())

    def test_partial_launcher_failure_rolls_back_every_touched_file(self):
        from results import replace_bytes

        self.entry.parent.mkdir(parents=True)
        original = b"My own timer\n"
        self.entry.write_bytes(original)

        def inject(path, data):
            if path == self.entry:
                raise OSError("write interrupted")
            replace_bytes(path, data)

        with (
            patch("builtins.input", return_value="yes"),
            patch("installation.replace_bytes", side_effect=inject),
            self.assertRaisesRegex(OSError, "interrupted"),
        ):
            self.manage.activate("wired", REV, windows=False)
        self.assertEqual(self.entry.read_bytes(), original)
        self.assertFalse((self.home / ".local/bin/pimattimer").exists())
        self.assertFalse((self.data / "bin/launcher.py").exists())
        self.assertFalse((self.data / "wired/active.txt").exists())

    def test_doctor_names_display_gpio_voltage_and_recorded_failure_without_opening_pins(self):
        self.manage.activate("wired", REV, windows=False)
        store = self.manage.store_for("wired")
        (store.home / "last-error.log").write_bytes(b"Traceback\nmissing Flask\n")
        self.entry.write_text("custom")
        probe = {"device": "Raspberry Pi 4", "power": {"now": [], "since_boot": ["Undervoltage"]}}
        with (
            patch("diagnostics.snapshot", return_value=probe),
            patch("installation.gpio_access", return_value=False),
            patch.dict(os.environ, DISPLAY="", WAYLAND_DISPLAY=""),
            patch("subprocess.run") as child,
        ):
            child.return_value.returncode = 1
            child.return_value.stderr = "ModuleNotFoundError: No module named 'PIL'"
            self.assertEqual(self.manage.operate("wired", ["doctor"]), 1)
        self.assertEqual(child.call_args.args[0][0], store.paths(REV)[1])
        report = self.output.getvalue()
        for label in (
            "GPIO",
            "DISPLAY",
            "Undervoltage",
            "since boot",
            "autostart",
            "missing Flask",
            "PIL",
        ):
            self.assertIn(label, report)

    def test_dispatch_does_not_need_active_python_for_rollback(self):
        self.manage.activate("desktop", REV, windows=True)
        app, python = self.manage.store_for("desktop").paths(REV)
        python.unlink()
        with patch("launcher.subprocess.call", return_value=0) as child:
            self.assertEqual(self.launch.dispatch(self.data, ["desktop", "rollback"]), 0)
        self.assertEqual(
            child.call_args.args[0][-4:], [app / "manage.py", "installed", "desktop", "rollback"]
        )

    def test_setup_and_installed_cli_use_the_selected_profile(self):
        import manage

        with patch("install.main") as setup:
            self.assertEqual(manage.main(["install", "desktop"]), 0)
            setup.assert_called_once_with(["desktop"])
        with patch("installation.operate", return_value=1) as op:
            self.assertEqual(manage.main(["installed", "desktop", "backup"]), 1)
            op.assert_called_once_with("desktop", ["backup"])
        with patch("installation.diagnose", return_value=1) as doctor:
            self.assertEqual(manage.main(["doctor", "wired"]), 1)
            doctor.assert_called_once_with("wired")

    def test_launch_files_work_in_a_real_disposable_home_with_spaces(self):
        import json
        import subprocess
        import venv

        self.manage.activate("desktop", REV)
        app, python = self.manage.store_for("desktop").paths(REV)
        python.unlink()
        venv.EnvBuilder(with_pip=False, symlinks=os.name != "nt").create(python.parents[1])
        stub = "import json, sys\nprint(json.dumps([sys.executable, *sys.argv[1:]]))\n"
        (app / "timer.py").write_text(stub)
        (app / "manage.py").write_text(stub)
        folder = self.data / "bin" if os.name == "nt" else self.home / ".local/bin"
        suffix = ".cmd" if os.name == "nt" else ""

        def invoke(name, *args):
            result = subprocess.run(
                [folder / (name + suffix), *args],
                cwd=self.temp,
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        exe, *args = invoke("run-timer")
        self.assertEqual(Path(exe), python)
        self.assertEqual(args, ["keyboard"])
        self.assertEqual(
            invoke("pimattimer", "restore", "a b.zip")[1:],
            ["installed", "desktop", "restore", "a b.zip"],
        )

    def test_multiple_profiles_use_disjoint_data_and_keep_wired_autostart(self):
        from storage import Library

        self.manage.activate("wired", REV, windows=False)
        entry = self.entry.read_bytes()
        self.manage.activate("headless", REV, windows=False)
        self.manage.activate("desktop", REV, windows=False)
        self.assertEqual(self.entry.read_bytes(), entry)
        self.assertEqual(self.launch.select(self.data, ["start"]), ("wired", ["start"]))
        self.assertEqual(self.launch.select(self.data, ["desktop", "start"]), ("desktop", ["start"]))
        histories = [Library(self.data, mode).current() for mode in ("wired", "desktop")]
        self.assertNotEqual(*histories)
        with self.assertRaisesRegex(ValueError, "Headless"):
            self.launch.dispatch(self.data, ["headless", "start"])

    def test_edited_managed_launcher_is_preserved_until_explicit_consent(self):
        self.manage.activate("wired", REV, windows=False)
        custom = self.entry.read_bytes() + b"Hidden=true\n"
        self.entry.write_bytes(custom)
        with patch("builtins.input", side_effect=EOFError), self.assertRaisesRegex(ValueError, "ancel"):
            self.manage.activate("wired", "b" * 40, windows=False)
        self.assertEqual(self.entry.read_bytes(), custom)
        self.assertEqual(self.manage.store_for("wired").read(), (REV, None))

    def test_command_line_restores_exact_bytes_but_keeps_the_data_it_replaced(self):
        from storage import Library

        self.manage.activate("desktop", REV, windows=True)
        library = Library(self.data, "desktop")
        history = library.current() / "solves/solves3x3x3.txt"
        history.write_bytes(b"1.23 - R2\n\x00")
        self.assertEqual(self.manage.operate("desktop", ["backup"]), 0)
        (archive,) = library.backups()
        history.write_bytes(b"4.56 - U\n")
        self.assertEqual(self.manage.operate("desktop", ["restore", str(archive)]), 0)
        self.assertEqual((library.current() / "solves" / history.name).read_bytes(), b"1.23 - R2\n\x00")
        self.assertEqual(history.read_bytes(), b"4.56 - U\n")
        self.assertEqual(len(library.backups()), 2)
