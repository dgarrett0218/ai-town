"""Dev's daily orders from the Mayor, as an issue in the GitHub app (it pings his phone).
He checks the boxes as he does them; the next morning the Mayor reads which were done, closes the old orders and posts new ones.
Nothing private goes in here: tasks only, no money amounts, no customer details."""
import datetime as dt
import os
import re

import requests

GH = "https://api.github.com"
LABEL = "orders"
BOX = re.compile(r"^- \[( |x|X)\] (.+?)(?: \(~\d+ min\))?(?::.*)?$", re.M)


def _gh(method, path, **kw):
    return requests.request(method, GH + path, timeout=30, headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                            "Accept": "application/vnd.github+json"}, **kw)


def body_for(b, run_name, minutes_cap):
    out = [f"## {b.get('headline', '')}", ""]
    if b.get("orders"):
        out += [f"### Do these today (about {b.get('minutes', 0)} of your {minutes_cap} minutes)", "Check each box when it's done: the Mayor learns from what you do and skip.", ""]
        out += [f"- [ ] {o['task']} (~{o['minutes']} min): {o['why']}" for o in b["orders"]]
        out.append("")
    if b.get("picks"):
        out += ["### The Mayor's top 3 today"] + [f"{i + 1}. **{p['district']}:** {p['pitch']} · {p.get('money', '')} · ~{p.get('minutes', '?')} min · pays in ~{p.get('days_to_cash', '?')} days. {p['why']}"
                                                  for i, p in enumerate(b["picks"])] + [""]
    low = [g for g in b.get("grades", []) if g.get("grade") not in ("A", "")]
    if b.get("grades"):
        out += ["### Report card", " · ".join(f"{g['district']} **{g['grade']}**" for g in b["grades"])]
        out += [f"- {g['district']} sent back: {g['fix']}" for g in low if g.get("fix")] + [""]
    wr = b.get("week_review")
    if wr:
        out += ["### Week review", f"- **Worked:** {wr.get('worked', '')}", f"- **Cut:** {wr.get('cut', '')}", f"- **Double down:** {wr.get('double_down', '')}", ""]
    if b.get("next_level"):
        out += [f"**Next level:** {b['next_level']}", ""]
    out.append("_Full details on your dashboard: https://dgarrett0218.github.io/ai-town/_")
    return "\n".join(out)


def read_done(body):
    """[(task, done)] from an orders issue body."""
    return [(m.group(2).strip(), m.group(1).lower() == "x") for m in BOX.finditer(body or "")]


def post(briefing, run_name, today, memory, minutes_cap=120):
    """Returns a log line. Morning: close old orders (recording what was done) and open today's. Afternoon: add to today's."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo or not os.environ.get("GH_TOKEN"):
        return "Mayor's orders: no GitHub token here, so they're on the dashboard only."
    _gh("POST", f"/repos/{repo}/labels", json={"name": LABEL, "color": "ffc72c", "description": "The Mayor's daily orders"})   # 422 if it exists: fine
    open_ = _gh("GET", f"/repos/{repo}/issues", params={"labels": LABEL, "state": "open", "per_page": 20}).json()
    open_ = [i for i in open_ if isinstance(i, dict) and "pull_request" not in i]
    title = f"🏛️ Mayor's orders · {dt.date.fromisoformat(today).strftime('%a %b %-d')}"
    todays = [i for i in open_ if i.get("title") == title]
    hist = memory.setdefault("orders_history", [])
    for i in open_:
        if i in todays:
            continue
        for task, done in read_done(i.get("body")):
            hist.append({"date": (i.get("created_at") or "")[:10], "task": task[:120], "done": done})
        _gh("PATCH", f"/repos/{repo}/issues/{i['number']}", json={"state": "closed", "state_reason": "completed"})
    memory["orders_history"] = hist[-80:]
    if not briefing.get("orders"):
        return "Mayor's orders: nothing new to post."
    if todays:
        issue = todays[0]
        extra = "\n".join(f"- [ ] {o['task']} (~{o['minutes']} min): {o['why']}" for o in briefing["orders"]
                          if o["task"] not in (issue.get("body") or ""))
        if not extra:
            return "Mayor's orders: today's list already has these."
        _gh("PATCH", f"/repos/{repo}/issues/{issue['number']}", json={"body": (issue.get("body") or "") + f"\n\n### Added this {run_name}\n" + extra})
        _gh("POST", f"/repos/{repo}/issues/{issue['number']}/comments", json={"body": f"The Mayor added {extra.count('- [ ]')} order(s) this {run_name}."})
        return f"Mayor's orders: added to today's list in the GitHub app (#{issue['number']})."
    r = _gh("POST", f"/repos/{repo}/issues", json={"title": title, "body": body_for(briefing, run_name, minutes_cap), "labels": [LABEL]})
    return f"Mayor's orders posted to your GitHub app (#{r.json().get('number', '?')})." if r.ok else f"Mayor's orders couldn't be posted ({r.status_code})."
