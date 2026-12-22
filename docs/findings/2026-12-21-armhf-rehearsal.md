# Running the original UI with a private 32-bit Python runtime

The [assembled Pi 3B+](2026-12-21-pi3-baseline.md) ran the current timer without opening the case, replacing the card or upgrading the OS. The operator confirmed that the normal UI, pads and gear worked. A disposable solve survived an app restart. The installed application stayed in place, and the temporary copy and its data were removed afterward.

On 21 December 2026 we first checked the unmodified [v1.0.0 source](https://github.com/jnguyen1098/PiMatTimer/tree/6f698b7bb5ea20e1d9f003966285b5cba75feffd) on the spare Pi 4. All 23 frames matched the original under Xvfb. A second check unpacked the runtime and app under a different path and passed 42 focused tests. Both temporary trees were removed on exit. Wi-Fi then carried a copy to the Pi 3. Timing, pad handling and rendering ran locally on that board.

## Development board setup

| Component | Observation |
| --- | --- |
| Host | Pi 4, aarch64 with 32-bit execution support, Node 20.19.2, Xvfb at 480×320, mock GPIO |
| Private runtime | Debian 12 armhf, 32-bit CPython 3.11.2, glibc 2.36, Tk 8.6.13, Pillow 9.4.0 with XCB, Flask 2.2.2, GPIO Zero 1.6.2 |
| Test inputs | The release checkout and the [candidate archive](../../candidate.py) with disposable data. No existing history or device configuration. |
| Package download | 88 packages, 24,177,296 bytes. The host verified the signed Bookworm release, the SHA-256 of its armhf package index and each package hash before extraction. |
| Transfer rehearsal | A compressed in-memory archive of 34,333,401 bytes. Extracted runtime and app regular files totalled 84,435,297 bytes. These sizes exclude the running processes and temporary working space. |

## Reproduction notes

Use one temporary directory on an executable RAM filesystem on the development board. Obtain [Debian's armhf Python 3.11](https://packages.debian.org/bookworm/armhf/python3.11-minimal), standard library, [Tk bindings](https://packages.debian.org/bookworm/armhf/python3-tk), Pillow with ImageTk, Flask, GPIO Zero and RPi.GPIO with their required libraries. Use a current signed index on each build. Extract package contents into the private tree without applying system package configuration.

The trial used the private ARM dynamic loader with a library path containing the armhf subdirectories of both `lib` and `usr/lib`, plus `usr/lib` and `lib` themselves. Omitting `usr/lib` initially caused the 32-bit Tk binding to pick up the host's 64-bit BLT library and fail. Set Python home, Debian's Python package directory, and the Tcl and Tk library paths relative to the new root. Keep those settings local to the process. Point the historical renderer's Python subprocess at the same private interpreter via a temporary launcher.

Use the existing [walkthrough](../../miniscreen.py) and `97e30a9` on the same display with the same fonts and inputs. The first run returned 23 frames, zero changed pixels and zero issues. For the transfer rehearsal the preparation tree was moved aside before extracting the archive into a fresh location. The test process loaded zero shared libraries from outside the relocated tree at the two sampling points. It still used the host kernel, X server, fonts and Node executable.

The 42 tests covered `test_display`, `test_practice`, `test_storage`, the scramble and integration cases in `test_timer`, and three cases in `test_lab` covering inspection, minute rollover and save/reopen/delete/export. All passed without skips. The export test used loopback. No solves appeared in the source tree.

## First launch on the assembled Pi 3B+

The original Raspbian 10 desktop accepted the same 32-bit runtime in a random private RAM directory. The app archive matched the rehearsal digest. The launcher set a temporary home, data and cache paths, used the existing X11 authorization and opened the timer with disposable practice data. A wrapper disabled the LAN server, screen sleep and power-off actions. The installed launcher and OS stayed in place.

The process reported 32-bit Python 3.11.2, Tk 8.6.13, Node 10.24.0, GPIO Zero's RPiGPIOFactory, geometry 480×320 and an idle 3×3 session. Its initial peak resident set was 35,152 KiB. That confirms window creation and GPIO initialization. It cannot establish whether the user saw the complete frame or whether the pads registered a solve.

The original board had already shown undervoltage with the app closed. See the [firmware flag definitions](https://www.raspberrypi.com/documentation/computers/os.html#get_throttled). The first trial observed active flags through successive samples over 22 seconds, including interpreter startup. The supervisor closed the app normally before a solve was recorded. Its temporary directory was removed. All 69 measured original files matched their preflight hashes, sizes, modification times and modes. The 22-second cutoff came from the trial supervisor.

## Lighter startup

For the next trial, the development board precompiled 308 imported library modules using hash-checked Python bytecode. The app archive stayed identical. The transfer grew to 38,075,497 bytes. The timer used the built-in offline scramble reserves so it could omit the background Node worker. Startup waited for the active power flags to clear between groups of imports.

On the assembled board the window opened again at 480×320 with an initial peak resident set of 34,460 KiB. Earlier on that boot the firmware had recorded both undervoltage and the soft temperature limit. Brief active warnings continued. This trial changed multiple startup conditions and cannot identify which change affected the result.

An X11 window can be present while display power management has the monitor off. In this trial the desktop reported a mapped 480×320 PiMatTimer window and an off monitor. Waking the display changed its reported state to on. The 600-second timeout stayed unchanged. A read-only sample from the ILI9486 driver framebuffer then contained 153,600 pixels with 225 distinct 16-bit values. This confirms a nonuniform buffer. It does not measure what was visible on the glass or how quickly the display updated.

## Physical solve and restart

The operator confirmed that the normal display, pads and gear menu worked. The application reported the armed and running states, then idle with one saved 3×3 result. It reported menu and idle as the gear opened and closed.

The supervisor restarted just the temporary app. The new process opened at 480×320 and reported one loaded result. The disposable history had one line before and after restart. The first 16 hexadecimal digits of its SHA-256 digest matched. The app restart reused the same RAM directory. A reboot or removal of the trial would discard that history.

The second trial reached its 25-minute limit and exited with status zero. The supervisor removed the private RAM directory, including the disposable solve. All 69 monitored original files still matched the preflight measurement. Those checks covered the program, history, reserves, settings, desktop launcher and selected display configuration. They did not cover the entire card.

## What remains unverified

The virtual walkthrough covers inspection, but the physical trial did not record a countdown or an early start. Physical panel latency, live scramble generation on this board, OS installation and battery stability also remain unverified. Brief voltage and temperature flags continued to recur. The private runtime does not upgrade Raspbian or the installed timer.
