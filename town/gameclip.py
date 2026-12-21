"""Records a 15-second vertical TikTok clip of each game being played (demo mode) and writes it to out/clips/.
Run: python -m town.gameclip --changed   (games whose folder changed in the last commit)
     python -m town.gameclip pocket-passer"""
import datetime as dt
import functools
import http.server
import json
import pathlib
import shutil
import subprocess
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS, OUT = ROOT / "docs", ROOT / "out" / "clips"
CATALOG = json.loads((ROOT / "town" / "game_catalog.json").read_text())
FONT = next((f for f in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"] if pathlib.Path(f).exists()), "")


def changed_games():
    try:
        files = subprocess.run(["git", "diff", "--name-only", "HEAD~1", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    except Exception:
        files = []
    return [g for g in CATALOG["games"] if g.get("url") and any(f.startswith("docs/" + g["url"].rstrip("/") + "/") for f in files)]


def serve():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DOCS))
    h.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def record(game, port, seconds=34):
    from playwright.sync_api import sync_playwright
    tmp = OUT / "raw"
    tmp.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 540, "height": 960}, record_video_dir=str(tmp), record_video_size={"width": 540, "height": 960})
        pg = ctx.new_page()
        pg.goto(f"http://127.0.0.1:{port}/{game['url']}?demo=1")
        pg.wait_for_timeout(seconds * 1000)
        path = pg.video.path()
        ctx.close()
        b.close()
    return pathlib.Path(path)


def make_clip(game, raw):
    out = OUT / f"{game['id']}-{dt.date.today().isoformat()}.mp4"
    font = f":fontfile={FONT}" if FONT else ""
    top = f"drawtext=text='CAN YOU BEAT THIS?'{font}:fontsize=86:fontcolor=white:borderw=8:bordercolor=black:x=(w-tw)/2:y=250"
    bot = f"drawtext=text='Free game  -  link in bio'{font}:fontsize=54:fontcolor=0xffc72c:borderw=6:bordercolor=black:x=(w-tw)/2:y=380"
    vf = f"scale=1080:1920:flags=lanczos,{top},{bot},format=yuv420p"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "2.5", "-i", str(raw), "-t", "15", "-vf", vf, "-r", "30",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an", "-movflags", "+faststart", str(out)], check=True)
    (OUT / f"{game['id']}-caption.txt").write_text(
        f"I made a free {game.get('sport', '').lower()} game. Can you beat my score? 🎮 Play free: link in bio\n"
        f"#{game['name'].replace(' ', '')} #{game.get('sport', 'sports').lower()} #gaming #freegame #browsergame\n")
    return out


def main(args):
    if "--changed" in args:
        games = changed_games()
    else:
        games = [g for g in CATALOG["games"] if g["id"] in args or not args]
    games = [g for g in games if g.get("url")]
    if not games:
        print("No game changed: no clip needed.")
        return
    srv = serve()
    for g in games:
        raw = record(g, srv.server_address[1])
        print("Clip made:", make_clip(g, raw))
    srv.shutdown()
    shutil.rmtree(OUT / "raw", ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1:])
