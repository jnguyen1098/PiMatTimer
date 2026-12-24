"""Exercise the exact public download formats without network, package or device access."""

import hashlib
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from practice import BASE

PIN = "0123456789" * 4
VERSION = "v1.0.0"


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.source = {
            "install.py": (BASE / "install.py").read_bytes(),
            "install.sh": (BASE / "install.sh").read_bytes(),
            "CHANGELOG.md": b"# Changes\n\n## v1.0.0\n",
            "README.md": b"[Development](docs/development.md) and [Online](https://example.org/)\n",
            "solves/solves3x3x3.txt": b"private",
        }

    def test_two_pinned_installers_one_checksum_list_no_history(self):
        import downloads

        assets = downloads.build(VERSION, PIN, self.source)
        self.assertEqual(assets, downloads.build(VERSION, PIN, dict(reversed(self.source.items()))))
        stem = f"PiMatTimer-{VERSION}"
        self.assertEqual(set(assets), {f"{stem}-setup.sh", f"{stem}-setup.zip", f"{stem}.sha256"})
        hashes = assets.pop(f"{stem}.sha256")
        expected = "".join(
            f"{hashlib.sha256(blob).hexdigest()}  {name}\n" for name, blob in sorted(assets.items())
        )
        self.assertEqual(hashes, expected.encode())
        with ZipFile(io.BytesIO(assets[f"{stem}-setup.zip"])) as archive:
            self.assertEqual(
                set(archive.namelist()), {"install.py", "install.sh", "README.md", "CHANGELOG.md"}
            )
            guide = archive.read("README.md")
            self.assertIn(f"/blob/{PIN}/docs/development.md".encode(), guide)
            self.assertIn(b"(https://example.org/)", guide)
            setup = archive.read("install.py")
            self.assertIn(f'PIN = "{PIN}"'.encode(), setup)
            self.assertIn(setup, assets[f"{stem}-setup.sh"])
            self.assertNotIn(b"\r", archive.read("install.sh"))
            compile(setup, "install.py", "exec")

    def test_extracted_guides_keep_section_links_without_a_local_docs_folder(self):
        import downloads

        self.source["README.md"] = (
            b"[LCD](docs/development.md#opt-in-on-a-wired-pi-4) "
            b"[Layout](hardware/cad/#drawing-registration) [Install](#install)"
        )
        self.source["CHANGELOG.md"] += b"[Trial](docs/development.md#time-a-live-pi-4-lcd)"
        payload = downloads.build(VERSION, PIN, self.source)[f"PiMatTimer-{VERSION}-setup.zip"]
        with ZipFile(io.BytesIO(payload)) as archive:
            readme = archive.read("README.md").decode()
            changes = archive.read("CHANGELOG.md").decode()
        self.assertIn(f"/blob/{PIN}/docs/development.md#opt-in-on-a-wired-pi-4)", readme)
        self.assertIn(f"/tree/{PIN}/hardware/cad/#drawing-registration)", readme)
        self.assertIn("[Install](#install)", readme)
        self.assertIn(f"/blob/{PIN}/docs/development.md#time-a-live-pi-4-lcd)", changes)

    def test_invalid_tag_pin_or_incomplete_artifact_is_rejected(self):
        import downloads

        for tag, sha in (("../other", PIN), ("v1.2.3", PIN), (VERSION, "bad"), ("main", PIN)):
            with self.assertRaises(ValueError):
                downloads.build(tag, sha, self.source)
        self.source["install.py"] = b"print('old installer')"
        with self.assertRaises(ValueError):
            downloads.build(VERSION, PIN, self.source)

    def test_standalone_shell_passes_arguments_and_retains_interactive_stdin(self):
        import downloads

        self.source["install.py"] = (
            b'import sys\nPIN = ""\nprint(PIN, __file__, sys.argv[1:], input())\n'
        )
        payload = downloads.build(VERSION, PIN, self.source)["PiMatTimer-v1.0.0-setup.sh"]
        self.assertEqual(payload[:19], b"#!/usr/bin/env bash")
        if sys.platform.startswith("linux"):
            root = Path(self.enterContext(TemporaryDirectory()))
            script = root / "installer file.sh"
            script.write_bytes(payload)
            result = subprocess.run(
                ["bash", script, "wired", "from", "a b"],
                text=True,
                input="answer\n",
                cwd=root,
                capture_output=True,
                env={**os.environ, "HOME": str(root)},
                check=True,
            )
            self.assertEqual(result.stdout.strip(), f"{PIN} {script} ['wired', 'from', 'a b'] answer")

    def test_command_packages_only_committed_sources_from_a_clean_tree(self):
        import downloads
        import manage

        with patch.object(downloads, "package", return_value=0) as pack:
            self.assertEqual(manage.main(["package", VERSION]), 0)
            pack.assert_called_once_with(VERSION)
        with patch.object(downloads, "git", return_value=" M install.py"), self.assertRaises(ValueError):
            downloads.package(VERSION)
