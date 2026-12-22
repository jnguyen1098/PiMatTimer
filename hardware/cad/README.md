# Board fit in the original PiMat

**The hole pattern carries over. The connector envelope changes.** Start with the loose Pi 4, its cables and a removable electronics section. Preserve the pad mechanism and the working Pi 3 as a reference. The working assembly has never been measured internally.

The [first Pi 4 build report](https://github.com/mrusse/PiMatTimer/discussions/4) places the tight fit at the port and card ends. The [assembly notes](../../docs/assembly.md#first-pi-4-build) describe the tab removal, top-edge touch symptom and fitted pad failure. The photos locate modifications. They lack a scale for measuring the original interference.

## Drawing registration

All dimensions below are in **mm**. Look at the display, with the power sockets below and the USB stacks at right. In the [original body](../original/mainbody.stl), X runs from the inner left stop toward the USB end, Y from the lower lip toward the slide cover, Z from the back of the cavity toward the glass. Use the nominal board outline at X = 0 and Y = 0 as a comparison datum. Let **H** be the height of the PCB's component-side surface above the inner back plane. H and actual board registration are unknown. A board shift moves all connector coordinates with it.

Sources are the official [3B+ drawing](https://pip-assets.raspberrypi.com/categories/532-raspberry-pi-3-model-b/documents/RP-008337-DS-2-raspberry-pi-3-b-plus-mechanical-drawing.pdf), [4B drawing](https://pip-assets.raspberrypi.com/categories/545-raspberry-pi-4-model-b/documents/RP-008343-DS-1-raspberry-pi-4-mechanical-drawing.pdf) and [transition guide](https://pip-assets.raspberrypi.com/categories/1261-transitioning/documents/RP-003475-WP-1-Transitioning%2520from%2520Pi%25203%2520to%2520Pi%25204.pdf). Use the **board edges** for X and Y. Heights below are above the PCB. The USB-C centre is 3.5 + 7.7 from the left edge. Treating 7.7 as the edge offset shifts all three Pi 4 sockets.

| Feature | Pi 3B+ | Pi 4B |
| --- | --- | --- |
| PCB and holes | 85 × 56, R3 corners, Ø2.75 holes | 85 × 56, R3 corners, Ø2.7 holes |
| Four centres | X 3.5, 61.5 × Y 3.5, 52.5 | same 58 × 49 rectangle |
| Power | micro-USB X 10.6 | USB-C X 11.2, height 3.2 |
| Video | HDMI X 32, height 6.5 | micro-HDMI X 26 and 39.5, height 3 |
| Analogue jack | X 53.5, height 6 | same |
| Low end of right edge | Ethernet Y 10.25, height 13.5 | USB Y 9, height 16 |
| Middle | USB Y 29, height 16 | USB Y 27, height 16 |
| High end | USB Y 47, height 16 | Ethernet Y 45.75, height 13.5 |
| GPIO | 2 × 20, height 8.5 | same nominal header |

### Where to check for contact

| Location in the original body | What the geometry predicts |
| --- | --- |
| Right wall X 86.796 to 90.70, solid at both outer socket centres | The PCB alone leaves 1.796. Scaling the vector outlines gives connector faces near X 87 on the 3B+ and 88 on the 4B. The nominal shortfall grows from **about 0.2 to 1.2**. Test both outer stations. |
| Existing side window Y 20.30–38.30, Z 4.60–21.60 | Only the centre of the middle station falls in this 18 × 17 rectangle. The lower USB stack and most of the upper Ethernet housing face solid material. The 2023 build photo shows the middle USB pair in this window. It leaves the outer stations to check independently. |
| Lower right tab from X 67.731, Y 0–4, underside Z 18.10, top Z 19.70 with edge relief | The low USB housing spans about X 70–88 and Y 2.4–15.6. In that overlap the nominal gap below the tab is **2.10 − H**, down from **4.60 − H** over the old Ethernet. Check the metal corners before pressing the display down. The left tab ends at X 15.20. |
| Lower edge Y 0, passage roof Z 9.470 | All three Pi 4 leads enter the same space. At the throat use a conservative Z range of 0–9.47. For a seated plug measure its lowest and highest points including the moulding. Check both limits over the entire bend. The empty USB-C socket has 6.27 − H overhead and the video sockets 6.47 − H. Plug bodies can consume all of that. |
| Left recess X −4.686 to 0, Y 15.30–60.30, Z 0–7.590 | About **5.41** of solid wall remains out to X −10.10. There is room to tuck a card inside, with no straight exit at the slot. Check the complete withdrawal path and finger access, including the board underside. |
| Upper groove Y 55.95–58.15, Z −1.20–28.10 | A 1.80 thick cover has 0.40 nominal play. Its inner face can be at Y 55.95–56.35. Against a 56 high PCB the predicted margin spans −0.05 to +0.35. Check the board edge, solder joints and harness with the lid in motion. |
| Bezel X 2.80–77.80, Y 3.65–54.15, Z 26.90–29.90 | The 75 × 50.5 aperture is centred at (40.30, 28.90). The stack has 26.90 − H above the PCB under the rim, including header, mating socket, display PCB and glass. Measure the seated stack directly. |

The connector tip estimates use the ratio of left-edge-to-tip distance to the dimensioned 85 board length in each PDF. The ratios are 574.90 / 561.78 and 760.02 / 734.15 respectively, measured in the same display units within each view. These **undimensioned outlines** locate a risk. Even the working Pi 3 predicts a small overlap, so they cannot establish an actual collision or an exact cut depth. Check the assembled datum, placement tolerances, print variation and wall flex. A board shift that helps one edge can obstruct the card or misalign touch.

For simultaneous cables, the sum of adjacent **half-widths** at a shared depth must fit within 14.8 between power and HDMI0, 13.5 between the two video plugs and 14 between HDMI1 and the analogue jack. Use the facing side of each overmould for asymmetric leads. Check elbow sweeps and insertion separately. A timer without video cables needs an accessible service path, without a permanent video lead.

The [MHS3528 listing](https://www.lcdwiki.com/MHS-3.5inch_RPi_Display) gives a landscape PCB of 85.42 × 55.60 and an active area of 73.44 × 48.96. If centred in the original opening the image has just **0.78 horizontal and 0.77 vertical per side**. The [observed MHS driver](../../docs/findings/2026-12-21-pi3-baseline.md) cannot identify the exact panel revision, header offset or glass thickness. Do not centre the PCB and assume that centres the pixels.

## Reproducing the mesh measurements

[Source files and hashes](../original/) are preserved unchanged. The Fusion archive passed an internal ZIP integrity check. No Fusion regeneration was performed. The separate binary STLs provide the working fallback. Matching each mesh after translation to the millimetre-scale objects in an existing print project gave a one-to-one match of distinct vertices. The maximum separation over all five meshes was below 0.00001 mm, including 3,245 distinct vertices on the main body. This checks digital scale only.

1. Start with `mainbody.stl` at 100% in millimetres. The 6,554 triangles span 220.220 × 220.220 × 94.794 in the supplied diagonal print pose. Use right-handed rotations on column vectors.
2. Rotate by +45° around Z. Subtract (183.2006701, 0, 20.3009510). Rotate by −62.7094172° around X to align the area-weighted front normal. Subtract (−40.3000004, 27.1852166, 8.0378876).
3. Section across X at Y 9, 29 and 45.75, Z 6 for the wall and window. Use Y 1.8, Z 18.84 for the tabs. Section across Z at Y −0.10 for the sockets. Inspect the bezel through its centre. The largest absolute vertex deviation from the mean of the reported planar faces was below **0.00002 mm** before rounding. Measure the top cover perpendicular to its broad face. Its saved Z extent is 1.846 due to tilt.

## Design decision

A replacement right end alone leaves the tab, cable passage and blind card recess unchanged. Cutting into the working timer would lose the control assembly. Test a separate, open-sided support and bezel first. If it works, revise only the central electronics bay of a copy and retain the pad pivots, spring seats, switches and outer footprint wherever the new routing permits. Compare the [wiring plan](../wiring/) and [fit procedure](../prints/) before a full print.

## Trial A · open support and lift-off bezel

Use `py manage.py fit` for a local, self-contained review at `previews/fit.html`. Enter measurements in mm from the datums above. Reload the page to start again. The three views share the same scale and show socket stations. They are schematic projections. Only a continuous sweep of the real connector, boots and wire routing can establish fit. Measure an elbow's left and right reach separately at the same depth. A sign change along the bend identifies a possible pinch point.

Take the two end readings at the same placement, with no skew. Measure from the PCB left edge to the limiting wall and to the outermost socket face at the same station. At the card, measure the space available to the left of that edge and the projection of the fully seated card. Repeat after any change in placement. A positive tip gap alone says nothing about the removal path.

For the display, the four **image** margins are in the XY plane. The four **corner** gaps are in Z under a level bezel at the design height. Sampling only one high corner can expose a collision, but four passing corners still miss local bulges. Check the entire perimeter, wires and header. Treat any gap within the combined measurement and print uncertainty as unresolved. Repeat the [hands-off touch check](../prints/#reproduce-the-2023-failure-modes) on the supported assembly.

The [dimensions](fit.py) and [build123d model](trial.py) describe an unpowered experiment. In a separate CAD environment with build123d 0.11.1, `python manage.py fit solids` constructs two B-rep solids and tests them in memory. No CAD dependency is required on a timer. The command never exports an STL. Keep the [original licence](../original/) with derivatives. This study reuses the opening dimensions and changes the support, access and cover design.

The trial removes the old connector wall and lower tabs, references the PCB underside on four annular seats and puts all four cover posts outside the board. Separate guides let the bezel lift vertically without dragging a lip over the display. The cover should transfer force through its posts. It must never press on the glass or rely on a GPIO connector to hold the board. Gravity and temporary loose guides are suitable only for a flat, unpowered bench check. A working timer needs retention and a separate support under the panel's safe perimeter.

| Reference or design choice | Trial A value in mm |
| --- | --- |
| Tray outline | X −10 to 98, Y −26 to 65, deck Z 0–2.4. The 26 deep apron exposes the cable bend. |
| Board support | Four lands at the drawing centres. Boss Ø5.8, bore Ø3.0, rise 4 above deck. PCB underside Z 6.4. |
| Lid guides | X −5 and 93 × Y −5 and 61. Posts Ø7 and through holes Ø3.4. They set Z 34.4 to the underside of the 3 thick bezel. |
| Screen | Original 75 × 50.5 opening. Trial leaves **28 above the PCB underside**. Use the seated height under the rim, including any protruding connection. |
| Service openings | Full card exit on the left. Two under-board vents separated by a 7 wide web. Side view for LEDs. Open right edge for connectors. |
| Pad pairs | Two open 6 wide slots at X 18 and 70 from Y 57.5 to 65 in both pieces. Only wires pass through, with [mated housings](../wiring/) parked outside. |

These are choices for a test, without fitted-part or filament compensation. Changing them is cheap. Record the actual underside and edge clearances, cable route, screen registration, guide play and contact points before selecting a variant.

### What a passing solid check means

* The two pieces are individually valid single solids with no volume in common at the seated position. The nominal PCB and right-port envelope can descend with the lid removed. The front lead corridor has a clear route across the apron.
* The card, side sightline, wiring, mounting holes and aperture have open test volumes. The check uses straight sweeps. It does not model nozzle behaviour, actual components below the PCB, a flexing lead, a hand, a plugged Ethernet cable, light diffusion or heat rejection.
* A separate probe deliberately enters each boss, post and matching lid annulus by 0.2. It must find the predicted volume. A missing support would falsely pass a simple no-overlap check.
* A physical fit pass requires the [unpowered sequence](../prints/) using the actual parts. No self-tapping fastener, part orientation or print allowance is qualified by the digital checks.
