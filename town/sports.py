"""Sports stories from ONLY these sources: ESPN, Bleacher Report, NFL.com, NBA.com, MLB.com, theScore.

- ESPN and MLB.com are read straight from their own RSS feeds.
- Bleacher Report, NFL.com and NBA.com have no public feed, so they are read through
  Google News restricted to that one site (site:nfl.com etc.), and every result is
  checked again: anything not published by one of the five sources is thrown away.
- Only recent stories are kept (default: last 36 hours), newest first.
"""
import calendar
import os
import re
import time
from urllib.parse import quote_plus, urlparse

import feedparser

ALLOWED = {
    "espn.com": "ESPN",
    "bleacherreport.com": "Bleacher Report",
    "nfl.com": "NFL.com",
    "nba.com": "NBA.com",
    "mlb.com": "MLB.com",
    "thescore.com": "theScore",
}
ESPN_FEEDS = {
    "nfl": "https://www.espn.com/espn/rss/nfl/news",
    "nba": "https://www.espn.com/espn/rss/nba/news",
    "mlb": "https://www.espn.com/espn/rss/mlb/news",
    "college_football": "https://www.espn.com/espn/rss/ncf/news",
    "college_basketball": "https://www.espn.com/espn/rss/ncb/news",
    "nhl": "https://www.espn.com/espn/rss/nhl/news",
    "mma": "https://www.espn.com/espn/rss/mma/news",
    "boxing": "https://www.espn.com/espn/rss/boxing/news",
}
SPORT_LABELS = {"nfl": "NFL", "nba": "NBA", "mlb": "MLB", "college_football": "College football",
                "college_basketball": "College basketball", "nhl": "NHL", "mma": "UFC/MMA", "boxing": "Boxing"}
# Sports without a working ESPN feed, read through Google News limited to approved sites
SITE_TOPICS = {"Golf": [("espn.com", "golf")],
               "Fantasy": [("espn.com", "fantasy"), ("nfl.com", "fantasy"), ("nba.com", "fantasy")]}
MLB_FEEDS = {
    "mlb": "https://www.mlb.com/feeds/news/rss.xml",
    "guardians": "https://www.mlb.com/guardians/feeds/news/rss.xml",
    "reds": "https://www.mlb.com/reds/feeds/news/rss.xml",
}
SITE_SEARCH = ["bleacherreport.com", "nfl.com", "nba.com", "espn.com", "thescore.com"]


def allowed_source(url):
    host = (urlparse(url or "").hostname or "").lower()
    for domain, name in ALLOWED.items():
        if host == domain or host.endswith("." + domain):
            return name
    return None


def _google_site(query, site, days):
    q = quote_plus(f"{query} site:{site} when:{days}d")
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


def _clean(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def _entries(url, via_google=False, sport=""):
    try:
        feed = feedparser.parse(url, agent="Mozilla/5.0 (AI-Town news reader)")
    except Exception as e:
        print("  feed failed:", url[:80], e)
        return []
    out = []
    for e in feed.entries:
        if via_google:
            src = e.get("source") or {}
            src_url = src.get("href", "") if isinstance(src, dict) else ""
            name = allowed_source(src_url)
            title = re.sub(r"\s+-\s+[^-]+$", "", e.get("title", "")).strip()  # drop " - ESPN" suffix
        else:
            name = allowed_source(e.get("link", "")) or allowed_source(url)
            title = (e.get("title") or "").strip()
        if not name or not title:
            continue  # not one of the five approved sources: thrown away
        stamp = e.get("published_parsed") or e.get("updated_parsed")
        if not stamp:
            continue  # no date, so we can't prove it's recent
        out.append({
            "title": title,
            "summary": "" if via_google else _clean(e.get("summary", ""))[:300],
            "link": e.get("link", ""),
            "source": name,
            "sport": sport,
            "ts": calendar.timegm(stamp),
        })
    return out


def stories(keywords=None, max_age_hours=36, skip_links=(), skip_titles=(), limit=20, sports=None):
    """Recent stories from the five approved sources, newest first.

    keywords: if given, keep only stories that mention one of them (e.g. Ohio teams).
    """
    if os.environ.get("TOWN_PRACTICE") == "1":
        return list(PRACTICE)
    sports = sports or list(ESPN_FEEDS)
    found = []
    for s in sports:
        if s in ESPN_FEEDS:
            found += _entries(ESPN_FEEDS[s], sport=SPORT_LABELS.get(s, ""))
    for f in MLB_FEEDS.values():
        found += _entries(f, sport="MLB")
    if keywords:
        # one search per team name per site, so smaller teams don't get crowded out
        for site in SITE_SEARCH:
            for k in keywords:
                found += _entries(_google_site(f'"{k}"', site, 2), via_google=True)
    else:
        for site in SITE_SEARCH[:3]:
            found += _entries(_google_site("", site, 1), via_google=True)
        for label, pairs in SITE_TOPICS.items():
            for site, word in pairs:
                found += _entries(_google_site(word, site, 2), via_google=True, sport=label)

    now = time.time()
    seen, keep = set(skip_titles), []
    skip_links = set(skip_links)
    words = [k.lower() for k in (keywords or [])]
    for st in sorted(found, key=lambda x: -x["ts"]):
        age_h = (now - st["ts"]) / 3600
        if age_h > max_age_hours or age_h < -2:
            continue
        key = re.sub(r"[^a-z0-9 ]", "", st["title"].lower())[:60]
        if key in seen or st["link"] in skip_links:
            continue
        text = (st["title"] + " " + st["summary"]).lower()
        if words and not any(re.search(r"\b" + re.escape(w) + r"\b", text) for w in words):
            continue
        seen.add(key)
        st["hours_ago"] = round(age_h, 1)
        keep.append(st)
        if len(keep) >= limit:
            break
    return keep


def as_text(items):
    """Numbered list for the AI, with a buzz tag when the national desk measured it."""
    return _as_text(items)


def _as_text(items):
    return "\n".join(
        f"{i + 1}. [{s['source']}{', ' + s['sport'] if s.get('sport') else ''}, {s['hours_ago']}h ago{', BUZZ ' + str(s['buzz']) if s.get('buzz') else ''}] {s['title']}" + (f" | {s['summary']}" if s["summary"] else "")
        for i, s in enumerate(items))


PRACTICE = [
    {"title": "PRACTICE STORY 1: not real news", "summary": "Placeholder used only in practice runs.", "link": "https://www.espn.com/practice-1", "source": "ESPN", "ts": 0, "hours_ago": 2.0},
    {"title": "PRACTICE STORY 2: not real news", "summary": "Placeholder used only in practice runs.", "link": "https://www.nfl.com/practice-2", "source": "NFL.com", "ts": 0, "hours_ago": 5.0},
    {"title": "PRACTICE STORY 3: not real news", "summary": "Placeholder used only in practice runs.", "link": "https://bleacherreport.com/practice-3", "source": "Bleacher Report", "ts": 0, "hours_ago": 7.0},
]
