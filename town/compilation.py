"""Weekly Nana and Berry compilation: downloads this week's kids Shorts from the town's own
GitHub releases and stitches them into one landscape video for YouTube (kids watch these on TVs)."""
import datetime as dt
import subprocess
import tempfile
from pathlib import Path

import requests


def build(repo, out_path, days=7, min_eps=3):
    since = dt.date.today() - dt.timedelta(days=days)
    r = requests.get(f"https://api.github.com/repos/{repo}/releases?per_page=30", timeout=30)
    r.raise_for_status()
    assets = []
    for rel in r.json():
        for a in rel.get("assets", []):
            n = a["name"]
            if n.endswith("-short.mp4") and n[:10] >= since.isoformat() and "nana-and-berry" in n:
                assets.append((n, a["browser_download_url"]))
    assets = sorted(set(assets))[:20]
    if len(assets) < min_eps:
        print(f"  Only {len(assets)} Nana and Berry shorts this week; skipping the compilation.", flush=True)
        return None
    tmp = Path(tempfile.mkdtemp())
    parts = []
    for i, (name, url) in enumerate(assets):
        p = tmp / f"in{i}.mp4"
        with requests.get(url, stream=True, timeout=120) as resp:
            resp.raise_for_status()
            with open(p, "wb") as f:
                for chunk in resp.iter_content(1 << 20):
                    f.write(chunk)
        q = tmp / f"p{i}.mp4"
        # the vertical episode in the middle of a soft pastel screen, the same size for every part
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(p), "-f", "lavfi", "-i", "color=c=0xFFE8D2:s=1280x720:r=30",
                        "-filter_complex", "[0:v]scale=-2:720,setsar=1,fps=30[v];[1:v][v]overlay=(W-w)/2:0:shortest=1,format=yuv420p[o];"
                                           "[0:a]aresample=44100,aformat=channel_layouts=stereo[a]",
                        "-map", "[o]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "160k", str(q)],
                       check=True)
        parts.append(q)
    (tmp / "list.txt").write_text("".join(f"file '{q}'\n" for q in parts))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-c", "copy",
                    "-movflags", "+faststart", str(out_path)], check=True)
    secs = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out_path)],
                                capture_output=True, text=True).stdout or 0)
    return round(secs), len(parts)
