"""Dev's Picks: predictions made on game day, graded automatically when ESPN says the game is final."""


def grade(state, games):
    """Marks open picks right or wrong. Returns the picks that were just graded."""
    picks = state.setdefault("picks", [])
    finals = {g["id"]: g for g in games if g.get("status") == "final" and g.get("id")}
    graded = []
    for p in picks:
        if p.get("result") or p.get("game_id") not in finals:
            continue
        g = finals[p["game_id"]]
        ohio_won = bool(g.get("won"))
        picked_ohio = p.get("pick_team", "").lower() in g["name"].lower() or g["name"].lower() in p.get("pick_team", "").lower()
        p["result"] = "W" if picked_ohio == ohio_won else "L"
        p["final"] = f"{g['name']} {g['score']}, {g['opponent']} {g['opp_score']}"
        graded.append(p)
    return graded


def record(state):
    picks = [p for p in state.get("picks", []) if p.get("result")]
    w = sum(1 for p in picks if p["result"] == "W")
    return {"wins": w, "losses": len(picks) - w, "text": f"{w}-{len(picks) - w}"}


def record_text(state):
    r = record(state)
    last = [p for p in state.get("picks", []) if p.get("result")][-3:]
    tail = "; ".join(f"{'called it' if p['result'] == 'W' else 'missed'}: picked {p['pick_team']} ({p['final']})" for p in last)
    return f"Dev's Picks record this season: {r['text']}." + (f" Latest: {tail}." if tail else "")
