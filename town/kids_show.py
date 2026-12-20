"""Nana and Berry: the cartoon show.

The characters are the stars: big, centered, blinking, bouncing, with mouths that move with their
voices and faces that change (happy, surprised, silly). They live in a little world (kitchen,
garden, night sky) and watch real footage on their TV ("Let's look!").

Each episode: theme intro with a jingle -> the story -> a chant kids repeat -> a goodbye.
"""
import math
import random
import subprocess
import tempfile
import wave
from pathlib import Path

import cairocffi as cairo
from PIL import Image, ImageDraw

from . import footage as footage_mod
from .video import FPS, _encoder, _finish, _run, duration_of, font, voiceover

CATCH = {"intro": ("Berry", "It's Nana and Berry time!"),
         "chant_lead": ("Nana", "Say it with us, friends!"),
         "bye": [("Nana", "Bye-bye, friends! Stay curious!"), ("Berry", "Bye-bye! See you next time!")]}

# ------------------------------------------------------------------ layout
def layout(w, h):
    if h > w:   # phone (Shorts / TikTok)
        return {"tv": (60, 130, w - 120, 380), "counter": int(h * 0.865), "nana": (int(w * 0.30), int(h * 0.865), 1.0),
                "berry": (int(w * 0.72), int(h * 0.865), 1.0), "cap_y": 548, "logo": (w // 2, 310), "chant": (w // 2, 548, w - 60)}
    return {"tv": (70, 70, 640, 360), "counter": int(h * 0.86), "nana": (int(w * 0.66), int(h * 0.86), 0.78),
            "berry": (int(w * 0.86), int(h * 0.86), 0.78), "cap_y": 120, "logo": (390, 250), "chant": (390, 470, 640)}


# ------------------------------------------------------------------ helpers
def rgb(c, a=1.0):
    return (c[0] / 255, c[1] / 255, c[2] / 255, a)


def ellipse(ctx, cx, cy, rx, ry):
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(max(rx, 0.01), max(ry, 0.01))
    ctx.arc(0, 0, 1, 0, 2 * math.pi)
    ctx.restore()


def rounded(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def fill_stroke(ctx, fill, stroke, width):
    ctx.set_source_rgba(*fill) if isinstance(fill, tuple) else ctx.set_source(fill)
    ctx.fill_preserve()
    ctx.set_source_rgba(*stroke)
    ctx.set_line_width(width)
    ctx.stroke()


def face(ctx, cx, cy, s, mouth, blink, look, mood, skin, eye_size=1.0):
    """Eyes, brows, cheeks and mouth, centered at (cx, cy)."""
    ink = (0.16, 0.1, 0.06, 1)
    ex, er = 30 * s, 22 * s * eye_size
    surprised = mood == "surprised"
    for side in (-1, 1):
        x = cx + side * ex
        ellipse(ctx, x, cy, er * 0.82, er * (1.15 if surprised else 1.0))
        fill_stroke(ctx, (1, 1, 1, 1), ink, 3 * s)
        ellipse(ctx, x + look * 6 * s, cy + 3 * s, er * 0.46, er * 0.55)
        ctx.set_source_rgba(*ink)
        ctx.fill()
        ellipse(ctx, x + look * 6 * s - er * 0.18, cy - er * 0.12, er * 0.16, er * 0.16)
        ctx.set_source_rgba(1, 1, 1, 1)
        ctx.fill()
        if blink > 0:   # eyelid comes down
            ctx.save()
            ellipse(ctx, x, cy, er * 0.86, er * 1.2)
            ctx.clip()
            ctx.rectangle(x - er, cy - er * 1.3, er * 2, er * 2.6 * blink)
            ctx.set_source_rgba(*skin)
            ctx.fill()
            ctx.restore()
        # brows
        lift = 10 * s if surprised else (2 * s if mood == "silly" else 0)
        ctx.set_line_width(4.5 * s)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_source_rgba(*ink)
        ctx.move_to(x - 12 * s, cy - er - 6 * s - lift + (side * 3 * s if mood == "silly" else 0))
        ctx.curve_to(x - 4 * s, cy - er - 12 * s - lift, x + 4 * s, cy - er - 12 * s - lift, x + 12 * s, cy - er - 7 * s - lift)
        ctx.stroke()
    for side in (-1, 1):   # cheeks
        ellipse(ctx, cx + side * 52 * s, cy + 28 * s, 13 * s, 8 * s)
        ctx.set_source_rgba(1, 0.45, 0.5, 0.45)
        ctx.fill()
    my = cy + 40 * s
    if surprised and mouth < 0.2:
        ellipse(ctx, cx, my + 4 * s, 9 * s, 12 * s)
        fill_stroke(ctx, (0.45, 0.08, 0.12, 1), ink, 3 * s)
    elif mouth > 0.08:
        open_ = 6 * s + 26 * s * mouth
        ctx.move_to(cx - 24 * s, my)
        ctx.curve_to(cx - 18 * s, my + open_ * 1.3, cx + 18 * s, my + open_ * 1.3, cx + 24 * s, my)
        ctx.curve_to(cx + 10 * s, my + 4 * s, cx - 10 * s, my + 4 * s, cx - 24 * s, my)
        ctx.close_path()
        fill_stroke(ctx, (0.45, 0.08, 0.12, 1), ink, 3 * s)
        ellipse(ctx, cx, my + open_ * 0.75, 10 * s, max(1, open_ * 0.28))
        ctx.set_source_rgba(1, 0.5, 0.55, 1)
        ctx.fill()
    else:
        ctx.set_line_width(4.5 * s)
        ctx.set_source_rgba(*ink)
        ctx.move_to(cx - 20 * s, my)
        ctx.curve_to(cx - 10 * s, my + 14 * s, cx + 10 * s, my + 14 * s, cx + 20 * s, my)
        ctx.stroke()
        if mood == "silly":
            ellipse(ctx, cx + 6 * s, my + 12 * s, 8 * s, 9 * s)
            fill_stroke(ctx, (1, 0.45, 0.55, 1), ink, 2.5 * s)


def limbs(ctx, x, y_hip, y_shoulder, half_w, s, wave, feet_y, color):
    """Little arms with white gloves and legs with shoes."""
    ink = (0.16, 0.1, 0.06, 1)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for side in (-1, 1):   # legs
        lx = x + side * 22 * s
        for col, lw in ((ink, 13 * s), (color, 8 * s)):
            ctx.set_source_rgba(*col)
            ctx.set_line_width(lw)
            ctx.move_to(lx, y_hip)
            ctx.line_to(lx, feet_y - 8 * s)
            ctx.stroke()
        ellipse(ctx, lx + side * 6 * s, feet_y - 4 * s, 18 * s, 9 * s)
        fill_stroke(ctx, (0.85, 0.2, 0.3, 1), ink, 2.5 * s)
    for side in (-1, 1):   # arms
        sx = x + side * half_w
        a = (-0.6 - wave * 1.4) if side == 1 else (-0.6 - wave * 0.5)
        hx, hy = sx + side * math.cos(a) * 60 * s, y_shoulder - math.sin(-a) * 60 * s + 40 * s
        for col, lw in ((ink, 12 * s), (color, 7 * s)):
            ctx.set_source_rgba(*col)
            ctx.set_line_width(lw)
            ctx.move_to(sx, y_shoulder)
            ctx.curve_to(sx + side * 25 * s, y_shoulder + 10 * s, hx - side * 10 * s, hy + 10 * s, hx, hy)
            ctx.stroke()
        ellipse(ctx, hx, hy, 13 * s, 13 * s)
        fill_stroke(ctx, (1, 1, 1, 1), ink, 2.5 * s)


def draw_nana(ctx, x, feet, s, mouth=0.0, blink=0.0, look=0.0, mood="happy", squash=1.0, wave=0.0):
    """Nana the banana: tall, curved, calm and clever."""
    H = 400 * s * squash
    top = feet - 40 * s - H
    yl = (1.0, 0.87, 0.3, 1)
    limbs(ctx, x, feet - 52 * s, top + H * 0.55, 46 * s, s, wave, feet, (0.97, 0.78, 0.2, 1))
    ctx.save()
    ctx.move_to(x - 10 * s, top + 22 * s)
    ctx.curve_to(x + 70 * s, top + 90 * s, x + 78 * s, top + H * 0.75, x + 28 * s, top + H)
    ctx.curve_to(x + 10 * s, top + H + 14 * s, x - 30 * s, top + H + 12 * s, x - 48 * s, top + H - 8 * s)
    ctx.curve_to(x - 72 * s, top + H * 0.7, x - 66 * s, top + 120 * s, x - 34 * s, top + 22 * s)
    ctx.close_path()
    g = cairo.LinearGradient(x - 70 * s, 0, x + 70 * s, 0)
    g.add_color_stop_rgba(0, 1.0, 0.93, 0.45, 1)
    g.add_color_stop_rgba(0.55, 1.0, 0.85, 0.25, 1)
    g.add_color_stop_rgba(1, 0.93, 0.7, 0.12, 1)
    fill_stroke(ctx, g, (0.62, 0.43, 0.08, 1), 5 * s)
    ctx.move_to(x + 20 * s, top + 60 * s)   # banana ridge line
    ctx.curve_to(x + 46 * s, top + H * 0.45, x + 40 * s, top + H * 0.8, x + 14 * s, top + H - 6 * s)
    ctx.set_source_rgba(0.85, 0.65, 0.12, 0.7)
    ctx.set_line_width(4 * s)
    ctx.stroke()
    rounded(ctx, x - 32 * s, top - 10 * s, 22 * s, 38 * s, 7 * s)   # stem
    fill_stroke(ctx, (0.45, 0.3, 0.1, 1), (0.3, 0.2, 0.06, 1), 3 * s)
    ctx.restore()
    face(ctx, x - 8 * s, top + H * 0.36, s, mouth, blink, look, mood, yl, eye_size=0.95)


def draw_berry(ctx, x, feet, s, mouth=0.0, blink=0.0, look=0.0, mood="happy", squash=1.0, wave=0.0):
    """Berry the strawberry: small, round, giggly."""
    H = 270 * s * squash
    top = feet - 40 * s - H
    limbs(ctx, x, feet - 50 * s, top + H * 0.5, 78 * s, s, wave, feet, (0.86, 0.15, 0.25, 1))
    ctx.move_to(x, top + H + 10 * s)
    ctx.curve_to(x - 70 * s, top + H * 0.8, x - 118 * s, top + H * 0.3, x - 96 * s, top + 40 * s)
    ctx.curve_to(x - 80 * s, top + 6 * s, x - 30 * s, top + 8 * s, x, top + 22 * s)
    ctx.curve_to(x + 30 * s, top + 8 * s, x + 80 * s, top + 6 * s, x + 96 * s, top + 40 * s)
    ctx.curve_to(x + 118 * s, top + H * 0.3, x + 70 * s, top + H * 0.8, x, top + H + 10 * s)
    ctx.close_path()
    g = cairo.RadialGradient(x - 30 * s, top + 70 * s, 10 * s, x, top + H * 0.5, 140 * s)
    g.add_color_stop_rgba(0, 1.0, 0.45, 0.52, 1)
    g.add_color_stop_rgba(1, 0.82, 0.08, 0.22, 1)
    fill_stroke(ctx, g, (0.5, 0.04, 0.12, 1), 5 * s)
    rnd = random.Random(7)
    for i in range(16):   # seeds
        sx = x + (rnd.random() - 0.5) * 150 * s
        sy = top + 50 * s + rnd.random() * (H - 70 * s)
        if abs(sx - x) < 70 * s and top + H * 0.22 < sy < top + H * 0.62:
            continue   # keep the face clear
        if abs(sx - x) > (100 - (sy - top) / H * 60) * s:
            continue
        ellipse(ctx, sx, sy, 4 * s, 6.5 * s)
        ctx.set_source_rgba(1, 0.9, 0.45, 1)
        ctx.fill()
    for i in range(5):   # leafy cap
        a = -math.pi / 2 + (i - 2) * 0.55
        ctx.save()
        ctx.translate(x, top + 26 * s)
        ctx.rotate(a + math.pi / 2)
        ctx.move_to(0, 0)
        ctx.curve_to(-20 * s, -10 * s, -16 * s, -50 * s, 0, -58 * s)
        ctx.curve_to(16 * s, -50 * s, 20 * s, -10 * s, 0, 0)
        fill_stroke(ctx, (0.3, 0.72, 0.3, 1), (0.12, 0.42, 0.14, 1), 3 * s)
        ctx.restore()
    rounded(ctx, x - 5 * s, top - 30 * s, 10 * s, 34 * s, 5 * s)
    fill_stroke(ctx, (0.3, 0.6, 0.25, 1), (0.12, 0.42, 0.14, 1), 2.5 * s)
    face(ctx, x, top + H * 0.42, s * 0.95, mouth, blink, look, mood, (0.95, 0.25, 0.35, 1), eye_size=1.15)


# ------------------------------------------------------------------ sets
SETS = {
    "kitchen": {"wall": ((255, 236, 214), (255, 214, 190)), "counter": (196, 132, 82), "front": (238, 182, 120), "frame": (255, 255, 255)},
    "garden": {"wall": ((150, 214, 255), (210, 240, 255)), "counter": (90, 178, 80), "front": (120, 200, 96), "frame": (255, 250, 230)},
    "night": {"wall": ((32, 40, 96), (70, 60, 140)), "counter": (120, 98, 170), "front": (150, 128, 200), "frame": (255, 230, 150)},
}


def draw_set(path, w, h, name):
    """The room (with a hole where the TV footage shows through)."""
    st = SETS.get(name, SETS["kitchen"])
    L = layout(w, h)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    ctx = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, 0, h)
    g.add_color_stop_rgba(0, *rgb(st["wall"][0]))
    g.add_color_stop_rgba(1, *rgb(st["wall"][1]))
    ctx.rectangle(0, 0, w, h)
    ctx.set_source(g)
    ctx.fill()
    rnd = random.Random(3)
    if name == "night":
        for _ in range(70):
            ellipse(ctx, rnd.random() * w, rnd.random() * L["counter"], 2, 2)
            ctx.set_source_rgba(1, 1, 0.9, 0.5 + rnd.random() * 0.5)
            ctx.fill()
        ellipse(ctx, w * 0.85, h * 0.08 + 20, 38, 38)
        ctx.set_source_rgba(1, 0.95, 0.7, 1)
        ctx.fill()
    elif name == "garden":
        ellipse(ctx, w * 0.12, 70, 50, 50)
        ctx.set_source_rgba(1, 0.85, 0.3, 1)
        ctx.fill()
        for cx, cy in ((w * 0.75, 60), (w * 0.3, 40)):
            for dx, r in ((-30, 26), (0, 36), (30, 26)):
                ellipse(ctx, cx + dx, cy + 10, r, r * 0.8)
                ctx.set_source_rgba(1, 1, 1, 0.9)
                ctx.fill()
        for i in range(0, w, 46):   # fence
            rounded(ctx, i + 6, L["counter"] - 150, 30, 150, 10)
            ctx.set_source_rgba(1, 1, 1, 0.85)
            ctx.fill()
    else:
        for _ in range(40):   # polka dots
            ellipse(ctx, rnd.random() * w, rnd.random() * L["counter"], 7, 7)
            ctx.set_source_rgba(1, 1, 1, 0.35)
            ctx.fill()
        for fx, col in ((w * 0.08, (120, 200, 255)), (w * 0.86, (255, 150, 170))):   # little wall pictures
            rounded(ctx, fx - 22, L["counter"] - 120, 44, 54, 6)
            fill_stroke(ctx, rgb(col, 0.9), rgb((150, 100, 70)), 4)
    # the TV / window frame (the footage shows through the hole)
    tx, ty, tw, th = L["tv"]
    rounded(ctx, tx - 16, ty - 16, tw + 32, th + 32, 30)
    fill_stroke(ctx, rgb(st["frame"]), rgb((60, 50, 90)), 6)
    ctx.set_operator(cairo.OPERATOR_CLEAR)
    rounded(ctx, tx, ty, tw, th, 18)
    ctx.fill()
    ctx.set_operator(cairo.OPERATOR_OVER)
    # counter
    cy = L["counter"]
    ctx.rectangle(0, cy, w, 26)
    ctx.set_source_rgba(*rgb(st["counter"]))
    ctx.fill()
    ctx.rectangle(0, cy + 26, w, h - cy)
    ctx.set_source_rgba(*rgb(st["front"]))
    ctx.fill()
    for i in range(3):   # drawers
        dw = w / 3
        rounded(ctx, i * dw + 18, cy + 50, dw - 36, h - cy - 70, 14)
        ctx.set_source_rgba(1, 1, 1, 0.18)
        ctx.fill()
    surf.write_to_png(str(path))


# ------------------------------------------------------------------ sound
def jingle(path, secs=2.6, sr=44100):
    """A happy little marimba tune for the intro."""
    import array
    notes = [(0.0, 523.3), (0.18, 659.3), (0.36, 784.0), (0.54, 1046.5), (0.9, 784.0), (1.08, 1046.5), (1.3, 1318.5)]
    chord = [(1.6, f) for f in (523.3, 659.3, 784.0, 1046.5)]
    buf = [0.0] * int(secs * sr)
    for start, f in notes + chord:
        i0 = int(start * sr)
        for i in range(int(0.9 * sr)):
            if i0 + i >= len(buf):
                break
            t = i / sr
            env = math.exp(-t * 6.5)
            buf[i0 + i] += env * (math.sin(2 * math.pi * f * t) + 0.35 * math.sin(2 * math.pi * f * 4 * t) * math.exp(-t * 20)) * 0.22
    peak = max(1e-6, max(abs(v) for v in buf))
    data = array.array("h", (int(max(-1, min(1, v / peak * 0.8)) * 32767) for v in buf))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(data.tobytes())


def envelope(wav_path, dur):
    """How loud the voice is in each video frame (for the mouth)."""
    import array
    try:
        with wave.open(str(wav_path)) as wf:
            sr, n, ch = wf.getframerate(), wf.getnframes(), wf.getnchannels()
            raw = array.array("h", wf.readframes(n))
    except Exception:
        return []
    if ch > 1:
        raw = raw[::ch]
    per = max(1, int(sr / FPS))
    out = []
    for i in range(0, len(raw), per):
        seg = raw[i:i + per]
        out.append(math.sqrt(sum(v * v for v in seg) / max(1, len(seg))) / 32768 if seg else 0.0)
    peak = max(out) if out else 0
    return [min(1.0, v / (peak * 0.6)) if peak else 0.0 for v in out]


# ------------------------------------------------------------------ captions (PIL)
def bubble(img, words, lt, speaker_x, y, w, f):
    """A white speech bubble with 3 words at a time; the word being said turns pink."""
    if not words:
        return
    groups = [words[i:i + 3] for i in range(0, len(words), 3)]
    cur = groups[0]
    for g in groups:
        if lt >= g[0][0] - 0.05:
            cur = g
    d = ImageDraw.Draw(img)
    texts = [x[1].upper() for x in cur]
    widths = [d.textlength(t + " ", font=f) for t in texts]
    tw = sum(widths)
    bw, bh = min(w - 40, tw + 60), f.size + 44
    bx = max(20, min(w - 20 - bw, speaker_x - bw / 2))
    d.rounded_rectangle([bx, y, bx + bw, y + bh], 34, fill=(255, 255, 255, 245), outline=(60, 50, 90, 255), width=5)
    tx = min(max(speaker_x, bx + 40), bx + bw - 40)
    d.polygon([(tx - 18, y + bh - 3), (tx + 18, y + bh - 3), (tx, y + bh + 30)], fill=(255, 255, 255, 245))
    d.line([(tx - 18, y + bh), (tx, y + bh + 30), (tx + 18, y + bh)], fill=(60, 50, 90, 255), width=5)
    x = bx + (bw - tw) / 2 + 6
    for (st, _), t, ww in zip(cur, texts, widths):
        col = (236, 64, 122) if st <= lt else (50, 50, 90)
        d.text((x, y + 20), t, font=f, fill=col)
        x += ww


# ------------------------------------------------------------------ render
def build_scenes(ep):
    """Adds the intro, the chant and the goodbye around the story scenes."""
    sc = [{"speaker": CATCH["intro"][0], "line": CATCH["intro"][1], "kind": "intro", "mood": "happy", "footage": ep["scenes"][0].get("footage", "")}]
    sc += [dict(s, kind="story") for s in ep["scenes"]]
    chant = (ep.get("chant") or "").strip()
    if chant:
        last_f = ep["scenes"][-1].get("footage", "")
        sc.append({"speaker": CATCH["chant_lead"][0], "line": CATCH["chant_lead"][1], "kind": "story", "mood": "happy", "footage": last_f})
        sc.append({"speaker": "Nana", "line": chant, "kind": "chant", "mood": "happy", "footage": last_f})
        sc.append({"speaker": "Berry", "line": chant, "kind": "chant", "mood": "silly", "footage": last_f})
    for who, line in CATCH["bye"]:
        sc.append({"speaker": who, "line": line, "kind": "bye", "mood": "happy", "footage": ep["scenes"][-1].get("footage", "")})
    return sc


def render_show(ep, out_path, voices, landscape=False):
    """Renders a full Nana and Berry episode. Returns (seconds, footage_sites)."""
    w, h = (1280, 720) if landscape else (720, 1280)
    L = layout(w, h)
    tmp = Path(tempfile.mkdtemp())
    set_name = ep.get("set") if ep.get("set") in SETS else "kitchen"
    draw_set(tmp / "set.png", w, h, set_name)
    jingle(tmp / "jingle.wav")
    scenes, used, sites = [], set(), set()
    tx, ty, tw, th = L["tv"]
    for i, sc in enumerate(build_scenes(ep)):
        who = sc.get("speaker", "Narrator").strip().title()
        v = voices.get(who, voices.get("Narrator"))
        mp3 = str(tmp / f"v{i}.mp3")
        words = voiceover(sc["line"], v["voice"], mp3, v.get("rate", "+0%"), v.get("pitch", "+0Hz"))
        if words:
            dur = max(duration_of(mp3), words[-1][0] + 0.5) + (0.25 if sc["kind"] != "intro" else 0.6)
            _run(["ffmpeg", "-y", "-v", "error", "-i", mp3, "-af", f"apad=whole_dur={dur}", "-ar", "44100", "-ac", "1", str(tmp / f"a{i}.wav")])
        else:   # no voice service (practice): a quiet stand-in so timing still works
            plain = sc["line"].split()
            words = [(k * 0.34, wd) for k, wd in enumerate(plain)]
            dur = len(plain) * 0.34 + 0.7
            expr = "0.3*sin(2*PI*180*t)*abs(sin(2*PI*3*t))"
            _run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc={expr}:s=44100:d={dur:.3f}", "-ac", "1", str(tmp / f"a{i}.wav")])
        if sc["kind"] == "intro":
            dur = max(dur, 2.8)
            _run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp / f"a{i}.wav"), "-i", str(tmp / "jingle.wav"),
                  "-filter_complex", f"[0:a]adelay=500|500[v];[1:a]volume=0.55[j];[v][j]amix=inputs=2:duration=longest:normalize=0,apad=whole_dur={dur}",
                  "-ar", "44100", "-ac", "1", str(tmp / f"b{i}.wav")])
            (tmp / f"b{i}.wav").replace(tmp / f"a{i}.wav")
            words = [(t + 0.5, wd) for t, wd in words]
        env = envelope(tmp / f"a{i}.wav", dur)
        c = footage_mod.clip(sc.get("footage") or sc["line"][:40], landscape, used)
        if c.get("real"):
            sites.add(c["site"])
        # the room with the footage playing on its TV
        _run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", c["path"], "-loop", "1", "-i", str(tmp / "set.png"), "-t", f"{dur:.3f}",
              "-filter_complex", f"color=c=black:s={w}x{h}:r={FPS}[base];[0:v]scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},setsar=1,fps={FPS}[tv];"
                                 f"[base][tv]overlay={tx}:{ty}:shortest=1[a];[1:v]format=rgba[s];[a][s]overlay=0:0:shortest=1,format=yuv420p",
              "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", str(tmp / f"s{i}.mp4")])
        scenes.append({"who": who, "words": words, "dur": dur, "env": env, "kind": sc["kind"], "mood": sc.get("mood", "happy"), "line": sc["line"]})

    for kind, ext in (("s", "mp4"), ("a", "wav")):
        (tmp / f"{kind}.txt").write_text("".join(f"file '{tmp / f'{kind}{i}.{ext}'}'\n" for i in range(len(scenes))))
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "s.txt"), "-c", "copy", str(tmp / "bg.mp4")])
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "a.txt"), "-c", "copy", str(tmp / "voice.wav")])

    total = sum(s["dur"] for s in scenes)
    starts, acc = [], 0.0
    for s in scenes:
        starts.append(acc)
        acc += s["dur"]
    f_cap = font(54 if not landscape else 46, kids=True)
    f_logo = font(96 if not landscape else 84, kids=True)
    f_chant = font(70 if not landscape else 60, kids=True)
    f_credit = font(20)
    credit = ("Video: " + " & ".join(sorted(sites))) if sites else ""
    rnd = random.Random(11)
    blinks = {"Nana": sorted(rnd.uniform(0, total) for _ in range(int(total / 3) + 1)),
              "Berry": sorted(rnd.uniform(0, total) for _ in range(int(total / 2.6) + 1))}
    nx, nf, ns = L["nana"]
    bx, bf, bs = L["berry"]
    sub = ep["title"].split(":", 1)[-1].strip()

    proc = _encoder(tmp / "bg.mp4", w, h, tmp / "voice.wav", out_path)
    si = 0
    try:
        for fi in range(int(total * FPS)):
            t = fi / FPS
            while si < len(scenes) - 1 and t >= starts[si + 1]:
                si += 1
            sc, lt = scenes[si], t - starts[si]
            k = int(lt * FPS)
            amp = sc["env"][k] if k < len(sc["env"]) else 0.0
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            ctx = cairo.Context(surf)
            state = {}
            for name in ("Nana", "Berry"):
                talking = sc["who"] == name or sc["kind"] == "bye" and False
                mouth = amp if sc["who"] == name else 0.0
                blink = 0.0
                for bt in blinks[name]:
                    if 0 <= t - bt < 0.14:
                        blink = 1 - abs((t - bt) - 0.07) / 0.07
                other_x = bx if name == "Nana" else nx
                me_x = nx if name == "Nana" else bx
                look = max(-1, min(1, (other_x - me_x) / 300)) if sc["who"] not in (name, "Narrator") else 0.0
                mood = sc["mood"] if sc["who"] == name else ("surprised" if sc["mood"] == "surprised" else "happy")
                if sc["kind"] in ("intro", "chant", "bye"):
                    hop = abs(math.sin((t * 2.2 + (0.5 if name == "Berry" else 0)) * math.pi)) * 26
                    squash = 1 + 0.05 * math.sin(t * 2.2 * 2 * math.pi)
                    wave = 0.5 + 0.5 * math.sin(t * 9)
                else:
                    hop = 0.0
                    squash = 1 + (0.035 * amp if sc["who"] == name else 0.012 * math.sin(t * 2 + (1 if name == "Berry" else 0)))
                    wave = (0.35 + 0.35 * math.sin(lt * 5)) if sc["who"] == name else 0.0
                state[name] = (mouth, blink, look, mood, squash, wave, hop)
            m, b_, lk, md, sq, wv, hop = state["Nana"]
            draw_nana(ctx, nx, nf - hop, ns, m, b_, lk, md, sq, wv)
            m, b_, lk, md, sq, wv, hop = state["Berry"]
            draw_berry(ctx, bx, bf - hop, bs, m, b_, lk, md, sq, wv)
            surf.flush()
            img = Image.frombuffer("RGBA", (w, h), bytes(surf.get_data()), "raw", "BGRa", 0, 1).copy()
            d = ImageDraw.Draw(img)
            if sc["kind"] == "intro":   # the show's logo pops onto the TV
                pop = min(1.0, lt / 0.35)
                size = int(f_logo.size * (0.6 + 0.4 * pop + 0.04 * math.sin(lt * 8)))
                fl = font(size, kids=True)
                lx, ly = L["logo"]
                for txt, col, dy in (("NANA", (255, 214, 64), -size * 0.62), ("& BERRY", (236, 64, 90), size * 0.42)):
                    tw_ = d.textlength(txt, font=fl)
                    d.text((lx - tw_ / 2, ly + dy - size / 2), txt, font=fl, fill=col, stroke_width=8, stroke_fill=(60, 40, 90))
                sw = d.textlength(sub, font=f_cap)
                d.text((w / 2 - min(sw, w - 60) / 2, ty + th + 34), sub, font=f_cap if sw < w - 60 else font(36, kids=True),
                       fill=(60, 40, 90), stroke_width=4, stroke_fill=(255, 255, 255))
            elif sc["kind"] == "chant":   # big words kids say along with
                ws = sc["words"]
                said = sum(1 for st, _ in ws if st <= lt)
                txt = " ".join(x[1].upper() for x in ws)
                ccx, cy0, cmax = L["chant"]
                fc = f_chant
                while d.textlength(txt, font=fc) > cmax and fc.size > 30:
                    fc = font(fc.size - 4, kids=True)
                x0 = ccx - d.textlength(txt, font=fc) / 2
                y0 = cy0 + math.sin(t * 6) * 6
                for j, (_, wd) in enumerate(ws):
                    word = wd.upper() + " "
                    d.text((x0, y0), word, font=fc, fill=(255, 214, 64) if j < said else (255, 255, 255), stroke_width=7, stroke_fill=(60, 40, 90))
                    x0 += d.textlength(word, font=fc)
            else:
                spx = nx if sc["who"] == "Nana" else (bx if sc["who"] == "Berry" else w / 2)
                bubble(img, sc["words"], lt, spx, L["cap_y"], w, f_cap)
            if credit:
                d.text((14, h - 30), credit, font=f_credit, fill=(255, 255, 255, 220), stroke_width=2, stroke_fill=(0, 0, 0, 160))
            proc.stdin.write(img.tobytes())
    except BrokenPipeError:
        pass
    _finish(proc)
    return round(total, 1), sorted(sites)
