from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont
from render import ffmpeg

output = Path("deliverables/thumbnails")
output.mkdir(parents=True, exist_ok=True)
styles = [
    (32, "A MARKED\nCRUISER", "EUSTIS, FLORIDA"),
    (145, "TWO POLICE\nDEPARTMENTS", "JULY 4, 2022"),
    (1512, "THE DUI\nINVESTIGATION", "BODYCAM CASE FILE"),
]
for index, (source_time, title, tag) in enumerate(styles, 1):
    frame = Path("renders") / f"thumbnail-frame-{index}.png"
    ffmpeg("-ss", source_time, "-i", "source/original.webm", "-frames:v", 1, frame)
    photo = Image.open(frame).convert("RGB")
    photo = photo.crop((240, 80, 1840, 980)).resize((1280, 720), Image.Resampling.LANCZOS)
    photo = ImageEnhance.Contrast(photo).enhance(1.09)
    image = photo.convert("RGBA")
    shade = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(shade)
    for x in range(800):
        draw.line((x, 0, x, 720), fill=(14, 18, 24, round(235 * (1 - x / 800)**0.6)))
    image = Image.alpha_composite(image, shade)
    draw = ImageDraw.Draw(image)
    bold = "C:/Windows/Fonts/arialbd.ttf"
    draw.rectangle((58, 182, 138, 190), fill="#ffd083")
    draw.text((57, 215), tag, font=ImageFont.truetype(bold, 30), fill="#ffd083")
    draw.multiline_text((53, 268), title, font=ImageFont.truetype(bold, 74), fill="#fffaf1",
                        spacing=-5, stroke_width=2, stroke_fill="#15191f")
    image.convert("RGB").save(output / f"thumbnail-{index}.jpg", quality=94)

