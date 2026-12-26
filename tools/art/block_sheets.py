"""Puts the review renders of block_models.py --preview onto contact sheets (1600 px wide, needs Pillow).

  python tools/art/block_sheets.py RENDERS OUT [REFERENCES]
"""

import os
import sys

from PIL import Image, ImageDraw, ImageFont

ITEMS = ("chest_wood", "chest_metal", "bed", "door_wood", "lamp")
BACKGROUND = (28, 28, 30)


def tile(path, width, height, label):
    """The picture letterboxed into width x height with its name in the corner; None when it does not exist."""
    if not os.path.isfile(path):
        return None
    image = Image.open(path).convert("RGB")
    image.thumbnail((width, height), Image.LANCZOS)
    out = Image.new("RGB", (width, height), BACKGROUND)
    out.paste(image, ((width - image.width) // 2, (height - image.height) // 2))
    draw = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=18)
    box = draw.textbbox((8, 6), label, font=font)
    draw.rectangle((box[0] - 4, box[1] - 3, box[2] + 4, box[3] + 3), fill=(0, 0, 0))
    draw.text((8, 6), label, font=font, fill=(235, 235, 235))
    return out


def sheet(item, renders, out, references):
    def render(view):
        return os.path.join(renders, f"{item}_{view}.png")

    rows = [[(render("eye"), 800, "eye height 1.7 m, 1.5 m away"),
             (os.path.join(references or "", f"{item}.png"), 800, "reference picture (target look)")],
            [(render(v), 400, v) for v in ("front", "side", "back", "night")],
            [(render("wire"), 400, "wireframe"), (render("uv"), 400, "UV checker (1 square = 16 px)")]]
    if item == "door_wood":
        rows[2] += [(render("open"), 400, "open"), (render("stack_closed"), 400, "three high")]
        rows.append([(render("stack_open"), 400, "three high, open")])
    built = []
    for row in rows:
        tiles = [t for t in (tile(path, width, width, label) for path, width, label in row) if t]
        if not tiles:
            continue
        line = Image.new("RGB", (1600, tiles[0].height), BACKGROUND)
        x = 0
        for t in tiles:
            line.paste(t, (x, 0))
            x += t.width
        built.append(line)
    page = Image.new("RGB", (1600, sum(r.height for r in built)), BACKGROUND)
    y = 0
    for row in built:
        page.paste(row, (0, y))
        y += row.height
    page.save(os.path.join(out, f"blender-{item}.png"), optimize=True)


def main():
    renders, out = sys.argv[1], sys.argv[2]
    references = sys.argv[3] if len(sys.argv) > 3 else None
    os.makedirs(out, exist_ok=True)
    for item in ITEMS:
        sheet(item, renders, out, references)
    group = Image.open(os.path.join(renders, "group_day.png")).convert("RGB")
    group.save(os.path.join(out, "blender-wszystkie.png"), optimize=True)
    print("SHEETS OK")


if __name__ == "__main__":
    main()
