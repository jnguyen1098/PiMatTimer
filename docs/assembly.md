# Assembly reference

The [original PiMat enclosure](../hardware/original/) was designed around a Raspberry Pi 3B+ and a specific power bank. For the physical assembly sequence, see the [designer's video](https://www.youtube.com/watch?v=LZwOhX_NJJk). The Pi 4 version is still in design.

## Before opening an existing timer

If the OS responds, shut it down cleanly. Disconnect power before moving the card or any wiring. Photograph the display header orientation, rocker terminals, power cable and both pad leads before disconnecting them. Label the leads by side.

## Original parts

The [designer's bill of materials](https://docs.google.com/spreadsheets/d/14nu7OaqE92hVwa61mAZwDTRqMXLVLcor6Ld1vMbahfw/edit#gid=0) lists the following. Match the parts in hand to the enclosure before printing.

| Assembly | Reference parts | What to match |
| --- | --- | --- |
| Computer and display | Pi 3B+ and 3.5-inch touch panel | Board outline, display revision, header alignment and installed height |
| Power | Charmast 10,000 mAh bank and rocker switch | Bank dimensions, connector, cable path and output rating |
| Pads | Two Cherry-style keyboard switches, four additional switch springs and jumper wires | Pad travel and independent switch operation |
| Case | Four M3 screws and nuts | The designer used M3 × 8 mm screws |

## Bring-up sequence

1. With power off, check [switch continuity and header numbering](../hardware/wiring/). Confirm the rocker and supply wiring independently before connecting power.
2. Fit the board and panel without forcing the connector. Check that the microSD card is seated and the leads clear the moving pads.
3. Boot with the enclosure open and the electronics supported. Confirm the desktop and touch input work before [installing the timer](../README.md#set-up-a-new-timer).
4. With inspection off, press both pads to arm. Release one and confirm the timer waits for the second release. Stop with both pads. Repeat with the opposite release order and check that each solve appears once.
5. Shut down and disconnect power before closing the shell. Check for trapped wires and repeat the pad test after restarting. Confirm earlier solves are still present.

For the Pi 4, use the [clearance checklist](../hardware/cad/) and [small fit trial](../hardware/prints/) before a full print.
