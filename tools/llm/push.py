"""Where to push a flat thing that lies crooked, so that it turns and slides home by itself (the owner, 2026-12-31: like the T block; push the corner that sticks out).

A push through the middle only slides the thing; a push beside the middle turns it too. Friction holds it back evenly, so a push at r from the middle along n gives
the speed n and the turn (r x n) / GRIP**2. `best` tries places along all edges and how far, and returns the push after which the corners are nearest to home.
"""
import numpy as np

GRIP = 6.                                                  # cm: how hard it is to turn against how hard to slide; about .4 of the side of a square


def moved(pose, r, n, far, steps=20):
    """The pose after the finger at r (from the middle, arm directions) went `far` cm along n; the place on the thing stays the same, the finger's way too."""
    x, y, a = pose; p = np.array([x, y]) + r; c = np.array([x, y]); turn = 0.
    for _ in range(steps):
        q = p - c; w = (q[0] * n[1] - q[1] * n[0]) / GRIP ** 2; s = far / steps / (1 + (q[0] * n[1] - q[1] * n[0]) ** 2 / GRIP ** 2); c = c + s * n; turn += s * w; p = p + far / steps * n
    return np.array([*c, a + np.degrees(turn)])


def off(pose, goal, half=7.5):
    """How far the corners are from home, cm (mean); a square fits every quarter turn only if the caller says so, here it does not."""
    k = half * np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)]); turn = lambda v: (k @ np.array([[np.cos(t := np.radians(v[2])), np.sin(t)], [-np.sin(t), np.cos(t)]])) + v[:2]
    return float(np.hypot(*(turn(pose) - turn(goal)).T).mean())


def best(pose, goal, can=lambda p, n: True, half=7.5, edge=6.3, most=6.):
    """(corners off afterwards, place, direction, how far, pose afterwards) of the best single push; can(place, direction): whether a hand gets there."""
    a = np.radians(pose[2]); out = (off(pose, goal, half), None, None, 0, np.array(pose, float))
    for k in range(4):
        m = np.array([np.cos(a + k * np.pi / 2), np.sin(a + k * np.pi / 2)]); t = np.array([-m[1], m[0]])
        for s in np.linspace(-edge, edge, 13):
            r = half * m + s * t; ok = None
            for far in np.arange(.4, most, .2):
                v = moved(pose, r, -m, far); e = off(v, goal, half)
                if e < out[0] - .02:
                    ok = can(np.array(pose[:2]) + r, -m) if ok is None else ok
                    if not ok:
                        break
                    out = e, np.array(pose[:2]) + r, -m, far, v
    return out


if __name__ == "__main__":
    v, g = np.array([0, 0, 25.]), np.array([0, 0, 0.])
    for _ in range(5):
        e, p, n, far, w = best(v, g); print("off", round(off(v, g), 2), "->", round(e, 2), None if p is None else (p.round(1), n.round(2), round(far, 1)), w.round(1)); v = w
