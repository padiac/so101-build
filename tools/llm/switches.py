"""Finds rocker light switches in a picture, with no picture of that wall stored: SAM's outlines, the known size of the plate, depth for the wall.

    head camera:  plates(im, z, pan, tilt) -> [{"at": (ahead, left, up) in cm from the wheels, "into": degrees the wall lies ahead of the cart, "px"}]
    wrist camera: rocker(im) -> corners of the frame round the rocker; compared by flat() and alike()
"""
import cv2
import numpy as np

import eyes
import roam
from eyes import head

PLATE, FRAME = (7.8, 12.2), (3.3, 6.66)                     # cm, wide and high (Leviton Decora)


def quad(mask):
    """Corners of a four-sided outline, top left first, clockwise; and how well it is four-sided (1: exactly)."""
    c = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
    if not c:
        return None, 9.
    c = max(c, key=cv2.contourArea); h = cv2.convexHull(c)
    for e in np.arange(.02, .12, .01):
        q = cv2.approxPolyDP(h, e * cv2.arcLength(h, True), True)
        if len(q) == 4:
            q = q.reshape(-1, 2).astype(float); q = q[np.argsort(np.arctan2(*(q - q.mean(0)).T[::-1]))]; q = np.roll(q, -int(np.argmin(q.sum(1))), 0)
            return q, cv2.contourArea(c) / max(cv2.contourArea(q.astype(np.float32)), 1)
    return None, 9.


def upright(im, step, small, big, tall):
    """Four-sided outlines higher than wide, by a grid of points: [(corners, area, score)]."""
    H, W = im.shape[:2]; L, S = eyes.ask(im, [[(x, y)] for y in range(step // 2, H, step) for x in range(step // 2, W, step)]); L, S = L.flatten(0, 1), S.flatten(); a = (L > 0).sum((-1, -2)) * (H * W / 65536); out = []
    for i in ((a > small) & (a < big) & (S > .5)).nonzero().flatten().tolist():
        q, fit = quad(eyes.full(L[i], (H, W)))
        if q is None or not .85 < fit < 1.2:
            continue
        w, h = (np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) / 2, (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) / 2
        if tall[0] < h / max(w, 1) < tall[1] and min(q[:, 0].min(), q[:, 1].min()) > 3 and q[:, 0].max() < W - 4 and q[:, 1].max() < H - 4:
            out.append((q, float(a[i]), float(S[i])))
    return out


def cart(P, pan, tilt):
    """From the head's depth camera to the cart: cm ahead of the wheels, left, up from the camera."""
    d = np.radians(roam.PITCH + tilt); a = np.radians(roam.YAW + pan); f, l = P[..., 2] * np.cos(d) - P[..., 1] * np.sin(d), -P[..., 0]
    return np.stack([f * np.cos(a) - l * np.sin(a) + roam.AHEAD, f * np.sin(a) + l * np.cos(a), -P[..., 1] * np.cos(d) - P[..., 2] * np.sin(d)], -1)


def plates(im, z, pan, tilt):
    y, x = np.mgrid[0:head.H, 0:head.W]; P = np.dstack([(x - head.W / 2) * z / head.FX, (y - head.H / 2) * z / head.FY, z]); ok = ~np.isnan(z); P = P[ok]; px = eyes.lens(P); out = []
    for q, _, s in sorted(upright(im, 32, 1500, 60000, (1.2, 3.6)), key=lambda v: -v[2]):
        m = q.mean(0); r = np.linalg.norm(px - m, axis=1); r0 = np.linalg.norm(q[0] - m)
        near = P[r < 1.6 * r0]
        if len(near) < 300 or any(np.linalg.norm(m - o["mid"]) < 40 for o in out):
            continue
        C = np.median(P[r < .4 * r0], 0) if (r < .4 * r0).sum() > 20 else np.full(3, np.nan); near = near[np.linalg.norm(near - C, axis=1) < 11]
        if len(near) < 300:
            continue
        for _ in range(3):
            A = near.mean(0); n = np.linalg.svd(near[::7] - A, full_matrices=False)[2][2]; near = near[np.abs((near - A) @ n) < max(.4, 2 * np.abs((near - A) @ n).std())]
        n *= np.sign(n @ C); f = eyes.LENS[6]; ray = np.c_[(q - eyes.LENS[7:9]) / f, np.ones(4)]; R = cv2.Rodrigues(np.array(eyes.LENS[:3]))[0]; o = -R.T @ eyes.LENS[3:6]; d = ray @ R      # the corners' rays, met with the wall
        c = o + d * (((A - o) @ n) / (d @ n))[:, None]; w, h = np.linalg.norm(c[1] - c[0]) / 2 + np.linalg.norm(c[2] - c[3]) / 2, np.linalg.norm(c[3] - c[0]) / 2 + np.linalg.norm(c[2] - c[1]) / 2
        if abs(w / PLATE[0] - 1) > .18 or abs(h / PLATE[1] - 1) > .15:
            continue
        a, b = cart(c.mean(0), pan, tilt), cart(c.mean(0) + n, pan, tilt); out.append({"at": a, "into": float(np.degrees(np.arctan2(*(b - a)[1::-1]))), "px": q, "mid": m, "size": (round(float(w), 1), round(float(h), 1)), "score": s})
    return out


def rocker(im):
    """The frame round the rocker. The surest outlines, and only when none is sure one that three points or more agree on: by agreement alone the
    rocker itself was taken for its frame (2026-12-31)."""
    c = upright(im, 40, 6000, 40000, (1.7, 2.6)); s = [v for v in c if v[2] > .7] or [v for v in c if sum(np.abs(v[0] - w[0]).mean() < 6 for w in c) > 2]
    if not s:
        return None
    big = max(v[1] for v in s); return max((v for v in s if v[1] > .9 * big), key=lambda v: v[2])[0]      # the rocker lies in its frame: the larger of the two


def flat(im, q, size=(66, 133), rim=14):
    w, h = size; A = cv2.getPerspectiveTransform(np.float32(q), np.float32([[rim, rim], [rim + w, rim], [rim + w, rim + h], [rim, rim + h]])); g = cv2.cvtColor(cv2.warpPerspective(im, A, (w + 2 * rim, h + 2 * rim)), cv2.COLOR_BGR2GRAY)
    return cv2.createCLAHE(3, (4, 4)).apply(cv2.GaussianBlur(g, (3, 3), 0))


def alike(a, b):
    """1: the same picture; a few pixels of shift allowed."""
    return float(cv2.matchTemplate(a, b[6:-6, 6:-6], cv2.TM_CCOEFF_NORMED).max())
