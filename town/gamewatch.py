"""Game watcher: runs every 30 minutes on GitHub. Costs nothing unless an Ohio game just ended.
When one does, it grades Dev's Pick and writes the postgame Film This script right away,
then publishes it as a GitHub release so Dev's phone gets a notification."""
import datetime as dt
import json
import os
import sys
from pathlib import Path

from . import districts, games_espn, picks as picks_book, sports
from .llm import Brain
from .run import ROOT, STATE, slug

OUT = ROOT / "out"


def main():
    practice = os.environ.get("TOWN_PRACTICE") == "1"
    cfg = json.loads((ROOT / "town" / "config.json").read_text())
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    now_et = dt.datetime.now(dt.timezone.utc).astimezone(dt.timezone(dt.timedelta(hours=-5)))
    today = now_et.date().isoformat()
    try:
        games = games_espn.ohio_games(now_et.date(), back_days=1, ahead_days=0)
    except Exception as e:
        print("ESPN not reachable:", e)
        return 0
    graded = picks_book.grade(state, games)
    done = state.setdefault("postgame_done", [])
    fresh = []
    for g in games:
        if g["status"] != "final" or not g.get("id") or g["id"] in done:
            continue
        hours = (now_et - dt.datetime.fromisoformat(g["when"])).total_seconds() / 3600
        if hours <= 9 or practice:          # started in the last 9 hours = ended recently
            fresh.append(g)
    if not fresh and not graded:
        print("No Ohio game just ended. Nothing to do.")
        return 0

    b = cfg["brain"]
    budget = state.get("budget", {})
    used = budget.get("used", 0) if budget.get("date") == today else 0
    used_lite = budget.get("used_lite", 0) if budget.get("date") == today else 0
    main_left, lite_left = max(0, b["daily_ai_requests"] - used), max(0, b.get("lite_daily_ai_requests", 0) - used_lite)
    lite = main_left < 1
    brain = Brain(os.environ.get("GEMINI_API_KEY", "").strip(), b["lite_models"] if lite else b["models"], b["seconds_between_calls"],
                  min(2, lite_left if lite else main_left), practice)
    brain.skills = {}
    notes, made = [], []
    for g in fresh[:2]:
        stories_ = sports.stories(keywords=[g["name"].split()[-1]], max_age_hours=12, limit=8)
        rec = picks_book.record_text(state) if state.get("picks") else ""
        pick = next((p for p in state.get("picks", []) if p.get("game_id") == g["id"]), None)
        prompt = f"""You are Scarlet, Dev's Ohio sports writer. An Ohio game JUST ended. Be first with the reaction.
Final from ESPN's scoreboard (fact): {g['line']}
Fresh stories (ESPN, Bleacher Report, NFL.com, NBA.com, MLB.com, theScore only):
{sports.as_text(stories_) or "(none yet: stick to the final score and record)"}
{f"Dev picked {pick['pick_team']} ({pick['pick_score']}) before the game. That pick was {'RIGHT' if pick.get('result') == 'W' else 'WRONG'}. Mention it: own it if wrong, flex if right." if pick and pick.get('result') else ""}
{rec}
Write a 60 to 75 second postgame reaction Dev reads to camera: first line is his gut reaction to the result, then the one stat or moment that decided it,
then what it means for the season, then a question for the comments. 150 to 190 words, his voice, facts only from above.
Reply as {{"title": "video title", "film_script": "...", "cards": [{{"type": "card | count | vs | list", "when": "3 to 6 exact words from film_script", "text": "card: short text. count: ONE number like 112. vs: 'NUMBER, NAME ; NUMBER, NAME' like '21, GIANTS ; 13, BROWNS'. list: 'a ; b ; c'", "label": "1-2 words"}}],
Write more opinion than play-by-play: one or two key moments, then what YOU think it means.
"captions": {{"tiktok": "caption + 3 to 5 hashtags", "youtube_title": "Shorts title under 70 characters", "instagram": "caption + hashtags", "facebook": "caption"}}}}"""
        out = brain.ask(prompt, districts.HOUSE_RULES, label="Postgame", practice_answer={
            "title": "PRACTICE postgame", "film_script": " ".join(["PRACTICE postgame script, not real."] * 20),
            "cards": [{"type": "vs", "when": "PRACTICE postgame script", "text": "20, BROWNS ; 17, PRACTICE", "label": "FINAL"}],
            "captions": {"tiktok": "Practice #browns", "youtube_title": "Practice", "instagram": "Practice", "facebook": "Practice"}})
        script = districts._str(out.get("film_script"))
        if len(script.split()) < 60:
            continue
        cards = [c for c in (out.get("cards") or []) if isinstance(c, dict) and districts._str(c.get("when")) and districts._str(c.get("text"))][:5]
        film = {"date": today, "run": "postgame", "title": districts._str(out.get("title"), g["line"]), "script": script,
                "cards": [{"type": districts._str(c.get("type"), "card").lower(), "when": districts._str(c.get("when")), "text": districts._str(c.get("text"))[:60],
                           "label": districts._str(c.get("label"))[:24]} for c in cards],
                "desk": "ohio_sports", "sources": [g["link"]] + [s["link"] for s in stories_[:3]],
                "captions": out.get("captions") if isinstance(out.get("captions"), dict) else {}}
        state["film_today"] = ([film] + [f for f in state.get("film_today", []) if f.get("date") == today])[:5]
        state["film_this"] = film
        done.append(g["id"])
        made.append(film)
        folder = ROOT / "outputs" / today
        folder.mkdir(parents=True, exist_ok=True)
        lines = "".join(f"{c['type'].upper()}: {c['when']} | {c['text']}" + (f" | {c['label']}" if c["label"] else "") + "\n" for c in film["cards"])
        (folder / f"POSTGAME-FILM-THIS-{slug(film['title'])[:40]}.txt").write_text(
            f"POSTGAME: FILM THIS NOW (60-75 seconds)\n{film['title']}\n{g['line']}\n\n{script}\n\nFacts from:\n" + "".join(f"- {u}\n" for u in film["sources"])
            + "\n--- For the AI Editor (save next to your clip with the same name) ---\n" + lines, encoding="utf-8")
        notes.append(f"## 🚨 Postgame: film this now\n**{g['line']}**\n\n{script}\n\n" + (f"**TikTok caption:** {film['captions'].get('tiktok', '')}\n\n" if film["captions"] else ""))
    state.setdefault("postgame_done", done)
    state["postgame_done"] = state["postgame_done"][-100:]
    for p in graded:
        notes.append(f"Dev's Pick: {'✅ called it' if p['result'] == 'W' else '❌ missed'}: picked {p['pick_team']}, final {p['final']}. Record: {picks_book.record(state)['text']}")
    if brain.requests:
        key = "used_lite" if lite else "used"
        budget = state.setdefault("budget", {"date": today, "used": 0})
        if budget.get("date") != today:
            budget.update({"date": today, "used": 0, "used_lite": 0})
        budget[key] = budget.get(key, 0) + brain.requests
    STATE.write_text(json.dumps(state, indent=1))
    if made:
        OUT.mkdir(exist_ok=True)
        (OUT / "postgame_notes.md").write_text("\n\n".join(notes), encoding="utf-8")
        print("POSTGAME READY:", ", ".join(f["title"] for f in made))
        gh_out = os.environ.get("GITHUB_OUTPUT")
        if gh_out:
            with open(gh_out, "a") as f:
                f.write("postgame=yes\n")
    else:
        print("\n".join(notes) or "Nothing new.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
