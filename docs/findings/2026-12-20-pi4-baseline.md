# Pi 4 software baseline on 20 December 2026

**24 December update.** With [normal clock scaling on v1.1.0](#release-check-on-24-december-2026), prioritizing the digits cut median time to the first red transfer from 203 to 67 ms. The comparison measures driver completion. The original interface and normal startup are unchanged.

**Attached Pi 4 display, 23 December.** On the same Pi 4 and 24 MHz SPI connection, sending only changed rows and prioritizing the digits raised the median from 7.60 to 32.95 distinct running readings/s. The driver finished sending the first red digits in 55.2 ms instead of 204.9 ms. See the [final paired check](#final-paired-check), [one-boot clock comparison](#one-boot-at-a-steady-peripheral-clock) and [reversible demo](../development.md#time-a-live-pi-4-lcd). Normal startup continues to use the original display path.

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

This first probe excluded capture, conversion, input and LCD response. The [live test](#live-timer-on-the-spare-pi-4b-23-december-2026) below added a copier that detects changed rows from the original Tk output.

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

## Live timer on the spare Pi 4B, 23 December 2026

The same Pi 4 delivered over three times as many distinct running readouts by changing how Tk reaches the SPI panel. That points to data transfer as a bottleneck on this assembly. It cannot assign the difference between the two original builds to the Pi model. Those builds used different panels and their old driver settings are unknown.

### Method

The [explicit LCD benchmark](../development.md#time-a-live-pi-4-lcd) used a 480×320 X server, the real Tk timer, a monotonic clock, mock GPIO callbacks and one fresh disposable history per trial on ext4. It sent pixels to the attached `fb_ili9486` via SPI0 CE0 with the same 24 MHz limit. The worker captures the newest available frame after finishing the previous one. There is no queue of old readouts. All three methods use the same RGB565 conversion, mapping, blocking flush and instrumentation. Identical source frames cost no SPI writes.

Each block ran full, one band, center first, center first, one band, full. Four blocks gave eight nominal four-second solves per method. The order was fixed. Each run started from an empty history. The measurement archive was `cec4e425e8b0db33e535ce5f231d3c4e4281563193b4f0c8989b935048711ac9`. The subsequent callback cleanup and live preview command have a different source digest. The early four-solve pilot and an aborted test during development are excluded. The aborted run exposed a window retained for garbage collection on a worker thread. The teardown regression test now checks for immediate release on the Tk thread.

The measure of stop feedback starts just before the second mock pad event. The first red flush contains the result. Completion covers all changed regions of the same captured frame. Neither endpoint measures light from the LCD. The benchmark holds each pad state until delivery. A very brief state can be superseded before the worker captures it. Solve timing comes from the input timestamps regardless of screen speed.

### Normal clock scaling

| Method | Distinct running updates, total | Updates/s, min–max | Median bytes per running flush | 95th percentile update gap | Median first red | Median complete stop |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 234 | 6.25–8.00 | 307,222 | 230.6 ms | 289.9 ms | 289.9 ms |
| One band | 775 | 17.22–31.01 | 54,742 | 80.9 ms | 193.8 ms | 193.8 ms |
| Center first | 773 | 16.99–31.00 | 54,742 | 80.8 ms | 77.3 ms | 182.3 ms |

Only changed running digits captured and flushed between the start and stop edges count. Gaps are pooled within runs. Stop times are medians over solves. In the center-first condition the slowest first red was 139.4 ms and the slowest complete stop was 298.5 ms. The median time to observe the stopped software state was 16.4 ms. All 24 saved results were within half a hundredth of the independently measured event intervals.

Both partial methods send the same rows while the numbers are moving. They differ at the transition. For this layout, the scramble, timer and controls change in separate strips. The center strip covers 53 rows. Sending it first avoids waiting for a single 302-row span. All changed strips finish before the next frame. Fewer updates can still mean lower CPU usage. In this instrumented run, process CPU time divided by elapsed time was a median 29% of one core with full redraws and 45% with center first. That includes the test loop, omits other processes and cannot predict battery life.

Clock samples ranged from 233 to 500 MHz. The runs grouped near 17 and 31 updates/s on the faster path. A mid-range average hides that variation. The kernel can send extra rows when the console cursor changes outside the digit area. In 135 of the 773 center-first running flushes the measured delta was 111,382 bytes. That matches the larger transfer seen in the earlier control. All measurements retain these outliers. The 23 unmasked Tk comparisons run on an isolated display that has no framebuffer console. The Pi had clear power flags before and after every trial and reported no SPI errors or timeouts. Sampled board temperatures ranged from 60.4 to 63.8 °C.

### Comparing runs at similar sampled clocks

The forward and reverse positions in each block did not get an equal mix of clock rates. Four runs of **each** method had every core sample between 490 and 510 MHz. Comparing those four per method gives the following medians.

| Method | Running updates/s | First red | Complete stop | 95th percentile gap between updates |
| --- | ---: | ---: | ---: | ---: |
| Full | 8.00 | 238.4 ms | 238.4 ms | 124.9 ms |
| One band | 30.87 | 145.9 ms | 145.9 ms | 49.5 ms |
| Center first | 30.99 | 51.9 ms | 125.7 ms | 49.4 ms |

In the other four center-first runs every sample between the start and release of the stopped result was below 350 MHz. Median cadence was 17.36 updates/s and the median first red took 113.6 ms. The four remaining full runs mixed frequencies so they do not supply a matching low-clock control. Grouping by observed clocks helps interpret the data. The samples are roughly a quarter second apart and cannot establish the clock during every transfer.

### One boot at a steady peripheral clock

A [one-time boot](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#fail-safe-os-updates-tryboot) with [`core_freq_fixed=1`](https://www.raspberrypi.com/documentation/computers/config_txt.html#overclocking-options) held the VideoCore clock at its normal 500 MHz on this board. The temporary config was removed before benchmarking. The normal boot file retained its original hash and `force_turbo` stayed off. Every one of the 452 clock samples rounded to 500 MHz. The same panel, 24 MHz SPI limit, measurement archive and four-block procedure were used on both boots.

| Method | Distinct running updates, total | Updates/s, min–max | Median updates/s | 95th percentile update gap | Median first red | Median complete stop |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 248 | 7.24–8.00 | 7.87 | 134.6 ms | 237.0 ms | 237.0 ms |
| One band | 934 | 27.23–30.98 | 29.46 | 52.4 ms | 154.1 ms | 154.1 ms |
| Center first | 929 | 27.18–30.98 | 28.99 | 52.4 ms | 58.8 ms | 124.1 ms |

At the same clock, the median full flush sent 307,222 bytes in 111.1 ms. The median center-first running flush sent 54,742 bytes in 20.1 ms. Across the eight center-first solves, the worst gap between distinct completed running times was 55.2 ms and the slowest first red was 67.8 ms. Every saved time in both sets of 24 solves agreed with the event interval to within half a hundredth. The configured SPI limit is an upper bound. No external instrument measured the clock wire.

The steady clock mostly lifted the **floor** for the faster methods. Some normal-boot runs already matched or exceeded this cadence. Conditions differed across boots and the test covered one board. Keep scaling enabled by default. On this boot process CPU time was a median 29% of one core for full and 49% for center first. Sampled temperatures ranged from 62.3 to 65.2 °C. The firmware reported no power warnings and the SPI device recorded no errors or timeouts. This Pi exposes no usable whole-board current measurement in the available sensors. Temperature, CPU time and clear warning flags cannot establish energy per solve or battery runtime. A matched power measurement is still needed before recommending a fixed clock in a portable build.

The stop measurement did not cover every transition. Four of the eight center-first runs began an update with black digits after the second pad press, then showed green 252–281 ms after that press. The next experiment isolates how Tk wakes the display worker.

### Green feedback and CPU time

A new regression test reproduced the stale black capture in the first idle drawing pass. A second set of 40 short solves on the steady-clock boot varied only the notification schedule. In ten trials per schedule, immediate notification during the idle pass woke on black three times. Each of the other schedules yielded to the event loop first. None of those 30 trials woke on black. The selected schedule lets idle drawing run and asks Tk to notify the display worker on a subsequent timer turn, with a 1 ms minimum delay. Only the optional mirror uses this notification. It adds no sleep to pad handling. This gives the X server time to apply the paint without guaranteeing that every possible capture is atomic.

The new scan-line comparison retains the previous RGB bytes and checks whole rows for differences. Both implementations emitted the same offsets and pixel checksums for the walkthrough, a series of running times and an idle control. A follow-up on the attached LCD compared the two center-first implementations in opposite orders, eight four-second trials each. Both used the deferred wake.

| Comparison | Completed running updates | Median updates/s | Median process CPU per update | Worst first green |
| --- | ---: | ---: | ---: | ---: |
| Pillow difference image | 934 | 29.12 | 19.43 ms | 58.5 ms |
| RGB rows | 967 | 30.36 | 17.59 ms | 57.3 ms |

The CPU column divides process time over the whole exercise, including transitions, by the distinct running updates in that trial. It includes instrumentation. The lower CPU time per update is useful on this Pi even though the absolute time on the SPI bus still dominates. No trial in this group needed a second capture to show green.

### Retest with deferred wake and RGB row comparison

The same four-block experiment with `5513fc5` (test bundle `590401ca9370287dbe0de5321e2026aa2ed225155e1e42b4e3a551f1a6b94be8`) gave eight four-second solves per method. All 440 samples rounded to 500 MHz. These results supersede the earlier numbers for this implementation at a steady clock. The earlier archive still supplies the matched comparison of clock settings.

| Method | Completed running updates | Median updates/s | Median first green | Median first red | Median complete stop | 95th percentile update gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 250 | 7.87 | 127.2 ms | 182.8 ms | 182.8 ms | 131.5 ms |
| One band | 966 | 30.36 | 124.5 ms | 146.1 ms | 146.1 ms | 51.6 ms |
| Center first | 960 | 30.11 | 32.2 ms | 61.6 ms | 126.7 ms | 51.6 ms |

Center-first time to green never exceeded 54.9 ms. Time to red ranged from 40.8 to 95.7 ms. The median center-first running transfer carried 54,742 bytes in 20.2 ms, compared with 307,222 bytes in 111.2 ms for a full redraw. One of 952 center-first intervals exceeded 100 ms. It took 134.0 ms, with an SPI counter delta of 333,270 bytes and 122.7 ms in the flush. Other writers can contribute to the counters. The cause of that individual stall is undetermined. Changing the timing of drawing also changes where a four-second stop falls relative to a transfer. The median red delay is not a bound.

Each saved result agreed with the measured interval to within half a hundredth. No power or SPI faults were reported. Sampled temperatures spanned 64.8–67.2 °C. The median ratio of process CPU time to elapsed time was 31% of one core for full redraws and 48% for center first.

### Screen fidelity and browser control

The live preview exercised both simulated pads, a stop, settings, reset and exit over the SSH tunnel. Comparing the browser image converted to RGB565 with display memory at each of five stable states found 64 differing pixels at x 0–7, y 64–71. Ending the preview restored the prior buffer byte for byte.

A separate pass mirrored the full 23-step historical walkthrough on the LCD with the test clock and simulated inputs. All 23 software images matched the original Tk frames, including minute rollover, averages, menus, inspection and puzzle sizes. Four framebuffer readbacks matched all 153,600 intended pixels. In the other 19, all differences fell within the same 8×8 area. The active virtual console was `tty1` and framebuffer cursor blinking was enabled. This is consistent with a console cursor. Nothing was masked and no console settings changed. The walkthrough checks stable frames, while the live timed trials measure transfer latency. Neither verifies the LCD scanout, touch calibration or real pad wiring.

### Why the worker still finishes one update at a time

An experimental second worker prepared the next copy during an SPI transfer. Starting immediately made the median age of a running image at the end of its flush about 50 ms, compared with 28 ms on the serial path in that pilot. A follow-up timed preparation using the fastest of the last four small transfers. The experiment rotated four methods through the same eight solve lengths from 1.47 to 3.42 seconds on the steady-clock Pi 4.

| Start preparing next frame | Median updates/s | Median of trial median frame ages | Median green | Median red | Median process CPU as % of one core |
| --- | ---: | ---: | ---: | ---: | ---: |
| After the last flush | 30.8 | 26.0 ms | 32.3 ms | 68.5 ms | 44% |
| 2 ms early | 33.8 | 30.7 ms | 36.0 ms | 61.6 ms | 50% |
| 4 ms early | 36.2 | 28.9 ms | 38.4 ms | 59.7 ms | 49% |
| 7 ms early | 38.1 | 30.8 ms | 38.3 ms | 60.6 ms | 51% |

Age runs from the start of capture to the completed flush. The faster cadence did not consistently make feedback earlier. In a separate software model with a 50 ms delay per 53-row copy, seven milliseconds of overlap improved the median from 17.0 to 18.9 updates/s but changed median stop feedback from 96.0 to 100.8 ms. The model uses sleeps in place of SPI and supplies no physical low-clock evidence. Keep the single worker for fresher frames, lower complexity and less CPU demand on the measured board.

### Retest with console correction

When a console shares the panel, its cursor can change pixels independently of Tk. The mirror now keeps the exact RGB565 bytes it last sent. After sending the changes and on idle checks (roughly every 100 ms), it compares against the mapped framebuffer and restores the differing rows once per pass. It never hides a region from the comparison or changes the console. Another writer can still draw between checks.

In a pilot with eight solves per condition, enabling correction added 157 writes, each spanning rows 64–71. The median cost of one correction was 3.3 ms. The median running rates were 30.3 updates/s without correction and 32.2 with it. This small sample cannot establish a speed benefit from extra work. Correction is for fidelity.

At `7faa8b6` (bundle `b767c19177929728270e6be74a8bd5a933cb271978df77318d2078ad2dc21c38`), all **23 of 23** software frames matched the historical reference and all **23 of 23** settled panel memory reads matched their expected RGB565 pixels, without a mask. A separate test ran the wired entry point with mock GPIO, a disposable history and no network export. It saved one 1.98 s result and restored the prior screen on exit. One sample at green still caught the 8×8 cursor. A momentary match does not guarantee a permanently cursor-free display.

The table below supersedes the earlier steady-clock figures for the updated display code. The four blocks used the same method order and duration as before. These are eight timed solves per method. The gaps pool intervals between distinct completed readings within each solve. Each complete stop includes any correction for that update.

| Method | Running readings | Median updates/s | Median first green | Median first red | Median complete stop | 95th percentile gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 240 | 7.50 | 124.6 ms | 156.3 ms | 163.4 ms | 137.5 ms |
| One band | 1,015 | 31.86 | 120.2 ms | 148.8 ms | 155.3 ms | 37.1 ms |
| Center first | 1,017 | 31.84 | 29.8 ms | 51.6 ms | 121.7 ms | 36.8 ms |

The one-band control matters. It matched the running cadence but still delayed the color changes. Sending the center first moved the green and red digits forward while letting the other strips finish afterward. The digits and every other pixel come from Tk. The clock and saved result still follow the pad events.

The median full running transfer sent 307,222 bytes in 111.3 ms. Center first sent 54,742 bytes in 20.0 ms. The worst of its 1,009 within-solve gaps was 53.3 ms, and the slowest first red took 73.6 ms. The test counted none of the 175 center-first corrections as new readings. All 440 clock samples rounded to 500 MHz. All 24 saves matched their event intervals to within half a hundredth. The firmware and SPI checks stayed clear. Samples ranged from 64.8 to 67.2 °C. Median process CPU usage rose from 34% of one core for full redraws to 52% for center first.

A separate 75.12 s solve widened only the measurement crop to include longer times. It gave 2,242 distinct readings (29.84/s), a 51.4 ms 95th percentile gap and a 54.4 ms maximum. The last reading before one minute and the next finished 31.7 ms apart. First red took 84.3 ms. This longer trial is excluded from the table.

The offline recording saved 255 reads after individual flushes in two separate five-second solves. All 47 differences from the expected bytes fell within x 0–7, y 64–71. After each of the 49 repair writes the recorded image was exact. Reconstructing RGB565 from each of the two browser canvases matched all 255 readback hashes. Watching this replay shows what was in display memory, including transient cursor edits. Camera measurements would be needed for panel scanout, tearing and touch latency.

The live browser retest used the same disposable timer for both the browser and the LCD. Simulated pads, the gear, reset and exit worked. Armed, stopped, menu and reset readings matched exactly. One idle read caught 64 cursor pixels. After exit a later read differed from the original console by eight pixels on the last cursor row.

### Stops at different points during a redraw

A four-second solve can end at a favorable point in a transfer. At `4ef6d70` we varied the target duration from 2,103 to 4,706 ms in 137 ms steps, shuffled the 20 targets with Python's `random.Random(2392)`, and alternated which method went first within each pair. The same live benchmark and fixed clock produced the following observations.

| Method | Median readings/s | Median first green | Median first red | 95th percentile first red | Median complete stop |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full | 7.60 | 126.6 ms | 203.0 ms | 255.8 ms | 211.4 ms |
| Center first | 32.64 | 34.7 ms | 57.3 ms | 76.8 ms | 126.5 ms |

The green and red digits arrived earlier in all 20 pairs. The median paired improvement for red was 141.9 ms. With center first the rest of the stopped screen finished earlier in 17 of 20 pairs. In the three exceptions the largest penalty was 16.1 ms. One of 2,157 gaps between center-first running readouts exceeded 100 ms. During that 145.9 ms gap the application requested an eight-row correction. Its flush took 110.6 ms while the device counter advanced by 303,574 bytes. The counters cannot assign every byte to a specific writer. Power flags, SPI errors and timeouts stayed clear.

### Distinguishing a requested pad action from the timer input

One pair exposed a measurement limit. The harness requested the second release and press 3,614.993 ms apart. A 3.62 s save would require at least 3,615.000 ms between the timestamps consumed by the timer, a difference of just 7 microseconds. That run recorded the requests only. The exact received interval cannot be reconstructed.

A follow-up observed the timestamps leaving the pad event queue. In 12 trials near that boundary, the received interval minus the requested interval ranged from −14.1 to +65.6 microseconds. Each saved solve reopened with the time expected from the received events. The [benchmark](../../panel_lab.py) now keeps both measurements, checks for missing or out-of-order inputs, and compares the result, Tk label and reloaded solve against the rounded interval after timing has finished.

### Final paired check

The same 20 pairs at `9629bad` used the new input check and the same renderer (source bundle `c0110bedd11ab386ec3be07ec396d04614b6c27b89440384946ad339d2e8c3aa`). The second mock release starts the solve. The next second press stops it. Each of the 40 intervals rounded to the same hundredth as the timer, the Tk label and the reopened file. The interval at the queue differed from the request interval by −18.6 to +106.0 microseconds. All 643 clock samples rounded to 500 MHz at the unchanged 24 MHz SPI limit.

| Median per method, 20 solves | Full redraw | Changed rows, digits first |
| --- | ---: | ---: |
| Distinct running readings per second | 7.60 | 32.95 |
| Bytes per running transfer | 307,222 | 54,742 |
| Running flush | 111.2 ms | 20.0 ms |
| First green | 126.6 ms | 32.2 ms |
| First red | 204.9 ms | 55.2 ms |
| Complete stopped frame | 212.7 ms | 123.1 ms |
| Process CPU as a share of one core | 28.9% | 47.5% |

Transfer medians pool the running updates. The other medians use the 20 trials per method. The center-first path finished the red digits earlier in all 20 pairs, with a median paired saving of 147.4 ms. Its 95th percentile for first red was 74.0 ms, compared with 269.6 ms for full redraws. The whole frame finished earlier in 19 pairs. The one exception took 6.4 ms longer. The 95th percentile gap between running readouts dropped from 137.5 to 36.8 ms. No center-first gap in this repeat exceeded 54.6 ms. The earlier outlier still matters. Sampled temperatures were 64.3–66.2 °C. All power and SPI checks were clear.

Transfer cost explains much of the lag on this board. The median time to observe the stopped Tk state was similar at 13.3 ms with full redraws and 14.9 ms with changed rows. Every method uses the same app and saves. A camera and real wired pads are needed to establish end-to-end response. A power meter is needed to compare energy consumption before choosing a permanent clock policy.

The final walkthrough again matched all 23 historical Tk frames. Each of the 23 settled display-memory reads matched the whole corresponding RGB565 image and its hash. The check included minute rollover, inspection, menu navigation, averages and every puzzle size. It did not mask the cursor. The timing checks use simulated pad edges. Real pads, touch and panel choice remain separate physical checks.

**How to try it.** With this driver already active on the spare board and the pad leads disconnected, run `py manage.py panel live` from the development checkout. Use F and J in the [local preview](http://127.0.0.1:18766/). **End preview** stops the mirror and restores the prior framebuffer. Use `py manage.py panel record` for an offline side-by-side replay. The [developer guide](../development.md#time-a-live-pi-4-lcd) distinguishes these tests from real wired use. No display driver, boot option or launch mode is installed by these commands. Keep normal clock scaling for now.

### Release check on 24 December 2026

The spare Pi 4B ran [v1.1.0](https://github.com/jnguyen1098/PiMatTimer/releases/tag/v1.1.0) (`0aa13d9`) on both boots. The first held the peripheral clock at 500 MHz for one boot. The second restored normal scaling with the original boot configuration and the same temporary PiScreen overlay. Both used `fb_ili9486` at 480×320, RGB565, rotation 90 and a 24 MHz SPI limit. Each boot had six trials per method, reversing the order on alternate passes. Each trial ran the Tk timer for about four seconds with simulated pads and a disposable history.

| Peripheral clock | Redraw method | Readings/s | First green | First red | Complete stop |
| --- | --- | ---: | ---: | ---: | ---: |
| Normal scaling | Full frame | 7.25 | 128 ms | 203 ms | 212 ms |
| Normal scaling | One changed band | 30.84 | 125 ms | 195 ms | 203 ms |
| Normal scaling | Changed rows, digits first | 26.48 | 33 ms | 67 ms | 150 ms |
| Fixed at 500 MHz | Full frame | 7.50 | 127 ms | 165 ms | 166 ms |
| Fixed at 500 MHz | One changed band | 32.58 | 122 ms | 152 ms | 152 ms |
| Fixed at 500 MHz | Changed rows, digits first | 31.86 | 32 ms | 61 ms | 132 ms |

The table gives medians over solves. Readings count distinct running times sent to the driver. Delays run from the second mock pad press through the corresponding flush. The digits-first path beat full redraws on all four measures in every pair. A single changed band also sped up counting but still sent a large region when the colors changed. On normal scaling, the median time to observe the stopped Tk state was 17.2 ms for full redraws and 16.0 ms for digits first. The typical running transfer shrank from 307,222 to 54,742 bytes.

The normal-clock median hides two groups. The three digits-first trials sampled near 500 MHz while counting delivered 33.7–34.2 readings/s. The other three sampled near 267–300 MHz and delivered 19.0–19.2. The samples show an association. Separate boots and a small sample cannot isolate the clock's effect on latency or battery life. Temperatures ranged from 60.9 to 66.2 °C across the two boots. Power flags stayed clear.

All 36 results matched the rounded input intervals, Tk labels and reopened histories. After the normal boot all 23 historical screens matched in Tk and in settled RGB565 framebuffer reads, including eight frames where the renderer issued a correction. No pixels were masked. A termination signal and a separate injected error after a real transfer each preserved the solve and restored all 307,200 original bytes at the final flush. Later idle reads could differ by eight pixels at row 71, consistent with the blinking console cursor observed before the tests. Physical touch alignment and visible response still need hands-on checks.
