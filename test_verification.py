"""Application source bundles, verification gates and diagnostics are isolated from real data."""

import base64
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

import candidate
import tooling
import verification
from miniscreen import compare_original
from preview import write_report


class TransferTests(unittest.TestCase):
    """Only use disposable checkout files. The test receiver cannot reach any display."""

    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.resources = self.path / "resources"
        self.resources.mkdir()
        self.file = self.resources / "scrambles333.txt"
        self.payload = (b"R U R' F\n" * 9000) + bytes(range(256)) * 1000
        self.file.write_bytes(self.payload)
        (self.path / "timer.py").write_bytes(b"print(123)\n")

    def receive(self, packet, original):
        from candidate import RECEIVER

        script = (
            RECEIVER
            + "\nimport sys\nsys.stdout.buffer.write(receive(sys.stdin.buffer.read(),sys.argv[1]))"
        )
        return subprocess.run(
            [sys.executable, "-B", "-c", script, hashlib.sha256(original).hexdigest()],
            cwd=self.path,
            input=packet,
            capture_output=True,
            timeout=20,
        )

    def test_covered_unchanged_resources_require_byte_exact_reconstruction(self):
        from candidate import archive, pack

        self.file.write_bytes(os.urandom(150000))
        full = archive(self.path)
        small = pack(full)
        self.assertLess(len(small), len(full) // 4)
        self.assertEqual(self.receive(small, full).stdout, full)
        edited = bytearray(self.file.read_bytes())
        edited[-1] ^= 1
        self.file.write_bytes(edited)
        self.assertEqual(self.receive(small, full).returncode, 75)
        self.assertEqual(self.receive(full, full).stdout, full)
        self.assertEqual(self.receive(full[:-1], full).returncode, 1)

    def test_normalized_windows_reserves_and_missing_file(self):
        from candidate import archive, pack

        self.file.write_bytes((b"R U2 R'\r\n" * 14000))
        (self.resources / "scrambles444.txt").write_bytes(os.urandom(150000))
        full = archive(self.path)
        small = pack(full)
        self.assertLess(len(small), len(full) // 4)
        self.assertEqual(self.receive(small, full).stdout, full)
        self.file.rename(self.resources / "unused.txt")
        self.assertEqual(self.receive(small, full).returncode, 75)

    def test_never_request_an_unrelated_file_or_retry_a_failed_application(self):
        from candidate import archive, pack, remote

        original = archive(self.path)
        packet = b"PM1" + gzip.compress(b'[[0,"../other.txt",100]]\n')
        self.assertEqual(self.receive(packet, original).returncode, 75)
        self.assertEqual(pack(b"not an archive"), b"not an archive")
        with patch("candidate.pack", return_value=b"PM1data"), patch("candidate.subprocess.run") as run:
            run.side_effect = subprocess.CalledProcessError(1, ["ssh"])
            with self.assertRaises(subprocess.CalledProcessError):
                remote(["ssh"], "board", original, "panel")
            run.assert_called_once()

    def test_remote_fallback_sends_the_complete_original_once(self):
        from candidate import archive, remote

        original = archive(self.path)
        report = {"sha256": hashlib.sha256(original).hexdigest(), "ok": True}
        with patch("candidate.pack", return_value=b"PM1data"), patch("candidate.subprocess.run") as run:
            run.side_effect = [
                subprocess.CalledProcessError(75, ["ssh"]),
                subprocess.CompletedProcess([], 0, json.dumps(report)),
            ]
            self.assertEqual(remote(["ssh"], "board", original, "panel"), report)
            self.assertEqual(run.call_count, 2)
            self.assertIn(original, run.call_args.kwargs["input"])


class CoverageTests(unittest.TestCase):
    def test_maintenance_checks_cover_the_offline_and_optional_cad_tools(self):
        with patch("tooling.subprocess.run", return_value=Mock(returncode=0, stdout="")) as run:
            report = tooling.quality()
        files = {"hardware/cad/fit.py", "hardware/cad/trial.py", "diagnostics.py"}
        self.assertTrue(files.issubset(report["typed"]))
        for tool in ("check", "format", "mypy"):
            command = next(call.args[0] for call in run.call_args_list if tool in call.args[0])
            self.assertTrue(files.issubset(command), tool)

    def test_incomplete_runs_never_pass(self):
        pc = {"ok": True, "tests": {"a": "pass", "b": "skip"}}
        pi = {"ok": True, "tests": {"a": "skip", "b": "pass"}}
        self.assertTrue(verification.coverage(pc, pi)["ok"])
        self.assertFalse(verification.coverage(pc, pc)["ok"])
        self.assertFalse(verification.coverage(pc, {**pi, "ok": False})["ok"])
        self.assertFalse(verification.coverage(pc, {"ok": True, "tests": {"b": "pass"}})["ok"])
        self.assertFalse(verification.coverage({"ok": True, "tests": {}})["ok"])
        self.assertFalse(verification.coverage()["ok"])

    def test_summary_distinguishes_unmeasured_pixels_from_exact_matches(self):
        import workbench

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            cases: list[tuple[str, list[dict[str, object]], int, int | None]] = [
                ("replay", [{} for _ in range(7)], 0, None),
                ("verification", [{"changed_pixels": 0}], 1, 0),
                ("ci", [{"changed_pixels": 4}, {"changed_pixels": 2}], 2, 6),
                ("ci", [{"changed_pixels": 0}, {}], 1, None),
                ("ci", [{"changed_pixels": False}, {"changed_pixels": -1}], 0, None),
                ("ci", [], 0, None),
            ]
            for name, frames, compared, changes in cases:
                with self.subTest(frames=frames), patch("builtins.print") as printed:
                    workbench.finish({"ok": True, "frames": frames}, name, 0, dest)
                    summary = json.loads(printed.call_args.args[0])
                    saved = json.loads((dest / f"{name}.json").read_text(encoding="utf-8"))
                    self.assertEqual(summary["frames"], len(frames))
                    for report in (saved, summary):
                        self.assertEqual(report["compared_frames"], compared)
                        self.assertEqual(report["pixel_changes"], changes)

    def test_display_gate_requires_explicit_zeroes_for_all_23_comparisons(self):
        tests = {
            verification.GENERATOR: "pass",
            "test_screen.PhysicalLayoutTests.test_real_fullscreen_walkthrough": "pass",
            "test_lab.LabTests.test_real_clock_from_mock_gpio_to_visible_digits": "pass",
            "test_lab.LabTests.test_solve_restart_delete_duplicate_and_export": "pass",
        }
        frames: list[dict[str, object]] = [{"changed_pixels": 0} for _ in range(23)]
        result = Mock(tests=tests, frames=frames, latency={"ok": True})
        self.assertEqual(verification.assess_suite(result, True, False), [])
        for value in (None, False, 1, -1, 0.0, "0"):
            with self.subTest(value=value):
                frames[-1] = {} if value is None else {"changed_pixels": value}
                self.assertTrue(verification.assess_suite(result, True, False))

    def test_candidate_includes_unpublished_tests_and_js_and_excludes_real_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = [
                "timer.py",
                "test_new.py",
                "manage.py",
                "requirements.txt",
                "install.sh",
                "webserver/templates/index.html",
                "webserver/server.py",
                "scenarios/inspection.json",
                "pyTwistyScrambler/pyTwistyScrambler/js_resources/current.js",
                "hardware/profiles.json",
                "hardware/cad/fit.py",
                "hardware/cad/trial.py",
                "resources/scrambles333.txt",
                "resources/logo.gif",
            ]
            private = [
                "previews/recording.json",
                "solves/s.txt",
                "resources/settings.txt",
                "notes.txt",
                "hardware/original/mainbody.stl",
                "hardware/original/PiMatTimer.f3d",
                "hardware/prints/trial.stl",
                "scratch/demo.py",
                "webserver/__pycache__/server.pyc",
            ]
            for name in paths + private:
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(name)
            data = candidate.archive(root)
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
                self.assertEqual(set(paths), set(tar.getnames()))
            self.assertEqual(data, candidate.archive(root))
            (root / "test_new.py").write_bytes(b"test_new.py\r\n")
            crlf = candidate.archive(root)
            (root / "test_new.py").write_bytes(b"test_new.py\n")
            self.assertEqual(candidate.archive(root), crlf)
            (root / "test_new.py").write_text("new content")
            self.assertNotEqual(data, candidate.archive(root))

    def test_text_reserves_travel_as_lf_while_binary_resources_and_source_files_stay_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            resources = root / "resources"
            resources.mkdir()
            payloads = {
                "logo.gif": b"GIF89a\r\n",
                "scrambles222.txt": b"R\r\n\x00L\r\n",
                "scrambles333.txt": b"R\r\n\xffL\r\n",
                "scrambles444.txt": b"Rw F'\r\nL2\r\n",
            }
            for name, data in payloads.items():
                (resources / name).write_bytes(data)
            windows = candidate.archive(root)
            with tarfile.open(fileobj=io.BytesIO(windows), mode="r:gz") as bundle:
                for name, data in payloads.items():
                    member = bundle.extractfile("resources/" + name)
                    assert member is not None
                    self.assertEqual(
                        member.read(), b"Rw F'\nL2\n" if name == "scrambles444.txt" else data
                    )
                    self.assertEqual((resources / name).read_bytes(), data)
            text = resources / "scrambles444.txt"
            text.write_bytes(b"Rw F'\nL2\n")
            self.assertEqual(candidate.archive(root), windows)
            text.write_bytes(b"Rw B'\nL2\n")
            self.assertNotEqual(candidate.archive(root), windows)

    def test_wrong_candidate_identity_is_a_failure(self):
        with patch("candidate.subprocess.run") as run:
            run.return_value = Mock(stdout=b'{"sha256":"wrong","ok":true}', returncode=0)
            with self.assertRaisesRegex(ValueError, "identity"):
                candidate.remote(["ssh"], "board.local", b"payload", "suite")

    def test_failure_writes_before_actual_difference_and_protects_history(self):
        expected = Image.new("RGB", (480, 320), "white")
        bad = expected.copy()
        bad.putpixel((30, 20), (254, 255, 255))
        buffer = io.BytesIO()
        bad.save(buffer, "PNG")
        frame = dict(
            name="running",
            title="Run",
            state="running",
            issues=[],
            png=base64.b64encode(buffer.getvalue()).decode(),
        )
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("benchmark.original_screens", return_value={"running": expected}),
        ):
            out = Path(temp)
            compare_original([frame])
            self.assertEqual(write_report(out, [frame], "1234"), 1)
            for name, color in (
                ("running-original", (255, 255, 255)),
                ("running", (254, 255, 255)),
                ("running-diff", (255, 0, 128)),
            ):
                with Image.open(out / (name + ".png")) as img:
                    self.assertEqual(img.getpixel((30, 20)), color)
            self.assertIn("Difference", (out / "last-failure.html").read_text(encoding="utf-8"))
            self.assertEqual(frame["changed_pixels"], 1)
            for n in range(2):
                verification.publish(out, {"ok": True, "candidate": str(n), "latency": {"ok": True}})
            history = (out / "performance.jsonl").read_text().splitlines()
            self.assertEqual([json.loads(line)["candidate"] for line in history], ["0", "1"])
            self.assertEqual(json.loads((out / "verification.json").read_text())["candidate"], "1")

    def test_desktop_cannot_excuse_a_failed_pi_or_silently_drop_a_generator(self):
        tests = {
            verification.VIEWER: "pass",
            verification.GENERATOR: "pass",
            "test_lab.LabTests.test_one": "skip",
        }
        self.assertEqual(verification.assess_suite(Mock(tests=tests), False, True), [])
        tests[verification.VIEWER] = "skip"
        del tests[verification.GENERATOR]
        self.assertEqual(
            set(verification.assess_suite(Mock(tests=tests), False, True)),
            {verification.VIEWER, verification.GENERATOR},
        )
        self.assertTrue(verification.assess_suite(Mock(tests={}, frames=[], latency=None), True, True))

    def test_version_drift_and_missing_baseline_are_visible(self):
        from doctor import source

        before = "a" * 40
        after = "b" * 40

        def fake(*args):
            if "cat-file" in args:
                raise RuntimeError("missing history")
            if ":pyTwistyScrambler" in args:
                return before
            if "-C" in args and "HEAD" in args:
                return after
            if "HEAD" in args:
                return before
            return ""

        with patch("doctor.command", side_effect=fake):
            repo = source()
        self.assertFalse(repo["baseline"])
        self.assertFalse(repo["submodule_ok"])
        self.assertEqual(repo["commit"], before)
        self.assertEqual(repo["submodule"], after)
        self.assertEqual(repo["pinned"], before)

    def test_record_captures_inputs_only_from_a_local_preview(self):
        from workbench import record

        payload = {"events": [{"ms": 0, "pad": 0, "down": True}], "version": "abcdef123456"}
        with tempfile.TemporaryDirectory() as tmp, patch("workbench.fetch_trace") as fetch:
            out = Path(tmp)
            fetch.return_value = payload
            with patch("builtins.print"):
                record(out)
            saved = (out / "recording.json").read_bytes()
            self.assertEqual(json.loads(saved), payload)
            invalid_cases: list[dict] = [
                {"events": []},
                {"error": "Trace too long"},
                {"token": "unexpected", **payload},
            ]
            for invalid in invalid_cases:
                fetch.return_value = invalid
                with self.assertRaises(ValueError):
                    record(out)
                self.assertEqual((out / "recording.json").read_bytes(), saved)

    def test_no_checkout_still_reports_missing_history(self):
        import workbench

        run = {"ok": True, "tests": {"one": "pass"}}
        repo = {"commit": None, "dirty": None, "baseline": False, "submodule_ok": False}
        with tempfile.TemporaryDirectory() as tmp:
            self.enterContext(patch("workbench.source", return_value=repo))
            self.enterContext(patch("workbench.candidate.archive", return_value=b"a"))
            self.enterContext(patch("workbench.candidate.local", return_value=run))
            self.enterContext(patch("workbench.quality", return_value={"ok": True, "checks": {}}))
            self.enterContext(patch("workbench.command", side_effect=RuntimeError("no checkout")))
            with patch("builtins.print"):
                status = workbench.verify(out=Path(tmp))
            self.assertEqual(status, 1)
            report = json.loads((Path(tmp) / "ci.json").read_bytes())
            self.assertIn("history", report["error"])
            self.assertFalse(report["ok"])

    def test_ssh_failure_and_changed_inputs_never_pass_or_reuse_old_evidence(self):
        import workbench

        repo = {"commit": "b" * 40, "dirty": True, "baseline": True, "submodule_ok": True}
        with tempfile.TemporaryDirectory() as tmp:
            self.enterContext(patch("workbench.source", return_value=repo))
            self.enterContext(patch("workbench.candidate.archive", side_effect=[b"a", b"b"]))
            self.enterContext(
                patch("workbench.candidate.local", return_value={"ok": True, "tests": {"one": "pass"}})
            )
            self.enterContext(patch("workbench.candidate.remote", side_effect=OSError("board offline")))
            self.enterContext(patch("workbench.quality", return_value={"ok": True, "checks": {}}))
            out = Path(tmp)
            (out / "verification.json").write_text('{"ok":true}')
            with patch("builtins.print"):
                self.assertEqual(workbench.verify(["ssh"], "pi", out), 1)
            report = json.loads((out / "verification.json").read_bytes())
            self.assertIn("changed", report["error"])
            self.assertEqual(report["runs"]["pi"]["error"], "board offline")
            self.assertFalse(report["ok"])
            self.assertNotIn("review", report)
