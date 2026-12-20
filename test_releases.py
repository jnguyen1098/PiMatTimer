"""Release selection, mutual exclusion and SSH command tests. No remote calls."""

import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

from manage import ssh_command
from releases import Releases, exclusive

A, B, C = ("a" * 40, "b" * 40, "c" * 40)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.repo = self.home / "checkout"
        self.store = Releases(self.home, self.repo)
        self.solve = self.home / "solves" / "solves3x3x3.txt"
        self.solve.parent.mkdir()
        self.raw = b"9.78 - R2 U\r\n" * 41 + bytes(65)
        self.solve.write_bytes(self.raw)
        self.prepare = self.enterContext(patch.object(self.store, "prepare"))
        self.smoke = self.enterContext(patch.object(self.store, "smoke"))
        self.verify = self.enterContext(patch.object(self.store, "verify"))
        self.fetch = self.enterContext(patch.object(self.store, "fetch", return_value=A))
        self.git = self.enterContext(patch("releases.git"))

    def tearDown(self):
        self.assertEqual(self.solve.read_bytes(), self.raw)

    def deploy_pair(self):
        self.store.deploy()
        self.fetch.return_value = B
        self.store.deploy()

    def test_check_then_switch_and_rollback_offline(self):
        self.assertEqual(self.store.read(), (None, None))
        with self.assertRaisesRegex(ValueError, "previous"):
            self.store.rollback()
        self.deploy_pair()
        self.assertEqual(self.store.read(), (B, A))
        self.assertEqual(self.verify.call_args_list, [call(A), call(B)])
        self.store.deploy()
        self.assertEqual(self.store.read(), (B, A))
        self.assertEqual(self.prepare.call_count, 2)
        self.fetch.side_effect = AssertionError("rollback must work offline")
        self.store.rollback()
        self.assertEqual(self.store.read(), (A, B))
        self.store.rollback()
        self.assertEqual(self.store.read(), (B, A))
        self.assertEqual(self.verify.call_args_list[-2:], [call(A), call(B)])

    def test_failed_candidate_and_bad_rollback_preserve_both_choices(self):
        self.deploy_pair()
        self.fetch.return_value = C
        self.verify.side_effect = subprocess.CalledProcessError(1, "test")
        with self.assertRaises(subprocess.CalledProcessError):
            self.store.deploy()
        self.assertEqual(self.store.read(), (B, A))
        with self.assertRaises(subprocess.CalledProcessError):
            self.store.rollback()
        self.assertEqual(self.store.read(), (B, A))

    def test_failed_publish_and_non_fast_forward_do_not_change_pointer(self):
        self.deploy_pair()
        self.fetch.return_value = C
        with patch("releases.replace_bytes", side_effect=OSError("full")):
            with self.assertRaises(OSError):
                self.store.deploy()
        self.git.side_effect = subprocess.CalledProcessError(1, "merge-base")
        with self.assertRaises(subprocess.CalledProcessError):
            self.store.deploy()
        self.assertEqual(self.store.read(), (B, A))

    def test_smoke_failure_restores_exact_previous_selection(self):
        self.deploy_pair()
        self.fetch.return_value = C
        prior = self.store.pointer.read_bytes()

        def break_candidate(commit):
            self.assertEqual(self.store.read(), (C, B))
            raise RuntimeError("No display")

        self.smoke.side_effect = break_candidate
        with self.assertRaisesRegex(RuntimeError, "No display"):
            self.store.deploy()
        self.assertEqual(self.store.pointer.read_bytes(), prior)

    def test_failed_first_smoke_leaves_no_selection(self):
        self.smoke.side_effect = RuntimeError("bad first release")
        with self.assertRaisesRegex(RuntimeError, "bad first release"):
            self.store.deploy()
        self.assertEqual(self.store.read(), (None, None))

    def test_writer_and_deploy_never_overlap(self):
        with exclusive(self.home):
            with self.assertRaisesRegex(RuntimeError, "in use"):
                self.store.deploy()
            self.fetch.assert_not_called()
        self.store.deploy()
        self.assertEqual(self.store.read(), (A, None))

    def test_bad_pointer_cannot_select_unrelated_files(self):
        for contents in ("", "../other", A + "\n../other", f"{A}\n{B}\n{C}", A + "\n" + A):
            self.store.pointer.write_text(contents)
            with self.assertRaises(ValueError):
                self.store.read()
        with self.assertRaises(ValueError):
            self.store.paths("../../not-a-release")

    def test_only_the_configured_fork_can_supply_main(self):
        other = Releases(self.home, self.repo)
        self.git.return_value = "https://untrusted.invalid/wrong.git"
        with self.assertRaisesRegex(ValueError, "origin"):
            other.fetch()
        self.assertEqual(self.git.call_count, 1)


class ConnectTests(unittest.TestCase):
    def test_only_the_virtual_screen_can_start_an_interactive_session(self):
        for action in ("practice", "serve", "connect"):
            with self.assertRaises(ValueError):
                ssh_command(action)
        command = ssh_command("verify")
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertIn("BatchMode=yes", command)
        self.assertEqual(command[-2], "pimat4.local")

    def test_override_preserves_identity_and_remote_verbs_are_limited(self):
        for action in ("diagnostics", "benchmark", "verify"):
            self.assertTrue(ssh_command(action)[-1].endswith("manage.py " + action))
        command = ssh_command("status", "user@board.local", "192.0.2.2")
        self.assertIn("HostName=192.0.2.2", command)
        self.assertIn("HostKeyAlias=board.local", command)
        self.assertNotIn("-L", command)
        for args in (
            ("unexpected",),
            ("status", "-V"),
            ("status", "bad target"),
            ("deploy", "board.local", "not-an-ip"),
        ):
            with self.assertRaises(ValueError):
                ssh_command(*args)


class ReleaseCoverage(unittest.TestCase):
    def test_new_and_previous_release_verifiers(self):
        with TemporaryDirectory() as scratch:
            store = Releases(scratch, scratch)
            app, python = store.paths(A)
            app.mkdir(parents=True)
            with (
                patch.object(store, "check_source"),
                patch("releases.subprocess.run") as run,
                patch("builtins.print"),
            ):
                store.verify(A)
                self.assertIn("manage.py", run.call_args.args[0])
                (app / "verification.py").touch()
                store.verify(A)
                command = run.call_args.args[0]
                self.assertEqual(command[-2:], ["verification.py", "release"])
                self.assertIn("xvfb-run", command)
                self.assertIn(python, command)
                self.assertTrue(run.call_args.kwargs["check"])
                self.assertEqual(
                    run.call_args.kwargs["env"]["PIMAT_LATENCY_PARENT"], str(store.home / "releases")
                )
