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

Identify the checkout and Python interpreter used by the desktop launcher. An older installation can still point at the original checkout. From a terminal on the Pi desktop, run the same interpreter and script as the launcher and capture the full error. A plain SSH shell may lack the graphical session.

For installations made by this fork's [installer](../install.sh), run these commands from the checkout in the Pi desktop terminal.

```text
cat "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/timer.desktop"
git rev-parse --short HEAD
git submodule status
"${XDG_DATA_HOME:-$HOME/.local/share}/PiMatTimer/venv/bin/python" -B timer.py
```

| Error or symptom | What to check |
| --- | --- |
| Missing Python module | Compare the launcher interpreter with the installation environment. Check the named dependency there. |
| Tk cannot open a display | Launch from the active desktop session. The error by itself says nothing about LCD wiring. |
| GPIO initialization error | Check the Pi model, GPIO backend, permissions and whether another timer instance is running. |
| Starts manually but fails at login | Check desktop autostart, the launcher paths and which account owns the desktop session. |

## Slow display

Compare movement on the desktop with running digits, menu changes and the next scramble after a stop. Record the panel model, OS, driver, SPI clock, framebuffer copying and power flags with each result. An HDMI mode of 60 Hz does not establish the refresh rate of an SPI panel.

Use the same board, software and power source when comparing displays, with the driver appropriate to each panel. A video showing both a physical input and the visible response can reveal lag that a screenshot cannot. If both the board and panel changed, the comparison cannot isolate either one.

If the desktop is responsive, run a solve across the one-minute boundary and check the result in both history and export. Then test inspection and both release orders. A delayed redraw should never determine the saved time.
