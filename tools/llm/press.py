"""Switch the light on or off with a finger: press.py on|off     (the switch: robots/light_switch.json; the cart stands before it)

One look from 7 cm, one move to just before the wall, one look, one push on the middle and a slide up (on) or down (off) while
pressing (the owner, 2026-12-30: groping step by step is for learning,
the job itself takes one or two presses). A rocker is a seesaw: pressed on the middle
nothing turns, pressed on one spot of an end the finger had to be exact; sliding, it always comes over the end. The head camera watches the switch all the while. Whether the
light burns, hand and head each tell by which of their two pictures, light on and light off, they see; only when they do not agree the head turns
to the lamps. Pressing, it looks once more and puts
right how far it slid sideways.
"""
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

import hand
import reach
import roam
import table

TIP = (250, 322)                                           # where the finger ends are in the wrist picture, the hand shut
MORE = 1.6                                                 # cm the finger ends are farther from the camera than the joints say: standing on the wall they were 1.5 "before" it (2026-12-30)
CLEAR, LEFT = 2., .5                                       # cm: lined up this far before the wall; the right finger is the thick one: with the two centred it stood on the frame beside the rocker (12 tries, 2026-12-30)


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


def head_picture():
    return cv2.imdecode(np.frombuffer(hand.arm.ask("frame/head", timeout=8), np.uint8), 1)


def head_state(c, im):
    """on / off / None: how the rocker leans, as the head camera sees it."""
    x0, y0, x1, y1 = c["rocker"]; s = {}
    for k in ("on", "off"):
        ref = cv2.imread(str(hand.HERE.parents[1] / c[k])); s[k] = float(cv2.matchTemplate(im[max(y0 - 50, 0):y1 + 50, x0 - 60:x1 + 60], ref[y0:y1, x0:x1], cv2.TM_CCOEFF_NORMED).max())
    print(f"  head: like on {s['on']:.2f}, off {s['off']:.2f}", flush=True); k = max(s, key=s.get); return k if s[k] > .8 and s[k] - min(s.values()) > .05 else None


def lamps():
    """How much of the head camera's picture is burning lamp, in pixels. A lamp is large and white; far reflections in a window are small."""
    n, _, s, _ = cv2.connectedComponentsWithStats((head_picture().min(2) > 220).astype(np.uint8)); return int(sum(a for a in s[1:, 4] if a > 600))


def main(want):
    t0 = time.time(); c = json.loads((hand.HERE.parents[1] / "robots" / "light_switch.json").read_text(encoding="utf-8")); side = hand.arm.ARM = c["arm"]; table.use(reach.ROBOT[side])
    walls = {k: Wall(cv2.imread(str(hand.HERE.parents[1] / f)), px, *c["size"]) for k, (f, px) in c["pictures"].items()}
    names = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll"]; lo, hi = reach.LOW, reach.HIGH[side]; do = c["slide"][want]

    def joints(q, speed=60):
        hand.cmd(f"joints speed={speed} " + " ".join(f"{a}={v:.1f}" for a, v in zip(names, q)))

    def go(g, q, speed=60):
        r = least_squares(lambda y: (lambda t, u, f, p: np.r_[6 * (t + reach.ENDS * p - g), .8 * (p - level)])(*reach.axes(np.r_[y, q[4]])), np.clip(q[:4], lo[:4] + .1, hi[:4] - .1), bounds=(lo[:4], hi[:4]))
        t, _, _, p = reach.axes(np.r_[r.x, q[4]]); off = float(np.linalg.norm(t + reach.ENDS * p - g))
        if off > 1:
            raise hand.Stop(f"{off:.1f} cm out of reach: bring the cart nearer")
        joints([*r.x, q[4]], speed)

    def state(im, T):
        """on / off / None when not sure, by the picture that fits better; and where the rocker is, by that one."""
        saw = {k: w.see(im, T) for k, w in walls.items()}; n = {k: v[2] if v else 0 for k, v in saw.items()}; best = max(n, key=n.get); less = min(n.values())
        print(f"  {time.time() - t0:.0f} s, like the picture with the light on {n['on']}, off {n['off']}", flush=True); return best if n[best] > 60 and n[best] > 2 * less else None, saw[best], walls[best]

    def watch():
        roam.post("head", pan=c["head"]["look"][0], tilt=c["head"]["look"][1])

    def sure(now):
        h = head_picture(); cv2.imwrite(str(hand.PICS / f"press_{n}_head.jpg"), h); other = head_state(c["head"], h) if c["head"]["rocker"] else None
        if now is None or (other or now) != now:
            pan, tilt = c["lamp"]; roam.post("head", pan=pan / 2, tilt=tilt / 2); roam.post("head", pan=pan, tilt=tilt); time.sleep(1.2); now = "on" if lamps() else "off"
            print(f"  hand and head not agreed: looked at the lamps, {now}", flush=True); roam.post("head", pan=pan, tilt=tilt / 2); watch()
        return now

    lead = np.array([*do["aim"], 0.]); watch(); joints(c["way"]); joints(c["ready"]); done = False
    for n in range(3):                                     # two presses, and a look after each
        im, T = look(); cv2.imwrite(str(hand.PICS / f"press_{n}.jpg"), im); now, saw, wall = state(im, T); now = sure(now)
        if now == want or n == 2:
            done = now == want; break
        if not saw:
            raise hand.Stop("does not find the switch in the picture")
        at = None
        for i in range(4):                                 # in line first, then straight in: going sideways and in at once it ran into the side of the rocker
            q = np.array([hand.send("state")["joints"][a] for a in names])
            if i:
                im, T = look(); cv2.imwrite(str(hand.PICS / f"press_{n}_near.jpg"), im); saw = wall.see(im, T) or saw
            R, o, _ = saw; n_ = R[:, 2]; to = o + R @ lead; e, raw = ends(q, T, wall); d = (to - e) @ n_; miss = to - e - d * n_; x, y = (R[:, :2].T @ miss).round(1)
            print(f"  {time.time() - t0:.0f} s, {d:.1f} cm before it, off right {x} down {y}", flush=True)
            if at is None:
                level = reach.axes(q)[3] * [1, 1, 0] - [0, 0, .1]; at = raw
            elif np.hypot(x, y) < (.5 if i < 3 else .9):
                break
            elif i == 3:
                raise hand.Stop("does not get in line with the switch; did not press")
            at = at + miss + n_ * (d - CLEAR); go(at, q)
        asked = at + n_ * (d + do["deep"]); go(asked, q)
        im, T = look(); cv2.imwrite(str(hand.PICS / f"press_{n}_in.jpg"), im); s = wall.see(im, T); cv2.imwrite(str(hand.PICS / f"press_{n}_in_head.jpg"), head_picture())
        q = np.array([hand.send("state")["joints"][a] for a in names]); v = np.zeros(3)
        if s:
            v = s[0].T @ (s[1] - ends(q, T, wall)[0]); print(f"  {time.time() - t0:.0f} s, pressing: the middle is right {v[0]:.1f} down {v[1]:.1f}", flush=True); v[0] -= LEFT; lead[0] += np.clip(v[0], -1, 1)
        go(asked + R @ [np.clip(v[0], -1.5, 1.5), np.clip(v[1], -1.5, 1.5) + do["slide"], 0], q)
        im, _ = look(); cv2.imwrite(str(hand.PICS / f"press_{n}_slid.jpg"), im); q = np.array([hand.send("state")["joints"][a] for a in names])
        u = reach.axes(q); go(u[0] + reach.ENDS * u[3] - n_ * 4, q); joints(c["ready"])   # straight back out, not brushing over the rocker
    joints(c["way"]); hand.cmd("home"); print(f"{'done' if done else 'NOT done'}: the light is {now}, presses {n}, {time.time() - t0:.0f} s"); return done


if __name__ == "__main__":
    try:
        sys.exit(0 if main(sys.argv[1]) else 1)
    except hand.Stop as x:
        sys.exit(f"STOPPED: {x}")
