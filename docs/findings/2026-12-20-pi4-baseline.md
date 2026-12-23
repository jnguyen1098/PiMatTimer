# Pi 4 software baseline on 20 December 2026

The clearest change was the time to prepare the next 3×3 diagram. The original process wrote the entire GIF after each individual move. The fork draws once in memory. That can explain a late diagram. This test cannot explain slow LCD scans or touch response.

## Original interface with the current backend

The compatibility reference is `97e30a9`, the original fork after merging the installer and upstream docs. The 480×320 Xvfb walkthrough ran both versions on the same Pi 4 with the same clock inputs and scramble lines. All 23 frames matched exactly. The comparison covers both pads, minute rollover, 12 solves, the gear, list and trophy screens, inspection starts and all six puzzle sizes. The original long scrambles can clip at the display edges. The comparison deliberately preserves those pixels.

The LAN export page matched in headless Chromium at viewport widths of 375, 480 and 1280 pixels with a fixed timestamp. The shutdown form uses POST and the same visible button and response.

| Pi 4 measurement | Original | Current |
| --- | ---: | ---: |
| Median 3×3 diagram preparation, 20 pairs | 1,016.20 ms | 1.36 ms |
| Median reserve read, 20 pairs | 19.61 ms | 0.27 ms |
| Tk label requests per second, median of four trials | 94.83 | 93.66 |
| Median of the four 95th percentile label gaps | 10.35 ms | 10.43 ms |
| Time lost during the simulated 100 ms stall, median | 100 ms | 0 ms |

All 20 diagram pairs matched across their complete RGB images. The original Tk timer requested a redraw every 10 ms. The current timer uses the same target and timestamps pad edges independently. Cold 3×3 generation took 1,207 ms and the next 20 calls had a median of 54.23 ms. Firmware reported no power or throttling flags before or after this run. The board had no LCD attached.

Run `py manage.py preview` for the working-copy comparison and `py manage.py pi benchmark` for the deployed measurements. The earlier experiments below used a slower redraw limit.

## Earlier experiments

Pi 4 Model B Rev 1.1, 4 GB, Raspberry Pi OS Lite arm64 Trixie, kernel 6.18.65+rpt-rpi-v8, Python 3.13.5, Node 20.19.2. The first run measured the initial in-memory renderer and an experimental 33 ms redraw interval. The historical renderer and timer redraw method come from `ac72a0c`. No panel, pads or desktop compositor were attached. Xvfb supplied 480×320 at 24 bits. Temperature rose from 57.0 to 63.8 °C. Firmware reported no current or historical throttling or undervoltage before or after the run.

Run `python -B benchmark.py` from the installed environment on the Pi in a full Git checkout with the old commit available. The "current" column measures the running checkout. The script reads Git history and runs the pinned old drawing code only on temporary files. It leaves the bundled reserves and solve history untouched.

## Results

| Component, 20 samples | Original median | Fork median | Original p95 | Fork p95 |
| --- | ---: | ---: | ---: | ---: |
| Prepare a 3×3 diagram | 1,041.32 ms | 1.35 ms | 1,066.58 ms | 1.50 ms |
| Read next reserve entry | 19.45 ms | 0.177 ms | 20.42 ms | 0.209 ms |

The old path includes launching Python and saving the GIF. The new renderer is already imported. All 20 pairs matched at sticker centres. Reserve timing compares head, tail and mv on a copy with opening, seeking and reading one line. This excludes generation, settings persistence and screen presentation. Six live 3×3 scrambles through PyExecJS took a median 1,178 ms (p95 1,763 ms). Prefetching and fallback matter even on the Pi 4.

| Isolated Tk running label, median of four 3 s trials | Original | Fork |
| --- | ---: | ---: |
| Label updates per second | 95.00 | 24.00 |
| 95th percentile gap between label updates | 10.26 ms | 41.17 ms |
| Python CPU, percentage of one core | 3.33% | 2.95% |
| Peak process RSS, including harness | 51.33 MiB | 46.71 MiB |
| Time lost with one artificial 100 ms stall | 100 ms | 0 ms |

Trials alternated order. Both processes imported the same test environment. These are label requests, not measured panel frames. The initial 8 ms input poll plus a 33.3 ms paint deadline often produced a 40 ms gap. In the old rule the displayed text at stop was saved. The stall experiment holds Tk for 100 ms and compares that text with a replay of timestamped input edges at the same instant, rounded to hundredths. It measures the effect of a stale label, not physical switch latency. Xvfb and Node memory are excluded. Four runs cannot establish a general memory advantage.

## Follow-up with the shared timer and warm solver

Repeat using `py manage.py pi benchmark` from the computer after deployment. The benchmark uses the active app with the full management checkout for historical code. For a standalone run, use `python benchmark.py` in a full Linux checkout with its dependencies and the old commit. Keep the board idle during the run. Inputs, GIFs and reserve rewrites are temporary.

On the same Pi 4 with the reusable Node worker and a 33 ms paint deadline, the board went from 65.2 to 65.7 °C with both sets of firmware flags clear. These are medians from the same method as above.

| Measurement | Original | Updated |
| --- | ---: | ---: |
| 3×3 diagram, 20 samples | 1,016.24 ms | 1.36 ms |
| Next reserve entry, 20 samples | 19.56 ms | 0.27 ms |
| Tk label requests per second, four 3 s trials | 94.50 | 28.67 |
| 95th percentile gap between label requests | 10.36 ms | 33.84 ms |
| Python CPU as a percentage of one core | 4.48% | 2.54% |
| Peak Python process RSS including the harness | 51.42 MiB | 46.78 MiB |
| Saved time lost during a 100 ms stall | 105 ms | 0 ms |

The revised scheduler wakes for the next paint deadline while polling input independently. The old timing error can exceed the length of the stall because the last paint already preceded the stall. All 20 diagram pairs matched at the sticker centres.

The first live 3×3 scramble took 1,143 ms, including Node startup. Reusing the same puzzle tables gave a median of **53.28 ms** and a 95th percentile of **83.82 ms** over the next 20 scrambles. The solver is the pinned pyTwistyScrambler JavaScript, with the original functions and move counts. A separate probe of 4×4 took 9.44 s for the first call inside Node and 1.15–2.37 s for the next four. Keep the reserve available. A warm worker trades memory for latency. The separate Node process reached about 70 MiB for 3×3 and 130 MiB for 4×4 during those probes. It is released on puzzle changes and exit.

## Delay between the pads and the virtual display

The software probe timestamps the second mock pad edge and waits for pixels of the expected digit color in Xvfb. After one warm-up, 30 trials per transition on the same headless Pi 4 gave these stop times. The app flushed the new solve and updated the scramble offset in both runs.

| Temporary history location | Median stop | 95th percentile | Slowest stop | Time in fsync at that stop |
| --- | ---: | ---: | ---: | ---: |
| RAM-backed `/tmp` (tmpfs) | 12.76 ms | 17.57 ms | 17.60 ms | 0.008 ms |
| Release drive (ext4) | 23.35 ms | 26.99 ms | 32.73 ms | 19.78 ms |

Firmware flags stayed clear. The other three transitions had 95th percentiles below 13 ms in both runs. Storage can affect the stop frame. This comparison does not isolate the cause of continuous lag on the dismantled Pi 4 display.

A Linux virtual machine on the development computer separately recorded a 346.9 ms stop. In a follow-up with storage instrumentation, one of 120 stops took 278.4 ms, of which 273.9 ms elapsed inside two calls to `fsync`. The maximum across those 120 stops after subtracting their own sync times was 13.35 ms. The first outlier had no per-call instrumentation, so its cause remains unknown. These are virtual-machine observations and do not measure Pi storage.

Run `py manage.py latency` for fresh results. The Pi uses an empty temporary history on the release drive. The project keeps the full elapsed time for its regression limits. The report identifies the backing filesystem and pairs each measured stop with its storage waits. Compare runs with similar storage, profile, power and load.

### A slow stop during release verification

The release check for `edfdfa4` on the spare Pi 4 caught an intermittent delay on the SD card. Of 30 stops on ext4, the median was 23.62 ms, the 95th percentile was 292.14 ms and the slowest was 1,556.18 ms. The slowest stop spent 1,544.10 ms inside the two storage syncs. Time outside those calls stayed below 23 ms across all stops. All 23 reference frames matched. The latency check rejected the release before selection changed.

The same candidate and card then passed three idle batches of 30 stops, with maxima of 31.53, 31.74 and 31.56 ms. The board reported no throttling or undervoltage since boot. The inspected kernel log showed no SD I/O error. This establishes a storage wait on the spare Pi. It does not establish what triggered it, whether the card is faulty or what slowed the original dismantled build. Retain both the slow and fast results when comparing future changes.

### Why the result can appear late

On the same headless Pi 4 at `f24361a`, the timer captured the stop time from the pad event and waited for the solve file to sync before drawing the red digits. A prefetched scramble needed one sync. Using a stored scramble added a second sync for the saved position. The standard latency test uses stored scrambles.

We rotated those two paths and a separate 64-byte append on the same ext4 card. The test staged a temporary copy of the release without selecting it. The table gives the slowest time from the second pad edge to visible red digits in Xvfb, excluding warm-ups.

| Phase | Stops per path | Prefetched scramble | Stored scramble |
| --- | ---: | ---: | ---: |
| Idle | 36 | 31.26 ms | 36.59 ms |
| During staging | 75 | 32.24 ms | 97.05 ms |
| After staging | 60 | 25.69 ms | 273.49 ms |

The 273.49 ms stop spent 253.77 ms syncing the solve and 5.91 ms syncing the settings. The device recorded about 5 MiB of writes during the first wait. The earlier 1,556 ms stop had only a combined measurement, so we cannot assign that delay to either file.

A second trial used a plain Python process with no timer or display loop. Each write appended 64 bytes, flushed and called `fsync`. The slowest of 100 idle writes took 7.53 ms. After another temporary release build, four of 900 took over 200 ms. The slowest took 422.92 ms, including 422.78 ms in `fsync`. These delays coincided with several MiB of device writes. The counters cover the whole card and cannot identify the writer. Firmware flags remained clear and the boot log showed no matching storage errors.

In a separate test we paused for 250 ms before syncing either the solve or the settings, one at a time. Red digits appeared in 275–291 ms with the pause and 25–35 ms without it. All 15 simulated 1.234-second solves reopened as 1.23 seconds, including the single-sync cases. Skipping the settings write alone cannot prevent a slow solve save from delaying the display.

The storage path can stall independently of the timer. Waiting on the display thread makes the stall visible. The tests cannot distinguish filesystem activity from the card's internal behavior or establish a faulty card. They measure stop feedback on the spare board. Continuous redraw and the old physical screen need separate measurements.

### Moving the save off the display thread

We repeated the stop test with one ordered background writer. On the spare Pi 4, mock pad events described 1.234 seconds of solving. For each trial we checked the red digits, released both pads and checked the black digits on the 480×320 Xvfb display. The worker waited before the selected sync and still called the real `fsync` on the ext4 release drive. Each injected delay covered all three cases across the group — saving with a prefetched scramble, saving with a stored scramble and syncing the stored scramble position.

| Extra wait on one sync | Trials | Stop to red digits | Slowest release to black digits |
| --- | ---: | ---: | ---: |
| None | 8 | 9.84–26.09 ms | 12.69 ms |
| 250 ms | 9 | 9.21–21.08 ms | 13.21 ms |
| 1,544 ms | 3 | 8.93–16.99 ms | 11.51 ms |

Both frames arrived before the delayed sync finished in all 12 affected trials. All 20 solves reopened as 1.23 seconds and the file matched the expected times and scramble lines byte for byte. The display and storage now overlap. A red result confirms the captured time. Durability still depends on the write completing. Exit waits for the queue to drain.

These injected waits isolate the effect of a slow save. They cannot reproduce every side effect of a busy card or measure physical LCD response. The [blocked-write test](../../test_lab.py) holds each sync until the display responds, so a fast machine can also catch the original freeze.

## Physical comparison

The [assembled Pi 3B+ reference](2026-12-21-pi3-baseline.md) records the original MHS display path, touch controller, header pins and power observations.

Use the same Pi, storage, software, power supply and scripted input for each panel. Record panel ID, driver, SPI clock, framebuffer path and firmware flags. Film the input and pixels together, with frame rate recorded. Compare time to the first changed pixel and completed update across repeated trials, in both directions. Include an HDMI reference if available. A faster diagram or a higher desktop refresh rate alone does not identify the old Pi 4 panel bottleneck.

### Loose 3.5-inch screen on 23 December 2026

The blue 480×320 board has a 2×13 socket and an XPT2046 touch controller. The owner saw the original idle screen on the physical panel. The exact LCD silicon and board revision remain unknown. The Pi 4B Rev 1.1 ran the same Trixie kernel as above. The bundled [PiScreen overlay](https://github.com/raspberrypi/linux/blob/rpi-6.18.y/arch/arm/boot/dts/overlays/piscreen-overlay.dts) was loaded for this boot only. There was no desktop or framebuffer copier in the path. The repo's panel probe reported the following.

| Device | Driver | Configuration |
| --- | --- | --- |
| LCD on SPI0 CE0 | `fb_ili9486` | 480×320 RGB565, stride 960 bytes, rotation 90°, 24 MHz maximum, 30 fps requested |
| Touch on SPI0 CE1 | `ads7846` | 2 MHz maximum, input device registered, taps and calibration untested |

One full frame carries 2,457,600 bits. Even at 24 MHz the pixels alone need 102.4 ms. The [Pi 3B+ MHS setup](2026-12-21-pi3-baseline.md) allows 115 MHz, equivalent to 21.4 ms at its ceiling. These are configuration limits. The dismantled Pi 4's old driver settings and actual clock are unknown.

**What changed transfer cost.** The probe reused identical pixels from a verified idle capture. It timed the write through a forced framebuffer flush (`fsync`) on the Pi using a monotonic clock. Each of 15 rounds rotated the order of three methods. Only the last method restricted writes to the rectangle where the original 59.96 and 1:00.01 images differ, x 115–366 and y 126–178 inclusive. The rectangle touches 13 pages of 4 KiB. The harness never asked the timer to generate a solve.

| Method | Median | Range over 15 trials |
| --- | ---: | ---: |
| Full framebuffer write | 110.434 ms | 110.403–110.778 ms |
| Full memory-mapped copy | 110.654 ms | 110.637–112.350 ms |
| Memory-mapped digit rectangle | 19.921 ms | 19.905–40.264 ms |

An ordinary single-row write still sent a full frame in three checks. In the [kernel driver](https://github.com/raspberrypi/linux/blob/rpi-6.18.y/drivers/staging/fbtft/fbtft-core.c), a write marks every scan line for refresh. Memory-mapped writes let the driver use the first and last modified pages. Ten digit trials sent 54,742 bytes, or 57 full-width rows plus commands. Five sent 111,382 bytes, consistent with spanning 116 rows from the console cursor to the bottom of the digits. The wider transfers took about 40 ms.

**Scheduling matters.** Without an immediate flush, polling the SPI transmit counter gave a median of 142.57 ms to the full-frame byte threshold across 12 trials. Ten digit trials reached the expected byte count in a median of 54.35 ms. The other two crossed that threshold partway through a larger transfer, so their completion times are indeterminate. Counter thresholds do not measure the last pixel on the glass. Both probes ended with zero SPI errors and timeouts and `throttled=0x0`.

**Readback.** Full writes matched all 307,200 bytes immediately. Across nine later samples, 64 pixels changed in a blinking 8×8 block at x 0–7 and y 64–71, consistent with the active framebuffer console. Verify all pixels immediately and report later changes separately. No pixels are exempt from the reference comparison.

For the next comparison, keep the original Tk output and measure a copier that writes only changed rows. Preserve full updates for screen transitions. The numbers above exclude capture, conversion, input and LCD response. The current product has no new display path.

### Recorded Pi 4 comparison and core clock

The next test used the production Tk widget tree with mock GPIO and a disposable clock. A six-second solve generated 300 different 480×320 running frames at 20 ms intervals. Copying rows 126–178 from each frame over the first running frame reproduced every RGB565 image exactly. Each pass selected the latest due sample instead of building a queue. Both methods sent complete frames for transitions. The test read the Pi's framebuffer after each blocking flush, including any console cursor, and restored the original idle screen.

| Method | New running times in the first 6 s | Median running update through flush | Stop frame after the 6 s mark |
| --- | ---: | ---: | ---: |
| Full redraw | 28 | 259.09 ms | 375.56 ms |
| Mapped digit rows | 107 | 42.48 ms | 270.97 ms |

The counts exclude the initial 0.00 and any write that finished after the six-second mark. The flush medians include the last in-flight running write. The two captures align at the first running 0.00. These are sequential runs on the same Pi with a variable clock. They measure the recorded display path. A camera is still needed for visible response. The difference in counts cannot be attributed solely to the copy method.

**Why the same full frame sometimes took much longer.** A follow-up probe alternated identical full and digit updates with the same 24 MHz SPI limit. It sampled the VideoCore clock immediately after each framebuffer flush. No clock or power settings changed.

| Clock observed after flush | Samples per method | Median full redraw | Median mapped digit rows |
| --- | ---: | ---: | ---: |
| 500 MHz | 5 | 110.474 ms | 19.849 ms |
| 200 MHz | 19 | 276.034 ms | 49.494 ms |

Both paths took about 2.5 times as long in the lower clock group. The [SPI controller driver](https://github.com/raspberrypi/linux/blob/rpi-6.18.y/drivers/spi/spi-bcm2835.c) derives a divider from a cached clock rate. Raspberry Pi documents how [core frequency scaling affects peripherals](https://www.raspberrypi.com/documentation/computers/config_txt.html#overclocking-options). The association is consistent with clock scaling. This follow-up sampled after each transfer and did not measure SCLK or log the clock during the original video. Power flags stayed clear. Compare methods within each clock group before attributing a slowdown to the Pi model or changing clock settings.
