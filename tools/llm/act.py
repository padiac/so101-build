"""The whole robot at something upright: a switch, a button, a door, a drawer. Finds it, goes there, lines the hand up, pushes. Knows no object and no task.

    act.py look [WxH]              the head goes round once: pictures 0 to 5 (figures/llm/view.jpg shows them all); with a size in cm everything of
                                   that size gets a number and is remembered as thing1, thing2 ...
    act.py see PAN TILT            one picture that way (+ left, + down; 0 0 is straight ahead, 22 below level): picture 9
    act.py now                     head.jpg, left_wrist.jpg, right_wrist.jpg as they are, nothing moves
    act.py find NAME U,V [N] [WxH] what is at that pixel of picture N (default 9): its place, size and the way it faces, remembered as NAME; WxH:
                                   of several outlines there (button, frame, plate) the one nearest to this
    act.py go NAME [dry]           the cart to where the left arm can push it, square to it; dry: only the way
    act.py push NAME FROM TO [deep=5] [slide=2] [size=WxH] [at=U,V]
                                   the closed fingers touch it at FROM and slide, pushing, to TO, then push `deep` cm into it there. FROM, TO:
                                   RIGHT,DOWN in cm from its middle, the same twice: straight in. size: of the part pushed, when known exactly.
                                   at: a pixel of that part in the last hand.jpg, when the outline drawn there was the wrong one
    act.py hand NAME               only the hand before it, to look: figures/llm/hand.jpg
    act.py away                    back 25 cm from what the cart stands before

Several in one call are done one after the other, each in quotes, and that is faster: act.py "go lamp" "push lamp 0,0 0,2". Whatever happens, the
hand comes back from the wall and home at the end. After a push figures/llm/act.jpg shows hand and head camera before (above), pushing (middle) and after
(below); whether it did what was wanted, whoever looks at it decides. Things on a table: eyes.py, step.py. Driving to a spot of the floor: roam.py.

All is worked out before anything moves (the owner, 2026-12-31: not a look, a bit, a look, a bit). What was learned on light switches: a hand going
in and sideways at once hits the side of the thing, so first in line, then straight in; pushed harder the fingers run up the wall, so they
are led down as much; where they are is read from the picture, the arm's numbers were 2 cm wrong at the wall.
"""
import json
import re
import sys
import threading
import time

import cv2
import numpy as np
from scipy.optimize import least_squares

import eyes
import hand
import places
import reach
import roam
import table

FILE = roam.FILE.with_name("places.json"); OUT = roam.FILE.parent
ARM = "left"
TIP = (250, 322)                                           # where the finger ends are in the wrist picture, the hand shut
MORE = 1.6                                                 # cm the finger ends are farther from the camera than the joints say: standing on the wall they were 1.5 "before" it (2026-12-30)
CLEAR, ASIDE = 2., (.4, -.5)                               # cm: lined up this far before it; the right finger is the thick one: aimed so much to the right, and seen to stand so much left, the two are on it evenly (12 tries, 2026-12-30)
RISE = .5                                                  # cm the fingers run up the wall for every cm pushed harder: .9 with the hand askew; square to the wall that led them .3 to .4 too low, above and below (2026-12-31)
LOW, UP = 1.65, .8                                        # cm: from 7 cm away the hand comes to stand this much too low (34 times, +- .34), and touching, the fingers run up this much at once (10 times, +- .4; 2026-12-31): allowed for beforehand, each saves a move and a look
STANCE, BACK = (21., 14.), 26.                             # cm: where the thing is, ahead and left of the wheels, when the arm pushes: right before the arm's foot. At 15 left of it the fingers stood 35 degrees askew and slid off (the owner saw it, 2026-12-31); farther ahead the arm is nearly straight and too weak; first the cart stops BACK farther back
BASE = np.array([-9.8, 12.9, -35.2])                        # the left arm's foot from the wheels; its zero height from the head camera
WAY = [5.0, -48.0, -1.3, 49.3, -88.0]                      # joints: between home and a wall
NEAR, OVER = 7., 1.5                                      # cm: the hand first stands so far before the thing and, by its joints, so much over it: it hangs lower than they say, and the thing is then wholly in the wrist picture
SEED = [0, -15, -74, 83, -88]                              # joints near such a pose, to start reckoning from
NAMES = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll"]


def turned(v, deg):
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg)); return np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c, *v[2:]])


def known():
    return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}


def keep(P):
    FILE.write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf-8")


# ---- the wrist camera at a surface ----

class Wall:
    """Follows a surface by all that is to be seen on it; the thing on it is a rectangle, `corners` (undistorted) in the first picture, `size` in cm."""

    def __init__(self, ref, corners, size):
        self.sift = cv2.SIFT_create(4000, contrastThreshold=.02); self.k, self.d = self.find(ref); w, h = size[0] / 2, size[1] / 2
        self.px = np.float64(corners); self.last = None; self.cm = np.array([[-w, -h, 0], [w, -h, 0], [w, h, 0], [-w, h, 0]]); self.k, self.d = self.on(self.k, self.d, self.px); self.e = edges(ref)

    def on(self, k, d, px):
        """Only what is within 4 cm of the thing: beside a wall's corner the room behind it was followed instead, and the hand went 2 cm beside the button (2026-12-31)."""
        H = cv2.getPerspectiveTransform(np.float32(px).reshape(4, 2), np.float32(self.cm[:, :2])); q = cv2.perspectiveTransform(flat(k).reshape(-1, 1, 2), H).reshape(-1, 2); ok = (np.abs(q) < self.cm[2, :2] + 4).all(1); return k[ok], d[ok]

    def find(self, im):
        """What to follow; not the fingers, they go along with the camera."""
        m = np.full(im.shape[:2], 255, np.uint8); cv2.fillPoly(m, [np.array([[0, 479], [150, 340], [225, 300], [310, 285], [350, 350], [450, 479]])], 0)
        k, d = self.sift.detectAndCompute(cv2.createCLAHE(3, (8, 8)).apply(cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (0, 0), 1.5)), m); return np.array([p.pt for p in k]), d

    def corners(self, im):
        """The rectangle's corners in this picture (undistorted), how many points agreed. Compared with the first picture and with the last one
        it was found in, the better counts: in the dark from 6 cm to 2 cm in one go only 6 points agreed, between two near ones 60 to 260 (2026-12-31)."""
        k, d = self.find(im); best = None
        for k0, d0, px in [(self.k, self.d, self.px)] + ([self.last[:3]] if self.last else []):
            g = [a for a, b in cv2.BFMatcher().knnMatch(d0, d, k=2) if a.distance < .8 * b.distance]
            if len(g) < 12:
                continue
            H, ok = cv2.findHomography(flat(k0[[a.queryIdx for a in g]]), flat(k[[a.trainIdx for a in g]]), cv2.RANSAC, .006)
            if H is not None and ok.sum() >= 12 and (best is None or ok.sum() > best[1]):
                best = cv2.perspectiveTransform(px.reshape(-1, 1, 2), H), int(ok.sum())
        if not best:                                       # too smooth for points: by its edges
            for e0, px in [(self.e, self.px)] + ([self.last[3:1:-1]] if self.last else []):
                c = by_edges(e0, px, edges(im), self.cm)
                if c and (best is None or c[1] > best[1]):
                    best = c
        if best:
            self.last = *self.on(k, d, best[0]), best[0].reshape(4, 2), edges(im)
        return best

    def under(self, im):
        """Where on the surface the fingers stand, touching it: cm right and down of the thing's middle. By this picture alone."""
        if not (c := self.corners(im)):
            return None
        H = cv2.getPerspectiveTransform(np.float32(c[0]).reshape(4, 2), np.float32(self.cm[:, :2])); v = cv2.perspectiveTransform(np.float32(flat([TIP])).reshape(1, 1, 2), H).ravel(); return v if np.abs(v).max() < 6 + np.abs(self.cm).max() else None

    def see(self, im, T):
        """The thing's turn and middle in the arm's numbers: R (columns right, down, into the surface), o."""
        if not (c := self.corners(im)):
            return None
        _, r, t = cv2.solvePnP(self.cm, c[0], np.eye(3), None, flags=cv2.SOLVEPNP_IPPE); G, at = camera(T); return G @ cv2.Rodrigues(r)[0], G @ t.ravel() + at


def lens():
    w = table.M["wrist"]; return np.array([[w["f"], 0, 320], [0, w["f"], 240], [0, 0, 1.]]), np.array([w["k1"], 0, 0, 0.])


def edges(im):
    g = cv2.cvtColor(cv2.undistort(im, *lens()), cv2.COLOR_BGR2GRAY); g = cv2.GaussianBlur(cv2.createCLAHE(3, (8, 8)).apply(g), (0, 0), 2).astype(np.float32); return np.sqrt(np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)))


def by_edges(e0, px, e1, cm):
    """Where the thing with corners px (undistorted) in a picture with edges e0 is in the one with edges e1: first shifted and larger or smaller, then exactly.
    Its corners and how alike (0 to 100), or None. Without the fingers, and without what is more than 4 cm from it."""
    K, D = lens(); f = K[0, 0]; c0 = np.reshape(px, (4, 2)) * f + [320, 240]; free = np.ones((480, 640), np.uint8); cv2.fillPoly(free, [np.array([[0, 479], [150, 340], [225, 300], [310, 285], [350, 350], [450, 479]])], 0); free = cv2.undistort(free, K, D)
    def round_(c):                                         # the patch of surface that counts
        H = cv2.getPerspectiveTransform(np.float32(cm[:, :2]), np.float32(c)); a, b = cm[2, :2] + 4; m = np.zeros((480, 640), np.uint8); cv2.fillPoly(m, [cv2.perspectiveTransform(np.float32([[[-a, -b]], [[a, -b]], [[a, b]], [[-a, b]]]), H).round().astype(int)], 1); return m & free
    m0 = round_(c0); x, y, w, h = cv2.boundingRect(m0); q, pad, best = .25, 90, None; small = lambda a: cv2.copyMakeBorder(cv2.resize(a.astype(np.float32), None, fx=q, fy=q, interpolation=cv2.INTER_AREA), pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0); I, V = small(e1 * free), small(free)
    for s in np.exp(np.arange(-.28, 1.01, .07)):
        a = s * q; A = np.array([[a, 0, -x * a], [0, a, -y * a]]); wh = int(w * a), int(h * a)
        if wh[0] >= I.shape[1] or wh[1] >= I.shape[0]:
            continue
        t, k = cv2.warpAffine(e0, A, wh), cv2.warpAffine(m0.astype(np.float32), A, wh); by = lambda a, b: cv2.matchTemplate(a, b.astype(np.float32), cv2.TM_CCORR); n = by(V, k); part = n > .35 * k.sum(); n = np.maximum(n, 1)
        si, st = by(I, k), by(V, k * t); v = (by(I, k * t) - si * st / n) / np.sqrt(np.maximum((by(I * I, k) - si ** 2 / n) * (by(V, k * t * t) - st ** 2 / n), 1e-3)); v[~part] = -1; _, v, _, at = cv2.minMaxLoc(v)
        if best is None or v > best[0]:
            best = v, s, (np.array(at) - pad) / q
    if best is None or best[0] < .42:                      # right ones .47 to .66, wrong ones .34 and .35 (2026-12-31)
        return None
    v, s, o = best; c = (c0 - [x, y]) * s + o; W = np.array([[s, 0, o[0] - x * s], [0, s, o[1] - y * s], [0, 0, 1]])
    try:
        like, H = cv2.findTransformECC(e1, e0, np.linalg.inv(W).astype(np.float32), cv2.MOTION_HOMOGRAPHY, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 1e-3), round_(c), 5); fine = cv2.perspectiveTransform(np.float32(c0).reshape(-1, 1, 2), np.linalg.inv(H)).reshape(4, 2)
        if like > .4 and np.abs(fine - c).max() < 45:
            c, v = fine, max(like, v)
    except cv2.error:
        pass
    return ((c - [320, 240]) / f).reshape(-1, 1, 2), int(100 * v)


def flat(p):
    w = table.M["wrist"]; K = np.array([[w["f"], 0, 320], [0, w["f"], 240], [0, 0, 1.]]); return cv2.undistortPoints(np.asarray(p, float).reshape(-1, 1, 2), K, np.array([w["k1"], 0, 0, 0.])).reshape(-1, 2)


def camera(T):
    """The wrist camera in the arm's numbers: its axes, its place (cm)."""
    w = table.M["wrist"]; G = T[:3, :3] @ cv2.Rodrigues(np.asarray(w["rvec"], float))[0].T; return G, T[:3, 3] * 100 - G @ np.asarray(w["t"], float)


def part(im, T, o, into, size, at=None):
    """The thing of `size` cm at place o in the wrist picture (arm, cm), or what is at pixel `at`: its corners, undistorted, by SAM's outline laid on the surface, and its
    size: the one asked for is believed more than the arm's distance. The arm's numbers are some cm off, so it is looked for all over the picture."""
    G, c = camera(T); n, right, down = turned(np.array([1., 0, 0]), into), turned(np.array([0, -1., 0]), into), np.array([0, 0, -1.])
    L, S = eyes.ask(im, [[at]] if at is not None else [[(x, y)] for y in range(20, 480, 40) for x in range(20, 640, 40)]); L, S = L.flatten(0, 1), S.flatten(); M = L > 0; X, Y = M.any(1), M.any(2); size = np.array(size, float); out, seen = [], []
    a = [q.float().argmax(1).cpu().numpy() for q in (X, Y)]; b = [255 - q.flip(1).float().argmax(1).cpu().numpy() for q in (X, Y)]; S = S.tolist()
    for i in np.argsort(-np.array(S)):
        box = np.array([a[0][i], a[1][i], b[0][i], b[1][i]])
        if S[i] < .5 or min(box[:2]) < 2 or max(box[2:]) > 253 or min(box[2:] - box[:2]) < 8 or any(np.abs(box - q).max() < 3 for q in seen):      # cut off by the picture's edge
            continue
        seen.append(box); m = eyes.full(L[i], im.shape[:2]); v, u = np.nonzero(m); k = slice(None, None, max(len(u) // 3000, 1)); r = np.c_[flat(np.c_[u[k], v[k]]), np.ones(len(u[k]))] @ G.T
        if (r @ n).min() < .2:
            continue
        p = c + r * ((o - c) @ n / (r @ n))[:, None] - o; (a0, a1), (b0, b1) = (np.percentile(p @ q, (.7, 99.3)) for q in (right, down)); wh = np.array([a1 - a0, b1 - b0]); f = wh / size; mid = (a0 + a1) / 2 * right + (b0 + b1) / 2 * down
        P = np.array([o + x * right + y * down for x, y in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))]); q = (P - c) @ G; off = abs(np.log(f[0] / f[1])) * 2 + abs(np.log(f.prod())) / 2 + np.linalg.norm(mid) / 12 + (1 - S[i])      # its proportions are sure, how big and where it is less so
        out.append((off, q[:, :2] / q[:, 2:], wh, m, np.abs(np.log(f)).max()))
    fit = [k for k in out if k[4] < .35]
    if not fit and (at is None or not out):
        raise hand.Stop(f"the wrist camera sees nothing whole of {size.round(1).tolist()} cm; look at figures/llm/hand.jpg: give the size of a part that is wholly in it (size=WxH) or a pixel (at=U,V)")
    off, px, wh, m, _ = min(fit or out, key=lambda k: k[0]); v = im.copy(); cv2.drawContours(v, cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], -1, (0, 0, 255), 2); cv2.imwrite(str(OUT / "hand.jpg"), v); return px, size if fit else wh


def bright(im):
    """How light the wrist picture is, without the fingers."""
    return float(im[:200].mean()) + 1


def look():
    try:
        return hand.shot("press", .15)
    except hand.Stop:                                      # the camera misses a picture now and then (2026-12-30): once more, then it is the cable
        return hand.shot("press", 1.)


# ---- the head and the cart ----

def view(n, pan, tilt):
    roam.post("head", pan=float(pan), tilt=float(tilt)); im, z = roam.shots(); m = roam.Map(); np.savez(OUT / f"view_{n}.npz", im=im, z=z.astype(np.float32), pan=roam.PAN[0], tilt=roam.PAN[1], at=m.at); cv2.imwrite(str(OUT / f"view_{n}.jpg"), im); return im, z, m


def on_map(at, s):
    """What places.here says, for the map."""
    return {"at": [float(v) for v in [*(at[:2] + turned(s["at"][:2], at[2])), s["at"][2]]], "into": float(s["into"] + at[2]), "size": list(s["size"])}


def look_round(size):
    P = {k: v for k, v in known().items() if not re.fullmatch(r"thing\d+", k)}; n = 0; all_ = []
    for i, pan in enumerate((150, 90, 30, -30, -90, -150)):
        im, z, m = view(i, pan, -8); v = im.copy()
        for s in places.like(im, z, *roam.PAN, size) if size else []:
            p = on_map(m.at, s)
            if s["at"][0] ** 2 + s["at"][1] ** 2 > 300 ** 2:
                continue
            k = next((k for k, o in P.items() if np.hypot(*(np.array(p["at"]) - o["at"])[:2]) < 15), None)
            if k is None:
                n += 1; k = f"thing{n}"; P[k] = p; print(f"{k}: picture {i} at pixel {s['mid']}, {s['size'][0]} x {s['size'][1]} cm, {np.hypot(*s['at'][:2]):.0f} cm away", flush=True)
            cv2.drawContours(v, cv2.findContours(s["mask"].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], -1, (0, 0, 255), 3); cv2.putText(v, k, (s["mid"][0] - 60, max(s["mid"][1] - 90, 40)), 0, 1.4, (0, 0, 255), 4)
        cv2.putText(v, f"{i}", (20, 90), 0, 3, (0, 200, 0), 8); all_.append(cv2.resize(v, (800, 450)))
    cv2.imwrite(str(OUT / "view.jpg"), np.vstack([np.hstack(all_[:3]), np.hstack(all_[3:])])); keep(P); print(f"pictures 0 to 5 in {OUT / 'view.jpg'}, single ones in view_N.jpg")


def find(name, uv, n, size=None):
    d = np.load(OUT / f"view_{n}.npz"); im, z, pt = d["im"], d["z"], (float(d["pan"]), float(d["tilt"])); cloud = places.points(z, im.shape)
    all_ = [t for m, _ in eyes.outline(im, [uv]) if (t := places.here(im, z, *pt, m, cloud))]; s = min(all_, key=lambda t: np.abs(np.log(np.array(t["size"]) / size)).max()) if size and all_ else next(iter(all_), None)
    if s is None:
        raise hand.Stop(f"nothing upright with a clear outline and depth at {uv}")
    P = known(); P[name] = on_map(d["at"], s); keep(P); v = im.copy(); cv2.drawContours(v, cv2.findContours(s["mask"].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], -1, (0, 0, 255), 2); cv2.imwrite(str(OUT / "find.jpg"), v)
    print(f"{name}: {s['size'][0]} x {s['size'][1]} cm, {s['at'][0]:.0f} ahead, {s['at'][1]:.0f} left, faces {s['into']:+.0f} deg; outline in {OUT / 'find.jpg'}; others there: {[t['size'] for t in all_ if t is not s]}", flush=True)


class Robot:
    """One call of this program: where the cart is, and the hand while it is before something."""

    def __init__(self):
        self.m, self.P, self.n, self.t0, self.out, self.seen = roam.Map(), known(), 0, time.time(), None, None      # out: the way the wall lies while the hand is out; seen: (name, where it is from the cart as it stands now)
        hand.arm.ARM = ARM; table.use(reach.ROBOT[ARM]); threading.Thread(target=eyes.sam, daemon=True).start()      # 6 s to load: while the cart moves

    def say(self, *a):
        print(f"  {time.time() - self.t0:.0f} s,", *a, flush=True)

    def place(self, name):
        if name not in self.P:
            raise hand.Stop(f"no place {name}; known: {', '.join(self.P) or 'none'}")
        return self.P[name]

    def again(self, name):
        """The thing seen from here. It hangs where it hung: when it is not where it should be, the cart's own place is wrong and is put right."""
        p = self.place(name); d = turned(np.array(p["at"]) - [*self.m.at[:2], 0], -self.m.at[2]); n = d[:2] - roam.NECK; far = np.hypot(*n); pan = (np.degrees(np.arctan2(n[1], n[0])) - roam.YAW + 180) % 360 - 180
        roam.post("head", pan=float(np.clip(pan, -174, 159)), tilt=float(np.clip(-np.degrees(np.arctan2(d[2], far)) - roam.PITCH, -54, 60))); im, z = roam.shots(); s = places.like(im, z, *roam.PAN, p["size"], d)
        if not s:                                          # once more, looking closer
            im, z = roam.shots(); s = places.like(im, z, *roam.PAN, p["size"], d, 22)
        if not s:
            cv2.imwrite(str(OUT / "find.jpg"), im); raise hand.Stop(f"the head does not find {name} again: figures/llm/find.jpg")
        s = s[0]; a = p["into"] - s["into"]; was = self.m.at.copy(); self.m.at = np.r_[np.array(p["at"][:2]) - turned(np.array([*s["at"][:2], 0.]), a)[:2], a]; d = self.m.at - was; print(f"  {name} puts the cart right by {d[0]:+.1f} {d[1]:+.1f} cm, {(d[2] + 180) % 360 - 180:+.1f} deg", flush=True); self.m.sure = self.m.at.copy(); self.m.save(); self.seen = name, s; return s

    def drive(self, **k):
        was, self.seen = self.seen, None; r = roam.post("drive", **k); g = r["cart"]["gone"]; t = np.radians(self.m.at[2] + g["deg"] / 2); self.m.at += [g["m"] * 100 * np.cos(t), g["m"] * 100 * np.sin(t), g["deg"]]; self.m.save()
        if r["result"] != "ok":
            raise hand.Stop(f"drive {k}: {r['result']}")
        if was and abs(g["deg"]) < 5:                      # a short way straight on: where the thing is now is known. Nearer than 25 cm the depth camera sees only noise (2026-12-31)
            a = np.radians(g["deg"] / 2); d = was[1]["at"] - g["m"] * 100 * np.array([np.cos(a), np.sin(a), 0]); self.seen = was[0], {**was[1], "at": turned(d, -g["deg"]), "into": was[1]["into"] - g["deg"]}

    def away(self):
        self.home(); roam.eyes_front(); self.drive(m=-BACK / 100); self.say(f"backed off {BACK:.0f} cm, hand home")

    def go(self, name, dry=False):
        """To the stance before it. The wheels' reckoning is some degrees wrong after a few turns, so the place is put right by what is seen from there, and once more if it was far off sideways."""
        p = self.place(name); self.home()
        near = [q for q in self.P.values() if np.hypot(*(np.array(q["at"][:2]) - self.m.at[:2])) < 43 and abs((q["into"] - self.m.at[2] + 180) % 360 - 180) < 25]
        if near and not dry:                               # it stands close before something: turning needs room
            self.away()
        def stands():                                      # near enough to be only turned to it: for 8 cm it once went round in a circle, for 1 mm it gave up (2026-12-31)
            d = turned(np.array([*p["at"][:2], 0.]) - [*self.m.at[:2], 0.], -p["into"]); return 30 < d[0] < 75 and abs(d[1] - STANCE[1]) < 7
        for _ in range(3):
            if dry or not stands():
                goal = np.array(p["at"][:2]) - turned([STANCE[0] + BACK, STANCE[1]], p["into"]); print(f"at {self.m.at.round().tolist()}, to {goal.round().tolist()}, then {p['into'] % 360:.0f} deg", flush=True); im, z = roam.travel(self.m, 0, 0, dry, 8, goal, 6.); self.seen = None
                if dry:
                    self.m.picture(im, z); return
                if not stands():
                    raise hand.Stop("no way there")
            s = self.square(name)
            if abs(s["at"][1] - STANCE[1]) < 7:
                return self.close_in(name, s)
        raise hand.Stop("does not get in front of it")

    def square(self, name):
        """Straight to the surface, by what is seen from here."""
        for i in range(4):
            turn = (self.P[name]["into"] - self.m.at[2] + 180) % 360 - 180          # at first by the map; the last look has put it right
            if i and abs(turn) < 3:
                break
            if abs(turn) > 2:
                if i and s["at"][0] < STANCE[0] + 12:
                    self.drive(m=-BACK / 100)
                if no := self.m.leg(f"{turn:.1f}d", True):
                    raise hand.Stop(no)
            s = self.again(name); print(f"  {name} {s['at'][0]:.1f} ahead, {s['at'][1]:.1f} left, wall {s['into']:+.1f} deg", flush=True)
        return s

    def close_in(self, name, s, to=(0, 0), deep=5.):
        """The last bit, straight at it, as far as the arm needs it to push it at `to`."""
        roam.eyes_front(); im, z = roam.shots(); self.m.see(z); self.m.picture(im, z); free = roam.gap(z)      # once: turning the head there and back takes 10 s, and what was driven is known
        for _ in range(3):                                 # the wheels stop up to 2 cm short
            no = "the arm reaches it from nowhere here"
            for x in np.arange(STANCE[0], 13, -1):         # as far from it as the arm can do it: something may stand at the wall's foot
                try:
                    before(np.array([x, *s["at"][1:]]) - BASE, s["into"], to, deep)
                except hand.Stop:
                    continue
                go = s["at"][0] - x + 1; go = free - 1.1 if 0 < go - free + 1.1 < 2 else go; no = f"{go:.1f} cm to go, {free:.1f} free" if not -8 < go < min(100 * roam.LEG, free - 1) else None; break
            if no:
                raise hand.Stop(f"not up to it: {no}")
            if go > 1 or go < -1:                          # there is there only when the arm reaches it: .9 cm too far was once taken for arrived; hence also the 1 cm to spare
                self.drive(m=round(go / 100, 3)); free -= go; s = self.seen[1] if self.seen else self.again(name)
            print(f"  there: {s['at'].round(1).tolist()}, wall {s['into']:+.1f} deg", flush=True)
            if s["at"][0] <= x:
                break
        return self.seen[1] if self.seen else self.again(name)

    # ---- the hand ----

    def joints(self, q, speed=60):
        """Moves; gives where the joints really are then."""
        s = hand.cmd(f"joints speed={speed} " + " ".join(f"{a}={v:.1f}" for a, v in zip(NAMES, q)))["joints"]; return np.array([s[a] for a in NAMES])

    def reach(self, g, q, speed=60):
        q, off = ik(g, q, self.level)
        if off > 1:
            raise hand.Stop(f"{off:.1f} cm out of reach: bring the cart nearer")
        return self.joints(q, speed)

    def at(self):
        s = hand.send("state")["joints"]; return np.array([s[a] for a in NAMES])

    def home(self):
        """From before the wall straight back first, never left standing there."""
        if self.out is None:
            return
        q = self.at(); t, _, _, p = reach.axes(q); self.level = p; self.reach(t + reach.ENDS * p - 4 * turned(np.array([1., 0, 0]), self.out), q); self.joints(WAY); hand.cmd("home"); self.out = None

    def ready(self, name, to=(0, 0), deep=5.):
        s = self.seen[1] if self.seen and self.seen[0] == name else self.again(name)
        try:
            q = before(s["at"] - BASE, s["into"], to, deep)
        except hand.Stop:                                  # `go` stops where the middle can be pushed; higher or lower, or deeper, the cart has to stand nearer (the agent, 2026-12-31)
            if not 10 < s["at"][0] < 40 or abs(s["at"][1] - STANCE[1]) > 8 or abs(s["into"]) > 8:
                raise hand.Stop(f"the cart does not stand before it: say go {name} first")
            self.home(); s = self.close_in(name, s, to, deep); q = before(s["at"] - BASE, s["into"], to, deep)
        self.o = s["at"] - BASE
        if self.out is None:
            hand.cmd("grip pos=0"); self.joints(WAY)
        self.out = s["into"]; self.pose = q; self.joints(q); return s

    def both(self):
        im, T = look(); h = cv2.imdecode(np.frombuffer(hand.arm.ask("frame/head", timeout=8), np.uint8), 1); return im, T, np.hstack([im, cv2.resize(h, (853, 480))])

    def push(self, name, a, b, deep=5., slide=2., size=None, at=None):
        s = self.ready(name, b, deep); im, T, old = self.both(); cv2.imwrite(str(OUT / "hand.jpg"), im); px, wh = part(im, T, self.o, s["into"], size or self.P[name]["size"], at); wall = Wall(im, px, wh); saw = wall.see(im, T); self.say(f"follows an outline of {wh[0]:.1f} x {wh[1]:.1f} cm")
        if saw is None:
            raise hand.Stop("too little to be seen on that surface to follow it")
        self.say(f"it is at {self.o.round(1).tolist()} by the head, {saw[1].round(1).tolist()} by the hand")
        lead = np.array([a[0] + ASIDE[0], a[1], 0.]); at = None; n = self.n; self.n += 1; q = self.at()
        for i in range(6):                                 # in line first, then straight in; under .9 cm is enough, the rest is put right while pushing: at .54 one more move made it 1.6 (2026-12-31)
            if i:
                im, T = look(); cv2.imwrite(str(hand.PICS / f"push_{n}_near{i}.jpg"), im); saw = wall.see(im, T)
                if saw is None:                            # went on by the last look once: beside the button, pushing the plate (2026-12-31)
                    raise hand.Stop("lost sight of it on the way in; did not push")
            R, o = saw; n_ = R[:, 2]; to = o + R @ lead; e, raw = ends(q, T); d = (to - e) @ n_; miss = to - e - d * n_; x, y = (R[:, :2].T @ miss).round(1); self.say(f"{d:.1f} cm before it, off right {x} down {y}")
            if at is None:
                self.level = reach.axes(q)[3] * [1, 1, 0] - [0, 0, .1]; at = raw - LOW * R[:, 1]
            elif np.hypot(x, y) < .9:
                break
            elif i == 5:
                raise hand.Stop("does not get in line with it; did not push")
            at = at + miss + n_ * (d / 2 if d > 4.5 else d - CLEAR); q = self.reach(at, q)
        lit = False; light, was = bright(im), np.array([lead[0], a[1]]); most = deep; deep = min(slide, most); g = at + n_ * (d + deep) + UP * R[:, 1]; end = np.array([b[0] + ASIDE[1], b[1]])
        for i in range(int(most) + 3):                     # along it to TO, then harder and harder there, by where the fingers are seen to stand
            q = self.reach(g, q); im, T = look(); cv2.imwrite(str(hand.PICS / f"push_{n}_in{i}.jpg"), im); v = wall.under(im)
            if v is not None and np.abs(v - was).max() > 4:      # a picture suddenly dark was matched wrongly, 8 cm beside, and the hand went there (2026-12-31)
                v = None
            was = was if v is None else v; self.say(f"{deep:.1f} cm in: fingers {None if v is None else v.round(1)} right, down of the middle, wanted {end}")
            new, light = bright(im) / light, bright(im); lit = lit or not (.6 if i == 0 else .75) < new < (1.67 if i == 0 else 1.33)
            if lit and (v is None or np.abs(v - end).max() < 1.2):      # a lamp went on or off, and it pushed on four times. Since the last picture, and not before the fingers are at TO while they are seen: in a dark room the hand's own shadow was taken for it (2026-12-31)
                self.say("the light changed: enough"); break
            if v is None and i == 0:
                raise hand.Stop("does not see where the fingers touch; did not push")
            if deep >= most:
                break
            by = np.zeros(2) if v is None else np.clip(end - v, -2.5, 2.5); more = 1. if np.abs(by).max() < 1 else 0.; more = min(more, most - deep) if i < 4 else min(1., most - deep)
            deep += more; g = g + R @ [by[0], by[1] + RISE * more, more]
        _, _, touch = self.both(); u = reach.axes(q); self.reach(u[0] + reach.ENDS * u[3] - n_ * 4, q); self.joints(self.pose)      # straight back out, not brushing over it
        _, _, new = self.both(); cv2.imwrite(str(OUT / "act.jpg"), np.vstack([old, touch, new])); self.say(f"pushed {name}; before, touching, after: {OUT / 'act.jpg'}")


def ends(q, T):
    """Where the finger ends are: by the joints, put right by where they are in the picture."""
    t, _, _, p = reach.axes(q); e = t + reach.ENDS * p; G, at = camera(T); c = G.T @ (e - at); return G @ (np.r_[flat([TIP])[0], 1] * (c[2] + MORE)) + at, e


def ik(g, q, level):
    """Joints with the finger ends at g, pointing about level, the hand's turn as in q; and how far off."""
    lo, hi = reach.LOW, reach.HIGH[ARM]
    r = least_squares(lambda y: (lambda t, u, f, p: np.r_[6 * (t + reach.ENDS * p - g), .8 * (p - level)])(*reach.axes(np.r_[y, q[4]])), np.clip(q[:4], lo[:4] + .1, hi[:4] - .1), bounds=(lo[:4], hi[:4]))
    q = np.r_[r.x, q[4]]; t, _, _, p = reach.axes(q); return q, float(np.linalg.norm(t + reach.ENDS * p - g))


def before(o, into, to=(0, 0), deep=5.):
    """Joints with the finger ends NEAR before a thing at o (arm, cm), pointing square at it, the jaws side by side, and whether the arm can push it at `to` from there."""
    n, u = turned(np.array([1., 0, 0]), into), turned(np.array([0, 1., 0]), into); p = n; g = o - NEAR * n + [0, 0, OVER]; lo, hi = reach.LOW, reach.HIGH[ARM]
    def e(q):
        t, a, _, c = reach.axes(q); return np.r_[3 * (t + reach.ENDS * c - g), 4 * (a - u), 4 * (c - p)]
    r = least_squares(e, np.clip(SEED, lo + .1, hi - .1), bounds=(lo, hi)); t, a, _, c = reach.axes(r.x); off = float(np.linalg.norm(t + reach.ENDS * c - g)); level = c * [1, 1, 0] - [0, 0, .1]; right = -u
    push = max(ik(o + n * (deep - 1) + right * to[0] + [0, 0, -to[1] + k], r.x, level)[1] for k in ((0,) if any(to) else (-2.3, 2.3)))      # - 1: MORE, less the .6 by which the surface is found nearer or farther
    if off > 2 or reach.angle(c, p) > 20 or push > .5:
        raise hand.Stop(f"the arm does not reach it at {o.round(1).tolist()}: before it {off:.1f} cm, pushing {push:.1f} cm short")
    return r.x


def pair(text, sep=","):
    a, b = text.split(sep); return float(a), float(b)


WORDS = "look", "see", "now", "find", "go", "push", "hand", "away"


def main(calls):
    parts = [c.split() for c in calls]; calls = []; r = None
    for c in parts:                                        # quoted or not, a call starts at its word: `away now` was once read as away with something behind it
        calls = calls + [c] if c[0] in WORDS or not calls else calls[:-1] + [calls[-1] + c]
    try:
        for w, *a in calls:
            if w == "look":
                look_round(pair(a[0], "x") if a else None)
            elif w == "see":
                view(9, float(a[0]), float(a[1])); print(f"picture 9: {OUT / 'view_9.jpg'}")
            elif w == "now":
                [(OUT / f"{k}.jpg").write_bytes(hand.arm.ask(f"frame/{k}", timeout=8)) for k in ("head", "left_wrist", "right_wrist")]; print("head.jpg, left_wrist.jpg, right_wrist.jpg")
            elif w == "find":
                find(a[0], pair(a[1]), next((int(k) for k in a[2:] if "x" not in k), 9), next((pair(k, "x") for k in a[2:] if "x" in k), None)); r = r and (setattr(r, "P", known()) or r)
            else:
                r = r or Robot(); o = dict(k.split("=") for k in a if "=" in k); a = [k for k in a if "=" not in k]
                if w == "go":
                    r.go(a[0], "dry" in a)
                elif w == "push":
                    r.push(a[0], pair(a[1]), pair(a[2]), float(o.get("deep", 5)), float(o.get("slide", 2)), pair(o["size"], "x") if "size" in o else None, pair(o["at"]) if "at" in o else None)
                elif w == "hand":
                    r.ready(a[0]); im, _ = look(); cv2.imwrite(str(OUT / "hand.jpg"), im); print(OUT / "hand.jpg")
                elif w == "away":
                    r.away()
                else:
                    raise hand.Stop(f"no such word: {w}")
    finally:
        if r:
            r.home()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        main(sys.argv[1:])
    except hand.Stop as x:
        sys.exit(f"STOPPED: {x}")
