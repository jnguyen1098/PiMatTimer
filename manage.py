"""PiMatTimer commands. Run with Python 3.11 or newer from any directory."""

import json
import os
import re
import subprocess
import sys
from ipaddress import IPv4Address

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from practice import BASE, data_home
from releases import Releases

USAGE = """Choose a PiMatTimer command
  install [wired|headless|desktop] set up a per-user installation
  doctor [wired|headless|desktop]   inspect this checkout or an installed profile
  doctor pi                        inspect this checkout and the development Pi
  prepare                          install the pinned Chromium test browser
  quality                          run lint, formatting, typing and syntax checks
  package VERSION                  build pinned online installers and checksums
  package armhf                    build and rehearse the 32-bit side-by-side installer
  verify changes                   test this working copy on the desktop and Pi
  ci                               run all checks on Linux without a Pi or SSH
  fit                              review board and cable clearances offline
  fit solids                       check the unpowered trial in memory with build123d
  panel [pi]                       inspect local or development Pi display and power settings
  panel benchmark                  temporarily drive the Pi 4 LCD with disposable solves
  panel live                       mirror the disposable browser preview to the Pi 4 LCD
  panel record                     record two Pi 4 LCD runs for side-by-side replay
  record                           save inputs from the running virtual screen
  replay inspection|minute|recording  exercise a scenario on the Pi
  latency                          measure mock pad edges to Tk pixels on the Pi
  keyboard                         test the original Tk timer with keyboard pads
  check [browser] [display] [live] core tests with optional Chromium, Xvfb or Node
  screen [user@host] [address]      drive the Tk mini screen on an isolated Pi display
  preview [user@host] [address]     capture and check a walkthrough of the working copy
  pi status|deploy|rollback         manage the Pi over SSH, with the same optional target
  pi diagnostics|benchmark|verify   read sensors, time the code or retest the release
  Omit 'pi' to run these actions directly on the device."""
REMOTE = ("status", "deploy", "rollback", "diagnostics", "benchmark", "verify")


def ssh_options(target, address):
    if not re.fullmatch(r"(?:[\w][\w.-]*@)?[A-Za-z0-9][A-Za-z0-9.-]*", target, re.ASCII):
        raise ValueError("Expected a host name or user@host")
    cmd = [
        "ssh",
        "-4",
        "-T",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "ConnectTimeout=10",
        "-o",
        "ServerAliveInterval=15",
        "-o",
        "ServerAliveCountMax=3",
    ]
    if address:
        cmd.extend(
            [
                "-o",
                "HostName=" + str(IPv4Address(address)),
                "-o",
                "HostKeyAlias=" + target.split("@")[-1],
            ]
        )
    return cmd


def ssh_command(action, target="pimat4.local", address=None):
    if action not in REMOTE:
        raise ValueError("Unknown remote action")
    cmd = ssh_options(target, address)
    return [*cmd, target, "exec python3 -B ~/PiMatTimer/manage.py " + action]


def remote(action, args):
    if len(args) > 2:
        raise ValueError(USAGE)
    return subprocess.call(ssh_command(action, *args))


def check(options):
    modes = {"browser": "PIMAT_TEST_BROWSER", "display": "PIMAT_TEST_DISPLAY", "live": "PIMAT_TEST_LIVE"}
    if set(options) - modes.keys():
        raise ValueError(USAGE)
    env = {**os.environ, **{flag: str(int(name in options)) for name, flag in modes.items()}}
    # Target our root files. Default discovery can import the vendored submodule.
    tests = sorted(path.stem for path in BASE.glob("test_*.py"))
    if not tests:
        raise ValueError("No regression tests found")
    cmd = [sys.executable, "-B", "-m", "unittest", "-q", *tests]
    if "display" in options:
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 480x320x24 -nolisten tcp", *cmd]
    return subprocess.call(cmd, cwd=BASE, env=env)


def main(args):
    if not args:
        print(USAGE)
        return 0
    action, *rest = args
    if args == ["package", "armhf"]:
        from armhf import package as package_armhf

        return package_armhf()
    if action == "package" and len(rest) == 1:
        from downloads import package

        return package(rest[0])
    if action == "install":
        from install import main as setup

        setup(rest)
        return 0
    if action in ("installed", "provision") or (action == "doctor" and rest and rest[0] != "pi"):
        from install import MODES
        from installation import diagnose as diagnose_installation
        from installation import operate, provision

        if not rest or rest[0] not in MODES:
            raise ValueError(USAGE)
        mode, *parameters = rest
        if action == "installed":
            return operate(mode, parameters)
        if action == "provision" and len(parameters) <= 1:
            return provision(mode, *parameters)
        if action == "doctor" and not parameters:
            return diagnose_installation(mode)
        raise ValueError(USAGE)
    verifying = action == "verify" and rest[:1] == ["changes"]
    if (action in ("quality", "ci", "prepare") and not rest) or verifying:
        from tooling import ensure, prepare, show_quality

        status = ensure(args)
        if status is not None:
            return status
        if action == "prepare":
            return prepare()
        if action == "quality":
            return show_quality()
        if action == "ci":
            from workbench import verify

            return verify()
    if action == "doctor" and not rest:
        from doctor import diagnose

        return diagnose()
    if args == ["fit", "solids"]:
        from hardware.cad.trial import audit

        try:
            print(json.dumps(audit(), indent=2))
        except ModuleNotFoundError as exc:
            if exc.name != "build123d":
                raise
            raise ValueError(
                "The optional solid check needs build123d 0.11.1 in a CAD environment"
            ) from exc
        return 0
    if args == ["fit"]:
        from hardware.cad.fit import review

        print("Digital clearance study", review(BASE))
        return 0
    if action == "panel":
        if not rest:
            from diagnostics import panel

            print(json.dumps(panel(), indent=2))
            return 0
        if rest[0] not in ("pi", "benchmark", "live", "record") or len(rest) > 3:
            raise ValueError(USAGE)
        target = rest[1] if len(rest) > 1 else "pimat4.local"
        options = ssh_options(target, rest[2] if len(rest) > 2 else None)
        if rest[0] == "live":
            from preview import run

            return run("panel", options, target)
        if rest[0] in ("benchmark", "record"):
            from workbench import benchmark_panel

            if rest[0] == "record":
                return benchmark_panel(options, target, record=True)
            return benchmark_panel(options, target)
        # Send only the read-only probe, even if the spare Pi has an older checkout.
        try:
            return subprocess.run(
                [*options, target, "exec python3 -B - panel"],
                input=(BASE / "diagnostics.py").read_bytes(),
                timeout=30,
            ).returncode
        except subprocess.TimeoutExpired as exc:
            raise ValueError("No panel report received within 30 seconds") from exc
    if action == "record" and not rest:
        from workbench import record

        return record()
    board = action == "doctor" and rest[:1] == ["pi"]
    if verifying or board or action in ("latency", "replay"):
        if action == "replay" and not rest:
            raise ValueError(USAGE)
        scenario = rest[0] if action == "replay" else None
        dest = rest if action == "latency" else rest[1:]
        if len(dest) > 2:
            raise ValueError(USAGE)
        target = dest[0] if dest else "pimat4.local"
        options = ssh_options(target, dest[1] if len(dest) == 2 else None)
        if board:
            from doctor import diagnose

            return diagnose(options, target)
        from workbench import experiment, verify

        if verifying:
            return verify(options, target)
        return experiment(options, target, scenario)
    if action in ("screen", "preview"):
        from preview import run

        if len(rest) > 2:
            raise ValueError(USAGE)
        target = rest[0] if rest else "pimat4.local"
        options = ssh_options(target, rest[1] if len(rest) == 2 else None)
        return run(action, options, target)
    if action == "pi" and rest and rest[0] in REMOTE:
        return remote(rest[0], rest[1:])
    if action == "check":
        return check(rest)
    if rest:
        raise ValueError(USAGE)
    if action == "diagnostics":
        from diagnostics import snapshot

        print(json.dumps(snapshot(), indent=2))
        return 0
    if action == "keyboard":
        return subprocess.call([sys.executable, "-B", "timer.py", "keyboard"], cwd=BASE)
    store = Releases(data_home(), BASE)
    if action in ("verify", "benchmark"):
        store.run_check(action)
    elif action in ("deploy", "rollback"):
        if not sys.platform.startswith("linux"):
            raise ValueError("Use 'pi " + action + "' to run this on the Pi.")
        if action == "deploy":
            store.deploy()
        else:
            store.rollback()
    elif action != "status":
        raise ValueError(USAGE)
    current, previous = store.read()
    print("Active  ", current or "none")
    print("Previous", previous or "none")
    print("Development releases", store.home / "releases")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (EOFError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
