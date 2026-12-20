# PiMatTimer

A two-pad Raspberry Pi timer for speedcubing, built on [Michael's original PiMatTimer](https://github.com/mrusse/PiMatTimer). The wired mat and development tools use the same 480×320 Tk interface. This fork keeps the original screens, controls, artwork and solve format.

[Original demonstration](https://www.youtube.com/watch?v=ox_MspGBqCA) · [Original enclosure](https://www.printables.com/model/240596-pimat-rubiks-cube-timer)

Hold both pads until the digits turn green. Release both to start, press both to stop and release to reset. The gear opens settings, the list opens solves and the trophy opens personal bests. The puzzle menu supports 2×2 through 7×7. Inspection counts from 15 through 0. Press and release both pads during inspection to start early.

The wired mat uses GPIO19 and GPIO26 (physical pins 35 and 37). Its gear menu shows the address for the original LAN export page on port 8080. Anyone with network access to that port can request solve files and an X11 screenshot. Only the wired timer starts this service.

## Hardware and assembly

The original shell was designed for the **Pi 3B+**. The Pi 4 enclosure is under development.

| Looking for | Reference |
| --- | --- |
| Original source and licence | [Fusion and STL inventory](hardware/original/) |
| Parts and pad connections | [Assembly guide](docs/assembly.md) · [Wiring diagram](hardware/wiring/) |
| Pi 4 changes | [CAD and clearance checks](hardware/cad/) · [Fit trial and print files](hardware/prints/) |
| Power, white screen, launch errors or lag | [Troubleshooting](docs/troubleshooting.md) |

## Set up a wired timer on Raspberry Pi OS Desktop

Start with a working desktop and touch display. Choose the driver for the exact panel and OS. The installer leaves the display driver, boot configuration, global Git settings and shell profile alone.

Run these commands in a Raspberry Pi terminal as the desktop user with Git installed.

```text
git clone https://github.com/jnguyen1098/PiMatTimer.git
cd PiMatTimer
bash install.sh
```

The installer uses the current checkout, initializes the HTTPS scrambler submodule, installs OS packages and creates a Python environment under the user's local data directory. It runs regression and live scramble tests before configuring desktop autostart. It asks before replacing an existing timer entry. Log out and back in to start the timer. The username can be anything.

To launch manually from the Pi's desktop, run this in the checkout.

```text
"${XDG_DATA_HOME:-$HOME/.local/share}/PiMatTimer/venv/bin/python" timer.py
```

## Upgrade an existing timer

Exit the old app first. Back up the old checkout, especially `solves/`, `resources/settings.txt` and the scramble text files. Older versions changed files tracked by Git during normal use. Keep that checkout intact as a rollback and install this fork into a separate checkout. Copy the solve files and settings into their matching locations before launch. Select the new desktop entry when prompted. A fresh clone starts at the beginning of the bundled scramble reserves. To continue an existing reserve, copy the old scramble text files along with their settings.

## Work on the timer

Start with [the agent guide](AGENTS.md), [the architecture](docs/architecture.md), [the decisions](docs/decisions.md) and [the test setup](docs/ci.md). Use Python 3.13 and the [pinned development tools](requirements-dev.txt) for full verification. On Windows, use `py`. On Linux, substitute `python3`.

| Command | Result |
| --- | --- |
| `py manage.py doctor` | Check the current environment, historical reference and scrambler. Add `pi` for the spare board and deployment drift. |
| `py manage.py prepare` | Install the matching headless Chromium browser for this user. |
| `py manage.py check` | Run quick tests with disposable data. |
| `py manage.py verify changes` | Test the same unpublished files on the computer and spare Pi. Read `previews/verification.json` and open `previews/index.html`. |
| `python3 manage.py ci` | Run every check on a Linux machine with a virtual display and Chromium. No Pi required. |
| `py manage.py latency` | Collect 30 real-clock samples per transition. Compare earlier rows in `previews/performance.jsonl` for the same [board profile](hardware/profiles.json). |

## Preview the mini screen before deployment

Use the headless Pi setup below for a live view of the actual Tk window without an attached LCD. Both commands run from the development checkout. These examples use `py` on Windows and `python3` on Linux.

| Command | What to look for |
| --- | --- |
| `py manage.py screen` | Open [the live mini screen](http://127.0.0.1:18766/) while the command runs. Tap the image to operate Tk, use F and J or both virtual pads, and check the readout as you stop and reset. |
| `py manage.py preview` | Open `previews/index.html` on the computer. This runs a repeatable walkthrough and returns a nonzero exit code if any frame fails. A successful rerun preserves the preceding `previews/last-failure.html`. |

The live page shows the unscaled 480×320 framebuffer when space permits. Narrow screens scale it down and map taps back to the original coordinates. **Save PNG** downloads the latest source frame. **Record clip** records just the display in a compatible browser such as Chromium. Stop recording and use **Download clip** to keep the WebM. **Reset demo** discards the temporary history. **End preview**, the simulated Exit button or Ctrl+C closes the preview.

To reproduce a bug, run `py manage.py record` before resetting or ending the live preview. Run `py manage.py replay recording` to replay its inputs and scrambles. The built-in `py manage.py replay inspection` and `py manage.py replay minute` scenarios also check expected readouts. Open `previews/replay.html` and inspect `previews/events.jsonl` for the sequence of changes. See [scenario examples](docs/architecture.md#reproduce-an-interaction).

Each invocation sends an explicit list of source files, original GIF artwork and reserve scrambles from your working copy, including local edits, over SSH. The Pi runs that snapshot on a temporary Xvfb display with the active release's Python environment, Pillow with XCB support and gpiozero mock pins. The short identifier is a fingerprint of the uploaded files. Restart the preview to pick up edits. The real solve directory, physical pins, export service, screen sleep and shutdown controls are isolated. No service is installed.

The walkthrough drives both pads, inspection, a minute rollover, twelve results, the menu buttons and all six puzzle sizes. It uses a controlled clock and the same mock GPIO callbacks as live mode. It checks the timer readout, original controls and saved results, and keeps the actual lossless frames in the ignored `previews/` directory. The same walkthrough runs in the Pi release tests without writing a report. Review the images for readability and unexpected visual changes. These tests measure application output. LCD scanout, touch calibration, physical size and SPI latency still need a real panel.

## Set up a Pi without a screen

Use a regular account on Raspberry Pi OS Lite with working SSH key authentication. Verify the Pi's host key when setting up SSH. The connection command uses OpenSSH with strict host checking and no interactive password prompt. The tested Pi had `git`, `nodejs`, `python3-venv`, `python3-tk`, `python3-gpiozero`, `python3-pil.imagetk`, `python3-flask`, `xvfb` and `xauth` installed.

For a new installation, run on the Pi from the home directory. Keep this full checkout at `~/PiMatTimer` for the management commands and historical benchmark. If it already exists, check its status and use the current fork's `main`.

```text
git clone https://github.com/jnguyen1098/PiMatTimer.git
cd PiMatTimer
python3 manage.py deploy
```

The computer defaults to the local account name on `pimat4.local`. Supply a destination when the account differs, for example `py manage.py screen user@board.local`. If name resolution is unreliable, add the Pi's IPv4 address after the name. The connection still verifies the named host key. The live preview forwards port 18766 between loopback addresses over SSH. No control socket is opened on the LAN.

| From the computer | Effect on the Pi |
| --- | --- |
| `py manage.py pi status` | Show active and previous revisions and the wired timer's solve directory |
| `py manage.py pi diagnostics` | Read the board, temperature, clock, memory, CPU counters and firmware flags |
| `py manage.py pi verify` | Rerun the active release's isolated Tk, pixel comparisons, GPIO simulation and live scramble tests |
| `py manage.py pi benchmark` | Compare the active release to the original code in a full checkout |
| `py manage.py pi deploy` | Fetch the fork's `main`, prepare a separate release and activate it after checks pass |
| `py manage.py pi rollback` | Retest the previous local release and swap it back in, without a fetch |

Append the same optional SSH destination and address to these commands. Omit `pi` to run directly on the device. Each release has its own shallow Git checkout and Python environment. After verification the release manager selects the candidate and runs a disposable solve. If this smoke test fails it restores the previous selection. The management checkout itself stays on its existing revision. Update that checkout separately with a clean fast-forward when management commands change. The Pi checks out the fork's committed code, so publish local changes first.

## Data and compatibility

The wired timer uses `solves/solvesNxNxN.txt` and `resources/settings.txt` in the checkout. Settings retain the original first two lines, followed by offsets into the read-only scramble reserves. Unreadable records remain in the raw file and are excluded from statistics. New solves are flushed to storage. Averages drop one fastest and one slowest result, including ties. Pad timestamps use a monotonic clock, so a delayed redraw cannot shorten a saved time.

For desktop development, install Python 3.11 or newer with Tk and the packages in [requirements.txt](requirements.txt) in a virtual environment. Run `py manage.py keyboard` to open the same timer in a window with F and J as the pads. Escape cancels a test attempt. The desktop test window leaves GPIO, networking and power controls inactive. It keeps separate data under `~/.local/share/PiMatTimer/solves/` or `%LOCALAPPDATA%\PiMatTimer\solves` on Windows. The live Pi preview always uses a disposable history.

## Development and performance

Use `py manage.py check` for the headless regression suite. Add any of the following words to the command.

| Optional check | Requires | Covers |
| --- | --- | --- |
| `browser` | Python Playwright with Chromium | Live preview keyboard controls, taps, recording and lossless captures |
| `display` | Full Git history, Xvfb, xauth, Tk, Pillow with XCB and gpiozero | Original screen pixels, keyboard handling, simulated pads and menus |
| `live` | Node.js and the initialized Git submodule | All six puzzle generators |

Run `py manage.py check browser live` on Windows or `python3 manage.py check display live` on the Pi. Unselected integrations are reported as skipped. The display suite and preview compare 23 frames with the timer at `97e30a9`, the original fork after the installer merge. Both versions run on the same X server. They preserve the original layout, including clipping that can occur with long scrambles. A difference in any pixel of a reference frame fails the comparison. Tests use disposable histories.

`timing.py` handles pad edges and `practice.py` owns solve state and persistence. One background Node process reuses the active puzzle's solver tables. Cold starts and generator errors fall back to bundled moves. The 3×3 net is drawn once in memory.

On the headless Pi 4, preparing a 3×3 picture went from about one second to about 1.4 ms. Physical LCD refresh and touch lag still need a panel test. See the [Pi 4 measurements and test procedure](docs/findings/2026-12-20-pi4-baseline.md).

<details>
<summary>Original build screenshots</summary>

![Main 3x3 screen](https://i.imgur.com/6rO6vGL.png)

![3x3 solves screen](https://i.imgur.com/FS5S4Jt.png)

![Settings menu](https://i.imgur.com/ZZB3fiO.png)

![Webserver](https://i.imgur.com/E1XCaKx.png)

![5x5 session](https://i.imgur.com/xjU86jv.png)

![5x5 solves](https://i.imgur.com/nuAKNQR.png)

</details>
