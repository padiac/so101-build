r"""Dry run of the shape box (bot shapes) without arm or cameras: drawn depth pictures, drawn wrist pictures, a made-up arm.

    python tools/llm/shapes_test.py eyes [n]     how far off lid and pieces are read, random tables n, n+1, n+2
    python tools/llm/shapes_test.py run [seed] [box] [folder for the pictures]   the whole skill with errors put in on purpose; how far each piece ends from its hole;
                                                 box: the lid on its box; tight: pieces may stand close to it

It shows whether the code holds together, not whether the arm can do it: light, shadows and slipping are not in it.
"""
import json
import sys
import threading
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "kinematics")]
import arm_server as A  # noqa: E402
import cart_arm_skills as K  # noqa: E402
import head  # noqa: E402
import shapes as S  # noqa: E402
import table  # noqa: E402

ROBOT, CELL = "cart_arm", .04
head.match = lambda robot: {"turn": -84.15, "at": [8.29, -11.98], "short": 1.98, "up": 37.04, "tilt": 48.01}      # the made-up table is laid out for this camera


class World:
    """lid (x, y, angle, flip) and pieces {kind: pose} in the arm's numbers on the table; one may be in the hand."""
    def __init__(self, seed, near=True, up=S.LID, room=11.5):
        r = self.rng = np.random.default_rng(seed); table.use(ROBOT); self.c = head.match(ROBOT)
        self.lid = (27 + r.uniform(-1, 1), -6 + r.uniform(-2, 1), r.uniform(-180, 180) if not near else r.uniform(-12, 12) + 90 * r.integers(4), bool(r.integers(2)), up); self.pieces = {}
        for i in range(100000):
            if len(self.pieces) == 3:
                break
            if i % 200 == 199:                             # no room left: start again
                self.pieces = {}
            p = (r.uniform(17, 29), r.uniform(3, 15), r.uniform(-180, 180))
            if np.abs(S.back([p[:2]], self.lid)).max() > room and all(np.hypot(p[0] - o[0], p[1] - o[1]) > 6.5 for o in self.pieces.values()):
                self.pieces[list(S.KINDS)[len(self.pieces)]] = p
        self.hand = None; self.grip = None; self.drawn = {}; self.up = dict.fromkeys(S.KINDS, 0.)

    def maps(self, P, only=None):
        """Height and paint of whatever is at the places P (x, y), looked up in a drawn map."""
        key = only, self.hand, str(self.pieces), str(self.up)
        if key not in self.drawn:
            g = np.arange(0, 40, CELL); X = np.dstack(np.meshgrid(g, g - 20)).reshape(-1, 2); self.drawn[key] = [k.reshape(len(g), -1) for k in self.draw(X, only)]
        i, j = ((P + [0, 20]) / CELL).round().astype(int).clip(0, int(40 / CELL) - 1).T; return [k[j, i] for k in self.drawn[key]]

    def draw(self, P, only):
        h, a = np.zeros(len(P)), np.full(len(P), 195.)
        if only is None:
            p = S.back(P, self.lid); m = np.abs(p).max(1) < 7.5
            box = m.copy()
            for _, o in S.holes(self.lid[3]):
                m[m] &= ~S.inside(p[m], o)
            if self.lid[4] > 2:                            # on its box: black down in the holes too
                h[box], a[box] = .4, 25
            h[m], a[m] = self.lid[4], 45
        for k, q in self.pieces.items():
            if (k == self.hand) if only is None else k != only:
                continue
            n = np.hypot(*(P - q[:2]).T) < 4.5; f = np.zeros(len(P), bool); f[n] = S.inside(S.back(P[n], q), S.KINDS[k][0]); t = np.hypot(*(P - S.knob(k, q)).T) < S.KNOB
            up = self.up[k] if only is None else 0; h[f], a[f] = S.FOOT + up, 225; h[t], a[t] = S.TOP + up, 225
        return h, a

    def depth(self):
        """The head camera's picture, cm, with noise."""
        c = self.c; t = np.radians(c["tilt"]); u, v = np.meshgrid(np.arange(0, head.W, 2), np.arange(0, head.H, 2)); d = np.dstack([(u - head.W / 2) / head.FX, (v - head.H / 2) / head.FY, np.ones(u.shape)])
        d = d @ np.array([[1, 0, 0], [0, -np.sin(t), -np.cos(t)], [0, np.cos(t), -np.sin(t)]]); d = d.reshape(-1, 3); far = c["up"] / np.maximum(-d[:, 2], .05); out = far.copy(); todo = np.ones(len(d), bool)
        for z in np.arange(8.6, 0, -.1):                   # rays go down through the heights; back to the arm's numbers for the maps
            s = (c["up"] - z) / np.maximum(-d[todo, 2], .05); P = self.to_arm(d[todo, :2] * s[:, None]); hit = np.zeros(len(P), bool); n = np.abs(P - [25, 1]).max(1) < 18; hit[n] = self.maps(P[n])[0] >= z
            i = np.flatnonzero(todo)[hit]; out[i] = s[hit]; todo[i] = False
        z = cv2.resize(out.reshape(u.shape).astype(np.float32), (head.W, head.H), interpolation=cv2.INTER_NEAREST); z[z > 250] = np.nan
        z = cv2.GaussianBlur(z, (5, 5), 0) + cv2.resize(self.rng.normal(0, .12, (head.H // 8, head.W // 8)).astype(np.float32), (head.W, head.H)); return np.round(z, 1)

    def march(self, o, d, only):
        """Rays from o along d (n, 3), down through the heights: paint and distance. Upright walls are darker."""
        im, far = np.zeros(len(d)), np.full(len(d), 1e9); i = np.flatnonzero(d[:, 2] < -.05)
        for z in np.arange(8.6 if only is None else S.TOP, 0 if only is None else .01, -.05).tolist() + ([0.] if only is None else []):
            s = (z - o[2]) / d[i, 2]; h, a = self.maps(o[:2] + d[i, :2] * s[:, None], only); hit = (h >= z) & (s > 0) & ((a > 0) if only is None else (h > 0))
            im[i[hit]] = np.where(z > h[hit] - .1, a[hit], a[hit] * .7); far[i[hit]] = s[hit]; i = i[~hit]
        return im, far

    def to_arm(self, p):
        c = self.c; a = np.radians(c["turn"]); q = p @ [[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]] + c["at"] - [3.9, 0]
        return q * (1 - c["short"] / np.linalg.norm(q, axis=1, keepdims=True)) + [3.9, 0]

    def picture(self, T, T0=None):
        """The wrist camera's picture from gripper pose T, half size and blown up."""
        w = table.M["wrist"]; R = cv2.Rodrigues(np.asarray(w["rvec"], float))[0]; u, v = np.meshgrid(np.arange(1, 640, 2), np.arange(1, 480, 2)); d = np.c_[u.ravel() - 320, v.ravel() - 240] / w["f"]; x = d.copy()
        for _ in range(20):
            x = d / (1 + w["k1"] * (x ** 2).sum(1, keepdims=True))
        o = T[:3, :3] @ (-R.T @ np.asarray(w["t"], float)) + T[:3, 3] * 100; r = np.c_[x, np.ones(len(x))] @ R @ T[:3, :3].T
        im, far = self.march(table.flat(o), table.flat(o + r) - table.flat(o), None)
        if self.hand:                                      # what the hand holds, seen as it lay on the table
            B, b = self.grip[:3, :3] @ T[:3, :3].T, self.grip[:3, 3] * 100; k = table.flat(B @ (o - T[:3, 3] * 100) + b)
            a, s = self.march(k, table.flat((r + o - T[:3, 3] * 100) @ B.T + b) - k, self.hand); im = np.where((s < far) & (a > 0), a, im)
        im = cv2.resize(im.reshape(240, 320).astype(np.float32), (640, 480))
        for f in ([[60, 480], [215, 335], [235, 345], [215, 480]], [[560, 480], [515, 340], [500, 350], [505, 480]]):
            cv2.fillPoly(im, [np.array(f)], 25)
        im = cv2.GaussianBlur(im, (3, 3), 0) + self.rng.normal(0, 4, im.shape); return cv2.cvtColor(im.clip(0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def off(kind, a, b):
    s = S.KINDS[kind][2]; return round(float(np.hypot(a[0] - b[0], a[1] - b[1])), 2), round(abs(float(S.near_turn(a[2] - b[2], s))), 1) if s > 1 else 0.


def eyes(n):
    for seed in range(n, n + 3):
        w = World(seed, False); s = S.scene(ROBOT, w.depth()); lid = s["lid"]
        print("lid", "NOT SEEN" if not lid else (round(float(np.hypot(lid[0] - w.lid[0], lid[1] - w.lid[1])), 2), round(abs(float(S.near_turn(lid[2] - w.lid[2], 360))), 1), "side ok" if lid[3] == w.lid[3] else "WRONG SIDE"),
              *[(k, off(k, p, w.pieces[k])) for k, p, _ in s["pieces"]], *(["missing " + str(set(w.pieces) - {p[0] for p in s["pieces"]})] if len(s["pieces"]) < 3 else []))


def run(seed, box=False, out=None, room=11.5, kinds=(), on=False):
    """The arm stops up to 4 mm beside, the piece slips in the fingers, the head camera is matched 4 mm wrong.
    kinds: only these pieces; on: the first of them lies on the box, half over its hole, as after a miss."""
    w = World(seed, up=S.BOXED if box else S.LID, room=room)
    if on:
        h = S.hole_pose(w.lid, kinds[0]); c0 = np.array(w.lid[:2]) - h[:2]; w.pieces[kinds[0]] = (*(np.array(h[:2]) - c0 / np.linalg.norm(c0) * 2.2), h[2] + 15); w.up[kinds[0]] = w.lid[4]
    r = w.rng; q = np.array([20., -99, 94, 77, -87, 1.7]); bias = r.uniform(-.4, .4, 2); true = {"q": q}; n = [0]
    c = dict(w.c); real = head.match; lie = {**c, "at": [c["at"][0] + r.uniform(-.4, .4), c["at"][1] + r.uniform(-.4, .4)]}; head.match = lambda robot: lie; head.snap = lambda robot, n=6: w.depth() if threading.current_thread() is threading.main_thread() else None

    def send(t):
        q = true["q"]; res = "ok"; p, *kv = t.split(); b = {k: float(v) for k, v in (z.split("=") for z in kv)}
        if p == "joints":
            q = q.copy(); q[:] = [b.get(j, x) for j, x in zip(A.NAMES, q)]
        if p == "tip":
            ground = table.on_table([[b["x"], b["y"], 2.3 + max([w.up[k] for k in w.pieces if np.hypot(*(S.knob(k, w.pieces[k]) - table.flat([b["x"], b["y"], b["z"]])[:2])) < 3.5], default=0)]])[0][2] if not w.hand else -3.4      # the fingertips meet the foot of the piece
            s, _ = A.ik(b["x"] + bias[0], b["y"] + bias[1], max(b["z"] + .3, ground), b["yaw"], q, *([(b["lean"],)] if "lean" in b else [])); res = "ok" if s is not None else "REFUSED out of reach"
            q = q if s is None else np.r_[s, q[5]]; print("  ", t, "->", res, end="")
            if w.hand:
                f = foot(A.tip(q)); d = f[2] - table.on_table([[*f[:2], 0]])[0][2]; hole = S.hole_pose(w.lid, w.hand); fits = clear(w.hand, f)
                print(f"   foot {d:.1f} above, {off(w.hand, (*f[:2], f[3]), hole)} from the hole", end="")
                if d < w.lid[4] and not fits and np.abs(S.back([f[:2]], w.lid)).max() < 9:      # stands on the lid
                    s, _ = A.ik(b["x"] + bias[0], b["y"] + bias[1], max(b["z"], -3.1) + .3 + w.lid[4] - d, b["yaw"], q); q = np.r_[s, q[5]]; print("   STANDS ON THE LID", end="")
            if s is not None and (d := table.flat(A.tip(q)[:3, 3] * 100))[2] - 1.3 < w.lid[4] and b["yaw"] is not None:      # finger ends below the lid's upper side
                y = np.radians(b["yaw"]); u = np.array([np.cos(y), np.sin(y)]); g = 2.3 + (q[5] - 8.2) * .234
                if not w.hand and np.abs(S.back([d[:2] + k * u for k in (0, 1.6, -g, -g - 1.6)], w.lid)).max(1).min() < 7.5:
                    print("   A FINGER IS OVER THE BOX", end="")
            print()
        if p == "grip":
            q = q.copy()
            if "soft" in b:
                T = A.tip(q); f = table.flat(T[:3, 3] * 100); near = min(w.pieces, key=lambda k: np.hypot(*(S.knob(k, w.pieces[k]) - f[:2]))); k = S.knob(near, w.pieces[near]); q[5] = 1.7
                yaw = np.arctan2(T[1, 0], T[0, 0]); u = np.array([np.cos(yaw), np.sin(yaw)]); d = k - f[:2]; along, side = d @ u, d @ [-u[1], u[0]]
                print(f"   grips {near}: knob {along:.2f} along, {side:.2f} beside")
                if -4 < along < 0 and abs(side) < .9:
                    turn = r.uniform(-7, 7); m = u * (-S.KNOB - .03 - along); p0 = w.pieces[near]; k2 = k + m; p1 = (*p0[:2], p0[2] + turn); w.pieces[near] = (*(k2 - (S.knob(near, p1) - p1[:2])), p1[2]); T = T.copy(); T[:3, 3] -= (table.on_table([[0, 0, w.up[near]]])[0] - table.on_table([[0, 0, 0]])[0]) / 100; w.up[near] = 0.; w.hand, w.grip, q[5] = near, T, 10.5
            else:
                q[5] = b["pos"]
                if w.hand:
                    f = foot(A.tip(q)); d = f[2] - table.on_table([[*f[:2], 0]])[0][2]; fits = clear(w.hand, f); w.pieces[w.hand] = f[0], f[1], f[3]; w.up[w.hand] = 0. if fits else w.lid[4]
                    print("   lets go of", w.hand, "IN" if fits else "ON THE RIM"); w.hand = None
        true["q"] = q; T = A.tip(q); return dict(result=res, robot=ROBOT, joints=dict(zip(A.NAMES, q)), gripper=q[5], load=18, tip_cm=list(np.round(T[:3, 3] * 100, 1)))

    def lifted(T, k, P):
        return S.held(w.hand, w.pieces[w.hand], w.grip, T)(np.atleast_2d(P), k)

    def ang(T):
        a, b = table.flat(lifted(T, 0, [[0, 0], [1, 0]])); return float(np.degrees(np.arctan2(*(b - a)[1::-1])))

    def foot(T):
        """Where the held foot is over the table: x, y, angle; its height is in the arm's frame."""
        p = lifted(T, 0, [[0, 0]])[0]; f = table.flat(p); return Foot((f[0], f[1], p[2], ang(T)))

    def clear(kind, f):
        h = S.hole_pose(w.lid, kind); return bool(S.inside(S.back(S.move(S.KINDS[kind][0], (f[0], f[1], f[3])), h), S.KINDS[kind][1]).all())

    def shoot(camera):
        n[0] += 1; im = w.picture(A.tip(true["q"])); out and cv2.imwrite(str(out / f"{seed}_{n[0]}.png"), im); return cv2.imencode(".jpg", im)[1].tobytes()
    K.send, K.frame, K.time.sleep = send, shoot, lambda s: None; K.PICS = out or Path(__import__("tempfile").mkdtemp()); log = {}
    try:
        print(K.shapes(log, *kinds))
    except K.Stop as x:
        print("STOP", x)
    finally:
        head.match = real
    for s in log["steps"]:
        print("  ", json.dumps({k: v for k, v in s.items() if k != "from"}, default=float)[:1500])
    print("  head camera at the end:", log.get("end"))
    print("seed", seed, {k: (*off(k, p, S.hole_pose(w.lid, k)), "in" if not w.up[k] and np.abs(S.back([p[:2]], w.lid)).max() < 7.5 else "NOT IN") for k, p in w.pieces.items()})


class Foot(tuple):
    """(x, y, height, angle)"""


if __name__ == "__main__":
    what, arg = (sys.argv[1:] + ["eyes", "3"])[:2] if len(sys.argv) > 2 else (sys.argv[1], "1")
    if what == "eyes":
        eyes(int(arg))
    elif what == "run":
        run(int(arg), "box" in sys.argv, next((Path(a) for a in sys.argv[3:] if a not in ("box", "tight", "on", *S.KINDS)), None), 9.7 if "tight" in sys.argv else 11.5, [k for k in S.KINDS if k in sys.argv], "on" in sys.argv)
