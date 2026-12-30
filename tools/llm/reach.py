"""Works out poses for either arm, for any thing and any task. It moves nothing: step.py does, with the joints printed here.

    reach.py ARM grip X Y Z JAW [POINT] [wide=1] [deep=1]     the hand that has the point X Y Z between its fingers
    reach.py ARM bring X Y Z NORMAL to X Y Z NORMAL           something is in this hand now, its middle at X Y Z and one face looking along
                                                              NORMAL: the hand that has it there, with that face looking the other way
    reach.py ARM shift LEFT UP AHEAD                          the hand as it is now, moved by cm as seen in its wrist picture
    reach.py ARM other X Y Z [NORMAL]                         a place in this arm's numbers -> in the other arm's
    reach.py ARM meet X Y Z NORMAL RIM [wide=1] [deep=1]      this hand holds something with a flat edge, RIM cm from its middle: poses of BOTH
                                                              hands in which the other one can grip that edge

A direction (JAW, POINT, NORMAL) is HEADING,ELEVATION in degrees in that arm's numbers: up is 0,90; straight ahead of the arm and level 0,0.
JAW is the line from finger to finger: across the two faces to be gripped; POINT is where the fingers point, left out = whatever is reached
best. X Y Z of `grip` is the edge (or the side) where the fingers come in, `deep` how far their ends reach past it. from=PAN,LIFT,ELBOW,FLEX,ROLL
uses that pose in place of the arm's own now, for planning ahead.

A task is made of these: handing over = `meet`, then `bring` for the putting down; turning over = `grip` the edge, `bring` with the face down.
Places are good to about 1 cm: the wrist picture decides at the end.
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "kinematics")]
import arm_server as A  # noqa: E402
import head  # noqa: E402

ROBOT = {"left": "cart_arm", "right": "cart_arm_2"}
LOW = np.array([-66, -98, -93, -28, -143.])                # a little inside what the server lets `joints` do
HIGH = {"left": np.array([66, 73, 94, 100, 23.]), "right": np.array([66, 73, 94, 100, -2.])}
ENDS = 1.3                                                 # cm from the "tip" to the ends of the fingers (hand.FINGER)
GAP = .3                                                   # cm left between the fixed finger and the thing
SEEN = {"left": -.3, "right": .7}                          # cm the ends really are toward the picture's top (-: bottom) of where the numbers have them. left: as in step.ring, right: one slanted grip (12-30)
LEVEL = 7., 14.                                            # cm, heights at which two hands meet: clear of the table, low enough to put down soon
SEEDS = [(p, *s) for p in (-35, 0, 35) for s in ((0, 20, 60, -30), (20, 20, 30, -5), (40, 0, -20, -130), (-30, 70, 70, -90), (45, -20, 90, -5), (10, 60, 90, -140))]


def way(text):
    h, e = np.radians([float(v) for v in text.split(",")]); return np.array([np.cos(e) * np.cos(h), np.cos(e) * np.sin(h), np.sin(e)])


def said(v):
    v = v / np.linalg.norm(v); return f"{np.degrees(np.arctan2(v[1], v[0])):.0f},{np.degrees(np.arcsin(np.clip(v[2], -1, 1))):.0f}"


def angle(a, b):
    return float(np.degrees(np.arccos(np.clip(a @ b / np.linalg.norm(a) / np.linalg.norm(b), -1, 1))))


def axes(q):
    """Tip (cm), toward the fixed finger, up in the wrist picture, ahead."""
    T = A.tip(q); u, p = T[:3, 0], T[:3, 2]; return T[:3, 3] * 100, u, np.cross(p, u), p


def between(arm, q, wide, deep):
    """The point of the edge that is between the fingers in pose q."""
    t, u, f, p = axes(q); return t - (wide / 2 + GAP) * u + (ENDS - deep) * p + SEEN[arm] * f


def best(e, arm, seeds, n=60):
    lo, hi = LOW, HIGH[arm]; r = sorted((least_squares(e, np.clip(s, lo + .1, hi - .1), bounds=(lo, hi), max_nfev=n) for s in seeds), key=lambda g: g.cost)
    return r


def grip(arm, at, jaw, point=None, wide=1., deep=1.):
    """Poses, best first: (joints, cm off, degrees the jaw is off, degrees the fingers point off)."""
    out = []
    for s in (1, -1):
        def e(q):
            t, u, f, p = axes(q); return np.r_[4 * (between(arm, q, wide, deep) - at), 8 * (u - s * jaw), 4 * (p - point) if point is not None else 0]
        for g in best(e, arm, SEEDS)[:4]:
            t, u, f, p = axes(g.x); o = (g.x, float(np.linalg.norm(between(arm, g.x, wide, deep) - at)), angle(u, s * jaw), angle(p, point) if point is not None else 0.)
            if not any(np.abs(o[0] - k[0]).max() < 12 for k in out):
                out.append(o)
    return sorted(out, key=lambda o: o[1] * 5 + o[2] + o[3])[:4]


def bring(arm, q0, a, na, b, nb):
    """The thing stays in the hand as it is. Turning about its own normal is free."""
    t, u, f, p = axes(q0); R0 = np.c_[u, f, p]; off, n = R0.T @ (a - t), R0.T @ na
    def e(q):
        t, u, f, p = axes(q); R = np.c_[u, f, p]; return np.r_[2 * (t + R @ off - b), 8 * (R @ n - nb), .002 * (q - q0)]
    out = []
    for g in best(e, arm, [q0, *SEEDS]):
        t, u, f, p = axes(g.x); R = np.c_[u, f, p]; o = (g.x, float(np.linalg.norm(t + R @ off - b)), angle(R @ n, nb))
        if not any(np.abs(o[0] - k[0]).max() < 12 for k in out):
            out.append(o)
    return sorted(out, key=lambda o: o[1] * 5 + o[2])[:4]


def shift(arm, q0, d, aim=4.):
    """aim: how much it matters that the fingers go on pointing the same way; the jaw always stays as it is. For drawing back, .6 will do.
    Returns joints, cm off, degrees the jaw (with aim under 1) or anything (else) has turned."""
    t0, u, f, p = axes(q0); want = t0 + d[0] * u + d[1] * f + d[2] * p
    def e(q):
        t, a, _, c = axes(q); return np.r_[3 * (t - want), 4 * (a - u), aim * (c - p)]
    g = best(e, arm, [q0])[0]; t, a, _, c = axes(g.x); return g.x, float(np.linalg.norm(t - want)), max(angle(a, u), angle(c, p) if aim >= 1 else 0)


def across(arm):
    """The turn and the move between the two arms, through the head camera both were matched to: other = R @ p + o for directions and (nearly) places."""
    a, b = head.match(ROBOT[arm]), head.match(ROBOT["right" if arm == "left" else "left"])
    def place(p):
        q = np.array(p[:2]) - [3.9, 0]; r = np.hypot(*q); q = q * (r + a["short"]) / r; d = q + [3.9 - a["at"][0], -a["at"][1]]; t = np.radians(a["turn"])
        c, s = np.cos(t), np.sin(t); return np.r_[head.to_arm(np.array([[c, s], [-s, c]]) @ d, b), p[2]]
    t = np.radians(b["turn"] - a["turn"]); c, s = np.cos(t), np.sin(t); return place, np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])


def body(q):
    """Points along a hand: its wrist camera and the arm behind the fingers. Two hands must stay clear of each other there."""
    t, u, f, p = axes(q); return np.array([t - 7 * p, t - 12 * p, t - 17 * p, t - 6.5 * p + 5.3 * f])


def meet(arm, q0, a, na, rim, wide=1., deep=1.):
    two = "right" if arm == "left" else "left"; place, G = across(arm); t, u, f, p = axes(q0); R0 = np.c_[u, f, p]; off, n = R0.T @ (a - t), R0.T @ na
    lo, hi = np.r_[LOW, LOW], np.r_[HIGH[arm], HIGH[two]]; rng = np.random.default_rng(0); out = []
    def parts(x):
        t, u, f, p = axes(x[:5]); R = np.c_[u, f, p]; c, k = t + R @ off, R @ n; c2, k2 = place(c), G @ k; T, U, F, P = axes(x[5:]); i = P - P @ k2 * k2; i /= np.linalg.norm(i) + 1e-6
        gap = np.linalg.norm(np.array([place(v) for v in body(x[:5])])[:, None] - body(x[5:])[None], axis=2)
        return c, c2 - rim * i, k2, U, between(two, x[5:], wide, deep), gap
    side = 1 if arm == "right" else -1
    for i in range(48):
        x0 = np.r_[rng.uniform([10, -40, 0, 20, -140], [50, 40, 80, 95, 20]) * [side * -1, 1, 1, 1, 1], rng.uniform([10, -50, 0, -20, -140], [50, 40, 80, 95, -3]) * [side, 1, 1, 1, 1]]
        def e(x, s=1 if i % 2 else -1):
            c, edge, k2, U, mid, gap = parts(x); return np.r_[3 * (mid - edge), 8 * (U - s * k2), 1.5 * max(0, LEVEL[0] - c[2], c[2] - LEVEL[1]), .2 * max(0, abs(x[0]) - 46), .7 * np.maximum(0, 7.5 - gap).ravel(), .004 * (x - np.r_[q0, x0[5:]])]
        g = least_squares(e, np.clip(x0, lo + .1, hi - .1), bounds=(lo, hi), max_nfev=40); c, edge, k2, U, mid, gap = parts(g.x)
        out.append((g.x[:5], g.x[5:], float(np.linalg.norm(mid - edge)), min(angle(U, k2), angle(U, -k2)), float(gap.min()), c))
    out.sort(key=lambda o: o[2] * 5 + o[3] + 5 * max(0, 6 - o[4])); keep = []
    for o in out:
        if len(keep) == 3 or o[2] > .5 or o[3] > 10:
            break
        if max(shift(two, o[1], (0, 0, -4), .6)[1:]) > 10:     # the hand that takes it must be able to come straight in from 4 cm back
            continue
        if not any(np.abs(np.r_[o[0], o[1]] - np.r_[k[0], k[1]]).max() < 15 for k in keep):
            keep.append(o)
    return two, keep[:3]


def text(q):
    return '"joints ' + " ".join(f"{v:.1f}" for v in q) + '"'


def verdict(cm, deg):
    return "" if cm < .5 and deg < 10 else "   NOT reached"


def main(arm, word, *a):
    opt = dict(v.split("=") for v in a if "=" in v); a = [v for v in a if "=" not in v]; wide, deep = float(opt.get("wide", 1)), float(opt.get("deep", 1))
    xyz = lambda i: np.array([float(v) for v in a[i:i + 3]])
    if "from" in opt:
        q0 = np.array([float(v) for v in opt["from"].split(",")])
    elif word in ("bring", "shift", "meet"):
        import arm as link
        link.ARM = arm; q0 = np.array(list(link.send("state")["joints"].values())[:5])
    if word == "grip":
        for q, cm, j, p in grip(arm, xyz(0), way(a[3]), way(a[4]) if len(a) > 4 else None, wide, deep):
            print(text(q), f"  {cm:.1f} cm off, jaw {j:.0f} off, pointing {said(axes(q)[3])}" + (f", {p:.0f} off" if len(a) > 4 else ""), verdict(cm, max(j, p)))
    elif word == "bring":
        for q, cm, d in bring(arm, q0, xyz(0), way(a[3]), xyz(5), way(a[8])):
            print(text(q), f"  {cm:.1f} cm off, face {d:.0f} degrees off, pointing {said(axes(q)[3])}", verdict(cm, d))
    elif word == "shift":
        q, cm, d = shift(arm, q0, xyz(0)); print(text(q), f"  {cm:.1f} cm off, turned {d:.0f}", verdict(cm, d))
    elif word == "other":
        place, G = across(arm); print("place", np.round(place(xyz(0)), 1).tolist(), "direction " + said(G @ way(a[3])) if len(a) > 3 else "")
    elif word == "meet":
        two, best3 = meet(arm, q0, xyz(0), way(a[3]), float(a[4]), wide, deep)
        for l, r, cm, d, gap, c in best3:
            print(f"{arm} {text(l)}  {two} {text(r)}   {cm:.1f} cm off, jaw {d:.0f} off, hands {gap:.0f} cm apart, thing at {np.round(c, 1).tolist()}", verdict(cm, d))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(*sys.argv[1:]) if len(sys.argv) > 2 else print(__doc__)
