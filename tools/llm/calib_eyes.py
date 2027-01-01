"""Match the head camera, the wrist cameras and the arms to each other. The lid of the shape box is the target: its size is known (shapes.py).

    python tools/llm/calib_eyes.py take left X Y        pictures of the lid from all around; X Y: about its middle, in that arm's numbers
    python tools/llm/calib_eyes.py fit left HEIGHT      HEIGHT: cm from the table to the lid's top; prints the new numbers, writes nothing
"""
import json
import sys
import time

import cv2
import numpy as np

from scipy.optimize import least_squares

import arm_server
import eyes
import hand
import head
import shapes
import table

NAMES = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")


def take(arm, x, y, n=16, low=8.2):
    """The fingers stay `low` cm and more above the table (the tip; their ends are 1.3 lower): over the box with its lid on, too."""
    d = hand.PICS / f"calib_{arm}"; d.mkdir(exist_ok=True); [p.unlink() for p in d.glob("*")]; hand.arm.ARM = arm; table.use(eyes.ROBOT[arm]); roll = table.M["hand"]["roll"]; rng = np.random.default_rng(3); want = []
    im, z = eyes.shots(); cv2.imwrite(str(d / "head.jpg"), im); np.save(d / "head.npy", z)
    for _ in range(3000):
        if len(want) == n:
            break
        p = [x + rng.uniform(-8, 3), y + rng.uniform(-7, 7), table.M["z"] + rng.uniform(low, low + 3.5)]; yaw, lean = rng.uniform(40, 170), float(rng.choice([0, 0, 12, 24])); q, _ = arm_server.ik_fast(*p, yaw, (lean,))
        if q is not None and roll[0] + 2 < q[4] < roll[1] - 2:
            want.append((*p, yaw, lean))
    want.sort(key=lambda w: w[1]); rows = []; hand.leave(low + 1)
    for i, (a, b, c, yaw, lean) in enumerate(want):
        if hand.cmd(f"tip x={a:.2f} y={b:.2f} z={c:.2f} yaw={yaw:.1f} speed=60 trims=0 lean={lean:.0f}", False)["result"] != "ok":
            continue
        time.sleep(.5); r = hand.send("state"); (d / f"{i:02d}.jpg").write_bytes(hand.frame("wrist")); rows.append({"i": i, "q": [r["joints"][k] for k in NAMES]})
    (d / "rows.json").write_text(json.dumps(rows)); hand.home(); print(len(rows), "pictures in", d)

# ---- the lid in a picture: where its holes end and where it ends itself ----

def dense(poly, step=.12):
    """Points along an outline."""
    out = [a + (b - a) * np.arange(0, 1, step / max(np.hypot(*(b - a)), step))[:, None] for a, b in zip(poly, np.roll(poly, -1, 0))]; return np.vstack(out)


HOLES = [dense(p) for _, p in shapes.holes(False)]; RIM = dense(shapes.SQUARE)


def laid(P, v, z):
    """Points of the lid, seen from above, where it lies: v = x, y, angle; z(xy) its height."""
    q = shapes.move(P * (1, -1), v); return np.c_[q, z(q)]


def border(v, top, project, thick=shapes.LID):
    """What of the outlines the camera can see, as points of the lid (n, 3: x, y, 0 upper side or 1 lower side): through a hole the table shows only
    where the upper and the lower outline both leave it free; outside, the lid covers what either covers."""
    low = lambda q: top(q) - thick; out = []
    for P, hole in [(h, True) for h in HOLES] + [(RIM, False)]:
        a, b = (project(laid(P, v, z)).astype(np.float32) for z in (top, low))
        for k, (me, other) in enumerate(((a, b), (b, a))):
            d = np.array([cv2.pointPolygonTest(other, (float(x), float(y)), False) for x, y in me]); out.append(np.c_[P, np.full(len(P), k)][(d >= 0) if hole else (d <= 0)])
    return np.vstack(out)


def edges(im, hide=None, shut=False):
    """How far every pixel is from the nearest place where black meets white; shut: also where the black lid meets its black holes (no white table under them)."""
    if shut:
        g = np.log(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32) + 6); g = cv2.GaussianBlur(cv2.medianBlur(cv2.normalize(g, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8), 9), (0, 0), 1.5); e = (cv2.Canny(cv2.bilateralFilter(g, 11, 40, 9), 18, 45, L2gradient=True) > 0).astype(np.uint8)
        if hide is not None:
            e[hide] = 0
        return cv2.distanceTransform(1 - e, cv2.DIST_L2, 5)
    g = cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (3, 3), 0); w = (g > 95).astype(np.uint8); w = cv2.morphologyEx(w, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)); e = cv2.morphologyEx(w, cv2.MORPH_GRADIENT, np.ones((2, 2), np.uint8))
    if hide is not None:
        e[hide] = 0
    return cv2.distanceTransform(1 - e, cv2.DIST_L2, 5)


def fingers():
    """How far every pixel of a wrist picture is from the fingers, closed or open."""
    hide = np.zeros((480, 640), np.uint8); cv2.fillPoly(hide, [np.array([[40, 480], [150, 340], [225, 305], [330, 305], [400, 380], [450, 480]])], 1); return cv2.distanceTransform(1 - hide, cv2.DIST_L2, 5)


def read(D, p):
    return cv2.remap(D, p[:, 0].astype(np.float32).reshape(-1, 1), p[:, 1].astype(np.float32).reshape(-1, 1), cv2.INTER_LINEAR, borderValue=0).ravel()


def wrist(c, T, P):
    """table.project with one more term for the lens."""
    q = (P - T[:3, 3] * 100) @ T[:3, :3] @ cv2.Rodrigues(c[:3])[0].T + c[3:6]; u = q[:, :2] / np.maximum(q[:, 2:3], 2.); r = np.minimum((u ** 2).sum(1, keepdims=True), 1.2); return u * (1 + c[7] * r + c[8] * r ** 2) * c[6] * 100 + (320, 240)


def place(arm):
    """The folder with the pictures of this arm."""
    d = hand.PICS.parent / eyes.ROBOT[arm] / f"calib_{arm}"; return d if d.exists() else hand.PICS / f"calib_{arm}"


def fit(arm, height):
    from so101_kinematics import RobotKinematics
    d = place(arm); table.use(eyes.ROBOT[arm]); w = table.M["wrist"]; kin = RobotKinematics(); V = []; far = fingers()
    for r in json.loads((d / "rows.json").read_text()):
        im = cv2.imread(str(d / f"{r['i']:02d}.jpg")); V.append((r["i"], im, edges(im, far < 1, height > 2), np.array(r["q"][:5])))
    # the lid as the head camera sees it
    im, z = cv2.imread(str(d / "head.jpg")), np.load(d / "head.npy"); N, x, y, A = eyes.plane(z); _, _, up, tilt = head.table(z)
    from_head = lambda P: eyes.lens(A + P[:, :1] * x + P[:, 1:2] * y + P[:, 2:] * N)
    # v of the lid, height and slope of its upper side, camera
    at = json.loads((d / "start.json").read_text()); w = {**w, **at.get("wrist", {})}; p = np.r_[at["arm"], table.M["z"] + height + at.get("up", 0), 0, 0, w["rvec"], w["t"], w["f"] / 100, w["k1"], w.get("k2", 0.), at.get("joints", (0, 0, 0))]; top = lambda p: lambda q: p[3] + (q - p[:2]) @ p[4:6]

    size = np.r_[1, 1, 3, .5, .03, .03, [.05] * 3, [.3] * 3, .1, .1, .1, 1, 1, 1]; low = lambda b: b[:, 2:] * (0, 0, shapes.LID)
    stand = lambda p, q: kin.forward_kinematics(q + np.r_[0, p[15:18], 0])      # the joints' zeros are not quite where the arm thinks
    spots = lambda p, q, b: wrist(p[6:15], stand(p, q), laid(b[:, :2], p[:3], top(p)) - low(b))

    def misses(p, B, cap):                                 # which points count is settled before: else it wins by pushing them out of the picture
        return [np.minimum(read(D, np.clip(q := spots(p, T, b), 2, (637, 477))) + np.abs(q - np.clip(q, 2, (637, 477))).sum(1), cap) for (_, _, D, T), b in zip(V, B)]
    for cap in (60, 60, 40, 25, 12, 8, 5, 5, 5):
        B = []
        for _, _, _, T in V:
            b = border(p[:3], top(p), lambda P: wrist(p[6:15], stand(p, T), P))[::3]; q = spots(p, T, b); ok = (q > 4).all(1) & (q < (635, 475)).all(1); B.append(b[ok & (read(far, q) > 6)])
        o = p.copy(); s = least_squares(lambda d: np.r_[np.concatenate(misses(o + (d - 1) * size, B, cap)) / 2, (d[4:6] - 1) * 1e3, (d[14] - 1) * 1e3, (d[15:] - 1) * .5], np.ones(18), bounds=(-4, 6), diff_step=.01, loss="soft_l1", max_nfev=30); p = o + (s.x - 1) * size
        m = misses(p, B, cap); print(cap, "px off", round(float(np.mean(np.concatenate(m))), 2), len(np.concatenate(m)), "points", flush=True)
    im, D = cv2.imread(str(d / "head.jpg")), None; D = edges(im)
    # the same lid in the head camera's picture: both together say how the head's numbers turn into the arm's
    g, hs = np.r_[at["head"], height], np.r_[1, 1, 3, .2]; seen = lambda g, b: from_head(laid(b[:, :2], g[:3], lambda q: np.full(len(q), g[3])) - low(b))
    for cap in (40, 25, 12, 6, 4, 4) if height < 2 else (4,):      # shut, `head` in start.json comes from square.py (the whole box's outline) and is better
        if height > 2:
            b = border(g[:3], lambda q: np.full(len(q), g[3]), from_head); break
        b = border(g[:3], lambda q: np.full(len(q), g[3]), from_head); near = read(D, seen(g, b)); b = b[near < max(cap, 6)]; o = g.copy()
        g = o + (least_squares(lambda d: np.r_[np.minimum(read(D, seen(o + (d - 1) * hs, b)), cap), (d[3] - 1) * 9], np.ones(4), diff_step=.01, loss="soft_l1").x - 1) * hs
    for q in seen(g, b):
        cv2.circle(im, tuple(int(k) for k in q.round()), 1, (0, 255, 0), -1)
    cv2.imwrite(str(d / "seen_head.jpg"), im); turn = p[2] - g[2]; a = np.radians(turn); off = p[:2] - np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) @ g[:2]
    print("lid for the head", g.round(3), "px off", read(D, seen(g, b)).mean().round(2), len(b)); print("head_to_arm", json.dumps({"turn": round(turn, 2), "at": off.round(2).tolist(), "short": 0., "up": round(up, 2), "tilt": round(tilt, 2)}))
    zero = np.add(table.M["hand"].get("zero", (0, 0, 0)) if "zero" not in at else at["zero"], p[15:18]).round(2).tolist()
    new = {"zero": zero, "z": round(p[3] - height, 2), "wrist": {"rvec": p[6:9].round(5).tolist(), "t": p[9:12].round(4).tolist(), "f": round(p[12] * 100, 2), "k1": round(p[13], 4)},
           "head_to_arm": {"turn": round(turn, 2), "at": off.round(2).tolist(), "short": 0.0, "up": round(up, 2), "tilt": round(tilt, 2)}}; (d / "new.json").write_text(json.dumps(new))
    np.set_printoptions(precision=3, suppress=True); print("per picture", {v[0]: round(float(k.mean()), 1) for v, k in zip(V, m)}); print("lid", p[:3], "upper side", p[3], "slope", p[4:6]); print("camera", p[6:15], "joints off", p[15:])
    for (i, im, D, T), b in zip(V, B):
        for q in spots(p, T, b):
            if abs(q).max() < 999:
                cv2.circle(im, tuple(int(k) for k in q.round()), 1, (0, 255, 0) if i % 2 else (0, 200, 255), -1)
        (d / "seen").mkdir(exist_ok=True); cv2.imwrite(str(d / "seen" / f"{i:02d}.jpg"), im)
    (d / "fit.json").write_text(json.dumps({"p": p.tolist(), "height": height, "head": g.tolist(), "turn": turn, "at": off.tolist()}))



def save(arm):
    """The numbers of the last fit into robots/<robot>.json. The arm server has to be started again with them."""
    import re
    f = head.ROOT / "robots" / f"{eyes.ROBOT[arm]}.json"; s = f.read_bytes().decode("utf-8"); new = json.loads((place(arm) / "new.json").read_text())

    def put(pattern, text):
        nonlocal s
        s, n = re.subn(pattern, lambda m: m[1] + text, s, count=1); assert n == 1, pattern
    put(r'("table": \{"at": \[[^]]*\], "z": )[-\d.]+', str(new["z"])); put(r'("z": [-\d.]+, "tilt": )\[[^]]*\]', "[0, 0]"); put(r'("wrist": )\{"rvec"[^}]*\}', json.dumps(new["wrist"])); put(r'("head_to_arm": )\{[^}]*\}', json.dumps(new["head_to_arm"]))
    s = re.sub(r', "zero": \[[^]]*\]', "", s); put(r'("hand": .*"empty": [\d.]+)', f', "zero": {json.dumps(new["zero"])}'); json.loads(s); f.write_bytes(s.encode("utf-8")); print(new)


if __name__ == "__main__":
    what, arm, *a = sys.argv[1:]
    {"take": take, "fit": fit, "save": save}[what](arm, *map(float, a))
