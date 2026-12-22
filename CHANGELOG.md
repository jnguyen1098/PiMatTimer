# Changelog

## Unreleased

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
