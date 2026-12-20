"""Free news feeds. Sports and trend videos are built ONLY from these real
headlines, so the agents don't make up scores or stories."""
import os
from urllib.parse import quote_plus

import feedparser


def google_news(query, days=2):
    q = quote_plus(f"{query} when:{days}d")
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


def reddit_search(query, days="week"):
    from urllib.parse import quote_plus as q
    return f"https://www.reddit.com/search.rss?q={q(query)}&sort=relevance&t={days}"


def headlines(urls, per_feed=6):
    if os.environ.get("TOWN_PRACTICE") == "1":
        return PRACTICE_HEADLINES[:per_feed * len(urls)]
    seen, out = set(), []
    for url in urls:
        try:
            feed = feedparser.parse(url, agent="Mozilla/5.0 AI-Town")
        except Exception:
            continue
        for e in feed.entries[:per_feed]:
            title = (e.get("title") or "").strip()
            key = title.lower()[:70]
            if not title or key in seen:
                continue
            seen.add(key)
            src = e.get("source", {}).get("title", "") if isinstance(e.get("source"), dict) else ""
            out.append({
                "title": title,
                "link": e.get("link", ""),
                "source": src,
                "published": e.get("published", ""),
                "summary": (e.get("summary") or "")[:300],
            })
    return out


def google_trends(geo="US", limit=25):
    """What people are searching for right now (Google Trends daily trending searches, free RSS)."""
    if os.environ.get("TOWN_PRACTICE") == "1":
        return [{"title": "PRACTICE trend: not real", "traffic": "100K+", "news": "Practice news headline", "link": ""}]
    out = []
    try:
        feed = feedparser.parse(f"https://trends.google.com/trending/rss?geo={geo}", agent="Mozilla/5.0 AI-Town")
        for e in feed.entries[:limit]:
            out.append({"title": (e.get("title") or "").strip(), "traffic": e.get("ht_approx_traffic", ""),
                        "news": (e.get("ht_news_item_title") or "").strip(), "link": e.get("ht_news_item_url") or e.get("link", "")})
    except Exception:
        pass
    return [x for x in out if x["title"]]


def reddit_hot(subs, per_sub=5, window="day"):
    """Today's top posts in each subreddit, with upvotes and comments when Reddit allows it."""
    if os.environ.get("TOWN_PRACTICE") == "1":
        return [{"title": "PRACTICE Reddit post: not real", "score": 900, "comments": 300, "sub": subs[0] if subs else "", "link": ""}]
    import requests
    out = []
    for sub in subs:
        got = False
        try:
            r = requests.get(f"https://www.reddit.com/r/{sub}/top.json?t={window}&limit={per_sub + 2}",
                             headers={"User-Agent": "ai-town/1.0 (trend research)"}, timeout=20)
            if r.ok:
                for c in r.json().get("data", {}).get("children", []):
                    d = c.get("data", {})
                    if d.get("stickied"):
                        continue
                    out.append({"title": d.get("title", "").strip(), "score": d.get("score", 0), "comments": d.get("num_comments", 0),
                                "sub": sub, "link": "https://www.reddit.com" + d.get("permalink", "")})
                    got = True
        except Exception:
            pass
        if not got:   # Reddit sometimes blocks cloud computers from the JSON; the RSS feed often still works
            try:
                feed = feedparser.parse(f"https://www.reddit.com/r/{sub}/top/.rss?t={window}", agent="Mozilla/5.0 AI-Town")
                for e in feed.entries[:per_sub]:
                    out.append({"title": (e.get("title") or "").strip(), "score": None, "comments": None, "sub": sub, "link": e.get("link", "")})
            except Exception:
                pass
    return [x for x in out if x["title"]]


def as_text(items):
    return "\n".join(
        f"{i+1}. {h['title']} ({h['source'] or 'news'}, {h['published'][:16]})" for i, h in enumerate(items)
    )


PRACTICE_HEADLINES = [
    # Placeholders for practice runs only. Real runs use real headlines.
    {"title": f"PRACTICE HEADLINE {i}: not real news", "link": "", "source": "Practice", "published": "", "summary": ""}
    for i in range(1, 9)
]
