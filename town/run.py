"""Runs the whole town once. GitHub runs this twice a day.

    python -m town.run                    # real run (needs GEMINI_API_KEY)
    TOWN_PRACTICE=1 python -m town.run    # practice run, no keys needed
"""
import datetime as dt
import json
import os
import re
import socket
import sys
import traceback
from pathlib import Path

from . import bank as money_book
from . import coach, districts, video
from .llm import Brain, OutOfRequests, run_allowance

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "docs" / "state.json"
RESULTS = ROOT / "docs" / "results.csv"
OUT = ROOT / "out"
OUTPUTS = ROOT / "outputs"
EASTERN = dt.timezone(dt.timedelta(hours=-5))

UPLOAD_CHECKLIST = """## Before you post (checklist)
- Watch the whole video once.
- Check the facts against the sources below.
- AI disclosure: the voice and script are AI-made. On YouTube, tick "Altered or synthetic content" if anything looks or sounds like a real person or real event; on TikTok, turn on the "AI-generated content" label.
- Post everywhere: the same video goes on TikTok, YouTube Shorts, Instagram Reels and Facebook Reels (Facebook pays for Reels too). Captions for each are in the FILM-THIS file and on your Today tab.
"""
KIDS_CHECKLIST = """## Before you post (checklist)
- Watch the whole episode once and read the fact check below.
- YouTube: set the audience to "Yes, it's made for kids".
- AI disclosure: the voices and script are AI-made. Turn on TikTok's "AI-generated content" label; on YouTube, tick "Altered or synthetic content" if anything looks realistic.
- If the episode uses stock footage, keep the footage credit line (above) in the description.
"""


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50] or "video"


def load(path, default):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return default


def main():
    socket.setdefaulttimeout(40)          # no news feed can hang the town
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:
        pass

    cfg = load(ROOT / "town" / "config.json", None)
    if not cfg:
        sys.exit("town/config.json is missing or has a typo.")
    practice = os.environ.get("TOWN_PRACTICE") == "1"
    state = load(STATE, {})
    memory = state.setdefault("memory", {})
    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(EASTERN).date().isoformat()
    afternoon = now.astimezone(EASTERN).hour >= 12 or os.environ.get("TOWN_RUN") == "afternoon"
    if os.environ.get("TOWN_RUN") == "morning":
        afternoon = False
    run_name = "afternoon" if afternoon else "morning"

    # ------------------------------------------------------------ AI budget
    b = cfg["brain"]
    budget_state = state.get("budget", {})
    allowance, used_before = run_allowance(budget_state, today, afternoon, b["daily_ai_requests"],
                                           b["morning_share"], b["max_requests_per_run"])
    lite_budget = {"date": budget_state.get("date"), "used": budget_state.get("used_lite", 0)}
    lite_allowance, lite_used_before = run_allowance(lite_budget, today, afternoon, b.get("lite_daily_ai_requests", 0),
                                                     b["morning_share"], b.get("lite_max_requests_per_run", 0))
    top = b.get("top_models", [])
    if (state.get("memory", {}).get("top_model_off_until") or "") > today:
        top = []   # Google said no to the top model recently; don't waste requests asking every run
    brain = Brain(os.environ.get("GEMINI_API_KEY", "").strip(), b["models"], b["seconds_between_calls"], allowance, practice,
                  lite_models=b.get("lite_models", []), lite_allowance=lite_allowance, lite_labels=b.get("lite_jobs", []),
                  top_models=top, top_labels=b.get("top_jobs", []))
    # skills: one small file per district, editable on GitHub without touching code
    for f in sorted((ROOT / "town" / "skills").glob("*.md")):
        text = f.read_text(encoding="utf-8").strip()
        first = text.splitlines()[0].lstrip("# ").strip() if text else ""
        if f.name == "_voice.md":
            brain.voice = text
        else:
            for lab in first.split("|"):
                if lab.strip():
                    brain.skills[lab.strip()] = text
    brain.voice_labels = tuple(b.get("voice_jobs", []))
    mayor_reserve = min(2 if top else 1, max(0, brain.allowance - 1))   # the Mayor always gets the last word (2 if trying the top model)
    brain.allowance -= mayor_reserve
    print(f"{run_name.title()} run. AI budget today: {b['daily_ai_requests']}, used before this run: {used_before}, this run may use: {allowance}.")
    LABEL_OF = {"Merch Studio": "Shirt Studio", "Kids Studio": "Kids", "Town Hall": "Mayor"}
    brain.notes = {LABEL_OF.get(k, k): v for k, v in (state.get("memory", {}).get("mayor_notes") or {}).items() if isinstance(v, dict)}

    # ------------------------------------------------------------ the Coach (his weekly check-in feeds real numbers in)
    early_log = []
    if not practice:
        try:
            from . import checkin
            ci_lines, _ = checkin.collect(memory, RESULTS, today)
            early_log.extend(ci_lines)
        except Exception as e:
            early_log.append(f"Coach Sauce couldn't read the check-in: {type(e).__name__} {str(e)[:80]}")
    results = coach.load_results(RESULTS)
    analysis = coach.analyse(results, state.get("videos", []) + state.get("archive", []))
    cfg["_lessons"] = coach.lessons_text(analysis)
    cfg["_run"] = run_name

    # ------------------------------------------------------------ Ohio games + Dev's Picks (no AI needed)
    from . import games_espn, picks as picks_book
    try:
        games = games_espn.ohio_games()
    except Exception as e:
        games = []
        print(f"ESPN scoreboard not reachable this run: {e}", flush=True)
    graded_lines = []
    for p in picks_book.grade(state, games):
        graded_lines.append(f"Dev's Pick graded: {'called it' if p['result'] == 'W' else 'missed'}, picked {p['pick_team']} ({p['final']})")
    cfg["_games"] = games
    cfg["_record"] = picks_book.record_text(state) if state.get("picks") else ""

    # ------------------------------------------------------------ Hook Lab (no AI needed)
    hl = state.get("hooks", {})
    if hl.get("date") != today and not practice and cfg.get("hook_lab"):
        try:
            from . import hooks as hook_lab
            cache = memory.setdefault("channel_ids", {})
            outs, checked = hook_lab.find_outliers(cfg["hook_lab"]["channels"], cache, cfg["hook_lab"].get("min_ratio", 2.0))
            hl = {"date": today, "outliers": outs, "channels_checked": len(checked)}
            print(f"Hook Lab: {len(outs)} outlier videos from {len(checked)} channels.", flush=True)
        except Exception as e:
            print(f"Hook Lab couldn't check YouTube this run: {e}", flush=True)
    if hl.get("outliers"):
        state["hooks"] = hl
        from . import hooks as hook_lab
        cfg["_hooks"] = hook_lab.as_text(hl["outliers"][:8])
        cfg["_hook_list"] = hl["outliers"][:8]
    recent_formats = memory.get("recent_formats", [])

    repo = os.environ.get("GITHUB_REPOSITORY", "")
    tag = os.environ.get("TOWN_TAG", "local")
    run_dir = OUTPUTS / today
    run_dir.mkdir(parents=True, exist_ok=True)
    (OUT / "videos").mkdir(parents=True, exist_ok=True)

    log, status = list(graded_lines) + early_log, {}
    trends, ideas, problems, pitches, videos, episodes = [], [], [], [], [], []
    idea_board = None
    bank_advice = money = None
    game_plan = None
    quiz = studio = None
    shirts, merch_ideas = [], []

    def step(key, fn, *args):
        name = cfg["districts"][key]["name"]
        try:
            result, lines = fn(brain, cfg, *args)
            log.extend(lines)
            status[key] = "worked"
            return result
        except OutOfRequests as e:
            log.append(f"{name} is resting: {e}. Back next run.")
            status[key] = "resting"
        except Exception as e:
            traceback.print_exc()
            log.append(f"{name} hit a problem: {str(e)[:120]}")
            status[key] = "problem"
        return {}

    order = list(cfg["schedule"]["afternoon" if afternoon else "morning"])
    EARNS = {"Merch": "shirt_studio", "Nia / affiliate": "problem_hunter", "Business deals": "ad_studio", "Mr. Do-It-All": "doitall", "Games": "game_studio"}
    first = [EARNS[r] for r in memory.get("money_rank", []) if EARNS.get(r) in order]   # independent units only: safe to move up
    if first:
        order = first + [k for k in order if k not in first]
        log.append("Follow the money: " + ", ".join(cfg["districts"][k]["name"] for k in first) + " ran first (they're earning).")
    for key in order:
        if key == "mayor":
            continue
        if key == "ohio_sports":
            fm = coach.pick_formats(cfg["districts"]["ohio_sports"]["videos_per_run"], analysis, recent_formats)
            new = step(key, districts.ohio_sports, memory, fm).get("videos", [])
            videos += new
            memory.setdefault("covered_links", []).extend(src for v in new for src in v.get("sources", []))  # national desk won't reuse them
        elif key == "national_sports":
            fm = coach.pick_formats(cfg["districts"]["national_sports"]["videos_per_run"], analysis,
                                    recent_formats + [v["format"] for v in videos])
            videos += step(key, districts.national_sports, memory, fm).get("videos", [])
        elif key == "kids_studio":
            k = step(key, districts.kids_studio, memory)
            episodes += k.get("episodes", [])
            if k.get("long_episode"):
                episodes.append(k["long_episode"])
        elif key == "ad_studio":
            pitches = step(key, districts.ad_studio, memory).get("pitches", [])
            videos += [p["ad"] for p in pitches]
        elif key == "trend_scout":
            trends = step(key, districts.trend_scout, memory).get("trends", [])
        elif key == "idea_lab":
            lab = step(key, districts.idea_lab, memory, trends)
            ideas, idea_board = lab.get("ideas", []), lab.get("board")
        elif key == "game_studio":
            studio = step(key, districts.game_studio, memory).get("studio")
        elif key == "problem_hunter":
            problems = step(key, districts.problem_hunter, memory).get("problems", [])
        elif key == "manager":
            todays = [{"title": v["title"], "format": v.get("format", ""), "district": v["district"]} for v in videos] + \
                     [{"title": e["title"], "district": "kids_studio"} for e in episodes]
            game_plan = step(key, districts.manager, memory, todays, len(results), cfg.get("_games", [])) or None
        elif key == "family_channel":
            fam = step(key, districts.family_channel, memory)
            if fam.get("plan"):
                state["family_plan"] = fam["plan"]
        elif key == "dropship_lab":
            dl = step(key, districts.dropship_lab, memory)
            if dl.get("board") is not None:
                state["dropship"] = {"new": dl.get("products", []), "board": dl.get("board", []), "date": today,
                                     "in_store": cfg["districts"]["dropship_lab"].get("in_store", [])}
        elif key == "doitall":
            desk = step(key, districts.doitall, memory).get("desk")
            if desk:
                state["doitall_desk"] = desk
        elif key == "game_day":
            gd = step(key, districts.game_day, memory, cfg.get("_games", []), cfg.get("_record", ""))
            if gd.get("kits"):
                state["live_kits"] = gd["kits"]
            have = {p.get("game_id") for p in state.setdefault("picks", [])}
            state["picks"] = (state["picks"] + [p for p in gd.get("picks", []) if p["game_id"] not in have])[-200:]
        elif key == "shirt_studio":
            own = [v["title"] for v in videos] + [f.get("title", "") for f in state.get("film_today", [])]
            merch = step(key, districts.shirt_studio, memory, own) or {}
            merch_ideas = merch.get("ideas", [])
            shirts = merch.get("drop", []) + [dict(r, rush=True) for r in merch.get("rush", [])]
            shirt_dir = ROOT / "outputs" / "shirts"   # outputs/ is saved to GitHub after every run
            for sh in shirts:
                try:
                    from . import shirts as shirt_files
                    sh["files"] = shirt_files.make_merch(sh, shirt_dir, f"{today}-{slug(sh['design_text'])[:40]}")
                    sh["slogan"], sh["made"] = sh["design_text"], today
                except Exception as e:
                    log.append(f"Merch Studio couldn't make the files for one design: {str(e)[:80]}")
            # keep the last 30 days of print files so the website stays small
            cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=30)).isoformat()
            for f in shirt_dir.glob("*.*") if shirt_dir.exists() else []:
                if f.name[:10] < cutoff:
                    f.unlink()
        elif key == "bank":
            report_so_far = {"status": status, "videos": len(videos), "episodes": len(episodes), "practice": practice}
            bank_token, bank_key = os.environ.get("BANK_TOKEN", ""), os.environ.get("BANK_KEY", "")
            if bank_token and bank_key and not practice:
                try:
                    money = money_book.summarize(money_book.read_entries(bank_token, cfg["districts"]["bank"].get("bank_repo", "")), cfg)
                except Exception as e:
                    log.append(f"The Bank couldn't read your private money log: {str(e)[:80]}")
            try:
                bank_advice, lines = districts.bank(brain, cfg, report_so_far, log, money, memory)
                log.extend(lines)
                status["bank"] = "worked"
            except OutOfRequests as e:
                log.append(f"Bank is resting: {e}.")
                status["bank"] = "resting"
            except Exception as e:
                log.append(f"The Bank couldn't give advice this run: {str(e)[:80]}")
                status["bank"] = "problem"

    # ------------------------------------------------------------ the Mayor's inspector checks everybody's work first
    from . import inspector
    findings = inspector.inspect(videos, episodes, problems, pitches, merch_ideas + shirts, state.get("family_plan"), state.get("live_kits"),
                                 past_titles=memory.get("covered_titles", [])[-60:])
    bad = inspector.pulled(findings)
    if bad:
        bad_items = {i for _, i in bad}
        videos = [v for v in videos if str(v.get("title"))[:80] not in bad_items]
        episodes = [e for e in episodes if str(e.get("title"))[:80] not in bad_items]
        problems = [p for p in problems if str(p.get("problem") or p.get("bad"))[:80] not in bad_items]
        merch_ideas = [m for m in merch_ideas if str(m.get("design_text"))[:80] not in bad_items]
        shirts = [m for m in shirts if str(m.get("design_text"))[:80] not in bad_items]
        log.append(f"Mayor's inspector pulled {len(bad)} item(s) that broke your rules: " + "; ".join(f"{f['district']}: {f['problem']}" for f in findings if f["severity"] == "hard")[:300])
    state["inspections"] = {"date": today, "run": run_name, "findings": findings[:30]}

    # ------------------------------------------------------------ render
    made = []
    voices = cfg["voice"]
    for v in videos:
        is_ad = v["district"] == "ad_studio"
        fname = f"{today}-{run_name}-{'sample-ad-' if is_ad else ''}{slug(v['title'])}.mp4"
        try:
            print("Rendering", fname, flush=True)
            secs, site = video.render(v, OUT / "videos" / fname, voices.get("sports", voices["default"]))
        except Exception as e:
            traceback.print_exc()
            log.append(f"Couldn't render '{v['title']}': {str(e)[:100]}")
            continue
        url = f"https://github.com/{repo}/releases/download/{tag}/{fname}" if repo else fname
        tags = " ".join("#" + h.strip("#") for h in v.get("hashtags", []))
        pitch = next((x for x in pitches if x["ad"] is v), {}) if is_ad else {}
        where = "DON'T post publicly: send it privately to the business as a sample" if is_ad else "TikTok, YouTube Shorts, Instagram Reels"
        body = (f"# {v['title']}\n\nVideo: {url}\nLength: {secs}s\nShow format: {v.get('format', '').replace('_', ' ')}\nPost to: {where}\n\n"
                + (f"## Message to send them\n{pitch.get('message', '')}\n\nWhy them: {pitch.get('why', '')}\n\n" if is_ad
                   else f"## Caption\n{v.get('caption', '')}\n\n{tags}\n\n")
                + f"## Voiceover\n{v['narration']}\n\n"
                + ("" if is_ad else UPLOAD_CHECKLIST + "\n")
                + "## Sources (check before posting)\n" + "".join(f"- {s}\n" for s in v.get("sources", []))
                + (f"\nBackground video from {site}.\n" if site else ""))
        (run_dir / f"{run_name}-{slug(v['title'])}.md").write_text(body)
        made.append({"title": v["title"], "district": v["district"], "format": v.get("format", ""), "team": v.get("team", ""),
                     "url": url, "seconds": secs, "caption": v.get("caption", ""), "hashtags": v.get("hashtags", []),
                     "sources": v.get("sources", []), "source_names": v.get("source_names", []), "date": today, "run": run_name,
                     "business": v.get("business", ""), "pitch": pitch.get("message", "")})

    for ep in episodes:
        long = bool(ep.get("long"))
        fname = f"{today}-{run_name}-{slug(ep['title'])}{'-full-episode' if long else '-short'}.mp4"
        try:
            print("Rendering", fname, flush=True)
            try:
                from . import kids_show   # the cartoon show (needs the cairo drawing library)
                secs, sites = kids_show.render_show(ep, OUT / "videos" / fname, cfg["kids_voices"], landscape=long)
            except (ImportError, OSError) as e:
                print(f"  Cartoon library missing ({e}); using the simple kids style.", flush=True)
                secs, sites = video.render_episode(ep, OUT / "videos" / fname, cfg["kids_voices"], landscape=long)
        except Exception as e:
            traceback.print_exc()
            log.append(f"Couldn't render '{ep['title']}': {str(e)[:100]}")
            continue
        url = f"https://github.com/{repo}/releases/download/{tag}/{fname}" if repo else fname
        tags = " ".join("#" + h.strip("#") for h in ep.get("hashtags", []))
        script = "\n".join(f"**{sc['speaker']}:** {sc['line']}  _(footage: {sc['footage']})_" for sc in ep["scenes"])
        where = "YouTube (full episode)" if long else "YouTube Shorts and TikTok"
        credit = ("Video footage from " + " and ".join(sites) + ".") if sites else "No stock footage used (add a Pexels or Pixabay key for real footage)."
        (run_dir / f"{run_name}-{slug(ep['title'])}{'-full-episode' if long else ''}.md").write_text(
            f"# {ep['title']}\n\nVideo: {url}\nLength: {secs}s\nPost to: {where}\n\n## Description\n{ep.get('caption', '')}\n\n{tags}\n\n{credit}\n\n"
            f"{KIDS_CHECKLIST}\n## Fact check (read before posting)\n{ep.get('fact_check', '')}\n\n## Script\n{script}\n")
        made.append({"title": ep["title"] + (" (full episode)" if long else ""), "district": "kids_studio", "format": "kids_long" if long else "kids_short",
                     "url": url, "seconds": secs, "caption": ep.get("caption", ""), "hashtags": ep.get("hashtags", []),
                     "sources": [], "fact_check": ep.get("fact_check", ""), "date": today, "run": run_name, "footage": sites})

    # Sunday morning: this week's Nana and Berry shorts stitched into one long video for YouTube (kids leave these on)
    is_sunday = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).strftime("%A") == cfg["districts"]["kids_studio"].get("long_video_day", "Sunday")
    if (is_sunday and run_name == "morning" and repo and not practice) or os.environ.get("TOWN_FORCE_COMPILATION") == "1":
        try:
            from . import compilation
            fname = f"{today}-nana-and-berry-weekly-compilation.mp4"
            res = compilation.build(repo, OUT / "videos" / fname, days=7)
            if res:
                secs, n = res
                url = f"https://github.com/{repo}/releases/download/{tag}/{fname}"
                (run_dir / f"{run_name}-nana-and-berry-compilation.md").write_text(
                    f"# Nana and Berry: {n} episodes in one!\n\nVideo: {url}\nLength: {secs / 60:.1f} minutes\nPost to: YouTube (a regular video, not a Short)\n\n"
                    f"## Description\nA week of Nana and Berry adventures in one video: {n} fun facts with a silly strawberry and a clever banana.\n\n{KIDS_CHECKLIST}")
                made.append({"title": f"Nana and Berry: {n} episodes in one (weekly compilation)", "district": "kids_studio", "format": "kids_compilation",
                             "url": url, "seconds": secs, "caption": "", "hashtags": [], "sources": [], "date": today, "run": run_name})
                log.append(f"Nana stitched {n} episodes into this week's {secs / 60:.0f}-minute compilation.")
        except Exception as e:
            log.append(f"Couldn't build the weekly compilation: {str(e)[:100]}")

    if problems:
        text = "# Don't Buy That, Buy This (scripts for Nia, the AI host)\n\n"
        for p in problems:
            text += (f"## Don't buy: {p.get('bad', '')}  |  Buy: {p.get('better', '')}\n"
                     f"Why people hate it: {p.get('why_bad', '')}\nWhy the better pick: {p.get('why_better', '')}\n\n"
                     f"**Hook:** {p.get('hook', '')}\n\n**Script for {p.get('host', 'Nia')} (45-60 seconds):**\n{p.get('script', '')}\n\n"
                     f"**On screen:** " + " / ".join(p.get("on_screen", [])) + f"\n\n**Caption:** {p.get('caption', '')}\n\n"
                     + "".join(f"- Find it on {k}: {u}\n" for k, u in (p.get("shop_links") or {}).items())
                     + "\nComplaints:\n" + "".join(f"- {u}\n" for u in p.get("sources", []))
                     + "Recommendations:\n" + "".join(f"- {u}\n" for u in p.get("better_sources", []))
                     + ("\n**Bonus guide idea:** " + p["guide"]["title"] + "\n" if (p.get("guide") or {}).get("title") else "") + "\n")
        text += ("These go on Nia's own channel, not on Dev's TikTok. Before posting: label the video as AI-generated on TikTok and YouTube, keep #ad in the caption when you use affiliate links, "
                 "and never say Nia personally used a product.\n")
        (run_dir / f"{run_name}-problems.md").write_text(text)

    report = {"run": run_name, "videos": [m["title"] for m in made], "status": status,
              "pitches": [p["business"] for p in pitches], "problems": [p.get("problem") for p in problems],
              "trends": [t.get("name") for t in trends], "top_ideas": [i.get("name") for i in ideas[:3]],
              "bank": ((bank_advice or {}).get("best_buy") or {}).get("item"), "manager": (game_plan or {}).get("tough_love"), "quiz": bool(quiz), "studio": bool(studio), "ai_budget_left_this_run": brain.left()}
    # every district's best 3, handed to the Mayor (no extra AI needed for this part)
    def top(items, key, n=3, score=None):
        items = [i for i in items if isinstance(i, dict)]
        if score:
            items = sorted(items, key=lambda i: i.get(score) or 0, reverse=True)
        return [str(i.get(key)) for i in items[:n] if i.get(key)]
    D = cfg["districts"]
    money_book_rank = [x["label"] for x in (money or {}).get("streams", []) if x["month"] > 0] if money else []
    if money:
        memory["money_rank"] = money_book_rank
    to_mayor = {
        D["ohio_sports"]["name"]: [m["title"] for m in made if m["district"] == "ohio_sports"][:3],
        D["national_sports"]["name"]: [m["title"] for m in made if m["district"] == "national_sports"][:3],
        D["kids_studio"]["name"]: [m["title"] for m in made if m["district"] == "kids_studio"][:3],
        D["ad_studio"]["name"]: [f"{p.get('business', '')}: {p.get('offer', '')}".strip(": ") for p in pitches[:3]],
        D["trend_scout"]["name"]: top(trends, "name"),
        D["idea_lab"]["name"]: top(ideas, "name", score="score"),
        D["problem_hunter"]["name"]: top(problems, "problem", score="score"),
        D["manager"]["name"]: [x for x in [(game_plan or {}).get("tough_love")] + [f"Post: {p.get('what')} ({p.get('when')})" for p in (game_plan or {}).get("post_today", [])]
                               + [f"LIVE: {(game_plan or {}).get('live')}" if (game_plan or {}).get("live") else ""] if isinstance(x, str) and x][:3],
        "Dropship Lab": [f"Sell {x['name']} at ${x['price']:.2f}: about ${x['profit']:.0f} profit each, {x['who']}" for x in (state.get("dropship") or {}).get("new", [])[:3]] if status.get("dropship_lab") == "worked" else [],
        "Mr. Do-It-All": ([f"Weather: {state['doitall_desk']['alerts'][0]}: post a snow/storm offer tonight"] if (state.get("doitall_desk") or {}).get("alerts") else []) +
                         [f"Push {p['job']} this week ({p['why']})" for p in (state.get("doitall_desk") or {}).get("push", [])[:2]] if status.get("doitall") == "worked" else [],
        D["bank"]["name"]: ([f"Best next buy: {bank_advice['best_buy']['item']} ({bank_advice['best_buy'].get('unit', '')}), worth it {bank_advice['best_buy'].get('buy_when', '')}"]
                            if (bank_advice or {}).get("best_buy") else []) +
                           ([f"Money is coming from (most first): {', '.join(money_book_rank)}"] if money_book_rank else []),
        D["game_studio"]["name"]: ([f"New {studio['new_game']['kind']} game planned: {studio['new_game']['name']}"] if (studio or {}).get("new_game") else []) + [f"Upgrade {u['game']}: {u['change']}" for u in (studio or {}).get("upgrades", [])][:3 - bool((studio or {}).get("new_game"))],
        D.get("shirt_studio", {}).get("name", "Merch Studio"): [f"{'Drop' if not x.get('rush') else 'Rush'}: \"{x['design_text']}\" {x['item']}" for x in shirts[:3]] or
            [f"Merch idea: \"{x['design_text']}\" {x['item']} ({x['line']})" for x in sorted(merch_ideas, key=lambda m: -m['score'])[:3]],
    }
    to_mayor = {k: v for k, v in to_mayor.items() if v}

    def work_digest():
        """What each unit actually made this run, so the Mayor can check the work itself (not just the pitch)."""
        w = {}
        for v in videos:
            if v.get("district") in ("ohio_sports", "national_sports"):
                w.setdefault(D[v["district"]]["name"], []).append(f"{v['title']} | starts: {str(v.get('film_script') or v.get('script') or '')[:160]}")
        for e in episodes:
            w.setdefault(D["kids_studio"]["name"], []).append(f"{e.get('title')} | {str(e.get('script') or '')[:120]}")
        for p in problems:
            w.setdefault(D["problem_hunter"]["name"], []).append(f"don't buy {p.get('bad')} -> buy {p.get('better')} | hook: {p.get('hook')}")
        for p in pitches:
            w.setdefault(D["ad_studio"]["name"], []).append(f"{p.get('business')} ({p.get('type')}): {p.get('product')} | message: {str(p.get('message'))[:140]}")
        for m in merch_ideas[:4]:
            w.setdefault(D["shirt_studio"]["name"], []).append(f"\"{m['design_text']}\" {m['item']} ({m['line']}, proof: {len(m.get('proof', []))} posts)")
        for t in trends[:3]:
            w.setdefault(D["trend_scout"]["name"], []).append(f"{t.get('name')}: {t.get('angle')}")
        for i in ideas[:3]:
            w.setdefault(D["idea_lab"]["name"], []).append(f"{i.get('name')}: {str(i.get('steps') or '')[:120]}")
        return "\n".join(f"{k}:\n" + "\n".join(f"  - {x}" for x in v[:3]) for k, v in w.items())[:3500]
    state["pitches_to_mayor"] = to_mayor
    try:
        brain.allowance += mayor_reserve
        mayor_reserve = 0
        briefing, lines = districts.mayor(brain, cfg, report, to_mayor, work_digest(), findings, memory)
        log.extend(lines)
    except Exception as e:
        first = [(k, v[0]) for k, v in to_mayor.items()][:3]
        briefing = {"headline": f"{len(made)} new videos this {run_name}.", "do_today": [],
                    "picks": [{"district": k, "pitch": p, "why": "Top find from this district (picked without AI to save budget)."} for k, p in first], "next_level": "",
                    "note": "The Mayor rested to save AI budget; this briefing was written without AI."}
        log.append(f"Mayor: {briefing['headline']} (written without AI: {type(e).__name__} {str(e)[:80]})")

    # the Mayor's orders go to Dev's phone (GitHub app); yesterday's checked boxes teach the Mayor what Dev actually does
    if not practice:
        try:
            from . import orders
            log.append(orders.post(briefing, run_name, today, memory, cfg["districts"]["mayor"].get("dev_minutes_per_day", 120)))
        except Exception as e:
            log.append(f"Mayor's orders couldn't reach the GitHub app: {str(e)[:80]}")

    # ------------------------------------------------------------ memory & state
    sports_made = [v for v in videos if v["district"] in ("ohio_sports", "national_sports") and any(m["title"] == v["title"] for m in made)]
    memory.setdefault("covered_titles", []).extend(v["title"] for v in sports_made)
    memory.setdefault("covered_links", []).extend(s for v in sports_made for s in v.get("sources", []) if s not in memory["covered_links"])
    memory["covered_titles"] = memory["covered_titles"][-200:]
    memory["covered_links"] = memory["covered_links"][-300:]
    memory["recent_formats"] = (recent_formats + [m["format"] for m in made if m["format"] in districts.FORMATS])[-30:]
    memory.setdefault("kids_episodes", []).extend(e.get("topic") or e["title"] for e in episodes)
    memory["kids_episodes"] = memory["kids_episodes"][-120:]
    if pitches:   # the pitch tracker on the dashboard keeps the last 30
        book = [{k: v for k, v in p.items() if k != "ad"} | {"ad_url": next((m["url"] for m in made if m.get("business") == p["business"]), "")} for p in pitches]
        state["pitch_book"] = (book + state.get("pitch_book", []))[:30]
    memory.setdefault("pitched", []).extend(p["business"] for p in pitches)
    memory["pitched"] = memory["pitched"][-80:]
    memory.setdefault("problems", []).extend(p.get("problem", "")[:80] for p in problems)
    memory["problems"] = memory["problems"][-80:]

    used_today = used_before + brain.requests
    state["budget"] = {"date": today, "used": used_today, "daily": b["daily_ai_requests"],
                       "used_lite": lite_used_before + brain.lite_requests, "daily_lite": b.get("lite_daily_ai_requests", 0)}
    if brain.top_failed:
        memory["top_model_off_until"] = (dt.date.fromisoformat(today) + dt.timedelta(days=7)).isoformat()
    totals = state.setdefault("totals", {})
    for k, n in (("videos", len(made)), ("ideas", len(ideas)), ("trends", len(trends)), ("runs", 1),
                 ("ai_calls", brain.requests), ("tokens", brain.tokens)):
        totals[k] = totals.get(k, 0) + n

    stamp = now.isoformat(timespec="seconds")
    state["last_run"] = {"at": stamp, "run": run_name, "requests": brain.requests, "allowance": allowance,
                         "used_today": used_today, "tokens": brain.tokens, "practice": practice, "status": status}
    state["briefing"] = briefing
    state["coach"] = {"lessons": cfg["_lessons"], "best": analysis.get("best"), "results_recorded": len(results),
                      "matched": analysis.get("matched", 0), "format_avg": analysis.get("format_avg", {})}
    if ideas:
        state["ideas_new"] = ideas
    if idea_board:
        state["ideas"] = idea_board
    if trends:
        state["trends"] = (trends + state.get("trends", []))[:8]
    if problems:
        state["problems"] = (problems + state.get("problems", []))[:12]
    if bank_advice:
        # PRIVATE: amounts and the verdict are locked with BANK_KEY; the public site only sees the shopping list
        key = os.environ.get("BANK_KEY", "")
        public = {k: v for k, v in bank_advice.items() if k not in ("verdict", "fresh")}
        if key:
            box = money_book.lock({"money": money, "advice": bank_advice, "at": today}, key)
            (ROOT / "docs" / "bank.enc.json").write_text(json.dumps(box))
            public["locked"], public["tracker"] = True, bool(money)
        else:
            public["verdict"], public["locked"], public["tracker"] = bank_advice.get("verdict"), False, False
        state["bank"] = public
    tk = cfg.get("tiktok", {})
    state["media"] = {"followers": tk.get("followers"), "likes": tk.get("likes")}
    if cfg["districts"].get("family_channel"):
        state["counters"] = districts.family_counters(cfg)
    if shirts:
        state["shirts"] = (shirts + [x for x in state.get("shirts", []) if x.get("design_text")])[:15]
    if merch_ideas:
        state["merch_ideas"] = (merch_ideas + [m for m in state.get("merch_ideas", []) if m.get("date") != today])[:15]
    if game_plan:
        state["game_plan"] = dict(game_plan, date=today)
    da = cfg.get("doitall", {})
    state["doitall"] = {k: da.get(k) for k in ("name", "area", "phone", "email", "services", "form_url")}
    games = state.setdefault("games", {})
    games["site_name"] = cfg.get("games", {}).get("site_name", "Sports Games")
    games["sponsor"] = cfg.get("games", {}).get("sponsor", {"active": False})
    games["advertise_contact"] = cfg.get("games", {}).get("advertise_contact", "")
    games["advertise_offer"] = cfg.get("games", {}).get("advertise_offer", "")
    if studio:
        state["studio"] = studio
        if studio.get("new_game"):
            state["game_plans"] = ([studio["new_game"]] + state.get("game_plans", []))[:10]
    if quiz:
        quiz["date"] = today
        games["quiz"] = quiz
        games["past"] = ([quiz] + [p for p in games.get("past", []) if p.get("date") != today])[:14]
    combined = made + state.get("videos", [])
    state["videos"] = combined[:40]
    state["archive"] = (combined[40:] + state.get("archive", []))[:300]   # older videos, kept so the Coach can learn from them
    state["log"] = ([{"at": stamp, "text": line} for line in log] + state.get("log", []))[:200]
    state["spent_dollars"] = 0
    STATE.parent.mkdir(parents=True, exist_ok=True)
    # Film This is the main event: every script for you to film today (Ohio first), newest run on top
    new_films = [{"date": today, "run": run_name, "title": v["title"], "script": v["film_script"], "cards": v.get("cards", []),
                  "desk": v["district"], "sources": v.get("sources", []), "captions": v.get("captions", {})} for v in videos if v.get("film_script")]
    new_films.sort(key=lambda f: f["desk"] != "ohio_sports")
    kept = [f for f in state.get("film_today", []) if f.get("date") == today and f.get("run") != run_name]
    memory.setdefault("film_log", []).extend({"date": today, "title": f["title"]} for f in new_films)
    memory["film_log"] = memory["film_log"][-60:]
    if not practice:
        try:
            from . import checkin
            line = checkin.post(memory, today)
            if line:
                log.append(line)
        except Exception as e:
            log.append(f"Coach Sauce couldn't post the check-in: {str(e)[:80]}")
    if new_films or kept:
        state["film_today"] = (new_films + kept)[:4]
        state["film_this"] = state["film_today"][0]
    STATE.write_text(json.dumps(state, indent=1))

    notes = ""
    if game_plan:
        notes += f"## Coach Sauce: {game_plan['tough_love']}\n"
        notes += "\n**Post today:**\n" + "".join(f"- {p.get('what', '')} ({p.get('when', '')}). Hook: {p.get('hook', '')}\n" for p in game_plan["post_today"])
        notes += f"\n**Avoid:** {game_plan['avoid']}\n\n---\n\n"
    films = [v for v in videos if v.get("film_script")]
    for fv in films[:2]:
        card_lines = "".join(f"{c.get('type', 'card').upper()}: {c['when']} | {c['text']}" + (f" | {c['label']}" if c.get("label") else "") + "\n" for c in fv.get("cards", []))
        receipts = "".join(f"- {u}\n" for u in fv.get("sources", []))
        text = (f"FILM THIS YOURSELF (60-75 seconds, talk to the camera)\n{fv['title']}\n\n{fv['film_script']}\n\n"
                f"Facts come from these stories (check one before you post):\n{receipts}\n"
                + ("Captions for every platform (post the same video everywhere):\n" + "".join(f"  {k.replace('_', ' ').upper()}: {t}\n" for k, t in fv.get("captions", {}).items()) + "\n" if fv.get("captions") else "")
                + f"--- For the AI Editor: save this file next to your clip with the same name (or as script.txt) ---\n{card_lines}")
        (run_dir / f"{run_name}-FILM-THIS-{slug(fv['title'])[:40]}.txt").write_text(text, encoding="utf-8")
        notes += f"## 🎥 Film this yourself: {fv['title']}\n\n{fv['film_script']}\n\n" + (f"Cards: " + " · ".join(c['text'] for c in fv.get('cards', [])) + "\n\n" if fv.get("cards") else "") + "---\n\n"
    notes += f"## {briefing.get('headline', '')}\n\n" + "".join(f"- {x}\n" for x in briefing.get("do_today", []))
    if briefing.get("next_level"):
        notes += f"\n**Next level:** {briefing['next_level']}\n"
    notes += "\n### Videos\n" + "".join(f"- {m['title']} ({m['district'].replace('_', ' ')})\n" for m in made)
    notes += f"\nCaptions, sources and checklists: outputs/{today}/\nAI budget: {used_today} of {b['daily_ai_requests']} used today."
    (OUT / "release_notes.md").write_text(notes)
    print("\n".join(log))
    print(f"Lite brain: {brain.lite_requests} requests this run. Top brain for the Mayor: {'used' if top and not brain.top_failed else 'not available, used the normal brain'}.")
    print(f"Done: {len(made)} videos, {brain.requests} AI requests this run ({used_today}/{b['daily_ai_requests']} today), $0 spent.")


if __name__ == "__main__":
    main()
