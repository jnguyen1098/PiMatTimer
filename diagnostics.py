"""Read-only board observations. Missing sensors are reported as unknown."""

import platform
import re
import subprocess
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


if __name__ == "__main__":
    import json

    print(json.dumps(snapshot(), indent=2))
