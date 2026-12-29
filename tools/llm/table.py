"""Where the cube and the bowl stand, from one picture of the wrist camera of the arm on the cart.

The numbers in robots/cart_arm.json ("table") come from 14 wrist pictures of one cube (P24): the camera's place on the
gripper, the table's height and tilt in the arm's frame, the bowl's size. They hold for this table and this cart
height; where the cart stands along the table does not matter.
"""
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

import camgeom as g

M = json.loads((Path(__file__).resolve().parents[2] / "robots" / "cart_arm.json").read_text(encoding="utf-8")).get("table")


def on_table(p):
    """Points standing on the table (x, y in the arm's frame, height above the table) -> the arm's frame."""
    R = cv2.Rodrigues(np.array([*M["tilt"], 0.]))[0]; o = np.array([*M["at"], M["z"]])
    return (np.asarray(p, float) - [*M["at"], 0]) @ R.T + o


def cube(x, y, th, up=0.):
    return on_table(g.cube_corners(x, y, th, M["cube"], up))


def bowl(x, y, th):
    """The shallow yellow bowl, a box in effect: x, y of its middle, th the direction of its long side."""
    b = M["bowl"]; c, s = np.cos(np.radians(th)), np.sin(np.radians(th))
    p = np.array([[i * b["long"] / 2, j * b["wide"] / 2] for i in (-1, 1) for j in (-1, 1)]) @ [[c, s], [-s, c]] + [x, y]
    return on_table(np.c_[p, np.full(4, b["rim_h"])])


def room(p, d, b):
    """From p along the unit vector d: how far to the bowl's side (cm). p is in the bowl b = (x, y, th, ..)."""
    c, s = np.cos(np.radians(b[2])), np.sin(np.radians(b[2])); R = np.array([[c, s], [-s, c]])
    q, e = R @ (np.array(p[:2]) - b[:2]), R @ np.array(d); h = np.array([M["bowl"]["long"], M["bowl"]["wide"]]) / 2
    return float(min((h[i] - np.sign(e[i]) * q[i]) / abs(e[i]) for i in (0, 1) if abs(e[i]) > 1e-3))


def project(P, T):
    """camgeom.project, but points far outside the picture stay outside: the lens term alone folds them back in."""
    w = M["wrist"]; c = (P - T[:3, 3] * 100) @ T[:3, :3] @ cv2.Rodrigues(np.asarray(w["rvec"], float))[0].T + w["t"]
    u = c[:, :2] / np.maximum(c[:, 2:3], 2.); r2 = np.minimum((u ** 2).sum(1, keepdims=True), .5)
    return u * (1 + w["k1"] * r2) * w["f"] + (320, 240)


def outlines(im):
    """(cube outlines, bowl outline or None), convex, in pixels."""
    h, s, v = cv2.split(cv2.cvtColor(cv2.GaussianBlur(im, (5, 5), 0), cv2.COLOR_BGR2HSV)); k = np.ones((5, 5), np.uint8)
    find = lambda m: cv2.findContours(cv2.morphologyEx(m.astype(np.uint8) * 255, cv2.MORPH_OPEN, k), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    H = lambda c: cv2.convexHull(c)[:, 0].astype(float)
    cs = [c for c in find((h > 17) & (h < 35) & (s > 70) & (v > 90)) if cv2.contourArea(H(c).astype(np.float32)) > 9000]
    b = H(max(cs, key=cv2.contourArea)) if cs else None; out = []
    for c in find((s > 60) & (v > 35) & ((h < 10) | (h > 40))):      # the shaded inside of the bowl is 12 to 17
        o = H(c); a = cv2.contourArea(c)
        if 1500 < a < 60000 and o[:, 1].max() < 420 and a / cv2.contourArea(o.astype(np.float32)) > .88:
            out.append(o)
    return out, b


def fit(shape, o, T, starts):
    """Least squares of a projected shape against an outline; sides cut off by the picture's edge do not count."""
    p = o[np.argmax(o @ g.DIRS.T, 0)]; ok = (p[:, 0] > 5) & (p[:, 0] < 634) & (p[:, 1] > 5) & (p[:, 1] < 474)
    if ok.sum() < 6:
        return None, 99.
    err = lambda q: (g.support(project(shape(*q), T)) - g.support(o))[ok]; best = None
    for q0 in starts:
        r = least_squares(err, q0, x_scale=[1, 1, 20][:len(q0)], loss="soft_l1", f_scale=3)
        if best is None or r.cost < best.cost:
            best = r
    return best.x, float(np.sqrt(np.mean(err(best.x) ** 2)))


def find(im, T, in_bowl=None):
    """{"cube": (x, y, angle, misfit px, in the bowl?) or None, "bowl": (x, y, angle, misfit px) or None}; T: gripper pose, metres.
    in_bowl: known from an earlier picture (close up, the bowl may not be whole)."""
    cubes, b = outlines(im); best = spot = None
    if b is not None:
        x, y = g.unproject_wrist(b.mean(0), M["z"] + 4, M["wrist"], T); q, e = fit(bowl, b, T, [(x, y, a) for a in (0, 45, 90, 135)])
        spot = (float(q[0]), float(q[1]), float(q[2] % 180), e) if q is not None and e < 20 else None
    for o in cubes:
        inside = in_bowl if in_bowl is not None else b is not None and cv2.pointPolygonTest(b.astype(np.float32), tuple(map(float, o.mean(0))), False) > 0
        up = M["bowl"]["floor"] if inside else 0.; x, y = g.unproject_wrist(o.mean(0), M["z"] + up + 2, M["wrist"], T)
        q, e = fit(lambda *p: cube(*p, up), o, T, [(x, y, a) for a in (0, 30, 60)])
        if q is not None and e < 9 and (best is None or e < best[3]):
            best = (float(q[0]), float(q[1]), float(q[2] % 90), e, bool(inside))
    return {"cube": best, "bowl": spot}
