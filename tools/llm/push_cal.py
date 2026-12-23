r"""Practise pushing one free cube on the table and measure where the front of the closed fingers really is.

    .venv-win\Scripts\python.exe tools\llm\push_cal.py brown 8

Each push: down beside a face, 2-3 cm past it, away, one photo. The cube ends up against the fingers' front, so
photo minus the arm's own tip reading = how far that front lies ahead of the tip point (used in cubes.plan_nudge).
Writes figures/llm/push_cal.jsonl. Nothing else calls this.
"""
import json
import sys
import time

import numpy as np

import board
import cubes as C
from arm import send

color, n = sys.argv[1], int(sys.argv[2]); out = C.OUT / "push_cal.jsonl"
C.ready(); C.move(*C.ASIDE, must=False); C.cmd("grip pos=1"); used = {}
seen = C.look_top("table")
for i in range(n):
    p = seen[color]; at = np.array([p["x"], p["y"]]); rest = [C.footprint(q) for k, q in seen.items() if k != color]; h = C.SIZE / 2; opts = []
    for k in range(4):
        a = (p["th"] + 90 * k) % 360; u = C.unit(a)
        for wide, deep in ((1.5, 1.0), (1.0, 1.5)):
            s = at - u * (h + deep + 1.2); f = at - u * (h - 2.5); e = at + 2.5 * u   # 2.5 cm past where the face is
            yaws = [y % 360 for y in ((a + 90, a - 90) if wide == 1.5 else (a, a + 180)) if C.wrist_ok(*s, y % 360) and C.wrist_ok(*f, y % 360)]
            if not (20 < e[0] < 31 and -19 < e[1] < -6 and np.hypot(*(e - C.BOWL)) > C.RIM_CLEAR and yaws):
                continue
            if any(C.separation(C.box(at, a, -h - deep * 2 - 1.2, h + 3.2, -h - .3, h + .3), r) < 0.2 for r in rest):
                continue
            key = (round(((a + 45) % 360) // 90), wide); opts.append((used.get(key, 0), len(opts), key, a, u, s, f, yaws[0]))
    if not opts:
        print("no free push from here"); break
    _, _, key, a, u, s, f, yaw = min(opts); used[key] = used.get(key, 0) + 1
    board.step(f"练拨方块：第 {i + 1}/{n} 下")
    rs = [C.move(*s, 8, yaw, speed=C.FAST, trims=0, must=False), C.move(*s, C.TABLE_Z + 1.5, yaw, speed=45, trims=2, must=False),
          C.settle(*f, C.TABLE_Z + 1.5, yaw)]
    tip = np.array(send("state")["tip_cm"]); C.move(tip[0], tip[1], 8, yaw, must=False); C.move(*C.ASIDE, must=False)
    seen = {**seen, **C.look_top("table")}; q = seen[color]; now = np.array([q["x"], q["y"]])
    rec = dict(t=time.strftime("%F %T"), color=color, dir=round(a), yaw=round(yaw), wide=key[1], before=at.round(2).tolist(), after=now.round(2).tolist(),
               asked=f.round(2).tolist(), tip=tip.tolist(), short=round(float((f - tip[:2]) @ u), 2), pushed=round(float((now - at) @ u), 2),
               side=round(float((now - at) @ [-u[1], u[0]]), 2), turned=round((q["th"] - p["th"] + 45) % 90 - 45, 1),
               front=round(float((now - h * u - tip[:2]) @ u), 2), ok=[r["result"] for r in rs])
    out.open("a", encoding="utf-8").write(json.dumps(rec) + "\n"); print(rec, flush=True)
C.ready(); C.safe_home()
