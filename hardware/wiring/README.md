# Pads, display and power

**Physical pin 26 is touch select. The second pad uses BCM26 on physical pin 37.** Number from pin 1 on the Pi header. Check the orientation again from the mating side. Leave the working Pi 3 closed. Use this plan on the disconnected, loose parts.

## What is known

The [Pi 3 observations](../../docs/findings/2026-12-21-pi3-baseline.md) establish the active display and touch drivers. The [timer](../../timer.py) requests `Button(19)` and `Button(26)`. [GPIO Zero](https://gpiozero.readthedocs.io/en/stable/api_input.html#button) interprets these as BCM numbers and enables pull-ups. The expected switch circuit closes to ground when pressed. Both pads operated in the supervised trial. Neither software nor that trial identifies which physical pad is which, the exact ground returns or the rocker contacts.

```text
Original, from hardware observations and software

Pi 3B+ (40-pin header)                 MHS path, exact board revision unknown
  19 / BCM10 MOSI  ──────────────►  LCD and touch data in
  21 / BCM9  MISO  ◄──────────────  Touch data out
  23 / BCM11 SCLK  ──────────────►  Shared clock
  24 / BCM8  CE0   ──────────────►  LCD select       fb_ili9486
  18 / BCM24 D/C   ──────────────►  LCD command/data
  22 / BCM25 RST   ──────────────►  LCD reset
  26 / BCM7  CE1   ──────────────►  Touch select     ADS7846 driver
  11 / BCM17 IRQ   ◄──────────────  Pen interrupt

  35 / BCM19       ─── ? ───o/ o─── ? ─── GND    First switch, expected NO
  37 / BCM26       ─── ? ───o/ o─── ? ─── GND    Second switch, expected NO

Bank output  ? ..... lead / rocker path unknown ..... ?  Pi power input
```

For the [MHS3528 reference board](https://www.lcdwiki.com/MHS-3.5inch_RPi_Display), header pins 1 and 17 carry 3.3 V, 2 and 4 carry 5 V, and 6, 9, 14, 20 and 25 are ground. The vendor lists the remaining pins through 26 as unused apart from the signals above. Do not jumper power from this description. Check the actual panel and its connector footprint. A longer socket can cover the proposed pad connections even when no signal conflicts.

## Removable harness for the Pi 4

This is a proposed pin assignment. **A and B identify inputs.** Map them to the physical sides during the continuity test. Each switch travels with its own two-wire lead. Keep the board-side wiring anchored when a pad comes out.

```text
Board side                        Unplug here              Pad side
35 BCM19 ────A signal──────────── JA 1 ║ 1 ────────────────o
34 GND   ────A return──────────── JA 2 ║ 2 ────────────────o  A normally open

37 BCM26 ────B signal──────────── JB 1 ║ 1 ────────────────o
39 GND   ────B return──────────── JB 2 ║ 2 ────────────────o  B normally open
```

Use two polarized, latching, two-circuit wire pairs. Prefer compatible parts already on hand. An example is [JST SM](https://www.jst-mfg.com/product/index.php?lang=2&series=238) with SMP-02V-BC socket contacts on the board lead and SMR-02V-B pin contacts on the pad lead. These are **housing** numbers. Match the contacts and insulation diameter to the wire using the [manufacturer's drawings](https://www.jst-mfg.com/product/pdf/eng/eSM.pdf). A 26 AWG stranded pair with compatible insulation is a design choice. Keep the same signal/return order at both connectors. Label both halves A or B. A latch prevents reversal, but identical pairs can still be interchanged. Never use the pad connector family for battery power.

* **Placement.** Park each mated pair in its pad bay with the catch accessible from the service cover. Reserve an initial 32 × 12 × 12 mm for each housing pair, plus a straight 15 mm release path and room for fingers. These are trial targets. Check against the actual assembled latch, wires and grip. The original [9.47 mm cable throat](../cad/) is too low for that reserved volume. Run only the wire pairs through the electronics section.
* **Retention.** Clamp the insulated pair on the fixed side before the connector. Anchor the pad-side sleeve outside the switch and spring sweep. Round the crossing edges and protect the sleeve from abrasion. Keep all tensile loads off the GPIO contacts and switch solder joints. No spring, screw, cover lip or hot component should touch the loop.
* **Slack.** Lay string along the protected route with the cover at its service position. Add a loose 30 mm loop per lead as a starting target. Close the cover and cycle both pads through full travel, then lift the cover and unplug one pair at a time by the housings. Reject a tight loop, a loop entering the mechanism, a trapped latch or a lead that has to carry the cover.

### Disconnected continuity test

Remove all supply and peripheral connections. Unplug the harness from the Pi and panel before using the meter. Check both switch pairs separately, then repeat at the disconnected board end with the intermediate plugs mated. A closed reading should approximate the shorted probe reading.

| Pressed | A 1 to 2 | B 1 to 2 |
| --- | --- | --- |
| Neither | open | open |
| A only | closed | open |
| B only | open | closed |
| Both | closed | closed |

Wiggle each plug and repeat. Check signal-to-signal isolation with both switches released. Verify each wire end to end and isolation from power rails and adjacent contacts before connecting anything. The two proposed [ground pins](https://pinout.xyz/pinout/ground) are common **on the Pi**. This is why the disconnected test matters. For three-terminal switches identify COM and NO by continuity. Do not assume lug position or wire colour.

The [first Pi 4 build](../../docs/assembly.md#first-pi-4-build) had one unreliable pad after closure. Repeat this table with the pad cap, damping, springs and cover fitted before reconnecting electronics. A change after fitting the cap warrants checking travel and interference. A change when the leads move warrants checking terminations. Either symptom needs a repeatable result before assigning a cause.

## Power remains unqualified

[The Pi 4B supply recommendation](https://pip-assets.raspberrypi.com/categories/1261-transitioning/documents/RP-003475-WP-1-Transitioning%2520from%2520Pi%25203%2520to%2520Pi%25204.pdf) is 5 V class, 3 A over USB-C. The 3B+ reference is 2.5 A. The listed MHS3528 panel draws 0.16 A at 5 V (0.8 W). Count a header-powered panel once **within** the whole system load. The 3 A supply recommendation is not a measurement of what the bare Pi draws. Neither battery capacity in mAh nor a higher-voltage fast-charge rating establishes continuous 5 V output.

| Link to verify before using battery power | Evidence needed | Installed result |
| --- | --- | --- |
| Bank | Exact port, continuous 5 V rating with other ports in use and low-load cutoff behaviour | Unknown |
| Plug and lead | Correct USB-C lead, supported current, seated fit, no damaged contacts and voltage drop at actual load | Unknown |
| Rocker | Exact part and DC rating, isolated contact map for each position, whether it switches load, enable or something else | Unknown |
| Panel and peripherals | Actual model and load with backlight, touch and real startup peak | Unknown |
| Whole path | Stable operation through cold boot, redraws, solves and restart, with no new power flags | Pi 3 showed intermittent low voltage even at idle. Pi 4 battery path untested. |

For a series switch, every current-carrying contact and conductor must support the intended DC load. For a control input, follow the bank manufacturer's circuit. Do not guess the topology, bypass the battery protection or open the bank. Keep power on the normal Pi supply connector. If the path is unknown, use a known-good rated supply on the loose board for the bench test and leave battery operation pending.

Compare one change at a time. Keep the board, panel, workload and state of charge fixed. Compare a known-good supply with the intended power path, then change only the detachable lead where possible. Check flags before and after each trial. A history bit persists until reboot. [Raspberry Pi documents](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#power-supply-warnings) a nominal 4.63 V low-voltage threshold with tolerance. A warning identifies a supply problem at the board. It cannot isolate bank, cable or switch.

**Shutdown first.** Finish the solve and use the wired timer's **Shutdown** control or the desktop shutdown action. Confirm the OS completed power-off. A white or black display, a closed timer window and lost Wi-Fi are unreliable indicators. If the command fails, leave power connected and resolve it. Once shutdown completes, disconnect power before removing the card or unplugging a harness.
