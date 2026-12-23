r"""Every grasp and put the arm made, one row each, and where the failures cluster.

    python tools\llm\attempts.py                 rebuild the table, print the clusters (last 48 h)
    python tools\llm\attempts.py --hours 24      a shorter window
    python tools\llm\attempts.py --json          the clusters as JSON (for review.py)

The ledger (figures/ledger/events.jsonl) keeps what each grasp said as text: positions, angles and checks are
buried in a Python list written out as a string. Counting failure messages (reflect.py) could not show that
the misses of 2026-12-17 sat by the bowl's rim: 12 % first-time misses within 3.8 cm of it against 4.5 %
further out, in the data since 00:26, found only when the owner saw a finger hit the rim at 19:15.
Here each attempt becomes a row (figures/ledger/attempts.sqlite) with where and how it was made, and every
feature is cut into bins; a bin that fails clearly more often than the rest is reported.
"""
import ast
import json
import math
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "figures" / "ledger" / "events.jsonl"
DB = ROOT / "figures" / "ledger" / "attempts.sqlite"
BOWL, BOWL_R, BASE_X = (25.5, 7.8), 11.5, 3.9            # cubes.BOWL, cubes.BOWL_R, stack.BASE_X

COLS = ["t", "when_", "run", "code", "skill", "color", "src", "dest", "ok", "first_ok", "pick_ok", "reason",
        "pick_x", "pick_y", "rim_out", "in_bowl_r", "lean", "tilt", "area", "grip", "wrist_found", "square_to_arm",
        "touch", "sprang", "aim_x", "aim_y", "landed_out", "bumps", "looks", "phase_s", "seconds", "hour", "photos", "clip", "why"]


def trace(why):
    """The step list in a 'move on' message: "... [('wrist_top', 'red', np.float64(28.0), ...), {...}]"."""
    if not why or "[" not in why:
        return []
    s = re.sub(r"np\.float64\(([^)]*)\)", r"\1", why[why.index("["):])
    try:
        v = ast.literal_eval(s)
        return v if isinstance(v, list) else []
    except (ValueError, SyntaxError):
        return []


def reason(why):
    if not why:
        return None
    w = re.split(r"[\[(:{]", why, maxsplit=1)[0].strip()
    return re.sub(r"\b(red|yellow|green|blue|purple|pink|brown|peach)\b", "X", w)[:80]


def row(e, secs, clip=None):
    d = e.get("detail") or {}; tr = trace(str(e.get("steps") or e.get("why") or ""))   # steps: kept on success too
    r = dict.fromkeys(COLS)
    r.update(t=e["t"], when_=e["when"], run=e.get("run"), code=(e.get("ver") or {}).get("code"), skill=e.get("skill"),
             color=e.get("color"), src=e.get("src"), dest=e.get("dest"), ok=int(bool(e.get("ok"))),
             reason=None if e.get("ok") else reason(e.get("why") or d.get("why")),
             hour=int(e["when"][11:13]), seconds=secs, clip=clip, why=str(e.get("why") or e.get("steps") or e.get("detail") or "")[:2000])
    st = ROOT / "figures" / "llm" / "steps" / str(e.get("run"))   # wrist and top photos of each step, when kept
    r["photos"] = str(st.relative_to(ROOT)).replace("\\", "/") if st.exists() else None
    if e.get("skill") == "move on":
        tops = [s for s in tr if isinstance(s, tuple) and s[:1] == ("wrist_top",) and s[1] == e.get("color")]
        if tops:
            r["pick_x"], r["pick_y"] = float(tops[0][2]), float(tops[0][3])
        for s in tr:
            if isinstance(s, tuple) and s[:1] == ("lean",):
                r["lean"] = s[1]
            if isinstance(s, tuple) and s[:1] == ("before_close",) and r["tilt"] is None:
                r["tilt"], r["area"] = s[1].get("tilt"), s[1].get("area")
            if isinstance(s, tuple) and s[:1] == ("grip",) and r["grip"] is None:
                r["grip"] = s[1]
            if isinstance(s, dict) and "touch" in s:
                r["touch"], r["sprang"] = s.get("touch"), s.get("sprang")
        r["first_ok"] = int(bool(e.get("ok")) and not any(isinstance(s, tuple) and s[:1] == ("again",) for s in tr))
        a = e.get("aim") or [None, None]; r["aim_x"], r["aim_y"] = a[0], a[1]
        r["landed_out"] = (e.get("landed") or {}).get("landed_out")
    else:
        a = d.get("aim") or [None, None]
        r["pick_x"], r["pick_y"] = a[0], a[1]
        r["grip"] = d.get("grip"); r["square_to_arm"] = d.get("square_to_arm")
        r["wrist_found"] = None if not d.get("close_look") else int(d.get("wrist") != "not found")
        r["first_ok"] = int(bool(e.get("ok")) and not d.get("missed_first"))
    # the grab alone: held on the first close (a miss, an "again", "could not pick up" or "not picked up" is not)
    r["pick_ok"] = int(not re.match(r"(could not pick|not picked|not between)", r["reason"] or "")
                       and not any(isinstance(s, tuple) and s[:1] == ("again",) for s in tr) and not d.get("missed_first"))
    if r["pick_x"] is not None:
        dist = math.hypot(r["pick_x"] - BOWL[0], r["pick_y"] - BOWL[1])
        if e.get("src") == "bowl":
            r["in_bowl_r"] = round(dist, 1)
        else:
            r["rim_out"] = round(dist - BOWL_R, 1)
    r["bumps"] = sum("bumped" in s for s in (e.get("side_effects") or []))
    r["looks"] = e.get("looks") if e.get("looks") is not None else d.get("looks")
    ps = e.get("phase_s") or d.get("phase_s")
    r["phase_s"] = json.dumps(ps) if ps else None
    return r


def build():
    ev = [json.loads(l) for l in open(EVENTS, encoding="utf-8")]
    skills = [e for e in ev if e["kind"] == "skill"]
    rows = []
    for e in ev:
        if e["kind"] != "grasp" or e.get("skill") not in ("move", "move on"):
            continue
        s = next((k for k in skills if k.get("run") == e.get("run") and 0 <= k["t"] - e["t"] < 30), None)
        rows.append(row(e, s.get("seconds") if s else None, s.get("clip") if s else None))
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB); con.execute("DROP TABLE IF EXISTS attempts")
    con.execute(f"CREATE TABLE attempts ({', '.join(COLS)})")
    con.executemany(f"INSERT INTO attempts VALUES ({', '.join('?' * len(COLS))})", [[r[c] for c in COLS] for r in rows])
    # and every event as it was, for questions the columns above do not answer
    con.execute("DROP TABLE IF EXISTS events")
    con.execute("CREATE TABLE events (t, when_, kind, run, cmd, ok, json)")
    con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
                    [(e["t"], e["when"], e["kind"], e.get("run"), e.get("cmd") or e.get("skill") or e.get("task"),
                      None if e.get("ok") is None else int(bool(e.get("ok"))), json.dumps(e, ensure_ascii=False)) for e in ev])
    con.commit(); con.close()
    return rows


def wilson(k, n, z=1.64):
    if not n:
        return 0.0, 1.0
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def band(v, edges, names):
    if v is None:
        return None
    for e, n in zip(edges, names):
        if v < e:
            return n
    return names[-1]


FEATURES = {
    "rim distance (table picks, cm outside the rim)": lambda r: band(r["rim_out"], (2, 3.8, 6), ("<2", "2-3.8", "3.8-6", ">=6")),
    "pick cell (2 cm grid)": lambda r: None if r["pick_x"] is None else f"({2 * math.floor(r['pick_x'] / 2)}, {2 * math.floor(r['pick_y'] / 2)})",
    "cube turned against the fingers before closing (deg)": lambda r: band(None if r["tilt"] is None else abs(r["tilt"]), (8, 15, 25), ("<8", "8-15", "15-25", ">=25")),
    "lean": lambda r: r["lean"],
    "colour": lambda r: r["color"],
    "from -> to": lambda r: f"{r['src']} -> {str(r['dest']).split(':')[0]}",
    "wrist found the cube before the grab": lambda r: {1: "found", 0: "not found"}.get(r["wrist_found"]),
    "jaws off square to the arm (tower take-down, deg)": lambda r: band(r["square_to_arm"], (10, 20), ("<10", "10-20", ">=20")),
    "time of day": lambda r: "night 0-8" if r["hour"] < 8 else "day 8-17" if r["hour"] < 17 else "evening 17-24 (lamp)",
    "code version": lambda r: r["code"],
}


def clusters(rows, outcome="ok"):
    """Bins of each feature that fail clearly more often than the rest of the same skill."""
    out = []
    for skill in ("move", "move on"):
        rs = [r for r in rows if r["skill"] == skill]
        if len(rs) < 10:
            continue
        base = 1 - sum(r[outcome] or 0 for r in rs) / len(rs)
        for name, f in FEATURES.items():
            bins = {}
            for r in rs:
                b = f(r)
                if b is not None:
                    bins.setdefault(b, []).append(r)
            for b, br in bins.items():
                fails = sum(1 - (r[outcome] or 0) for r in br); n = len(br)
                others = [r for r in rs if f(r) != b]
                rest = 1 - sum(r[outcome] or 0 for r in others) / len(others) if others else base
                lo, _ = wilson(fails, n)
                if n >= 8 and fails >= 3 and lo > rest and fails / n >= max(2 * rest, rest + 0.1):
                    reasons = {}
                    for r in br:
                        if not r[outcome] and r["reason"]:
                            reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
                    out.append({"skill": skill, "feature": name, "bin": str(b), "fails": int(fails), "n": n,
                                "rate": round(fails / n, 2), "rest_rate": round(rest, 2),
                                "top_reasons": sorted(reasons.items(), key=lambda kv: -kv[1])[:3],
                                "last": max(r["when_"] for r in br)})
    return sorted(out, key=lambda c: -(c["rate"] - c["rest_rate"]) * c["n"])


def summary(rows):
    out = {}
    for skill in ("move", "move on"):
        rs = [r for r in rows if r["skill"] == skill]
        if rs:
            secs = sorted(r["seconds"] for r in rs if r["seconds"])
            out[skill] = {"n": len(rs), "ok": sum(r["ok"] for r in rs), "first_try_ok": sum(r["first_ok"] or 0 for r in rs),
                          "median_s": secs[len(secs) // 2] if secs else None}
    return out


def main():
    hours = float(sys.argv[sys.argv.index("--hours") + 1]) if "--hours" in sys.argv else 48
    rows = build(); since = time.time() - hours * 3600
    recent = [r for r in rows if r["t"] >= since]
    res = {"hours": hours, "summary": summary(recent), "clusters": clusters(recent, "ok"),
           "first_try_clusters": clusters(recent, "first_ok"),
           "grab_clusters": clusters(recent, "pick_ok")}
    if "--json" in sys.argv:
        print(json.dumps(res, ensure_ascii=False)); return
    print(f"{len(rows)} attempts in {DB.name}; last {hours:g} h: {res['summary']}")
    for title, cs in (("fail", res["clusters"]), ("fail the first try", res["first_try_clusters"]),
                      ("miss the grab", res["grab_clusters"])):
        print(f"\nWhere they {title} clearly more often:")
        for c in cs[:12]:
            print(f"  {c['skill']:8s} {c['feature']}: {c['bin']}  {c['fails']}/{c['n']} = {c['rate']:.0%} "
                  f"(rest {c['rest_rate']:.0%})  {c['top_reasons']}  last {c['last'][5:16]}")


if __name__ == "__main__":
    main()
