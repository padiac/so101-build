"""Solve the wrist camera's mounting from collect_wrist_calib.py's frames."""
import json, sys
from pathlib import Path
import cv2, numpy as np
from scipy.optimize import least_squares
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kinematics"))
from so101_kinematics import RobotKinematics
import camgeom as g, vision as v
D = g.HERE.parents[1] / "figures" / "llm" / "wcal"; kin = RobotKinematics(); V = []
for r in json.load(open(D / "rows.json")):
    im = cv2.imread(str(D / f"{r['i']:02d}.jpg")); hs = v.hulls(im, r["color"], 1500)
    if not hs: continue
    h = hs[0]
    if h[:, 0].min() < 4 or h[:, 1].min() < 4 or h[:, 0].max() > 635 or h[:, 1].max() > 330: continue   # cut off or behind a finger
    V.append((r["i"], g.support(h), kin.forward_kinematics(np.array(r["q"][:5]))))
print(len(V), "usable views")
def res(p, idx):
    out = []
    for i in idx:
        _, o, T = V[i]; out.append(g.support(g.project(g.cube_corners(p[8], p[9], p[10], p[11], p[12]), p[:3], p[3:6], p[6] * 100, p[7], T)) - o)
    return np.concatenate(out)
best = None; al = list(range(len(V)))
prior = lambda p: np.array([(p[12] + 1.0) / .3, (p[11] - 3.3) / .3])
for a in (0, 15, 30, -15):
  for flip in (0, 180):
    for th in (10, 40, 70):
        # gripper z points out along the fingers; the camera looks the same way from behind them
        R = cv2.Rodrigues(np.array([np.radians(a), 0, 0]))[0] @ cv2.Rodrigues(np.array([0, 0, np.radians(flip)]))[0]
        x0 = np.r_[cv2.Rodrigues(R)[0].ravel(), 0, 0, 10, 5, 0, 30, -4.5, th, 3.3, -1.0]
        r = least_squares(lambda p: np.r_[res(p, al) / 2, prior(p)], x0, loss="soft_l1", max_nfev=300, x_scale=np.r_[[.3]*3, [3]*3, 1, .1, 1, 1, 20, .3, .3])
        if best is None or r.cost < best.cost: best = r; print(a, flip, th, round(r.cost, 1))
p = best.x; np.set_printoptions(precision=3, suppress=True)
print("cam rvec", p[:3], "t", p[3:6], "f", p[6] * 100, "k1", p[7], "\ncube x y th size z0", p[8:])
e = res(p, al).reshape(-1, 16); print("rms px per view", np.sqrt((e ** 2).mean(1)).round(1))
cam = dict(rvec=p[:3].tolist(), t=p[3:6].tolist(), f=p[6] * 100, k1=p[7]); g.save(wrist=cam, size=p[11], table_z=p[12])
L = []
for i, o, T in V:
    im = cv2.imread(str(D / f"{i:02d}.jpg")); (x, y, th), err = g.locate(v.hulls(im, "blue", 1500)[0], cam, p[11], p[12], p[8:10], T); L.append((x, y, th))
L = np.array(L); d = (L[:, 2] - p[10] + 45) % 90 - 45
print("single-view position spread cm: median", np.median(np.hypot(*(L[:, :2] - p[8:10]).T)).round(2), "max", np.hypot(*(L[:, :2] - p[8:10]).T).max().round(2), " angle err deg median", np.median(abs(d)).round(1), "max", abs(d).max().round(1))
