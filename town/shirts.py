"""Print-ready shirt files for Printify / Printful (4500 x 5400 px, transparent, 300 dpi)."""
import re
from pathlib import Path

from PIL import Image, ImageDraw

from .video import font

W, H = 4500, 5400


def _wrap(d, text, f, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if d.textlength(test, font=f) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _fit(d, text, max_w, max_h, start=900):
    size = start
    while size > 120:
        f = font(size)
        lines = _wrap(d, text, f, max_w)
        widest = max(d.textlength(l, font=f) for l in lines)
        if widest <= max_w and len(lines) * size * 1.12 <= max_h:
            return f, lines, size
        size -= 30
    f = font(120)
    return f, _wrap(d, text, f, max_w), 120


def render(slogan, line2, path, ink):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    slogan = re.sub(r"^PRACTICE:\s*", "", slogan).upper()
    f, lines, size = _fit(d, slogan, W * 0.88, H * 0.62)
    total = len(lines) * size * 1.12 + (size * 0.7 if line2 else 0)
    y = (H - total) / 2 - H * 0.08
    for l in lines:
        x = (W - d.textlength(l, font=f)) / 2
        d.text((x, y), l, font=f, fill=ink)
        y += size * 1.12
    if line2:
        f2 = font(int(size * 0.45))
        t = line2.upper()
        d.rectangle([W * 0.3, y + size * 0.08, W * 0.7, y + size * 0.12], fill=ink)
        d.text(((W - d.textlength(t, font=f2)) / 2, y + size * 0.2), t, font=f2, fill=ink)
    img.save(path, dpi=(300, 300))


def make_files(shirt, folder, stem):
    """Two files per shirt: dark ink (for light shirts) and white ink (for dark shirts)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = {}
    for name, ink in (("dark-ink", (20, 24, 38, 255)), ("white-ink", (255, 255, 255, 255))):
        p = folder / f"{stem}-{name}.png"
        render(shirt["slogan"], shirt.get("line2") or "", p, ink)
        out[name] = p.name
    return out
