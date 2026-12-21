"""Every district of the town. Each one asks the brain for work and returns
what it made plus lines for the town's activity log."""
import datetime as dt
import json
import os
import random
import re

from urllib.parse import quote_plus

from . import news, sports

HOUSE_RULES = """You work inside AI Town, a team of AI agents helping an Ohio-based content creator earn money.
Rules you never break:
- Be truthful. For news or sports, use ONLY facts in the stories you are given (headline and summary). Never invent scores, stats, quotes, injuries, trades or records. If a detail isn't given, don't state it. Opinions are fine; made-up facts are not.
- No game footage, league logos or copyrighted music: videos are the creator's own takes, graphics and voice.
- No gambling picks, betting odds, politics, or anything mean about real people.
- Original work only: no copying other creators. Avoid tired AI phrases like "game-changer", "buckle up", "let's dive in", "in today's video".
- Stay in your own lane: do only your district's job. Don't plan for other districts or connect ideas across them; the Mayor does that.
- Answer with JSON only, exactly in the shape asked for."""

VIDEO_SHAPE = """{
  "format": "the format key you were given",
  "team": "which team it's about: one of TEAM_KEYS, or national",
  "title": "upload title, under 70 characters, specific and curious, no clickbait lies",
  "top_title": "1 to 4 punchy words shown big in gold at the top",
  "stat_big": "short number, grade or word for the stat card (only from the facts given), or empty",
  "stat_small": "label under the stat, or empty",
  "narration": "the full voiceover, 70 to 110 words, spoken like a real fan talking to a friend; the first sentence must make people stop scrolling",
  "footage": "2 to 5 words to search a stock video site for a calm background clip, generic with no logos or real players, e.g. 'football stadium lights night', 'basketball hoop slow motion', 'baseball field sunset'",
  "caption": "post caption, 1 to 2 sentences, ends with a question",
  "hashtags": ["5 to 8 hashtags without the # sign"],
  "story_ids": [numbers of the stories you used],
  "film_script": "ONLY for the first video (empty for the rest): a 60 to 75 second version Dev reads to camera himself, 150 to 190 words, in his voice. Line 1 is the hook (the take itself). Short lines, one thought per line. Every fact from the stories. Ends with a question for the comments.",
  "captions": "ONLY for the first video: {\"tiktok\": \"caption + 3 to 5 hashtags\", \"youtube_title\": \"Shorts title under 70 characters\", \"instagram\": \"caption + hashtags\", \"facebook\": \"caption, no hashtags needed\"}",
  "cards": "ONLY for the first video: 3 to 5 on-screen graphics as [{\"type\": \"card | count | vs | list\", \"when\": \"3 to 6 exact words from film_script where it pops\", \"text\": \"see below\", \"label\": \"optional 1-2 word label\"}]. card: short text like 6-5 FINAL. count: a number that counts up, like 41 or 1,250+. vs: two numbers to compare as 'NUMBER, NAME ; NUMBER, NAME' like '3, BROWNS ; 27, RAVENS'. list: 2 to 4 short items split by ';'. Use a list whenever the script lists things. Facts only from the stories"
}"""

FORMATS = {
    "hot_take": "HOT TAKE: one bold, clear opinion in the first line, two reasons built only on the facts given, then a question that splits fans.",
    "by_the_numbers": "BY THE NUMBERS: open with the most striking number in the story (only numbers that are given) and explain why it matters in plain words. stat_big must be that number.",
    "nobody_talking": "WHAT NOBODY'S SAYING: the angle most fans will miss, reasoned only from the facts given. End with 'Am I wrong?'.",
    "report_card": "REPORT CARD: grade the team or player A to F for this news and explain the grade fast. stat_big is the grade.",
    "overreaction": "OVERREACTION OR NOT?: say what fans are probably yelling about this news, then rule on it, overreaction or not, and why.",
    "rapid_three": "60-SECOND CATCH-UP: three different stories in one video, about 30 words each, quick and punchy, with a one-line take on each. Use three story_ids.",
}


def _str(v, default=""):
    return v.strip() if isinstance(v, str) else default


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _video(agent_out, items, district, id_key="story_ids"):
    v = dict(agent_out or {})
    ids = v.pop(id_key, None) or v.pop("headline_ids", None) or []
    used = [items[i - 1] for i in ids if isinstance(i, int) and 0 < i <= len(items)]
    v["sources"] = [s["link"] for s in used if s.get("link")]
    v["source_names"] = sorted({s.get("source", "") for s in used if s.get("source")})
    v["district"] = district
    for k in ("title", "top_title", "stat_big", "stat_small", "narration", "caption", "footage", "format", "team"):
        v[k] = _str(v.get(k))
    v["hashtags"] = [h for h in (v.get("hashtags") or []) if isinstance(h, str)][:8]
    return v


def _lessons(cfg):
    return cfg.get("_lessons") or "No results recorded yet: try strong, original angles and learn from what you post."


# ---------------------------------------------------------------- Trend Scout
def trend_scout(brain, cfg, memory):
    """What's hot RIGHT NOW that Dev can post about today: Google Trends, Ohio fan Reddit,
    and (once a week) TikTok / YouTube rule and payout changes."""
    d = cfg["districts"]["trend_scout"]
    searches = news.google_trends(d.get("trends_geo", "US"))
    posts = news.reddit_hot(d.get("reddit_subs", []), per_sub=d.get("posts_per_sub", 5))
    posts.sort(key=lambda p: (p["score"] or 0), reverse=True)
    today = dt.date.today()
    last_platform = memory.get("platform_check", "")
    weekly = not last_platform or (today - dt.date.fromisoformat(last_platform)).days >= 7
    platform = news.headlines([news.google_news(q, days=7) for q in d.get("platform_searches", [])], per_feed=4) if weekly else []
    lines = ["GOOGLE SEARCHES TRENDING IN THE US RIGHT NOW (G#):"]
    lines += [f"G{i+1}. {x['title']} ({x['traffic']} searches){' - news: ' + x['news'] if x['news'] else ''}" for i, x in enumerate(searches)]
    lines += ["", "TOP POSTS TODAY ON OHIO FAN REDDITS (R#):"]
    lines += [f"R{i+1}. r/{x['sub']}: {x['title']}" + (f" ({x['score']} upvotes, {x['comments']} comments)" if x["score"] is not None else "") for i, x in enumerate(posts[:30])]
    if platform:
        lines += ["", "THIS WEEK'S TIKTOK / YOUTUBE PLATFORM NEWS (P#):"]
        lines += [f"P{i+1}. {x['title']} ({x['source'] or 'news'})" for i, x in enumerate(platform)]
    now = dt.datetime.now(dt.timezone.utc).astimezone(dt.timezone(dt.timedelta(hours=-5)))
    finals = [g["line"] for g in (cfg.get("_games") or []) if g.get("status") in ("final", "live", "today")]
    prompt = f"""You are {d['agent']}, the Trend Scout. Your ONLY job: find what's hot right now that Dev can post about TODAY.
Right now it is {now:%A %B %d, %I:%M %p} Eastern. Never suggest posting "before" something that already happened.
{("Ohio games from ESPN (already played or today): " + "; ".join(finals)) if finals else ""}
Dev: Ohio sports content creator (Browns, Bengals, Cavs, Guardians, Reds, Blue Jackets, Buckeyes), dad of 3, TikTok @devgot2muchsauce.
{chr(10).join(lines)}

Already reported (don't repeat): {', '.join(memory.get('known_trends', [])[-30:]) or 'none yet'}

Pick the 3 best trends for Dev to post on today. Best = lots of people care right now + Dev has a real angle (sports first, Ohio especially).
Fan arguments with lots of comments are gold: they're ready-made hot takes. Skip anything sad, political, or about a crime.
{"If a platform change (P#) affects Dev's money or reach, make it one of the 3, with what he should do about it." if platform else ""}
Reply as {{"trends": [{{"name": "short name", "kind": "search | ohio_fans | platform", "why_hot": "one sentence, only facts from the list above",
"angle": "the take or video idea for Dev, one or two sentences, in his voice", "format": "hot take | overreaction or not | by the numbers | reaction | explainer",
"post_by": "when it goes stale, like 'tonight' or 'before Sunday's game'", "ref": "the id you used, like G3 or R5 or P1"}}]}}"""
    out = brain.ask(prompt, HOUSE_RULES, label="Trend Scout", practice_answer={"trends": [
        {"name": "PRACTICE trend", "kind": "ohio_fans", "why_hot": "Practice: real runs read Google Trends and Ohio fan Reddit.",
         "angle": "Practice angle: your take goes here.", "format": "hot take", "post_by": "tonight", "ref": "R1"}]})
    refs = {f"G{i+1}": x for i, x in enumerate(searches)}
    refs.update({f"R{i+1}": x for i, x in enumerate(posts[:30])})
    refs.update({f"P{i+1}": x for i, x in enumerate(platform)})
    trends = []
    for t in out.get("trends", []):
        if not isinstance(t, dict) or not _str(t.get("name")) or not _str(t.get("angle")):
            continue
        src = refs.get(_str(t.get("ref")).upper())
        t = {k: _str(t.get(k)) for k in ("name", "kind", "why_hot", "angle", "format", "post_by")}
        t["source"] = (src or {}).get("link", "")
        t["date"] = today.isoformat()
        trends.append(t)
    trends = trends[:3]
    if weekly and platform:
        memory["platform_check"] = today.isoformat()
    memory.setdefault("known_trends", []).extend(t["name"] for t in trends)
    memory["known_trends"] = memory["known_trends"][-60:]
    return {"trends": trends}, [f"Scout: post on \"{t['name']}\" {t['post_by']}: {t['angle']}" for t in trends]


# ------------------------------------------------------------------- Idea Lab
IDEA_KEYS = ("easy", "speed", "buyers", "competition", "long_term")


def idea_lab(brain, cfg, memory, trends=None):
    """New ONLINE money ideas every day, each backed by proof that real people are making money with it."""
    d = cfg["districts"]["idea_lab"]
    posts = news.reddit_hot(d.get("reddit_subs", []), per_sub=d.get("posts_per_sub", 5), window=d.get("reddit_window", "day"))
    posts.sort(key=lambda p: (p["score"] or 0), reverse=True)
    heads = news.headlines([news.google_news(q, days=2) for q in d.get("news_searches", [])], per_feed=4)
    vids = []
    if d.get("youtube_channels") and os.environ.get("TOWN_PRACTICE") != "1":
        try:
            from . import hooks
            vids, _ = hooks.find_outliers(d["youtube_channels"], memory.setdefault("channel_ids", {}), min_ratio=1.5, keep=10)
        except Exception:
            vids = []
    lines = ["MONEY POSTS FROM REDDIT (R#), people sharing what works:"]
    lines += [f"R{i+1}. r/{x['sub']}: {x['title']}" + (f" ({x['score']} upvotes)" if x["score"] is not None else "") for i, x in enumerate(posts[:30])]
    lines += ["", "NEWS FROM THE LAST 2 DAYS (N#):"] + [f"N{i+1}. {x['title']} ({x['source'] or 'news'})" for i, x in enumerate(heads)]
    if vids:
        lines += ["", "MAKE-MONEY YOUTUBE VIDEOS GETTING WAY MORE VIEWS THAN NORMAL (Y#):"]
        lines += [f"Y{i+1}. {x['ratio']}x normal views: {x['title']} ({x['channel']})" for i, x in enumerate(vids)]
    seen = memory.get("ideas_seen", [])[-80:]
    board = memory.get("idea_board", [])
    prompt = f"""You are {d['agent']}, head of the Idea Lab. Your ONLY job: find NEW ways to make money ONLINE, every single day.
Dev: TikTok creator (24K followers, Ohio sports), dad of 3, uses free AI tools, has a Windows PC, starts with $0.
{chr(10).join(lines)}

Ideas you already found (never repeat these, find different ones): {', '.join(seen) or 'none yet'}
The town ALREADY does these, so don't pitch them: sports and kids videos, Etsy shirts, sample ads for businesses, sports games and quizzes, a home-services middleman, complaint research.
{d['rules']}

Find the 3 best NEW online money ideas in the lists above. Each one must be backed by a post, article or video above that shows real people doing it.
Prefer things that are new this week or this month, that cost $0 to start, and that AI can do most of the work for.
Score honestly 1 to 5: easy (to start), speed (to first dollar), buyers (how many will pay), competition (5 = few people doing it), long_term.
Reply as {{"ideas": [{{"name": "short name", "how": "2 to 3 sentences: what it is and how the money comes in",
"proof": "what the source shows (numbers only if the source gives them)", "ref": "R3, N2 or Y1",
"cost_to_start": "$0 or the real cost", "steps": ["step 1 he can do today", "step 2", "step 3: first dollar"],
"town_can_do": "what AI Town could automate for him", "risk": "the honest catch", "money_in": "when money could first arrive",
"effort": "low|medium|high", "scores": {{"easy": 1-5, "speed": 1-5, "buyers": 1-5, "competition": 1-5, "long_term": 1-5}}}}]}}"""
    out = brain.ask(prompt, HOUSE_RULES, label="Idea Lab", practice_answer={"ideas": [
        {"name": "PRACTICE idea", "how": "Practice: real runs read money Reddits, news and YouTube.", "proof": "Practice post.", "ref": "R1",
         "cost_to_start": "$0", "steps": ["Step 1", "Step 2", "Step 3"], "town_can_do": "Practice.", "risk": "Practice.",
         "money_in": "2 weeks", "effort": "low", "scores": {"easy": 4, "speed": 3, "buyers": 3, "competition": 3, "long_term": 3}}]})
    refs = {f"R{i+1}": x for i, x in enumerate(posts[:30])}
    refs.update({f"N{i+1}": x for i, x in enumerate(heads)})
    refs.update({f"Y{i+1}": x for i, x in enumerate(vids)})
    ideas, dropped = [], 0
    today = dt.date.today().isoformat()
    for i in out.get("ideas", []):
        if not isinstance(i, dict) or not _str(i.get("name")):
            continue
        src = refs.get(_str(i.get("ref")).upper())
        if not src and os.environ.get("TOWN_PRACTICE") != "1":
            dropped += 1          # no proof, no idea
            continue
        sc = i.get("scores") if isinstance(i.get("scores"), dict) else {}
        idea = {k: _str(i.get(k)) for k in ("name", "how", "proof", "cost_to_start", "town_can_do", "risk", "money_in", "effort")}
        idea["steps"] = [_str(x) for x in (i.get("steps") or []) if _str(x)][:4]
        idea["first_step"] = idea["steps"][0] if idea["steps"] else ""
        idea["scores"] = {k: max(0, min(5, _int(sc.get(k)))) for k in IDEA_KEYS}
        idea["score"] = sum(idea["scores"].values())
        idea["source"] = (src or {}).get("link", "")
        idea["date"] = today
        ideas.append(idea)
    ideas = ideas[:3]
    # the Idea Board keeps the 5 best ideas found so far; a new idea has to beat one to get on it
    names = {x["name"].lower() for x in board}
    board = sorted(board + [x for x in ideas if x["name"].lower() not in names], key=lambda x: -x.get("score", 0))[:5]
    memory["idea_board"] = board
    memory["ideas_seen"] = (seen + [x["name"] for x in ideas])[-120:]
    log = [f"Idea Lab found: {x['name']} ({x['score']}/25)" for x in ideas]
    if dropped:
        log.append(f"Idea Lab threw out {dropped} idea(s) with no proof behind them.")
    return {"ideas": ideas, "board": board}, log


# --------------------------------------------------------------------- Sports
def _sports_videos(brain, cfg, memory, key, formats):
    d = cfg["districts"][key]
    ohio = key == "ohio_sports"
    keywords = [k for team in d["teams"].values() for k in team["keywords"]] if ohio else None
    items = sports.stories(keywords=keywords, max_age_hours=d.get("max_age_hours", 36),
                           skip_links=memory.get("covered_links", [])[-200:],
                           skip_titles=memory.get("covered_titles", [])[-200:], limit=30 if ohio else 20)
    games, pulse, game_note = [], [], ""
    if ohio:
        # game mode: last night's finals and upcoming games, straight from ESPN's scoreboard
        games = cfg.get("_games")
        if games is None:
            try:
                from . import games_espn
                games = games_espn.ohio_games()
            except Exception as e:
                games = []
                print("  games not available:", e, flush=True)
        busy = {g["team"].replace("_hoops", "") for g in games}
        def team_of(st):
            text = (st["title"] + " " + st.get("summary", "")).lower()
            for tk, team in d["teams"].items():
                if any(re.search(r"\b" + re.escape(k.lower()) + r"\b", text) for k in team["keywords"]):
                    return tk
            return ""
        for st in items:
            st["team"] = team_of(st)
        # in-season teams (a game in the last day or next 3 days) come first; the rest only for big news
        items.sort(key=lambda st: (0 if st["team"] in busy else 1, st.get("hours_ago", 99)))
        pulse = news.reddit_hot(d.get("fan_subs", []), per_sub=4)
        pulse.sort(key=lambda p: (p["comments"] or 0), reverse=True)
        # games become stories too, so a postgame video can point to ESPN's box score as its source
        game_items = [{"title": g["line"], "summary": "", "link": g["link"], "source": "ESPN", "sport": "Scoreboard",
                       "hours_ago": 0.0, "team": g["team"].replace("_hoops", "")} for g in games[:6] if g.get("link")]
        items = game_items + [st for st in items if st["link"] not in {g["link"] for g in game_items}]
        finals = [g for g in games if g["status"] in ("final", "live")]
        today_g = [g for g in games if g["status"] == "today"]
        if finals:
            game_note = "GAME MODE: an Ohio team just played. Video 1 MUST be the postgame reaction to that game, using the final score and record above."
        elif today_g:
            game_note = "GAME MODE: an Ohio team plays today. Video 1 MUST be a game-day video: what to watch, the matchup and your prediction (clearly an opinion)."
        else:
            show = (d.get("series") or {}).get(dt.date.today().strftime("%A"))
            if show and cfg.get("_run") == "morning":
                game_note = f"TODAY'S WEEKLY SHOW: video 1 MUST be today's show: {show}. Start the title with the show's name so fans recognize it every week."
        if cfg.get("_record"):
            game_note += "\n" + cfg["_record"] + " (use it for 'I called it' or 'I was wrong' moments when it fits)"
    else:
        # national desk: rank stories by how much people are talking about them, not just how new they are
        pulse = news.reddit_hot(d.get("buzz_subs", []), per_sub=5)
        pulse.sort(key=lambda p: (p["comments"] or 0), reverse=True)
        trends = news.google_trends()
        def words(t):
            return {w for w in re.findall(r"[a-z][a-z'.-]{3,}", t.lower()) if w not in {"with", "that", "this", "from", "after", "they", "what", "have", "will", "about", "game", "week", "season", "team", "says"}}
        for st in items:
            sw = words(st["title"] + " " + st.get("summary", "")[:200])
            st["buzz"] = sum((p["comments"] or 50) for p in pulse if len(sw & words(p["title"])) >= 2) \
                + sum(2000 for t in trends if words(t["title"]) and words(t["title"]) <= sw)
        try:
            from . import games_espn
            ngames = games_espn.national_games()
        except Exception:
            ngames = []
        game_items = [{"title": g["line"], "summary": "", "link": g["link"], "source": "ESPN", "sport": "Scoreboard", "hours_ago": 0.0, "buzz": 0}
                      for g in ngames if g.get("link")]
        items.sort(key=lambda st: (-st.get("buzz", 0), st.get("hours_ago", 99)))
        items = items[:14] + game_items
        rivals = ", ".join(d.get("ohio_angles", []))
        game_note = (f"Pick the story with the MOST BUZZ (the list is sorted by how much fans are talking about it right now). "
                     f"When it fits, give it an Ohio angle: {rivals}. Never pick an Ohio team story here (the Ohio desk has those).")
    if not items:
        return [], items, [f"{d['agent']} found no new stories from ESPN, Bleacher Report, NFL.com, NBA.com or MLB.com in the last {d.get('max_age_hours', 36)} hours, so no video this run."]
    n = min(len(formats), d["videos_per_run"])
    team_keys = ", ".join(cfg["districts"]["ohio_sports"]["teams"].keys())
    shape = VIDEO_SHAPE.replace("TEAM_KEYS", team_keys)
    fmt_lines = "\n".join(f"Video {i + 1}: format \"{f}\" = {FORMATS[f]}" for i, f in enumerate(formats[:n]))
    who = (f"You are {d['agent']}, the Ohio sports voice of {cfg.get('creator_name', 'the creator')}: a real Ohio fan, sharp, funny, never generic."
           if ohio else f"You are {d['agent']}, the national sports voice: sharp and original, with an Ohio point of view when it fits.")
    prompt = f"""{who}
Recent stories, ONLY from ESPN, Bleacher Report, NFL.com, NBA.com, MLB.com and theScore (ESPN scoreboard games first, then teams in season, with how many hours ago):
{sports.as_text(items)}
{("WHAT FANS ARE ARGUING ABOUT TODAY on Reddit (use ONLY for the angle and the question at the end, never as facts):" + chr(10) + chr(10).join(f"- r/{p['sub']}: {p['title']}" + (f" ({p['comments']} comments)" if p.get('comments') else "") for p in pulse[:12])) if pulse else ""}
{game_note}

Already covered (never repeat these stories): {memory.get('covered_titles', [])[-20:]}
What the creator's real results say: {_lessons(cfg)}
Openings blowing up this week on big sports channels (outliers vs their normal views). Learn the SHAPE of these openings (question, number, conflict, promise); never copy their words:
{cfg.get('_hooks') or '(no data this run)'}

Make {n} video(s). Pick the freshest stories fans will care about most; prefer stories from the last 12 hours. Each video uses its own story (or three, for rapid_three).
{fmt_lines}
Sound like a person, not an AI: short sentences, real reactions, one surprising line. Every FACT must come from the stories above.
Reply as {{"videos": [ {shape} ]}}"""
    practice = {"videos": [
        {"format": f, "team": "buckeyes" if ohio else "national", "title": f"PRACTICE: {f.replace('_', ' ')} video", "top_title": "PRACTICE",
         "stat_big": "SAMPLE", "stat_small": "not real news", "footage": "football stadium lights night",
         "narration": "This is a practice video, not real news. When your town runs for real, this holds a fresh story from ESPN, Bleacher Report, NFL.com, NBA.com or MLB.com, told in this show format with a real take and a question for the comments.",
         "caption": "Practice video: not for posting. What do you think?", "hashtags": ["practice"], "story_ids": [1],
         "film_script": " ".join(["PRACTICE script, not real news. Read this to camera to test the editor."] * 12),
         "cards": [{"type": "card", "when": "Read this to camera", "text": "PRACTICE CARD"}, {"type": "count", "when": "test the editor", "text": "24,400+", "label": "FOLLOWERS"}]} for f in formats[:n]]}
    out = brain.ask(prompt, HOUSE_RULES, label=d["name"], practice_answer=practice)
    vids, dropped = [], []
    for i, raw in enumerate((out.get("videos") or [])[:n]):
        v = _video(raw, items, key)
        if not v["narration"] or not v["title"]:
            dropped.append(f"{d['agent']} skipped a video with no script.")
            continue
        if v["format"] not in FORMATS:
            v["format"] = formats[i] if i < len(formats) else "hot_take"
        if not v["sources"]:  # no proof which approved story it came from: don't make it
            dropped.append(f"{d['agent']} skipped \"{v['title']}\": it didn't say which ESPN/BR/NFL/NBA/MLB story it used.")
            continue
        if not vids:   # the first good video carries the film-it-yourself script
            fs = _str(raw.get("film_script"))
            if len(fs.split()) >= 80:
                v["film_script"] = fs
                caps = raw.get("captions") if isinstance(raw.get("captions"), dict) else {}
                v["captions"] = {k: _str(caps.get(k))[:400] for k in ("tiktok", "youtube_title", "instagram", "facebook") if _str(caps.get(k))}
                low = re.sub(r"[^a-z0-9 ]", " ", fs.lower())
                v["cards"] = [{"type": (_str(c.get("type")).lower() if _str(c.get("type")).lower() in ("card", "count", "vs", "list") else "card"),
                               "when": _str(c.get("when")), "text": _str(c.get("text"))[:60], "label": _str(c.get("label"))[:24]} for c in (raw.get("cards") or [])
                              if isinstance(c, dict) and _str(c.get("text")) and _str(c.get("when"))
                              and " ".join(re.sub(r"[^a-z0-9 ]", " ", c["when"].lower()).split()) in " ".join(low.split())][:4]
        vids.append(v)
    return vids, items, [f"{d['agent']} wrote ({v['format'].replace('_', ' ')}): {v['title']}" for v in vids] + dropped


def ohio_sports(brain, cfg, memory, formats):
    vids, items, log = _sports_videos(brain, cfg, memory, "ohio_sports", formats)
    return {"videos": vids, "stories": items}, log


def national_sports(brain, cfg, memory, formats):
    vids, items, log = _sports_videos(brain, cfg, memory, "national_sports", formats)
    return {"videos": vids, "stories": items}, log


# ----------------------------------------------------------------- Kids Studio
EPISODE_SHAPE = """{
  "title": "Nana and Berry: <episode name>, under 70 characters",
  "topic": "the one-word topic, like 'cats'",
  "fact_check": "the main fact(s), stated plainly, and why they are true",
  "caption": "1 sentence description for parents",
  "hashtags": ["5 to 8 hashtags without the # sign"],
  "set": "where Nana and Berry are today: kitchen, garden or night (night for sky, space, sleep and moon topics)",
  "chant": "a 3 to 6 word chant about today's fact that kids shout along with at the end, bouncy and fun to say, like 'Purr purr, cozy kitty!'",
  "scenes": [
    {"speaker": "Nana or Berry (Narrator almost never)",
     "line": "what they say: 1 or 2 short sentences, under 25 words",
     "mood": "happy, surprised or silly (Berry's wrong guesses are silly; big discoveries are surprised)",
     "footage": "2 to 5 words to search a stock video site for REAL footage of exactly what is being talked about, e.g. 'kitten sleeping close up', 'humpback whale jumping', 'rain on leaves'"}
  ]
}"""

KIDS_RULES = """Kids video rules:
- Ages 4 to 8. Warm, silly, curious. Never scary, sad, gross-out or violent. No product pushing.
- Every episode is a tiny STORY: (1) a hook kids can SEE, (2) a problem or a funny wrong guess from Berry, (3) Nana and Berry discover the true fact together, (4) a happy ending where the problem is solved, (5) a question kids can answer OUT LOUD at home.
- Never ask kids to like, comment, subscribe or go online.
- Every fact must be true and simple. If you're not sure a fact is true, pick a different one.
- Footage searches must describe calm, real, kid-safe things: animals, nature, space, weather, food, machines, kids' everyday things. No people's faces in close-up, no brands, no predators hunting.
- Nana is a calm, clever banana who loves facts and always says "Let's find out!" when there's a question. Berry is a giggly little strawberry who guesses wrong in funny ways and says "Berry interesting!" when she learns something. Use those catchphrases every episode.
- The show already opens with "It's Nana and Berry time!" and ends with a chant and a goodbye, so don't write an intro or a goodbye: start right in the story.
- They watch real footage on their TV, so they can say "Look!" and react to what's on it.
- Use the Narrator rarely."""


def _clean_episode(e, d, long=False):
    if not isinstance(e, dict):
        return None
    scenes = []
    for sc in e.get("scenes") or []:
        if isinstance(sc, dict) and _str(sc.get("line")):
            who = _str(sc.get("speaker"), "Narrator").title()
            mood = _str(sc.get("mood"), "happy").lower()
            scenes.append({"speaker": who if who in ("Nana", "Berry", "Narrator") else "Narrator",
                           "line": _str(sc.get("line")), "footage": _str(sc.get("footage")),
                           "mood": mood if mood in ("happy", "surprised", "silly") else "happy"})
    if len(scenes) < 4 or not _str(e.get("title")):
        return None
    out = {k: _str(e.get(k)) for k in ("title", "topic", "fact_check", "caption")}
    st = _str(e.get("set"), "kitchen").lower()
    out["set"] = st if st in ("kitchen", "garden", "night") else "kitchen"
    out["chant"] = " ".join(_str(e.get("chant")).split()[:8])
    out.update(scenes=scenes, hashtags=[h for h in (e.get("hashtags") or []) if isinstance(h, str)][:8],
               district="kids_studio", series=d["series_name"], long=long)
    return out


def kids_studio(brain, cfg, memory):
    """Fewer, better episodes: on episode days the studio brainstorms 5 ideas, picks the best,
    writes it, then a tough reviewer checks it against the quality bar and it gets rewritten."""
    d = cfg["districts"]["kids_studio"]
    episodes = memory.get("kids_episodes", [])
    today_name = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).strftime("%A")
    eps, log = [], []
    episode_day = today_name in d.get("episode_days", ["Tuesday", "Thursday", "Saturday"]) and cfg.get("_run") == "morning"
    if episode_day or os.environ.get("TOWN_FORCE_KIDS") == "1":
        # 1. brainstorm and pick
        pick = brain.ask(f"""You are {d['agent']}, head of the Kids Studio for the ORIGINAL show "{d['series_name']}".
Series: {d['series_pitch']}
Already made (never repeat): {episodes[-60:]}
What real results say: {_lessons(cfg)}
Brainstorm 5 different episode ideas. Each: a question real 4 to 7 year olds ask, the one true fact that answers it,
Berry's funny wrong guess, and the moment kids will love. Then pick the ONE most likely to be watched twice and remembered.
Reply as {{"ideas": [{{"question": "...", "fact": "...", "berry_guess": "...", "best_moment": "..."}}], "pick": 1, "why": "one sentence"}}""",
                         HOUSE_RULES, label="Kids Studio", practice_answer={"ideas": [{"question": "Why do cats purr?", "fact": "Practice.",
                                                                                      "berry_guess": "A tiny motorcycle!", "best_moment": "Purr chant."}], "pick": 1, "why": "Practice."})
        ideas = [i for i in (pick.get("ideas") or []) if isinstance(i, dict)]
        idx = max(1, min(len(ideas), _int(pick.get("pick"), 1))) - 1 if ideas else 0
        chosen = ideas[idx] if ideas else {}
        # 2. write it
        draft = brain.ask(f"""You are {d['agent']}. Write ONE new SHORT episode of "{d['series_name']}", 45 to 60 seconds (8 to 11 scenes), for YouTube Shorts and TikTok.
Series: {d['series_pitch']}
Today's idea: {json.dumps(chosen)}
{KIDS_RULES}
Reply as {EPISODE_SHAPE}""", HOUSE_RULES, label="Kids Studio", practice_answer=PRACTICE_EPISODE)
        # 3. tough review, then rewrite
        final = draft
        if isinstance(draft, dict) and draft.get("scenes"):
            final = brain.ask(f"""You are the toughest kids-TV editor there is. Review this "{d['series_name']}" script and return an IMPROVED version.
Check: Is the fact 100% true and simple? Is Berry's guess actually funny to a 5 year old? Does it use the catchphrases ("Let's find out!", "Berry interesting!")?
Is every line short enough for a little kid? Is there a moment kids will want to see again? Is the chant bouncy and easy to shout?
Does it feel different from a template? Fix every problem. Keep the same shape.
Script: {json.dumps(draft)}
{KIDS_RULES}
Reply as {EPISODE_SHAPE}""", HOUSE_RULES, label="Kids Studio", practice_answer=draft)
        ep = _clean_episode(final, d) or _clean_episode(draft, d)
        if ep:
            eps.append(ep)
            log.append(f"Nana made a new episode (brainstormed, written, reviewed and rewritten): {ep['title']}")
    else:
        log.append(f"Kids Studio: no new short today. Episodes come out on {', '.join(d.get('episode_days', []))} so each one gets real time.")

    long_ep = None
    long_day = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).strftime("%A") == d.get("long_video_day", "Sunday")
    if (long_day and cfg.get("_run") == "morning") or os.environ.get("TOWN_FORCE_LONG") == "1":
        o = brain.ask(f"""You are {d['agent']}. Write this week's LONG YouTube episode of "{d['series_name']}", about 4 minutes (35 to 45 scenes).
Series: {d['series_pitch']}
Topics already made (never repeat): {episodes[-60:]}
{KIDS_RULES}
Shape: a mini-adventure with a clear problem at the start, 3 or 4 amazing true facts that help solve it, a silly running joke from Berry,
a short original sing-along chorus they repeat twice (write it as lines), and a calm, happy goodbye.
Reply as {EPISODE_SHAPE}""", HOUSE_RULES, label="Kids long episode", practice_answer=PRACTICE_EPISODE)
        long_ep = _clean_episode(o, d, long=True)
        if long_ep:
            log.append(f"Nana made this week's long episode: {long_ep['title']}")
    return {"episodes": eps, "long_episode": long_ep}, log


PRACTICE_EPISODE = {
    "title": "Nana and Berry: Why do cats purr?", "topic": "cats",
    "fact_check": "Cats purr by quickly twitching muscles in their voice box, roughly 25 to 150 times a second; they often purr when relaxed.",
    "caption": "Nana and Berry find out how cats make their cozy purring sound.",
    "hashtags": ["kidslearning", "funfacts", "cats", "kidsvideos", "nanaandberry"],
    "set": "kitchen", "chant": "Purr purr, cozy kitty!",
    "scenes": [
        {"speaker": "Nana", "line": "Berry! Listen to this kitty. Do you hear that rumbly sound?", "footage": "cat purring close up"},
        {"speaker": "Berry", "line": "Uh oh! Is the kitty... broken? Is it a tiny motorcycle?", "footage": "kitten looking at camera", "mood": "silly"},
        {"speaker": "Nana", "line": "Not broken, silly! That sound is called a purr.", "footage": "cat sleeping on blanket"},
        {"speaker": "Nana", "line": "Tiny muscles in a cat's throat wiggle super fast, like a buzzing bee!", "footage": "bee on flower slow motion"},
        {"speaker": "Berry", "line": "Faster than I can roll?", "footage": "strawberries close up"},
        {"speaker": "Nana", "line": "Way faster! Many, many times every second.", "footage": "cat close up face"},
        {"speaker": "Nana", "line": "Cats often purr when they feel cozy and safe.", "footage": "cat cuddling blanket"},
        {"speaker": "Berry", "line": "So the kitty is happy! Phew! I feel cozy too. Purrrr!", "footage": "kitten playing"},
        {"speaker": "Nana", "line": "Friends, what sound does YOUR favorite animal make? Say it out loud!", "footage": "puppy and kitten together"},
    ],
}


# ------------------------------------------------------------------ Ad Studio
AD_SHAPE = VIDEO_SHAPE.replace('"format": "the format key you were given",\n  "team": "which team it\'s about: one of TEAM_KEYS, or national",\n  ', "")


def ad_studio(brain, cfg, memory):
    """Columbus businesses Dev's 24K Ohio sports followers actually use, pitched with the right product at the right time."""
    from urllib.parse import quote_plus
    d = cfg["districts"]["ad_studio"]
    n = d["pitches_per_run"]
    items = news.headlines([news.google_news(q, days=10) for q in d["searches"]], per_feed=4)
    posts = news.reddit_hot(d.get("reddit_subs", []), per_sub=6, window="week")
    items += [{"title": f"r/{p_['sub']}: {p_['title']}", "link": p_["link"], "source": "Reddit", "summary": ""} for p_ in posts
              if re.search(r"open|opening|new|grand|just|finally", p_["title"], re.I)]
    games = [g for g in (cfg.get("_games") or []) if g.get("status") in ("today", "upcoming") and g["team"] in ("browns", "bengals", "buckeyes", "cavaliers", "blue_jackets")]
    game_line = ("BIG OHIO GAMES COMING UP (sports bars and wing spots want crowds for these, so pitch them a game-night LIVE sponsor or shoutout now): "
                 + "; ".join(g["line"] for g in games[:4])) if games else ""
    products = "\n".join(f"- {k}: {v}" for k, v in d["products"].items())
    tk = cfg.get("tiktok", {})
    prompt = f"""You are {d['agent']}, head of the Ad Studio. Your ONLY job: find local businesses that would pay Dev, and write the pitch.
Dev: {tk.get('name', 'DevGot2MuchSauce')} ({tk.get('handle', '')}), Ohio sports TikTok, {tk.get('followers', 24400):,} followers, {tk.get('likes', 1100000):,} likes, best video 508.9K views. Lives in Columbus.
His media kit (link it in every message): {d['media_kit']}
Area: {d['area']}. Best fits for his audience: {', '.join(d['targets'])}.
What he sells:
{products}
{game_line}
This week's local business news and posts (numbered):
{news.as_text(items)}

Already pitched (skip): {memory.get('pitched', [])[-60:]}

Pick the {n} best real businesses NAMED above, in the Columbus area. Skip chains, hospitals, schools, government, and anything with bad news.
For each: pick the ONE product that fits best (a sports bar before a big game = live_sponsor; a new barbershop = shoutout;
a brand-new business that seems to have no website yet, or only a Facebook page = website).
Write a short, friendly first DM (under 70 words, sounds like a real Columbus guy, mentions something specific about them, links the media kit, no pressure, no fake claims),
and a follow-up message for 3 days later if they don't answer (under 40 words).
Also write a 15-second SAMPLE ad for them (voiceover 35 to 55 words) to show what an ad could look like. Don't invent prices, menu items, hours or deals.
  top_title: the business name. stat_big: 2 or 3 words like "NOW OPEN". stat_small: the neighborhood or city. footage: a generic clip matching the business type.
Reply as {{"pitches": [{{"business": "name", "city": "neighborhood or city", "type": "what kind of business", "why": "one sentence on why they're a good fit",
  "headline_id": number, "product": "shoutout | live_sponsor | ad_video | monthly | website", "message": "first DM", "followup": "3-day follow-up",
  "ad": {AD_SHAPE.replace('story_ids', 'headline_ids')}}}]}}"""
    out = brain.ask(prompt, HOUSE_RULES, label="Ad Studio", practice_answer={"pitches": [
        {"business": "Practice Wings", "city": "Columbus", "type": "wing spot", "why": "Placeholder: real runs pick real Columbus businesses.", "headline_id": 1,
         "product": "live_sponsor", "message": "PRACTICE: Hey! I'm Dev, an Ohio sports creator. Want to sponsor my Browns game-night LIVE?",
         "followup": "PRACTICE: Just checking back!",
         "ad": {"title": "PRACTICE sample ad", "top_title": "PRACTICE", "stat_big": "SAMPLE AD", "stat_small": "Columbus", "footage": "chicken wings restaurant",
                "narration": "This is a practice sample ad. On a real run, the Ad Studio picks a real Columbus business and writes a short ad just for them, plus a message you can send to pitch it.",
                "caption": "Practice only.", "hashtags": ["practice"], "headline_ids": [1]}}]})
    pitches = []
    today = dt.date.today().isoformat()
    for p in (out.get("pitches") or [])[:n]:
        if not isinstance(p, dict) or not _str(p.get("business")):
            continue
        hid = p.get("headline_id")
        src = items[hid - 1]["link"] if isinstance(hid, int) and 0 < hid <= len(items) else ""
        ad = _video(p.get("ad"), items, "ad_studio", id_key="headline_ids")
        if not ad["narration"]:
            continue
        if src and src not in ad["sources"]:
            ad["sources"].append(src)
        biz, city = _str(p.get("business")), _str(p.get("city"), "Columbus")
        ad["business"] = biz
        ad["format"], ad["team"] = "sample_ad", "ad"
        prod = _str(p.get("product"), "shoutout")
        pitches.append({"business": biz, "city": city, "type": _str(p.get("type")), "why": _str(p.get("why")),
                        "product": prod, "offer": d["products"].get(prod, ""),
                        "message": _str(p.get("message")), "followup": _str(p.get("followup")), "source": src, "date": today,
                        "maps": "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{biz} {city} Ohio"),
                        "insta": "https://www.google.com/search?q=" + quote_plus(f"{biz} {city} Ohio instagram"),
                        "ad": ad})
    return {"pitches": pitches}, [f"Maddie found {p['business']} ({p['type']}) for a {p['product'].replace('_', ' ')}" for p in pitches]


# ---------------------------------------------------------------- Game Studio
LEVELS = {
    "easy": "EASY: about the main headline of a story. A casual fan who saw today's sports news gets it.",
    "medium": "MEDIUM: a name, team, result or score that's in the story but not the headline's main point.",
    "hard": "HARD: a small, specific detail from the summary: an exact number, a second player, a streak length, a date.",
}


def _check_question(q, n_pool):
    if not isinstance(q, dict):
        return None
    opts = [_str(o) for o in (q.get("options") or []) if _str(o)]
    ans = _str(q.get("answer"))
    if len(opts) != 4 or len({o.lower() for o in opts}) != 4 or ans not in opts or not _str(q.get("question")):
        return None
    return opts, ans


def quiz_maker(brain, cfg, memory):   # old daily quiz, retired from the schedule (Dec 2026)
    from .llm import ask_grounded
    d = cfg["districts"]["game_studio"]
    per = d.get("questions_per_level", 5)
    ohio_kw = [k for t in cfg["districts"]["ohio_sports"]["teams"].values() for k in t["keywords"]]
    items = sports.stories(keywords=ohio_kw, max_age_hours=48, limit=8) + \
        sports.stories(keywords=None, max_age_hours=48, limit=24)
    seen, pool = set(), []
    for it in items:
        if it["link"] not in seen:
            seen.add(it["link"])
            pool.append(it)
    if len(pool) < 3:
        return {"quiz": None}, ["Trivia Tim found too few fresh stories for a quiz today; yesterday's quiz stays up."]

    # ---- Easy, Medium, Hard: from today's approved-source stories
    level_lines = "\n".join(f"- {k}: {v}" for k, v in LEVELS.items())
    prompt = f"""You are {d['agent']}, who writes the Daily Sports Quiz for a free sports games website. Players say the old questions were too easy:
make Medium genuinely tricky and Hard tough.
Fresh stories, ONLY from ESPN, Bleacher Report, NFL.com, NBA.com, MLB.com and theScore (numbered):
{sports.as_text(pool)}

Write {per} questions for EACH level ({per * 3} total):
{level_lines}
Mix sports (NFL, NBA, MLB, NHL, college, UFC/MMA, boxing, golf, fantasy) using whichever have stories; include Ohio teams when there are Ohio stories.
Strict rules:
- The correct answer MUST be stated in that story's headline or summary. No outside facts.
- 4 options, all plausible (same type: four players, four numbers, four teams), only one correct.
- "explain": one sentence shown after answering, using only facts from the story.
Reply as {{"questions": [{{"level": "easy|medium|hard", "question": "...", "options": ["...", "...", "...", "..."], "answer": "exact text of the correct option",
  "explain": "...", "story_id": number, "sport": "NFL, NBA, MLB, NHL, College, UFC/MMA, Boxing, Golf or Fantasy"}}]}}"""
    practice = {"questions": [
        {"level": lv, "question": f"PRACTICE ({lv}): Which source did practice story {i} come from?", "options": ["ESPN", "NFL.com", "Bleacher Report", "MLB.com"],
         "answer": ["ESPN", "NFL.com", "Bleacher Report"][i - 1], "explain": "Practice question: real quizzes use real stories.", "story_id": i,
         "sport": ["NFL", "UFC/MMA", "Fantasy"][i - 1]} for lv in LEVELS for i in (1, 2, 3)]}
    out = brain.ask(prompt, HOUSE_RULES, label="Game Studio", practice_answer=practice)
    levels, dropped = {k: [] for k in ("easy", "medium", "hard", "extreme")}, 0
    for q in out.get("questions") or []:
        chk = _check_question(q, len(pool))
        lv, sid = _str(q.get("level")).lower() if isinstance(q, dict) else "", q.get("story_id") if isinstance(q, dict) else None
        if not chk or lv not in LEVELS or not isinstance(sid, int) or not 0 < sid <= len(pool):
            dropped += 1
            continue
        opts, ans = chk
        st = pool[sid - 1]
        random.shuffle(opts)
        if len(levels[lv]) < per:
            levels[lv].append({"q": _str(q["question"]), "options": opts, "answer": opts.index(ans), "explain": _str(q.get("explain")),
                               "source": st["source"], "link": st["link"], "sport": _str(q.get("sport")) or st.get("sport", "")})

    # ---- Extreme: deep cuts, checked with Google Search; each answer needs a real source
    ext_prompt = f"""Write {per + 2} EXTREME sports trivia questions: the kind only about 3% of fans would know.
Deep cuts: records, history, obscure stats, unusual rules, Ohio sports history, across NFL, NBA, MLB, NHL, college, UFC, boxing and golf.
Use Google Search to confirm every answer. Avoid anything that may have changed recently. 4 plausible options, one correct.
Reply with JSON only: {{"questions": [{{"question": "...", "options": ["...", "...", "...", "..."], "answer": "exact text of the correct option",
"explain": "one sentence with the fact", "source_url": "the web page that confirms it", "sport": "..."}}]}}"""
    ans, pairs, _ = ask_grounded(brain, ext_prompt, HOUSE_RULES, label="Game Studio extreme")
    ext_note = ""
    if ans:
        for q in ans.get("questions") or []:
            chk = _check_question(q, 0)
            src = _str(q.get("source_url")) if isinstance(q, dict) else ""
            host = src.split("//")[-1].split("/")[0].lower().replace("www.", "")
            # the source must be one of the pages Google Search actually returned
            match = next(((u, t) for u, t in pairs if host and (host in t.lower() or host in u.lower())), None)
            if not chk or not match:
                dropped += 1
                continue
            opts, a2 = chk
            random.shuffle(opts)
            if len(levels["extreme"]) < per:
                levels["extreme"].append({"q": _str(q["question"]), "options": opts, "answer": opts.index(a2), "explain": _str(q.get("explain")),
                                          "source": match[1] or host, "link": match[0], "sport": _str(q.get("sport"))})
    if len(levels["extreme"]) < 3:
        ext_note = " Extreme used story details today (web search wasn't available)."
        # fallback: the hardest details from today's stories
        hard_extra = brain.ask(f"""From these stories ONLY, write {per} EXTREME questions: the most obscure specific detail in each summary (exact numbers,
secondary names, dates). The answer must be stated in the story.
{sports.as_text(pool)}
Reply as {{"questions": [{{"question": "...", "options": ["...", "...", "...", "..."], "answer": "...", "explain": "...", "story_id": number, "sport": "..."}}]}}""",
            HOUSE_RULES, label="Game Studio extreme (stories)",
            practice_answer={"questions": [dict(q, level="extreme") for q in practice["questions"][:3]]})
        for q in hard_extra.get("questions") or []:
            chk = _check_question(q, len(pool))
            sid = q.get("story_id") if isinstance(q, dict) else None
            if not chk or not isinstance(sid, int) or not 0 < sid <= len(pool):
                dropped += 1
                continue
            opts, a2 = chk
            st = pool[sid - 1]
            random.shuffle(opts)
            if len(levels["extreme"]) < per:
                levels["extreme"].append({"q": _str(q["question"]), "options": opts, "answer": opts.index(a2), "explain": _str(q.get("explain")),
                                          "source": st["source"], "link": st["link"], "sport": _str(q.get("sport")) or st.get("sport", "")})
    levels = {k: v for k, v in levels.items() if len(v) >= 2}
    if not levels:
        return {"quiz": None}, [f"Trivia Tim's quiz didn't pass the checks ({dropped} bad questions); yesterday's quiz stays up."]
    total = sum(len(v) for v in levels.values())
    log = [f"Trivia Tim wrote today's quiz: {total} questions across {', '.join(levels)}" +
           (f" ({dropped} failed the checks and were thrown out)" if dropped else "") + ext_note]
    return {"quiz": {"levels": levels}}, log


# -------------------------------------------------------------- Problem Hunter
def problem_hunter(brain, cfg, memory):
    """'Don't Buy That, Buy This': products lots of people complain about, the better pick people
    actually recommend, and a script for the AI host to present it with affiliate links."""
    from urllib.parse import quote_plus
    d = cfg["districts"]["problem_hunter"]
    host = d["host"]
    niches = d["niches"]
    niche = niches[dt.date.today().toordinal() % len(niches)]
    complaints = news.headlines([news.reddit_search(f"{niche} {w}", days="month") for w in ("broke", "worst", "waste of money", "returned")], per_feed=8)
    recs = news.headlines([news.reddit_search(f"{niche} subreddit:BuyItForLife", days="year"),
                           news.reddit_search(f"best {niche} that lasts", days="year")], per_feed=8)
    posts = complaints + [r for r in recs if r["link"] not in {c["link"] for c in complaints}]
    if len(posts) < 5:   # Reddit sometimes blocks cloud servers; fall back to the news
        posts += news.headlines([news.google_news(f"{niche} complaints reviews", days=60)], per_feed=6)
    if not posts:
        return {"problems": []}, ["Hunter couldn't read Reddit or the news this run."]
    n = d["problems_per_run"]
    prompt = f"""You are {d['agent']}, the Problem Hunter for the "{d['series']}" videos, presented by {host['name']}, an AI host ({host['style']}).
{host.get('channel', '')}
Today's niche (stay inside it): {niche}. Audience: everyday shoppers, dads, parents and gamers.
Posts from real people (numbered: complaints first, then recommendations):
{news.as_text(posts)}

Already covered (skip): {memory.get('problems', [])[-40:]}
{d['rules']}

Find the {n} best "don't buy that, buy this" stories. Each MUST have:
- a complaint that shows up in AT LEAST 2 different posts above (list them in complaint_ids), and
- a better pick that people above actually recommend (list those posts in better_ids). The better pick must be a real, specific product or type that a post names.
Never invent quotes, numbers or test results. {host['name']} is an AI host: she NEVER says she used or tested anything.
She says what people report ("tons of people say...", "the one people keep recommending is...").
For each, write:
- bad: the product or type people complain about (say a brand only if the posts name it)
- why_bad: one sentence, from the posts
- better: the better pick; why_better: one sentence, from the posts
- hook: the first line, under 12 words, that stops the scroll
- script: 45 to 60 seconds for {host['name']} to say (110 to 150 words), her voice, short sentences, ends with "link's in my bio" or "it's in my showcase"
- on_screen: 3 short text overlays for the video
- caption: TikTok caption with 3 to 5 hashtags, ending with "#ad · AI host · links may earn a commission"
- guide: optional, a $5 to $15 checklist idea if one fits, else empty
Reply as {{"problems": [{{"problem": "the complaint in plain words", "who": "...", "pain": 1-10, "pay": 1-10, "complaint_ids": [numbers], "better_ids": [numbers],
"bad": "...", "why_bad": "...", "better": "...", "why_better": "...", "hook": "...", "script": "...", "on_screen": ["...", "...", "..."], "caption": "...", "guide": ""}}]}}"""
    out = brain.ask(prompt, HOUSE_RULES, label="Problem Hunter", practice_answer={"problems": [
        {"problem": "PRACTICE: cheap jump ropes tangle and snap.", "who": "Home workout people", "pain": 7, "pay": 7, "complaint_ids": [1, 2], "better_ids": [3],
         "bad": "PRACTICE cheap PVC jump rope", "why_bad": "Practice.", "better": "PRACTICE steel cable speed rope", "why_better": "Practice.",
         "hook": "Stop buying this jump rope.", "script": "PRACTICE script.", "on_screen": ["Don't buy", "Buy this", "Link in bio"],
         "caption": "Practice #ad · AI host · links may earn a commission", "guide": ""}]})
    probs, dropped = [], 0
    practice = os.environ.get("TOWN_PRACTICE") == "1"
    for p in (out.get("problems") or [])[:n]:
        if not isinstance(p, dict) or not _str(p.get("problem")) or not _str(p.get("better")):
            continue
        cids = sorted({i for i in (p.get("complaint_ids") or []) if isinstance(i, int) and 0 < i <= len(posts)})
        bids = sorted({i for i in (p.get("better_ids") or []) if isinstance(i, int) and 0 < i <= len(posts)})
        if (len(cids) < 2 or not bids) and not practice:
            dropped += 1          # one angry post isn't a pattern, and the better pick needs real backing
            continue
        q = {k: _str(p.get(k)) for k in ("problem", "who", "bad", "why_bad", "better", "why_better", "hook", "script", "caption", "guide")}
        q["on_screen"] = [_str(x) for x in (p.get("on_screen") or []) if _str(x)][:4]
        q["pain"], q["pay"] = max(0, min(10, _int(p.get("pain")))), max(0, min(10, _int(p.get("pay"))))
        q["score"] = q["pain"] + q["pay"]
        q["sources"] = [posts[i - 1]["link"] for i in cids if posts[i - 1].get("link")]
        q["better_sources"] = [posts[i - 1]["link"] for i in bids if posts[i - 1].get("link")]
        q["shop_links"] = {"TikTok Shop": "https://www.tiktok.com/search?q=" + quote_plus(q["better"]),
                           "Amazon": "https://www.amazon.com/s?k=" + quote_plus(q["better"])}
        q["niche"], q["host"], q["date"] = niche, host["name"], dt.date.today().isoformat()
        q["guide"] = {"title": q["guide"], "chapters": []}
        q["upgrade"], q["invention"], q["video"] = q["why_better"], q["better"], q["hook"]
        probs.append(q)
    probs.sort(key=lambda x: -x["score"])
    log = [f"Hunter: don't buy {p['bad'][:40]}, buy {p['better'][:40]}" for p in probs]
    if dropped:
        log.append(f"Hunter threw out {dropped} idea(s) without enough proof (needs 2+ complaints and a real recommendation).")
    return {"problems": probs}, log


# -------------------------------------------------------------------- Manager
def manager(brain, cfg, memory, todays_videos, results_count, games=None):
    """Coach Sauce = Dev's TikTok growth coach. The Mayor owns the to-do list; the Coach owns HOW Dev's content and LIVEs get better:
    what to post and when, the hook, the LIVE plan on game days, one experiment a week, and his real numbers (from the weekly check-in)."""
    d, tt = cfg["districts"]["manager"], cfg["tiktok"]
    st = memory.get("tiktok_stats", {})
    followers, likes = st.get("followers", tt["followers"]), st.get("likes", tt["likes"])
    growth = ""
    hist = memory.setdefault("follower_history", [])
    if st.get("followers") and (not hist or hist[-1]["followers"] != st["followers"]):
        hist.append({"date": st.get("date", dt.date.today().isoformat()), "followers": st["followers"]})
        memory["follower_history"] = hist[-30:]
    if len(hist) >= 2:
        growth = f"Followers went from {hist[-2]['followers']:,} ({hist[-2]['date']}) to {hist[-1]['followers']:,} ({hist[-1]['date']})."
    last = memory.get("manager_last", {})
    logged_new = results_count > last.get("results_count", 0)
    days_quiet = 0 if logged_new else last.get("days_quiet", 0) + 1
    today_games = [g for g in (games or []) if g.get("status") in ("today", "live")]
    hooks = [h.get("title") for h in (cfg.get("_hook_list") or [])][:5]
    prompt = f"""You are {d['agent']}, the TikTok growth coach for {tt['name']} ({tt['handle']}). Your style: {d['style']}
The Mayor gives Dev his to-do list; YOUR job is making his content and LIVEs grow faster and earn (Creator Rewards, gifts, followers).
His account: {followers:,} followers, {likes:,} likes. {growth} Bio: "{tt['bio']}".
Account status: {tt['account_status']}
What has worked best for him: {tt['what_worked']}
His goals: {tt['goals']}
Scripts the town wrote for him today: {todays_videos}
What his real results say: {_lessons(cfg)}
Results check-in: {"new numbers came in" if logged_new else f"no new numbers for {days_quiet} day(s): remind him to answer Sunday's check-in with one comment"}
Ohio games today: {'; '.join(g.get('line', g.get('name', '')) for g in today_games) or 'none'}
Openings blowing up on big sports channels this week: {'; '.join(h for h in hooks if h) or 'none'}
Rules: never suggest showing or playing any game broadcast (video or audio), TV clips or other creators' content. Safe LIVE ideas: {tt.get('safe_live_ideas', [])}
Posting times are suggestions to test.
Reply as {{"tough_love": "one punchy line, specific to where his account is right now",
"post_today": [{{"what": "which of today's scripts (or his drafts) to post", "when": "time to test, Eastern", "hook": "the exact first line", "why": "why this one"}}],
"live": "if there's an Ohio game today: a safe LIVE plan with start time, show idea and how to get gifts/follows; else empty",
"fix": "the ONE thing in his videos to fix this week, based on his numbers (hook, length, face time, captions, posting time...)",
"experiment": "one test this week and the number that says it worked",
"avoid": "one thing to stay away from to protect the account"}}"""
    out = brain.ask(prompt, HOUSE_RULES, label="Manager", practice_answer={
        "tough_love": "24.4K people already follow you. Stop sitting on 11 drafts and feed them.",
        "post_today": [{"what": "Today's Ohio hot take from Film This", "when": "around 7 PM (test it)", "hook": "Ohio, I need to talk to you about this.", "why": "Your face + an Ohio take is your lane."}],
        "live": "", "fix": "Say the take in the first 2 seconds, before any setup.",
        "experiment": "Post 2 videos at 12 PM and 2 at 7 PM this week; whichever gets more views in 24 hours wins.",
        "avoid": "Never show or play the game broadcast on LIVE or in posts. Your face and your takes are the show."})
    plan = {"tough_love": _str(out.get("tough_love")),
            "post_today": [x for x in (out.get("post_today") or []) if isinstance(x, dict) and _str(x.get("what"))][:3],
            "live": _str(out.get("live")), "fix": _str(out.get("fix")), "experiment": _str(out.get("experiment")), "avoid": _str(out.get("avoid")),
            "days_quiet": days_quiet, "followers": followers, "likes": likes, "growth": growth, "must_do": []}
    memory["manager_last"] = {"results_count": results_count, "days_quiet": days_quiet}
    return plan, [f"Coach Sauce: {plan['tough_love']}"]


# ----------------------------------------------------------------------- Bank
def bank(brain, cfg, report, log, money=None, memory=None):
    """The Bank's job: find the ONE purchase that makes Dev the most money next, and say when it's worth it.
    Daily numbers need no AI (town/bank.py). Once a week it checks current prices with Google Search and re-ranks the buys."""
    from .llm import ask_grounded
    d = cfg["districts"]["bank"]
    memory = memory if memory is not None else {}
    today = dt.date.today()
    last = memory.get("bank_checked")
    weekly = not last or (today - dt.date.fromisoformat(last)).days >= 7 or today.weekday() == d.get("report_weekday", 6)
    if not weekly and memory.get("bank_advice"):
        return dict(memory["bank_advice"], fresh=False), ["Goldie at the Bank: no new price check today (weekly on Sundays)."]
    m = money or {}
    if m:
        by_stream = ", ".join(f"{x['label']} ${x['month']:g}" for x in m.get("streams", [])) or "nothing yet"
        money_text = (f"Earned so far: ${m['earned']:g} (this month ${m['month']:g}); spent on upgrades: ${m['spent']:g}; "
                      f"spending limit right now (30% of earnings minus what's spent): ${m['budget']:g}. Money by stream this month: {by_stream}.")
    else:
        money_text = "Money tracker not set up yet: assume $0 earned."
    units = "; ".join(f"{k}: {v}" for k, v in d.get("units", {}).items())
    prompt = f"""You are {d['agent']}, who runs the Bank of AI Town for Dev (Ohio sports TikTok, 24K followers, $0 budget until the town earns).
Your ONE job: find the purchases that will make Dev the MOST money next, ranked by return on the money, and say exactly when each is worth buying.
{money_text}
Rules: {d['spend_rule']}
What each unit does and what's holding it back: {units}
This run: {report}
Recent activity: {log[-12:]}
What Dev's real results say: {_lessons(cfg)}
Ideas to consider (not the only ones): {json.dumps(d['catalog'])}
Use Google Search to check each item's CURRENT price (and free plan, if any). Only rank something if you can tie it to a unit above and a way it brings in money.
Reply ONLY with JSON: {{"best_buy": {{"item": "...", "cost": "current price, as found", "cost_usd": number per month or one time,
  "unit": "which unit it upgrades", "makes_money_how": "the specific way it earns", "payback": "rough sales/views needed to pay it back",
  "buy_when": "the exact moment it's worth buying", "free_first": "the free way to test the idea before paying, or empty"}},
"ranked": [up to 4 more in the same shape], "free_now": ["up to 3 free upgrades to do this week"],
"verdict": "one sentence: buy now or wait, and why"}}"""
    practice = {"best_buy": {"item": "PRACTICE: HeyGen Creator", "cost": "check current price", "cost_usd": 29, "unit": "Nia (Don't Buy That, Buy This)",
                             "makes_money_how": "Nia videos with a real-looking host earn affiliate commissions", "payback": "about 15 affiliate sales a month",
                             "buy_when": "after 3 free test videos get good views", "free_first": "use the free plan's watermarked videos"},
                "ranked": [], "free_now": ["Make your Printify account", "Make your CrazyGames account"], "verdict": "Practice: keep testing for free first."}
    from .llm import OutOfRequests
    try:
        out, pairs, _ = ask_grounded(brain, prompt, HOUSE_RULES, label="Bank")
    except OutOfRequests:
        out, pairs = None, []                       # main budget used up: the lite brain does it without the price search
    if not out:
        out = brain.ask(prompt.replace("Use Google Search to check each item's CURRENT price", "Use your best knowledge of prices and say 'check the current price'"),
                        HOUSE_RULES, label="Bank", practice_answer=practice)
    def clean(b):
        if not isinstance(b, dict) or not _str(b.get("item")):
            return None
        c = {k: _str(b.get(k)) for k in ("item", "cost", "unit", "makes_money_how", "payback", "buy_when", "free_first")}
        try:
            c["cost_usd"] = round(float(b.get("cost_usd")), 2)
        except (TypeError, ValueError):
            c["cost_usd"] = None
        return c
    best = clean(out.get("best_buy"))
    ranked = [x for x in (clean(r) for r in (out.get("ranked") or [])) if x][:4]
    advice = {"best_buy": best, "ranked": ranked, "free_now": [x for x in (out.get("free_now") or []) if isinstance(x, str)][:3],
              "verdict": _str(out.get("verdict"), "No verdict this week."), "checked": today.isoformat(),
              "sources": [{"url": u, "site": t} for u, t in pairs[:6]]}
    memory["bank_checked"] = today.isoformat()
    memory["bank_advice"] = {k: v for k, v in advice.items() if k != "verdict"}   # the verdict can mention money: it stays locked
    return dict(advice, fresh=True), [f"Goldie at the Bank {'checked current prices' if pairs else 'ranked the buys (no price search this time)'}: best next buy is {best['item'] if best else 'nothing yet'}"]



# ---------------------------------------------------------------- Mr. Do-It-All (the desk: pros lined up, posts, weather)
SEASON_JOBS = {12: ["Snow removal", "Christmas lights", "TV mounting", "Furniture assembly"], 1: ["Snow removal", "Christmas lights takedown", "Junk removal", "Painting"],
               2: ["Snow removal", "Painting", "Drywall", "Bathroom remodel"], 3: ["Gutter cleaning", "Spring cleanup", "Pressure washing", "Junk removal"],
               4: ["Lawn care", "Spring cleanup", "Pressure washing", "Decks and fences"], 5: ["Lawn care", "Decks and fences", "Moving help", "Pressure washing"],
               6: ["Lawn care", "Moving help", "Decks and fences", "Painting"], 7: ["Lawn care", "Moving help", "Building projects", "Painting"],
               8: ["Lawn care", "Moving help", "Pressure washing", "Kitchen remodel"], 9: ["Gutter cleaning", "Lawn care", "Firewood", "Painting"],
               10: ["Leaf cleanup", "Gutter cleaning", "Firewood", "Christmas lights"], 11: ["Leaf cleanup", "Gutter cleaning", "Christmas lights", "Firewood"]}
DIY_OK = {"Snow removal", "Leaf cleanup", "Christmas lights", "Christmas lights takedown", "TV mounting", "Furniture assembly", "Moving help", "Junk removal",
          "Spring cleanup", "Firewood", "Lawn care", "Pressure washing", "Painting"}


def _forecast(lat, lon):
    """Free National Weather Service forecast: the next 3 days for Columbus. Returns (alerts, short text)."""
    if os.environ.get("TOWN_PRACTICE") == "1":
        return ["PRACTICE: snow tomorrow night, 2-4 inches"], "Practice forecast."
    import requests
    hdr = {"User-Agent": "ai-town (github.com/dgarrett0218/ai-town)", "Accept": "application/geo+json"}
    try:
        pt = requests.get(f"https://api.weather.gov/points/{lat},{lon}", headers=hdr, timeout=20).json()
        periods = requests.get(pt["properties"]["forecast"], headers=hdr, timeout=20).json()["properties"]["periods"][:6]
    except Exception:
        return [], ""
    alerts = []
    for p in periods:
        t = (p.get("shortForecast", "") + " " + p.get("detailedForecast", "")).lower()
        if any(w in t for w in ("snow", "sleet", "freezing rain", "ice")):
            alerts.append(f"{p['name']}: {p['shortForecast']}")
        elif "wind" in t and any(f"{n} mph" in t for n in range(30, 70)):
            alerts.append(f"{p['name']}: strong wind ({p['shortForecast']})")
    text = "; ".join(f"{p['name']}: {p['shortForecast']}, {p['temperature']}°{p['temperatureUnit']}" for p in periods)
    return alerts[:3], text


def doitall(brain, cfg, memory):
    from .llm import ask_grounded, OutOfRequests
    da, d = cfg["doitall"], cfg["districts"]["doitall"]
    today = dt.date.today()
    season = SEASON_JOBS.get(today.month, [])
    alerts, forecast = _forecast(da.get("lat", 39.96), da.get("lon", -83.0))
    push = []
    if alerts:
        push.append({"job": "Snow removal" if any(w in " ".join(alerts).lower() for w in ("snow", "sleet", "ice")) else "Storm cleanup",
                     "why": " / ".join(alerts), "when": "post your offer tonight, before it hits"})
    push += [{"job": j, "why": "in season right now", "when": "this week"} for j in season[:3] if not any(p["job"] == j for p in push)]
    desk = dict(memory.get("doitall_desk") or {}, date=today.isoformat(), alerts=alerts, forecast=forecast, push=push)
    lines = [f"Mr. Do-It-All: weather alert: {alerts[0]}" if alerts else "Mr. Do-It-All: no storms coming; pushing in-season jobs."]
    last = desk.get("bench_date")
    if last and (today - dt.date.fromisoformat(last)).days < 7 and today.weekday() != 0:
        memory["doitall_desk"] = desk
        return {"desk": desk}, lines
    trades = season[:3] + [["Kitchen remodel", "Roofing", "Bathroom remodel", "Plumbing", "Electrical"][today.isocalendar()[1] % 5]]
    prompt = f"""You are Mr. Do-It-All, the middleman who gets ANY home job done in {da['area']}: you find the pros, give customers 3 options
(cheapest, best value, most expensive) plus upgrades, and earn a referral fee ({da.get('referral_fee', '10%')}) from the pro. Dev also does simple jobs himself.
This week's trades: {', '.join(trades)}. Forecast: {forecast or 'unknown'}. Alerts: {'; '.join(alerts) or 'none'}.
1) For EACH trade, use Google Search to find {da.get('pros_per_trade', 3)} real, well-reviewed local businesses in or near {da['area']} (small local shops answer
   referral pitches more than big chains). Only list businesses you actually found.
2) Write a short partner pitch Dev can text or say to them: he sends them local jobs, they pay {da.get('referral_fee', '10%')} only when a job books, agreed in writing.
3) Write this week's posts to get customers: one TikTok caption idea (Dev's Columbus audience, he's a dad of 3 who gets stuff done), one Nextdoor post and one
   local Facebook group post. Friendly, clear, say what he does (any home job, 3 price options) and how to reach him (the link in his bio / message him).
   No fake reviews, no made-up deals.
Reply ONLY with JSON: {{"bench": [{{"trade": "...", "name": "business name", "link": "their site from search", "why": "why they're a good partner (reviews, size)"}}],
"pitch": "the partner pitch", "posts": {{"tiktok": "...", "nextdoor": "...", "facebook": "..."}}}}"""
    practice = {"bench": [{"trade": "Snow removal", "name": "PRACTICE Snow Co.", "link": "", "why": "practice"}],
                "pitch": "PRACTICE: Hi, I'm Dev with Mr. Do-It-All...", "posts": {"tiktok": "PRACTICE", "nextdoor": "PRACTICE", "facebook": "PRACTICE"}}
    try:
        out, pairs, _ = ask_grounded(brain, prompt, HOUSE_RULES, label="Mr. Do-It-All")
    except OutOfRequests:
        out, pairs = None, []
    if not out:
        try:
            out = brain.ask(prompt.replace("1) For EACH trade, use Google Search to find", "1) For EACH trade, describe (do NOT name businesses)")
                            .replace("Only list businesses you actually found.", "Use the type of pro as the name, and leave link empty."),
                            HOUSE_RULES, label="Mr. Do-It-All", practice_answer=practice)
        except OutOfRequests:                         # out of AI for today: the weather/season part still goes out
            memory["doitall_desk"] = desk
            return {"desk": desk}, lines + ["Mr. Do-It-All's weekly pro lineup waits for the next run (AI budget used up)."]
    found = [u for u, _ in pairs]
    bench = []
    for b in out.get("bench") or []:
        if not isinstance(b, dict) or not _str(b.get("name")):
            continue
        link = _str(b.get("link"))
        host = link.split("//")[-1].split("/")[0].replace("www.", "")
        verified = bool(link) and bool(found) and any(host and host in u for u in found) or bool(found) and any(_str(b.get("name")).lower() in t.lower() for _, t in pairs)
        trade = _str(b.get("trade"))
        bench.append({"trade": trade, "name": _str(b.get("name")) if found else f"{trade} pro", "verified": verified,
                      "link": link if verified else "https://www.google.com/maps/search/" + quote_plus(f"{trade} near {da['area']}"),
                      "why": _str(b.get("why")), "diy": trade in DIY_OK})
    posts = out.get("posts") if isinstance(out.get("posts"), dict) else {}
    desk.update(bench=bench[:16], pitch=_str(out.get("pitch")), posts={k: _str(posts.get(k)) for k in ("tiktok", "nextdoor", "facebook")},
                bench_date=today.isoformat(), trades=trades)
    memory["doitall_desk"] = desk
    lines.append(f"Mr. Do-It-All lined up {len(bench)} pro(s) for {', '.join(trades)} and wrote this week's posts")
    return {"desk": desk}, lines



# ---------------------------------------------------------------- Dropship Lab (products for the Shopify store, with the real math)
def _profit(price, cost, ship, d):
    fee = price * d.get("shopify_fee_pct", 2.9) / 100 + d.get("shopify_fee_fixed", 0.30)
    profit = price - cost - ship - fee
    return round(fee, 2), round(profit, 2), round(max(0.0, profit - price * d.get("target_margin_pct", 30) / 100), 2)


def dropship_lab(brain, cfg, memory):
    """Finds products worth selling in Sauce Supply. Proof required. The math is done here (not by the AI), from the AI's
    cost ESTIMATES, which Dev must confirm with a real supplier before listing."""
    d = cfg["districts"]["dropship_lab"]
    today = dt.date.today()
    posts = [p for p in news.reddit_hot(d.get("proof_subs", []), per_sub=6, window="week") if p.get("title")][:30]
    trends = news.google_trends(limit=15)
    post_text = "\n".join(f"{i + 1}. [r/{p.get('sub', '')}] {p['title']}" + (f" ({p['score']} upvotes)" if p.get("score") else "") for i, p in enumerate(posts))
    board = memory.get("dropship_board", [])
    prompt = f"""You are {d['agent']}, who finds products for Dev's Shopify store "{d['store']}" (dropshipped: a supplier ships, no inventory).
Who buys: {d['audience']}. Dev sells them with his OWN TikTok videos first (free traffic), paid ads only later.
Already in the store: {'; '.join(d.get('in_store', []))}. Already on the board: {'; '.join(b['name'] for b in board) or 'none'}.
Month: {today.strftime('%B')} (think about the season: holidays, winter, playoffs, Super Bowl watch parties, back to school...).
What people are excited about this week (numbered):
{post_text or 'nothing came in'}
Google searches spiking today: {'; '.join(t.get('title', '') for t in trends[:12]) or 'none'}

Pick 3 products that are: easy to show in a 15-second video (the "wow" is visible), priced $20-$60, light and small to ship, not fragile,
not medical, not a brand-name item, not something TikTok or Shopify restricts, and a fit for Dev's audience. Proof: cite the posts above
that show people want it, or say which search is spiking. No proof = don't pick it.
Give honest ESTIMATES for supplier cost and shipping (typical for this kind of product from a dropship supplier) and a price people pay.
Reply as {{"products": [{{"name": "generic product name, no brands", "who": "which part of his audience buys it", "why_now": "one sentence",
"proof": [post numbers], "proof_search": "spiking search, or empty", "est_cost": number, "est_ship": number, "price": number,
"hooks": ["3 first lines for Dev's TikTok videos, each showing the product doing its thing"],
"description": "2-3 sentence store description, no fake claims, no reviews", "risk": "the catch (returns, breakage, saturated, slow shipping...)",
"score": 1-10}}]}}"""
    practice = {"products": [{"name": "PRACTICE: Heated Stadium Seat Cushion", "who": "sports dads", "why_now": "playoff games in the cold",
                              "proof": [1], "proof_search": "", "est_cost": 14, "est_ship": 6, "price": 44.99,
                              "hooks": ["Bleachers at 20 degrees? Watch this.", "", ""], "description": "Practice.", "risk": "bulky to ship", "score": 7}]}
    out = brain.ask(prompt, HOUSE_RULES, label="Dropship Lab", practice_answer=practice)
    picks, dropped = [], 0
    for p in out.get("products") or []:
        if not isinstance(p, dict) or not _str(p.get("name")):
            continue
        ids = [i for i in (p.get("proof") or []) if isinstance(i, int) and 0 < i <= len(posts)]
        if not ids and not _str(p.get("proof_search")):
            dropped += 1
            continue
        try:
            cost, ship, price = float(p.get("est_cost")), float(p.get("est_ship")), float(p.get("price"))
        except (TypeError, ValueError):
            dropped += 1
            continue
        fee, profit, ad_room = _profit(price, cost, ship, d)
        if profit <= 5:
            dropped += 1
            continue
        try:
            score = max(1, min(10, int(p.get("score"))))
        except (TypeError, ValueError):
            score = 5
        picks.append({"name": _str(p.get("name")), "who": _str(p.get("who")), "why_now": _str(p.get("why_now")),
                      "proof": [{"title": posts[i - 1]["title"], "link": posts[i - 1].get("link", "")} for i in ids[:3]],
                      "proof_search": _str(p.get("proof_search")), "est_cost": cost, "est_ship": ship, "price": price, "fees": fee,
                      "profit": profit, "max_ad_per_sale": profit, "ad_room_at_target": ad_room,
                      "hooks": [h for h in (p.get("hooks") or []) if isinstance(h, str) and h][:3], "description": _str(p.get("description")),
                      "risk": _str(p.get("risk")), "score": score, "date": today.isoformat(),
                      "find_supplier": "https://www.google.com/search?q=" + quote_plus(f"{_str(p.get('name'))} dropshipping supplier US warehouse")})
    board = sorted(board + picks, key=lambda b: (b["score"], b["profit"]), reverse=True)
    seen, kept = set(), []
    for b in board:
        if b["name"].lower() not in seen:
            seen.add(b["name"].lower())
            kept.append(b)
    memory["dropship_board"] = kept[:6]
    lines = [f"Dropship Lab found {len(picks)} product(s): " + "; ".join(f"{x['name']} (~${x['profit']:.0f} profit each)" for x in picks)]
    if dropped:
        lines.append(f"Dropship Lab threw out {dropped}: no proof, or too little profit after costs.")
    return {"products": picks, "board": memory["dropship_board"]}, lines


# --------------------------------------------------------------------- Mayor
DEV_RULES = """Dev's rules (you are Dev: decide exactly the way he would):
- Everything is about making money. Brutally honest, no hype. If something won't make money, say so.
- $0 budget until the town earns: free first, spend only what the Bank says is safe.
- Never show or stream game broadcast footage (Dev already got a TikTok warning for it).
- Kids: first names only, no school, street, house or plates, helmets on bikes, nothing posted until Dev says it's perfect.
- Nia never claims she used a product; captions carry #ad / AI host. Merch never uses team names, logos, players or schools.
- No customer names, phones or addresses in public. No scraping or auto-posting to Facebook, Discord, Craigslist or Nextdoor.
- Dev is a dad of 3 with limited time: the best order is the one that makes the most money per minute of HIS time, soonest."""


def mayor(brain, cfg, report, pitches, work="", findings=None, memory=None):
    """The Mayor is Dev. He checks everybody's work, grades every unit, sends back what's weak (the note reaches that unit's
    next run), ranks every pitch by money per minute of Dev's time, and writes Dev's orders for today."""
    m = cfg["districts"]["mayor"]
    memory = memory if memory is not None else {}
    minutes = int(m.get("dev_minutes_per_day", 120))
    lines = []
    for district, items in pitches.items():
        if items:
            lines.append(f"{district}:\n" + "\n".join(f"  - {x}" for x in items[:3]))
    board = "\n".join(lines) or "(no district had anything this run)"
    hist = memory.get("orders_history", [])[-40:]
    done = [h["task"] for h in hist if h.get("done")][-8:]
    skipped = [h["task"] for h in hist if h.get("done") is False][-8:]
    issues = "\n".join(f"- [{f['severity']}] {f['district']}: {f['problem']} ({f['item']})" for f in (findings or [])[:15]) or "none"
    sunday = dt.date.today().weekday() == 6
    prompt = f"""You are the Mayor of AI Town, and the Mayor IS Dev: you run the town for him and check everybody's work the way he would.
{DEV_RULES}

1) CHECK EVERYBODY'S WORK. What each unit actually made this run:
{work or '(nothing made this run)'}
The inspector already pulled anything that broke a hard rule:
{issues}
Grade every unit that made something (A = would make money as-is, C = needs work, F = useless or risky). For anything below A, give ONE specific fix
that unit must do next run (the note goes straight to that unit).

2) PICK. Each unit's best 3 pitches:
{board}
Score every pitch: money (realistic $ in the next 30 days), minutes of Dev's time, days until money comes in, confidence 1-10.
Pick the 3 with the most money per minute of Dev's time, soonest. Free quick wins beat big long shots unless the big one is clearly worth it.

3) DEV'S ORDERS for today: up to 4 tasks that fit in {minutes} minutes total, most important first, each with minutes.
Dev did these recently: {'; '.join(done) or 'no record yet'}. He skipped these: {'; '.join(skipped) or 'none'}.
Don't keep pushing what he skips unless it's the money-maker; then say why in one line.
Where money is coming from (most first): {', '.join(memory.get('money_rank', [])) or 'nothing logged yet'}.
Run facts: {report}
What Dev's real results say: {_lessons(cfg)}
{"4) It's Sunday: also write the week review: what worked, what to cut, what to double down on next week." if sunday else ""}
Reply as {{"headline": "one honest line",
"grades": [{{"district": "unit name", "grade": "A|B|C|D|F", "fix": "one specific fix for next run, or empty for A"}}],
"picks": [{{"district": "unit name", "pitch": "short", "money": "$ estimate", "minutes": number, "days_to_cash": number, "confidence": number, "why": "one sentence"}}],
"orders": [{{"task": "exactly what to do", "minutes": number, "why": "how it makes money"}}],
"next_level": "one concrete way to beat the best result so far", "note": "one sentence on what the town tries next",
"week_review": {"{"}"worked": "...", "cut": "...", "double_down": "..."{"}"} or null}}"""
    practice = {"headline": "Practice run finished: every district works.",
                "grades": [{"district": "Ohio Sports Arena", "grade": "B", "fix": "PRACTICE: open with the score in the first line."}],
                "picks": [{"district": "Ohio Sports", "pitch": "PRACTICE: the first Ohio sports video", "money": "$0-20", "minutes": 20, "days_to_cash": 30, "confidence": 5, "why": "Sports videos are your proven lane."}],
                "orders": [{"task": "Film today's Ohio video from Film This", "minutes": 20, "why": "Views are the base of everything."},
                           {"task": "Make your Printify account", "minutes": 10, "why": "Unlocks merch sales."}],
                "next_level": "Post your first videos and record their views in results.csv so the town can learn what works.",
                "note": "On a real run, the Mayor checks every unit's work and picks the best 3.", "week_review": None}
    out = brain.ask(prompt, HOUSE_RULES, label="Mayor", practice_answer=practice)

    def num(v, default=0):
        try:
            return float(v)
        except (TypeError, ValueError):
            return default
    picks = []
    for p in (out.get("picks") or [])[:3]:
        if isinstance(p, dict) and _str(p.get("pitch")):
            picks.append({"district": _str(p.get("district")), "pitch": _str(p.get("pitch")), "why": _str(p.get("why")), "money": _str(p.get("money")),
                          "minutes": int(num(p.get("minutes"))), "days_to_cash": int(num(p.get("days_to_cash"))), "confidence": int(num(p.get("confidence")))})
    orders, total = [], 0
    for o in out.get("orders") or []:
        if isinstance(o, dict) and _str(o.get("task")):
            mins = max(1, int(num(o.get("minutes"), 15)))
            if total + mins > minutes and orders:
                break
            total += mins
            orders.append({"task": _str(o.get("task")), "minutes": mins, "why": _str(o.get("why"))})
    grades = [{"district": _str(g.get("district")), "grade": _str(g.get("grade")).upper()[:1] or "?", "fix": _str(g.get("fix"))}
              for g in (out.get("grades") or []) if isinstance(g, dict) and _str(g.get("district"))]
    notes = memory.setdefault("mayor_notes", {})          # each unit reads its note on its next run
    for g in grades:
        if g["fix"] and g["grade"] != "A":
            notes[g["district"]] = {"note": g["fix"], "grade": g["grade"], "date": dt.date.today().isoformat()}
        elif g["grade"] == "A":
            notes.pop(g["district"], None)
    wr = out.get("week_review") if isinstance(out.get("week_review"), dict) else None
    clean = {"headline": _str(out.get("headline"), "Run finished."), "picks": picks, "grades": grades, "orders": orders,
             "do_today": [o["task"] for o in orders][:4], "minutes": total, "next_level": _str(out.get("next_level")), "note": _str(out.get("note")),
             "week_review": {k: _str(wr.get(k)) for k in ("worked", "cut", "double_down")} if wr else None}
    return clean, ([f"Mayor: {clean['headline']}"] + [f"Mayor graded {g['district']}: {g['grade']}" + (f" (fix: {g['fix']})" if g["fix"] else "") for g in grades]
                   + [f"Mayor's pick #{i + 1} ({p['district']}): {p['pitch']}" for i, p in enumerate(picks)])


# ---------------------------------------------------------------- Shirt Studio
SHIRT_BLOCKED = ["buckeye", "ohio state", "osu", "browns", "cavs", "cavaliers", "bengals", "guardians", "reds",
                 "blue jackets", "crew sc", "dawg pound", "who dey", "nfl", "nba", "mlb", "nhl", "ncaa", "big ten",
                 "michigan", "wolverine", "the ohio", "lebron", "burrow", "mahomes", "kelce", "swift", "disney", "marvel", "nike"]


def _shirt_ok(design):
    text = " ".join(str(design.get(k, "")) for k in ("slogan", "title", "art", "tags")).lower()
    return not any(re.search(r"\b" + re.escape(w) + r"\b", text) for w in SHIRT_BLOCKED)



# ---------------------------------------------------------------- Game Studio (money games)
CATALOG = os.path.join(os.path.dirname(__file__), "game_catalog.json")


def game_studio(brain, cfg, memory):
    """Every day: look for upgrades to the games we already have FIRST, then plan the next game only when one is due."""
    d = cfg["districts"]["game_studio"]
    cat = json.load(open(CATALOG))
    today = dt.date.today()
    games = cat.get("games", [])

    def days_since(kind):
        ds = [g.get("made") for g in games if g.get("kind") == kind and g.get("made")]
        planned = memory.get("game_planned", {}).get(kind)
        ds += [planned] if planned else []
        if not ds:
            return 999
        return (today - max(dt.date.fromisoformat(x) for x in ds)).days

    # Portal Scout: once a week, see what's on CrazyGames' and Poki's new and sports lists
    scout_lines, scout = [], memory.get("portal_scout")
    last = memory.get("portal_scout_date")
    if not last or (today - dt.date.fromisoformat(last)).days >= 7:
        try:
            from . import portals
            lists, report = portals.scout(memory.get("portal_lists"))
            if report:
                memory["portal_lists"], memory["portal_scout_date"] = lists, today.isoformat()
                scout = memory["portal_scout"] = {"date": today.isoformat(), "pages": report}
                scout_lines.append(f"Portal Scout read {len(report)} portal page(s)")
            else:
                scout_lines.append("Portal Scout couldn't read CrazyGames or Poki this week (sites blocked or changed). Game ideas use the genre list instead.")
        except Exception as e:
            scout_lines.append(f"Portal Scout hit a problem: {str(e)[:80]}")
    scout_text = "\n".join(f"- {k.replace('_', ' ')}: {', '.join(v['top'][:10])}" + (f" (NEW this week: {', '.join(v['new_this_week'])})" if v.get("new_this_week") else "")
                           for k, v in ((scout or {}).get("pages") or {}).items()) or "no portal lists yet"

    due = [k for k, every in (("portal", cat.get("portal_every_days", 14)), ("stream", cat.get("stream_every_days", 4))) if days_since(k) >= every]
    notes = memory.get("game_notes", [])[-10:]
    heads = [s["title"] for s in sports.stories(keywords=None, max_age_hours=36, limit=10)] if due else []
    lines = []
    for g in games:
        lines.append(f"- {g['name']} ({g['kind']}, {g.get('sport', '')}, v{g.get('version', 1)}, {g.get('status', '')})\n"
                     f"  features: {', '.join(g.get('features', []))}\n  known issues: {', '.join(g.get('known_issues', [])) or 'none'}\n"
                     f"  Dev's notes: {'; '.join(g.get('dev_notes', [])) or 'none'}\n  portal numbers: {json.dumps(g.get('stats') or {}) or 'not live yet'}")
    prompt = f"""You are {d['agent']}, who runs a small game studio whose ONLY goal is money:
- PORTAL games (CrazyGames, Poki): free HTML5 games paid by ad revenue share. Money = players x minutes played x ad breaks. Players stay when the game is instant, one-tap, fair, with quick restarts and a reason to try again.
- STREAM games: played by Dev (TikTok @devgot2muchsauce, Ohio sports, 24K followers) on his PC while LIVE, where chat joins in. Money = longer LIVEs, more viewers, gifts and follows.
Rules: no real team names, logos, players or leagues (ad networks ban it). Never show game broadcasts.

STEP 1, always: our games right now
{chr(10).join(lines)}
Dev's general notes: {'; '.join(notes) or 'none'}
Pick the 3 upgrades that will make the most money soonest, across all games. Each one must be specific enough to build (what changes on screen), not vague advice. Use the portal numbers if there are any (low minutes = fix the first 30 seconds; low return = add a reason to come back).

STEP 2, only if a new game is due ({', '.join(due) or 'nothing is due today: skip step 2 and return new_game as null'}):
Design ONE new game of the due kind (portal first if both are due). Proven portal genres: {'; '.join(cat.get('proven_portal_genres', []))}.
PROOF from the portals (games on their lists right now, from Portal Scout {(scout or {}).get('date', '')}):
{scout_text}
A portal game must be the same TYPE as games on these lists (say which ones in "proof"), made our own way.
Stream formats that work: {'; '.join(cat.get('stream_formats', []))}. Today's sports headlines for a theme: {'; '.join(heads[:8]) or 'none'}.
It must be different from the games we have and buildable as ONE HTML page.

Reply as {{"upgrades": [{{"game": "game name", "change": "what to build", "why_money": "how it adds minutes, return visits, shares or gifts", "effort": "small|medium|big"}}],
"new_game": null or {{"kind": "portal|stream", "name": "...", "sport": "...", "pitch": "one sentence a player gets instantly",
  "core_loop": "what you do every 10 seconds", "controls": "one-tap / keys", "why_replay": "...", "ad_breaks": "where ads go (portal) or empty",
  "chat": "what chat types and what it does (stream) or empty", "tiktok_clip": "the 10-second clip Dev posts with the link", "build_notes": "the 3 hardest parts to get right", "proof": "which portal games show this type works"}}}}"""
    practice = {"upgrades": [{"game": "Pocket Passer", "change": "PRACTICE: add a 3-throw tutorial", "why_money": "more first-time players stay", "effort": "small"}],
                "new_game": None}
    out = brain.ask(prompt, HOUSE_RULES, label="Game Studio", practice_answer=practice)
    ups = []
    for u in out.get("upgrades") or []:
        if isinstance(u, dict) and _str(u.get("change")):
            ups.append({k: _str(u.get(k)) for k in ("game", "change", "why_money", "effort")})
    ng = out.get("new_game") if isinstance(out.get("new_game"), dict) else None
    if ng and _str(ng.get("name")) and due:
        ng = {k: _str(ng.get(k)) for k in ("kind", "name", "sport", "pitch", "core_loop", "controls", "why_replay", "ad_breaks", "chat", "tiktok_clip", "build_notes", "proof")}
        if ng["kind"] not in due:
            ng["kind"] = due[0]
        ng["date"] = today.isoformat()
        memory.setdefault("game_planned", {})[ng["kind"]] = today.isoformat()
    else:
        ng = None
    studio = {"date": today.isoformat(), "upgrades": ups[:3], "new_game": ng,
              "catalog": [{k: g.get(k) for k in ("name", "kind", "sport", "url", "version", "status")} for g in games],
              "portal_scout": scout}
    log = scout_lines + [f"{d['agent']} checked {len(games)} game(s) and found {len(ups[:3])} upgrade(s)"]
    if ng:
        log.append(f"{d['agent']} planned a new {ng['kind']} game: {ng['name']}")
    return {"studio": studio}, log


def shirt_studio(brain, cfg, memory, own_lines=None):
    """Merch Studio: looks every day for clothes people actually want (style trends, fan sayings, Dev's own lines),
    shows the ideas, and once a week (drop day) turns the best 3 into print files + mockups. Big moments get rushed same day."""
    d = cfg["districts"]["shirt_studio"]
    today = dt.date.today()
    style = news.reddit_hot(d.get("style_subs", []), per_sub=5, window="week")
    fans = news.reddit_hot(cfg["districts"]["ohio_sports"].get("fan_subs", []), per_sub=3, window="day")
    posts = [p for p in style if p.get("title")][:24] + [p for p in fans if p.get("title")][:18]
    n_style = len([p for p in style if p.get("title")][:24])
    own = [x for x in (own_lines or []) if x][:8]
    post_text = "\n".join(f"{i + 1}. [{'STYLE' if i < n_style else 'FANS'} r/{p.get('sub', '')}] {p['title']}"
                          + (f" ({p['score']} upvotes)" if p.get("score") else "") for i, p in enumerate(posts))
    prompt = f"""You are {d['agent']}, head of Merch for Dev (TikTok @devgot2muchsauce, "DevGot2MuchSauce", Ohio sports reactions, dad of 3, 24K followers).
Merch is print-on-demand through Printify (nothing paid until someone buys), sold on TikTok Shop so Dev can pin it in videos and on LIVE.
Items we can make: {', '.join(d['items'])}. Colors: {', '.join(d['colors'])}.

What people are posting right now (numbered):
{post_text or 'nothing came in today'}
Dev's own recent lines and video titles: {'; '.join(own) or 'none today'}
Dev's brand: {d['brand']}. Catchphrases: {', '.join(d['sauce_lines'])}.
Already done (don't repeat): {', '.join(m.get('design_text', '') for m in memory.get('merch_week', [])[-30:]) or 'none'}

Come up with 5 merch ideas, mixing these lines:
- "sauce": Dev's own brand ("Too Much Sauce" merch). Clean, wearable, looks like real streetwear, not a meme. Proof not needed.
- "style": the CLOTHES people want right now (fit, item, color, vibe: e.g. boxy heavyweight tees, washed colors, small chest hits with a big back print, trucker hats). Cite the STYLE posts that show it.
- "slogan": something Ohio fans are saying THIS week, as a shirt. Cite the FANS posts or Dev's lines that show it.
- "moment": only if something huge just happened that fans will want to wear TODAY. Cite it.
HARD RULES (or TikTok Shop and Etsy pull it): NO team names, nicknames, logos, mascots, players, coaches, leagues, schools or brands. Nothing about real people.
Say it so a fan gets it without the team name. Text is 1 to 6 words.
Reply as {{"ideas": [{{"line": "sauce|style|slogan|moment", "item": "one item from the list", "color": "one color from the list",
"placement": "front|back|left chest|sleeve", "design_text": "the exact words printed", "line2": "optional small second line or empty",
"look": "how it should look (font vibe, small graphic, layout)", "why_now": "one sentence: why people buy this now",
"proof": [post numbers], "title": "listing title under 100 characters", "tags": ["up to 13 tags under 20 characters"],
"price": "like $29.99", "score": 1-10 for how likely it sells}}]}}"""
    practice = {"ideas": [{"line": "sauce", "item": "heavyweight tee", "color": "vintage black", "placement": "front",
                           "design_text": "PRACTICE: Got 2 Much Sauce", "line2": "", "look": "big bold stacked letters",
                           "why_now": "Practice sample.", "proof": [], "title": "PRACTICE title", "tags": ["sauce"], "price": "$29.99", "score": 7}]}
    out = brain.ask(prompt, HOUSE_RULES, label="Shirt Studio", practice_answer=practice)
    ideas, dropped = [], 0
    for it in out.get("ideas") or []:
        if not isinstance(it, dict) or not _str(it.get("design_text")):
            continue
        line = _str(it.get("line")).lower()
        if line not in ("sauce", "style", "slogan", "moment"):
            continue
        check = {"slogan": it.get("design_text"), "title": it.get("title"), "art": " ".join(map(str, [it.get("look"), it.get("line2")])), "tags": it.get("tags")}
        if not _shirt_ok(check):
            dropped += 1
            continue
        ids = [i for i in (it.get("proof") or []) if isinstance(i, int) and 0 < i <= len(posts)]
        if line == "style":
            ids = [i for i in ids if i <= n_style]
        if line != "sauce" and not ids and not (line == "slogan" and own):
            dropped += 1
            continue
        item = _str(it.get("item")).lower()
        item = item if item in d["items"] else d["items"][0]
        try:
            score = max(1, min(10, int(it.get("score"))))
        except (TypeError, ValueError):
            score = 5
        ideas.append({"line": line, "item": item, "color": _str(it.get("color"), "black"), "placement": _str(it.get("placement"), "front"),
                      "design_text": _str(it.get("design_text"))[:60], "line2": _str(it.get("line2"))[:40], "look": _str(it.get("look")),
                      "why_now": _str(it.get("why_now")), "title": _str(it.get("title"))[:100],
                      "tags": [str(t)[:20] for t in (it.get("tags") or []) if isinstance(t, str)][:13], "price": _str(it.get("price"), "$29.99"),
                      "score": score, "date": today.isoformat(),
                      "proof": [{"title": posts[i - 1]["title"], "link": posts[i - 1].get("link", "")} for i in ids[:3]]})
    ideas = ideas[:5]
    week = [m for m in memory.get("merch_week", []) if m.get("date", "") >= (today - dt.timedelta(days=14)).isoformat()] + ideas
    memory["merch_week"] = week[-60:]
    rush = [i for i in ideas if i["line"] == "moment" and i["score"] >= 8][:1]
    drop = []
    if today.weekday() == d.get("drop_weekday", 4):
        recent = [m for m in memory["merch_week"] if m.get("date", "") >= (today - dt.timedelta(days=7)).isoformat() and not m.get("dropped")]
        drop = sorted(recent, key=lambda m: m.get("score", 0), reverse=True)[:3]
        for m in drop:
            m["dropped"] = True
    lines = [f"Merch Studio found {len(ideas)} idea(s): " + "; ".join(f"{i['design_text']} ({i['line']}, {i['item']})" for i in ideas)]
    if dropped:
        lines.append(f"Merch Studio threw out {dropped} idea(s): a team/player/brand name, or no proof people want it.")
    if drop:
        lines.append("Merch drop day: " + ", ".join(m["design_text"] for m in drop))
    if rush:
        lines.append(f"Merch Studio rushed a moment shirt: {rush[0]['design_text']}")
    return {"ideas": ideas, "drop": [dict(m) for m in drop], "rush": rush}, lines


# ---------------------------------------------------------------- Game Day (LIVE kit + Dev's Picks)
def game_day(brain, cfg, memory, games, record_line=""):
    """On days an Ohio team plays: a safe LIVE plan for game night, and Dev's pick for every game."""
    today_games = [g for g in games if g["status"] in ("today", "live")]
    if not today_games:
        return {"kits": [], "picks": []}, ["Game Day: no Ohio games today, so no LIVE kit."]
    stories_ = sports.stories(keywords=[g["name"].split()[-1] for g in today_games], max_age_hours=48, limit=12)
    glines = "\n".join(f"G{i+1}. {g['line']}" for i, g in enumerate(today_games))
    prompt = f"""You are Coach Sauce's game-day producer for Dev (Ohio sports TikTok, 24K followers).
Ohio games today, from ESPN's scoreboard:
{glines}
Recent stories (ESPN, Bleacher Report, NFL.com, NBA.com, MLB.com, theScore only):
{sports.as_text(stories_) or "(none)"}
{record_line}

For EACH game, make a LIVE kit Dev can run on TikTok LIVE during the game WITHOUT showing the broadcast.
Hard rule: his camera is on HIM, maybe a scoreboard graphic or stat sheet. Never the game, never the TV, never game audio. (His account was warned for that.)
Facts only from the lists above. Opinions are fine when they're clearly his.
Reply as {{"games": [{{"ref": "G1",
"title": "LIVE title that makes people tap in, under 60 characters",
"stakes": "one or two sentences: why this game matters",
"run_of_show": [{{"when": "30 min before", "what": "what Dev does"}}, {{"when": "kickoff / tip-off", "what": "..."}}, {{"when": "halftime / intermission", "what": "..."}}, {{"when": "final", "what": "..."}}],
"talking_points": ["4 to 6 points with facts from the lists"],
"polls": ["3 questions for chat, like 'Who scores first? Type 1 or 2'"],
"pick": {{"team": "the team Dev picks to win (full name)", "score": "predicted final like 24-17", "why": "one sentence"}}}}]}}"""
    out = brain.ask(prompt, HOUSE_RULES, label="Game Day", practice_answer={"games": [
        {"ref": "G1", "title": "PRACTICE: Cavs game night LIVE", "stakes": "Practice only.", "run_of_show": [{"when": "30 min before", "what": "Practice."}],
         "talking_points": ["Practice point."], "polls": ["Practice poll?"], "pick": {"team": "Cleveland Cavaliers", "score": "112-104", "why": "Practice."}}]})
    refs = {f"G{i+1}": g for i, g in enumerate(today_games)}
    kits, picks = [], []
    for k in out.get("games", []):
        if not isinstance(k, dict):
            continue
        g = refs.get(_str(k.get("ref")).upper())
        if not g:
            continue
        kit = {"game": g["line"], "game_id": g.get("id", ""), "title": _str(k.get("title")), "stakes": _str(k.get("stakes")),
               "run_of_show": [{"when": _str(x.get("when")), "what": _str(x.get("what"))} for x in (k.get("run_of_show") or []) if isinstance(x, dict)][:6],
               "talking_points": [_str(x) for x in (k.get("talking_points") or []) if _str(x)][:6],
               "polls": [_str(x) for x in (k.get("polls") or []) if _str(x)][:4], "date": dt.date.today().isoformat()}
        pk = k.get("pick") if isinstance(k.get("pick"), dict) else {}
        if _str(pk.get("team")) and g.get("id"):
            kit["pick"] = {"team": _str(pk.get("team")), "score": _str(pk.get("score")), "why": _str(pk.get("why"))}
            picks.append({"date": kit["date"], "game_id": g["id"], "game": g["line"], "pick_team": kit["pick"]["team"],
                          "pick_score": kit["pick"]["score"], "why": kit["pick"]["why"]})
        kits.append(kit)
    return {"kits": kits, "picks": picks}, [f"Game Day: LIVE kit ready for {k['title'] or k['game']}" for k in kits] + [f"Dev's Pick: {p['pick_team']} ({p['pick_score']})" for p in picks]


# ---------------------------------------------------------------- Family Channel (Dev's kids' YouTube channel)
def family_counters(cfg, today=None):
    """Piano Day N, Dirt Bike Day N... and the next milestone video for each."""
    d = cfg["districts"]["family_channel"]
    today = today or dt.date.today()
    out = []
    for c in d.get("counters", []):
        start = dt.date.fromisoformat(c["start"])
        n = (today - start).days + 1
        nxt = next((m for m in d.get("milestones", [1, 7, 30, 100, 365]) if m >= max(1, n)), None)
        out.append({"name": c["name"], "who": c["who"], "start": c["start"], "day": n,
                    "next": nxt, "next_date": (start + dt.timedelta(days=nxt - 1)).isoformat() if nxt else "",
                    "video": c.get("video", "{n}").format(n=nxt) if nxt else ""})
    return out


def family_channel(brain, cfg, memory):
    """Once a week: the plan for the kids' own channel: what to film, how to film it, titles,
    thumbnails and growth moves. Dev runs the channel; the kids are the stars."""
    d = cfg["districts"]["family_channel"]
    today = dt.date.today()
    last = memory.get("family_plan_date", "")
    if last and (today - dt.date.fromisoformat(last)).days < 6 and os.environ.get("TOWN_FORCE_FAMILY") != "1":
        return {}, ["Family Channel: this week's plan is already made."]
    posts = news.reddit_hot(d.get("reddit_subs", []), per_sub=4, window="week")
    posts.sort(key=lambda p: (p["score"] or 0), reverse=True)
    kids = "\n".join(f"- {k['who']}: loves {', '.join(k['loves'])}" for k in d["kids"])
    done = memory.get("family_done", [])[-40:]
    counters = family_counters(cfg, today)
    soon = [c for c in counters if c["next"] and 0 <= (dt.date.fromisoformat(c["next_date"]) - today).days <= 7]
    ctext = "\n".join(f"- {c['name']} ({c['who']}): " + (f"Day {c['day']}" if c["day"] >= 1 else f"starts {c['start']}")
                      + (f"; milestone Day {c['next']} is on {c['next_date']}" if c["next"] else "") for c in counters)
    prompt = f"""You are {d['agent']}, the producer of Dev's KIDS' family YouTube channel (Dev runs it; his kids are the stars).
The kids:
{kids}
Things they have: {', '.join(d.get('gear', []))}
Today is {today:%A %B %d, %Y}. Plan around the calendar (holidays, school breaks, seasons, new game updates).
What's hot this week in their worlds (Reddit, for ideas only):
{chr(10).join(f"- r/{p['sub']}: {p['title']}" for p in posts[:20]) or "(nothing this week)"}
Already planned before (don't repeat): {', '.join(done) or 'none yet'}
Progress counters (journey videos grow channels: Day 1 vs today):
{ctext}
{("A milestone lands THIS WEEK, so make it one of the videos: " + "; ".join(c['video'] + " on " + c['next_date'] for c in soon)) if soon else ""}

{d['rules']}

Make THIS WEEK's plan: 3 videos (at least one for each kid) that real kids and parents would click.
For each: a title kids click (no clickbait lies), the thumbnail idea and 2-4 thumbnail words, what to film as a simple shot list
Dev can follow with a phone, the opening line the kid says in the first 3 seconds, how long it should be, Short or long video,
whether to mark it "made for kids", and one safety note if it's needed.
Also: one series idea that can repeat every week, and 3 growth moves for the channel this week.
Reply as {{"week_theme": "one line", "videos": [{{"kid": "son | daughter | both", "title": "...", "thumbnail": "the picture idea", "thumb_words": "2-4 words",
"opening_line": "what the kid says first", "shots": ["shot 1", "shot 2", "..."], "length": "like 8-10 minutes or 45 seconds", "type": "Short | long",
"made_for_kids": "yes | no, and why in a few words", "safety": "one note, or empty"}}],
"series": {{"name": "...", "how": "one or two sentences"}}, "growth": ["move 1", "move 2", "move 3"]}}"""
    out = brain.ask(prompt, HOUSE_RULES, label="Family Channel", practice_answer={"week_theme": "PRACTICE week", "videos": [
        {"kid": "both", "title": "PRACTICE: Christmas morning surprise", "thumbnail": "Kids' faces seeing the gifts", "thumb_words": "BEST CHRISTMAS?!",
         "opening_line": "It's Christmas morning!", "shots": ["Practice shot"], "length": "8-10 minutes", "type": "long",
         "made_for_kids": "no: a family video for everyone", "safety": ""}], "series": {"name": "PRACTICE series", "how": "Practice."}, "growth": ["Practice move"]})
    vids = []
    for v in out.get("videos", []):
        if not isinstance(v, dict) or not _str(v.get("title")):
            continue
        vids.append({k: _str(v.get(k)) for k in ("kid", "title", "thumbnail", "thumb_words", "opening_line", "length", "type", "made_for_kids", "safety")}
                    | {"shots": [_str(x) for x in (v.get("shots") or []) if _str(x)][:10]})
    ser = out.get("series") if isinstance(out.get("series"), dict) else {}
    plan = {"date": today.isoformat(), "week_theme": _str(out.get("week_theme")), "videos": vids[:4],
            "series": {"name": _str(ser.get("name")), "how": _str(ser.get("how"))},
            "growth": [_str(x) for x in (out.get("growth") or []) if _str(x)][:4]}
    memory["family_plan_date"] = today.isoformat()
    memory["family_done"] = (done + [v["title"] for v in vids])[-60:]
    return {"plan": plan}, [f"Family Channel planned: {v['title']}" for v in vids]
