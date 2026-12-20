"""Real video footage, free for videos that make money.

Order: Pexels first, then Pixabay, then a soft colour placeholder.
Needs free keys as GitHub secrets: PEXELS_API_KEY and/or PIXABAY_API_KEY.
"""
import hashlib
import os
import subprocess
from pathlib import Path

import requests

CACHE = Path(__file__).resolve().parent.parent / "out" / "footage"
PEXELS = "https://api.pexels.com/videos/search"
PIXABAY = "https://pixabay.com/api/videos/"


def _download(url, path):
    if path.exists() and path.stat().st_size > 10_000:
        return True
    try:
        with requests.get(url, stream=True, timeout=120) as dl:
            dl.raise_for_status()
            with open(path, "wb") as f:
                for chunk in dl.iter_content(1 << 16):
                    f.write(chunk)
        return path.stat().st_size > 10_000
    except Exception as e:
        print("  footage download failed:", e)
        if path.exists():
            path.unlink()
        return False


def _placeholder(query, w, h):
    seed = int(hashlib.md5(query.encode()).hexdigest()[:4], 16) % 1000
    path = CACHE / f"ph-{w}x{h}-{seed}.mp4"
    if not path.exists():
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-f", "lavfi",
            "-i", f"gradients=s={w}x{h}:d=6:speed=0.02:c0=0x6ec8ff:c1=0xffe27a:seed={seed}",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(path)], check=True)
    return {"path": str(path), "credit": "", "site": "", "real": False}


def _pexels(query, landscape, used, key):
    r = requests.get(PEXELS, headers={"Authorization": key}, timeout=30, params={
        "query": query, "per_page": 15, "size": "medium",
        "orientation": "landscape" if landscape else "portrait"})
    r.raise_for_status()
    for v in r.json().get("videos", []):
        vid = f"px{v['id']}"
        if vid in used or v.get("duration", 0) < 3:
            continue
        files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width") and f.get("height")]
        good = sorted([f for f in files if min(f["width"], f["height"]) >= 720], key=lambda f: f["width"] * f["height"]) \
            or sorted(files, key=lambda f: -f["width"] * f["height"])
        if good and _download(good[0]["link"], CACHE / f"{vid}.mp4"):
            used.add(vid)
            return {"path": str(CACHE / f"{vid}.mp4"), "credit": v.get("user", {}).get("name", ""), "site": "Pexels", "real": True}
    return None


def _pixabay(query, landscape, used, key):
    r = requests.get(PIXABAY, timeout=30, params={"key": key, "q": query[:100], "safesearch": "true", "per_page": 15})
    r.raise_for_status()
    for v in r.json().get("hits", []):
        vid = f"pb{v['id']}"
        if vid in used or v.get("duration", 0) < 3:
            continue
        sizes = v.get("videos", {})
        pick = None
        for name in ("medium", "large", "small"):
            f = sizes.get(name) or {}
            if f.get("url") and min(f.get("width", 0), f.get("height", 0)) >= 540:
                pick = f
                break
        if pick and _download(pick["url"], CACHE / f"{vid}.mp4"):
            used.add(vid)
            return {"path": str(CACHE / f"{vid}.mp4"), "credit": v.get("user", ""), "site": "Pixabay", "real": True}
    return None


def clip(query, landscape=False, used=None):
    """Find a clip for `query`. Returns {"path", "credit", "site", "real"}."""
    used = used if used is not None else set()
    CACHE.mkdir(parents=True, exist_ok=True)
    w, h = (1280, 720) if landscape else (720, 1280)
    query = (query or "nature").strip()[:80]
    if os.environ.get("TOWN_PRACTICE") == "1":
        return _placeholder(query, w, h)
    for name, fn, env in (("Pexels", _pexels, "PEXELS_API_KEY"), ("Pixabay", _pixabay, "PIXABAY_API_KEY")):
        key = os.environ.get(env, "").strip()
        if not key:
            continue
        try:
            found = fn(query, landscape, used, key)
            if found:
                return found
        except Exception as e:
            print(f"  {name} search failed for {query!r}: {e}")
    return _placeholder(query, w, h)
