# Fit trials and physical qualification

**Trial A is an editable digital experiment.** There is no validated Pi 4 print yet. The [original Pi 3 files](../original/) are unchanged. See the [new support and bezel](../cad/) before considering a full shell. Keep the working timer closed. Use the loose hardware, with the bank and external supply unplugged.

## Before a first trial print

Confirm the reference dimensions on the actual Pi 4, then measure the selected panel, seated cable and harness. Record units, revision, endpoint names, direction and instrument uncertainty with each reading. Measure from the same board corner every time. A datasheet outline, the measured mesh and a printed part are different kinds of evidence.

| ID | Measure or observe | Trial A target or failure |
| --- | --- | --- |
| A1 | Measure between the same-side edges of equal mounting holes. Alternatively subtract one hole diameter from the full outside span. Measure underside projections below the PCB plane. | 58 × 49 pitch. All four annular lands bear without flex. The 4 mm underside space above the deck must remain clear, including solder tails and card socket. |
| A2 | Seat the disconnected USB-C lead. Gauge the body, strain relief and relaxed bend from the lower board edge. Add video leads separately and together when needed. | Plug seats to the same depth as off the tray. No side force, kinks, compressed boot, neighbouring contact or need to pull the wire to disconnect. Record where the bend crosses the 26 mm apron. |
| A3 | Measure board underside to the highest point under the lid, aperture centre to active image centre, glass edges, connector height, pin 1 offset and unsupported edges. | Clearance below a lid 28 above the board underside. All active pixels and touch corners exposed. No lid or header load on glass. Do not use caliper jaws on glass or span a nearby component. |
| A4 | Check the [two detachable leads](../wiring/), isolation, strain relief and full cover movement. | Insulated pairs can leave the 6 wide slots. Both latches accessible without tugging, trapping a wire or disturbing a spring. |
| A5 | Pull the card straight out by hand. Sight the LED positions from the side. Check the two underside openings with the leads in place. | Neither operation requires removing the board. No lead, fastener or battery blocks the card, LED path or vents. Cooling still needs a powered test. |

Keep the deck flat on the bed, posts up. Lay the separate bezel flat on its broad face. The model returns the lid at its installed height. Lower it to the bed in its own print pose without rescaling. Check 100% millimetre scale, plate bounds, manifoldness, complete layers, annular walls and both open wire slots in the native slicer. The starting intent is support-free. Confirm in the slice and use the same orientation, material and profile for any later mating section. Record actual material, nozzle, layer height, compensation, settings, orientation and revision when slicing. No tuned fit allowance has been assumed.

## Unpowered sequence

1. Inspect the printed seats and holes. Remove any raised edge before bringing the board near them. Place the tray on a flat surface in its intended orientation. Test the empty lid and guides first.
2. Remove the lid and lower the bare board vertically. The ports face right. Support it without using screws to pull it flat. Check A1 and the card portion of A5 with the board restrained by hand.
3. Fit the actual cables for A2, then the selected panel for A3. Check connector orientation and exposed header room before mating. Stop at the first resistance. Use the lid only after confirming clearance over the stack. The lid must land on all four posts under its own weight.
4. Route A4, fit and remove the lid, then check A5 again. Lift the lid straight up to reach each latch. Unplug one pair at a time by the housing. A loose trial with no pads cannot establish pad travel. Repeat A4 with both mechanisms on the real assembly.
5. For any contact, note both surfaces, X/Y location, how far short the part sits and the direction it must move. Photograph that point with a scale. Repeat the failed operation after the change and check previously passing interfaces again. A trial frame is not a powered enclosure.

## Reproduce the 2023 failure modes

The [first Pi 4 build](https://github.com/mrusse/PiMatTimer/discussions/4) had problems that appeared only after parts came together. Preserve one off-case measurement for comparison. Stop if seating a part would require bending the board, screen or case.

| Where | Check on the next assembly | Fail if |
| --- | --- | --- |
| USB / Ethernet to card edge | With the board resting on all four seats, check both outer connectors and the opposite card end at the same time. Then try the normal insertion and removal path. | Clearing one wall lifts a corner, traps the card or forces the board to rotate. |
| Top of display | With power off, compare the height under each corner of the bezel to the support plane. Fit it without screws and check all posts bear. On a supported, powered test setup later, observe the pointer hands off, then tap the centre and all corners. Power down, disconnect and fit the bezel. Repeat the touch test after restarting. | A corner carries the lid, the cursor moves on its own, or any point stops registering correctly. |
| Left and right pad | With both pairs unplugged from electronics, repeat the [continuity check](../wiring/#disconnected-continuity-test) before and after fitting the covers. Press at the centre and each outer corner. Check the opposite pair and gently move each wire within its normal slack. | A released pad stays closed, the other pad changes, a press is missed, or a lead catches a moving part. Check damping material, spring seats and the cap skirt for rubbing. |

If a fault appears only with the cover fitted, recheck it with the cover removed. Change one thing at a time, with power disconnected for every mechanical change. Keep the screen revision and driver fixed for this comparison. Test visible refresh separately.

## Off-centre pad binding

A centre press can feel smooth while a tilted cap binds. The [original cap and body](../original/) use two separate guide pegs and springs with a switch between them. The guides do not mechanically link the ends. Test the loose parts first. Leave the working timer closed.

| Where to look | Centred clearance in the original meshes, per side |
| --- | ---: |
| Peg against the inside of its guide bore | 0.281 mm minimum |
| Flat end of the cap skirt against the outside of the adjacent guide tower | 0.575 mm where their heights overlap |
| Outside of the cap against the opening in the body | 0.799 mm minimum |

Both sides give the same results to the precision shown. A height difference of 1 mm across the 42.4 mm guide spacing tilts the cap about 1.35°. A rigid 11.8 mm peg at that angle has about 0.28 mm of sideways offset from root to tip. This illustrates the sensitivity to tilt. The actual pivot, spring seating, switch play, print dimensions and depth of engagement determine whether it rubs.

To reproduce the comparison in millimetres, rotate the body +45° about Z as in the [board measurements](../cad/#reproducing-the-mesh-measurements) and use the bottom as Z zero. For each pad, align the cap peg axes to the two bore axes, pegs down and rounded end out. The switch centre sits 0.625 mm toward the flat end from the midpoint in both parts. Circles fitted at the peg tips and tower tops give 4.00 mm pegs, 4.60 mm bores and 10.00 mm towers (maximum radial residual under 0.00001 mm). Compare the actual polygon outlines in parallel sections through the straight walls, 5 mm from the cap face and 16 mm above the body base. Use the peg section 11 mm from the face for the bores. Fit residual describes mesh vertices only. Measure the printed parts separately.

1. Disconnect all power and isolate both switch pairs from the Pi. Press each cap slowly at the centre, rounded end, flat end and four corners. Note the first point of drag, which end lifts, and whether the cap returns freely. Repeat with the cover off if it is already accessible.
2. Inspect for matching rub marks on the pegs and bores, inside the flat skirt, and around the outside edge. Check for uneven spring seating, a tilted switch, a trapped lead or damping material touching a moving surface. If the cap is already off, check the switch alone with a straight press. Preserve this evidence before adding grease or removing material.
3. Correct one confirmed interference at a time. Repeat the same presses and the [disconnected switch test](../wiring/#disconnected-continuity-test) with the cover off and on. Both pads must return freely and independently, with no missed press or held contact.
4. If either end still dives under load on an unobstructed assembly, trial a linkage that moves the two ends together on one spare pad. Retain the centre switch. Check the linkage through the full stroke against both springs, the cable path and the cover before modifying a second pad. A keyboard stabilizer needs matching mounts and travel.

### Can a Shift stabilizer use the original mounts?

There is no direct fit for a standard 2u stabilizer. The [KiCad 2u PCB footprint](https://github.com/KiCad/kicad-footprints/blob/master/Button_Switch_Keyboard.pretty/SW_Cherry_MX_2.00u_PCB.kicad_mod) places its mounting pairs 23.8 mm apart. The original 42.4 mm guides are independent spring seats. The cap also lacks the two matching stem sockets.

For a [Cherry-style 2u plate mount](https://www.xemstudio.com/objects/cherry-mx-plate-mount-stabilizer-cutouts/), centre the cutout on the existing switch. The outer notch reaches 11.9 + 4.2 = 16.1 mm toward the flat end. The nearest tower starts 15.575 mm from the switch centre on that line, checked on both sides at Z 13, 14 and 17.5 mm. That gives a **0.525 mm overlap in plan**. The switch support itself ends at 15 mm on this line at Z 13. A trial needs a revised support and cap underside. Check the actual housing and wire sweep before committing to that design. The overlap describes the proposed cutout only and cannot explain friction in the existing unmodified mechanism.

## Before closing a full enclosure

Recheck the [assembly and original hardware](../../docs/assembly.md) against the chosen revision. Verify support under the screen, strain relief, screw lengths, nut capture and both switch and spring paths. Establish a safe supply path before power-up. Keep a record of which items came from the original design, which changed and which fit trial covers each change. Retain attribution with all derivatives.

## Visible response

Use the same Pi 4, stable supply, display size, orientation, timer revision, disposable data path, scramble reserve and input method for each trial. Begin with the normal desktop working locally. Use the original 480 × 320 timer. Keep personal solve data out of the test. The [virtual comparison](../../docs/ci.md) cannot measure when the glass changes.

1. First check idle pointer stability and corner taps with and without the bezel as described above. Record the exact panel markings, driver, date, board revision, OS, power and [panel diagnostics](../../docs/development.md#check-a-display-path) before and after each series. Record any differences in display driver, desktop, cable, storage, clock or input. Never move the card from the working timer to run these tests.
2. Film the input and the whole screen together. Use a fixed high frame rate with short exposure. Check the recording for duplicated frames and use capture timestamps for variable rate footage. A visible key or pad movement is only a proxy for the electrical edge. Use the same reference point across runs.
3. Try a desktop interaction, then one warm-up solve and ten recorded repetitions of each transition. Film both pads down to green, release to running, both down to red and release to idle. Separately try opening the gear menu and returning. Include fast repeats and note missed events. Change the panel and required driver only, then repeat. If only one panel is available, report a single baseline.
4. For each event note the reference frame, first changed pixels and first complete new frame. At constant rate, elapsed ms = 1,000 × frame difference / capture fps. At 240 fps a frame is 4.17 ms. Keep the range, median, worst observation and failures for each transition. A ten-sample maximum is a poor estimate of a population tail. Keep slow and incomplete trials visible.
5. If both desktop and timer are slow, investigate the shared display path. If stops alone stall, compare against [storage sync timing](../../docs/findings/2026-12-20-pi4-baseline.md). A fast virtual run on another setup cannot rule out power, storage or load on this one. Avoid subtracting independent medians to claim an LCD delay.

Choose the panel only after the lag, fit, touch corners and power checks. A nominal SPI speed or a captured virtual frame cannot settle the choice.

## Closed-case battery acceptance

This is a later, supervised test. Use a separate test history, a qualified supply and the same revision and measurement method as on the bench. Do not close a case over unresolved contact, excessive heat or power warnings.

* Record three cold boots including panel initialization, the first usable frame, touch at the centre and all four edges, firmware power flags and temperature. A cold boot follows a clean shutdown and power removal.
* Do ten consecutive solves. Check both release orders, quick re-arming, inspection, early start, visible response and complete pad return. Require exactly ten new records and no missed stops or duplicates. Compare recorded times and order before and after a clean restart.
* Compare visible response with the open bench. Record active and historical thermal and power flags before and after the series. Any new fault or lost solve requires investigation.
* Use [Shutdown](../wiring/#power-remains-unqualified), wait for the OS to finish and disconnect every supply before touching the card or opening the cover. Confirm LED visibility from the closed case, straight card access and removal of both leads by their housings without soldering.
