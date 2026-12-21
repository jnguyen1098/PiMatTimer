#!/usr/bin/env bash
# Launch the same interactive installer as the versioned download.
set -eu
here=$(cd -- "$(dirname -- "$0")" && pwd)
exec python3 -B "$here/install.py" "$@"
