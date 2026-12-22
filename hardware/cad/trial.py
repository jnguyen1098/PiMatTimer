"""Build and check the unpowered trial as solids in memory. No mesh export or printer control.

Use build123d 0.11.1 for this optional check. The timer and the offline review need no CAD kernel.
The input dimensions are digital references. See README.md before interpreting any interference.
"""

from __future__ import annotations

import json
from math import isclose, pi

from hardware.cad.fit import PI4, Trial


def _box(x, y, z, width, depth, height):
    from build123d import Plane, Solid

    return Solid.make_box(width, depth, height, Plane(origin=(x, y, z)))


def _pin(x, y, z, diameter, height):
    from build123d import Plane, Solid

    return Solid.make_cylinder(diameter / 2, height, Plane(origin=(x, y, z)))


def model(t: Trial):
    """Return the base and removable front in their seated positions, in board coordinates."""
    if problems := t.issues():
        raise ValueError("Review dimensions for " + ", ".join(problems))
    x0, x1, y0, y1 = t.bounds
    tray = _box(x0, y0, 0, x1 - x0, y1 - y0, t.deck)
    # Two open bays and a central web. Break through the short edge for card withdrawal.
    web = 7
    mid = t.width / 2
    for lo, hi in [(-1, mid - web / 2), (mid + web / 2, t.width + 3)]:
        tray -= _box(lo, t.rail, -1, hi - lo, t.depth - t.rail * 2, t.deck + 2)
    tray -= _box(x0 - 1, t.depth / 2 - 13, -1, 1 - x0, 26, t.deck + 2)

    for x, y in t.mounts:
        tray += _pin(x, y, t.deck, t.boss_d, t.stand)
        tray -= _pin(x, y, -1, t.bore, t.seat + 2)

    lid = _box(x0, -9, t.rim, x1 - x0, y1 + 9, t.lid)
    lid -= _box(t.aperture_x, t.aperture_y, t.rim - 1, t.opening_w, t.opening_h, t.lid + 2)
    for x, y in t.posts:
        tray += _pin(x, y, t.deck, t.post_d, t.rim - t.deck)
        guide = _pin(x, y, -1, t.guide_d, t.rim + t.lid + 2)
        tray -= guide
        lid -= guide
    for x in t.slot_centres:
        slot = _box(
            x - t.slot_width / 2,
            t.slot_start,
            -1,
            t.slot_width,
            y1 - t.slot_start + 1,
            t.rim + t.lid + 2,
        )
        tray -= slot
        lid -= slot
    return tray, lid


def _overlap(a, b):
    # All inputs are newly constructed at their final coordinates. No moved compound children.
    common = a & b
    if common is None:
        return 0.0
    return common.volume if hasattr(common, "volume") else sum(s.volume for s in common)


def audit(t: Trial = Trial()):
    """Check empty swept volumes and deliberately enter each support to confirm its annulus."""
    tray, lid = model(t)
    for name, part in (("base", tray), ("lid", lid)):
        if not part.is_valid or len(part.solids()) != 1 or part.volume <= 0:
            raise ValueError(f"Expected one valid solid for {name}")
    x0, x1, y0, y1 = t.bounds
    checks = {}

    def expect(name, measured, expected=0):
        if not isclose(measured, expected, abs_tol=1e-5):
            raise ValueError(f"{name} found {measured:.6f} mm^3, expected {expected:.6f}")
        checks[name] = round(measured, 6)

    def clear(name, tool, *parts):
        expect(name, sum(_overlap(part, tool) for part in parts))

    expect("seated parts", _overlap(tray, lid))
    # Continuous vertical installation from above, with lid removed. Include the right-hand cans.
    clear("lower board", _box(0, 0, t.seat, PI4.reach, t.depth, t.rim), tray)
    clear("right ports", _box(t.width, 0, t.seat, x1 - t.width + 1, t.depth, t.headroom), tray, lid)
    clear("power and video", _box(0, y0 - 1, t.deck, t.width, 1 - y0, t.rim - t.deck), tray, lid)
    clear("card travel", _box(x0 - 20, t.depth / 2 - 10, 0, 20 - x0, 20, t.seat), tray, lid)
    clear("side sightline", _box(x0 - 1, 0, t.seat, 1 - x0, t.depth, t.headroom), tray, lid)
    clear("bezel", _box(t.aperture_x, t.aperture_y, t.rim - 1, t.opening_w, t.opening_h, t.lid + 2), lid)
    for i, x in enumerate(t.slot_centres):
        # Two 1.8 mm wires escape as a pair through an open edge. Housings stay outside.
        clear(
            f"lead {i}",
            _box(x - 1.8, t.slot_start, -1, 3.6, y1 - t.slot_start + 1, t.rim + t.lid + 2),
            tray,
            lid,
        )
    for i, (x, y) in enumerate(t.mounts):
        clear(f"mount {i}", _pin(x, y, -1, t.bore, t.seat + 2), tray)
        # A tangent pass alone would also pass if a support was missing.
        probe = _pin(x, y, t.seat - 0.2, t.land_d, 0.4)
        expect(
            f"support {i} contact control", _overlap(tray, probe), pi * (t.boss_d**2 - t.bore**2) * 0.05
        )
    for i, (x, y) in enumerate(t.posts):
        clear(f"guide {i}", _pin(x, y, -1, t.guide_d, t.rim + t.lid + 2), tray, lid)
        probe = _pin(x, y, t.rim - 0.2, t.post_d, 0.4)
        contact = pi * (t.post_d**2 - t.guide_d**2) * 0.05
        expect(f"post {i} contact control", _overlap(tray, probe), contact)
        expect(f"lid {i} contact control", _overlap(lid, probe), contact)

    return {
        "scope": "Nominal envelopes only. Physical measurements and slicing pending.",
        "base_mm": list(tray.bounding_box().size),
        "lid_mm": list(lid.bounding_box().size),
        "overlap_mm3": checks,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
