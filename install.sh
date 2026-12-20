#!/usr/bin/env bash
# Install on Raspberry Pi OS Desktop as the regular desktop user.
set -euo pipefail

repo=https://github.com/jnguyen1098/PiMatTimer.git
here=$(cd -- "$(dirname -- "$0")" && pwd)
app="$HOME/PiMatTimer"
autostart="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/timer.desktop"
if [[ -f "$here/timer.py" && -f "$here/.gitmodules" ]]; then
    app=$here
elif [[ -e "$app" ]]; then
    echo "Existing checkout found. Run bash install.sh from inside the updated checkout."
    exit 1
fi

echo "Install PiMatTimer at $app and configure desktop autostart?"
echo "Existing display drivers, boot configuration and solve files will be left alone."
read -r -p "Continue? [y/N] " answer
[[ $answer == [yY]* ]] || exit 0

sudo apt-get update
sudo apt-get install -y git nodejs python3-venv python3-tk python3-gpiozero \
    python3-pil.imagetk python3-flask scrot x11-xserver-utils
if [[ ! -e "$app" ]]; then
    git clone "$repo" "$app"
fi
cd -- "$app"
git submodule sync --recursive
git submodule update --init --recursive

env_dir="${XDG_DATA_HOME:-$HOME/.local/share}/PiMatTimer/venv"
python3 -m venv --system-site-packages "$env_dir"
python="$env_dir/bin/python"
"$python" -m pip install -r requirements.txt
"$python" -B manage.py check live

mkdir -p -- "$(dirname -- "$autostart")"
if [[ -e "$autostart" ]]; then
    read -r -p "Replace the existing $autostart entry? [y/N] " answer
    [[ $answer == [yY]* ]] || exit 0
fi
cat > "$autostart" <<EOF
[Desktop Entry]
Type=Application
Name=PiMatTimer
Exec="$python" -B "$app/timer.py"
Path=$app
EOF
echo "Ready. Log out and back in to start PiMatTimer."
