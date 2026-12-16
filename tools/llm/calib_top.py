"""Recalibrate the top camera without the wrist camera: the arm sets one cube
down at known places and photographs each.

    calib_top.py collect COLOR [x,y,yaw ...]     (add --top-only if the wrist camera is off)
    calib_top.py fit [--save]
"""
import json, shutil, sys
import cv2, numpy as np
import cubes as C, camgeom as g, vision as v
F = C.OUT / "top_truth.json"; D = C.OUT / "top_truth"; D.mkdir(exist_ok=True)
GRID = [(20, -8, 90), (20, -13, 60), (20, -17.5, 90), (25, -7.5, 120), (24.5, -12.5, 90), (24.5, -17.5, 60), (29.5, -7.5, 90), (34, -7.5, 110)]


def faces(im, c):
    reg = np.full(im.shape[:2], 255, np.uint8); reg[:75] = 0; reg[:, :130] = 0
    return v.top_faces(im, c, reg)


def centre(r, dn):
    u = C.unit(r["yaw"]); n = np.array([-u[1], u[0]]); return np.array(r["tip"][:2]) - C.HOLD * u + dn * n


def order(P, q):
    """Corners q in the order of the projected corners P (either winding)."""
    return min((np.roll(a, k, 0) for a in (q, q[::-1]) for k in range(4)), key=lambda a: ((a - P) ** 2).sum())


TOP4 = [4, 5, 7, 6]                                         # cube_corners: the upper face, going round

if __name__ == "__main__" and sys.argv[1] == "collect":
    color = sys.argv[2]; rows = json.loads(F.read_text()) if F.exists() else []
    grid = [tuple(map(float, a.split(","))) for a in sys.argv[3:] if "," in a] or GRID
    cubes = C.look_top(); C.ready(); src = cubes[color]["where"]; run = max([r["run"] for r in rows] + [0]) + 1; log = {}
    o = C.grasp_options(cubes[color], [p for k, p in cubes.items() if k != color and p["where"] == src])[0]
    if not C.pick(color, cubes, o["yaw"], log): sys.exit(f"grasp failed {log}")
    for x, y, yaw in grid:
        z0 = C.BOWL_Z if y > 0 else C.TABLE_Z; t = C.tip_for(x, y, yaw)
        if C.move(*t, 8, yaw, must=False)["result"] != "ok" or C.move(*t, z0 + 1.2, yaw, speed=35, trims=4, must=False)["result"] != "ok": print("skip", x, y); continue
        r = C.cmd("grip pos=22"); C.move(*t, 9, yaw); C.move(*((17, 11, 14, 90) if y < 0 else C.READY), must=False)
        C.cmd("snap top=1"); n = f"{run}_{len(rows)}.jpg"; shutil.copy(C.OUT / "top.jpg", D / n)
        rows.append(dict(run=run, tip=r["tip_cm"], yaw=r["yaw"], z=z0, color=color, img=n)); F.write_text(json.dumps(rows)); print((x, y), n, flush=True)
        C.move(*t, 8, yaw); C.move(*t, z0 + 1.0, yaw, speed=30, trims=3); got = C.cmd("grip pos=7")
        if got["gripper"] < C.HELD_MIN: print("lost it"); break
        C.move(*t, 8, yaw)
    C.cmd("home")
elif __name__ == "__main__" and sys.argv[1] == "fit":
    from scipy.optimize import least_squares
    rows = json.loads(F.read_text()); runs = sorted({r["run"] for r in rows}); cam = C.CAM["top"]; B, T = C.BOWL_Z, C.TABLE_Z
    # cubes the wrist camera measured on 2026-12-15, seen in surv/top.jpg
    W = {"red": (19.50, 11.84, 59.5, B), "yellow": (19.98, 7.39, 82.3, B), "green": (28.01, 13.14, 17.8, B), "purple": (24.10, 11.38, 11.8, B), "pink": (20.56, -15.49, 72.4, T), "blue": (29.67, -8.89, 63.6, T)}
    im = cv2.imread(str(C.OUT / "surv" / "top.jpg")); obs = [(lambda p, q=q: q[:3], q[3], faces(im, c)[0], c + " (wrist)") for c, q in W.items()]
    for r in rows:
        i = 12 + runs.index(r["run"]); near = g.project(g.cube_corners(*centre(r, 0), r["yaw"], C.SIZE, r["z"]), **cam)[4:].mean(0)
        fs = [f for f in faces(cv2.imread(str(D / r["img"])), r["color"]) if np.hypot(*(f[0].mean(0) - near)) < 40]
        if fs: obs.append((lambda p, r=r, i=i: (*centre(r, p[i]), r["yaw"]), r["z"], fs[0], r["img"]))
    camera = lambda p: dict(rvec=p[:3], t=p[3:6], f=p[6] * 100, k1=p[7], centre=(320 + 100 * p[8], 240 + 100 * p[9]))
    def res(p):
        out = []
        for pose, z, (q, s), _ in obs:
            P = g.project(g.cube_corners(*pose(p), C.SIZE, z), **camera(p))[TOP4]; out.append((P - order(P, q)).ravel() * s ** 4)
        return np.concatenate(out)
    best = None
    for f0 in (4.5, 6, 9):
        x0 = np.r_[cam["rvec"], cam["t"], f0, 0, 0, 0, 0, 0, np.zeros(len(runs))]; x0[5] *= f0 * 100 / cam["f"]
        r = least_squares(lambda p: np.r_[res(p), p[8:10] / .1, p[7] / .15, p[12:] / .5], x0, loss="soft_l1", f_scale=1.5, max_nfev=500)
        if best is None or r.cost < best.cost: best = r
    p = best.x; e = res(p).reshape(-1, 8); cm = []
    new = {k: (list(map(float, a)) if np.ndim(a) else float(a)) for k, a in camera(p).items()}
    print("f", round(new["f"]), "k1", round(new["k1"], 3), "centre", np.round(new["centre"]), "finger offsets", p[12:].round(2))
    for (pose, z, (q, s), name), ee in zip(obs, e):
        x, y, th = g.face_pose(q, new, C.SIZE, z); c = pose(p); print(f"{name:16s} at {c[0]:5.1f} {c[1]:6.1f}  px {np.sqrt((ee ** 2).mean()):4.1f}  off {np.hypot(x - c[0], y - c[1]):.2f} cm {abs((th - c[2] + 45) % 90 - 45):4.1f} deg  overlap {s:.2f}")
    if "--save" in sys.argv: g.save(top=new); print("saved")
