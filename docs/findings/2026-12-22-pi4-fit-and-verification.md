# Pi 4 enclosure and screen checks, 22 December 2026

## What is ready

All [six original design files](../../hardware/original/) are in the repository. No additional download is needed. Two independently packaged local archives and an extracted set agree, and the archived Fusion file passed its internal ZIP check. Fusion regeneration and printed scale remain unverified. Use the [measured sections and official board drawings](../../hardware/cad/) to reproduce the comparison. The four PCB holes carry over. The scaled drawing outlines suggest the connector faces project about 1 mm farther toward the end wall. The lower USB stack is 2.5 mm taller than the former Ethernet port. Neither value is an allowance to cut into a print.

The [builder's 2023 report and four photos](https://github.com/mrusse/PiMatTimer/discussions/4) locate the original problem at the USB and Ethernet end and the opposing microSD recess. The board no longer sat square after trimming. The account also identifies a top-edge touch problem and a pad failure after assembly. The [fit checks](../../hardware/prints/#reproduce-the-2023-failure-modes) cover these observations. The photos establish neither a cut depth nor the cause of the input faults.

The [hardware inventory](../assembly.md) distinguishes the assembled Pi 3, the dismantled Pi 4 and the development board. The [wiring diagram](../../hardware/wiring/) separates software and device-tree evidence from the proposed two-plug harness. There was no disassembly, rewiring or battery test.

The [numeric review](../../hardware/cad/fit.py) and [solid model](../../hardware/cad/trial.py) describe a removable central section. The intended changes keep the outer pads, springs and travel available for reuse. The trial has no model of the final screen, battery, switch or pad motion. It cannot establish a full assembly fit.

## Trial A in memory

With build123d 0.11.1 the base measured 108 × 91 × 34.4 mm and the bezel 108 × 74 × 3 mm. Each was a single valid solid. All 17 nominal clearance checks returned zero overlap, including the card path, port edge, lower cable corridor, lead exits and aperture. Probes entering the board seats by 0.2 mm found 3.870442 mm³ each. The equivalent post and lid control volumes were 5.881061 mm³ each. An independent whole-board proxy at the seat height returned 0 mm³, then 15.481769 mm³ when lowered 0.2 mm. Interchanging the intersection operands gave the same results.

Ten reference dimensions still come from drawings or the digital fallback. The trial has **no print export, slice or physical fit result**. Verify the loose board, selected panel, cable and mating clearances before a print. The [fit sequence](../../hardware/prints/) covers the lid, wiring, card and indicator access. Only after a successful dry fit should the panel support, retention and full shell be finalized.

## Headless Pi 4

The [read-only panel check](../development.md#check-a-display-path) ran from the checkout over SSH without changing the running installation. The spare board reported Raspberry Pi 4 Model B Rev 1.1, Debian GNU/Linux 13 and kernel `6.18.65+rpt-rpi-v8`. Boot declarations included `vc4-kms-v3d` under `[all]`, `dwc2` under `[cm5]` and `nospi10` under `[pi5]`. Treat section filters separately. Both HDMI connectors reported disconnected. The probe found no framebuffer entries, SPI devices or recognized framebuffer copy process. A panel clock is therefore unknown. The two checks read 61.3 °C and 60.9 °C with no active or historical firmware flags.

This evidence is from the spare board. The [original Pi 3](2026-12-21-pi3-baseline.md) used a framebuffer copy and an SPI panel and showed intermittent undervoltage at idle. A 480 × 320 RGB565 frame carries 2,457,600 bits. On a single-bit SPI line the ideal full transfer at the Pi 3 configuration limit of 115 MHz would take 21.4 ms. At a hypothetical 32 MHz it would take 76.8 ms. These figures exclude overhead and partial updates. The slower clock is an illustration only. No clock was observed for the dismantled timer.

A headless run cannot identify the source of visible lag on a different Pi 4, qualify a battery path or select the display.

## Software verification

The [test procedure](../ci.md) used revision `f0fc029` with historical reference `97e30a9` and scrambler `1ce37d5`. The Windows checkout, the development Pi and a fresh x86-64 Linux clone tested the same payload. Its SHA-256 was `fd169924eb9ef50e88ac00e1af914190c8452b2cc4e52353dd8cab130a4dd596`. Documentation, CAD archives, captures and solve histories are excluded.

| Check | Result |
| --- | --- |
| `py manage.py check` | 155 discovered, 16 integration skips |
| `py manage.py replay inspection` | Seven state and layout checkpoints. Inspection counted down from 15, the early start worked and the timer returned to idle after one disposable 2.34-second solve. No historical comparison. |
| `py manage.py verify changes` | 142 passed on Windows and 153 passed on the Pi, with 13 and 2 platform skips respectively. All 155 covered between them. All 23 historical screen comparisons matched pixel for pixel. |
| `python manage.py ci` | All 155 passed without skips on x86-64 Debian in WSL, including Chromium, Xvfb, the 23 original frames and all six live scramblers. |
| `py manage.py fit` | Chromium checked an offset image, contact under a visible top corner, a card blocked by a board shift, plug overlap, unknown inputs and form reset. Synthetic measurements only. |

The spare Pi used mock GPIO, the real clock, Tk and Xvfb. Times in milliseconds cover the simulated input through capture of matching digits on a virtual 480 × 320 display. There were 30 samples per transition after warm-up.

| Transition | Median | 95th percentile | Maximum |
| --- | ---: | ---: | ---: |
| Both pads down to green | 8.746 | 12.337 | 12.342 |
| Release to running | 9.287 | 11.805 | 11.894 |
| Both pads down to red | 12.036 | 16.798 | 16.847 |
| Release to idle | 9.338 | 11.778 | 11.836 |

The test used disposable files on the ext4 release drive. Trial 3 had the largest combined sync time at 43.869 ms. That trial displayed the red stop at 14.182 ms and the reset 11.778 ms after release. Trial 8 had the slowest stop at 16.847 ms, with 9.399 ms of syncs. Saving overlaps display work. The timings cannot be subtracted to derive display latency. The board read 63.3 °C before and after, with no current or historical firmware flags. See the [storage experiments](2026-12-20-pi4-baseline.md) for controlled delays.

### What the failure check caught

Earlier replay summaries counted a missing pixel measurement as zero. The [comparison](../../miniscreen.py) now records an explicit zero on a match, rejects unequal dimensions and retains differences. [Verification](../../verification.py) requires all 23 exact matches. [Replay summaries](../../workbench.py) distinguish captures from comparisons and leave the pixel total null when there is no comparison.

In a disposable Linux clone, moving the scramble label one pixel to the right made the portable command exit 1. The check detected changes in 10 frames and counted 29,052 changed pixels across them, including 1,248 on the idle screen. Restoring the original source made it exit 0. The failed run and the clean run used the same historical reference. The temporary checkout and test history were removed. No shipped timer coordinates changed.

A previous cross-platform run also exposed four scramble reserves checked out as CRLF on Windows and LF on Linux. The [candidate packer](../../candidate.py) now normalizes those text line endings only in the test archive. Resources with embedded NUL bytes, non-ASCII reserves and GIFs retain their bytes. [Tests](../../test_verification.py) also require actual content changes to affect the candidate identity.

## Remaining checks

Start with the loose display markings, seated panel height and USB-C lead. Then use the [same-board response comparison](../../hardware/prints/#visible-response) before selecting a panel. A case fit, harness continuity, supply ratings, final shell and battery qualification need hardware. Keep the working Pi 3 closed. The [inspection and early-start controls](2026-12-21-armhf-rehearsal.md) on that assembly still need a supervised trial.

This was an on-demand run. There is no hosted push workflow or hosted run to link. The development Pi still selects `6f698b7` as its release. The candidate ran from temporary directories with isolated histories. No timer installation or release was changed.
