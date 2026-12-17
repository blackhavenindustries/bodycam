"""Create thumbnail concepts from explicitly supplied source times and copy."""
import argparse
import json
import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

parser = argparse.ArgumentParser()
parser.add_argument('plan', type=Path, help='JSON array of time, title, tag and optional filename')
parser.add_argument('--style', choices=('standard', 'sample'), default='standard')
parser.add_argument('--output-dir', type=Path, default=Path('deliverables/thumbnails'))
args = parser.parse_args()
items = json.loads(args.plan.read_text(encoding='utf-8-sig'))
if not isinstance(items, list) or not items:
    raise ValueError('Plan must be a nonempty array')
ff = str(next(Path('tools/ffmpeg').rglob('ffmpeg.exe')).resolve())
args.output_dir.mkdir(parents=True, exist_ok=True)
bold = 'C:/Windows/Fonts/arialbd.ttf'
with TemporaryDirectory() as temp:
    for index, item in enumerate(items, 1):
        source_time = float(item['time'])
        if not math.isfinite(source_time) or source_time < 0:
            raise ValueError('Source time must be nonnegative')
        name = item.get('filename', f'thumbnail-{index}.jpg')
        if Path(name).name != name or Path(name).suffix.lower() not in ('.jpg', '.jpeg'):
            raise ValueError('Filename must be a JPEG basename')
        frame = Path(temp) / 'frame.png'
        subprocess.run([ff, '-nostdin', '-v', 'error', '-y', '-ss', str(source_time), '-i',
                        'source/original.webm', '-frames:v', '1', str(frame)], check=True)
        with Image.open(frame) as photo:
            image = ImageOps.fit(photo.convert('RGB'), (1280, 720), Image.Resampling.LANCZOS)
        image = ImageEnhance.Contrast(image).enhance(1.09).convert('RGBA')
        shade = Image.new('RGBA', image.size)
        draw = ImageDraw.Draw(shade)
        for x in range(800):
            draw.line((x, 0, x, 720), fill=(14, 18, 24, round(235 * (1 - x / 800)**0.6)))
        image = Image.alpha_composite(image, shade)
        draw = ImageDraw.Draw(image)
        draw.rectangle((58, 182, 138, 190), fill='#ffd083')
        draw.text((57, 215), item['tag'], font=ImageFont.truetype(bold, 30), fill='#ffd083')
        draw.multiline_text((53, 268), item['title'], font=ImageFont.truetype(bold, 94 if args.style == 'sample' else 74), fill='#fffaf1',
                            spacing=-5, stroke_width=2, stroke_fill='#15191f')
        image.convert('RGB').save(args.output_dir / name, quality=94)
        print(name, source_time)
