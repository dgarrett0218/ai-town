"""The town Bank's money tracker. Kept PRIVATE:
- Dev logs money as issues in his PRIVATE repo (default dgarrett0218/ai-town-bank). Title examples:
    45 merch            120.50 tiktok payout       300 website        -29 heygen   (minus = money spent)
- The town reads them with the BANK_TOKEN secret (read-only token for that one repo).
- Everything with dollar amounts is locked with the BANK_KEY secret (a passphrase Dev picks) before it is saved
  to the public site. The dashboard unlocks it in Dev's browser after he types the passphrase once.
Nothing with a dollar amount ever goes into state.json, the log or release notes."""
import base64
import datetime as dt
import json
import os
import re

import requests

STREAMS = {   # stream key: (label, words that mean it)
    "tiktok": ("TikTok payouts", ["tiktok", "creator rewards", "rewards", "payout", "gift", "gifts", "live", "diamonds"]),
    "merch": ("Merch", ["merch", "shirt", "hoodie", "hat", "printify", "shop sale"]),
    "affiliate": ("Nia / affiliate", ["nia", "affiliate", "amazon", "commission", "tiktok shop"]),
    "ads": ("Business deals", ["shoutout", "sponsor", "ad", "website", "site", "business", "monthly"]),
    "doitall": ("Mr. Do-It-All", ["doitall", "do-it-all", "job", "yard", "moving", "handyman", "cleaning"]),
    "games": ("Games", ["game", "games", "crazygames", "poki", "pocket passer"]),
    "flips": ("Flips", ["flip", "ebay", "resell", "sold"]),
    "other": ("Other", []),
}
AMOUNT = re.compile(r"^\s*([+-])?\s*\$?\s*(\d+(?:[.,]\d{1,2})?)\s*(.*)$")


def stream_of(text):
    t = text.lower()
    if "tiktok shop" in t:
        return "affiliate"
    for key, (_, words) in STREAMS.items():
        if any(re.search(r"\b" + re.escape(w) + r"\b", t) for w in words):
            return key
    return "other"


def parse_title(title, when):
    """'45 merch' -> {'amount': 45.0, 'stream': 'merch', ...}; '-29 heygen' -> spending. Returns None if no amount."""
    title = title or ""
    lead = re.match(r"\s*(spent|bought|paid)\s+(.*)$", title, re.I)
    if lead:
        title = "-" + lead.group(2) + " (" + lead.group(1).lower() + ")"
    m = AMOUNT.match(title)
    if not m:
        return None
    amount = float(m.group(2).replace(",", "."))
    note = m.group(3).strip(" -:")
    spent = m.group(1) == "-" or bool(re.match(r"(spent|bought|paid)\b", note.lower()))
    return {"date": when[:10], "amount": -amount if spent else amount, "stream": "spent" if spent else stream_of(note), "note": note[:60]}


def read_entries(token, repo):
    out, url = [], f"https://api.github.com/repos/{repo}/issues?state=all&per_page=100"
    hdr = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    for _ in range(10):
        r = requests.get(url, headers=hdr, timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"couldn't read the private bank repo (HTTP {r.status_code})")
        for it in r.json():
            if "pull_request" in it or any(l.get("name") in ("ignore", "job", "job-done") for l in it.get("labels", [])):
                continue
            e = parse_title(it.get("title", ""), it.get("created_at", ""))
            if e:
                out.append(e)
        nxt = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("Link", ""))
        if not nxt:
            break
        url = nxt.group(1)
    return sorted(out, key=lambda e: e["date"])


def summarize(entries, cfg, today=None):
    today = today or dt.date.today()
    bank = cfg["districts"]["bank"]
    week0, month0 = (today - dt.timedelta(days=today.weekday())).isoformat(), today.replace(day=1).isoformat()
    by = {k: {"label": v[0], "week": 0.0, "month": 0.0, "all": 0.0} for k, v in STREAMS.items()}
    earned = spent = month_in = 0.0
    for e in entries:
        if e["amount"] < 0:
            spent += -e["amount"]
            continue
        s = by[e["stream"]]
        s["all"] += e["amount"]
        earned += e["amount"]
        if e["date"] >= month0:
            s["month"] += e["amount"]
            month_in += e["amount"]
        if e["date"] >= week0:
            s["week"] += e["amount"]
    rate = float(bank.get("tax_rate", 0.25))
    budget = max(0.0, earned * float(bank.get("spend_share", 0.3)) - spent)
    streams = sorted(({"key": k, **{kk: round(vv, 2) if isinstance(vv, float) else vv for kk, vv in v.items()}} for k, v in by.items() if v["all"]),
                     key=lambda s: -s["month"] or -s["all"])
    goal = float(bank.get("monthly_goal", 500))
    return {"date": today.isoformat(), "earned": round(earned, 2), "spent": round(spent, 2), "net": round(earned - spent, 2),
            "month": round(month_in, 2), "goal": goal, "goal_pct": round(min(100.0, 100 * month_in / goal), 1) if goal else 0,
            "tax_jar": round(earned * rate, 2), "tax_rate": rate, "budget": round(budget, 2), "streams": streams,
            "recent": [e for e in entries[-12:]][::-1]}


def ranked_streams(summary):
    """Public-safe: stream names ranked by money this month, no amounts."""
    return [s["label"] for s in summary.get("streams", []) if s["all"] > 0]


# ---------------------------------------------------------------- lock (AES-GCM, key from the passphrase with PBKDF2-SHA256)
ITER = 250_000


def lock(payload, passphrase):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.hashes import SHA256
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    salt, iv = os.urandom(16), os.urandom(12)
    key = PBKDF2HMAC(algorithm=SHA256(), length=32, salt=salt, iterations=ITER).derive(passphrase.encode())
    ct = AESGCM(key).encrypt(iv, json.dumps(payload).encode(), None)
    b64 = lambda b: base64.b64encode(b).decode()
    return {"v": 1, "iter": ITER, "salt": b64(salt), "iv": b64(iv), "data": b64(ct)}


def unlock(box, passphrase):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.hashes import SHA256
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    d = lambda s: base64.b64decode(s)
    key = PBKDF2HMAC(algorithm=SHA256(), length=32, salt=d(box["salt"]), iterations=box["iter"]).derive(passphrase.encode())
    return json.loads(AESGCM(key).decrypt(d(box["iv"]), d(box["data"]), None))
