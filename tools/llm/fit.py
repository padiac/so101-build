"""How far to turn and shift what is held so that it drops into its hole, from corners read off ONE wrist picture. Moves nothing.

    python tools/llm/fit.py star "[[313,245],[457,275]]" "[[317,38],[466,138],[410,290]]" 2.9 -0.5

KIND (shapes.KINDS)   corners of the piece, pixels   corners of its hole, pixels   HANG: fingertip to the corners seen on the piece, cm
RIM: height of the hole's rim in the arm's numbers. For HANG take the edge you can really see: the underside at the front (2.9 for the three pieces), the upper side elsewhere (1.8). HANG and RIM may be 5 mm off: the pictures correct them.
Prints the ways that need least turning: do the turn first (step.py), then left / forward. Look and run it again when lower.
First used 2026-12-29: star and hexagon, second arm, each in at the first try. What was left over came to 1-2 mm.
"""
import json
import sys

import numpy as np
from scipy.optimize import least_squares

import hand
import shapes
import table


def main(kind, piece, hole, hang, rim):
    st = hand.send("state"); table.use(st["robot"]); T = hand.pose(st); tip = T[:3, 3] * 100; yaw = st["yaw"]; foot, opening, sym = shapes.KINDS[kind][:3]
    corners = lambda P: P[np.hypot(*P.T) > .9 * np.hypot(*P.T).max()]
    seen = lambda q, o, z: table.project(np.c_[shapes.move(o, q), np.full(len(o), z)], T)
    near = lambda C, o: np.concatenate([C[np.argmin(((C - p) ** 2).sum(1))] - p for p in o])

    def fit(px, o, z, w, c):
        o = corners(o); px = np.array(px, float)
        r = min((least_squares(lambda v: np.r_[near(seen(v[:3], o, v[3]), px), (v[3] - z) * w], [c[0] + i, c[1] + j, a, z])
                 for i in (-3, 0, 3) for j in (-3, 0, 3) for a in range(0, sym, 12)), key=lambda r: r.cost)
        return r.x, np.abs(r.fun).max()
    u, f = np.array(hand.unit(yaw)), np.array(hand.unit(yaw - 90)); at = tip[:2] - hand.opens(st["gripper"]) / 2 * u
    p, e1 = fit(piece, foot, tip[2] - hang, 20, at); h, e2 = fit(hole, opening, rim, 4, at + 3 * f)
    print(f"piece {np.round(p, 1)} fits to {e1:.0f} px, hole {np.round(h, 1)} to {e2:.0f} px (over 12 px: a corner was misread); piece {p[3] - h[3]:.1f} cm over the rim")
    t = shapes.near_turn(h[2] - p[2], sym)
    for t in (t, t - (np.sign(t) or 1) * sym):
        c, s = np.cos(np.radians(t)), np.sin(np.radians(t)); d = h[:2] - tip[:2] - np.array([[c, -s], [s, c]]) @ (p[:2] - tip[:2])
        print(f"turn {t:.1f}, then left {d @ hand.unit(yaw + t):.2f} forward {d @ hand.unit(yaw + t - 90):.2f}   (hand then at yaw {yaw + t:.0f})")


if __name__ == "__main__":
    main(sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]))
