"""Portal Scout: once a week, reads the public 'new' and 'sports' pages of CrazyGames and Poki (one request per page)
and lists which games are there, so Game Studio copies genres that are already working instead of guessing."""
import os
import re

import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.9"}
PAGES = {
    "crazygames_new": ["https://www.crazygames.com/new"],
    "crazygames_sports": ["https://www.crazygames.com/c/sports", "https://www.crazygames.com/t/sports"],
    "crazygames_hot": ["https://www.crazygames.com/hot", "https://www.crazygames.com/"],
    "poki_new": ["https://poki.com/en/new"],
    "poki_sports": ["https://poki.com/en/sports", "https://poki.com/en/c/sports"],
    "poki_popular": ["https://poki.com/en/popular", "https://poki.com/en"],
}
PATTERNS = [r'href="(?:https://www\.crazygames\.com)?/game/([a-z0-9-]+)"', r'href="(?:https://poki\.com)?/en/g/([a-z0-9-]+)"']
SMALL = {"of", "to", "in", "on", "vs", "the", "a", "and"}


def _title(slug):
    words = slug.split("-")
    return " ".join(w if w in SMALL and i else (w.upper() if len(w) <= 2 and w.isalpha() else w.capitalize()) for i, w in enumerate(words))


def titles_from(html):
    seen, out = set(), []
    for pat in PATTERNS:
        for slug in re.findall(pat, html):
            if slug not in seen:
                seen.add(slug)
                out.append(_title(slug))
    return out


def fetch(name, timeout=20):
    """Returns (url, [titles in page order]) or (None, [])."""
    for url in PAGES[name]:
        try:
            r = requests.get(url, headers=UA, timeout=timeout)
            if r.status_code != 200:
                continue
            out = titles_from(r.text)
            if len(out) >= 5:
                return url, out[:40]
        except requests.RequestException:
            continue
    return None, []


def scout(previous=None):
    """previous = last week's {page: [titles]}. Returns (lists, report) with what's new on each list."""
    if os.environ.get("TOWN_PRACTICE") == "1":
        return {}, {}
    previous = previous or {}
    lists, report = {}, {}
    for name in PAGES:
        url, titles = fetch(name)
        if not titles:
            continue
        lists[name] = titles
        old = previous.get(name, [])
        report[name] = {"url": url, "top": titles[:12], "new_this_week": [t for t in titles[:20] if old and t not in old][:8]}
    return lists, report
