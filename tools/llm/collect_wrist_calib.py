"""Circle above one free-standing cube and record wrist frames with joint angles.
    collect_wrist_calib.py COLOR X Y       (cube roughly at X Y, nothing within 8 cm)
"""
import json, shutil, sys
from pathlib import Path
import numpy as np
from arm import send
OUT = Path(__file__).resolve().parents[2] / "figures" / "llm"
cx, cy = float(sys.argv[2]), float(sys.argv[3]); d = OUT / "wcal"; d.mkdir(exist_ok=True)
rng = np.random.default_rng(1); rows = []
send("grip pos=34")
for i in range(36):
    z = rng.uniform(6.5, 12); dx = rng.uniform(-4.5, 2.5); dy = rng.uniform(-2.5, 2.5); yaw = rng.uniform(55, 125)
    r = send(f"tip x={cx+dx:.2f} y={cy+dy:.2f} z={z:.2f} yaw={yaw:.1f} speed=45")
    if r["result"].startswith("frozen"): print(r["result"]); break
    if r["result"] != "ok": continue
    r = send("snap")
    if r["result"] != "ok": continue
    shutil.copy(OUT / "wrist.jpg", d / f"{i:02d}.jpg"); rows.append({"i": i, "q": list(r["joints"].values()), "color": sys.argv[1]})
json.dump(rows, open(d / "rows.json", "w")); print(len(rows), "views")
