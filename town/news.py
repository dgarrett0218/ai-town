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


def as_text(items):
    return "\n".join(
        f"{i+1}. {h['title']} ({h['source'] or 'news'}, {h['published'][:16]})" for i, h in enumerate(items)
    )


PRACTICE_HEADLINES = [
    # Placeholders for practice runs only. Real runs use real headlines.
    {"title": f"PRACTICE HEADLINE {i}: not real news", "link": "", "source": "Practice", "published": "", "summary": ""}
    for i in range(1, 9)
]
