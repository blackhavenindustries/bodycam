"""Explicit, evidence-led motion graphics for the local renderer."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps
from render import font

TYPES = {'map', 'lower_third', 'time', 'timeline', 'document', 'chapter', 'summary'}
OVERLAYS = {'lower_third', 'time'}


ANIMATION_PROFILES = {
    "standard": {"fade": .35, "reveal_start": .6, "reveal_interval": .65, "zoom_step": .0002},
    "subtle": {"fade": .2, "reveal_start": .4, "reveal_interval": .4, "zoom_step": .0001},
    "deliberate": {"fade": .5, "reveal_start": .9, "reveal_interval": .9, "zoom_step": .00015},
}

def animation_profile(data):
    name = data.get("animation", "standard")
    if name not in ANIMATION_PROFILES:
        raise ValueError(f"Unknown animation profile: {name}")
    return ANIMATION_PROFILES[name]

def item_count_at(data, time):
    profile = animation_profile(data)
    if time < profile["reveal_start"]:
        return 0
    return min(len(data.get("items", [])), 1 + int((time - profile["reveal_start"]) / profile["reveal_interval"]))

def fit_line(draw, text, face_size, max_width, bold=False, minimum=22):
    for size in range(face_size, minimum - 1, -1):
        face = font(size, bold)
        if draw.textlength(text, font=face) <= max_width:
            return face
    raise ValueError(f"Graphic text is too long to fit legibly: {text[:60]}")


def focus_point(width, height, data):
    """Find a map point or document highlight in the composited image."""
    kind = data.get("type")
    if kind not in {"map", "document"} or not data.get("image"):
        return width // 2, height // 2
    with Image.open(data["image"]) as source:
        scale = min(width * .76 / source.width, height * .75 / source.height)
        source_width, source_height = int(source.width * scale), int(source.height * scale)
    x, y = (width - source_width) // 2, int(height * .15)
    if kind == "map":
        px, py = data.get("point", (.5, .5))
    else:
        hx, hy, hw, hh = data.get("highlight", (0, 0, 1, 1))
        px, py = hx + hw / 2, hy + hh / 2
    return x + int(px * source_width), y + int(py * source_height)


def make_frame(path, width, height, data, overlay=False, item_count=None):
    kind = data.get('type')
    if kind not in TYPES:
        raise ValueError(f'Unknown motion type: {kind}')
    image = Image.new(
        'RGBA', (width, height), (0, 0, 0, 0) if kind in OVERLAYS or overlay else data.get(
            'style', {}).get(
            'background', '#15191f'))
    d = ImageDraw.Draw(image)
    style = data.get('style', {})
    accent = style.get('accent', '#ffd083')
    text = style.get('text', '#fffaf1')
    muted = style.get('muted', '#d1d8e0')
    if overlay and kind not in OVERLAYS and kind != 'chapter':
        d.rounded_rectangle(
            (width // 30,
             height // 9,
             width * 29 // 30,
             height * 8 // 9),
            14,
            fill=style.get(
                'panel',
                '#15191f'))
    m = width // 17
    if overlay and kind == 'chapter':
        title = data.get('title', '').strip()
        face = font(max(32, width // 39), True)
        length = d.textlength(title, font=face)
        if not title or length > width - 2 * m - 56:
            raise ValueError("Supply a short chapter title that fits the frame")
        y = height // 9
        d.rounded_rectangle((m, y, m + length + 54, y + face.size + 40),
                            9, fill=style.get('panel', '#15191f'))
        d.rectangle((m, y, m + 6, y + face.size + 40), fill=accent)
        d.text((m + 26, y + 14), title, font=face, fill=text)
    elif kind in OVERLAYS:
        y = int(height * (.70 if kind == 'lower_third' else .08))
        d.rounded_rectangle((m, y, int(width * .70), y + int(height * .13)), 12, fill=(16, 20, 25, 230))
        d.rectangle((m, y, m + 8, y + int(height * .13)), fill=accent)
        d.text((m + 26, y + 12), data.get('title', ''), font=fit_line(d, data.get('title', ''), max(24, width // 45), int(width*.70)-m-52, True), fill=text)
        d.text((m + 26, y + int(height * .07)), data.get('body', ''),
               font=fit_line(d, data.get('body', ''), max(24, width // 65), int(width*.70)-m-52), fill=muted)
    elif kind in {'map', 'document'}:
        if not data.get('image'):
            raise ValueError(f'{kind} requires an explicit image')
        with Image.open(data['image']) as source:
            source = ImageOps.contain(source.convert('RGB'), (int(width * .76), int(height * .75)))
            x, y = (width - source.width) // 2, int(height * .15)
            image.paste(source, (x, y))
        d = ImageDraw.Draw(image)
        if kind == 'map' and 'point' in data:
            px, py = data['point']
            if not (0 <= px <= 1 and 0 <= py <= 1):
                raise ValueError('map point must be normalized [x,y]')
            cx, cy = x + int(px * source.width), y + int(py * source.height)
            d.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=accent, outline='#15191f', width=3)
        if kind == 'document' and 'highlight' in data:
            hx, hy, hw, hh = data['highlight']
            if min(hx, hy, hw, hh) < 0 or hx + hw > 1 or hy + hh > 1:
                raise ValueError('document highlight must be normalized [x,y,w,h]')
            d.rectangle((x + int(hx * source.width), y + int(hy * source.height), x + int((hx + hw)
                        * source.width), y + int((hy + hh) * source.height)), outline=accent, width=6)
        d.text((m, 30), data.get('title', ''), font=fit_line(d, data.get('title', ''), max(24, width // 45), width-2*m, True), fill=text)
        d.text((m, height - 65), data.get('source', ''), font=fit_line(d, data.get('source', ''), max(22, width // 75), width-2*m), fill=muted)
    else:
        d.text((m, int(height * .17)), data.get('label', kind.upper()),
               font=font(max(24, width // 55), True), fill=accent)
        d.text((m, int(height * .25)), data.get('title', ''),
               font=fit_line(d, data.get('title', ''), max(36, width // 28), width-2*m, True), fill=text)
        items = data.get('items', [])
        if len(items) > 5:
            raise ValueError('Use at most five items per motion card')
        if item_count is not None:
            items = items[:item_count]
        for i, item in enumerate(items):
            d.text((m, int(height * .43) + i * int(height * .085)),
                   str(item), font=fit_line(d, str(item), max(24, width // 55), width-2*m), fill=muted)
    image.save(path)
