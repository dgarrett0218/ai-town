"""Turns scripts into finished videos.

Sports & ads (vertical 720x1280): real stock-footage background tinted in the team's colours,
a show-format badge, gold title, stat card, word-by-word captions, the news source on screen.
Kids (vertical Shorts or 1280x720 full episodes): real footage for every scene, Nana and Berry
talking in the corner, a different voice for each character.
"""
import asyncio
import math
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import footage as footage_mod

FPS = 30
HERE = Path(__file__).parent
GOLD = (245, 197, 66)
WHITE = (255, 255, 255)
YELLOW = (255, 230, 0)

# Team colours: (main, accent). Keys match config.json -> ohio_sports -> teams.
TEAMS = {
    "buckeyes": ((187, 0, 0), (110, 110, 115)),
    "browns": ((255, 60, 0), (49, 29, 0)),
    "bengals": ((251, 79, 20), (10, 10, 10)),
    "guardians": ((0, 56, 93), (229, 0, 34)),
    "reds": ((198, 1, 31), (20, 20, 20)),
    "cavaliers": ((134, 0, 56), (253, 187, 48)),
    "blue_jackets": ((0, 38, 84), (206, 17, 38)),
    "crew": ((20, 20, 20), (254, 221, 0)),
    "fc_cincinnati": ((241, 93, 34), (38, 49, 103)),
    "bearcats": ((224, 1, 34), (10, 10, 10)),
    "national": ((18, 52, 120), (200, 16, 46)),
    "ad": ((255, 122, 48), (60, 20, 70)),
}
FORMAT_LABELS = {
    "hot_take": "HOT TAKE", "by_the_numbers": "BY THE NUMBERS", "nobody_talking": "NOBODY'S SAYING THIS",
    "report_card": "REPORT CARD", "overreaction": "OVERREACTION?", "rapid_three": "60-SECOND CATCH-UP",
    "sample_ad": "SAMPLE AD",
}
DEFAULT_FOOTAGE = {"ohio_sports": "football stadium lights night", "national_sports": "sports arena crowd lights",
                   "ad_studio": "city street evening"}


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


def fit(d, text, f, max_w, min_size=22):
    while d.textlength(text, font=f) > max_w and getattr(f, "size", 0) > min_size and hasattr(f, "path"):
        f = ImageFont.truetype(f.path, f.size - 3)
    return f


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
        words = asyncio.run(asyncio.wait_for(_tts(text, voice, mp3, rate, pitch), 90))
        return words if words and os.path.getsize(mp3) > 1000 else None
    except Exception as e:
        print("  voice unavailable, making a captions-only video:", e)
        return None


def duration_of(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg: " + r.stderr[-600:])


def chunks(words, size=3):
    return [words[i:i + size] for i in range(0, len(words), size)]


def _gradient(w, h, top, bottom):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return img


def _encoder(bg, w, h, audio, out_path):
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(bg),
           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-"]
    if audio:
        cmd += ["-i", str(audio)]
    cmd += ["-filter_complex", "[0:v][1:v]overlay=0:0:format=auto[v]", "-map", "[v]"]
    if audio:
        cmd += ["-map", "2:a", "-c:a", "aac", "-b:a", "128k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)


def _finish(proc):
    proc.stdin.close()
    err = proc.stderr.read().decode(errors="ignore")
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg: " + err[-600:])


def _captions(d, words, t, w, y, f_cap, per=3, stroke_col=(0, 0, 0)):
    cur = None
    groups = chunks(words, per)
    for gi, g in enumerate(groups):
        if g[0][0] <= t:
            cur = gi
    if cur is None:
        return
    g = groups[cur]
    spoken = sum(1 for st, _ in g if st <= t)
    line = " ".join(wd for _, wd in g).upper()
    f = fit(d, line, f_cap, w - 70, 30)
    x = (w - d.textlength(line, font=f)) / 2
    for k, (_, wd) in enumerate(g):
        txt = wd.upper() + (" " if k < len(g) - 1 else "")
        d.text((x, y), txt, font=f, fill=YELLOW if k == spoken - 1 else WHITE, stroke_width=8, stroke_fill=stroke_col)
        x += d.textlength(txt, font=f)


# ====================================================== sports & sample ads
def render(script, out_path, voice):
    """Vertical sports/ad video. Returns (seconds, footage_site)."""
    w, h = 720, 1280
    tmp = Path(tempfile.mkdtemp())
    main, accent = TEAMS.get(script.get("team") or "", TEAMS["ad" if script.get("district") == "ad_studio" else "national"])

    narration = script["narration"].strip()
    mp3 = tmp / "voice.mp3"
    words = voiceover(narration, voice, str(mp3))
    if words:
        total = max(duration_of(mp3), words[-1][0] + 1.0) + 0.6
        audio = mp3
    else:
        plain = narration.split()
        words = [(i * 0.36, wd) for i, wd in enumerate(plain)]
        total = len(plain) * 0.36 + 1.2
        audio = None

    # background: real footage, darkened; or a team-colour gradient
    clip = footage_mod.clip(script.get("footage") or DEFAULT_FOOTAGE.get(script.get("district"), "stadium lights"), False, set())
    bg = tmp / "bg.mp4"
    if clip["real"]:
        _run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", clip["path"], "-t", f"{total:.3f}",
              "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={FPS},setsar=1,eq=brightness=-0.12:saturation=0.75",
              "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", str(bg)])
    else:
        _gradient(w, h, main, tuple(int(c * 0.25) for c in accent)).save(tmp / "bg.png")
        _run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(tmp / "bg.png"), "-t", f"{total:.3f}", "-r", str(FPS),
              "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(bg)])

    # layer drawn once: team-colour tint top and bottom, accent bar
    base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(base)
    for y in range(h):
        edge = max(0.0, 1 - y / (h * 0.32), (y - h * 0.62) / (h * 0.38))
        a = int(200 * min(1.0, edge)) if clip["real"] else int(80 * min(1.0, edge))
        if a:
            bd.line([(0, y), (w, y)], fill=(*main, a))
    bd.rectangle([0, 0, w, 10], fill=(*accent, 255))

    f_badge, f_title, f_cap = font(30), font(84), font(76)
    f_stat, f_small, f_src = font(92), font(32), font(22)
    label = FORMAT_LABELS.get(script.get("format", ""), "")
    title = (script.get("top_title") or "").upper()
    stat_big, stat_small = (script.get("stat_big") or "").upper(), (script.get("stat_small") or "").upper()
    srcs = script.get("source_names") or []
    src_line = ("Source: " + ", ".join(srcs)) if srcs else ""
    if clip["real"]:
        src_line += ("   |   " if src_line else "") + f"Video: {clip['site']}"

    proc = _encoder(bg, w, h, audio, out_path)
    try:
        for fi in range(int(total * FPS)):
            t = fi / FPS
            img = base.copy()
            d = ImageDraw.Draw(img)
            if label:
                fb = fit(d, label, f_badge, w - 120)
                bw = d.textlength(label, font=fb) + 36
                d.rounded_rectangle([30, 40, 30 + bw, 92], 26, fill=(*accent, 235))
                d.text((48, 48), label, font=fb, fill=WHITE)
            if title:
                pop = min(1.0, t / 0.25)
                ft = fit(d, title, f_title, w - 60)
                tw = d.textlength(title, font=ft)
                d.text(((w - tw) / 2, 118 + (1 - pop) * 20), title, font=ft, fill=(*GOLD, int(255 * pop)),
                       stroke_width=5, stroke_fill=(50, 30, 0, int(255 * pop)))
            if stat_big and 0.12 * total < t < 0.55 * total:
                d.rounded_rectangle([100, 290, w - 100, 510], 28, fill=(12, 12, 16, 235), outline=(*WHITE, 255), width=5)
                fs = fit(d, stat_big, f_stat, w - 260)
                d.text(((w - d.textlength(stat_big, font=fs)) / 2, 312), stat_big, font=fs, fill=GOLD)
                if stat_small:
                    fsm = fit(d, stat_small, f_small, w - 260, 18)
                    d.text(((w - d.textlength(stat_small, font=fsm)) / 2, 445), stat_small, font=fsm, fill=WHITE)
            _captions(d, words, t, w, 800, f_cap)
            if src_line:
                fsrc = fit(d, src_line, f_src, w - 40, 14)
                d.text((20, h - 52), src_line, font=fsrc, fill=(255, 255, 255, 210), stroke_width=2, stroke_fill=(0, 0, 0, 180))
            d.rectangle([0, h - 12, int(w * t / total), h], fill=(*accent, 255))
            proc.stdin.write(img.tobytes())
    except BrokenPipeError:
        pass
    _finish(proc)
    return round(total, 1), (clip["site"] if clip["real"] else "")


# =================================================================== kids
def draw_nana(d, x, y, s=1.0, talk=0.0):
    """Nana the banana: a curved yellow banana standing up, with a face."""
    def P(a, b): return (x + a * s, y + b * s)
    yl, dk = (255, 221, 64), (150, 110, 20)
    outer = [P(-30, -130), P(-10, -100), P(20, -50), P(40, 0), P(42, 50), P(28, 95), P(5, 120)]
    inner = [P(-35, 120), P(-55, 80), P(-58, 30), P(-50, -20), P(-38, -70), P(-38, -125)]
    d.polygon(outer + inner, fill=yl, outline=dk, width=max(3, int(5 * s)))
    d.rectangle([*P(-40, -150), *P(-28, -125)], fill=(110, 80, 30))
    for ex in (-28, 8):
        d.ellipse([*P(ex - 11, -10), *P(ex + 11, 14)], fill=WHITE, outline=(40, 30, 10), width=2)
        d.ellipse([*P(ex - 5, -2), *P(ex + 5, 10)], fill=(30, 20, 10))
    for cx in (-40, 22):
        d.ellipse([*P(cx - 9, 22), *P(cx + 9, 32)], fill=(255, 150, 120))
    m = 8 + 16 * talk
    d.ellipse([*P(-20, 36), *P(4, 36 + m)], fill=(140, 40, 40), outline=(40, 30, 10), width=2)


def draw_berry(d, x, y, s=1.0, talk=0.0):
    """Berry the strawberry: red berry with seeds and green leaves."""
    def P(a, b): return (x + a * s, y + b * s)
    red, dk = (232, 40, 60), (130, 10, 30)
    d.polygon([P(-80, -40), P(-60, -70), P(0, -78), P(60, -70), P(80, -40), P(70, 20), P(35, 80), P(0, 105), P(-35, 80), P(-70, 20)],
              fill=red, outline=dk, width=max(3, int(5 * s)))
    for lx in (-45, -15, 15, 45):
        d.polygon([P(lx - 18, -72), P(lx, -105), P(lx + 18, -72)], fill=(70, 170, 60), outline=(30, 100, 30))
    for sx, sy in ((-50, 40), (45, 45), (-20, 75), (25, 78), (-60, -10), (58, -8), (0, 60)):
        d.ellipse([*P(sx - 4, sy - 6), *P(sx + 4, sy + 6)], fill=(255, 230, 120))
    for ex in (-25, 25):
        d.ellipse([*P(ex - 14, -35), *P(ex + 14, -5)], fill=WHITE, outline=(60, 10, 20), width=2)
        d.ellipse([*P(ex - 6, -25), *P(ex + 6, -11)], fill=(30, 10, 10))
    m = 10 + 22 * talk
    d.ellipse([*P(-22, 8), *P(22, 8 + m)], fill=(110, 10, 30), outline=(60, 10, 20), width=2)


def render_episode(ep, out_path, voices, landscape=False):
    """ep = {"title", "scenes": [{"speaker", "line", "footage"}]}. Returns (seconds, footage_sites)."""
    w, h = (1280, 720) if landscape else (720, 1280)
    tmp = Path(tempfile.mkdtemp())
    used, sites, scenes = set(), set(), []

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
        c = footage_mod.clip(sc.get("footage") or line[:40], landscape, used)
        if c.get("real"):
            sites.add(c["site"])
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
    f_cap, f_title, f_sub, f_credit = font(int(64 * big), kids=True), font(int(70 * big), kids=True), font(int(40 * big), kids=True), font(20)
    credit = ("Video: " + " & ".join(sorted(sites))) if sites else ""
    cap_y = h - (190 if landscape else 520)
    host_y = h - (95 if landscape else 230)
    host_s = 0.6 if landscape else 0.85
    series = ep.get("series", "Nana and Berry")
    sub = ep["title"].split(":", 1)[-1].strip()

    proc = _encoder(tmp / "bg.mp4", w, h, tmp / "voice.wav", out_path)
    si = 0
    try:
        for fi in range(int(total * FPS)):
            t = fi / FPS
            while si < len(scenes) - 1 and t >= starts[si + 1]:
                si += 1
            sc, lt = scenes[si], t - starts[si]
            img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            if t < 3.0:
                a = int(255 * min(1, (3.0 - t) / 0.4))
                d.rounded_rectangle([w * 0.08, h * 0.18, w * 0.92, h * 0.18 + 200 * big], 30, fill=(255, 248, 220, int(a * 0.94)), outline=(232, 180, 40, a), width=6)
                for txt, f, y, col in ((series.upper(), f_title, h * 0.18 + 22 * big, (220, 60, 70, a)),
                                       (sub, f_sub, h * 0.18 + 115 * big, (40, 50, 70, a))):
                    f = fit(d, txt, f, w * 0.78)
                    d.text(((w - d.textlength(txt, font=f)) / 2, y), txt, font=f, fill=col)
            talking = any(st <= lt < st + 0.28 for st, _ in sc["words"])
            mouth = abs(math.sin(lt * 18)) if talking else 0
            bob = math.sin(t * 5) * 6
            if sc["who"] == "Nana":
                draw_nana(d, 110 * host_s + 20, host_y - 25 * host_s + bob, host_s * 1.35, mouth)
            elif sc["who"] == "Berry":
                draw_berry(d, w - 100 * host_s - 20, host_y + bob, host_s, mouth)
            _captions(d, sc["words"], lt, w, cap_y, f_cap, 4 if landscape else 3, (30, 30, 60))
            if credit:
                d.text((14, h - 30), credit, font=f_credit, fill=(255, 255, 255, 200), stroke_width=2, stroke_fill=(0, 0, 0, 160))
            proc.stdin.write(img.tobytes())
    except BrokenPipeError:
        pass
    _finish(proc)
    return round(total, 1), sorted(sites)
