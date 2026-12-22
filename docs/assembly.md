# Assembly reference

The [original PiMat enclosure](../hardware/original/) was designed around a Raspberry Pi 3B+ and a specific power bank. For the physical assembly sequence, see the [designer's video](https://www.youtube.com/watch?v=LZwOhX_NJJk). The Pi 4 version is still in design.

## What is actually in the two builds

| Item | Evidence | Still unknown |
| --- | --- | --- |
| Assembled Pi 3B+ | 480 × 320 desktop and MHS SPI configuration, working display, touch menu and both pads in a supervised [temporary run](findings/2026-12-21-armhf-rehearsal.md) | Printed panel ID and revision, physical left/right assignment, ground pins, fasteners and clearances |
| Original supply | Intermittent [undervoltage at idle](findings/2026-12-21-pi3-baseline.md), even with the timer closed | Bank label and 5 V rating, cable, rocker type, DC rating, contact map and cause of the drop |
| Dismantled Pi 4 timer | [2023 build photos and observations](#first-pi-4-build) document interference and a pad fault. The owner also reports slower visible updates | Which panel, cables and prints remain, exact clearance, physical response and cause of lag |
| Separate development board | Raspberry Pi 4B Rev 1.1, headless test setup, [application and storage measurements](findings/2026-12-20-pi4-baseline.md) | Physical screen, pad harness and battery performance |

Treat the development board and the dismantled timer as separate evidence until their parts can be matched. Keep the assembled Pi 3 closed. With power off, one photo per side of the loose board and panel next to a scale, plus an outside view of each visible label, gives the most information with the least disturbance. Record hidden markings as unknown. There is no need to disturb the Pi 3 for those views.

For the loose Pi 4, photograph the power lead fully seated with the far end disconnected and note the first contact on any surviving case piece. Record the direction the cover opens and which wires cross that parting line. Include the bank's output line for the exact port and the switch's DC marking only if visible from outside. Do not remove a working panel for identification.

## First Pi 4 build

The builder's [14 August 2023 Pi 4 report](https://github.com/mrusse/PiMatTimer/discussions/4) describes interference across **both ends of the board**. The USB and Ethernet end crowded the microSD side. Removing material at the card end left the board angled and the retaining tabs no longer lined up. The builder also observed the pointer jumping to the top of the display and a pad that worked outside the case and failed inside it. The builder used Glorious Panda switches and added damping to the pads. The rocker was still unwired. The last photo shows the blue USB pair in the side opening, two spring positions and the damping on the underside of the cap. The final wiring and present inventory remain unknown.

Those observations support testing the **whole stack** as the lid comes down. They do not identify a panel revision, prove that bezel pressure caused the pointer movement, or explain slow refresh. Keep false touches, delayed image updates and intermittent pad inputs separate when recording results.

See the [checks for the original failure modes](../hardware/prints/#reproduce-the-2023-failure-modes) before fitting a display or closing a case.

## Before opening an existing timer

If the OS responds, shut it down cleanly. Disconnect power before moving the card or any wiring. Photograph the display header orientation, rocker terminals, power cable and both pad leads before disconnecting them. Label the leads by side.

## Original parts

The [designer's bill of materials](https://docs.google.com/spreadsheets/d/14nu7OaqE92hVwa61mAZwDTRqMXLVLcor6Ld1vMbahfw/edit#gid=0) lists the following. Match the parts in hand to the enclosure before printing.

| Assembly | Reference parts | What to match |
| --- | --- | --- |
| Computer and display | Pi 3B+ and 3.5-inch touch panel | Board outline, display revision, header alignment and installed height |
| Power | Charmast 10,000 mAh bank and rocker switch | Bank dimensions, connector, cable path and output rating |
| Pads | Two Cherry-style keyboard switches, four additional switch springs and jumper wires | Pad travel and independent switch operation |
| Case | Four M3 screws and nuts | The designer used M3 × 8 mm case screws. Keep them out of the smaller Pi mounting holes |

## Bring-up sequence

1. With power off, check [switch continuity and header numbering](../hardware/wiring/). Confirm the rocker and supply wiring independently before connecting power.
2. Fit the board and panel without forcing the connector. Check that the microSD card is seated and the leads clear the moving pads.
3. Boot with the enclosure open and the electronics supported. Confirm the desktop and touch input work before [installing the timer](../README.md#install).
4. With inspection off, press both pads to arm. Release one and confirm the timer waits for the second release. Stop with both pads. Repeat with the opposite release order and check that each solve appears once.
5. Shut down and disconnect power before closing the shell. Check for trapped wires and repeat the pad test after restarting. Confirm earlier solves are still present.

For the Pi 4, use the [clearance checklist](../hardware/cad/) and [small fit trial](../hardware/prints/) before a full print.
