"""Ohio games from ESPN's free scoreboard: last night's finals and the next few days' games.
ESPN is one of the five approved sources, so scores and records here can be used as facts."""
import datetime as dt
import os

import requests

LEAGUES = {
    "nfl": "football/nfl", "nba": "basketball/nba", "mlb": "baseball/mlb", "nhl": "hockey/nhl",
    "college_football": "football/college-football", "college_basketball": "basketball/mens-college-basketball",
    "mls": "soccer/usa.1",
}
# ESPN's full team names for each Ohio team
OHIO = {
    "browns": ("nfl", "Cleveland Browns"), "bengals": ("nfl", "Cincinnati Bengals"),
    "cavaliers": ("nba", "Cleveland Cavaliers"), "guardians": ("mlb", "Cleveland Guardians"),
    "reds": ("mlb", "Cincinnati Reds"), "blue_jackets": ("nhl", "Columbus Blue Jackets"),
    "buckeyes": ("college_football", "Ohio State Buckeyes"), "buckeyes_hoops": ("college_basketball", "Ohio State Buckeyes"),
    "bearcats": ("college_football", "Cincinnati Bearcats"), "crew": ("mls", "Columbus Crew"),
    "fc_cincinnati": ("mls", "FC Cincinnati"),
}


def _get(url, params):
    r = requests.get(url, params=params, timeout=20, headers={"User-Agent": "Mozilla/5.0 AI-Town"})
    r.raise_for_status()
    return r.json().get("events", [])


def _events(league, start, end):
    """Asks ESPN for a date range first; if ESPN refuses, asks one day at a time."""
    url = f"https://site.api.espn.com/apis/site/v2/sports/{LEAGUES[league]}/scoreboard"
    extra = {"groups": "80" if league == "college_football" else "50"} if league.startswith("college") else {}
    try:
        return _get(url, dict(extra, dates=f"{start:%Y%m%d}-{end:%Y%m%d}"))
    except requests.RequestException:
        pass
    events, day, seen = [], start, set()
    while day <= end:
        try:
            for ev in _get(url, dict(extra, dates=f"{day:%Y%m%d}")):
                if ev.get("id") not in seen:
                    seen.add(ev.get("id"))
                    events.append(ev)
        except requests.RequestException as e:
            print(f"  ESPN {league} {day}: {e}", flush=True)
        day += dt.timedelta(days=1)
    return events


def ohio_games(today=None, back_days=1, ahead_days=3):
    """[{team, opponent, home, when, status: final|today|upcoming|live, score, line, link}] for Ohio teams."""
    if os.environ.get("TOWN_PRACTICE") == "1":
        return [{"team": "browns", "line": "PRACTICE: Browns 20, Practice Team 17 (final, last night). Not real.", "status": "final",
                 "link": "https://www.espn.com/practice", "id": "p1", "name": "Cleveland Browns", "opponent": "Practice Team", "home": True,
                 "score": 20, "opp_score": 17, "won": True, "league": "nfl", "ended": True, "when": "2026-01-01T13:00:00-05:00"},
                {"team": "cavaliers", "line": "PRACTICE: TODAY 7:30 PM ET: Cleveland Cavaliers vs Practice Team. Not real.", "status": "today",
                 "link": "https://www.espn.com/practice2", "id": "p2", "name": "Cleveland Cavaliers", "opponent": "Practice Team", "home": True,
                 "score": 0, "opp_score": 0, "won": None, "league": "nba", "ended": False, "when": "2026-01-01T19:30:00-05:00"}]
    today = today or dt.date.today()
    start, end = today - dt.timedelta(days=back_days), today + dt.timedelta(days=ahead_days)
    wanted = {}
    for key, (league, name) in OHIO.items():
        wanted.setdefault(league, []).append((key, name))
    out = []
    for league, teams in wanted.items():
        try:
            events = _events(league, start, end)
        except Exception as e:
            print(f"  ESPN scoreboard ({league}) not reachable: {e}", flush=True)
            continue
        for ev in events:
            comp = (ev.get("competitions") or [{}])[0]
            sides = comp.get("competitors", [])
            names = [c.get("team", {}).get("displayName", "") for c in sides]
            for key, name in teams:
                if name not in names:
                    continue
                me = next(c for c in sides if c.get("team", {}).get("displayName") == name)
                opp = next((c for c in sides if c is not me), {})
                st = ev.get("status", {}).get("type", {})
                state = st.get("state")  # pre / in / post
                when = dt.datetime.fromisoformat(ev.get("date", "").replace("Z", "+00:00"))
                local = when.astimezone(dt.timezone(dt.timedelta(hours=-5)))
                rec = lambda c: (c.get("records") or [{}])[0].get("summary", "")
                opp_name = opp.get("team", {}).get("displayName", "?")
                where = "vs" if me.get("homeAway") == "home" else "at"
                if state == "post":
                    status = "final"
                    won = me.get("winner")
                    line = f"FINAL ({local:%a %b %d}): {name} {me.get('score')}, {opp_name} {opp.get('score')}. {name} {'won' if won else 'lost'}; now {rec(me)}."
                elif state == "in":
                    status = "live"
                    line = f"LIVE NOW: {name} {me.get('score')}, {opp_name} {opp.get('score')} ({st.get('shortDetail', '')})."
                else:
                    status = "today" if local.date() == today else "upcoming"
                    line = f"{'TODAY' if status == 'today' else f'{local:%a %b %d}'} {local:%I:%M %p} ET: {name} ({rec(me)}) {where} {opp_name} ({rec(opp)})."
                link = next((l.get("href") for l in ev.get("links", []) if l.get("href")), "")
                try:
                    ms, os_ = int(me.get("score") or 0), int(opp.get("score") or 0)
                except ValueError:
                    ms, os_ = 0, 0
                out.append({"team": key, "status": status, "line": line, "link": link, "when": local.isoformat(),
                            "id": str(ev.get("id", "")), "name": name, "opponent": opp_name, "home": where == "vs",
                            "score": ms, "opp_score": os_, "won": bool(me.get("winner")) if state == "post" else None,
                            "league": league, "ended": (ev.get("status", {}).get("type", {}).get("completed") is True)})
    order = {"live": 0, "final": 1, "today": 2, "upcoming": 3}
    return sorted(out, key=lambda g: (order.get(g["status"], 9), g["when"]))


def national_games(today=None, leagues=("nfl", "college_football", "nba"), limit=8):
    """Last night's finals and today's games across the big leagues (ESPN), for the national desk."""
    if os.environ.get("TOWN_PRACTICE") == "1":
        return [{"line": "PRACTICE: FINAL: Practice Team 31, Other Team 28 (OT). Not real.", "link": "https://www.espn.com/practice3", "status": "final", "league": "nfl"}]
    today = today or dt.date.today()
    out = []
    for league in leagues:
        try:
            events = _events(league, today - dt.timedelta(days=1), today)
        except Exception:
            continue
        for ev in events:
            comp = (ev.get("competitions") or [{}])[0]
            sides = comp.get("competitors", [])
            if len(sides) != 2:
                continue
            st = ev.get("status", {}).get("type", {})
            when = dt.datetime.fromisoformat(ev.get("date", "").replace("Z", "+00:00")).astimezone(dt.timezone(dt.timedelta(hours=-5)))
            name = lambda c: c.get("team", {}).get("displayName", "?")
            rec = lambda c: (c.get("records") or [{}])[0].get("summary", "")
            away = next((c for c in sides if c.get("homeAway") == "away"), sides[0])
            home = next((c for c in sides if c is not away), sides[1])
            if st.get("state") == "post":
                line = f"FINAL ({when:%a %b %d}, {LEAGUES[league].split('/')[1].upper()}): {name(away)} {away.get('score')}, {name(home)} {home.get('score')} ({st.get('shortDetail', 'Final')})."
                status = "final"
            elif st.get("state") == "in":
                line = f"LIVE: {name(away)} {away.get('score')}, {name(home)} {home.get('score')} ({st.get('shortDetail', '')})."
                status = "live"
            elif when.date() == today:
                line = f"TODAY {when:%I:%M %p} ET ({LEAGUES[league].split('/')[1].upper()}): {name(away)} ({rec(away)}) at {name(home)} ({rec(home)})."
                status = "today"
            else:
                continue
            link = next((l.get("href") for l in ev.get("links", []) if l.get("href")), "")
            out.append({"line": line, "link": link, "status": status, "league": league})
    order = {"live": 0, "final": 1, "today": 2}
    out.sort(key=lambda g: (order.get(g["status"], 9), list(leagues).index(g["league"])))
    return out[:limit]
