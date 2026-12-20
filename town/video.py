"""Turns a script into a finished vertical video (720x1280, 30 fps):
free Microsoft Edge voice, big word-by-word captions, a gold title and a stat card,
in the style of the reference TikTok."""
import asyncio
import math
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 720, 1280, 30
HERE = Path(__file__).parent
GOLD = (245, 197, 66)
WHITE = (255, 255, 255)
YELLOW = (255, 230, 0)

STYLES = {
    "ohio_sports": {"top": (187, 0, 0), "bottom": (40, 40, 44)},
    "national_sports": {"top": (18, 52, 120), "bottom": (8, 14, 32)},
    "kids_studio": {"top": (120, 205, 255), "bottom": (255, 236, 160)},
}


def font(size, kids=False):
    names = ("LilitaOne-Regular.ttf", "Anton-Regular.ttf") if kids else ("Anton-Regular.ttf", "LilitaOne-Regular.ttf")
    for name in names:
        p = HERE / "fonts" / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


# ----------------------------------------------------------------- voiceover
async def _tts(text, voice, mp3, rate="+8%", pitch="+0Hz"):
    import edge_tts
    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    except TypeError:  # older edge-tts always sends word boundaries
        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    words = []
    with open(mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append((chunk["offset"] / 1e7, chunk["text"]))
    return words


def voiceover(text, voice, mp3, rate="+8%", pitch="+0Hz"):
    """Returns [(start_seconds, word)], or None if the voice service is unreachable."""
    if os.environ.get("TOWN_PRACTICE") == "1" and not os.environ.get("TOWN_PRACTICE_VOICE"):
        return None
    try:
        words = asyncio.run(_tts(text, voice, mp3, rate, pitch))
        return words if words and os.path.getsize(mp3) > 1000 else None
    except Exception as e:
        print("  voice unavailable, making a captions-only video:", e)
        return None


def duration_of(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", path], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


# ------------------------------------------------------------------- drawing
def gradient(top, bottom):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return img


def centered(d, y, text, f, fill, stroke=6, stroke_fill=(0, 0, 0), max_w=W - 60):
    while d.textlength(text, font=f) > max_w and f.size > 24:
        f = ImageFont.truetype(f.path, f.size - 4) if hasattr(f, "path") else f
        if not hasattr(f, "path"):
            break
    w = d.textlength(text, font=f)
    d.text(((W - w) / 2, y), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)


def chunks(words, size=3):
    """Group timed words into caption chunks of up to `size` words."""
    out = []
    for i in range(0, len(words), size):
        group = words[i:i + size]
        out.append(group)
    return out


def draw_kids_friends(d, t):
    """Pip the robot and Pickle the frog, bobbing at the bottom."""
    bob = math.sin(t * 4) * 12
    # Pip
    x, y = 170, 1010 + bob
    d.rounded_rectangle([x - 70, y - 60, x + 70, y + 80], 26, fill=(200, 210, 225), outline=(60, 70, 90), width=6)
    d.rounded_rectangle([x - 52, y - 30, x + 52, y + 20], 14, fill=(40, 50, 70))
    for ex in (-24, 24):
        d.ellipse([x + ex - 11, y - 16, x + ex + 11, y + 6], fill=(120, 240, 255))
    d.line([x, y - 60, x, y - 100], fill=(60, 70, 90), width=6)
    d.ellipse([x - 14, y - 120, x + 14, y - 92], fill=(255, 90, 90))
    d.arc([x - 24, y + 28, x + 24, y + 60], 20, 160, fill=(60, 70, 90), width=6)
    # Pickle
    bob2 = math.sin(t * 4 + 1.6) * 16
    x, y = 550, 1040 + bob2
    d.ellipse([x - 95, y - 60, x + 95, y + 90], fill=(110, 200, 80), outline=(40, 110, 40), width=6)
    for ex in (-48, 48):
        d.ellipse([x + ex - 34, y - 110, x + ex + 34, y - 42], fill=(110, 200, 80), outline=(40, 110, 40), width=6)
        d.ellipse([x + ex - 18, y - 94, x + ex + 18, y - 58], fill=WHITE)
        d.ellipse([x + ex - 8, y - 84, x + ex + 8, y - 68], fill=(20, 20, 20))
    d.arc([x - 55, y - 10, x + 55, y + 50], 10, 170, fill=(40, 110, 40), width=7)


def draw_bubbles(d, t):
    colors = [(255, 120, 160), (255, 200, 60), (120, 220, 140), (170, 130, 255), (255, 255, 255)]
    for i in range(9):
        x = (i * 97 + 40) % W + math.sin(t * 0.8 + i) * 30
        y = H - ((t * (40 + i * 9) + i * 160) % (H + 200)) + 100
        r = 18 + (i % 4) * 10
        d.ellipse([x - r, y - r, x + r, y + r], fill=colors[i % len(colors)])


def render(script, out_path, voice):
    style = STYLES.get(script.get("district"), STYLES["national_sports"])
    base = gradient(style["top"], style["bottom"])
    kids = script.get("district") == "kids_studio"
    if not kids:  # subtle stripes for sports
        d = ImageDraw.Draw(base)
        for i in range(-H, W, 60):
            d.line([(i, H), (i + H, 0)], fill=tuple(min(255, c + 8) for c in style["bottom"]), width=14)

    narration = script["narration"].strip()
    tmp = Path(tempfile.mkdtemp())
    mp3 = str(tmp / "voice.mp3")
    words = voiceover(narration, voice, mp3)
    if words:
        total = max(duration_of(mp3), words[-1][0] + 1.0) + 0.6
    else:
        mp3 = None
        plain = narration.split()
        words = [(i * 0.36, w) for i, w in enumerate(plain)]
        total = len(plain) * 0.36 + 1.2

    caps = chunks(words)
    f_title, f_cap = font(92), font(78)
    f_stat, f_small = font(96), font(34)
    title = (script.get("top_title") or "").upper()
    stat_big, stat_small = (script.get("stat_big") or "").upper(), (script.get("stat_small") or "").upper()

    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-"]
    if mp3:
        cmd += ["-i", mp3]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"]
    if mp3:
        cmd += ["-c:a", "aac", "-b:a", "128k", "-shortest"]
    cmd += ["-movflags", "+faststart", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    n_frames = int(total * FPS)
    for fi in range(n_frames):
        t = fi / FPS
        img = base.copy()
        d = ImageDraw.Draw(img)
        if kids:
            draw_bubbles(d, t)

        # gold title, pops in during the first 0.3 s
        if title:
            centered(d, 110, title, f_title, GOLD, stroke=5, stroke_fill=(60, 40, 0))

        # stat card from 12% to 55% of the video
        if stat_big and 0.12 * total < t < 0.55 * total:
            d.rounded_rectangle([110, 290, W - 110, 520], 28, fill=(14, 14, 18), outline=WHITE, width=5)
            centered(d, 315, stat_big, f_stat, GOLD, stroke=0, max_w=W - 260)
            if stat_small:
                centered(d, 455, stat_small, f_small, WHITE, stroke=0, max_w=W - 260)

        # word-by-word captions
        cur = None
        for gi, g in enumerate(caps):
            if g[0][0] <= t:
                cur = gi
        if cur is not None:
            g = caps[cur]
            spoken = [w for w in g if w[0] <= t]
            line = " ".join(w[1] for w in g).upper()
            y = 820 if not kids else 640
            # draw whole chunk white, then re-draw the current word in yellow
            fcap = f_cap
            while d.textlength(line, font=fcap) > W - 60 and fcap.size > 40:
                fcap = ImageFont.truetype(fcap.path, fcap.size - 4)
            x = (W - d.textlength(line, font=fcap)) / 2
            for wi, (st, word) in enumerate(g):
                txt = word.upper() + (" " if wi < len(g) - 1 else "")
                col = YELLOW if spoken and word == spoken[-1][1] and wi == len(spoken) - 1 else WHITE
                d.text((x, y), txt, font=fcap, fill=col, stroke_width=7, stroke_fill=(0, 0, 0))
                x += d.textlength(txt, font=fcap)

        if kids:
            draw_kids_friends(d, t)

        # progress bar
        d.rectangle([0, H - 10, int(W * t / total), H], fill=GOLD)
        proc.stdin.write(img.tobytes())

    proc.stdin.close()
    proc.wait()
    return round(total, 1)


# =================================================================== kids
# Realistic kids episodes: real footage for every scene, Pip and Pickle as
# little hosts in the corner, a different voice for each character.

def draw_pip(d, x, y, s=1.0, talk=0.0):
    def R(a, b, c, e): return [x + a * s, y + b * s, x + c * s, y + e * s]
    d.rounded_rectangle(R(-70, -60, 70, 80), int(26 * s), fill=(205, 214, 230), outline=(50, 60, 85), width=max(3, int(6 * s)))
    d.rounded_rectangle(R(-52, -30, 52, 20), int(14 * s), fill=(40, 50, 70))
    for ex in (-24, 24):
        d.ellipse(R(ex - 11, -16, ex + 11, 6), fill=(120, 240, 255))
    d.line([x, y - 60 * s, x, y - 100 * s], fill=(50, 60, 85), width=max(3, int(6 * s)))
    d.ellipse(R(-14, -120, 14, -92), fill=(255, 90, 90))
    m = 8 + 14 * talk
    d.rounded_rectangle(R(-22, 34, 22, 34 + m), int(6 * s), fill=(50, 60, 85))


def draw_pickle(d, x, y, s=1.0, talk=0.0):
    def R(a, b, c, e): return [x + a * s, y + b * s, x + c * s, y + e * s]
    g, dk = (110, 200, 80), (40, 110, 40)
    d.ellipse(R(-95, -60, 95, 90), fill=g, outline=dk, width=max(3, int(6 * s)))
    for ex in (-48, 48):
        d.ellipse(R(ex - 34, -110, ex + 34, -42), fill=g, outline=dk, width=max(3, int(6 * s)))
        d.ellipse(R(ex - 18, -94, ex + 18, -58), fill=WHITE)
        d.ellipse(R(ex - 8, -84, ex + 8, -68), fill=(20, 20, 20))
    m = 10 + 26 * talk
    d.ellipse(R(-40, 10, 40, 10 + m), fill=(170, 40, 60), outline=dk, width=max(2, int(4 * s)))


def _run(cmd):
    subprocess.run(cmd, check=True)


def render_episode(ep, out_path, voices, landscape=False, footage_fn=None):
    """ep = {"title", "scenes": [{"speaker", "line", "footage"}]}. Returns seconds."""
    from . import footage as footage_mod
    footage_fn = footage_fn or footage_mod.clip
    w, h = (1280, 720) if landscape else (720, 1280)
    tmp = Path(tempfile.mkdtemp())
    used, credits, scenes = set(), set(), []

    for i, sc in enumerate(ep["scenes"]):
        line = sc["line"].strip()
        who = sc.get("speaker", "Narrator").strip().title()
        v = voices.get(who, voices.get("Narrator"))
        mp3 = str(tmp / f"v{i}.mp3")
        words = voiceover(line, v["voice"], mp3, v.get("rate", "+0%"), v.get("pitch", "+0Hz"))
        if words:
            dur = max(duration_of(mp3), words[-1][0] + 0.6) + 0.35
            _run(["ffmpeg", "-y", "-v", "error", "-i", mp3, "-af", f"apad=whole_dur={dur}", "-ar", "44100", "-ac", "1", str(tmp / f"a{i}.wav")])
        else:
            plain = line.split()
            words = [(k * 0.36, wd) for k, wd in enumerate(plain)]
            dur = len(plain) * 0.36 + 0.8
            _run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{dur}", str(tmp / f"a{i}.wav")])
        c = footage_fn(sc.get("footage") or line[:40], landscape, used)
        if c.get("credit"):
            credits.add(c["credit"])
        _run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", c["path"], "-t", f"{dur:.3f}",
              "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={FPS},setsar=1",
              "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(tmp / f"s{i}.mp4")])
        scenes.append({"who": who, "words": words, "dur": dur})

    for kind, ext in (("s", "mp4"), ("a", "wav")):
        (tmp / f"{kind}.txt").write_text("".join(f"file '{tmp / f'{kind}{i}.{ext}'}'\n" for i in range(len(scenes))))
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "s.txt"), "-c", "copy", str(tmp / "bg.mp4")])
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "a.txt"), "-c", "copy", str(tmp / "voice.wav")])

    total = sum(sc["dur"] for sc in scenes)
    starts, acc = [], 0.0
    for sc in scenes:
        starts.append(acc)
        acc += sc["dur"]

    big = 1.0 if landscape else 1.15
    f_cap = font(int(64 * big), kids=True)
    f_title = font(int(70 * big), kids=True)
    f_sub = font(int(40 * big), kids=True)
    f_credit = font(20)
    credit = ("Video: " + ", ".join(sorted(credits)[:3]) + " / Pexels") if credits else ""
    cap_y = h - (190 if landscape else 520)
    host_y = h - (95 if landscape else 230)
    host_s = 0.6 if landscape else 0.85

    proc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-i", str(tmp / "bg.mp4"),
        "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
        "-i", str(tmp / "voice.wav"),
        "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto[v]", "-map", "[v]", "-map", "2:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out_path)], stdin=subprocess.PIPE)

    si = 0
    for fi in range(int(total * FPS)):
        t = fi / FPS
        while si < len(scenes) - 1 and t >= starts[si + 1]:
            si += 1
        sc, lt = scenes[si], t - starts[si]
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        # opening title card
        if t < 3.0:
            a = int(255 * min(1, (3.0 - t) / 0.4))
            d.rounded_rectangle([w * 0.08, h * 0.18, w * 0.92, h * 0.18 + 200 * big], 30, fill=(255, 255, 255, int(a * 0.92)), outline=(40, 110, 40, a), width=6)
            for txt, f, y, col in (("PIP AND PICKLE", f_title, h * 0.18 + 22 * big, (60, 160, 50, a)),
                                   (ep["title"].replace("Pip and Pickle:", "").strip(), f_sub, h * 0.18 + 115 * big, (40, 50, 70, a))):
                while d.textlength(txt, font=f) > w * 0.78 and f.size > 22:
                    f = ImageFont.truetype(f.path, f.size - 3)
                d.text(((w - d.textlength(txt, font=f)) / 2, y), txt, font=f, fill=col)

        # the host who's talking pops up in a corner and "talks"
        talking = any(st <= lt < st + 0.28 for st, _ in sc["words"])
        mouth = abs(math.sin(lt * 18)) if talking else 0
        bob = math.sin(t * 5) * 6
        if sc["who"] == "Pip":
            draw_pip(d, 105 * host_s + 20, host_y + bob, host_s, mouth)
        elif sc["who"] == "Pickle":
            draw_pickle(d, w - 120 * host_s - 20, host_y + bob, host_s, mouth)

        # captions, current word in yellow
        groups = chunks(sc["words"], 4 if landscape else 3)
        cur = None
        for gi, g in enumerate(groups):
            if g[0][0] <= lt:
                cur = gi
        if cur is not None:
            g = groups[cur]
            spoken = sum(1 for st, _ in g if st <= lt)
            line = " ".join(wd for _, wd in g).upper()
            f = f_cap
            while d.textlength(line, font=f) > w - 80 and f.size > 30:
                f = ImageFont.truetype(f.path, f.size - 3)
            x = (w - d.textlength(line, font=f)) / 2
            for k, (_, wd) in enumerate(g):
                txt = wd.upper() + (" " if k < len(g) - 1 else "")
                col = YELLOW if k == spoken - 1 else WHITE
                d.text((x, cap_y), txt, font=f, fill=col, stroke_width=8, stroke_fill=(30, 30, 60))
                x += d.textlength(txt, font=f)

        if credit:
            d.text((14, h - 30), credit, font=f_credit, fill=(255, 255, 255, 200), stroke_width=2, stroke_fill=(0, 0, 0, 160))
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    proc.wait()
    return round(total, 1)
