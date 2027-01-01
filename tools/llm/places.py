"""Finds things on walls, doors, cupboards, and how big they are: SAM's outline in the head picture, depth for the surface they are on. Knows no object.

    here(im, z, pan, tilt, mask)            what this outline is: {"at": (ahead, left, up from the camera) cm from the wheels, "into": degrees the surface
                                            lies ahead of the cart, "size": (wide, high) cm, "mask", "mid": its middle in the picture}
    like(im, z, pan, tilt, size, by=None)   everything of about that size; by: only what is within 25 cm of that place, the nearest first
"""
import cv2
import numpy as np

import eyes
import roam
from eyes import head


def cart(P, pan, tilt):
    """From the head's depth camera to the cart: cm ahead of the wheels, left, up from the camera."""
    d = np.radians(roam.PITCH + tilt); cx, cy, a = roam.camera(pan); f, l = P[..., 2] * np.cos(d) - P[..., 1] * np.sin(d), -P[..., 0]
    return np.stack([f * np.cos(a) - l * np.sin(a) + cx, f * np.sin(a) + l * np.cos(a) + cy, -P[..., 1] * np.cos(d) - P[..., 2] * np.sin(d)], -1)


def points(z, shape):
    """Every depth point, and which pixel of the colour picture it is in."""
    y, x = np.mgrid[0:head.H:2, 0:head.W:2]; d = z[::2, ::2]; ok = ~np.isnan(d); d = d[ok]; P = np.c_[(x[ok] - head.W / 2) * d / head.FX, (y[ok] - head.H / 2) * d / head.FY, d]
    p = np.round(eyes.lens(P)).astype(int); ok = (p >= 0).all(1) & (p[:, 0] < shape[1]) & (p[:, 1] < shape[0]); return P[ok], p[ok]


def here(im, z, pan, tilt, mask, cloud=None):
    P, p = cloud or points(z, im.shape); v, u = np.nonzero(mask)
    if len(u) < 50:
        return None
    big = max(np.ptp(u), np.ptp(v)); r = int(big * .15) + 12; box = np.s_[max(v.min() - r, 0):v.max() + r, max(u.min() - r, 0):u.max() + r]
    wide = np.zeros(mask.shape, np.uint8); wide[box] = cv2.dilate(mask[box].astype(np.uint8), np.ones((2 * r + 1, 2 * r + 1), np.uint8)); near = P[wide[p[:, 1], p[:, 0]] > 0]; on = P[mask[p[:, 1], p[:, 0]]]
    if len(near) < 80:
        return None
    C = np.median(on if len(on) > 20 else near, 0); near = near[np.linalg.norm(near - C, axis=1) < big * C[2] / eyes.LENS[6] * .8 + 4]      # not what stands behind or before it
    for _ in range(3):
        if len(near) < 80:
            return None
        A = near.mean(0); n = np.linalg.svd(near[::max(len(near) // 1500, 1)] - A, full_matrices=False)[2][2]; e = np.abs((near - A) @ n); near = near[e < max(.4, 2 * e.std())]
    around = P[np.linalg.norm(P - C, axis=1) < max(11., big * C[2] / eyes.LENS[6] * .8)]      # which way it faces, from as much of the wall as there is: by a small thing's own rim it was 5 to 20 degrees off (2026-12-31)
    for t in (1.5, .8, .5):
        q = around[np.abs((around - A) @ n) < t]
        if len(q) < 80:
            break
        A = q.mean(0); n = np.linalg.svd(q[::max(len(q) // 1500, 1)] - A, full_matrices=False)[2][2]
    n = n * np.sign(n @ C); d = np.radians(roam.PITCH + tilt); down = np.array([0, np.cos(d), np.sin(d)])
    if abs(n @ down) > .7:                                 # lies flat, like a table: eyes.py is for those
        return None
    right = np.cross(down, n); right /= np.linalg.norm(right); below = np.cross(n, right); k = slice(None, None, max(len(u) // 4000, 1))
    ray = np.c_[(np.c_[u[k], v[k]] - eyes.LENS[7:9]) / eyes.LENS[6], np.ones(len(u[k]))]; R = cv2.Rodrigues(np.array(eyes.LENS[:3]))[0]; o = -R.T @ eyes.LENS[3:6]; ray = ray @ R      # its pixels' rays, met with the surface
    c = o + ray * (((A - o) @ n) / (ray @ n))[:, None]; (a0, a1), (b0, b1) = (np.percentile(c @ q, (.7, 99.3)) for q in (right, below)); m = right * (a0 + a1) / 2 + below * (b0 + b1) / 2 + n * (A @ n)
    a, b = cart(m, pan, tilt), cart(m + n, pan, tilt); return {"at": a, "into": float(np.degrees(np.arctan2(*(b - a)[1::-1]))), "size": (round(float(a1 - a0), 1), round(float(b1 - b0), 1)), "mask": mask, "mid": (int(u.mean()), int(v.mean()))}


def like(im, z, pan, tilt, size, by=None, step=32, half=None):
    """half: enlarge only so many pixels around the picture's middle, when the head was turned to it: from 65 cm in the whole picture only a switch's
    plate got an outline, not the button in it (2026-12-31)."""
    H, W = im.shape[:2]; x0, y0, w_, h_ = (0, 0, W, H) if half is None else (max(W // 2 - int(half * 1.5), 0), max(H // 2 - int(half), 0), min(int(half * 3), W), min(int(half * 2), H)); step = step if half is None else max(w_ // 24, 4); cloud = points(z, im.shape); P, p = cloud; near = np.full((H, W), 0, np.float32); near[p[:, 1], p[:, 0]] = P[:, 2]; near = cv2.dilate(near, np.ones((5, 5)))
    L, S = eyes.ask(im[y0:y0 + h_, x0:x0 + w_], [[(x, y)] for y in range(step // 2, h_, step) for x in range(step // 2, w_, step)]); L, S = L.flatten(0, 1), S.flatten(); M = L > 0; f = eyes.LENS[6]
    X, Y = M.any(1), M.any(2); a = [q.float().argmax(1).cpu().numpy() for q in (X, Y)]; b = [255 - q.flip(1).float().argmax(1).cpu().numpy() for q in (X, Y)]; out = []; seen = []; s = S.cpu().numpy()
    for i in np.argsort(-s):
        u0, v0, u1, v1 = x0 + a[0][i] * w_ / 256, y0 + a[1][i] * h_ / 256, x0 + (b[0][i] + 1) * w_ / 256, y0 + (b[1][i] + 1) * h_ / 256
        if s[i] < .5 or u0 < x0 + 3 or v0 < y0 + 3 or u1 > x0 + w_ - 4 or v1 > y0 + h_ - 4 or any(np.abs(np.array(q) - (u0, v0, u1, v1)).max() < 6 for q in seen):
            continue
        d = near[int((v0 + v1) / 2), int((u0 + u1) / 2)]; w, h = (u1 - u0) * d / f, (v1 - v0) * d / f        # roughly, before measuring it
        if not (.3 < w / size[0] < 1.5 and .65 < h / size[1] < 1.6):
            continue
        seen.append((u0, v0, u1, v1)); m = np.zeros((H, W), bool); m[y0:y0 + h_, x0:x0 + w_] = eyes.full(L[i], (h_, w_)); t = here(im, z, pan, tilt, m, cloud)
        if t is None or abs(t["size"][0] / size[0] - 1) > .2 or abs(t["size"][1] / size[1] - 1) > .18 or t["mask"].sum() < .6 * (u1 - u0) * (v1 - v0) * .6:
            continue
        t["off"] = float(np.hypot(*(t["at"][:2] - by[:2]))) if by is not None else 0.
        if t["off"] < 25 and not any(np.linalg.norm(t["at"] - o["at"]) < 6 for o in out):
            t["score"] = float(s[i]); out.append(t)
    return sorted(out, key=lambda t: t["off"])
