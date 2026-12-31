"""Press a place on a wall (a light switch) with the finger ends, looking through the wrist camera at every small step.

    press.py ARM REF.jpg "x,y x,y x,y x,y" WIDE HIGH RIGHT DOWN [LAMP] [dry]

REF.jpg: a wrist picture taken from where the hand is now or was, with all of a flat rectangle in view; its corners in that picture, top left first,
then clockwise; WIDE HIGH its size in cm; RIGHT DOWN the place to press, cm from its middle. LAMP on/off: stop as soon as the head camera, already
turned to the ceiling, sees lamps burning / none (left out: stop when pushed DEEP cm). A Decora light switch: 3.3 6.66, on 0 -2.4, off 0 2.4:
it is a seesaw, so press its very end; near the middle no force turns it (the owner, 2026-12-30).

Why in steps: pushing turns the cart a little and the finger slides off; presses aimed beforehand failed 10 times (2026-12-30). The wall's own
texture is what is followed, so the plate may leave the picture.
"""
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

import hand
import reach
import table

TIP = (250, 322)                                           # where the finger ends are in the wrist picture, the hand shut
MORE = 1.6                                                 # cm the finger ends are farther from the camera than the joints say: standing on the wall they were 1.5 "before" it (2026-12-30)
CLEAR, DEEP, STEP = 1.6, 4., 1.2                           # cm: lined up this far before the wall (touching, the fingers stick); asked at most this far into it; one push


class Wall:
    def __init__(self, ref, corners, wide, high):
        self.sift = cv2.SIFT_create(4000); self.k, self.d = self.find(ref); w, h = wide / 2, high / 2
        self.px = self.flat(np.array(corners, float)); self.cm = np.array([[-w, -h, 0], [w, -h, 0], [w, h, 0], [-w, h, 0]])

    def find(self, im):
        """What to follow; not the fingers, they go along with the camera."""
        m = np.full(im.shape[:2], 255, np.uint8); cv2.fillPoly(m, [np.array([[0, 479], [150, 340], [225, 300], [310, 285], [350, 350], [450, 479]])], 0)
        k, d = self.sift.detectAndCompute(cv2.createCLAHE(3, (8, 8)).apply(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)), m); return np.array([p.pt for p in k]), d

    def flat(self, p):
        w = table.M["wrist"]; K = np.array([[w["f"], 0, 320], [0, w["f"], 240], [0, 0, 1.]]); return cv2.undistortPoints(np.asarray(p, float).reshape(-1, 1, 2), K, np.array([w["k1"], 0, 0, 0.])).reshape(-1, 2)

    def see(self, im, T):
        """The rectangle's turn and middle in the arm's numbers: R (columns right, down, into the wall), o, how many points agreed."""
        k, d = self.find(im); g = [a for a, b in cv2.BFMatcher().knnMatch(self.d, d, k=2) if a.distance < .8 * b.distance]
        if len(g) < 12:
            return None
        H, ok = cv2.findHomography(self.flat(self.k[[a.queryIdx for a in g]]), self.flat(k[[a.trainIdx for a in g]]), cv2.RANSAC, .006)
        if H is None or ok.sum() < 12:
            return None
        c = cv2.perspectiveTransform(self.px.reshape(-1, 1, 2), H); _, r, t = cv2.solvePnP(self.cm, c, np.eye(3), None, flags=cv2.SOLVEPNP_IPPE)
        w = table.M["wrist"]; Rw = cv2.Rodrigues(np.asarray(w["rvec"], float))[0]; G = T[:3, :3]; R = G @ Rw.T @ cv2.Rodrigues(r)[0]
        return R, G @ Rw.T @ (t.ravel() - w["t"]) + T[:3, 3] * 100, int(ok.sum())


def ends(q, T, wall):
    """Where the finger ends are: by the joints, put right by where they are in the picture."""
    t, _, _, p = reach.axes(q); e = t + reach.ENDS * p; w = table.M["wrist"]; Rw = cv2.Rodrigues(np.asarray(w["rvec"], float))[0]; G = T[:3, :3]
    c = Rw @ (G.T @ (e - T[:3, 3] * 100)) + w["t"]; c = np.r_[wall.flat([TIP])[0], 1] * (c[2] + MORE); return G @ Rw.T @ (c - w["t"]) + T[:3, 3] * 100, e


def look():
    try:
        return hand.shot("press", .15)
    except hand.Stop:                                      # the camera misses a picture now and then (2026-12-30): once more, then it is the cable
        return hand.shot("press", 1.)


def lamps():
    """How much of the head camera's picture is burning lamp, in pixels. A lamp is large and white; far reflections in a window are small."""
    im = cv2.imdecode(np.frombuffer(urllib.request.urlopen("http://127.0.0.1:8765/frame/head", timeout=5).read(), np.uint8), 1)
    n, _, s, _ = cv2.connectedComponentsWithStats((im.min(2) > 220).astype(np.uint8)); return int(sum(a for a in s[1:, 4] if a > 600))


def main(side, ref, corners, wide, high, right, down, *more):
    hand.arm.ARM = side; table.use(reach.ROBOT[side]); wall = Wall(cv2.imread(ref), [[float(v) for v in c.split(",")] for c in corners.split()], float(wide), float(high))
    want = next((w for w in more if w in ("on", "off")), None); dry = "dry" in more; lo, hi = reach.LOW, reach.HIGH[side]; push = 0.; at = last = n = None; pics = []
    names = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll"]

    def go(g, q, speed):
        r = least_squares(lambda y: (lambda t, u, f, p: np.r_[6 * (t + reach.ENDS * p - g), .8 * (p - p0)])(*reach.axes(np.r_[y, q[4]])), np.clip(q[:4], lo[:4] + .1, hi[:4] - .1), bounds=(lo[:4], hi[:4]))
        t, _, _, p = reach.axes(np.r_[r.x, q[4]]); off = float(np.linalg.norm(t + reach.ENDS * p - g))
        if off > 1:
            raise hand.Stop(f"{off:.1f} cm out of reach: bring the cart nearer")
        hand.cmd(f"joints speed={speed} " + " ".join(f"{a}={v:.1f}" for a, v in zip(names, [*r.x, q[4]])))

    for i in range(14):
        im, T = look(); s = hand.send("state"); q = np.array([s["joints"][a] for a in names]); saw = wall.see(im, T); e, raw = ends(q, T, wall); pics.append(im)
        if i == 0:
            p0 = reach.axes(q)[3]; p0 = p0 * [1, 1, 0] - [0, 0, .1]         # level or a little down: a finger that points up slides up
        if saw:
            R, o, k = saw; n = R[:, 2]; last = o + R @ [float(right), float(down), 0]
        elif last is None:
            raise hand.Stop("does not find the wall in the picture")
        d = (last - e) @ n; miss = (last - e) - d * n; lit = lamps() if want else 0; x, y = (R[:, :2].T @ miss).round(1)
        print(f"{i}: {'saw ' + str(k) if saw else 'blind'}, {d:.1f} cm before it, off right {x} down {y}, pushed {push:.1f}, lamps {lit}", flush=True)
        if dry or (want and (lit > 0) == (want == "on")) or push >= DEEP:
            break
        if at is None:
            at = raw                                       # what is asked for; it runs ahead of the hand, which hangs back a little
        if not push and d < 2.6 and np.hypot(x, y) < .4:
            push = .01                                     # in line, still clear of the wall: from here straight in
        if push:
            m = miss * .8; m *= min(1, .8 / max(np.linalg.norm(m), 1e-6)); at = at + m + n * STEP; push = max((at - raw) @ n, .01)
        else:
            at = at + miss * .8 + n * np.clip(d - CLEAR, -1.5, 3)
        go(at, q, 60)
    done = want is None or (lamps() > 0) == (want == "on")
    if not dry:
        q = np.array([hand.send("state")["joints"][a] for a in names]); go(reach.axes(q)[0] + reach.ENDS * reach.axes(q)[3] - n * 5, q, 45)
    cv2.imwrite(str(hand.PICS / "press.jpg"), cv2.hconcat([cv2.resize(p, (320, 240)) for p in pics[-8:]])); print("done" if done else "NOT done", hand.PICS / "press.jpg"); return done


if __name__ == "__main__":
    try:
        sys.exit(0 if main(*sys.argv[1:]) else 1)
    except hand.Stop as x:
        sys.exit(f"STOPPED: {x}")
