# Working on PiMatTimer

This is a physical speedcubing timer. Modernization preserves the original product unless the owner explicitly requests a product change. All interfaces for inspecting, simulating or measuring the screen belong in developer tools.

## Before editing

* Check the working tree, current branch and issue scope. Work on the fork's `main` unless directed otherwise. Preserve unrelated edits.
* Run `python manage.py doctor` for this checkout. Use `python manage.py doctor pi` for the spare test board. The operating instructions are in [README.md](README.md).
* The physical interface is Tk in `timer.py`. Preserve the artwork, text, menu order, coordinates, line breaks, pad colors, inspection countdown, LAN page and solve format. Do not change the historical reference to make a test pass. Explain mismatches and inspect the original, actual and difference images.
* Keep connection details, real histories and recordings out of Git. Never use a person's timer or solve files for tests. Use the temporary fixtures, mock pins and Xvfb. The original wired Pi and the development Pi are different devices.

## Working map

Read [the architecture](docs/architecture.md) and [decisions](docs/decisions.md) for subsystem boundaries. Start with an observable failing test. Use the existing `manage.py` entry point. Keep test modules at the root as `test_*.py` and review the source bundle when adding runtime files. Do not edit the vendored scrambler in place.

## Before publishing

1. Run `python manage.py check` for fast feedback. It deliberately omits integrations. Use `python manage.py replay inspection` for the recorded state transitions.
2. Run `python manage.py verify changes` against the unpublished candidate and inspect failures. See [CI](docs/ci.md) for portable coverage. Report any missing environment explicitly.
3. Capture the candidate identity, tests run, skips, frame comparison, latency and remaining physical checks. The release command `python manage.py pi verify` checks the active Pi release. A virtual frame measures software output only.
4. Scope commits to the issue. When working from Linear, include the verified `Part-of` trailer. Publish and deploy only within the owner's instructions. Verify the selected revision and leave a handoff on the issue. Do not overwrite shared history as part of routine publication.
