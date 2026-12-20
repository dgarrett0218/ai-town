"""Real video footage from Pexels (free, commercial use allowed).

Needs a free PEXELS_API_KEY. Without one (or in practice mode) it makes simple
colour placeholder clips so the town still runs.
"""
import hashlib
import os
import subprocess
from pathlib import Path

import requests

CACHE = Path(__file__).resolve().parent.parent / "out" / "footage"
API = "https://api.pexels.com/videos/search"


def _placeholder(query, path, w, h):
    hue = int(hashlib.md5(query.encode()).hexdigest()[:2], 16) / 255 * 360
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-f", "lavfi",
        "-i", f"gradients=s={w}x{h}:d=6:speed=0.02:c0=0x6ec8ff:c1=0xffe27a:seed={int(hue)}",
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(path)], check=True)
    return {"path": str(path), "credit": "", "real": False}


def clip(query, landscape=False, used=None):
    """Download a clip matching `query`. Returns {"path", "credit", "real"}."""
    used = used if used is not None else set()
    CACHE.mkdir(parents=True, exist_ok=True)
    w, h = (1280, 720) if landscape else (720, 1280)
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    name = hashlib.md5(f"{query}{landscape}".encode()).hexdigest()[:12]
    if not key or os.environ.get("TOWN_PRACTICE") == "1":
        return _placeholder(query, CACHE / f"ph-{name}.mp4", w, h)
    try:
        r = requests.get(API, headers={"Authorization": key}, timeout=30, params={
            "query": query, "per_page": 15, "size": "medium",
            "orientation": "landscape" if landscape else "portrait"})
        r.raise_for_status()
        for v in r.json().get("videos", []):
            if v["id"] in used or v.get("duration", 0) < 3:
                continue
            files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
            # smallest file that is still at least our size
            short = (lambda f: min(f["width"], f["height"]))
            good = sorted([f for f in files if short(f) >= 720], key=lambda f: f["width"] * f["height"]) or \
                sorted(files, key=lambda f: -f["width"] * f["height"])
            if not good:
                continue
            path = CACHE / f"px-{v['id']}.mp4"
            if not path.exists():
                with requests.get(good[0]["link"], stream=True, timeout=120) as dl:
                    dl.raise_for_status()
                    with open(path, "wb") as f:
                        for chunk in dl.iter_content(1 << 16):
                            f.write(chunk)
            used.add(v["id"])
            return {"path": str(path), "credit": v.get("user", {}).get("name", ""), "real": True}
    except Exception as e:
        print("  footage search failed for", repr(query), e)
    return _placeholder(query, CACHE / f"ph-{name}.mp4", w, h)
