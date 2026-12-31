"""Go to a light switch and press it, wherever the cart stands.

    press.py look                the head goes round once: every switch it sees gets a number and a place on roam's map
    press.py N on|off [...]      drive to switch N, press it on and/or off (each in turn), and back 25 cm from the wall
    press.py N dry               only say the way
    press.py N here on|off       the cart stands before it already

All is worked out before anything moves (the owner, 2026-12-31: not a look, a bit, a look, a bit): the head finds the plate by SAM and the wall by
depth (switches.py); the cart goes to the stance where the left arm pushes best and looks once more; the arm goes straight before the rocker; the
wrist camera lines up. A rocker is a seesaw: pushed on the middle nothing turns, so it slides, pushing, up (on) or down (off) to near
the end, and there it pushes harder.
No picture of the wall is stored: the first wrist picture is what it follows. Only how a rocker looks switched on and off is known beforehand.
"""
import json
import sys
import time

import cv2
import numpy as np
from scipy.optimize import least_squares

import hand
import reach
import roam
import switches
import table

TIP = (250, 322)                                           # where the finger ends are in the wrist picture, the hand shut
MORE = 1.6                                                 # cm the finger ends are farther from the camera than the joints say: standing on the wall they were 1.5 "before" it (2026-12-30)
CLEAR, LEFT = 2., .5                                       # cm: lined up this far before the wall; the right finger is the thick one: with the two centred it stood on the frame beside the rocker (12 tries, 2026-12-30)
RISE = .9                                                  # cm the fingers run up the wall for every cm pushed harder: from the right place at the lower end back to the middle (2026-12-31)
STANCE, BACK = (28., 26.), 23.                             # cm: where the switch is, ahead and left of the wheels, at the farthest when the arm pushes: at 32 it was nearly straight and too weak, the lamp only flickered (2026-12-31); first the cart stops this much farther back
BASE = np.array([-4.8, 11.1, -34.])                        # the left arm's foot from the wheels; its zero height from the head camera
NAMES = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll"]
FILE = roam.FILE.with_name("switches.json")
C = json.loads((hand.HERE.parents[1] / "robots" / "light_switch.json").read_text(encoding="utf-8"))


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

    def corners(self, im):
        """The rectangle's corners in this picture (undistorted), how many points agreed."""
        k, d = self.find(im); g = [a for a, b in cv2.BFMatcher().knnMatch(self.d, d, k=2) if a.distance < .8 * b.distance]
        if len(g) < 12:
            return None
        H, ok = cv2.findHomography(self.flat(self.k[[a.queryIdx for a in g]]), self.flat(k[[a.trainIdx for a in g]]), cv2.RANSAC, .006)
        if H is None or ok.sum() < 12:
            return None
        return cv2.perspectiveTransform(self.px.reshape(-1, 1, 2), H), int(ok.sum())

    def under(self, im):
        """Where on the wall the fingers stand, touching it: cm right and down of the rocker's middle. By this picture alone; reckoned with the
        arm's joints it was up to 2 cm wrong (2026-12-31)."""
        if not (c := self.corners(im)):
            return None
        H = cv2.getPerspectiveTransform(np.float32(c[0]).reshape(4, 2), np.float32(self.cm[:, :2])); v = cv2.perspectiveTransform(np.float32(self.flat([TIP])).reshape(1, 1, 2), H).ravel(); return v if np.abs(v).max() < 6 else None

    def see(self, im, T):
        """The rectangle's turn and middle in the arm's numbers: R (columns right, down, into the wall), o, how many points agreed."""
        if not (c := self.corners(im)):
            return None
        c, n = c; _, r, t = cv2.solvePnP(self.cm, c, np.eye(3), None, flags=cv2.SOLVEPNP_IPPE)
        w = table.M["wrist"]; Rw = cv2.Rodrigues(np.asarray(w["rvec"], float))[0]; G = T[:3, :3]; R = G @ Rw.T @ cv2.Rodrigues(r)[0]
        return R, G @ Rw.T @ (t.ravel() - w["t"]) + T[:3, 3] * 100, n


def ends(q, T, wall):
    """Where the finger ends are: by the joints, put right by where they are in the picture."""
    t, _, _, p = reach.axes(q); e = t + reach.ENDS * p; w = table.M["wrist"]; Rw = cv2.Rodrigues(np.asarray(w["rvec"], float))[0]; G = T[:3, :3]
    c = Rw @ (G.T @ (e - T[:3, 3] * 100)) + w["t"]; c = np.r_[wall.flat([TIP])[0], 1] * (c[2] + MORE); return G @ Rw.T @ (c - w["t"]) + T[:3, 3] * 100, e


def look():
    try:
        return hand.shot("press", .15)
    except hand.Stop:                                      # the camera misses a picture now and then (2026-12-30): once more, then it is the cable
        return hand.shot("press", 1.)


def turned(v, deg):
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg)); return np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c, *v[2:]])


def seen(pan, tilt, name=None):
    roam.post("head", pan=float(pan), tilt=tilt); im, z = roam.shots(); s = switches.plates(im, z, *roam.PAN)
    if name:
        for k in s:
            cv2.polylines(im, [k["px"].astype(int)], True, (0, 0, 255), 2)
        cv2.imwrite(str(FILE.with_name(name)), im)
    return s


def on_map(m, s):
    return [*(m.at[:2] + turned(s["at"][:2], m.at[2])), s["into"] + m.at[2]]


def look_round():
    m = roam.Map(); out = []
    for i, pan in enumerate((150, 90, 30, -30, -90, -150)):
        for s in seen(pan, -8, f"switches_{i}.jpg"):
            p = on_map(m, s)
            if not any(np.hypot(p[0] - o[0], p[1] - o[1]) < 15 for o in out):
                out.append(p); print(f"switch {len(out)}: picture {i}, at {p[0]:.0f} {p[1]:.0f} on the map, wall to {p[2]:.0f} deg", flush=True)
    FILE.write_text(json.dumps(out))


def again(m, p):
    """The switch at map place p, seen from here; its place is put right."""
    d = turned(np.array(p[:2]) - m.at[:2], -m.at[2]); pan = (np.degrees(np.arctan2(d[1], d[0] - roam.AHEAD)) - roam.YAW + 180) % 360 - 180
    s = [k for k in seen(pan, -14, "switch.jpg") if np.hypot(*(k["at"][:2] - d)) < 25]
    if not s:
        raise hand.Stop("the head does not find the switch again")
    s = min(s, key=lambda k: np.hypot(*(k["at"][:2] - d))); p[:] = on_map(m, s); return s


def move(mp, **k):
    r = roam.post("drive", **k); g = r["cart"]["gone"]; t = np.radians(mp.at[2] + g["deg"] / 2); mp.at += [g["m"] * 100 * np.cos(t), g["m"] * 100 * np.sin(t), g["deg"]]; mp.save()
    if r["result"] != "ok":
        raise hand.Stop(f"drive {k}: {r['result']}")


def approach(m, p, dry):
    """Cart to the stance before switch p. Gives where the switch then is, from the cart. The wheels' reckoning is some degrees wrong after a few
    turns, so the place is put right by what is seen from there, and once more if it was far off sideways."""
    for k in range(3):
        goal = np.array(p[:2]) - turned([STANCE[0] + BACK, STANCE[1]], p[2]); print(f"at {m.at.round().tolist()}, to {goal.round().tolist()}, then {p[2] % 360:.0f} deg", flush=True); im, z = roam.travel(m, 0, 0, dry, 8, goal, 6.)
        if dry:
            m.picture(im, z); return None
        if np.hypot(*(m.at[:2] - goal)) > 10:
            raise hand.Stop("no way there")
        s = square(m, p)
        if abs(s["at"][1] - STANCE[1]) < 8:
            return close_in(m, p, s)
    raise hand.Stop("does not get in front of the switch")


def square(m, p):
    """Straight to the wall, by what is seen from here. Turning needs room: from close by, back first."""
    for i in range(4):
        turn = (p[2] - m.at[2] + 180) % 360 - 180          # at first by the map; the last look has put it right
        if i and abs(turn) < 3:
            break
        if abs(turn) > 2:
            if i and s["at"][0] < STANCE[0] + 12:
                move(m, m=-BACK / 100)
            if no := m.leg(f"{turn:.1f}d", True):
                raise hand.Stop(no)
        s = again(m, p); print(f"  switch {s['at'][0]:.1f} ahead, {s['at'][1]:.1f} left, wall {s['into']:+.1f} deg", flush=True)
    return s


def close_in(m, p, s):
    """The last bit, straight at the wall, as far as the arm needs it."""
    for n in range(3):                                     # the wheels stop up to 2 cm short
        roam.eyes_front(); im, z = roam.shots(); m.see(z); m.picture(im, z)
        no = "the arm reaches it from nowhere here"; free = roam.gap(z)
        for x in np.arange(STANCE[0], 24, -1):                 # as far from the wall as the arm can do it: something may stand at the wall's foot
            try:
                before(np.array([x, *s["at"][1:]]) - BASE, s["into"])
            except hand.Stop:
                continue
            go = s["at"][0] - x; no = f"{go:.1f} cm to go, {free:.1f} free" if not -8 < go < min(100 * roam.LEG, free - 2) else None; break
        if no:
            raise hand.Stop(f"not up to the wall: {no}")
        if go > 1 or go < -1:
            move(m, m=round(go / 100, 3)); s = again(m, p)
        print(f"  there: {s['at'].round(1).tolist()}, wall {s['into']:+.1f} deg", flush=True)
        if s["at"][0] - x < 1:
            break
    return s


def joints(q, speed=60):
    hand.cmd(f"joints speed={speed} " + " ".join(f"{a}={v:.1f}" for a, v in zip(NAMES, q)))


def ik(g, q, level):
    """Joints with the finger ends at g, pointing about level, the hand's turn as in q; and how far off."""
    lo, hi = reach.LOW, reach.HIGH[C["arm"]]
    r = least_squares(lambda y: (lambda t, u, f, p: np.r_[6 * (t + reach.ENDS * p - g), .8 * (p - level)])(*reach.axes(np.r_[y, q[4]])), np.clip(q[:4], lo[:4] + .1, hi[:4] - .1), bounds=(lo[:4], hi[:4]))
    q = np.r_[r.x, q[4]]; t, _, _, p = reach.axes(q); return q, float(np.linalg.norm(t + reach.ENDS * p - g))


def before(o, into):
    """Joints with the finger ends before the rocker at o (arm, cm), as they were in `ready` before the first one, turned with the wall."""
    f = C["from"]; t, u, _, p = reach.axes(np.array(C["ready"], float)); by = into - f["into"]; g = o + turned(t + reach.ENDS * p - np.array(f["rocker"]), by); u, p = turned(u, by), turned(p, by); lo, hi = reach.LOW, reach.HIGH[C["arm"]]
    def e(q):
        t, a, _, c = reach.axes(q); return np.r_[3 * (t + reach.ENDS * c - g), 4 * (a - u), 4 * (c - p)]
    r = least_squares(e, np.clip(C["ready"], lo + .1, hi - .1), bounds=(lo, hi)); t, a, _, c = reach.axes(r.x); off = float(np.linalg.norm(t + reach.ENDS * c - g)); level = c * [1, 1, 0] - [0, 0, .1]; n = turned(np.array([1., 0, 0]), into)
    push = max(ik(o + n * (C["slide"][k]["deep"] - 1) + [0, 0, -C["slide"][k]["end"]], r.x, level)[1] for k in C["slide"])      # - 1: MORE, less the .6 by which the wall is found nearer or farther
    if off > 2 or reach.angle(c, p) > 20 or push > .5:
        raise hand.Stop(f"the arm does not reach a switch at {o.round(1).tolist()}: before it {off:.1f} cm, pushing {push:.1f} cm short")
    return r.x


class Press:
    def __init__(self):
        hand.arm.ARM = C["arm"]; table.use(reach.ROBOT[C["arm"]]); self.like = {}; self.n = 0; self.t0 = time.time(); self.lead = {k: np.array([*v["aim"], 0.]) for k, v in C["slide"].items()}
        for k, files in C["pictures"].items():
            self.like[k] = [switches.flat(im, switches.rocker(im)) for im in (cv2.imread(str(hand.HERE.parents[1] / f)) for f in files)]

    def say(self, *a):
        print(f"  {time.time() - self.t0:.0f} s,", *a, flush=True)

    def state(self):
        """on / off by how the rocker leans, and the wall to follow, from here."""
        im, T = look(); cv2.imwrite(str(hand.PICS / f"press_{self.n}.jpg"), im); q = switches.rocker(im)
        if q is None:
            raise hand.Stop("the wrist camera does not see the switch whole")
        a = switches.flat(im, q); s = {k: max(switches.alike(a, v) for v in b) for k, b in self.like.items()}; now = max(s, key=s.get); self.say(f"like on {s['on']:.2f}, off {s['off']:.2f}, light {im[:200].mean():.0f}")
        (hand.PICS / f"press_{self.n}_head.jpg").write_bytes(hand.arm.ask("frame/head", timeout=8)); return now if s[now] > .45 and s[now] - min(s.values()) > .1 else None, Wall(im, q, *switches.FRAME), im, T

    def go(self, g, q, speed=60):
        q, off = ik(g, q, self.level)
        if off > 1:
            raise hand.Stop(f"{off:.1f} cm out of reach: bring the cart nearer")
        joints(q, speed)

    def at(self):
        s = hand.send("state")["joints"]; return np.array([s[a] for a in NAMES])

    def once(self, want, wall, im, T):
        do, lead, n, at, saw = C["slide"][want], self.lead[want], self.n, None, wall.see(im, T)
        for i in range(4):                                 # in line first, then straight in: going sideways and in at once it ran into the side of the rocker
            q = self.at()
            if i:
                im, T = look(); cv2.imwrite(str(hand.PICS / f"press_{n}_near.jpg"), im); saw = wall.see(im, T) or saw
            R, o, _ = saw; n_ = R[:, 2]; to = o + R @ lead; e, raw = ends(q, T, wall); d = (to - e) @ n_; miss = to - e - d * n_; x, y = (R[:, :2].T @ miss).round(1); self.say(f"{d:.1f} cm before it, off right {x} down {y}")
            if at is None:
                self.level = reach.axes(q)[3] * [1, 1, 0] - [0, 0, .1]; at = raw
            elif np.hypot(x, y) < (.5 if i < 3 else .9):
                break
            elif i == 3:
                raise hand.Stop("does not get in line with the switch; did not press")
            at = at + miss + n_ * (d - CLEAR); self.go(at, q)
        deep = do["slide"]; g = at + n_ * (d + deep); end = np.array([-LEFT, do["end"]])
        for i in range(7):                                 # along the rocker to near its end, then harder and harder there, by where the fingers are seen to stand
            self.go(g, q); im, T = look(); cv2.imwrite(str(hand.PICS / f"press_{n}_in{i}.jpg"), im); v = wall.under(im); q = self.at(); self.say(f"{deep:.1f} cm in: fingers {None if v is None else v.round(1)} right, down of the middle, wanted {end}")
            if deep >= do["deep"]:
                break
            by = np.zeros(2) if v is None else np.clip(end - v, -2.5, 2.5); more = 1. if np.abs(by).max() < 1 else 0.; more = min(more, do["deep"] - deep) if i < 4 else 1.
            deep += more; g = g + R @ [by[0], by[1] + RISE * more, more]
        q = self.at(); u = reach.axes(q); self.go(u[0] + reach.ENDS * u[3] - n_ * 4, q); joints(self.ready)      # straight back out, not brushing over the rocker

    def run(self, s, wants):
        """Every wanted state in turn, two presses at most for each."""
        self.ready = before(s["at"] - BASE, s["into"]); joints(C["way"]); out = []
        try:
            joints(self.ready); now, *see = self.state()
            for want in wants:
                k = 0
                while now != want and k < 2:
                    self.once(want, *see); k += 1; self.n += 1; now, *see = self.state()
                out.append((want, k if now == want else None)); self.say(f"{want}: {'already' if not k else f'{k} press(es)' if now == want else 'NOT done'}")
                if now != want:
                    break
        finally:                                           # never left standing before the wall
            q = self.at(); t, _, _, p = reach.axes(q); self.level = p; self.go(t + reach.ENDS * p - 4 * turned(np.array([1., 0, 0]), s["into"]), q); joints(C["way"]); hand.cmd("home")
        return out


def main(words):
    if words[0] == "look":
        look_round(); return True
    P = json.loads(FILE.read_text()); p = P[int(words[0]) - 1]; m = roam.Map(); s = close_in(m, p, square(m, p)) if "here" in words else approach(m, p, "dry" in words); FILE.write_text(json.dumps(P))
    if s is None:
        return True
    try:
        r = Press().run(s, [w for w in words[1:] if w in ("on", "off")])
    finally:                                               # whatever happened: free of the wall
        roam.post("head", pan=0., tilt=roam.DRIVE); move(m, m=-BACK / 100)
    print(f"switch {words[0]}: {r}"); return all(k is not None for _, k in r)


if __name__ == "__main__":
    try:
        sys.exit(0 if main(sys.argv[1:]) else 1)
    except hand.Stop as x:
        sys.exit(f"STOPPED: {x}")
