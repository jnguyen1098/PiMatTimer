# Verifying a change

Use the least expensive check that can reproduce the issue. Before publication, run the complete check for a desktop and a development Pi. For a Linux builder without a board, run the portable suite.

The [Pi 4 verification report](findings/2026-12-22-pi4-fit-and-verification.md#software-verification) records a cross-platform run, a deliberate one-pixel failure and the distinction between virtual and physical response.

## First setup

Use a full clone of [the fork](https://github.com/jnguyen1098/PiMatTimer). Initialize its `pyTwistyScrambler` submodule at the recorded commit. The historical screen comparison also needs the Git object for `97e30a9`. A source ZIP or a one-commit clone lacks that history.

The development environment uses Python 3.13, Tk, Git, Node.js and [the development requirements](../requirements-dev.txt). In a clean virtual environment install those requirements with pip. Alternatively install uv, which the management command can use to resolve the pinned environment for preparation, quality, verification and CI. The interpreter you invoke directly still supplies dependencies for `check`, `doctor` and the interactive commands. The wired Pi continues to use [the runtime requirements](../requirements.txt).

Run `py manage.py prepare` once to install the Playwright Chromium headless shell for this user. Run `py manage.py doctor` to inspect the local interpreter, Git history, dependencies and submodule. Add `pi` to inspect the spare board via key-based SSH. This checks the active interpreter, source and release selection, a virtual display and simulated GPIO. Read the deployment drift fields before assuming the selected release matches the checkout. An unpublished edit is expected to differ from the release.

## Local feedback

| Command | When to use it |
| --- | --- |
| `py manage.py check` | Iterate on pure logic and fixtures. The summary counts skipped integrations. |
| `py manage.py quality` | Check Python lint, formatting, static types and JavaScript syntax. Linux also parses the installer with Bash. |
| `py manage.py replay minute` | Inspect a controlled minute rollover in `previews/replay.html`. See [how to record and replay](architecture.md#reproduce-an-interaction). |
| `py manage.py latency` | Measure a real-clock run on the development Pi and append its samples to local history. |
| `py manage.py verify changes` | Test the unpublished snapshot on the computer and the Pi. The default SSH target is `pimat4.local`. The optional host and address work like `screen`. |

The lint pass includes the root Python modules, web server and hardware design tools. Formatting and mypy cover the management, verification, preview and CAD modules and their tests. The optional build123d kernel is only needed to run the [solid check](../hardware/cad/). The normal suite checks the numeric layout, browser calculations and source packaging without loading that kernel or shipping original meshes. The report lists the exact files. Legacy code retains its existing import order. Add new tooling to the checked set by default.

## Portable Linux CI

Use an ordinary x86-64 Linux machine with the full checkout, the pinned submodule, Python 3.13 with Tk, Node.js, Git, Bash, Xvfb, xauth, standard fonts, Pillow with XCB and the Linux shared libraries needed by Playwright Chromium. Install the pinned Python requirements in an isolated environment and prepare the browser as above. Use `python` in place of `py` on Linux.

```text
python manage.py doctor
python manage.py prepare
python manage.py ci
```

The CI command creates a 480×320 Xvfb display, uses mock GPIO, exercises all six live generators and drives the preview in headless Chromium. It runs every test locally, including the visual comparison, persistence, latency, PNG and WebM checks. It needs no Pi, password, SSH key or release environment. Success requires an exit status of zero and a nonempty inventory without skips. Missing system dependencies, a missing reference or a browser launch error are failures.

### GitHub hosting

The suite runs on demand. No GitHub push workflow is enabled by this change. A future push check can use a standard GitHub-hosted Ubuntu runner, a read-only checkout with complete history and submodules, and the three commands above. Require public repository visibility. Keep deployment, Pi access, personal recordings and solve histories out of hosted CI. Avoid larger runners, paid services and unnecessary storage. Inspect the JSON summary in the job log before considering failure-only uploads.

[GitHub's billing rules](https://docs.github.com/en/billing/concepts/product-billing/github-actions) exempt standard GitHub-hosted compute for public repositories from included compute usage. Larger runners are billable even for public repositories. Recheck these terms if the repository becomes private or the runner changes.

### Checking the display tests themselves

In a disposable Linux checkout, put a single contrasting pixel at the top left of the candidate window and run `python manage.py ci`. The walkthrough must fail on the idle frame with the difference bounded by (0, 0, 1, 1). Other widgets can cover that point in some states. Run the unchanged candidate separately and require 23 exact comparisons. Leave the historical source and original artwork unchanged throughout.

The delayed-pad test and the walkthrough also check that closed Tk windows can be released immediately. A mock that records a bound callback can keep a window alive until a worker thread triggers garbage collection. Tcl may then abort the interpreter before the test runner writes its report. The tests check weak references before allowing a final collection on the Tk thread. A process exit without a test inventory is a failed run.

Include a fresh Python 3.11 process on Debian 12 when testing an installer. The first import of the mock GPIO driver can retain the caller's frame until garbage collection. A second test in the same process misses this case. The release check runs the delayed-pad test before any other mock mat. When investigating a failure, also run the preview, mirror and walkthrough tests individually with a fresh interpreter for each.

## Reading results

The command prints JSON and returns a nonzero status on failure. Read the report for that run before using any images left by an earlier command.

| Ignored local file under `previews/` | Evidence |
| --- | --- |
| `verification.json` or `ci.json` | Parent commit, dirty state, candidate digest, environments, checks, timings, test IDs, skips, failures, frame paths and the combined coverage result |
| `index.html` and named PNG files | Latest walkthrough. On mismatches look for the original and the pink difference overlay next to the actual frame. `last-failure.html` preserves the last failed review. |
| `recording.json` | Most recent saved virtual input sequence and the exact scrambles consumed |
| `replay.json`, `replay.html`, `events.jsonl` | Most recent scenario outcome, checkpoint frames and ordered input, state, display, save and scramble events |
| `latency.json` and `performance.jsonl` | Most recent standalone measurement and append-only history of latency runs, including failed samples and the board snapshot |

Read `frames` as the number of captures and `compared_frames` as the number compared to the original. A scenario replay checks input, state, layout and any recorded expectations. It has zero historical comparisons and reports `pixel_changes: null`. A complete walkthrough requires 23 comparisons, each with an explicit `changed_pixels` count of zero. Missing evidence fails the walkthrough. The pixel total is also null for an incomplete comparison, even if the available frames match. Use the individual frame entries to locate differences.

Compare timing rows from the same profile, filesystem and test method. The spare Pi uses an empty temporary directory on the release drive. Linux CI uses the builder's temporary storage. Check the maximum and the 95th percentile of each phase, the before/after power flags and the temperature. A fast virtual result leaves the physical display path unmeasured.

Each `stop_fsync_ms` row belongs to the same trial as its `samples_ms.stopped` entry. The harness measures visible stop and release pixels before waiting for that trial's writes to finish. `fsync_at_slowest_ms` sums the syncs paired with the slowest visible stop. `max_fsync_ms` is the largest such sum across all trials. The writes overlap drawing and can take longer than the frame. The limits apply to the full time from the pad to visible digits. Older [synchronous measurements](findings/2026-12-20-pi4-baseline.md#why-the-result-can-appear-late) reported time outside the syncs by subtraction.

The blocked-write test in `test_lab.py` holds each sync in turn until Xvfb shows the red result and the black digits after release. A safety timeout fails the test if drawing waits for storage. The test then checks the actual file.

## Release checks

After publication, `py manage.py pi deploy` fetches the fork's main branch and prepares a separate release. Update the management checkout separately when its commands change. Tests run before activation. A disposable solve then exercises the selected interpreter, mock GPIO, real Tk drawing and storage. A failed smoke test restores both previous selection entries. A failed first activation leaves no selection.

Run `py manage.py pi status` to inspect the selected revisions and `py manage.py pi verify` to rerun release checks. `py manage.py pi rollback` works offline and retests the previous local release before selecting it. None of these commands upgrades the wired Pi or copies user data.
