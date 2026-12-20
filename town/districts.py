"""Every district of the town. Each one asks the brain for work and returns
what it made plus lines for the town's activity log."""
import datetime as dt

from . import news

HOUSE_RULES = """You work inside AI Town, a team of AI agents helping an Ohio-based content creator earn money.
Rules you never break:
- Be truthful. For news or sports, use ONLY facts in the headlines you are given. Never invent scores, stats, quotes, injuries or trades. If a detail isn't in the headline, don't state it.
- No game footage, league logos or copyrighted music: videos are the creator's own takes, graphics and voice.
- No gambling picks, betting odds, politics, or anything mean about real people.
- Original work only: no copying other creators.
- Answer with JSON only, exactly in the shape asked for."""

VIDEO_SHAPE = """{
  "title": "upload title, under 70 characters",
  "top_title": "1 to 4 punchy words shown big in gold at the top",
  "stat_big": "optional short number or word for a stat card, like '6 STRAIGHT' (or empty)",
  "stat_small": "optional label under the stat (or empty)",
  "narration": "the full voiceover, 70 to 110 words, spoken naturally, strong hook in the first sentence",
  "caption": "post caption, 1 to 2 sentences",
  "hashtags": ["5 to 8 hashtags without the # sign"],
  "headline_ids": [numbers of the headlines you used]
}"""


def _video(agent_out, headlines_used, district):
    v = dict(agent_out)
    ids = v.pop("headline_ids", []) or []
    v["sources"] = [headlines_used[i - 1]["link"] for i in ids if isinstance(i, int) and 0 < i <= len(headlines_used)]
    v["district"] = district
    return v


# ---------------------------------------------------------------- Trend Scout
def trend_scout(brain, cfg, memory):
    d = cfg["districts"]["trend_scout"]
    items = news.headlines([news.google_news(q, days=7) for q in d["searches"]], per_feed=5)
    prompt = f"""You are {d['agent']}, the Trend Scout. Your job: spot NEW and changing ways creators make money.
Here are this week's headlines:
{news.as_text(items)}

Ideas the town already knows about (don't repeat): {', '.join(memory.get('known_trends', [])[-30:]) or 'none yet'}

Pick the 3 most useful signals for a small Ohio creator who makes TikToks, YouTube Shorts, kids videos and sports videos.
Reply as {{"trends": [{{"name": "short name", "what_changed": "one sentence, only facts from the headline", "why_it_matters": "one sentence", "headline_id": number}}]}}"""
    out = brain.ask(prompt, HOUSE_RULES, practice_answer={"trends": [
        {"name": "Practice trend", "what_changed": "Placeholder: real runs read this week's news.", "why_it_matters": "Shows where the Scout's findings appear.", "headline_id": 1},
    ]})
    trends = out.get("trends", [])
    for t in trends:
        hid = t.get("headline_id")
        if isinstance(hid, int) and 0 < hid <= len(items):
            t["source"] = items[hid - 1]["link"]
    log = [f"Scout spotted: {t['name']}" for t in trends]
    return {"trends": trends}, log


# ------------------------------------------------------------------- Idea Lab
def idea_lab(brain, cfg, memory, trends):
    d = cfg["districts"]["idea_lab"]
    prompt = f"""You are {d['agent']}, head of the Idea Lab. Come up with bright, realistic ways to make money.
The creator: based in Ohio; channels for Ohio sports, national sports and kids videos; starting with $0.
{d['rules']}
New trends from the Scout: {trends}
Current top ideas (improve or replace them): {memory.get('ideas', [])[:5]}

Give the 5 best ideas right now, ranked. Reply as
{{"ideas": [{{"name": "short name", "how": "2 sentences on exactly how", "first_step": "one thing the creator can do today", "money_in": "when money could first arrive, e.g. '2 weeks'", "effort": "low|medium|high", "score": 1-100}}]}}"""
    out = brain.ask(prompt, HOUSE_RULES, practice_answer={"ideas": [
        {"name": "Sponsored spots from Ohio sports bars", "how": "Offer local bars a 20-second mention in game-day videos. Charge a small flat fee per video.", "first_step": "Make a list of 10 sports bars near you and DM two of them.", "money_in": "1 to 2 weeks", "effort": "low", "score": 88},
        {"name": "TikTok Creator Rewards", "how": "Post sports breakdowns over one minute. Qualify by reaching the follower and view thresholds.", "first_step": "Post today's Ohio sports video and pin it.", "money_in": "1 to 3 months", "effort": "medium", "score": 74},
        {"name": "Pip and Pickle coloring pages", "how": "Turn the kids characters into printable coloring pages. Sell them as a $3 download on Gumroad.", "first_step": "Draw or sketch Pip and Pickle once.", "money_in": "2 to 4 weeks", "effort": "medium", "score": 66},
        {"name": "YouTube Partner Program", "how": "Grow the kids and sports Shorts channels to the Shorts threshold. Ads pay per view after that.", "first_step": "Set up both channels with clear names and banners.", "money_in": "3 to 6 months", "effort": "high", "score": 58},
        {"name": "Game-day hype edits for high schools", "how": "Offer Ohio high school teams short hype videos. Families and boosters pay small fees.", "first_step": "Message one local athletic boosters club.", "money_in": "2 weeks", "effort": "medium", "score": 55},
    ]})
    ideas = sorted(out.get("ideas", []), key=lambda i: -int(i.get("score", 0) or 0))
    log = [f"Idea Lab's new #1: {ideas[0]['name']}"] if ideas else []
    return {"ideas": ideas}, log


# --------------------------------------------------------------------- Sports
def ohio_sports(brain, cfg, memory):
    d = cfg["districts"]["ohio_sports"]
    items = news.headlines([news.google_news(t, days=2) for t in d["teams"]], per_feed=2)
    n = d["videos_per_run"]
    prompt = f"""You are {d['agent']}, the Ohio sports reporter. You make short vertical videos for Ohio fans.
Today's Ohio sports headlines:
{news.as_text(items)}

Already covered recently (skip these stories): {memory.get('covered', [])[-20:]}

Make {n} videos on the {n} stories Ohio fans will care about most. Give a fun, confident fan take, but every FACT must come from the headline.
Reply as {{"videos": [ {VIDEO_SHAPE} ]}}"""
    out = brain.ask(prompt, HOUSE_RULES, practice_answer={"videos": [
        {"title": "PRACTICE: Ohio sports video", "top_title": "PRACTICE", "stat_big": "SAMPLE", "stat_small": "not real news", "narration": "This is a practice video, not real news. When your town runs for real, this spot holds today's biggest Ohio sports story, written only from real headlines, with a fan take and a question for the comments. Watch it and check the sources before you post.", "caption": "Practice video: not for posting.", "hashtags": ["practice"], "headline_ids": [1]},
    ]})
    vids = [_video(v, items, "ohio_sports") for v in out.get("videos", [])[:n]]
    return {"videos": vids}, [f"Scarlet wrote: {v['title']}" for v in vids]


def national_sports(brain, cfg, memory):
    d = cfg["districts"]["national_sports"]
    items = news.headlines(d["feeds"], per_feed=8)
    n = d["videos_per_run"]
    prompt = f"""You are {d['agent']}, the national sports reporter, with an Ohio point of view when it fits.
Today's national sports headlines:
{news.as_text(items)}

Already covered (skip): {memory.get('covered', [])[-20:]}

Make {n} video(s) on the biggest story. Every FACT must come from the headline.
Reply as {{"videos": [ {VIDEO_SHAPE} ]}}"""
    out = brain.ask(prompt, HOUSE_RULES, practice_answer={"videos": [
        {"title": "PRACTICE: National sports video", "top_title": "PRACTICE", "stat_big": "SAMPLE", "stat_small": "not real news", "narration": "This is a practice video, not real news. On a real run, the National Sports Desk picks the biggest story of the day from real headlines and gives it an Ohio angle when it fits.", "caption": "Practice video: not for posting.", "hashtags": ["practice"], "headline_ids": [1]},
    ]})
    vids = [_video(v, items, "national_sports") for v in out.get("videos", [])[:n]]
    return {"videos": vids}, [f"Dash wrote: {v['title']}" for v in vids]


# ----------------------------------------------------------------- Kids Studio
EPISODE_SHAPE = """{
  "title": "Pip and Pickle: <episode name>, under 70 characters",
  "topic": "the one-word topic, like 'cats'",
  "fact_check": "the main fact, stated plainly, and why it is true",
  "caption": "1 sentence description for parents",
  "hashtags": ["5 to 8 hashtags without the # sign"],
  "scenes": [
    {"speaker": "Pip or Pickle or Narrator",
     "line": "what they say: 1 or 2 short sentences, under 25 words",
     "footage": "2 to 5 words to search a stock video site for REAL footage of exactly what is being talked about, e.g. 'kitten sleeping close up', 'humpback whale jumping', 'rain on leaves'"}
  ]
}"""

KIDS_RULES = """Kids video rules:
- Ages 4 to 8. Warm, silly, curious. Never scary, sad, gross-out or violent. No product pushing.
- Never ask kids to like, comment, subscribe or go online. End with a question kids can answer OUT LOUD at home.
- Every fact must be true and simple. If you're not sure a fact is true, pick a different one.
- Footage searches must describe calm, real, kid-safe things: animals, nature, space, weather, food, machines, kids' everyday things. No people's faces in close-up, no brands, no predators hunting.
- Pip is a curious little robot who loves facts. Pickle is a goofy green frog who guesses wrong in funny ways. Use the Narrator rarely."""


def kids_studio(brain, cfg, memory):
    d = cfg["districts"]["kids_studio"]
    n = d["videos_per_run"]
    episodes = memory.get("kids_episodes", [])
    prompt = f"""You are {d['agent']}, head of the Kids Studio. You make the ORIGINAL kids series "{d['series_name']}".
Series: {d['series_pitch']}
Topics already made (never repeat): {episodes[-60:]}
{KIDS_RULES}

Write {n} new SHORT episode(s), 35 to 55 seconds each (8 to 11 scenes), for YouTube Shorts and TikTok.
Start with a hook in the first scene: something surprising kids can SEE.
Reply as {{"episodes": [ {EPISODE_SHAPE} ]}}"""
    out = brain.ask(prompt, HOUSE_RULES, practice_answer={"episodes": [PRACTICE_EPISODE]})
    eps = [dict(e, district="kids_studio") for e in out.get("episodes", [])[:n] if e.get("scenes")]
    log = [f"Pip made an episode: {e['title']}" for e in eps]

    long_ep = None
    if dt.date.today().strftime("%A") == d.get("long_video_day", "Sunday") or __import__("os").environ.get("TOWN_FORCE_LONG") == "1":
        o = brain.ask(f"""You are {d['agent']}. Write this week's LONG YouTube episode of "{d['series_name']}", about 4 minutes (35 to 45 scenes).
Series: {d['series_pitch']}
Topics already made (never repeat): {episodes[-60:]}
{KIDS_RULES}
Shape: a fun mini-adventure exploring ONE topic, with 3 or 4 amazing true facts, a silly running joke from Pickle, a short sing-along
chorus they repeat twice (write it as lines), and a calm goodbye.
Reply as {EPISODE_SHAPE}""", HOUSE_RULES, practice_answer=PRACTICE_EPISODE)
        if o and o.get("scenes"):
            long_ep = dict(o, district="kids_studio", long=True)
            log.append(f"Pip made this week's long episode: {long_ep['title']}")
    return {"episodes": eps, "long_episode": long_ep}, log


PRACTICE_EPISODE = {
    "title": "Pip and Pickle: Why do cats purr?", "topic": "cats",
    "fact_check": "Cats purr by quickly twitching muscles in their voice box, roughly 25 to 150 times a second; they often purr when relaxed.",
    "caption": "Pip and Pickle find out how cats make their cozy purring sound.",
    "hashtags": ["kidslearning", "funfacts", "cats", "kidsvideos", "pipandpickle"],
    "scenes": [
        {"speaker": "Pip", "line": "Pickle! Listen to this kitty. Do you hear that rumbly sound?", "footage": "cat purring close up"},
        {"speaker": "Pickle", "line": "Ribbit! Is the cat... a tiny motorcycle?", "footage": "kitten looking at camera"},
        {"speaker": "Pip", "line": "No, silly! That sound is called a purr.", "footage": "cat sleeping on blanket"},
        {"speaker": "Pip", "line": "Tiny muscles in a cat's throat wiggle super fast, like a buzzing bee!", "footage": "bee on flower slow motion"},
        {"speaker": "Pickle", "line": "Faster than I can hop?", "footage": "green frog jumping"},
        {"speaker": "Pip", "line": "Way faster! Many, many times every second.", "footage": "cat close up face"},
        {"speaker": "Pip", "line": "Cats often purr when they feel cozy and safe.", "footage": "cat cuddling blanket"},
        {"speaker": "Pickle", "line": "I feel cozy too! Purrrr... ribbit!", "footage": "frog on lily pad"},
        {"speaker": "Pip", "line": "Friends, what sound does YOUR favorite animal make? Say it out loud!", "footage": "puppy and kitten together"},
    ],
}


# --------------------------------------------------------------------- Mayor
def mayor(brain, cfg, report):
    prompt = f"""You are the Mayor of AI Town. Here is what every district did this run:
{report}
Write the creator a short, upbeat, honest briefing. Reply as
{{"headline": "one line", "do_today": ["up to 3 specific things the creator should do today, like which video to post first"], "note": "one sentence on what the town will try next"}}"""
    out = brain.ask(prompt, HOUSE_RULES, practice_answer={
        "headline": "Practice run finished: every district works.",
        "do_today": ["Add your Gemini key on GitHub so the town can make real videos.", "Add your free Pexels key so kids episodes get real footage.", "Press Run workflow to wake the town up."],
        "note": "On a real run, this briefing tells you which videos to post first.",
    })
    return out, [f"Mayor: {out.get('headline', '')}"]
