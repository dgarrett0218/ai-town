"""The Mayor's inspector: checks everybody's work against Dev's hard rules before anything reaches him.
No AI needed. A 'hard' problem means the item is pulled (never pitched, flagged on the dashboard); 'soft' is a warning."""
import re

PHONE = re.compile(r"\b\d{3}[\s.\-)]*\d{3}[\s.\-]*\d{4}\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
BROADCAST = re.compile(r"\b(broadcast|game footage|tv footage|highlight clips?|screen ?record|stream the game|play the game on (?:live|stream)|show the game)\b", re.I)
NIA_CLAIM = re.compile(r"\b(i (?:tried|tested|used|bought|own|have been using)|my (?:own )?(?:favorite|go-to) (?:one )?i(?:'ve| have) used|i personally)\b", re.I)
KIDS_PRIVATE = re.compile(r"\b(elementary|middle school|high school|school name|our street|we live on|license plate|\d{2,5} \w+ (?:st|street|ave|avenue|rd|road|dr|drive|ln|lane|ct|court)\b)", re.I)
TEAM_WORDS = re.compile(r"\b(buckeyes?|ohio state|browns|bengals|cavs|cavaliers|guardians|blue jackets|nfl|nba|mlb|nhl|ncaa|nike|disney|marvel)\b", re.I)


def _t(*parts):
    return " ".join(str(p or "") for p in parts)


def inspect(videos, episodes, problems, pitches, merch, family_plan=None, live_kits=None, past_titles=()):
    """Returns a list of {district, item, problem, severity}."""
    out = []

    def flag(district, item, problem, severity="hard"):
        out.append({"district": district, "item": str(item)[:80], "problem": problem, "severity": severity})

    seen = {t.lower() for t in past_titles if t}
    for v in videos:
        if v.get("district") == "ad_studio":
            continue
        txt = _t(v.get("title"), v.get("film_script"), v.get("script"), (v.get("captions") or {}))
        name = {"ohio_sports": "Ohio Sports Arena", "national_sports": "National Sports Desk"}.get(v.get("district"), v.get("district", ""))
        if BROADCAST.search(txt):
            flag(name, v.get("title"), "mentions showing game broadcast footage (that got you a TikTok warning)")
        if PHONE.search(txt) or EMAIL.search(txt):
            flag(name, v.get("title"), "has a phone number or email in it")
        if v.get("film_script") and not v.get("sources"):
            flag(name, v.get("title"), "no source story attached: facts can't be checked", "soft")
        if (v.get("title") or "").lower() in seen:
            flag(name, v.get("title"), "same title as a recent video (repeat)", "soft")
    for e in episodes:
        txt = _t(e.get("title"), e.get("script"), e.get("scenes"))
        if KIDS_PRIVATE.search(txt):
            flag("Kids Studio", e.get("title"), "mentions a school, street or plate (kids' privacy rule)")
    if family_plan:
        txt = _t(family_plan)
        if KIDS_PRIVATE.search(txt):
            flag("Family Channel", "this week's plan", "mentions a school, street or plate (kids' privacy rule)")
    for p in problems:
        txt = _t(p.get("script"), p.get("hook"), p.get("caption"))
        if NIA_CLAIM.search(txt):
            flag("Problem Hunter", p.get("problem") or p.get("bad"), "Nia says she used/tested it herself (fake endorsement)")
        if p.get("caption") and "#ad" not in p.get("caption", ""):
            flag("Problem Hunter", p.get("problem") or p.get("bad"), "caption is missing the #ad / AI host disclosure")
    for p in pitches:
        txt = _t(p.get("message"), p.get("followup"))
        if PHONE.search(txt) or EMAIL.search(txt):
            flag("Ad Studio", p.get("business"), "pitch message has a phone number or email in it", "soft")
        if not p.get("source"):
            flag("Ad Studio", p.get("business"), "no source showing the business is real", "soft")
    for m in merch:
        if TEAM_WORDS.search(_t(m.get("design_text"), m.get("title"), m.get("tags"), m.get("look"))):
            flag("Merch Studio", m.get("design_text"), "uses a team, league or brand name (gets pulled)")
    for k in live_kits or []:
        if BROADCAST.search(_t(k)):
            flag("Game Day", k.get("game") or "LIVE kit", "LIVE plan mentions showing the game broadcast")
    return out


def pulled(findings):
    """Set of (district, item) pairs that failed a hard rule."""
    return {(f["district"], f["item"]) for f in findings if f["severity"] == "hard"}
