"""Hook Lab: finds this week's outlier videos (way more views than that channel usually gets)
on big sports YouTube channels, so the town can learn what kind of opening is working right now.

No API key and no AI request: YouTube's public feeds list each channel's latest videos with view counts.
"""
import re
import statistics
import xml.etree.ElementTree as ET

import requests

NS = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/", "yt": "http://www.youtube.com/xml/schemas/2015"}
UA = {"User-Agent": "Mozilla/5.0 (AI Town hook research)"}


def channel_id(handle, cache):
    if handle.startswith("UC") and len(handle) == 24:
        return handle
    if handle in cache:
        return cache[handle]
    try:
        r = requests.get(f"https://www.youtube.com/{handle}", headers=UA, timeout=20)
        m = re.search(r'"(?:channelId|externalId)":"(UC[\w-]{22})"', r.text) or re.search(r"channel/(UC[\w-]{22})", r.text)
        if m:
            cache[handle] = m.group(1)
            return m.group(1)
    except requests.RequestException:
        pass
    return None


def channel_videos(cid):
    r = requests.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", headers=UA, timeout=20)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    name = (root.findtext("a:title", default="", namespaces=NS) or "").strip()
    vids = []
    for e in root.findall("a:entry", NS):
        stats = e.find("m:group/m:community/m:statistics", NS)
        views = int(stats.get("views", "0")) if stats is not None else 0
        vids.append({"title": e.findtext("a:title", default="", namespaces=NS).strip(), "views": views,
                     "link": (e.find("a:link", NS).get("href") if e.find("a:link", NS) is not None else ""),
                     "published": e.findtext("a:published", default="", namespaces=NS)[:10], "channel": name})
    return vids


def find_outliers(handles, cache, min_ratio=2.0, keep=12):
    """Videos with at least min_ratio x the channel's median views, best first."""
    found, checked = [], []
    for h in handles:
        cid = channel_id(h, cache)
        if not cid:
            continue
        try:
            vids = channel_videos(cid)
        except Exception:
            continue
        views = [v["views"] for v in vids if v["views"] > 0]
        if len(views) < 5:
            continue
        med = statistics.median(views)
        checked.append(h)
        for v in vids:
            if med and v["views"] >= min_ratio * med:
                found.append(dict(v, ratio=round(v["views"] / med, 1)))
    found.sort(key=lambda v: v["ratio"], reverse=True)
    return found[:keep], checked


def as_text(outliers):
    return "\n".join(f"- {v['ratio']}x normal views: \"{v['title']}\" ({v['channel']})" for v in outliers) or "(none found this run)"
