"""Coach Sauce's weekly check-in: the easy way to feed the town your real numbers.

Every Sunday the Coach posts "📊 Coach check-in" in the GitHub app with this week's Film This videos, numbered.
Dev answers with ONE comment, any way he likes:
    1 12k, 3 800, 4 2.1k
    followers 25.3k  likes 1.12m
The Coach reads it next run: views go into docs/results.csv (so every district learns what works),
followers/likes update his account numbers. Numbers you skip are just left out."""
import csv
import datetime as dt
import os
import re

import requests

GH = "https://api.github.com"
LABEL = "checkin"
NUM = r"(\d+(?:[.,]\d+)?)\s*([km]?)"


def _gh(method, path, **kw):
    return requests.request(method, GH + path, timeout=30, headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                            "Accept": "application/vnd.github+json"}, **kw)


def to_int(n, suffix):
    v = float(n.replace(",", ""))
    return int(v * {"k": 1_000, "m": 1_000_000}.get(suffix.lower(), 1))


def parse_reply(text):
    """'1 12k, 3: 800  followers 25.3k' -> ({1: 12000, 3: 800}, {'followers': 25300})"""
    text = (text or "").lower()
    stats = {}
    for key in ("followers", "likes"):
        m = re.search(key + r"\s*[:=-]?\s*" + NUM, text)
        if m:
            stats[key] = to_int(m.group(1), m.group(2))
            text = text[:m.start()] + text[m.end():]
    views = {}
    for m in re.finditer(r"(?:^|[\s,;#])(\d{1,2})\s*[:=\-)\.]?\s+" + NUM + r"(?=$|[\s,;])", text):
        views[int(m.group(1))] = to_int(m.group(2), m.group(3))
    return views, stats


def body_for(videos):
    lines = ["## How did this week's videos do?", "",
             "Reply with **one comment**: the number of each video you posted and its views. Add followers and likes if you can.",
             "", "Example: `1 12k, 3 800, 4 2.1k  followers 25.3k  likes 1.12m`", "", "### This week's videos"]
    lines += [f"{i + 1}. {v['title']}" for i, v in enumerate(videos)]
    lines += ["", "_Skip any you didn't post. The Coach feeds your real numbers to every district so they make more of what works._"]
    return "\n".join(lines)


def collect(memory, results_path, today):
    """Read replies on open check-ins (adds rows to results.csv, updates stats), close ones older than 6 days.
    Returns (log lines, rows added)."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo or not os.environ.get("GH_TOKEN"):
        return [], 0
    out, added = [], 0
    issues = _gh("GET", f"/repos/{repo}/issues", params={"labels": LABEL, "state": "open", "per_page": 10}).json()
    for iss in [i for i in issues if isinstance(i, dict) and "pull_request" not in i]:
        listed = re.findall(r"^(\d+)\. (.+)$", iss.get("body") or "", re.M)
        titles = {int(n): t.strip() for n, t in listed}
        done = set(memory.setdefault("checkin_read", []))
        for c in _gh("GET", f"/repos/{repo}/issues/{iss['number']}/comments", params={"per_page": 50}).json():
            if not isinstance(c, dict) or c.get("id") in done or (c.get("user") or {}).get("type") == "Bot":
                continue
            views, stats = parse_reply(c.get("body"))
            rows = [(titles[n], v) for n, v in views.items() if n in titles]
            if rows:
                new_file = not results_path.exists() or results_path.stat().st_size == 0
                with open(results_path, "a", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    if new_file:
                        w.writerow(["title", "platform", "views", "likes"])
                    for t, v in rows:
                        w.writerow([t, "tiktok", v, ""])
                added += len(rows)
            if stats:
                memory.setdefault("tiktok_stats", {}).update(stats, date=today)
            memory["checkin_read"] = (memory["checkin_read"] + [c["id"]])[-200:]
            if rows or stats:
                _gh("POST", f"/repos/{repo}/issues/{iss['number']}/comments",
                    json={"body": f"Got it: {len(rows)} video(s)" + (f", {', '.join(f'{k} {v:,}' for k, v in stats.items())}" if stats else "") + ". Every district learns from these now. 💪"})
                out.append(f"Coach Sauce logged {len(rows)} result(s)" + (" and your new follower count" if "followers" in stats else ""))
        age = (dt.date.fromisoformat(today) - dt.date.fromisoformat((iss.get("created_at") or today)[:10])).days
        if age >= 6:
            _gh("PATCH", f"/repos/{repo}/issues/{iss['number']}", json={"state": "closed", "state_reason": "completed"})
    return out, added


def post(memory, today):
    """Sundays: post this week's check-in (once)."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo or not os.environ.get("GH_TOKEN") or dt.date.fromisoformat(today).weekday() != 6 or memory.get("checkin_posted") == today:
        return None
    week0 = (dt.date.fromisoformat(today) - dt.timedelta(days=7)).isoformat()
    vids = [v for v in memory.get("film_log", []) if v.get("date", "") > week0][-12:]
    if not vids:
        return None
    _gh("POST", f"/repos/{repo}/labels", json={"name": LABEL, "color": "2fd16b", "description": "Coach Sauce's weekly check-in"})
    r = _gh("POST", f"/repos/{repo}/issues", json={"title": f"📊 Coach check-in · week of {week0}", "body": body_for(vids), "labels": [LABEL]})
    memory["checkin_posted"] = today
    return f"Coach Sauce posted this week's check-in to your GitHub app (#{r.json().get('number', '?')})." if r.ok else None
