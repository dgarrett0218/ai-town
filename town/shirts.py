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


# ---------------------------------------------------------------- mockups (what the item looks like, for posting and listing)
GARMENT_COLORS = {"black": (24, 24, 28), "white": (242, 242, 238), "heather gray": (160, 162, 166), "navy": (28, 38, 68),
                  "sand": (214, 196, 160), "forest green": (40, 70, 52), "maroon": (102, 30, 42), "brown": (96, 70, 52),
                  "vintage black": (54, 54, 58), "sage": (150, 168, 140), "cream": (236, 226, 204), "orange": (232, 110, 30),
                  "charcoal": (64, 66, 72), "light blue": (166, 196, 222), "pink": (232, 176, 190), "red": (190, 40, 46)}


def _color(name):
    name = (name or "").lower()
    for k, v in GARMENT_COLORS.items():
        if k in name:
            return v
    return GARMENT_COLORS["black"]


def _shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def mockup(item, design_png, color, placement, path, size=1200):
    """Flat product mockup: tee, oversized tee, long sleeve / crewneck, hoodie or hat, with the design placed on it."""
    from PIL import ImageFilter
    item, placement = (item or "tee").lower(), (placement or "front").lower()
    base = _color(color)
    S = size
    img = Image.new("RGB", (S, S), (236, 238, 242))
    d = ImageDraw.Draw(img)
    sh = Image.new("L", (S, S), 0)
    sd = ImageDraw.Draw(sh)
    hat = "hat" in item or "cap" in item or "trucker" in item or "beanie" in item
    if hat:
        if "beanie" in item:
            body = [(S * .28, S * .62), (S * .3, S * .4), (S * .4, S * .27), (S * .6, S * .27), (S * .7, S * .4), (S * .72, S * .62)]
            sd.polygon(body, fill=255); sd.rectangle([S * .26, S * .6, S * .74, S * .74], fill=255)
            box = (S * .36, S * .62, S * .64, S * .72)
        else:
            sd.chord([S * .2, S * .2, S * .8, S * .96], 180, 360, fill=255)          # crown
            sd.chord([S * .24, S * .43, S * .76, S * .73], 0, 180, fill=255)        # bill, seen from the front
            box = (S * .33, S * .34, S * .67, S * .54)
    else:
        hoodie, longs = "hood" in item, any(w in item for w in ("long", "crew", "sweat", "hood"))
        wide = 1.06 if ("oversized" in item or "boxy" in item or hoodie or "crew" in item) else 1.0
        bw, top, bottom = S * .30 * wide, S * .16, S * .92
        cxm = S / 2
        sleeve_len = S * (.52 if longs else .16)
        out_k = .3 if longs else .55
        body = [(cxm - bw * .55, top), (cxm - bw * 1.0, top + S * .05), (cxm - bw * 1.0 - sleeve_len * out_k, top + S * .05 + sleeve_len),
                (cxm - bw * .9 - sleeve_len * out_k * .6, top + S * .1 + sleeve_len), (cxm - bw * .92, top + S * .22),
                (cxm - bw * .92, bottom), (cxm + bw * .92, bottom), (cxm + bw * .92, top + S * .22),
                (cxm + bw * .9 + sleeve_len * out_k * .6, top + S * .1 + sleeve_len), (cxm + bw * 1.0 + sleeve_len * out_k, top + S * .05 + sleeve_len),
                (cxm + bw * 1.0, top + S * .05), (cxm + bw * .55, top)]
        sd.polygon(body, fill=255)
        if hoodie:
            sd.ellipse([cxm - bw * .62, top - S * .1, cxm + bw * .62, top + S * .14], fill=255)
        if "back" in placement:
            box = (cxm - bw * .72, top + S * .12, cxm + bw * .72, top + S * .58)
        elif "chest" in placement:
            box = (cxm + bw * .18, top + S * .1, cxm + bw * .66, top + S * .22)
        elif "sleeve" in placement:
            box = (cxm - bw * 1.0 - sleeve_len * .3, top + S * .1, cxm - bw * .86, top + S * .1 + sleeve_len * .7)
        else:
            box = (cxm - bw * .66, top + S * (.2 if hoodie else .14), cxm + bw * .66, top + S * (.5 if hoodie else .5))
    # shadow, body, simple fabric shading
    shadow = sh.filter(ImageFilter.GaussianBlur(S * .02))
    img.paste((180, 182, 190), (int(S * .012), int(S * .02)), shadow)
    fabric = Image.new("RGB", (S, S), base)
    fd = ImageDraw.Draw(fabric)
    for i in range(40):                                   # soft vertical light falloff
        fd.rectangle([0, S * i / 40, S, S * (i + 1) / 40], fill=_shade(base, 1.06 - i * .004))
    img.paste(fabric, (0, 0), sh)
    if not hat:
        d.arc([S / 2 - S * .09, S * .1, S / 2 + S * .09, S * .22], 20, 160, fill=_shade(base, .7), width=int(S * .012))   # collar
        if "hood" in item and "back" not in placement:
            d.line([S / 2 - S * .03, S * .2, S / 2 - S * .035, S * .34], fill=_shade(base, .6), width=4)
            d.line([S / 2 + S * .03, S * .2, S / 2 + S * .035, S * .34], fill=_shade(base, .6), width=4)
            d.rectangle([S * .38, S * .7, S * .62, S * .82], outline=_shade(base, .75), width=5)
    elif "beanie" not in item:
        d.chord([S * .24, S * .43, S * .76, S * .73], 0, 180, fill=_shade(base, .78))
        d.ellipse([S * .47, S * .22, S * .53, S * .25], fill=_shade(base, .7))
    # design
    art = Image.open(design_png).convert("RGBA")
    bb = art.getbbox()
    if bb:
        art = art.crop(bb)
    bw_, bh_ = box[2] - box[0], box[3] - box[1]
    k = min(bw_ / art.width, bh_ / art.height)
    art = art.resize((max(1, int(art.width * k)), max(1, int(art.height * k))), Image.LANCZOS)
    img.paste(art, (int(box[0] + (bw_ - art.width) / 2), int(box[1] + (bh_ - art.height) / 2)), art)
    tag = ("BACK" if "back" in placement else "") if not hat else ""
    if tag:
        d.text((S * .04, S * .04), tag, fill=(90, 94, 104), font=font(int(S * .04)))
    img.save(path, quality=90)
    return path


def make_merch(idea, folder, stem):
    """Print files (dark and white ink) + one mockup in the chosen color. Returns file names."""
    folder = Path(folder)
    files = make_files({"slogan": idea["design_text"], "line2": idea.get("line2") or ""}, folder, stem)
    light = sum(_color(idea.get("color"))) > 380
    ink_file = folder / files["dark-ink" if light else "white-ink"]
    m = folder / f"{stem}-mockup.jpg"
    mockup(idea.get("item"), ink_file, idea.get("color"), idea.get("placement"), m)
    files["mockup"] = m.name
    return files
