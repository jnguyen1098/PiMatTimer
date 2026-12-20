# Pad wiring and display connections

The [timer](../../timer.py) creates `Button(19)` and `Button(26)`. [GPIO Zero](https://gpiozero.readthedocs.io/en/stable/api_input.html#button) uses BCM numbers and enables internal pull-ups by default. Each normally open switch connects its input to ground when pressed.

```text
Pi header                         Pad contacts
pin 35  BCM19  ------------------o   o------ GND
pin 37  BCM26  ------------------o   o------ GND
```

This is the expected input circuit. Trace the leads to identify the physical left and right pads and the ground return. The power bank and rocker connections remain unverified.

## Display header

**BCM26 is physical pin 37.** Physical pin 26 selects the touch controller on the [documented MHS 3.5-inch display](https://www.lcdwiki.com/MHS-3.5inch_RPi_Display). Check the panel marking before applying this table.

| Physical header pin | MHS display function |
| --- | --- |
| 11 | Touch interrupt |
| 18 | LCD command or data select |
| 19, 21, 23 | SPI data to the panel, touch data back to the Pi, shared clock |
| 22 | Reset |
| 24, 26 | LCD select and touch select respectively |

## Harness checks

With power disconnected and switch leads unplugged from the board, check each switch pair for open circuit at rest and continuity when pressed. Pressing one pad should leave the other pair open.

For the redesign, allow each pad to unplug without desoldering. Route wires clear of springs and screw bosses. Trace the bank output, rocker terminals and Pi supply connector separately before preparing a power schematic. The bank's capacity in mAh does not establish its output current rating.
