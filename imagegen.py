"""Generate the 3x3 net in memory, once per scramble."""

from PIL import Image, ImageDraw

# Face order follows the unfolded net. Each strip takes the next strip's
# stickers clockwise. Reversed indices encode the orientation at a fold.
STRIPS = {
    "U": ("L012", "F012", "R012", "B012"),
    "F": ("U678", "L852", "D210", "R036"),
    "D": ("L678", "B678", "R678", "F678"),
    "B": ("U012", "R258", "D876", "L630"),
    "L": ("D036", "F036", "U036", "B852"),
    "R": ("U258", "F258", "D258", "B630"),
}
COLORS = dict(zip("ULFRBD", ("white", "orange", "green", "red", "blue", "yellow")))
ORIGINS = {"U": (30, 0), "L": (0, 30), "F": (30, 30), "R": (60, 30), "B": (90, 30), "D": (30, 60)}


def cube_after(scramble):
    cube = {face: [face] * 9 for face in COLORS}
    for move in scramble.split():
        face = move[0]
        strips = STRIPS[face]
        for _ in range({"": 1, "2": 2, "'": 3}[move[1:]]):
            cube[face] = [cube[face][i] for i in (6, 3, 0, 7, 4, 1, 8, 5, 2)]
            rows = [[cube[s[0]][int(i)] for i in s[1:]] for s in strips]
            for strip, row in zip(strips, rows[1:] + rows[:1]):
                for index, color in zip(strip[1:], row):
                    cube[strip[0]][int(index)] = color
    return cube


def render(scramble):
    image = Image.new("RGB", (120, 90), (191, 191, 191))
    draw = ImageDraw.Draw(image)
    for face, stickers in cube_after(scramble).items():
        left, top = ORIGINS[face]
        for i, color in enumerate(stickers):
            x, y = left + i % 3 * 10, top + i // 3 * 10
            draw.rectangle((x, y, x + 9, y + 9), fill=COLORS[color])
    for x in range(10, 120, 10):
        start = 0 if x in (40, 50) else 30
        x = 59 if x == 60 else x
        draw.line((x, start, x, 89 - start), fill="black")
    for y in range(10, 90, 10):
        left, right = (0, 119) if y in (40, 50) else (30, 59)
        y = 59 if y == 60 else y
        draw.line((left, y, right, y), fill="black")
    return image
