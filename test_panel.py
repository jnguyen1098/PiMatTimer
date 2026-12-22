"""Display evidence comes only from an isolated fixture or the explicit development target."""

import ast
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import diagnostics
import manage


class PanelTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.root = Path(home.name)

    def put(self, name, value):
        dest = self.root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(value, int):
            value = value.to_bytes(4, "big")
        dest.write_bytes(value if isinstance(value, bytes) else value.encode())

    def report(self):
        with patch("diagnostics.which", return_value=None):
            return diagnostics.panel(self.root)

    def test_mhs_path_and_touch_have_independent_limits(self):
        self.put("proc/device-tree/model", b"Raspberry Pi 3 Model B Plus\x00")
        self.put("etc/os-release", 'PRETTY_NAME="Test OS"\n')
        self.put("proc/sys/kernel/osrelease", "5.10-test\n")
        self.put("sys/class/graphics/fb0/name", "BCM2708 FB\n")
        self.put("sys/class/graphics/fb1/name", "fb_ili9486\n")
        self.put("sys/class/graphics/fb1/virtual_size", "480,320\n")
        self.put("sys/class/graphics/fb1/bits_per_pixel", "16\n")
        for n, name, hz in [(0, "ilitek,ili9486", 115_000_000), (1, "ti,ads7846", 2_000_000)]:
            base = f"sys/bus/spi/devices/spi0.{n}/of_node/"
            self.put(base + "compatible", name + "\x00generic\x00")
            self.put(base + "spi-max-frequency", hz)
        self.put("sys/bus/spi/devices/spi0.0/of_node/fps", 30)
        self.put("sys/bus/spi/devices/spi0.0/of_node/rotate", 90)
        self.put("proc/107/comm", "fbcp\n")
        self.put("proc/108/comm", "fbcp-ili9341\n")
        self.put("proc/109/comm", "unrelated\n")
        got = self.report()
        self.assertEqual(got["device"], "Raspberry Pi 3 Model B Plus")
        self.assertEqual((got["os"], got["kernel"]), ("Test OS", "5.10-test"))
        self.assertEqual(got["copy_processes"], ["fbcp", "fbcp-ili9341"])
        frame = got["framebuffers"]["fb1"]
        self.assertEqual(
            (frame["driver"], frame["virtual_size"], frame["bpp"]), ("fb_ili9486", [480, 320], 16)
        )
        lcd = got["spi"]["spi0.0"]
        self.assertEqual(lcd["compatible"], ["ilitek,ili9486", "generic"])
        self.assertEqual((lcd["max_hz"], lcd["fps"], lcd["rotation"]), (115_000_000, 30, 90))
        self.assertEqual(lcd["ideal_480x320_rgb565_ms"], 21.37)
        touch = got["spi"]["spi0.1"]
        self.assertEqual(touch["max_hz"], 2_000_000)
        self.assertIsNone(touch["ideal_480x320_rgb565_ms"])
        self.assertIsNone(got["power"])
        self.assertNotIn("unrelated", json.dumps(got))

    def test_configuration_is_not_asserted_live_and_never_exposes_private_options(self):
        self.put("boot/config.txt", "dtoverlay=old\n")
        self.put(
            "boot/firmware/config.txt",
            "# dtoverlay=unused\n[pi4]\ndtoverlay=vc4-kms-v3d\n[all]\n"
            "dtoverlay=mhs35,rotate=90,speed=32000000,custom=secret # private\n"
            "include hidden.txt\ndtparam=other=secret\n",
        )
        self.put("boot/firmware/hidden.txt", "dtoverlay=hidden\n")
        self.put("sys/class/drm/card1-HDMI-A-1/status", "disconnected\n")
        self.put("sys/class/drm/card1-HDMI-A-1/edid", "secret")
        self.put("proc/100/cmdline", b"fbcp\x00private")
        got = self.report()
        self.assertEqual(got["config"], "boot/firmware/config.txt")
        self.assertEqual(
            got["declared_overlays"],
            [
                {"section": "pi4", "name": "vc4-kms-v3d"},
                {"section": "all", "name": "mhs35", "rotate": 90, "speed": 32000000},
            ],
        )
        self.assertEqual(got["drm"], {"card1-HDMI-A-1": "disconnected"})
        self.assertEqual(got["spi"], {})
        for term in ("private", "hidden", "secret", "old", "unused"):
            self.assertNotIn(term, json.dumps(got))

    def test_absent_and_malformed_properties_do_not_invent_a_screen(self):
        empty = self.report()
        for field in ("config", "device", "power", "os", "kernel"):
            self.assertIsNone(empty[field])
        self.assertFalse(empty["framebuffers"])
        self.put("boot/config.txt", "dtoverlay=mhs35:rotate=90\n")
        self.put("sys/class/graphics/fb0/virtual_size", "0,nan")
        self.put("sys/class/graphics/fb0/bits_per_pixel", "bad")
        self.put("sys/bus/spi/devices/spi0.0/of_node/spi-max-frequency", b"\xff\xff")
        self.put("sys/bus/spi/devices/spi0.0/of_node/fps", b"")
        self.put("sys/bus/spi/devices/spi0.1/of_node/spi-max-frequency", 0)
        self.put("sys/bus/spi/devices/spi0.2/of_node/spi-max-frequency", 32_000_000)
        got = self.report()
        self.assertEqual(got["declared_overlays"][0], {"section": "all", "name": "mhs35", "rotate": 90})
        self.assertIsNone(got["framebuffers"]["fb0"]["virtual_size"])
        self.assertIsNone(got["framebuffers"]["fb0"]["bpp"])
        self.assertIsNone(got["spi"]["spi0.0"]["max_hz"])
        self.assertIsNone(got["spi"]["spi0.0"]["fps"])
        for bus in got["spi"].values():
            self.assertIsNone(bus["ideal_480x320_rgb565_ms"])

    def test_firmware_and_actual_binding_are_distinct_from_boot_requests(self):
        self.put("proc/device-tree/model", "Raspberry Pi 4 Model B Rev 1.1")
        self.put("boot/config.txt", "dtoverlay=mhs35,speed=115000000")
        self.put("sys/bus/spi/devices/spi0.0/of_node/spi-max-frequency", 32_000_000)
        driver = self.root / "sys/bus/spi/devices/spi0.0/driver"

        with (
            patch("diagnostics.which", return_value="vcgencmd"),
            patch("diagnostics.subprocess.check_output", return_value="throttled=0x50001") as read,
            patch("diagnostics.readlink", return_value="../../../drivers/fb_ili9486") as readlink,
        ):
            got = diagnostics.panel(self.root)
        readlink.assert_called_once_with(driver)
        read.assert_called_once()
        self.assertEqual(read.call_args.args[0], ["vcgencmd", "get_throttled"])
        self.assertEqual(got["power"]["now"], ["Undervoltage"])
        self.assertEqual(got["power"]["since_boot"], ["Undervoltage", "Throttled"])
        bus = got["spi"]["spi0.0"]
        self.assertEqual(bus["driver"], "fb_ili9486")
        self.assertEqual(bus["ideal_480x320_rgb565_ms"], 76.8)
        self.assertEqual(got["declared_overlays"][0]["speed"], 115_000_000)

    def test_standalone_probe_can_be_parsed_by_the_original_board_interpreter(self):
        # The original board's system Python is 3.7. The app itself needs a newer runtime.
        source = Path(diagnostics.__file__).read_text(encoding="utf-8")
        ast.parse(source, feature_version=(3, 7))

    def test_local_and_remote_use_the_same_read_only_source_without_a_deploy(self):
        with patch("diagnostics.panel", return_value={"spi": {}}), redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(manage.main(["panel"]), 0)
            self.assertEqual(json.loads(buf.getvalue()), {"spi": {}})
        with patch("manage.subprocess.run", return_value=subprocess.CompletedProcess([], 7)) as run:
            self.assertEqual(manage.main(["panel", "pi"]), 7)
            args = run.call_args.args[0]
            self.assertIn("StrictHostKeyChecking=yes", args)
            self.assertIn("BatchMode=yes", args)
            self.assertEqual(args[-2:], ["pimat4.local", "exec python3 -B - panel"])
            self.assertEqual(run.call_args.kwargs["input"], Path(diagnostics.__file__).read_bytes())
            self.assertGreater(run.call_args.kwargs["timeout"], 0)
            for invalid in (["panel", "unknown"], ["panel", "pi", "-bad"], ["panel", "pi", "pi", "bad"]):
                with self.assertRaises(ValueError):
                    manage.main(invalid)
            run.assert_called_once()
