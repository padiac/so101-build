r"""Ask the attempts database anything, read-only (for the reviewer agent and for people).

    python tools\llm\query.py "SELECT skill, count(*), sum(ok) FROM attempts GROUP BY skill"
    python tools\llm\query.py schema

Tables (built by tools/llm/attempts.py from figures/ledger/events.jsonl):
  attempts  one row per grasp or put: when_, run, code (version), skill (move | move on), color, src, dest,
            ok, first_ok, pick_ok, reason, pick_x/pick_y (cm; base at x 3.9, bowl centre 25.5,7.8 radius 11.5),
            rim_out (table picks: cm outside the rim), in_bowl_r, lean, tilt (cube against the fingers before
            closing, deg), area, grip, wrist_found, square_to_arm, touch, sprang, aim_x/aim_y, landed_out, bumps,
            seconds, hour, photos (folder of step photos: *_wrist.jpg, *.jpg), clip (5 fps video), why (full text)
  events    every ledger event as it was: t, when_, kind (skill | grasp | task_start | task_end | alert), run,
            cmd, ok, json
The database is opened read-only: nothing here can change it or move the arm.
"""
import sqlite3
import sys
from pathlib import Path

DB = Path(__file__).resolve().parents[2] / "figures" / "ledger" / "attempts.sqlite"


def main():
    q = " ".join(sys.argv[1:]).strip()
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    if q in ("", "schema"):
        for name, sql in con.execute("SELECT name, sql FROM sqlite_master WHERE type='table'"):
            print(sql)
        return
    cur = con.execute(q)
    cols = [d[0] for d in cur.description or []]
    print(" | ".join(cols))
    for i, r in enumerate(cur):
        if i >= 300:
            print("... (first 300 rows)"); break
        print(" | ".join("" if v is None else str(v)[:300] for v in r))


if __name__ == "__main__":
    main()
