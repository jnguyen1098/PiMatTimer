# PiMatTimer

A two-pad speedcubing timer for the Raspberry Pi, based on [Michael's original PiMatTimer](https://github.com/mrusse/PiMatTimer). This fork keeps the original 480×320 Tk screens, controls, artwork, solve format and LAN export page.

[Prerelease downloads](https://github.com/jnguyen1098/PiMatTimer/releases) · [Original demonstration](https://www.youtube.com/watch?v=ox_MspGBqCA) · [What's changed](CHANGELOG.md)

## Install

**Original Pi 3B+ still running Raspbian 10?** The [side-by-side installer](docs/development.md#keep-an-original-32-bit-mat) builds a private Python runtime on a spare Pi and adds a second desktop shortcut. It leaves the old launcher and operating system in place. Each timer keeps its own history after the first copy.

Choose the download for your device. Both installers need an internet connection, Python 3.11 or newer and a regular user account. They fetch the exact revision of this prerelease. The wired installation still needs a test on an assembled mat.

| Use | Download and run |
| --- | --- |
| Wired mat with a working Raspberry Pi OS desktop and touch display | Download the setup `.sh` and run `bash PiMatTimer-v1.1.0-setup.sh wired` on the Pi. |
| Development Pi with Raspberry Pi OS Lite and SSH | Use the same download and run `bash PiMatTimer-v1.1.0-setup.sh headless`. No screen needed. |
| Keyboard practice on a computer | Install Git, Node.js and Python with Tk and venv. Extract the setup ZIP. Run `py install.py desktop` on Windows or `python3 install.py desktop` on Linux. |

On a Pi, setup lists the plan and asks before installing missing packages. Only wired setup configures desktop autostart. It leaves the display driver, boot settings, shell profile and global Git settings alone. If you already have a clone, `python3 manage.py install wired` installs from the fork's current main branch. See [development](docs/development.md) for the other modes, SSH and the live preview.

**Upgrading an older mat?** Close the old timer first. Setup looks for existing solves next to the installer and in `~/PiMatTimer`. Check the source path it shows. To select it yourself, run `bash PiMatTimer-v1.1.0-setup.sh wired from "/path/to/old/PiMatTimer"`. Setup verifies a backup before importing the raw solves, settings and remaining scramble files. Keep the old folder. Setup asks separately before replacing a custom launcher and saves the original.

## Use the timer

On the Pi desktop, run `run-timer` or log back in after wired setup. If the command is missing from your path, use `~/.local/bin/run-timer`. On Windows, open `%LOCALAPPDATA%\PiMatTimer\bin` and run `run-timer.cmd`.

Hold both pads until the digits turn green. Release both to start, press both to stop and release to reset. On a keyboard, use **F** and **J**. Escape cancels an attempt. The gear opens settings, the list opens solves and the trophy opens personal bests. The puzzle menu supports 2×2 through 7×7. Inspection counts from 15 through 0. Press and release both pads during inspection to start early.

Only the wired timer starts the LAN service. Its gear menu shows the address. Anyone who can reach port 8080 can request solve files and an X11 screenshot.

## Maintain or recover

Linux launchers live in `~/.local/bin`. On Windows run `.\pimattimer.cmd` from the app's `bin` directory in place of `pimattimer`. With multiple profiles, name one explicitly, such as `pimattimer desktop start`. Close the timer before changing its software or data.

| Command | Effect |
| --- | --- |
| `pimattimer doctor` | Check the selected interpreter, launchers, dependencies and last startup error. |
| `pimattimer status` | Locate the selected code and data. |
| `pimattimer backup` | Write a verified ZIP. Copy it off the SD card to protect against card failure. |
| `pimattimer restore "path/to/backup.zip"` | Verify the ZIP, back up the current data, then select the restored copy. |
| `pimattimer update` | Fetch this fork's main branch, verify it and try a disposable solve. |
| `pimattimer rollback` | Retest and select the previous local release offline. Your solves stay current. |

Wired and keyboard data live separately under `~/.local/share/PiMatTimer` or `%LOCALAPPDATA%\PiMatTimer`. Headless tests use disposable histories. Backups include malformed records, repair copies and scramble positions. [Troubleshooting](docs/troubleshooting.md) explains white screens, power flags and launch failures.

## Build and develop

The [original enclosure](https://www.printables.com/model/240596-pimat-rubiks-cube-timer) fits the Pi 3B+. The Pi 4 enclosure is in development. The pads use GPIO19 and GPIO26, physical pins 35 and 37.

For an already configured 480×320 Pi 4 SPI panel, see [live preview, recording and benchmark](docs/development.md#time-a-live-pi-4-lcd). These development commands use disposable solves. [Wired panel output](docs/development.md#opt-in-on-a-wired-pi-4) is opt-in from v1.1.0. The regular launcher and desktop autostart keep their existing display path.

[Assembly](docs/assembly.md) · [Wiring](hardware/wiring/) · [Original files and licence](hardware/original/) · [Pi 4 CAD](hardware/cad/) · [Fit trials](hardware/prints/) · [Developer guide](docs/development.md) · [Agent guide](AGENTS.md)
