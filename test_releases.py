"""Release selection, mutual exclusion and SSH command tests. No remote calls."""

import os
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


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.home = self.root / "PiMatTimer"
        self.store = Releases(self.home, self.root / "checkout")
        self.live = self.home / "releases"
        self.archive = self.home / "backups/releases"
        for commit in (A, B, C):
            app, python = self.store.paths(commit)
            (app / ".git").mkdir(parents=True)
            (app / "timer.py").write_bytes(commit.encode())
            python.parent.mkdir(parents=True)
            python.touch()
        self.pointer = f"{B}\n{A}\n".encode()
        self.store.pointer.write_bytes(self.pointer)
        self.check = self.enterContext(patch.object(self.store, "check_source"))

    def test_review_then_archive_only_an_intact_unselected_build(self):
        temp = self.live / "tmptrial/solves"
        temp.mkdir(parents=True)
        data = temp / "solves3x3x3.txt"
        data.write_bytes(bytes(65))
        report = self.store.inactive()
        self.assertEqual(report[C], "eligible")
        self.assertNotIn(A, report)
        self.assertNotIn(B, report)
        self.assertNotEqual(report["tmptrial"], "eligible")
        self.assertFalse(self.archive.exists())
        with exclusive(self.home), self.assertRaisesRegex(RuntimeError, "in use"):
            self.store.inactive(archive=True)
        moved = self.store.inactive(archive=True)
        self.assertEqual(moved[C], "archived")
        self.assertNotIn(C, self.store.inactive(archive=True))
        self.assertEqual(self.store.pointer.read_bytes(), self.pointer)
        for sha in (A, B):
            self.assertTrue(self.store.paths(sha)[1].exists())
        self.assertFalse((self.live / C).exists())
        self.assertEqual((self.archive / C / "app/timer.py").read_bytes(), C.encode())
        self.assertEqual(data.read_bytes(), bytes(65))
        self.check.assert_any_call(C)

    def test_preserve_edits_partial_builds_and_preexisting_archives(self):
        extra = self.live / C / "notes"
        extra.touch()
        self.assertNotEqual(self.store.inactive(archive=True)[C], "archived")
        self.assertTrue(extra.exists())
        extra.unlink()

        def reject_changed(sha):
            if sha == C:
                raise ValueError("edited checkout")

        self.check.side_effect = reject_changed
        self.assertNotEqual(self.store.inactive(archive=True)[C], "archived")
        self.check.side_effect = None
        (self.archive / C).mkdir(parents=True)
        self.assertNotEqual(self.store.inactive(archive=True)[C], "archived")
        self.assertFalse(list((self.archive / C).iterdir()))
        self.assertTrue(self.store.paths(C)[1].exists())

    def test_missing_selection_or_broken_rollback_never_moves_anything(self):
        self.store.pointer.unlink()
        with self.assertRaises(ValueError):
            self.store.inactive(archive=True)
        self.store.pointer.write_bytes(self.pointer)
        self.store.paths(A)[1].unlink()
        with self.assertRaises(ValueError):
            self.store.inactive(archive=True)
        self.assertTrue(self.store.paths(C)[1].exists())
        self.assertFalse(self.archive.exists())

    def test_refuse_links_outside_the_release_and_backup_roots(self):
        other = self.root / "other"
        other.mkdir()
        if os.name == "nt":
            # An unprivileged Windows account cannot always create a junction or symlink.
            resolve = Path.resolve

            def linked(path, *args, **kwargs):
                if path == self.archive:
                    return other / "releases"
                return resolve(path, *args, **kwargs)

            self.enterContext(patch.object(Path, "resolve", linked))
        else:
            (self.home / "backups").symlink_to(other, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.store.inactive(archive=True)
        self.assertEqual(list(other.iterdir()), [])
        self.assertTrue(self.store.paths(C)[1].exists())

    def test_retention_is_a_headless_only_explicit_command(self):
        import installation

        with patch.object(installation, "store_for", return_value=self.store), patch("builtins.print"):
            self.assertEqual(installation.operate("headless", ["releases"]), 0)
            for mode in ("wired", "desktop"):
                with self.assertRaises(ValueError):
                    installation.operate(mode, ["archive"])
            self.assertTrue(self.store.paths(C)[1].exists())
            self.assertEqual(installation.operate("headless", ["archive"]), 0)
            self.assertTrue((self.archive / C).is_dir())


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
