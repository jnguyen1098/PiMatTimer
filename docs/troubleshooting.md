# Troubleshooting PiMatTimer

Start with the last thing that worked. A lit LCD shows that the backlight has power. It cannot establish whether the Pi booted or the timer launched.

## No power or white screen

| Observation | First check |
| --- | --- |
| No light on either the board or screen | Check the bank charge, output, rocker and cable. With power off, isolate the bank before testing a separate known-good supply through the Pi power connector. |
| Red PWR flickers or goes out | Investigate power delivery before changing software. |
| Steady red, no green ACT activity at startup | With power disconnected, check whether the card is present and seated. Preserve the original. Try a known-good spare card if needed. |
| Green activity but a white LCD | Look for independent evidence of boot using HDMI or an existing SSH connection. Record any repeating LED pattern. |
| Desktop or SSH works but the LCD stays white | Identify the exact panel, header alignment, OS and active display configuration before changing a driver. |

See [Raspberry Pi LED behaviour](https://www.raspberrypi.com/documentation/computers/configuration.html#led-behaviour). A dark ACT light at idle alone does not diagnose a missing card. Preserve the original card, solve files and settings before running repairs.

## Desktop works but the app exits

Run `pimattimer doctor` in the desktop session. If this is a fresh login and the shell cannot find the command, try `~/.local/bin/pimattimer doctor`. Use `pimattimer wired doctor` or `pimattimer desktop doctor` to select a profile. Windows launchers live in `%LOCALAPPDATA%\PiMatTimer\bin`.

Check the active Python interpreter, missing packages, desktop autostart and the last recorded failure. That message may be older than the current installation. Run `run-timer` from a terminal to see current errors. The end of the most recent failed launch is in the profile's `last-error.log`. An SSH shell may lack the desktop's `DISPLAY`. GPIO permissions alone cannot confirm pad contact. Power flags since boot can record an earlier supply problem even when the current flags are clear.

An older `timer.desktop` can still point to a previous checkout. Close that timer before installing from the [download](../README.md#install). The installer asks before replacing a modified launcher and retains a copy under `backups/`.

| Error or symptom | What to check |
| --- | --- |
| Missing Python module | Compare the launcher interpreter with the installation environment. Check the named dependency there. |
| Tk cannot open a display | Launch from the active desktop session. The error by itself says nothing about LCD wiring. |
| GPIO initialization error | Check the Pi model, GPIO backend, permissions and whether another timer instance is running. |
| Starts manually but fails at login | Check desktop autostart, the launcher paths and which account owns the desktop session. |

## Wrong solves, failed upgrades or an interrupted restore

Run `pimattimer status` to check the profile and data path. Keyboard practice and the wired mat have separate histories. Keep any original checkout and existing ZIPs intact. A new installation can import an old checkout with `pimattimer wired migrate "/path/to/old/PiMatTimer"`. If it already contains a different history the import stops. Compare the two copies before choosing which to keep.

Use `pimattimer backup` before manual work. A profile ZIP includes raw solve files, settings and the six scramble reserves. Malformed rows remain in the file. Restore a known copy with `pimattimer restore "/path/to/backup.zip"`. A ZIP from the other profile, one with changed bytes or an unexpected file is rejected. Restoring keeps the prior data version. A missing or damaged data selection requires inspecting the retained directories and backups first.

If an update fails, check `pimattimer status` before doing anything else. A failed check should leave the prior release selected. If the selected release fails at startup, `pimattimer rollback` can retest the previous local release without an internet connection. This leaves solve data alone. A first installation has no previous release.

## Slow display

Compare movement on the desktop with running digits, menu changes and the next scramble after a stop. Record the panel model, OS, driver, SPI clock, framebuffer copying and power flags with each result. An HDMI mode of 60 Hz does not establish the refresh rate of an SPI panel.

Use the same board, software and power source when comparing displays, with the driver appropriate to each panel. A video showing both a physical input and the visible response can reveal lag that a screenshot cannot. If both the board and panel changed, the comparison cannot isolate either one.

If the desktop is responsive, run a solve across the one-minute boundary and check the result in both history and export. Then test inspection and both release orders. A delayed redraw should never determine the saved time.
