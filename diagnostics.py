"""Read-only board observations. Missing sensors are reported as unknown."""

import platform
import re
import subprocess
from os import readlink
from pathlib import Path
from shutil import which

FLAGS = ("Undervoltage", "CPU capped", "Throttled", "Soft temperature limit")


def decode_flags(raw):
    match = re.fullmatch(r"throttled=0x([0-9a-fA-F]+)", raw.strip())
    if not match:
        return None
    bits = int(match[1], 16)
    return {
        key: [name for i, name in enumerate(FLAGS) if bits & (1 << (i + shift))]
        for key, shift in (("now", 0), ("since_boot", 16))
    }


def snapshot(root=Path("/")):
    def read(relative):
        try:
            return (root / relative).read_text(errors="replace").strip("\x00\n ")
        except OSError:
            return ""

    def scaled(path):
        try:
            return round(int(read(path)) / 1000, 1)
        except ValueError:
            return None

    pi = read("proc/device-tree/model")
    power = None
    tool = which("vcgencmd") if pi.startswith("Raspberry Pi") else None
    if tool:
        try:
            raw = subprocess.check_output(
                [tool, "get_throttled"], text=True, timeout=1, stderr=subprocess.DEVNULL
            )
            power = decode_flags(raw)
        except (OSError, subprocess.SubprocessError):
            pass

    mem = dict(re.findall(r"^(\w+):\s+(\d+) kB", read("proc/meminfo"), re.M))
    ram = None
    if {"MemTotal", "MemAvailable"} <= mem.keys():
        ram = round((int(mem["MemTotal"]) - int(mem["MemAvailable"])) / 1024)
    cpu = None
    row = read("proc/stat").partition("\n")[0].split()
    if len(row) >= 6 and row[0] == "cpu" and all(x.isdecimal() for x in row[1:9]):
        # The kernel already includes guest time in user/nice.
        fields = list(map(int, row[1:9]))
        cpu = [sum(fields), fields[3] + fields[4]]
    return {
        "device": pi or platform.system(),
        "cpu": cpu,
        "temp_c": scaled("sys/class/thermal/thermal_zone0/temp"),
        "cpu_mhz": scaled("sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"),
        "ram_mb": ram,
        "power": power,
    }


def _text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip("\x00\n \t") or None
    except OSError:
        return None


def _cell(path):
    """A device tree u32 is a single big-endian cell, including on little-endian hosts."""
    try:
        value = path.read_bytes()
    except OSError:
        return None
    return int.from_bytes(value, "big") if len(value) == 4 else None


def _declarations(root):
    """Show the main boot file's declarations. Firmware decides which filters and includes apply."""
    for relative in ("boot/firmware/config.txt", "boot/config.txt"):
        path = root / relative
        if path.is_file():
            break
    else:
        return None, []
    section = "all"
    overlays = []
    for line in (_text(path) or "").splitlines():
        line = line.partition("#")[0].strip()
        if line.startswith("[") and line.endswith("]"):
            # Conditional headers can contain a board serial or EDID. Don't copy those.
            name = line[1:-1].lower()
            section = name if re.fullmatch(r"all|none|(?:pi|cm)[0-9][a-z0-9+]*", name) else "conditional"
        elif line.startswith("dtoverlay="):
            name, *options = re.split("[:,]", line.partition("=")[2])
            if not re.fullmatch(r"[-a-zA-Z0-9_.]+", name):
                continue
            entry = {"name": name, "section": section}
            for option in options:
                key, _, value = option.strip().partition("=")
                if key in ("fps", "rotate", "speed") and re.fullmatch(r"[0-9]{1,10}", value):
                    entry[key] = int(value)
            overlays.append(entry)
    return relative, overlays


def _spi(device):
    node = device / "of_node"
    try:
        driver = Path(readlink(device / "driver")).name
    except OSError:
        driver = None
    names = _text(node / "compatible")
    compatible = names.split("\x00") if names else []
    hz = _cell(node / "spi-max-frequency") or None
    # A touchscreen shares the SPI bus. Never turn an unknown peripheral's clock into a frame rate.
    models = {re.sub("^fb_", "", name.split(",")[-1]) for name in [driver or "", *compatible]}
    lcd = models.intersection({"ili9486", "ili9341", "ili9488", "st7796", "st7789v"})
    return {
        "driver": driver,
        "compatible": compatible,
        "max_hz": hz,
        "fps": _cell(node / "fps"),
        "rotation": _cell(node / "rotate"),
        "ideal_480x320_rgb565_ms": round(480 * 320 * 16 * 1000 / hz, 2) if hz and lcd else None,
    }


def panel(root=Path("/")):
    """Inspect the display path without opening /dev/fb*, GPIO, X11 or the timer."""
    config, overlays = _declarations(root)
    frames = {}
    for fb in sorted((root / "sys/class/graphics").glob("fb[0-9]*")):
        size = _text(fb / "virtual_size") or ""
        bpp = _text(fb / "bits_per_pixel") or ""
        frames[fb.name] = {
            "driver": _text(fb / "name"),
            "virtual_size": (
                [int(v) for v in size.split(",")]
                if re.fullmatch(r"[1-9]\d{0,5},[1-9]\d{0,5}", size)
                else None
            ),
            "bpp": int(bpp) if re.fullmatch(r"[1-9]\d{0,2}", bpp) else None,
        }
    spi = root / "sys/bus/spi/devices"
    drm = root / "sys/class/drm"
    process_names = (_text(file) for file in (root / "proc").glob("[0-9]*/comm"))
    copies = {name for name in process_names if name in ("fbcp", "fbcp-ili9341")}
    os_release = _text(root / "etc/os-release") or ""
    os_name = re.search(r"^PRETTY_NAME=(.*)$", os_release, re.M)
    sensors = snapshot(root)
    return {
        "device": _text(root / "proc/device-tree/model"),
        "os": os_name.group(1).strip("\"'") if os_name else None,
        "kernel": _text(root / "proc/sys/kernel/osrelease"),
        "power": sensors["power"],
        "temp_c": sensors["temp_c"],
        "config": config,
        "declared_overlays": overlays,
        "framebuffers": frames,
        "spi": {p.name: _spi(p) for p in sorted(spi.glob("spi[0-9]*.[0-9]*"))},
        "drm": {p.parent.name: _text(p) for p in sorted(drm.glob("card*-*/status"))},
        "copy_processes": sorted(copies),
    }


if __name__ == "__main__":
    import json
    import sys

    print(json.dumps(panel() if sys.argv[1:] == ["panel"] else snapshot(), indent=2))
