"""Export editable card presets as preview PNGs, plus a transparent studio mark."""
import json
from pathlib import Path

from PIL import Image, ImageDraw
from render import font, graphic

target = Path("templates")
presets = json.loads((target / "graphics.json").read_text(encoding="utf-8-sig"))
for key, fields in presets.items():
    vertical = fields.pop("vertical", False)
    width, height = (1080, 1920) if vertical else (1920, 1080)
    graphic(target / f"{key}.png", width, height, **fields)
mark = Image.new("RGBA", (600, 100), (0, 0, 0, 0))
draw = ImageDraw.Draw(mark)
draw.rounded_rectangle((0, 0, 599, 99), 12, fill=(21, 25, 31, 230))
draw.rectangle((25, 29, 32, 71), fill="#ffd083")
draw.text((52, 30), "BODYCAM STUDIO", font=font(34, True), fill="#fffaf1")
mark.save(target / "logo-watermark.png")
