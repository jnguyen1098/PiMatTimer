"""PiMatTimer commands. Run with Python 3.11 or newer from any directory."""

from ipaddress import IPv4Address
import json
import os
import re
import subprocess
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from practice import BASE, data_home
from releases import Releases

USAGE = """Choose a PiMatTimer command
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
    cmd = ["ssh", "-4", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
           "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3"]
    if address:
        cmd.extend(["-o", "HostName=" + str(IPv4Address(address)),
                    "-o", "HostKeyAlias=" + target.split("@")[-1]])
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
    modes = {"browser": "PIMAT_TEST_BROWSER", "display": "PIMAT_TEST_DISPLAY",
             "live": "PIMAT_TEST_LIVE"}
    if set(options) - modes.keys():
        raise ValueError(USAGE)
    env = {**os.environ, **{flag: str(int(name in options)) for name, flag in modes.items()}}
    # Target our root files. Default discovery can import the vendored submodule.
    tests = sorted(path.stem for path in BASE.glob("test_*.py"))
    if not tests:
        raise ValueError("No regression tests found")
    cmd = [sys.executable, "-B", "-m", "unittest", "-q", *tests]
    if "display" in options:
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 480x320x24", *cmd]
    return subprocess.call(cmd, cwd=BASE, env=env)


def main(args):
    if not args:
        print(USAGE)
        return 0
    action, *rest = args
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
    print("Timer solves", BASE / "solves")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
