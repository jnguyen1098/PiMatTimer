"""Build reproducible, revision-pinned online installers from committed sources."""

import hashlib
import io
import re
import subprocess
from zipfile import ZipFile, ZipInfo

from practice import BASE
from releases import git, revision
from results import replace_bytes

FILES = ("install.py", "install.sh", "README.md", "CHANGELOG.md")


def build(version, commit, source):
    revision(commit)
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Use a release version such as v1.0.0")
    files = {name: source[name].replace(b"\r\n", b"\n") for name in FILES}
    if f"## {version}".encode() not in files["CHANGELOG.md"].splitlines():
        raise ValueError("Missing changelog entry for " + version)
    if files["install.py"].count(b'PIN = ""') != 1:
        raise ValueError("Expected a single unpinned installer")
    setup = files["install.py"].replace(b'PIN = ""', f'PIN = "{commit}"'.encode())
    compile(setup, "install.py", "exec")
    files["install.py"] = setup

    # The release ZIP does not carry the full documentation and CAD tree.
    def repo_link(match):
        kind = "tree" if match[1].partition(b"#")[0].endswith(b"/") else "blob"
        return f"](https://github.com/jnguyen1098/PiMatTimer/{kind}/{commit}/".encode() + match[1] + b")"

    for doc in ("README.md", "CHANGELOG.md"):
        files[doc] = re.sub(
            rb"\]\(([\w./-]+(?:#[\w-]+)?)\)",
            repo_link,
            files[doc],
        )
    buf = io.BytesIO()
    with ZipFile(buf, "w") as archive:
        for name, contents in files.items():
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(item, contents)

    # A quoted heredoc supplies the program via -c, leaving stdin for confirmations.
    shell = (
        b"#!/usr/bin/env bash\nset -eu\n"
        b"exec python3 -B -c \"$(cat <<'PIMAT_INSTALL'\n"
        b"import sys\n__file__ = sys.argv.pop(1)\n" + setup + b'\nPIMAT_INSTALL\n)" "$0" "$@"\n'
    )
    base = f"PiMatTimer-{version}"
    assets = {base + "-setup.sh": shell, base + "-setup.zip": buf.getvalue()}
    hashes = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {key}\n" for key, data in sorted(assets.items())
    )
    return {**assets, base + ".sha256": hashes.encode()}


def package(version):
    if git(BASE, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Commit or set aside local changes before packaging.")
    commit = revision(git(BASE, "rev-parse", "HEAD"))
    source = {
        name: subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=BASE) for name in FILES
    }
    assets = build(version, commit, source)
    out = BASE / "previews"
    out.mkdir(exist_ok=True)
    print("Building", version, "from", commit)
    for name, blob in assets.items():
        replace_bytes(out / name, blob)
        print(out / name)
    return 0
