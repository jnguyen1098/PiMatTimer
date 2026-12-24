# Changelog

## v1.1.0

Pi 4 display and recovery prerelease. Ordinary launches keep the original timer screens and controls. The packaged wired installation still needs a full trial on an assembled mat.

### Pi 4 and development

- Add opt-in Pi 4 SPI output for a dedicated 480×320 X11 display. Send the changed rows, prioritize the digits and keep the original timer interface.
- Try a disposable solve on the attached display, record two runs for offline review or measure transfer delays with the [panel tools](docs/development.md#time-a-live-pi-4-lcd).
- Reuse unchanged scramble files for faster Wi-Fi tests. Verify the full source archive before launching it.

### Installation and recovery

- Keep ordinary startup available after rolling back to v1.0.0. The launcher checks for panel support before starting an older timer.
- Let the wired panel session finish pending saves and restore the previous framebuffer when asked to terminate. Forced shutdown or a power cut can still interrupt cleanup.
- Review and archive unused headless builds while keeping the active and rollback releases. Archive moves are explicit and keep the original files.
- Open section links in the downloaded guides at the packaged revision.
- Build and rehearse a separate 32-bit installer for an original Pi 3B+ with Raspbian 10. Keep the existing launcher, settings and solves, then open either timer with its own history.

## v1.0.0

First packaged prerelease of this fork. The wired setup still needs a test on a physical mat. The original Tk interface, pad sequence, inspection, artwork and LAN page are unchanged.

### Install and maintain

- Choose a wired Pi desktop, a headless Pi for development or a computer for keyboard practice. Both setup downloads fetch this exact version and its pinned scrambler online.
- Use `run-timer` to start and `pimattimer doctor` to find missing dependencies and startup failures. Only the wired mode registers desktop autostart.
- Upgrade from this fork's main branch with a verified release and disposable solve. Roll back to the previous code offline without rewinding history.

### Protect your solves

- Import the old folder once, keeping the originals intact. Wired and keyboard data stay outside the source tree and separate from each other.
- Verify ZIP backups of raw histories, repair copies, settings and scramble reserves. Restore to a new directory and retain the previous data.
- Save results in order while the screen responds to the next pad event. Invalid rows stay in the file and are excluded from statistics. Let pending saves finish before removing power.

### Develop and test

- Drive the real 480×320 Tk window with simulated GPIO. Compare 23 frames against the original, replay interactions, measure response times and record the virtual display.
- Test installation, repeat setup, startup failures, interrupted updates, backup verification and rollback using disposable data.

See [setup and recovery](README.md) and [development](docs/development.md).
