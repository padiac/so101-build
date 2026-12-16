"""Bowl floor height (from several wrist views of the cubes in it), then the top
camera (from its view of cubes whose place the wrist camera has measured)."""
import json, sys
from pathlib import Path
import cv2, numpy as np
from scipy.optimize import least_squares
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kinematics"))
from so101_kinematics import RobotKinematics
import camgeom as g, vision as v
np.set_printoptions(precision=2, suppress=True)
S = g.HERE.parents[1] / "figures" / "llm" / "surv"; kin = RobotKinematics(); C = g.load(); cam, size = C["wrist"], C["size"]
obs = {}
for r in json.load(open(S / "rows.json")):
    im = cv2.imread(str(S / f"{r['i']}.jpg")); T = kin.forward_kinematics(np.array(r["q"][:5]))
    for c in v.COLORS:
        for h in v.hulls(im, c, 1500)[:1]:
            if h.min() < 4 or h[:, 0].max() > 635 or h[:, 1].max() > 325: continue
            obs.setdefault(c, []).append((g.support(h), T, h, r["i"]))
print({c: [o[3] for o in O] for c, O in obs.items()})
bowl = [c for c in ("red", "yellow", "green", "purple") if len(obs.get(c, [])) >= 2]
best = None
for z0 in (-0.5, 0.3):
    x0 = [z0]
    for c in bowl:
        (x, y, th), _ = g.locate(obs[c][0][2], cam, size, z0, (24, 12), obs[c][0][1]); x0 += [x, y, th]
    f = lambda p: np.concatenate([g.support(g.project(g.cube_corners(*p[1 + 3 * i:4 + 3 * i], size, p[0]), T=T, **cam)) - o
                                  for i, c in enumerate(bowl) for o, T, *_ in obs[c]])
    r = least_squares(f, x0, loss="soft_l1", f_scale=4)
    if best is None or r.cost < best.cost: best = r
zb = best.x[0]; print("bowl floor z", round(zb, 2), "rms px", np.sqrt((f(best.x) ** 2).mean()).round(2))
pos = {c: (*best.x[1 + 3 * i:4 + 3 * i], zb) for i, c in enumerate(bowl)}
for c in ("pink", "blue"):
    if c in obs:
        (x, y, th), e = g.locate(obs[c][0][2], cam, size, C["table_z"], (24, -9), obs[c][0][1]); pos[c] = (x, y, th, C["table_z"]); print(c, "rms", round(e, 1))
if "blue" not in pos: pos["blue"] = (29.67, -8.89, 63.6, C["table_z"])
for c, p in pos.items(): print(f"{c:7s} x {p[0]:.2f} y {p[1]:.2f} angle {p[2] % 90:.1f}")
# ---- top camera
im = cv2.imread(str(S / "top.jpg")); reg = np.full(im.shape[:2], 255, np.uint8); reg[:75] = 0; reg[:, :130] = 0
O = {c: g.support(v.hulls(im, c, 150, reg)[0]) for c in pos}
res = lambda p: np.concatenate([g.support(g.project(g.cube_corners(*q[:3], size, q[3]), p[:3], p[3:6], p[6] * 100, p[7])) - O[c] for c, q in pos.items()])
best = None
R0 = np.array([[0, -1, 0], [-1, 0, 0], [0, 0, -1.0]])              # image right = -y, image down = -x, looking down
for tilt in (-30, -15, 0, 15, 30):
    R = cv2.Rodrigues(np.array([np.radians(tilt), 0, 0]))[0] @ R0
    for H in (45, 60):
        C0 = np.array([24, 5, H]); r = least_squares(lambda p: np.r_[res(p), (p[7]) / .05, (p[6] - 5.5) / .7], np.r_[cv2.Rodrigues(R)[0].ravel(), -R @ C0, 5, 0], loss="soft_l1", f_scale=3, max_nfev=400, x_scale=np.r_[[.3]*3, [10]*3, 1, .1])
        if best is None or r.cost < best.cost: best = r
p = best.x; e = res(p).reshape(-1, 16); print("top camera f", p[6] * 100, "k1", p[7], "at", -cv2.Rodrigues(p[:3])[0].T @ p[3:6], "rms px per cube", np.sqrt((e ** 2).mean(1)))
top = dict(rvec=p[:3].tolist(), t=p[3:6].tolist(), f=p[6] * 100, k1=p[7]); g.save(top=top, bowl_z=zb)
for c, q in pos.items():
    (x, y, th), er = g.locate(v.hulls(im, c, 150, reg)[0], top, size, q[3], q[:2]); print(f"  top only {c:7s} off by {np.hypot(x - q[0], y - q[1]):.2f} cm, {abs((th - q[2] + 45) % 90 - 45):.1f} deg")
tiles = []
for r in json.load(open(S / "rows.json")):
    im = cv2.imread(str(S / f"{r['i']}.jpg")); T = kin.forward_kinematics(np.array(r["q"][:5]))
    for c, q in pos.items():
        for h in v.hulls(im, c, 1500)[:1]: cv2.polylines(im, [h.astype(int)], True, (0, 255, 0), 1)
        P = g.project(g.cube_corners(*q[:3], size, q[3]), T=T, **cam)
        if abs(P).max() < 1500: cv2.polylines(im, [cv2.convexHull(P.astype(np.float32)).astype(int)], True, (0, 0, 255), 2)
    cv2.putText(im, str(r["i"]), (10, 30), 0, 1, (255, 255, 0), 2); tiles.append(im)
cv2.imwrite(str(S / "overlay.jpg"), np.vstack([np.hstack(tiles[2:6]), np.hstack(tiles[6:10])]))
