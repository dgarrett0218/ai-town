"""Runs the whole town once. GitHub runs this on a schedule.

    python -m town.run              # real run (needs GEMINI_API_KEY)
    TOWN_PRACTICE=1 python -m town.run   # practice run, no key needed
"""
import datetime as dt
import json
import os
import re
import traceback
from pathlib import Path

from . import districts, video
from .llm import Brain, OutOfRequests

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "docs" / "state.json"
OUT = ROOT / "out"
OUTPUTS = ROOT / "outputs"


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50] or "video"


def load(path, default):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return default


def main():
    cfg = load(ROOT / "town" / "config.json", {})
    b = cfg["brain"]
    brain = Brain(b["models"], b["seconds_between_calls"], b["max_calls_per_run"])
    state = load(STATE, {})
    memory = state.setdefault("memory", {})
    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(dt.timezone(dt.timedelta(hours=-5))).date().isoformat()
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    tag = os.environ.get("TOWN_TAG", "local")
    run_dir = OUTPUTS / today
    run_dir.mkdir(parents=True, exist_ok=True)
    (OUT / "videos").mkdir(parents=True, exist_ok=True)

    log, report, made, status = [], {}, [], {}

    def step(key, fn, *args):
        name = cfg["districts"][key]["name"]
        try:
            result, lines = fn(brain, cfg, *args)
            log.extend(lines)
            status[key] = "worked"
            return result
        except OutOfRequests as e:
            log.append(f"{name} is resting: free AI requests used up ({e}). Back next run.")
            status[key] = "resting"
        except Exception as e:
            traceback.print_exc()
            log.append(f"{name} hit a problem: {str(e)[:120]}")
            status[key] = "problem"
        return {}

    trends = step("trend_scout", districts.trend_scout, memory).get("trends", [])
    ideas = step("idea_lab", districts.idea_lab, memory, trends).get("ideas", [])
    videos = []
    videos += step("ohio_sports", districts.ohio_sports, memory).get("videos", [])
    videos += step("national_sports", districts.national_sports, memory).get("videos", [])
    kids = step("kids_studio", districts.kids_studio, memory)
    episodes = list(kids.get("episodes", []))
    if kids.get("long_episode"):
        episodes.append(kids["long_episode"])

    voices = cfg["voice"]
    for v in videos:
        kind = "kids" if v["district"] == "kids_studio" else "sports"
        fname = f"{today}-{slug(v['title'])}.mp4"
        path = OUT / "videos" / fname
        try:
            print("Rendering", fname)
            secs = video.render(v, path, voices.get(kind, voices["default"]))
        except Exception as e:
            traceback.print_exc()
            log.append(f"Couldn't render '{v['title']}': {str(e)[:100]}")
            continue
        url = f"https://github.com/{repo}/releases/download/{tag}/{fname}" if repo else fname
        tags = " ".join("#" + h.strip("#") for h in v.get("hashtags", []))
        platforms = ("YouTube Shorts (mark as Made for Kids), TikTok" if kind == "kids"
                     else "TikTok, YouTube Shorts, Instagram Reels")
        (run_dir / f"{slug(v['title'])}.md").write_text(
            f"# {v['title']}\n\nVideo: {url}\nLength: {secs}s\nPost to: {platforms}\n\n"
            f"## Caption\n{v.get('caption', '')}\n\n{tags}\n\n## Voiceover\n{v['narration']}\n\n"
            f"## Sources (check before posting)\n" + "\n".join(f"- {s}" for s in v.get("sources", []) or ["(none: original kids episode)"]) + "\n")
        made.append({"title": v["title"], "district": v["district"], "url": url, "seconds": secs,
                     "caption": v.get("caption", ""), "hashtags": v.get("hashtags", []),
                     "sources": v.get("sources", []), "date": today})

    for ep in episodes:
        long = bool(ep.get("long"))
        fname = f"{today}-{slug(ep['title'])}{'-full-episode' if long else '-short'}.mp4"
        path = OUT / "videos" / fname
        try:
            print("Rendering", fname)
            secs = video.render_episode(ep, path, cfg["kids_voices"], landscape=long)
        except Exception as e:
            traceback.print_exc()
            log.append(f"Couldn't render '{ep['title']}': {str(e)[:100]}")
            continue
        url = f"https://github.com/{repo}/releases/download/{tag}/{fname}" if repo else fname
        tags = " ".join("#" + h.strip("#") for h in ep.get("hashtags", []))
        script = "\n".join(f"**{sc.get('speaker', '')}:** {sc.get('line', '')}  _(footage: {sc.get('footage', '')})_" for sc in ep["scenes"])
        where = "YouTube (full episode, mark as Made for Kids)" if long else "YouTube Shorts (mark as Made for Kids), TikTok"
        (run_dir / f"{slug(ep['title'])}{'-full-episode' if long else ''}.md").write_text(
            f"# {ep['title']}\n\nVideo: {url}\nLength: {secs}s\nPost to: {where}\n\n## Description\n{ep.get('caption', '')}\n\n{tags}\n\n"
            f"Video footage from Pexels.\n\n## Fact check (read before posting)\n{ep.get('fact_check', '')}\n\n## Script\n{script}\n")
        made.append({"title": ep["title"] + (" (full episode)" if long else ""), "district": "kids_studio", "url": url,
                     "seconds": secs, "caption": ep.get("caption", ""), "hashtags": ep.get("hashtags", []),
                     "sources": [], "fact_check": ep.get("fact_check", ""), "date": today})

    report = {"trends": [t.get("name") for t in trends], "top_ideas": [i.get("name") for i in ideas[:3]],
              "videos": [m["title"] for m in made], "status": status}
    try:
        briefing, lines = districts.mayor(brain, cfg, report)
        log.extend(lines)
    except Exception as e:
        briefing = {"headline": f"{len(made)} videos made this run.", "do_today": [], "note": ""}
        log.append(f"Mayor couldn't write a briefing: {str(e)[:80]}")

    # --------------------------------------------------------- update state
    memory.setdefault("known_trends", []).extend(t.get("name", "") for t in trends)
    memory["known_trends"] = memory["known_trends"][-60:]
    if ideas:
        memory["ideas"] = ideas
    memory.setdefault("covered", []).extend(m["title"] for m in made if m["district"] != "kids_studio")
    memory["covered"] = memory["covered"][-40:]
    memory.setdefault("kids_episodes", []).extend(e.get("topic") or e["title"] for e in episodes)
    memory["kids_episodes"] = memory["kids_episodes"][-120:]

    totals = state.setdefault("totals", {"videos": 0, "ideas": 0, "trends": 0, "runs": 0, "ai_calls": 0, "tokens": 0})
    totals["videos"] += len(made)
    totals["ideas"] += len(ideas)
    totals["trends"] += len(trends)
    totals["runs"] += 1
    totals["ai_calls"] += brain.calls
    totals["tokens"] += brain.tokens

    stamp = now.isoformat(timespec="seconds")
    state["last_run"] = {"at": stamp, "calls": brain.calls, "tokens": brain.tokens,
                         "practice": brain.practice, "status": status}
    state["briefing"] = briefing
    state["ideas"] = memory.get("ideas", [])[:8]
    state["trends"] = (trends + state.get("trends", []))[:8]
    state["videos"] = (made + state.get("videos", []))[:40]
    state["log"] = ([{"at": stamp, "text": line} for line in log] + state.get("log", []))[:200]
    state["spent_dollars"] = 0
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=1))

    notes = f"## {briefing.get('headline', '')}\n\n" + "\n".join(f"- {x}" for x in briefing.get("do_today", []))
    notes += "\n\n### Videos\n" + "\n".join(f"- {m['title']} ({m['district'].replace('_', ' ')})" for m in made)
    notes += f"\n\nCaptions, hashtags and sources: outputs/{today}/"
    (OUT / "release_notes.md").write_text(notes)
    print("\n".join(log))
    print(f"Done: {len(made)} videos, {brain.calls} AI calls, {brain.tokens} tokens, $0 spent.")


if __name__ == "__main__":
    main()
