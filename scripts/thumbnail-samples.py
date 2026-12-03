from pathlib import Path
import subprocess
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

ff = str(next(Path('tools/ffmpeg').rglob('ffmpeg.exe')).resolve())
out = Path('deliverables/thumbnails/samples'); out.mkdir(parents=True, exist_ok=True)
items = [(870, 'OFFICER', 'STOPPED', '01-officer-stopped.jpg'),
         (270, 'ROADSIDE', 'STOP', '02-marked-cruiser.jpg'),
         (920, 'MEDICAL', 'RESPONSE', '03-medical-response.jpg')]
font = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 102)
small = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 27)
for second, first, second_line, name in items:
    raw = out / (name + '.png')
    subprocess.run([ff, '-v','error','-y','-ss',str(second),'-i','source/original.webm',
                    '-frames:v','1','-vf','scale=1280:720',str(raw)],check=True)
    image = ImageEnhance.Contrast(Image.open(raw).convert('RGB')).enhance(1.12).convert('RGBA')
    raw.unlink()
    shade = Image.new('RGBA', image.size); px=shade.load()
    for x in range(850):
        alpha = int(220 * max(0, min(1, (850-x)/300)))
        for y in range(720): px[x,y]=(9,15,22,alpha)
    image=Image.alpha_composite(image,shade); draw=ImageDraw.Draw(image)
    draw.rectangle((58,72,116,79),fill='#f8c770')
    draw.text((58,103),'EUSTIS  /  JULY 2022',font=small,fill='#f8c770')
    draw.text((51,233),first,font=font,fill='white',stroke_width=2,stroke_fill='#111820')
    draw.text((51,350),second_line,font=font,fill='#ffd083',stroke_width=2,stroke_fill='#111820')
    draw.text((58,641),'BODYCAM FOOTAGE',font=small,fill='white',stroke_width=2,stroke_fill='#111820')
    image.convert('RGB').save(out/name, quality=95, subsampling=0)
    print(name,second,image.size)


