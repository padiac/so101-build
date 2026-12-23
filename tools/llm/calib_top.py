"""Recalibrate the top camera against the arm's own coordinates.

    calib_top.py collect COLOR [x,y,yaw ...]   set one cube down at known places on the table, photograph each;
                                               then measure the cubes in the bowl with the wrist camera from above
    calib_top.py fit [--save]                  fit the camera to it, show the error before and after
    calib_top.py new                           start a fresh set (the old one is kept under another name)

Do it when places read by the top camera and by the arm drift apart: "moved" in the grasp records is that
difference. It was 0.3 cm on 2026-12-17, 0.7 on the 18th, 1.4 on the 22nd, and pushes and landings were off by it.
"""
import json
import shutil
import sys
import time

import cv2
import numpy as np

import board
import camgeom as g
import cubes as C
import vision as v
from arm import send

F = C.OUT / "top_calib.json"; D = C.OUT / "top_calib"; D.mkdir(exist_ok=True)
GRID = [(20, -13, 60), (21, -18, 90), (25.5, -8.5, 120), (25.5, -13.5, 90), (26, -18.5, 60), (30.5, -8, 90), (30.5, -13, 110), (30, -17.5, 75)]
TOP4 = [4, 5, 7, 6]                                         # cube_corners: the upper face, going round


def faces(im, c):
    reg = np.full(im.shape[:2], 255, np.uint8); reg[:75] = 0; reg[:, :130] = 0
    return v.top_faces(im, c, reg)


def centre(r, dn):
    """Where the cube is: against the fixed finger, dn cm along the finger's width (the same for a whole run)."""
    u = C.unit(r["yaw"]); n = np.array([-u[1], u[0]]); return np.array(r["tip"][:2]) - C.HOLD * u + dn * n


def order(P, q):
    """Corners q in the order of the projected corners P (either winding)."""
    return min((np.roll(a, k, 0) for a in (q, q[::-1]) for k in range(4)), key=lambda a: ((a - P) ** 2).sum())


def shoot(rows, **row):
    C.cmd("snap top=1"); n = f"{time.strftime('%m%d_%H%M%S')}.jpg"; shutil.copy(C.OUT / "top.jpg", D / n)
    rows.append(dict(row, img=n)); F.write_text(json.dumps(rows, indent=0)); print(row, flush=True)


def collect(color, grid):
    rows = json.loads(F.read_text()) if F.exists() else []; run = max([r.get("run", 0) for r in rows] + [0]) + 1; log = {}
    board.step("校准顶上的相机：手臂把一个方块放到几个已知的位置，各拍一张")
    C.ready(); C.move(*C.ASIDE, must=False); cubes = C.look_top("table")
    o = C.grasp_options(cubes[color], list(C.beside(color, cubes).values()))[0]
    if not C.pick(color, cubes, o["yaw"], log):
        sys.exit(f"grasp failed {log}")
    for x, y, yaw in grid:
        t = C.tip_for(x, y, yaw); z = C.TABLE_Z + 1.1
        if not C.wrist_ok(*t, yaw) or C.move(*t, 7, yaw, must=False)["result"] != "ok" or C.move(*t, z, yaw, speed=35, trims=4, must=False)["result"] != "ok":
            print("skip", x, y); continue
        s = send("state"); C.cmd(f"grip pos={C.GRIP_OPEN - 4}"); C.move(*t, 7, yaw, must=False); C.move(*C.ASIDE, must=False)
        shoot(rows, run=run, tip=s["tip_cm"], yaw=s["yaw"], z=C.TABLE_Z, color=color)
        C.move(*t, 7, yaw, must=False); C.move(*t, z, yaw, speed=30, trims=3, must=False); r = C.close_on()
        if r["load"] < C.HOLDS:
            print("lost it"); break
        C.move(*t, 7, yaw, must=False)
    if send("state")["gripper"] > C.HELD_MIN:
        C.place("table", {}, 90, {}, held=color)
    C.ready(); bowl = C.look_top("bowl"); shutil.copy(C.OUT / "top.jpg", D / "bowl.jpg"); C.cmd(f"grip pos={C.GRIP_OPEN}")
    for c, p in bowl.items():
        at = np.array([p["x"], p["y"]])
        for _ in range(2):                                 # the second time from right above
            t = C.tip_for(*at, 90, 0.3) + [-1.5, 0]
            if C.move(*t, C.BOWL_Z + 9.5, 90, trims=2, must=False)["result"] != "ok" or C.cmd("snap wrist=1", must=False)["result"] != "ok":
                m = None; break
            m = C.look_wrist(c, tuple(at), C.BOWL_Z, list(send("state")["joints"].values()))
            if not m:
                break
            at = np.array([m[0]["x"], m[0]["y"]])
        if m and m[1] < 6:
            rows.append(dict(pose=[m[0]["x"], m[0]["y"], m[0]["th"]], err=round(m[1], 1), z=C.BOWL_Z, color=c, img="bowl.jpg")); print(rows[-1], flush=True)
    F.write_text(json.dumps(rows, indent=0)); C.ready(); C.safe_home()


def fit(save):
    from scipy.optimize import least_squares
    rows = json.loads(F.read_text()); runs = sorted({r["run"] for r in rows if "run" in r}); cam = C.CAM["top"]; obs = []
    for r in rows:
        guess = r["pose"][:2] if "pose" in r else centre(r, 0)
        near = g.project(g.cube_corners(*guess, 0, C.SIZE, r["z"]), **cam)[4:].mean(0)
        fs = [f for f in faces(cv2.imread(str(D / r["img"])), r["color"]) if np.hypot(*(f[0].mean(0) - near)) < 60 and f[1] > 0.7]   # 0.85 kept half the views and fitted them too well
        if fs:
            i = 6 + runs.index(r["run"]) if "run" in r else None
            obs.append(((lambda p, r=r: r["pose"]) if i is None else (lambda p, r=r, i=i: (*centre(r, p[i]), r["yaw"])), r["z"], fs[0], r["color"] + (" wrist" if i is None else " arm")))
    # Only where the camera is and points: the lens (f, k1, centre) does not drift.
    camera = lambda p: dict(cam, rvec=np.asarray(cam["rvec"]) + p[:3], t=np.asarray(cam["t"]) + p[3:6])
    def res(p, obs):
        return np.concatenate([(P - order(P, q)).ravel() * s ** 2 for pose, z, (q, s), _ in obs for P in [g.project(g.cube_corners(*pose(p), C.SIZE, z), **camera(p))[TOP4]]])
    x0 = np.zeros(6 + len(runs))
    solve = lambda obs: least_squares(lambda p: np.r_[res(p, obs), p[:3] / 0.03, p[3:6] / 1.5, p[6:] / 1.0], x0, loss="soft_l1", f_scale=2,
                                      x_scale=np.r_[[.01] * 3, [1] * 3, np.ones(len(runs))]).x
    off = lambda p, k, pose, z, q: np.array(g.face_pose(q[0], k, C.SIZE, z)[:2]) - pose(p)[:2]
    p = solve(obs); new = camera(p); print("turned", np.degrees(p[:3]).round(2), "deg, moved", p[3:6].round(2), "cm; cube sat", p[6:].round(2), "cm along the finger"); tot = []
    for i, (pose, z, q, name) in enumerate(obs):
        c = pose(p); o = solve(obs[:i] + obs[i + 1:]); a, b, h = off(p, cam, pose, z, q), off(p, new, pose, z, q), off(o, camera(o), pose, z, q)
        tot.append([np.hypot(*k) for k in (a, b, h)]); print(f"{name:13s} at {c[0]:5.1f} {c[1]:6.1f}   before {a.round(2)}   after {b.round(2)}   left out {h.round(2)}")
    print("mean error cm: before %.2f, after %.2f, on a point left out of the fit %.2f" % tuple(np.mean(tot, 0)))
    if save:
        g.save(top={k: (list(map(float, a)) if np.ndim(a) else float(a)) for k, a in new.items()}); print("saved")


if __name__ == "__main__":
    if sys.argv[1] == "collect":
        collect(sys.argv[2], [tuple(map(float, a.split(","))) for a in sys.argv[3:]] or GRID)
    elif sys.argv[1] == "fit":
        fit("--save" in sys.argv)
    elif sys.argv[1] == "new" and F.exists():
        F.rename(F.with_name(f"top_calib_{time.strftime('%m%d_%H%M%S')}.json"))
