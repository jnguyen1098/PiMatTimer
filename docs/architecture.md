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

## Keep storage separate

| Mode | Location | Hardware and network access |
| --- | --- | --- |
| Wired timer | Checkout `solves/` and `resources/settings.txt` | GPIO19 and GPIO26, display, LAN exports on port 8080 |
| Keyboard practice | User data directory under `PiMatTimer/solves/` | Desktop Tk only |
| Automated tests and live preview | Temporary histories, removed on exit | Xvfb, mock pins, no physical power commands. The preview listens only on loopback via SSH. |
| Development Pi releases | `~/.local/share/PiMatTimer/releases/<commit>/` and `active.txt` under the same application directory | Separate code and virtual environment per release. The management checkout supplies Git history. |
| Developer evidence | Ignored `previews/` in the development checkout | HTML, PNG, JSON and JSONL stay on the machine running the command. |

The application data directory follows `XDG_DATA_HOME` on Linux and `LOCALAPPDATA` on Windows. The selection file contains the active commit and optionally the previous one. Changing it leaves the original wired checkout and its settings alone.

## Check an unpublished change

1. `manage.py` parses commands, validates the SSH destination and selects the testing mode. `doctor.py` checks dependencies, the Git history, the submodule's actual revision and the release selected on the Pi.
2. `candidate.py` gathers source, tests, scenarios, profiles, the pinned solver's JavaScript, artwork and reserve files. It normalizes Git text line endings outside the binary resources. The desktop and Pi unpack the same archive and check its digest. The private key stays with the local SSH client. A test bundle contains executable code, so use a trusted checkout and a development board.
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
