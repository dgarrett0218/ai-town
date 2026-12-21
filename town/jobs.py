"""Mr. Do-It-All: the middleman for any home job in the service area.

Runs when a "New Do-It-All job" issue is opened on GitHub (see .github/ISSUE_TEMPLATE/job.yml).
He finds THREE options: Budget, Best Value and Premium, then replies on the issue with:
  - the 3 options (real local businesses with links when Google Search grounding is available,
    otherwise the right kind of pro plus a ready-made Google Maps search), estimated cost ranges,
    what you get, and questions to ask,
  - a call script for the pro (including the referral fee),
  - a message to send the customer.

Privacy: GitHub issues on a public repo are public. Never put customer names, phone numbers or
street addresses in a job. Neighborhood and job details only.

Run locally to test:  TOWN_PRACTICE=1 python -m town.jobs
"""
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote_plus

import requests

from .llm import parse_json

ROOT = Path(__file__).resolve().parent.parent
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GH = "https://api.github.com"

RULES = """You are Mr. Do-It-All, a friendly, sharp middleman for home services. You never do the work yourself:
you find the right pros and make the process easy for the customer.
Rules:
- Three options: "budget" (cheapest that still does it right), "value" (best value for the money: what you'd pick yourself),
  "premium" (most expensive, and you must say exactly what extra value it buys: speed, warranty, licensed master, insurance, cleanup...).
- Only recommend licensed and insured pros where the trade requires it (plumbing, electrical, roofing, HVAC, tree work).
- Costs are ESTIMATES: give a range and say what changes the price. Never promise a price.
- If you name a real business, it must come from your search results. If you are not sure a business exists, describe the type of pro instead.
- No customer personal information in your answer."""

SHAPE = """Reply with JSON only:
{"summary": "one line on the job",
 "options": [
   {"tier": "budget|value|premium", "who": "business name (only if found in search) or type of pro",
    "link": "the business's website from your search results, or empty", "est_cost": "range, e.g. $150-$250",
    "what_you_get": "one or two sentences", "watch_out": "one sentence"}
 ],
 "questions_to_ask": ["3 to 5 questions to ask any pro before booking"],
 "call_script": "what Mr. Do-It-All says when calling the pro, including asking for the referral fee politely",
 "customer_message": "a short, friendly text to the customer presenting the 3 options and asking which they want",
 "red_flags": ["2 or 3 warning signs to avoid with this kind of job"],
 "upgrades": [{"upgrade": "an add-on the customer may want (e.g. hide the TV cables, add a gutter guard, salt the walkway)", "est_cost": "range", "why": "one sentence"}],
 "dev_can_do": {"yes": true or false, "how": "if a handy guy with basic tools can do it safely himself (shoveling, leaf cleanup, TV mounting on drywall, moving help, light hanging, furniture assembly): what to charge and what tools he needs; else why it needs a licensed pro"}}"""


def say(msg):
    print(msg, flush=True)


def load_cfg():
    return json.loads((ROOT / "town" / "config.json").read_text())["doitall"]


def parse_issue(body):
    """GitHub issue forms produce '### Field\\n\\nvalue' sections."""
    fields, cur = {}, None
    for line in (body or "").splitlines():
        m = re.match(r"^###\s+(.*)", line)
        if m:
            cur = m.group(1).strip().lower()
            fields[cur] = ""
        elif cur is not None:
            fields[cur] += line + "\n"
    return {k: v.strip().replace("_No response_", "").strip() for k, v in fields.items()}


def scrub(text):
    """Remove anything that looks like a phone number or email, just in case."""
    text = re.sub(r"\b\d{3}[\s.\-)]*\d{3}[\s.\-]*\d{4}\b", "[phone removed]", text or "")
    return re.sub(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b", "[email removed]", text)


def ask_gemini(key, prompt, grounded):
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "systemInstruction": {"parts": [{"text": RULES}]}}
    models = ["gemini-2.5-flash"] if grounded else ["gemini-flash-latest", "gemini-flash-lite-latest"]
    if grounded:
        body["tools"] = [{"google_search": {}}]
    else:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    for model in models:
        r = requests.post(API.format(model=model), json=body, timeout=120,
                          headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        if r.status_code != 200:
            say(f"  {model} {'with search ' if grounded else ''}not available: {r.status_code}")
            continue
        data = r.json()
        cand = (data.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
        sources = [c.get("web", {}).get("uri", "") for c in cand.get("groundingMetadata", {}).get("groundingChunks", [])]
        titles = [c.get("web", {}).get("title", "") for c in cand.get("groundingMetadata", {}).get("groundingChunks", [])]
        try:
            return parse_json(text), [s for s in sources if s], [t for t in titles if t]
        except ValueError:
            say("  answer wasn't readable JSON")
    return None, [], []


def maps_link(trade, area):
    return "https://www.google.com/maps/search/" + quote_plus(f"{trade} near {area}")


def clean_plan(plan, job, area, grounded_sources, grounded_titles):
    tiers = {"budget": "Budget", "value": "Best Value", "premium": "Premium"}
    opts = []
    for o in (plan.get("options") or []):
        if not isinstance(o, dict) or o.get("tier") not in tiers:
            continue
        link = str(o.get("link") or "").strip()
        who = str(o.get("who") or "").strip()
        # a named business is only kept if search actually found it
        verified = bool(link) and any(link.split("//")[-1].split("/")[0] in s or s in link for s in grounded_sources + grounded_titles)
        if not verified:
            link = maps_link(job["service"], f"{job['where']}, {area}" if job.get("where") else area)
        opts.append({"tier": tiers[o["tier"]], "who": who or "Local pro", "verified": verified, "link": link,
                     "est_cost": str(o.get("est_cost") or "ask for a quote"), "what_you_get": str(o.get("what_you_get") or ""),
                     "watch_out": str(o.get("watch_out") or "")})
    order = {"Budget": 0, "Best Value": 1, "Premium": 2}
    opts.sort(key=lambda x: order[x["tier"]])
    return opts


def render_comment(job, plan, opts, area, cfg, grounded):
    lines = [f"## Mr. Do-It-All's plan: {scrub(plan.get('summary') or job['service'])}", ""]
    if not grounded:
        lines += ["_Web search wasn't available this time, so each option describes the right kind of pro, with a Google Maps search for "
                  f"{area}. Pick 2 or 3 well-reviewed shops from the map and call them._", ""]
    for o in opts:
        name = f"[{o['who']}]({o['link']})" if o["verified"] else f"{o['who']} ([find on Google Maps]({o['link']}))"
        lines += [f"### {o['tier']}: {name}", f"**Estimated cost:** {o['est_cost']}  ", f"**What you get:** {o['what_you_get']}  ",
                  f"**Watch out:** {o['watch_out']}", ""]
    q = [x for x in (plan.get("questions_to_ask") or []) if isinstance(x, str)]
    if q:
        lines += ["### Questions to ask every pro"] + [f"- {x}" for x in q] + [""]
    rf = [x for x in (plan.get("red_flags") or []) if isinstance(x, str)]
    if rf:
        lines += ["### Red flags"] + [f"- {x}" for x in rf] + [""]
    up = [u for u in (plan.get("upgrades") or []) if isinstance(u, dict) and u.get("upgrade")]
    if up:
        lines += ["### Upgrades to offer (more value for them, bigger job for you)"] + [f"- **{u['upgrade']}** ({u.get('est_cost', 'ask')}): {u.get('why', '')}" for u in up[:4]] + [""]
    dc = plan.get("dev_can_do") if isinstance(plan.get("dev_can_do"), dict) else {}
    if dc.get("how"):
        lines += [f"### {'You can do this one yourself' if dc.get('yes') else 'Leave this one to a pro'}", f"{dc['how']}", ""]
    lines += ["### Call script for the pro", f"> {scrub(plan.get('call_script', ''))}", "",
              "### Text to send the customer", f"> {scrub(plan.get('customer_message', ''))}", "",
              f"_Referral fee: {cfg.get('referral_fee', '')}. Get it agreed in writing (a text is fine) before you send the job._",
              "_Prices are estimates, not quotes. Always get a written quote and check the pro's license and insurance._"]
    return "\n".join(lines)


def gh(method, path, token, **kw):
    return requests.request(method, GH + path, timeout=30, headers={"Authorization": f"Bearer {token}",
                            "Accept": "application/vnd.github+json"}, **kw)


def main():
    cfg = load_cfg()
    area = cfg.get("area", "Columbus, Ohio")
    practice = os.environ.get("TOWN_PRACTICE") == "1"
    if practice:
        issue = {"number": 0, "title": "Job: Clogged kitchen sink", "labels": [{"name": "job"}],
                 "body": "### Service needed\n\nPlumbing\n\n### Neighborhood\n\nClintonville\n\n### What needs doing?\n\nKitchen sink drains slowly, "
                         "call me at 614-555-0100\n\n### When?\n\nThis week\n\n### Customer's budget feel\n\nNot sure"}
    else:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        issue = event["issue"]
    token, repo = os.environ.get("GH_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", "")

    if not practice:
        fresh = gh("GET", f"/repos/{repo}/issues/{issue['number']}", token).json()
        names = [l["name"] for l in fresh.get("labels", [])]
        if "job-done" in names or "job" not in names:
            say("Already planned (or not a job). Nothing to do.")
            return
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).date().isoformat()
        done_today = gh("GET", "/search/issues", token, params={"q": f"repo:{repo} label:job-done updated:>={today}"}).json().get("total_count", 0)
        if done_today >= cfg.get("max_jobs_per_day", 5):
            gh("POST", f"/repos/{repo}/issues/{issue['number']}/comments", token,
               json={"body": f"Mr. Do-It-All has done {done_today} jobs today (limit {cfg.get('max_jobs_per_day', 5)}, to protect your free AI usage). "
                             "Remove and re-add the `job` label tomorrow and he'll plan it."})
            return

    f = parse_issue(issue.get("body", ""))
    job = {"service": scrub(f.get("service needed", "") or issue.get("title", "")), "where": scrub(f.get("neighborhood", "")),
           "details": scrub(f.get("what needs doing?", "")), "when": scrub(f.get("when?", "")), "budget": scrub(f.get("customer's budget feel", ""))}
    first = (f.get("customer first name", "") or "").split(" ")[0][:20]
    say(f"Planning job #{issue['number']}: {job['service']} in {job['where'] or area}")

    prompt = f"""A customer in {job['where'] or 'the area'}, {area} needs help.
Service: {job['service']}
Details: {job['details']}
When: {job['when']}
Customer's budget feel: {job['budget']}
Find three options for {area}: budget (cheapest that still does it right), value (best for the money) and premium (most expensive, and exactly what extra it buys).
Add upgrades the customer may want, and say if Dev (a handy guy with basic tools) could safely do it himself and keep the whole payment.
Referral fee he asks pros for: {cfg.get('referral_fee', '')}.
{SHAPE}"""

    grounded = False
    if practice:
        plan, sources, titles = PRACTICE_PLAN, [], []
    else:
        key = os.environ.get("GEMINI_API_KEY", "").strip()
        plan, sources, titles = ask_gemini(key, prompt, grounded=True)
        grounded = plan is not None and bool(sources)
        if plan is None:
            plan, sources, titles = ask_gemini(key, prompt, grounded=False)
    if not plan:
        body = "Mr. Do-It-All couldn't reach the AI right now (free limit or outage). Remove and re-add the `job` label later to try again."
        opts = []
    else:
        opts = clean_plan(plan, job, area, sources, titles)
        if len(opts) < 3:
            say(f"  only {len(opts)} options came back; filling the rest with Google Maps searches")
            have = {o["tier"] for o in opts}
            for t in ("Budget", "Best Value", "Premium"):
                if t not in have:
                    opts.append({"tier": t, "who": f"{job['service']} pro", "verified": False, "link": maps_link(job["service"], f"{job['where']}, {area}" if job.get("where") else area),
                                 "est_cost": "ask for a quote", "what_you_get": "Call 2 or 3 well-reviewed shops from the map.", "watch_out": ""})
            opts.sort(key=lambda x: {"Budget": 0, "Best Value": 1, "Premium": 2}[x["tier"]])
        body = render_comment(job, plan, opts, area, cfg, grounded)
        if first:
            body = body.replace("> Hey!", f"> Hey {first}!", 1).replace("> Hi!", f"> Hi {first}!", 1)

    if practice:
        print("\n" + body)
        return
    gh("POST", f"/repos/{repo}/issues/{issue['number']}/comments", token, json={"body": body})
    if opts:
        gh("POST", f"/repos/{repo}/issues/{issue['number']}/labels", token, json={"labels": ["job-done"]})
    say("Plan posted.")


PRACTICE_PLAN = {
    "summary": "Slow kitchen sink drain in Clintonville",
    "options": [
        {"tier": "budget", "who": "Handyman with a drain snake", "link": "", "est_cost": "$90-$150",
         "what_you_get": "A basic snake of the kitchen line; fine for a simple clog.", "watch_out": "No help if the clog is deep in the main line."},
        {"tier": "value", "who": "Licensed local plumber (small shop)", "link": "", "est_cost": "$150-$275",
         "what_you_get": "Licensed plumber clears the line and checks the trap and vent; usually a 30-day guarantee.", "watch_out": "Ask if the price includes the trip fee."},
        {"tier": "premium", "who": "Full-service plumbing company with camera inspection", "link": "", "est_cost": "$300-$500",
         "what_you_get": "Hydro-jetting and a camera look at the pipe, same-day service and a longer warranty. Worth it if the sink keeps clogging.", "watch_out": "Don't let them upsell a pipe replacement without showing you the camera footage."}],
    "questions_to_ask": ["Are you licensed and insured in Ohio?", "Is there a trip or diagnostic fee?", "Do you guarantee the work, and for how long?"],
    "call_script": "Hi, this is Dev with Mr. Do-It-All. I have a customer in Clintonville with a slow kitchen drain this week. Are you available? I send steady local jobs to a few trusted pros and work on a 10% referral fee for jobs that book. Does that work for you?",
    "customer_message": "Hey! Mr. Do-It-All here. For your sink I found 3 options: Budget about $90-$150 (handyman snake), Best Value about $150-$275 (licensed plumber, guaranteed), Premium about $300-$500 (camera + jetting, same day). Which one do you want me to set up?",
    "red_flags": ["Won't give a price range over the phone at all", "Pushes pipe replacement without showing proof", "Asks for full payment upfront"],
    "upgrades": [{"upgrade": "Camera inspection of the line", "est_cost": "$100-$200", "why": "Shows if the clog will come back."},
                 {"upgrade": "Garbage disposal check or swap", "est_cost": "$150-$350 installed", "why": "Old disposals cause a lot of kitchen clogs."}],
    "dev_can_do": {"yes": False, "how": "A simple plunge is fine, but a deep clog needs a pro with a power snake; leave it to a plumber."}}


if __name__ == "__main__":
    main()
