# Developing PiMatTimer

Start with [the agent guide](../AGENTS.md), [the architecture](architecture.md), [the decisions](decisions.md) and [the test setup](ci.md). Use Python 3.13 and the [pinned development tools](../requirements-dev.txt) for full verification. On Windows, use `py`. On Linux, substitute `python3`.

| Command | Result |
| --- | --- |
| `py manage.py doctor` | Check the current environment, historical reference and scrambler. Add `pi` for the spare board and deployment drift. |
| `py manage.py prepare` | Install the matching headless Chromium browser for this user. |
| `py manage.py check` | Run quick tests with disposable data. |
| `py manage.py verify changes` | Test the same unpublished files on the computer and spare Pi. Read `previews/verification.json` and open `previews/index.html`. |
| `python3 manage.py ci` | Run every check on a Linux machine with a virtual display and Chromium. No Pi required. |
| `py manage.py fit` | Open `previews/fit.html` after generation to compare the [two board layouts](../hardware/cad/), card and port clearances, bezel corners and cable gaps offline. No printer or Pi required. |
| `py manage.py latency` | Collect 30 real-clock samples per transition. Compare earlier rows in `previews/performance.jsonl` for the same [board profile](../hardware/profiles.json). |

## Preview the mini screen before deployment

Use the headless Pi setup below for a live view of the actual Tk window without an attached LCD. Both commands run from the development checkout. These examples use `py` on Windows and `python3` on Linux.

| Command | What to look for |
| --- | --- |
| `py manage.py screen` | Open [the live mini screen](http://127.0.0.1:18766/) while the command runs. Tap the image to operate Tk, use F and J or both virtual pads, and check the readout as you stop and reset. |
| `py manage.py preview` | Open `previews/index.html` on the computer. This runs a repeatable walkthrough and returns a nonzero exit code if any frame fails. A successful rerun preserves the preceding `previews/last-failure.html`. |

The live page shows the unscaled 480×320 framebuffer when space permits. Narrow screens scale it down and map taps back to the original coordinates. **Save PNG** downloads the latest source frame. **Record clip** records just the display in a compatible browser such as Chromium. Stop recording and use **Download clip** to keep the WebM. **Reset demo** discards the temporary history. **End preview**, the simulated Exit button or Ctrl+C closes the preview.

To reproduce a bug, run `py manage.py record` before resetting or ending the live preview. Run `py manage.py replay recording` to replay its inputs and scrambles. The built-in `py manage.py replay inspection` and `py manage.py replay minute` scenarios also check expected readouts. Open `previews/replay.html` and inspect `previews/events.jsonl` for the sequence of changes. See [scenario examples](architecture.md#reproduce-an-interaction).

Each invocation builds an explicit bundle of source, original GIF artwork and reserve scrambles from your working copy, including local edits. To save Wi-Fi bandwidth, the Pi can fill in large reserve files from its management checkout. It verifies the full bundle before launching. A reserve mismatch requests one complete upload. The Pi runs that snapshot on a temporary Xvfb display with the active release's Python environment, Pillow with XCB support and gpiozero mock pins. The short identifier is a fingerprint of the complete bundle. Restart the preview to pick up edits. The real solve directory, physical pins, export service, screen sleep and shutdown controls are isolated. No service is installed.

The walkthrough drives both pads, inspection, a minute rollover, twelve results, the menu buttons and all six puzzle sizes. It uses a controlled clock and the same mock GPIO callbacks as live mode. It checks the timer readout, original controls and saved results, and keeps the actual lossless frames in the ignored `previews/` directory. The same walkthrough runs in the Pi release tests without writing a report. Review the images for readability and unexpected visual changes. These tests measure application output. LCD scanout, touch calibration, physical size and SPI latency still need a real panel.

## Check a display path

Run `py manage.py panel pi` from the development checkout. It sends the current read-only diagnostics source to the development Pi's Python over the same pinned SSH connection used by the test harness. It does not install the checkout, start a desktop, open a framebuffer or change a driver. On the board itself use `python3 manage.py panel`. The ordinary `pi diagnostics` command still uses the board's existing checkout.

Read the result in this order.

1. Check the board, OS and kernel. Look at `power.now` and `power.since_boot` separately. An unreadable sensor is unknown. Repeat before and after a run. Stop a comparison with active power or thermal warnings.
2. Compare `declared_overlays` with the SPI bindings and framebuffer names. The report extracts declarations from one top-level boot file. It does not evaluate conditions, follow includes or claim those entries loaded. `max_hz` is a device-tree ceiling. Even a live driver binding cannot prove which glass is connected. A touch device may have a very different clock.
3. Compare framebuffer storage size and depth, DRM connector states and visible `fbcp` process names. Virtual size may include buffering. A copy process can exist without delivering frames. An empty list means the probe saw nothing matching in that view.
4. On recognized SPI display devices, `ideal_480x320_rgb565_ms` divides 2,457,600 bits by the configured clock limit. This assumes a single-bit data line, continuous payload and a full frame. Commands, 9-bit framing, copies, scheduling and panel scanout cost extra. A partial update may need far fewer bits. No value here measures input-to-light latency.

For a comparison use the [physical response protocol](../hardware/prints/#visible-response) and the [earlier Pi 3 observations](findings/2026-12-21-pi3-baseline.md). The [Linux SPI binding](https://www.kernel.org/doc/Documentation/devicetree/bindings/spi/spi-peripheral-props.yaml) and [Pi boot configuration](https://www.raspberrypi.com/documentation/computers/config_txt.html) describe the two sources of configuration data.

### Time a live Pi 4 LCD

Use a spare Pi 4B with the headless test environment and an **already configured** 480×320 RGB565 `fb_ili9486` on SPI0 CE0. Stop any other framebuffer copier. Check power with `py manage.py panel pi`. A matching board label or XPT2046 touch chip alone cannot identify the LCD driver.

Run `py manage.py panel benchmark` from the development computer. This command temporarily takes over the LCD. It sends the working copy to an isolated X server, exercises real Tk and mock pad callbacks, saves disposable solves and restores the previous framebuffer on normal exit or a handled error. Keep the Pi powered. A hard crash or loss of power can interrupt restoration. The command never installs a driver, changes boot settings or starts the wired profile.

Each pass times six four-second solves with the methods in forward and reverse order. **Full** copies all rows when a frame changes. **Bands** copies one span from the first changed row through the last. **Center** also splits widely separated regions and flushes the center first. Compare runs at similar observed core frequencies.

Read the timestamped `previews/panel-*.json` on the computer. `fps` counts changed running readouts flushed within the solve. `stop_ms` ends at the first flush containing the red digits. `stop_complete_ms` includes the remaining regions of that captured frame. `tk_state_ms` is a software observation. The SPI counters include competing console traffic. None of these measures light output, contact bounce or touch calibration. Use a camera for physical response.

For display latency, `edges_ms` measures the moment just before driving the second mock pin in each pair. For solve accuracy, use `received_pads_ns`. Each entry is the pad index, pressed state and timestamp consumed by Tk in nanoseconds relative to the trial start. `solve_interval_ns` runs from the second release to the second stop press. The benchmark checks the input order, rounds this interval to hundredths, checks the timer and Tk label, and reopens the disposable solve file to verify the saved result. A few microseconds between issuing and receiving the signal can affect rounding at a half-hundredth boundary.

To try the change interactively with the pad wires disconnected, run `py manage.py panel live` and open the [existing local preview](http://127.0.0.1:18766/). The browser controls the same disposable Tk session that feeds the LCD. Use F and J or tap the virtual pads. **Reset demo** replaces the disposable session. **End preview** closes it and restores the prior framebuffer. Leave the LCD connected throughout. The Pi's physical pad and touch inputs stay outside this test. Browser timing includes the SSH link and differs from the timed comparison.

To watch later, run `py manage.py panel record`. This also temporarily uses the physical panel. It records two separate five-second solves with full redraws and center-first updates. Open the reported `previews/panel-record-*.html` in a recent browser. **Whole solve** plays at real speed. **Slow stop** aligns the second press and replays the transition at one eighth speed. The page works offline, even after the Pi is off. The companion JSON contains the readings, timings, candidate identity, expected and observed hashes, and the extent of any differences.

The worker checks for changes from the framebuffer console, even on a still screen. It can restore the affected rows once per pass. Another writer can change pixels again between checks. No console settings are changed. The timing report counts each correction as a transfer and excludes it from the number of running readouts.

The replay includes transient changes such as a blinking cursor. Its extra reads affect timing. Use `panel benchmark` for comparisons. The existing `record` command captures input events for deterministic replay and **Record clip** saves the browser canvas. Only `panel record` saves each LCD readback.

### Opt in on a wired Pi 4

A wired checkout with this code can run `python3 timer.py panel`. With the matching installed launcher, use `pimattimer wired panel`. Close the ordinary timer first. This is a **real** wired session with the usual solve data and LAN export. Use a dedicated 480×320 X11 display with working touch and a separate SPI framebuffer. Pillow must support X11 capture. The copier mirrors the entire display, so a shared desktop or X server drawing directly to that same framebuffer is unsuitable.

Exit the timer to stop copying. The next regular `run-timer` uses the existing display path. No install, autostart or ordinary test enables the copier.

During a normal exit or a termination request to the panel process, Tk leaves the display loop, the copier finishes its current transfer, the timer closes the pads and drains saves, and the prior framebuffer is restored. An unresponsive driver, hard kill or power cut can prevent this. After rollback to v1.0.0, the new launcher explains that this version lacks panel support. Ordinary startup and offline rollback still work.

## Set up a Pi without a screen

On Raspberry Pi OS Lite, set up a regular user and working SSH key authentication. Verify the host key. Follow the [headless setup instructions](../README.md#install). The installer keeps the full management checkout in `~/PiMatTimer`, including the historical reference and pinned solver. On a current, clean clone at that location, run `python3 manage.py install headless`. An unrelated checkout or local edits stop the upgrade.

The computer defaults to the local account name on `pimat4.local`. Supply a destination when the account differs, for example `py manage.py screen user@board.local`. If name resolution is unreliable, add the Pi's IPv4 address after the name. The connection still verifies the named host key. The live preview forwards port 18766 between loopback addresses over SSH. No control socket is opened on the LAN.

| From the computer | Effect on the Pi |
| --- | --- |
| `py manage.py pi status` | Show active and previous development releases and their location |
| `py manage.py pi diagnostics` | Read the board, temperature, clock, memory, CPU counters and firmware flags |
| `py manage.py pi verify` | Rerun the active release's isolated Tk, pixel comparisons, GPIO simulation and live scramble tests |
| `py manage.py pi benchmark` | Compare the active release to the original code in a full checkout |
| `py manage.py pi deploy` | Fetch the fork's `main`, prepare a separate release and activate it after checks pass |
| `py manage.py pi rollback` | Retest the previous local release and swap it back in, without a fetch |

Append the same optional SSH destination and address to these commands. Omit `pi` to run directly on the device. Each release has its own shallow Git checkout and Python environment. After verification the release manager selects the candidate and runs a disposable solve. If this smoke test fails it restores the previous selection. The low-level deploy command leaves the management checkout at its existing revision. Use `pimattimer headless update` on the Pi to fast-forward that checkout and test the new release together. The Pi checks out the fork's committed code, so publish local changes first.

### Review older development builds

Use `pimattimer headless releases` on the development Pi to inspect inactive builds. With the same selection, `pimattimer headless archive` moves eligible directories from `releases/` to `backups/releases/` inside the PiMatTimer data directory. This is a reversible move on the same filesystem. It saves no disk space. Leave the archived interpreter with its application. Its entry points use the original absolute path.

Both commands take the existing writer lock and require a complete, unchanged active and rollback pair. They leave unknown entries, modified checkouts and existing archives alone. To return a parked build, close the development tools and move the original revision directory back to the vacant location under `releases/`. Never overwrite another build or edit `active.txt`. Ordinary updates and tests do not archive anything. Wired and desktop installs have no archive command.

## Keep an original 32-bit mat

For an assembled Pi 3B+ with the working Raspbian 10 desktop, use this one-time installation from a clean checkout of this fork. The old desktop needs Python 3.7, `vcgencmd`, working GPIO permissions and the existing X11 display. Close the original timer, make an off-device backup and use steady power.

1. On a spare Debian Pi that can run 32-bit ARM programs, use a regular account with Python 3.11 or newer, APT, the Debian archive keyring, Xvfb, xauth and an executable RAM filesystem at `/dev/shm`. Run `python3 manage.py package armhf`. The builder downloads Debian Bookworm armhf packages using an isolated APT database and extracts them without installing system packages. It rehearses installation and two launches with synthetic data and mock pins. See the [earlier physical trial](findings/2026-12-21-armhf-rehearsal.md).
2. Transfer `previews/PiMatTimer-armhf.zip` to the original Pi over SSH. Compare the result of `sha256sum PiMatTimer-armhf.zip` to the digest printed on the build machine. Run `python3 PiMatTimer-armhf.zip install` from the directory containing the verified file as the owner of `~/PiMatTimer`. The original mat needs no package downloads. Repeated power warnings stop the installation.
3. Open **PiMatTimer Modern** on the desktop. The normal timer uses the same pads, display, settings and LAN page. Screenshot downloads use Pillow's X11 capture in memory. This launcher draws from the mat's six existing scramble reserves to keep processor load down. It starts no Node process. Exit one timer before opening the other. The original `run-timer` is still the fallback.

The installer copies every solve file, including repair copies, the settings and all six scramble files into a new wired profile. Keep the complete original folders in place for the import. It verifies a ZIP backup under `~/.local/share/PiMatTimer/backups/`. Subsequent solves and settings are **independent**. Switching launchers changes which history you see. There is no automatic merge.

The desktop entry runs `~/.local/share/PiMatTimer/bin/run-timer-modern`. Under the same application directory, `wired/releases/<commit>/` contains the program, runtime and file manifest. `wired/current-data.txt` selects a directory under `wired/data/`. If startup fails, check `wired/last-error.log`. This separate installer leaves autostart and system Python alone. It refuses to replace an existing wired profile or launcher. The standard installer’s update and rollback commands do not manage this copy.

## Data and compatibility

The wired timer uses `solves/solvesNxNxN.txt` and `resources/settings.txt` under the selected wired data directory. The LAN service reads that same history. See [storage](architecture.md#keep-storage-separate). Settings retain the original first two lines, followed by offsets into the read-only scramble reserves. Unreadable records remain in the raw file and are excluded from statistics. New solves are flushed to storage. Averages drop one fastest and one slowest result, including ties. Pad timestamps use a monotonic clock, so a delayed redraw cannot shorten a saved time.

For desktop development, install Python 3.11 or newer with Tk and the packages in [requirements.txt](../requirements.txt) in a virtual environment. Run `py manage.py keyboard` to open the same timer in a window with F and J as the pads. Escape cancels a test attempt. The desktop test window leaves GPIO, networking and power controls inactive. It keeps separate data under `~/.local/share/PiMatTimer/desktop/` or `%LOCALAPPDATA%\PiMatTimer\desktop` on Windows. The live Pi preview always uses a disposable history.

## Development and performance

Use `py manage.py check` for the headless regression suite. Add any of the following words to the command.

| Optional check | Requires | Covers |
| --- | --- | --- |
| `browser` | Python Playwright with Chromium | Live preview keyboard controls, taps, recording and lossless captures |
| `display` | Full Git history, Xvfb, xauth, Tk, Pillow with XCB and gpiozero | Original screen pixels, keyboard handling, simulated pads and menus |
| `live` | Node.js and the initialized Git submodule | All six puzzle generators |

Run `py manage.py check browser live` on Windows or `python3 manage.py check display live` on the Pi. Unselected integrations are reported as skipped. The display suite and preview compare 23 frames with the timer at `97e30a9`, the original fork after the installer merge. Both versions run on the same X server. They preserve the original layout, including clipping that can occur with long scrambles. A difference in any pixel of a reference frame fails the comparison. Tests use disposable histories.

`timing.py` handles pad edges and `practice.py` owns solve state and persistence. One background Node process reuses the active puzzle's solver tables. Cold starts and generator errors fall back to bundled moves. The 3×3 net is drawn once in memory.

On the headless Pi 4, preparing a 3×3 picture went from about one second to about 1.4 ms. The attached panel test measures through the SPI driver flush. Optical response and physical touch lag still need a separate check. See the [Pi 4 measurements and test procedure](findings/2026-12-20-pi4-baseline.md).

## Prepare a download

Run `py manage.py verify changes` and review the report. Add a matching release heading to [the changelog](../CHANGELOG.md) before committing. From the clean commit, run `py manage.py package v1.1.0` with the intended version. This writes a standalone Bash installer, a ZIP containing the Python installer and documentation, and a SHA-256 file into ignored `previews/`. Both installers pin the same Git commit and fetch dependencies online.

Check the hashes and the commit embedded in both installers. Exercise installation in a disposable home, including a rerun and a failed upgrade. Publish the verified downloads against that exact commit. Keep the release marked as a prerelease until a physical mat has passed launch, pad, display and export checks.

<details>
<summary>Original build screenshots</summary>

![Main 3x3 screen](https://i.imgur.com/6rO6vGL.png)

![3x3 solves screen](https://i.imgur.com/FS5S4Jt.png)

![Settings menu](https://i.imgur.com/ZZB3fiO.png)

![Webserver](https://i.imgur.com/E1XCaKx.png)

![5x5 session](https://i.imgur.com/xjU86jv.png)

![5x5 solves](https://i.imgur.com/nuAKNQR.png)

</details>
