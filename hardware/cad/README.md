# Pi 4 enclosure design

This directory holds editable revisions of the [original Pi 3B+ enclosure](../original/). Pi 4 fit has not been verified. No revised CAD is available yet.

Use the mounting holes to align the board drawings in the [Raspberry Pi 3 to 4 transition guide](https://pip-assets.raspberrypi.com/categories/1261-transitioning/documents/RP-003475-WP-1-Transitioning%2520from%2520Pi%25203%2520to%2520Pi%25204.pdf). Compare the assembled stack with plugs installed before choosing which section of the shell to change.

| Interface | Check in the model and on the bench |
| --- | --- |
| Board and case | Standoff height, underside clearance, swapped USB and Ethernet positions and both micro-HDMI sockets |
| Power | USB-C plug body, strain relief and cable bend with the lid seated |
| Touchscreen | Actual PCB outline, header height, bezel overlap and touch access at each edge |
| Pads | Full switch travel, spring clearance and a path for [detachable leads](../wiring/) |
| Service access | Card removal, visible status LEDs and slack to disconnect the lid |

Record the board revision, panel, units and source of each measured dimension with the design. Export a small [fit section](../prints/) before the full enclosure.
