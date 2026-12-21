# Original Pi 3B+ display and power observations on 21 December 2026

The assembled timer has two display stages. Tk draws on a 480×320 desktop. The `fbcp` process copies the desktop to a 480×320 SPI panel. The timer can request a redraw every 10 ms, while the panel driver requests a refresh about every 33 ms. A smooth desktop capture can still leave a visibly slow panel.

## What the original timer runs

The installed `timer.py` matches [ac72a0c](https://github.com/jnguyen1098/PiMatTimer/commit/ac72a0c166e5884f893a37dca79b86eec0ea5c2e) byte for byte. Git reported a change because the installed file is executable. Against the [screen comparison reference](../decisions.md#preserve-the-physical-timer) at `97e30a9`, removing trailing whitespace yields identical lines. Python's parsed syntax trees match across all 25 functions.

The seven fixed GIFs on the assembled timer match the fork at `6f698b7`. The original `imagegen.py` rewrites `cubelarge.gif` to reflect each scramble. Compare that image with identical moves. The installed scrambler checkout points to `cd07b70`, while the fork pins `1ce37d5`. We compared 36 installed files with the pinned package, including 31 Python and JavaScript files. All matched after normalizing line endings. The comparison excluded Git metadata and Python caches.

The desktop launcher enters the original checkout and runs `python3 timer.py`. This card runs 32-bit Raspbian 10 (armhf), Python 3.7.3, Tcl/Tk 8.6 and Node 10.24.0. The v1.0.0 installer requires Python 3.11 or newer. Neither a supported interpreter nor Xvfb was on the search path. Preserve this card as the hardware reference when trying a newer OS.

## Display path

| Stage | Observed configuration |
| --- | --- |
| Desktop | X11, 480×320, BCM2708 primary framebuffer at 32 bits per pixel |
| Copy | `fbcp` starts from `rc.local` and runs independently of the timer |
| Panel | `mhs35:rotate=90` overlay, `fb_ili9486` on SPI0 CE0, 480×320 at 16 bits per pixel |
| Transfer | Device tree requests 30 fps and allows up to 115 MHz SPI. Driver registration reported 33 fps and a 32 KiB buffer. |
| Touch | ADS7846 on SPI0 CE1 at up to 2 MHz. X11 uses Evdev with swapped axes and no axis inversion. |

A full-screen update contains 480 × 320 × 2 = 307,200 bytes of pixel data. Even at 115 MHz, 2,457,600 serial bits take 21.4 ms to send before commands, copies or scheduling. Partial updates can transfer fewer bytes. The configured clock and driver registration message do not measure the wire clock, visible refresh rate or touch latency.

### Header assignments

The live device tree provided the SPI and control signals. The original timer requests two GPIO Zero inputs. The [40-pin header reference](https://pinout.xyz/) maps each BCM number to its physical position.

| Function | BCM GPIO | Header pin |
| --- | ---: | ---: |
| SPI0 MOSI | 10 | 19 |
| SPI0 MISO | 9 | 21 |
| SPI0 clock | 11 | 23 |
| Display chip select (CE0) | 8 | 24 |
| Display data/command | 24 | 18 |
| Display reset, active low | 25 | 22 |
| Touch chip select (CE1) | 7 | 26 |
| Touch pen interrupt | 17 | 11 |
| First mat input | 19 | 35 |
| Second mat input | 26 | 37 |

**Physical pin 26 selects the touchscreen. The second mat input is BCM26 on physical pin 37.** Both mat lines read low as inputs with the application closed. That observation cannot establish pad polarity during use, switch contacts, ground returns or the battery wiring. Confirm those connections with power disconnected before building a replacement harness.

## Power at idle

With the timer closed and Xorg and `fbcp` running, the board spent 99.4% of a minute idle including I/O wait. We sampled `vcgencmd get_throttled` every two seconds, including both endpoints.

| Firmware result | Samples | Interpretation |
| --- | ---: | --- |
| `0x50005` | 3 | Undervoltage and throttling active, with earlier occurrences recorded |
| `0x50000` | 28 | Only the historical bits remained set |

The flags cleared to historical at 4 seconds, became active again at 48 seconds and returned to historical at 50 seconds. The first kernel warning appeared about 12 seconds into the boot. The log contained 23 low-voltage reports and 23 recoveries by minute 50, plus suppressed notifications. A search of that boot log found no MMC timeouts, ext4 error messages or I/O error messages.

The application can be closed when the fault occurs. These observations cannot locate the drop along the supply path or establish the cause of an earlier storage fault. See the [firmware bit definitions](https://www.raspberrypi.com/documentation/computers/os.html#get_throttled) and [power supply warnings](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#power-supply-warnings).

## Comparing panels

No release was installed and no solve was generated on this board. The [spare Pi 4 measurements](2026-12-20-pi4-baseline.md) cover software rendering and storage. For a physical comparison, first confirm stable power, then run the same disposable workload on one board with each panel. Record the overlay, SPI clock limit, copy process and power flags. Film the input and screen together. Measure the delay to the first changed pixel and to the completed frame separately. A discrepancy between a desktop capture and the camera helps isolate the panel path.
