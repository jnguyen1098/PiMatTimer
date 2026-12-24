# How PiMatTimer works

The timer is a Tk application with two physical pads. The live browser preview streams a copy of that Tk window. The LAN service on the wired timer is a separate application.

## Follow a solve

| Step | Code to read | Observable contract |
| --- | --- | --- |
| Pad contact | `timing.py` · `PadEvents` | A GPIO callback timestamps the edge before the GUI drains it. Keyboard events use the same queue. |
| State transition | `timing.py` · `PadTimer` | Both hands arm, releasing both starts timing, both down stops, releasing both resets. Inspection displays 15 through 0 and supports an early start. |
| Result | `practice.py` · `Practice` and `History` | Save the scramble just solved. Duration is rounded once to hundredths from the event times. History retains raw lines and handles ties by row. |
| Background save | `practice.py` · `Practice._queue_save` and `_save` | Queue the captured result, moves and next settings in order. Tk can draw, release the pads and time another solve during a storage wait. |
| Next puzzle | `scrambles.py`, `imagegen.py` | One Node worker prefetches moves using the pinned submodule. Read-only reserves work offline. Render the 3×3 diagram in memory. |
| Display | `timer.py` · `Stopwatch` | Tk owns widgets and drawing. Test screen size, button targets, readouts and colors through the app. |
| Statistics and export | `results.py`, `webserver/server.py` | Compute with integer times. Export the original text records over the wired timer's LAN page. |

### What the red result means

The digits show the time captured at the pads. A single writer appends the solve, flushes it and calls `fsync`. Only then can it replace changed settings. The Node scrambler has its own worker. The storage worker never touches Tk or reads live timer state.

Tk polls for completion on its usual input tick. While the writer owns the history, averages keep their last confirmed values. A tap on a menu waits its turn so a delete, puzzle change or shutdown cannot race the append. Exit drains queued saves. A failed sync produces a warning and no automatic retry because the file may already contain the new line. A settings error leaves a confirmed solve intact. A sudden loss of power can still interrupt an unfinished write.

### Optional Pi 4 display output

Tk stays the only renderer. In explicit panel mode, timer changes schedule a notification after Tk repaints. A single worker captures the newest X11 frame, converts the changed rows to little-endian RGB565 and flushes the mapped framebuffer. An event coalesces any number of pending redraws. The clock and GPIO callbacks never wait for a transfer. A slow refresh can skip intermediate readouts while the recorded solve remains tied to pad timestamps.

`framebuffer.py` compares against the last completed frame. It sends the whole first frame. During a solve, edits usually occupy one narrow strip. At arm and stop, gaps between the scramble, digits and controls let the worker send the middle before the top and bottom. An incomplete write invalidates the prior comparison. The worker surfaces errors to the main thread. The ordinary timer never opens a framebuffer.

Each pass checks the actual RGB565 memory against the last intended bytes. A console cursor can write pixels even when Tk is idle. If needed, the worker makes one extra copy from the first through the last affected row. There is no retry loop. A later poll can repair another overwrite. The benchmark marks these writes with `repair` and excludes them from the running update count. The recorder includes them. The comparison is unmasked, and the normal timer still uses its original display path.

`panel_lab.py` runs this same worker around the isolated mat, using the system monotonic clock and a temporary history. `verification.py` only dispatches that physical experiment explicitly. The regular tests use in-memory destinations and compare every reference image both before and after encoding.

The regular timer loads neither the panel copier nor the measurement tools. The panel process handles SIGTERM by setting a flag. A Tk callback checks the flag and worker health every 250 ms. On exit, the worker joins before the memory map closes. Cleanup drains the save queue even if the display or a pad fails while closing. The copier attempts to restore the saved bytes before releasing the framebuffer lock. The kernel console can write again afterward.

`panel record` adds a read from the same locked framebuffer after each flush. Each trial stores the complete sequence as little-endian RGB565. Each frame is XORed with its predecessor, starting from zero. The concatenated bytes are compressed with zlib and Base64 encoded after timing ends. `preview.py` embeds this stream, the relative read times, the offline template and the small browser player in one local HTML file. The browser never synthesizes an intermediate digit or requests the Pi's address.

## Keep storage separate

| Mode | Location | Hardware and network access |
| --- | --- | --- |
| Wired timer | `wired/data/<id>/solves/` and `wired/data/<id>/resources/` | GPIO19 and GPIO26, display, LAN exports on port 8080 |
| Keyboard practice | `desktop/data/<id>/` with the same internal layout | Desktop Tk only |
| Automated tests and live preview | Temporary histories, removed on exit | Xvfb, mock pins, no physical power commands. The preview listens only on loopback via SSH. |
| Development Pi releases | `releases/<commit>/` and `active.txt` | Separate code and virtual environment per release. The management checkout supplies Git history. |
| Developer evidence | Ignored `previews/` in the development checkout | HTML, PNG, JSON, JSONL and packaged installers stay local until explicitly shared. |

Paths for installed profiles are relative to the user's data directory, normally `~/.local/share/PiMatTimer/` or `%LOCALAPPDATA%\PiMatTimer\`. On Linux, `XDG_DATA_HOME` overrides `~/.local/share`. Every installed timer takes an exclusive profile lock before opening its data. Backups, migration, restore, updates and rollback take that same lock.

### Trace an installation

1. `install.py` is the standalone, standard-library bootstrap. It checks prerequisites, confirms changes and obtains a clean management checkout from the fork. Wired and desktop use `<profile>/checkout/`. Headless retains `~/PiMatTimer` so the SSH commands keep working.
2. `installation.py` and `releases.py` prepare `releases/<commit>/app` and `venv` under the selected profile. Headless uses the data root as its profile. `active.txt` records one current revision and optionally one previous revision. The full checkout supplies the historical UI for verification. Each installation tests the chosen interpreter with disposable data before returning success.
3. The copied `bin/launcher.py` resolves the active revision on every start. Management commands use the bootstrap interpreter. `run-timer` defaults to wired, then keyboard. Headless has no timer window or autostart. Only wired setup can write `timer.desktop`. Changed launchers require confirmation and go into a separate `backups/launchers-*.zip` before replacement.
4. `storage.py` selects a complete version through `current-data.txt`. Each version holds all six reserve files, raw solves and settings including byte offsets. The first import leaves the original folder intact. The wired LAN server receives the active session's solve directory explicitly. The headless preview uses temporary histories.
5. Before a data switch, the library verifies the backup's profile, allowed filenames, manifest and SHA-256 hashes. It stages the restored contents in a new directory, checks the bytes and changes a single pointer. A software rollback leaves that pointer alone. On a power interruption inspect both selection files before restarting. Keep a copy of the ZIP away from the device.

## Check an unpublished change

1. `manage.py` parses commands, validates the SSH destination and selects the testing mode. `doctor.py` checks dependencies, the Git history, the submodule's actual revision and the release selected on the Pi.
2. `candidate.py` gathers source, tests, scenarios, profiles, the pinned solver's JavaScript, artwork and reserve files. In the test bundle it normalizes CRLF to LF in code, other text inputs and ASCII scramble reserves without NUL bytes. It preserves artwork, binary reserves and all source files on disk. The desktop and Pi unpack the same archive and check its digest. The private key stays with the local SSH client. A test bundle contains executable code, so use a trusted checkout and a development board.
   For SSH transfers, `candidate.pack` can omit the six large reserve bodies and send the intervening bytes and lengths. The Pi rebuilds the archive in memory using those named files from the management checkout. The bootstrap verifies the full SHA-256 before extraction. A missing file, a different scramble reserve or different gzip output can trigger one complete re-upload before launch. An application failure never requests a second launch. Desktop and CI still use the original bundle.
3. `verification.py` collects each unittest result, duration, skip reason, traceback, frame and latency sample. `workbench.py` checks that both machines saw the same tests, every required integration ran and each test passed somewhere. Linux CI runs the complete inventory on one host.
4. `miniscreen.py` drives the production widgets. `benchmark.py` reads the historical code and artwork from Git and renders the original in a temporary directory on the same X server. `preview.py` produces an offline comparison and preserves the last failure.
5. After publication, `releases.py` checks the selected source before and after verification. A post-selection smoke test opens the actual Tk app with simulated pads and saves one disposable result. A failed smoke test restores the prior selection. See [the release checks](ci.md#release-checks).

## Reproduce an interaction

Start `py manage.py screen`, open [the live screen](http://127.0.0.1:18766/) and choose **Reset demo** to start with an empty history. Operate the pads or tap the display. Run `py manage.py record` in a second terminal before closing or resetting the preview. Then run `py manage.py replay recording` against any candidate. Recording the inputs and downloading a WebM clip are independent operations.

`screen_live.py` serializes browser requests on the Tk thread. `lab.py` records the ordered pad and touch events since reset and the scrambles actually consumed. A recording includes the source fingerprint of the live preview. Treat it as an input fixture. A scenario can also specify the observable state it expects after a step.

[Inspection](../scenarios/inspection.json) and [minute rollover](../scenarios/minute.json) are runnable examples. Use a simple lowercase file name and run `py manage.py replay inspection` or `py manage.py replay minute`. Each event has an integer `ms` offset from the beginning, in nondecreasing order. Equal times retain file order.

| Event fields in addition to `ms` | Meaning |
| --- | --- |
| `"pad": 0, "down": true` | Press the first pad. Use index 1 for the second pad and false to release. |
| `"tap": [43, 294]` | Tap native 480×320 coordinates. |
| `"choose": "inspection", "value": "Yes"` | Operate the open settings screen. The original off label is `"No "` with a trailing space. |
| `"choose": "puzzle", "value": "7x7x7"` | Choose a cube size in the settings screen. |
| `"expect": {"state": "stopped", "digits": "2.34", "count": 1}` | Check any combination of state, digits, count, puzzle and inspection. Save a frame. |

The clock advances to each event. Replay checks the supplied expectations and scramble consumption, then writes the final state and a timestamped log. Each trace is limited to 1,000 events within 24 hours. A replay has no pixel baseline of its own. Use the fixed 23-frame walkthrough for historical comparison. Use the real-clock check for speed.
