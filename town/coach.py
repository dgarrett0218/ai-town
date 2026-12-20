"""The Coach: learns from your REAL results and keeps the town getting better.

You fill in docs/results.csv (on GitHub, click the file, then the pencil icon) with the views
your posted videos got. Columns: title,platform,views,likes
The title must match the video's title on the dashboard (copy and paste it).

The Coach then:
  - finds which show formats and districts get the most views,
  - tells every district what worked ("lessons"),
  - picks formats: mostly what wins, plus one fresh format each run so the town keeps learning,
  - sets a "next level" goal: beat the best result so far.
"""
import csv
import io
import random
from collections import defaultdict
from pathlib import Path

from .districts import FORMATS


def load_results(path):
    p = Path(path)
    if not p.exists():
        return []
    rows = []
    try:
        text = p.read_text(encoding="utf-8-sig")
        for r in csv.DictReader(io.StringIO(text)):
            title = (r.get("title") or "").strip()
            try:
                views = int(float(str(r.get("views") or "0").replace(",", "").strip() or 0))
            except ValueError:
                continue
            if title and views >= 0:
                rows.append({"title": title, "platform": (r.get("platform") or "").strip(), "views": views})
    except (OSError, csv.Error):
        return []
    return rows


def analyse(results, videos):
    """Match results to the town's videos and summarise what works."""
    by_title = {v["title"].lower(): v for v in videos if v.get("title")}
    fmt, dist, matched = defaultdict(list), defaultdict(list), []
    for r in results:
        v = by_title.get(r["title"].lower())
        if not v:
            continue
        matched.append((r, v))
        if v.get("format"):
            fmt[v["format"]].append(r["views"])
        dist[v.get("district", "")].append(r["views"])
    avg = lambda xs: sum(xs) / len(xs) if xs else 0
    fmt_avg = {k: avg(x) for k, x in fmt.items()}
    dist_avg = {k: avg(x) for k, x in dist.items()}
    best = max(matched, key=lambda m: m[0]["views"]) if matched else None
    return {"format_avg": fmt_avg, "district_avg": dist_avg, "matched": len(matched),
            "best": {"title": best[0]["title"], "views": best[0]["views"], "format": best[1].get("format", "")} if best else None}


def lessons_text(a):
    if not a or not a["matched"]:
        return "No results recorded yet: try strong, original angles. The creator will record views in results.csv."
    parts = []
    if a["best"]:
        parts.append(f"Best video so far: \"{a['best']['title']}\" with {a['best']['views']:,} views. Next-level goal: beat {a['best']['views']:,} views.")
    if a["format_avg"]:
        ranked = sorted(a["format_avg"].items(), key=lambda x: -x[1])
        parts.append("Show formats by average views: " + ", ".join(f"{k.replace('_', ' ')} {v:,.0f}" for k, v in ranked) + ".")
    if a["district_avg"]:
        ranked = sorted(a["district_avg"].items(), key=lambda x: -x[1])
        parts.append("Districts by average views: " + ", ".join(f"{k.replace('_', ' ')} {v:,.0f}" for k, v in ranked) + ".")
    parts.append("Do more of what wins, but add one fresh twist every time; never copy your last video.")
    return " ".join(parts)


def pick_formats(n, a, recent):
    """Mostly winners, always one fresh format, never the same format twice in a run."""
    names = list(FORMATS)
    if n <= 0:
        return []
    fmt_avg = (a or {}).get("format_avg") or {}
    picks = []
    if fmt_avg:
        winners = [k for k, _ in sorted(fmt_avg.items(), key=lambda x: -x[1]) if k in FORMATS]
        picks += winners[:max(0, n - 1)]
    # fresh formats: the ones used least recently come first
    unused = [f for f in names if f not in picks]
    unused.sort(key=lambda f: (recent[::-1].index(f) if f in recent else 999), reverse=True)
    for f in unused:
        if len(picks) >= n:
            break
        picks.append(f)
    random.shuffle(picks)
    return picks[:n]
