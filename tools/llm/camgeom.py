"""Pinhole cameras (one radial term) and the cube seen through them.

Wrist camera: fixed to the gripper frame. Top camera: fixed to the base frame.
Both are solved from views of a cube by matching the outline of the projected
cube to the coloured outline in the image (support function in 16 directions).
"""
import json
from pathlib import Path
import cv2
import numpy as np
from scipy.optimize import least_squares

HERE = Path(__file__).resolve().parent
DIRS = np.stack([[np.cos(a), np.sin(a)] for a in np.arange(16) * np.pi / 8])


def cube_corners(x, y, th, size, z0):
    """8 corners, cm, base frame; (x, y) centre, th degrees, standing on z0."""
    h = size / 2; c, s = np.cos(np.radians(th)), np.sin(np.radians(th))
    p = np.array([[a, b] for a in (-h, h) for b in (-h, h)]) @ np.array([[c, s], [-s, c]]) + [x, y]
    return np.vstack([np.c_[p, np.full(4, z0)], np.c_[p, np.full(4, z0 + size)]])


def project(P, rvec, t, f, k1, T=None, centre=(320, 240)):
    """Points (cm, base) -> pixels. T: base<-gripper pose in metres, for the wrist camera."""
    if T is not None:
        P = (P - T[:3, 3] * 100) @ T[:3, :3]
    p = P @ cv2.Rodrigues(np.asarray(rvec, float))[0].T + t
    u = p[:, :2] / p[:, 2:3]
    r2 = (u ** 2).sum(1, keepdims=True)
    return u * (1 + k1 * r2) * f + centre


def support(pts):
    return (np.asarray(pts) @ DIRS.T).max(0)


def load():
    return json.loads((HERE / "cameras.json").read_text())


def save(**kw):
    p = HERE / "cameras.json"; d = json.loads(p.read_text()) if p.exists() else {}
    d.update(kw); p.write_text(json.dumps(d, indent=1))


def locate(h, cam, size, z0, guess, T=None, weight=None):
    """Cube x, y, angle from its outline h. Returns ((x, y, th mod 90), rms px)."""
    obs = support(h); w = np.ones(16) if weight is None else weight; best = None
    for th in (0, 22.5, 45, 67.5):
        r = least_squares(lambda q: w * (support(project(cube_corners(q[0], q[1], q[2], size, z0), T=T, **cam)) - obs),
                          [guess[0], guess[1], th], x_scale=[1, 1, 20], loss="soft_l1", f_scale=4)
        if best is None or r.cost < best.cost:
            best = r
    e = support(project(cube_corners(*best.x, size, z0), T=T, **cam)) - obs
    return (best.x[0], best.x[1], best.x[2] % 90), float(np.sqrt(np.mean((w * e) ** 2)))


def unproject(px, z, rvec, t, f, k1, centre=(320, 240)):
    """Pixels of a base-fixed camera -> x, y (cm) on the plane at height z."""
    d = (np.atleast_2d(px) - centre) / f; u = d.copy()
    for _ in range(20):
        u = d / (1 + k1 * (u ** 2).sum(1, keepdims=True))
    R = cv2.Rodrigues(np.asarray(rvec, float))[0]; o = -R.T @ np.asarray(t); r = np.c_[u, np.ones(len(u))] @ R
    return (o + r * ((z - o[2]) / r[:, 2:3]))[:, :2]


def face_pose(q, cam, size, z0):
    """x, y, angle mod 90 of a cube from the four image corners of its top face."""
    P = unproject(q, z0 + size, **cam); e = np.diff(np.vstack([P, P[:1]]), axis=0)
    a = np.degrees(np.arctan2(e[:, 1], e[:, 0])); w = np.linalg.norm(e, axis=1)
    th = np.degrees(np.angle((w * np.exp(4j * np.radians(a))).sum())) / 4
    return float(P[:, 0].mean()), float(P[:, 1].mean()), float(th % 90)


def unproject_wrist(px, z, cam, T):
    """Pixel of the wrist camera -> x, y (cm) on the plane at height z, given the gripper pose T (m)."""
    R = cv2.Rodrigues(np.asarray(cam["rvec"], float))[0]; t = np.asarray(cam["t"], float)
    d = (np.atleast_2d(px) - cam.get("centre", (320, 240))) / cam["f"]; u = d.copy()
    for _ in range(20):
        u = d / (1 + cam["k1"] * (u ** 2).sum(1, keepdims=True))
    o_g = -R.T @ t; r_g = np.c_[u, np.ones(len(u))] @ R                # in the gripper frame, cm
    o = T[:3, :3] @ o_g + T[:3, 3] * 100; r = r_g @ T[:3, :3].T
    return (o + r * ((z - o[2]) / r[:, 2:3]))[0, :2]
