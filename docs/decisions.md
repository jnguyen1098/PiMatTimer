# Engineering decisions

## Preserve the physical timer

The compatibility reference is [97e30a9](https://github.com/jnguyen1098/PiMatTimer/commit/97e30a94f4586fbdaafa86ec8bf5cf33e928b82f). Keep the screen geometry, text, artwork, menus, colors, countdown, touch behavior, LAN export page and file formats intact. A deliberate product change requires owner agreement. Installation, storage safety, testing and development tools can evolve independently.

Render both versions on one display with the same Tk and fonts. Compare every pixel in the same 23 states and inspect the changed area on failure. This detects differences introduced by the candidate even when host font rendering varies. It also preserves existing layout quirks, including clipping on long scrambles. Keep the original Git history available.

## Separate correctness from latency

A controlled clock makes transitions and readouts reproducible. The saved duration comes from monotonic pad timestamps, so a delayed redraw cannot shorten a solve. A separate real-clock experiment measures from the second mock pad edge until the expected digit color is present in the captured X display. A warm-up precedes 30 trials per transition.

[Hardware profiles](../hardware/profiles.json) define provisional regression limits. The nearest-rank 95th percentile catches repeated delay and a separate maximum catches a single stall. The 3B+ and unknown-host budgets are estimates. The Pi 4 measurements are for software rendering. Driver buffering, the physical panel, SPI transfer, touch calibration, contact bounce, battery and cable quality still need hardware tests. See [the board measurements](findings/2026-12-20-pi4-baseline.md).

## Test the files that would ship

Unpublished source and tests travel together. A Git commit alone cannot identify uncommitted edits. Record the parent revision, dirty status and a digest of the inputs. Reject missing history, unexpected skips, a changed candidate or divergent test inventories. The desktop checks the browser and the spare Pi runs the display. Portable Linux CI must do both. The live-window fingerprint covers a smaller list of files, so it differs from the full verification digest.

Pin the development environment separately. Raspberry Pi OS can supply compatible Tk, GPIO, Pillow and Flask packages to the wired timer. CI and desktop tools use the versions in [requirements-dev.txt](../requirements-dev.txt). The quick test command has no browser or board requirement.

## Deploy without risking a solve

Use a separate, fully verified release directory and a single atomic selection file. Serialize selection changes with the existing writer lock. Verify before switching, then perform a disposable solve using the selected interpreter. Restore the previous file verbatim on a failed smoke test. Preserve both entries, even if the operation was a rollback. If the first deployment fails, leave no active release.

An offline rollback retests the previous selection. It does not reverse writes to a person's solve history, install LCD drivers, change a boot configuration or switch a running wired timer. Loss of power during activation cannot execute the recovery code. Inspect the selection and retest it after an interrupted update.
