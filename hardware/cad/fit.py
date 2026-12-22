"""Dimensions in mm for a bench trial, from the sources and datums in this directory's README."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from pathlib import Path


@dataclass(frozen=True)
class Board:
    name: str
    sockets: tuple[float, ...]
    right: tuple[tuple[str, float], ...]
    reach: float  # Scaled outline, not a toleranced dimension.
    lower_height: float


PI3 = Board("Pi 3B+", (10.6, 32, 53.5), (("Ethernet", 10.25), ("USB", 29), ("USB", 47)), 87, 13.5)
PI4 = Board("Pi 4B", (11.2, 26, 39.5, 53.5), (("USB", 9), ("USB", 27), ("Ethernet", 45.75)), 88, 16)
END_WALL = 86.796
TAB = 18.1
THROAT = 9.4698
MHS_ACTIVE = (73.44, 48.96)  # Reference only. Panel selection is open.


def _dimension(value: float) -> float:
    if not isfinite(value) or value <= 0:
        raise ValueError("Expected a finite positive dimension in mm")
    return value


def original(board: Board, board_top: float | None = None) -> dict[str, float | None]:
    return {
        "end": round(END_WALL - board.reach, 3),
        "tab": None if board_top is None else round(TAB - board.lower_height - _dimension(board_top), 3),
    }


def plug_gaps(plugs: Sequence[tuple[float, float] | None]) -> list[float | None]:
    """Signed gap at one depth using left/right reaches from each Pi 4 socket centre."""
    if len(plugs) != len(PI4.sockets):
        raise ValueError("Expected power, HDMI0, HDMI1 and audio in board order")
    for plug in plugs:
        if plug is not None:
            left, right = plug
            _dimension(left)
            _dimension(right)
    gaps: list[float | None] = []
    for i, (a, b) in enumerate(zip(plugs, plugs[1:])):
        pitch = PI4.sockets[i + 1] - PI4.sockets[i]
        gaps.append(None if a is None or b is None else round(pitch - a[1] - b[0], 3))
    return gaps


@dataclass(frozen=True)
class Trial:
    """Drawing dimensions and explicit design choices. No installed panel or cable is assumed."""

    # Board drawing, pending verification on the loose board.
    width: float = 85
    depth: float = 56
    inset: float = 3.5
    pitch_x: float = 58
    pitch_y: float = 49
    land_d: float = 6
    # Front cutout carried over from the original mesh.
    aperture_x: float = 2.8
    aperture_y: float = 3.65
    opening_w: float = 75
    opening_h: float = 50.5
    # Trial choices. Heights refer to the bottom of the printed tray unless otherwise indicated.
    deck: float = 2.4
    stand: float = 4
    headroom: float = 28  # From PCB underside to lid underside
    lid: float = 3
    boss_d: float = 5.8
    bore: float = 3
    post_d: float = 7
    guide_d: float = 3.4
    left_post: float = -5
    right_post: float = 93
    rail: float = 7
    apron: float = 26
    slot_width: float = 6
    slot_centres: tuple[float, float] = (18, 70)

    @property
    def mounts(self):
        return tuple(
            (self.inset + dx, self.inset + dy) for dy in (0, self.pitch_y) for dx in (0, self.pitch_x)
        )

    @property
    def posts(self):
        return tuple((x, y) for y in (-5, self.depth + 5) for x in (self.left_post, self.right_post))

    @property
    def seat(self):
        return self.deck + self.stand

    @property
    def rim(self):
        return self.seat + self.headroom

    @property
    def bounds(self):
        return self.left_post - 5, self.right_post + 5, -self.apron, self.depth + 9

    @property
    def slot_start(self):
        return self.depth + 1.5

    def stack_gap(self, height: float) -> float:
        return round(self.headroom - _dimension(height), 3)

    def margins(self, cx: float, cy: float, width: float, height: float) -> tuple[float, ...]:
        if not isfinite(cx) or not isfinite(cy):
            raise ValueError("Expected finite image coordinates")
        x, y = cx - self.aperture_x, cy - self.aperture_y
        w, h = _dimension(width) / 2, _dimension(height) / 2
        return tuple(round(g, 3) for g in (x - w, self.opening_w - x - w, y - h, self.opening_h - y - h))

    def issues(self) -> list[str]:
        """Reject internally conflicting geometry before constructing any solids."""
        issues = []
        for value in (
            self.width,
            self.depth,
            self.inset,
            self.pitch_x,
            self.pitch_y,
            self.land_d,
            self.opening_w,
            self.opening_h,
            self.deck,
            self.stand,
            self.headroom,
            self.lid,
            self.boss_d,
            self.bore,
            self.post_d,
            self.guide_d,
            self.rail,
            self.apron,
            self.slot_width,
        ):
            _dimension(value)
        for xy in (
            self.left_post,
            self.right_post,
            self.aperture_x,
            self.aperture_y,
            *self.slot_centres,
        ):
            if not isfinite(xy):
                raise ValueError("Expected finite coordinates")
        if self.right_post - self.post_d / 2 <= PI4.reach:
            issues.append("USB / Ethernet")
        if self.left_post + self.post_d / 2 >= 0:
            issues.append("card edge")
        if self.post_d > 8 or self.post_d - self.guide_d < 2 or self.apron < 9:
            issues.append("lid guides")
        if self.boss_d > self.land_d or self.boss_d - self.bore < 2:
            issues.append("support land")
        for x, y in self.mounts:
            if (
                min(x, self.width - x, y, self.depth - y) < self.boss_d / 2
                or min(y, self.depth - y) + self.boss_d / 2 > self.rail
            ):
                issues.append("mount position")
                break
        if (
            self.aperture_x < 0
            or self.aperture_x + self.opening_w > self.width
            or self.aperture_y < 0
            or self.aperture_y + self.opening_h > self.slot_start - 2
        ):
            issues.append("bezel")
        a, b = self.slot_centres
        if (
            self.slot_width < 4.6
            or b - a < self.slot_width + 2
            or min(a, self.width - b) < self.slot_width / 2
        ):
            issues.append("wire slots")
        if self.rail >= self.depth / 2 or self.width < 60 or self.depth < 50:
            issues.append("vent")
        return issues


def review(root: Path) -> Path:
    trial = Trial()
    problems = trial.issues()
    if problems:
        raise ValueError(", ".join(problems))
    target = root / "previews" / "fit.html"
    target.parent.mkdir(exist_ok=True)
    target.write_text(page(trial), encoding="utf-8")
    return target


def _plan(t: Trial, board: Board, revised: bool) -> str:
    """Front view with real X and Y dimensions. Connector symbols identify stations only."""
    x0, x1, y0, y1 = t.bounds
    w = x1 - x0
    title = "Open trial" if revised else board.name
    elements = [
        f'<svg viewBox="-14 -72 117 103" role="img" aria-label="{title} front view">',
        '<g transform="scale(1 -1)">',
    ]

    def rect(x, y, width, height, style):
        elements.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" class="{style}"/>')

    def ring(x, y, radius, style):
        elements.append(f'<circle cx="{x}" cy="{y}" r="{radius}" class="{style}"/>')

    if revised:
        rect(x0, y0, w, y1 - y0, "deck")
        for x in t.slot_centres:
            rect(x - t.slot_width / 2, t.slot_start, t.slot_width, y1 - t.slot_start, "slot")
        for x, y in t.posts:
            ring(x, y, t.post_d / 2, "metal")
            ring(x, y, t.guide_d / 2, "hole")
    else:
        rect(-10.1, 0, 10.1, 60.3, "wall")
        rect(-4.686, 15.3, 4.686, 45, "pocket")
        for y, height in [(0, 20.3), (38.3, 17.65)]:
            rect(END_WALL, y, 90.7 - END_WALL, height, "wall")
        rect(0, 55.95, 90.7, 2.2, "rail")
        rect(0, -25.7, 85, 25.7, "chase")
    rect(0, 0, t.width, t.depth, "pcb")
    for x, y in t.mounts:
        ring(x, y, t.land_d / 2, "metal")
        ring(x, y, t.bore / 2 if revised else (1.35 if board == PI4 else 1.375), "hole")
    for label, y in board.right:
        height, length = (13.1, 17.7) if label == "USB" else (15.5, 21.4)
        rect(board.reach - length, y - height / 2, length, height, "metal")
    for x in board.sockets:
        rect(x - 0.25, -12, 0.5, 15, "axis")
    if revised:
        rect(t.aperture_x, t.aperture_y, t.opening_w, t.opening_h, "window")
    else:
        rect(0, 0, 15.2, 4, "tab")
        rect(67.731, 0, 19.065, 4, "tab")
        for _, y in (board.right[0], board.right[2]):
            rect(END_WALL, y - 5, board.reach - END_WALL, 10, "risk")
    elements.append("</g>")
    if not revised:
        for label, y in board.right:
            elements.append(f'<text x="{board.reach - 9}" y="{1.5 - y}">{label}</text>')
    for x in board.sockets:
        elements.append(f'<text x="{x}" y="17">{x:g}</text>')
    label = (
        f"{t.opening_w:g} × {t.opening_h:g} opening"
        if revised
        else f"{original(board)['end']:+.2f} mm at end wall"
    )
    elements.append(f'<text x="37" y="-28" class="note">{label}</text>')
    elements.append('<text x="33" y="24" class="axistext">Socket centres · mm</text></svg>')
    return "".join(elements)


def page(t: Trial) -> str:
    import json

    views = "".join(
        f"<section><h3>{name}</h3>{_plan(t, board, revised)}</section>"
        for name, board, revised in [
            ("Pi 3B+ · original", PI3, False),
            ("Pi 4B · original", PI4, False),
            ("Pi 4B · trial A", PI4, True),
        ]
    )
    layout = json.dumps(
        {
            "ceiling": t.headroom,
            "tab": [round(TAB - b.lower_height, 3) for b in (PI3, PI4)],
            "aperture": [t.aperture_x, t.aperture_y, t.opening_w, t.opening_h],
            "pitches": [round(b - a, 3) for a, b in zip(PI4.sockets, PI4.sockets[1:])],
            "throat": THROAT,
        }
    )
    fields = [
        ("h", "Original PCB top above floor"),
        ("stack", "Trial height under the rim"),
        ("low", "Original plug lowest Z"),
        ("high", "Original plug highest Z"),
        ("cx", "Active image centre X"),
        ("cy", "Active image centre Y"),
        ("w", "Active image width"),
        ("d", "Active image height"),
    ]
    ends = [
        ("end", "PCB left edge to end wall"),
        ("reach", "PCB left edge to port face"),
        ("recess", "Card recess from left edge"),
        ("card", "Card beyond left edge"),
    ]
    corners = [("tl", "Top left"), ("tr", "Top right"), ("bl", "Bottom left"), ("br", "Bottom right")]
    plugs = ["USB-C", "HDMI 0", "HDMI 1", "Audio"]

    def field(key, label):
        return f'<label>{label}<input id="{key}" type="number" step="any" placeholder="mm"></label>'

    cables = "".join(
        field(f"p{i}{side}", plug + " · " + side)
        for i, plug in enumerate(plugs)
        for side in ("left", "right")
    )
    return (
        _HTML.replace("@views", views)
        .replace("@ends", "".join(field(*row) for row in ends))
        .replace("@measures", "".join(field(*row) for row in fields[:4]))
        .replace("@image", "".join(field(*row) for row in fields[4:]))
        .replace("@corners", "".join(field(*row) for row in corners))
        .replace("@cables", cables)
        .replace("@layout", layout)
    )


_HTML = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PiMatTimer · Pi 4 clearance review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f5f2;color:#182e35;font:16px/1.45 system-ui,sans-serif}
main{max-width:1190px;margin:auto;padding:32px 26px}h1{font-size:clamp(27px,4vw,44px);letter-spacing:-.035em}
h1,h2,h3,p{margin:0 0 12px}h2{font-size:22px;margin-top:22px}h3{font-size:16px}
small{font-weight:700;letter-spacing:.1em;color:#396560}p{max-width:92ch;color:#45595c}
.plans,.results,.inputs{display:grid;gap:12px}.plans{grid-template-columns:repeat(3,1fr)}
section,form{background:#fff;border:1px solid #d5dfdc;border-radius:12px;padding:18px}
form{margin:18px 0}form h2:first-child{margin-top:0}button{cursor:pointer;border-radius:7px;background:#153c42;
color:#fff;padding:10px 16px;border:0;font:inherit;margin:16px 0 0}
svg{display:block;width:100%;background:#fafbf9}svg text{text-anchor:middle;fill:#0f3039;font:4.1px system-ui}
svg .note{font:bold 4.8px system-ui}svg .axistext{fill:#495e63}svg rect,circle{stroke:#55757b;stroke-width:.35}
.wall,.rail{fill:#85949e}.tab{fill:#ea9952}.risk{fill:#b3312a;stroke:#b3312a}
.pcb{fill:#c5e3d6;rx:3}.metal{fill:#e0e7eb}.chase,.pocket,.deck{fill:#edf0f1}
.hole,.slot{fill:white}.window{fill:none;stroke:#087774;stroke-width:.65;stroke-dasharray:2 1}.axis{fill:#375d67}
.legend{margin:12px 0}.inputs{grid-template-columns:repeat(4,1fr);align-items:end}
label{display:block;font-size:14px}input{font:inherit;display:block;padding:8px;width:100%;margin-top:5px;
border:1px solid #9aafae;border-radius:5px}label{min-width:0}.results{grid-template-columns:repeat(3,1fr);margin-top:16px}
output{display:block;font-size:14px;padding:10px;border-left:4px solid #9aa9ae;background:#f1f3f3}
output strong{display:block;font-size:16px;font-variant-numeric:tabular-nums}
.clear{background:#edf8f5;border-color:#13766f}.contact{background:#fff0e5;border-color:#c0502a}
#gaps,#edges,#corners{grid-template-columns:repeat(4,minmax(0,1fr))}
#ends{grid-template-columns:repeat(2,minmax(0,1fr))}
form h2:not(:first-child){margin-top:24px;padding-top:18px;border-top:1px solid #d5dfdc}
@media(max-width:850px){.plans{grid-template-columns:1fr}.inputs,.results,#gaps,#edges,#corners{grid-template-columns:repeat(2,1fr)}
svg{max-width:470px;margin:auto}main{padding:18px}section,form{padding:12px}}
@media(max-width:470px){.results,#gaps,#edges,#corners,#ends{grid-template-columns:1fr}}
</style>
<main><small>PIMATTIMER &nbsp; / &nbsp; BENCH REVIEW</small>
<h1>Will the Pi 4 clear the case?</h1>
<p>Front view in millimetres. Align the board's lower left corner with the original inner stops.
The nominal port tips reach about 1 mm farther right. Check the lower USB stack under the orange tab.</p>
<div class="plans">@views</div>
<p class="legend">Grey marks the original walls, orange the low tabs, red the estimated overlap.
The dashed line is the trial aperture. Connector outlines are schematic. The working Pi 3 also predicts a
small overlap, so confirm contact on the loose parts before changing the shell.</p>
<form autocomplete="off"><h2>Check both ends of the board</h2>
<p>Use unpowered loose parts. Keep the working timer closed. Leave unknowns blank.
X runs right, Y up and Z toward the screen. Positive gaps are nominal space. Zero means contact.</p>
<p>Keep the PCB flat at one position. From its left edge measure right to the wall and the outermost
port face, then left to the back of the recess and the tip of the seated card. Repeat at each outer port.
Even a clear card tip needs a way out.</p>
<div class="inputs">@ends</div>
<div class="results" id="ends" aria-live="polite"></div>
<h2>Compare height and plug clearance</h2>
<p>Use the original inner floor as zero for the PCB top and both plug limits.
For the trial only, measure from the PCB underside to the highest point under the rim.
The trial lid result includes any corner heights entered below.</p>
<div class="inputs">@measures</div>
<div class="results" id="gaps" aria-live="polite"></div>
<h2>Check the four corners under the lid</h2>
<p>The trial bezel rests on four posts. Measure the stack above the PCB underside at each corner
under the bezel. Compare the top two corners first. Never press the glass to make the lid sit flat.</p>
<div class="inputs">@corners</div>
<div class="results" id="corners" aria-live="polite"></div>
<h2>Check each edge of the active image</h2>
<p>Use the lower left corner of the PCB as zero. Measure the active image separately from the glass.
A fully visible image can still have a pressure point under the bezel.</p>
<div class="inputs">@image</div>
<div class="results" id="edges" aria-live="polite"></div>
<h2>Check neighbouring cables</h2>
<p>Enter the left and right reaches from each socket centre to the seated plug edges at one common depth.
Repeat along each bend. A positive gap at one section cannot guarantee full insertion or clearance elsewhere.</p>
<div class="inputs">@cables</div>
<div class="results" id="adjacent" aria-live="polite"></div>
<button type="reset">Clear measurements</button></form>
<p><b>Digital study only.</b> Positive values show nominal space. Zero means contact, negative means overlap.
Measurements stay in this page until reset or close. No print file is produced.</p></main>
<script>
const layout = @layout;
function value(key) {
  const x = document.getElementById(key).valueAsNumber;
  if (!Number.isFinite(x)) return null;
  if (['card', 'recess'].includes(key)) return x >= 0 ? x : null;
  return x > 0 || ['cx', 'cy', 'low', 'high'].includes(key) ? x : null;
}
function result(label, gap) {
  const el = document.createElement('output'), v = document.createElement('strong');
  el.append(label, v);
  v.textContent = 'Unmeasured';
  if (gap !== null && Number.isFinite(gap)) {
    const n = Math.round(gap * 1000) / 1000;
    el.className = n > 0 ? 'clear' : 'contact';
    v.textContent = (n > 0 ? '+' : '') + n.toFixed(3) + ' mm';
  }
  return el;
}
function refresh() {
  const [h, s, low, high, cx, cy, w, d] = ['h','stack','low','high','cx','cy','w','d'].map(value);
  const [x, y, width, height] = layout.aperture;
  const difference = (a, b) => a === null || b === null ? null : a - b;
  document.querySelector('#ends').replaceChildren(
    result('USB / Ethernet to wall', difference(value('end'), value('reach'))),
    result('Card tip to recess', difference(value('recess'), value('card')))
  );
  const heights = ['tl','tr','bl','br'].map(value);
  const known = [s, ...heights].filter(z => z !== null);
  const both = low !== null && high !== null && low <= high;
  document.querySelector('#gaps').replaceChildren(
    ...layout.tab.map((top, i) => result(['Pi 3 tab', 'Pi 4 tab'][i], difference(top, h))),
    result('Trial lid · tightest measured', known.length ? layout.ceiling - Math.max(...known) : null),
    result('Original plug · tightest side', both ? Math.min(low, layout.throat - high) : null)
  );
  document.querySelector('#corners').replaceChildren(...heights.map((z, i) =>
    result(['Top left', 'Top right', 'Bottom left', 'Bottom right'][i], difference(layout.ceiling, z))
  ));
  const visible = (centre, origin, span, size) =>
    centre === null || size === null ? [null, null] :
    [centre - origin - size/2, origin + span - centre - size/2];
  const margins = [...visible(cx, x, width, w), ...visible(cy, y, height, d)];
  document.querySelector('#edges').replaceChildren(...margins.map((gap, i) =>
    result(['Left edge', 'Right edge', 'Bottom edge', 'Top edge'][i], gap)
  ));
  document.querySelector('#adjacent').replaceChildren(...layout.pitches.map((pitch, i) => {
    const a = value('p'+i+'right'), b = value('p'+(i+1)+'left');
    return result(['Power to HDMI 0','HDMI 0 to HDMI 1','HDMI 1 to audio'][i],
                  a === null || b === null ? null : pitch-a-b);
  }));
}
const form = document.querySelector('form');
form.addEventListener('input', refresh);
form.addEventListener('reset', () => setTimeout(refresh, 0));
form.addEventListener('submit', e => e.preventDefault());
refresh();
</script></html>
"""
