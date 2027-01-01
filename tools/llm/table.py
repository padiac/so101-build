"""Where the cube and the bowl stand, from one picture of the wrist camera of the arm on the cart.

The numbers in robots/cart_arm*.json ("table") come from 14 wrist pictures of one cube (P24): the camera's place on the
gripper, the table's height and tilt in the arm's frame, the bowl's size. They hold for this table and this cart
height; where the cart stands along the table does not matter.
"""
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

import camgeom as g

M = {}


def use(robot):
    """Take the table as measured from this arm: robots/<robot>.json. Returns that arm's places ("skill")."""
    c = json.loads((Path(__file__).resolve().parents[2] / "robots" / f"{robot}.json").read_text(encoding="utf-8"))
    M.clear(); M.update(c["table"], hand=c["hand"]); return c["skill"]


def on_table(p):
    """Points standing on the table (x, y in the arm's frame, height above the table) -> the arm's frame."""
    R = cv2.Rodrigues(np.array([*M["tilt"], 0.]))[0]; o = np.array([*M["at"], M["z"]])
    return (np.asarray(p, float) - [*M["at"], 0]) @ R.T + o


def flat(p):
    """The other way round: the arm's frame -> x, y and height above the table."""
    R = cv2.Rodrigues(np.array([*M["tilt"], 0.]))[0]; return (np.asarray(p, float) - [*M["at"], M["z"]]) @ R + [*M["at"], 0]


def cube(x, y, th, up=0.):
    return on_table(g.cube_corners(x, y, th, M["cube"], up))


def bowl(x, y, th):
    """The rim of the shallow yellow bowl, a box with round corners: x, y of its middle, th the direction of its long side."""
    b = M["bowl"]; r = b["corner"]; c, s = np.cos(np.radians(th)), np.sin(np.radians(th)); a = np.radians(np.arange(0, 360, 15))
    p = np.array([[i * (b["long"] / 2 - r), j * (b["wide"] / 2 - r)] for i in (-1, 1) for j in (-1, 1)])
    p = (p[:, None] + r * np.c_[np.cos(a), np.sin(a)]).reshape(-1, 2) @ [[c, s], [-s, c]] + [x, y]
    return on_table(np.c_[p, np.full(len(p), b["rim_h"])])


def room(p, d, b):
    """From p along the unit vector d: how far to the bowl's side (cm). p is in the bowl b = (x, y, th, ..)."""
    c, s = np.cos(np.radians(b[2])), np.sin(np.radians(b[2])); R = np.array([[c, s], [-s, c]])
    q, e = R @ (np.array(p[:2]) - b[:2]), R @ np.array(d); h = np.array([M["bowl"]["long"], M["bowl"]["wide"]]) / 2
    return float(min((h[i] - np.sign(e[i]) * q[i]) / abs(e[i]) for i in (0, 1) if abs(e[i]) > 1e-3))


def project(P, T):
    """camgeom.project, but points far outside the picture stay outside: the lens term alone folds them back in."""
    w = M["wrist"]; c = (P - T[:3, 3] * 100) @ T[:3, :3] @ cv2.Rodrigues(np.asarray(w["rvec"], float))[0].T + w["t"]
    u = c[:, :2] / np.maximum(c[:, 2:3], 2.); r2 = np.minimum((u ** 2).sum(1, keepdims=True), .9)
    return u * (1 + w["k1"] * r2) * w["f"] + (320, 240)


def white(im):
    """Make the white table white. Close over the yellow bowl the camera's own white balance turns everything blue:
    the brown cube came out pink, a black part blue, and the part was taken for the cube (2026-12-29)."""
    p = im.reshape(-1, 3).astype(np.float32); lo, hi = p.min(1), p.max(1); t = p[(hi > 150) & (hi < 250) & (hi - lo < .33 * hi) & (p[:, 0] > .85 * p[:, 2])]
    if len(t) < 5000:
        return im
    m = np.median(t, 0); return np.clip(im * (m.mean() / m), 0, 255).astype(np.uint8)


def outlines(im):
    """(cube outlines, bowl outline or None), convex, in pixels."""
    h, s, v = cv2.split(cv2.cvtColor(white(cv2.GaussianBlur(im, (5, 5), 0)), cv2.COLOR_BGR2HSV)); k = np.ones((5, 5), np.uint8)
    find = lambda m: cv2.findContours(cv2.morphologyEx(m.astype(np.uint8) * 255, cv2.MORPH_OPEN, k), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    H = lambda c: cv2.convexHull(c)[:, 0].astype(float)
    cs = [c for c in find((h > 17) & (h < 35) & (s > 70) & (v > 90)) if cv2.contourArea(H(c).astype(np.float32)) > 9000]
    b = H(max(cs, key=cv2.contourArea)) if cs else None; out = []
    for c in find((s > 60) & (v > 35) & ((h < 10) | (h > 40))):      # the shaded inside of the bowl is 12 to 17
        o = H(c); a = cv2.contourArea(c)
        if 1500 < a < 60000 and o[:, 1].max() < 420 and a / cv2.contourArea(o.astype(np.float32)) > .88:
            out.append(o)
    return out, b


def fit(shape, o, T, starts, hidden=None):
    """Least squares of a projected shape against an outline; sides cut off by the picture's edge do not count,
    nor those where another cube stands in front (hidden: a mask)."""
    p = o[np.argmax(o @ g.DIRS.T, 0)]; ok = (p[:, 0] > 5) & (p[:, 0] < 634) & (p[:, 1] > 5) & (p[:, 1] < 474)
    if hidden is not None:
        ok &= hidden[p[:, 1].astype(int).clip(0, 479), p[:, 0].astype(int).clip(0, 639)] == 0
    if ok.sum() < 6:
        return None, 99.
    err = lambda q: (g.support(project(shape(*q), T)) - g.support(o))[ok]; best = None
    for q0 in starts:
        r = least_squares(err, q0, x_scale=[1, 1, 20][:len(q0)], loss="soft_l1", f_scale=3)
        if best is None or r.cost < best.cost:
            best = r
    return best.x, float(np.sqrt(np.mean(err(best.x) ** 2)))


HUES = {"brown": (170, 12), "yellow": (18, 35), "green": (50, 92), "blue": (98, 128), "purple": (129, 160)}


def cubes(im, T, near):
    """Cubes on the table in a close picture, told apart by colour, so cubes that touch are fine: [(x, y, angle, misfit px, colour)].
    near: rough places [(x, y)], from the head camera; anything farther than 3 cm from all of them is something else."""
    h, s, v = cv2.split(cv2.cvtColor(white(cv2.GaussianBlur(im, (5, 5), 0)), cv2.COLOR_BGR2HSV)); out = []; masks = {}
    for name, (a, b) in HUES.items():
        m = ((h >= a) & (h <= b) if a < b else (h >= a) | (h <= b)) & (s > 75) & (v > 35)
        masks[name] = cv2.morphologyEx(m.astype(np.uint8) * 255, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    for name, m in masks.items():
        others = cv2.dilate(np.max([w for n, w in masks.items() if n != name], 0), np.ones((25, 25), np.uint8))
        for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            o = cv2.convexHull(c)[:, 0].astype(float); k = cv2.contourArea(o.astype(np.float32))
            if k < 4000 or cv2.contourArea(c) / k < .85:
                continue
            x, y = g.unproject_wrist(o.mean(0), M["z"] + 2, M["wrist"], T); starts = [(x, y, t) for t in (0, 30, 60)]; q, e = fit(cube, o, T, starts)
            if q is None or e > 4:                         # partly behind another cube: leave out the sides that touch it
                q, e = fit(cube, o, T, starts, others)
            if q is not None and e < 15 and min(np.hypot(q[0] - p[0], q[1] - p[1]) for p in near) < 3:
                out.append((float(q[0]), float(q[1]), float(q[2] % 90), e, name))
    return out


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
