"""Build on a spare Pi. The ZIP installer must also run on stock Raspbian Python 3.7."""

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ARCH = "arm-linux-gnueabihf"
LOADER = "lib/" + ARCH + "/ld-linux-armhf.so.3"
PYTHON = "usr/bin/python3.11"
DESKTOP = "PiMatTimer Modern.desktop"
LAUNCHER = "run-timer-modern"


def power():
    reading = subprocess.check_output(["vcgencmd", "get_throttled"], timeout=5)
    return int(reading.split(b"=")[1], 0)


def wait_power():
    """Sticky flags describe past events. Wait out live voltage, clock or thermal warnings."""
    clear = False
    for _ in range(30):
        active = power() & 15
        if clear and not active:
            return
        clear = not active
        time.sleep(1)
    raise RuntimeError("Unstable power or temperature. Let the Pi recover before installing.")


def private(runtime):
    paths = ("lib/" + ARCH, "usr/lib/" + ARCH, "usr/lib", "lib")
    libs = ":".join(str(runtime / path) for path in paths)
    command = [str(runtime / LOADER), "--library-path", libs, str(runtime / PYTHON), "-B"]
    env = {
        "PYTHONHOME": str(runtime / "usr"),
        "PYTHONPATH": str(runtime / "usr/lib/python3/dist-packages"),
        "PYTHONNOUSERSITE": "1",
        "TCL_LIBRARY": str(runtime / "usr/share/tcltk/tcl8.6"),
        "TK_LIBRARY": str(runtime / "usr/share/tcltk/tk8.6"),
    }
    return command, env


def launchers(home, release):
    command, env = private(release / "runtime")
    env["XDG_DATA_HOME"] = str(home.parent)
    script = [
        "#!/bin/sh",
        "set -eu",
        "umask 077",
        "exec 2>" + shlex.quote(str(home / "wired/last-error.log")),
        "cd " + shlex.quote(str(release / "app")),
        'export GPIOZERO_PIN_FACTORY="${GPIOZERO_PIN_FACTORY:-rpigpio}"',
        *("export " + key + "=" + shlex.quote(value) for key, value in env.items()),
        "exec " + " ".join(map(shlex.quote, command)) + " armhf.py run",
    ]
    path = (home / "bin" / LAUNCHER).as_posix()
    if not re.fullmatch(r"[-\w./ :]+", path) or (os.name != "nt" and ":" in path):
        raise ValueError("Unsupported character in desktop launcher path")
    desktop = [
        "[Desktop Entry]",
        "Type=Application",
        "Name=PiMatTimer Modern",
        'Exec="' + path + '"',
        "Terminal=false",
        "Icon=appointment-soon",
    ]
    return ("\n".join(script) + "\n").encode(), ("\n".join(desktop) + "\n").encode()


def copy_data(stage, source):
    """Runs inside the private interpreter. Use the normal verified backup and import."""
    from storage import Library, _snapshot

    before = _snapshot(source)
    library = Library(stage, "wired")
    active = library.migrate(source)
    if _snapshot(active) != before or _snapshot(source) != before:
        raise ValueError("Timer data changed during transfer. Close the original timer.")


def seed(release, stage, source):
    command, env = private(release / "runtime")
    subprocess.run(
        [*command, "armhf.py", "import", str(stage), str(source)],
        cwd=release / "app",
        env={**os.environ, **env},
        check=True,
        timeout=180,
    )


def write(path, data, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as out:
        out.write(data)
        if executable:
            path.chmod(0o700)
        out.flush()
        os.fsync(out.fileno())


def unpack(bundle, stage, check):
    with ZipFile(bundle) as archive:
        raw = archive.read("manifest.json")
        manifest = json.loads(raw)
        revision = manifest["revision"]
        if not re.fullmatch("[a-f0-9]{40}", revision):
            raise ValueError("Invalid application revision")
        release = stage / "wired/releases" / revision
        files = manifest["files"]
        names = archive.namelist()
        if (
            len(names) != len(set(names))
            or set(names) - {"__main__.py", "manifest.json"} != files.keys()
        ):
            raise ValueError("Unexpected installer content")
        written = 0
        for name, digest in files.items():
            path = PurePosixPath(name)
            if (
                path.as_posix() != name
                or not name.startswith(("runtime/", "app/"))
                or ".." in path.parts
                or "\\" in name
                or ":" in name
            ):
                raise ValueError("Unexpected package path")
            data = archive.read(name)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Damaged package member " + name)
            target = release / name
            write(target, data, name in ("runtime/" + LOADER, "runtime/" + PYTHON))
            if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                raise ValueError("Installed file failed verification " + name)
            written += len(data)
            if written >= 8 * 1024 * 1024:
                check()
                written = 0
        write(release / "manifest.json", raw)
    return release


def install(bundle, user, check=wait_power):
    """One-time side-by-side install. Publish the desktop entry only after verification."""
    source = user / "PiMatTimer"
    desktop = user / "Desktop"
    home = user / ".local/share/PiMatTimer"
    launcher = home / "bin" / LAUNCHER
    shortcut = desktop / DESKTOP
    if not desktop.is_dir() or not source.is_dir():
        raise ValueError("Expected an existing Desktop and PiMatTimer checkout in the home folder")
    for path in (source, desktop, user / ".local", home.parent, home, home / "bin", home / "backups"):
        if path.is_symlink():
            raise ValueError("Unexpected symbolic link " + str(path))
    wired = home / "wired"
    for path in (wired, launcher, shortcut):
        if os.path.lexists(path):
            raise FileExistsError("Existing installation or launcher. Leaving it alone: " + str(path))
    check()
    home.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=home, prefix=".stage-") as tmp:
        stage = Path(tmp)
        release = unpack(bundle, stage, check)
        script, entry = launchers(home, home / release.relative_to(stage))
        write(stage / LAUNCHER, script, executable=True)
        write(stage / DESKTOP, entry, executable=True)
        check()
        seed(release, stage, source)
        (backup,) = (stage / "backups").glob("wired-*.zip")
        check()
        launcher.parent.mkdir(exist_ok=True)
        (home / "backups").mkdir(exist_ok=True)
        os.link(backup, home / "backups" / backup.name)
        (stage / "wired").rename(wired)
        try:
            os.link(stage / LAUNCHER, launcher)
            try:
                os.link(stage / DESKTOP, shortcut)
            except OSError:
                launcher.unlink()
                raise
        except OSError:
            wired.rename(stage / "wired")
            raise
    return shortcut


def capture_png():
    """The old desktop's scrot expects a filename. Keep captures in memory."""
    from io import BytesIO

    from PIL import ImageGrab

    buffer = BytesIO()
    with ImageGrab.grab(xdisplay=os.environ["DISPLAY"]) as image:
        image.save(buffer, format="PNG")
    return buffer.getvalue()


def run():
    from practice import data_home
    from releases import exclusive
    from storage import Library
    from timer import Stopwatch
    from webserver import server

    library = Library(data_home(), "wired")
    with exclusive(library.base):
        server.app.config["CAPTURE_PNG"] = capture_png
        # Use the mat's six reserves. Avoid starting a second CPU-heavy process on the battery.
        session = library.session(live=False)
        try:
            app = Stopwatch(keyboard=False, session=session)
        except BaseException:
            session.close()
            raise
        app.root.mainloop()


# Build steps run on a modern Debian development Pi. They never run on the assembled mat.
PROGRAM = (
    "armhf.py",
    "timer.py",
    "imagegen.py",
    "practice.py",
    "results.py",
    "storage.py",
    "timing.py",
    "scrambles.py",
    "releases.py",
    "install.py",
    "webserver/server.py",
    "webserver/templates/index.html",
)
PACKAGES = (
    "python3.11",
    "python3-tk",
    "python3-pil.imagetk",
    "python3-flask",
    "python3-gpiozero",
    "python3-rpi.gpio",
)


def download(root):
    """APT handles dependency resolution, signatures and hashes using an empty local package database."""
    local = root / "apt"
    for name in ("lists/partial", "archives/partial", "empty", "logs", "preferences.d"):
        (local / name).mkdir(parents=True)
    (local / "status").touch()
    prefix = "deb [arch=armhf signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://deb.debian.org/"
    (local / "sources.list").write_text(
        prefix + "debian bookworm main\n" + prefix + "debian-security bookworm-security main\n"
    )
    config = local / "apt.conf"
    config.write_text(f"""
Dir::Etc "{local}";
Dir::Etc::parts "empty";
Dir::Etc::main "unused";
Dir::Etc::sourceparts "empty";
Dir::State "{local}";
Dir::State::status "{local}/status";
Dir::Cache "{local}";
Dir::Log "{local}/logs";
APT::Architecture "armhf";
APT::Architectures {{ "armhf"; }};
Acquire::Languages "none";
Acquire::Retries "2";
""")
    env = {**os.environ, "APT_CONFIG": str(config), "HOME": str(root), "TMPDIR": str(root)}
    for args in (
        ("update", "--error-on=any"),
        ("--download-only", "--no-install-recommends", "--assume-yes", "install", *PACKAGES),
    ):
        subprocess.run(["apt-get", "-q", *args], env=env, cwd=local, check=True, timeout=300)
    runtime = root / "runtime"
    packages = sorted((local / "archives").glob("*.deb"))
    for path in packages:
        subprocess.run(["dpkg-deb", "-x", path, runtime], env=env, check=True, timeout=60)
    return runtime, [p.name for p in packages]


WARM = """
import sys, py_compile, pathlib
import flask, tkinter, gpiozero.pins.rpigpio, RPi.GPIO, pkg_resources, concurrent.futures.thread
from PIL import Image, ImageDraw, ImageTk
from werkzeug.serving import make_server
root = pathlib.Path(sys.prefix).resolve()
for mod in tuple(sys.modules.values()):
    source = getattr(mod, "__file__", None)
    if source and source.endswith(".py"):
        path = pathlib.Path(source).resolve()
        if path.is_relative_to(root):
            py_compile.compile(str(path), dfile=str(path.relative_to(root)), doraise=True,
                               invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)
"""


def bundle(source, revision, runtime, packages, output):
    files = {}
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=2) as archive:

        def add(name, path):
            data = path.read_bytes()
            files[name] = hashlib.sha256(data).hexdigest()
            archive.writestr(name, data)

        archive.writestr("__main__.py", (source / "armhf.py").read_bytes())
        artworks = sorted((source / "resources").glob("*.gif"))
        for path in [*(source / name for name in PROGRAM), *artworks]:
            if path.is_symlink() or path.resolve() != path:
                raise ValueError("Expected a regular application file")
            add("app/" + path.relative_to(source).as_posix(), path)

        # Store only regular files. Flatten library aliases inside this runtime, never host links.
        for folder in ("lib/" + ARCH, PYTHON, "usr/lib", "usr/share/tcltk"):
            node = runtime / folder
            for path in [node] if node.is_file() else sorted(node.rglob("*")):
                if path.is_file() and path.resolve().is_relative_to(runtime):
                    add("runtime/" + path.relative_to(runtime).as_posix(), path)
        manifest = {"revision": revision, "packages": packages, "files": files}
        archive.writestr("manifest.json", json.dumps(manifest, sort_keys=True))


def build(source, commit, scratch):
    from test_armhf import rehearse

    runtime, packages = download(scratch)
    command, env = private(runtime)
    subprocess.run(
        [*command, "-c", WARM],
        env={**os.environ, **env, "HOME": str(scratch), "GPIOZERO_PIN_FACTORY": "mock"},
        cwd=scratch,
        check=True,
        timeout=120,
    )
    output = scratch / "PiMatTimer-armhf.zip"
    bundle(source, commit, runtime, packages, output)
    rehearse(output, scratch / "trial user")
    return output


def package():
    from practice import BASE
    from releases import git, revision
    from results import replace_bytes

    if sys.platform != "linux" or os.getuid() == 0:
        raise ValueError("Build as a regular user on a Debian Pi with 32-bit execution support.")
    if git(BASE, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Commit or set aside local changes before packaging.")
    commit = revision(git(BASE, "rev-parse", "HEAD"))
    with TemporaryDirectory(dir="/dev/shm", prefix="pimattimer-") as tmp:
        output = build(BASE, commit, Path(tmp))
        data = output.read_bytes()
    target = BASE / "previews" / output.name
    target.parent.mkdir(exist_ok=True)
    replace_bytes(target, data)
    digest = hashlib.sha256(data).hexdigest()
    replace_bytes(target.with_suffix(".sha256"), f"{digest}  {target.name}\n".encode())
    print("Built and rehearsed", target, "from", commit, "SHA256", digest)
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["install"] and sys.argv[0].endswith(".zip"):
        if sys.platform != "linux" or os.getuid() == 0:
            sys.exit("Install as the owner of the original timer.")
        os.umask(0o077)
        print("Installed", install(Path(sys.argv[0]), Path.home()))
    elif len(sys.argv) == 4 and sys.argv[1] == "import":
        copy_data(Path(sys.argv[2]), Path(sys.argv[3]))
    elif sys.argv[1:] == ["run"]:
        run()
    else:
        sys.exit("Use python3 PiMatTimer-armhf.zip install on the original Pi.")
