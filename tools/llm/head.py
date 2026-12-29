r"""Where the cube and the bowl stand, from one depth picture of the head camera (Orbbec Gemini 336). Runs on the cart's Pi.

    ../venv/bin/python tools/llm/head.py cart_arm        what it sees, in the arm's numbers

It looks at heights above the table only, so colour and light do not matter: the cube is a flat top of about 4 x 4 cm.
Depth comes straight from the kernel's camera driver (v4l2-ctl), no Orbbec package needed. "head_to_arm" in robots/<name>.json
turns head numbers into the arm's: it holds until somebody turns the head. A changed tilt is noticed, a pure pan is not.
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
W, H, FX, FY = 1280, 800, 640., 628.       # pixels; from the maker's field of view of the depth picture, 90 x 65 degrees


def snap(robot, n=6):
    """Depth in cm, NaN where there is none: the median of n frames. About half a second."""
    c = json.loads((ROOT / "robots" / f"{robot}.json").read_text(encoding="utf-8"))["cameras"]["head"].replace(":1.4-", ":1.0-")
    r = subprocess.run(["v4l2-ctl", "-d", c, f"--set-fmt-video=width={W},height={H},pixelformat=Z16 ", "--stream-mmap", "--stream-skip=8",
                        f"--stream-count={n}", "--stream-to=-"], capture_output=True, timeout=15)
    return median(np.frombuffer(r.stdout[:len(r.stdout) // (W * H * 2) * W * H * 2], np.uint16))


def median(raw):
    z = raw.reshape(-1, H, W).astype(np.float32)
    if not len(z):
        raise RuntimeError("the head camera gives no depth")
    return np.where((z > 0).sum(0) > len(z) / 2, np.median(z, 0), np.nan) / 10


def table(z):
    """Heights above the table and places on it (cm; origin under the camera, x right, y away), camera height, tilt."""
    u, v = np.meshgrid(np.arange(W), np.arange(H)); P = np.dstack([(u - W / 2) * z / FX, (v - H / 2) * z / FY, z])
    X = P[250:770:6, 420:1000:6].reshape(-1, 3); X = X[~np.isnan(X[:, 2])]; rng = np.random.default_rng(0); best = 0
    for _ in range(200):
        a = X[rng.choice(len(X), 3, False)]; m = np.cross(a[1] - a[0], a[2] - a[0]); s = np.linalg.norm(m)
        if s > 1 and (c := (np.abs((X - a[0]) @ (m / s)) < .3).sum()) > best:
            best, N, A = c, m / s, a[0]
    for _ in range(3):
        I = X[np.abs((X - A) @ N) < .4]; A = I.mean(0); N = np.linalg.svd(I - A, full_matrices=False)[2][2]
    N = -N * np.sign(N[2]); up = float(-A @ N); x = np.array([1., 0, 0]); x = x - x @ N * N; x /= np.linalg.norm(x); y = np.cross(N, x)
    return P @ N + up, np.dstack([P @ x, P @ y]), up, float(np.degrees(np.arcsin(-N[2])))


def tops(hn, q, lo, hi):
    """Flat tops of cubes between two heights: [(x, y, angle, height)], head numbers."""
    cubes = []; n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(((hn > lo) & (hn < hi)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((7, 7), np.uint8)))
    for i in range(1, n):
        m = lab == i
        if st[i, 4] < 1500:
            continue
        top = np.median(hn[m]); m &= np.abs(hn - top) < .25; m = cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        (x, y), (a, b), t = cv2.minAreaRect(q[m].astype(np.float32))
        k = max(1, round(max(a, b) / 4.2)); w = np.radians(t if a > b else t + 90)         # cubes side by side are one blob, k long
        if 3 < min(a, b) < 5.2 and max(a, b) < 4.6 * k + .6 and m.sum() > 1000 * k:
            for i in range(k):
                d = (i - (k - 1) / 2) * 3.9; cubes.append((float(x + d * np.cos(w)), float(y + d * np.sin(w)), float(t % 90), float(top)))
    return cubes


def scene(z):
    """{"cubes": [(x, y, angle, height of the top)], "bowl": (x, y, angle, corners) or None, "up", "tilt"}, head numbers."""
    h, q, up, tilt = table(z); hn = np.nan_to_num(h); cubes = tops(hn, q, 3.6, 5); bowl = None
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(((hn > .8) & (hn < 4.4)).astype(np.uint8), np.ones((5, 5), np.uint8)))
    for i in range(1, n):
        m = (lab == i) & (hn > 2.9) & (hn < 4.3)
        if m.sum() < 1500:
            continue
        (x, y), (a, b), t = cv2.minAreaRect(q[m].astype(np.float32))
        if 13 < max(a, b) < 19 and 10 < min(a, b) < 14.5:
            bowl = (float(x), float(y), float(t if a > b else t + 90) % 180)
    return {"cubes": cubes, "bowl": bowl, "up": up, "tilt": tilt}


def to_arm(p, c):
    """Head numbers (x, y) -> the arm's; c = {"turn": degrees, "at": [x, y], "short": cm}. The arm reaches farther than its
    joint angles say, by the same "short" everywhere on the table (P24), so in its numbers everything is that much nearer."""
    a = np.radians(c["turn"]); x = c["at"][0] + np.cos(a) * p[0] - np.sin(a) * p[1] - 3.9; y = c["at"][1] + np.sin(a) * p[0] + np.cos(a) * p[1]
    k = 1 - c["short"] / np.hypot(x, y); return float(3.9 + x * k), float(y * k)


def towers(robot, z):
    """Every flat 4 x 4 cm top, in the arm's numbers: (x, y, angle, height of the top)."""
    c = json.loads((ROOT / "robots" / f"{robot}.json").read_text(encoding="utf-8"))["head_to_arm"]; h, q, up, tilt = table(z); hn = np.nan_to_num(h); out = []
    if abs(up - c["up"]) > .7 or abs(tilt - c["tilt"]) > 1:
        raise RuntimeError("the head was moved: match it to the arm again")
    for n in (1, 2, 3, 4):                                 # tops at 3.9, 7.8, ..
        out += [(*to_arm(k, c), (k[2] + c["turn"]) % 90, k[3]) for k in tops(hn, q, 3.9 * n - .35 - .1 * n, 3.9 * n + 1.1)]
    return out


def find(robot, z=None):
    """The same answer as table.find: {"cube": (x, y, angle, 0, in the bowl?), "bowl": (x, y, angle, 0)} in the arm's numbers."""
    c = json.loads((ROOT / "robots" / f"{robot}.json").read_text(encoding="utf-8"))["head_to_arm"]; s = scene(snap(robot) if z is None else z)
    if abs(s["up"] - c["up"]) > .7 or abs(s["tilt"] - c["tilt"]) > 1:
        raise RuntimeError("the head was moved: match it to the arm again")
    b = s["bowl"]; out = {"cube": None, "bowl": b and (*to_arm(b, c), (b[2] + c["turn"]) % 180, 0.)}
    if s["cubes"]:
        k = min(s["cubes"], key=lambda k: abs(k[3] - 4.1)); out["cube"] = (*to_arm(k, c), (k[2] + c["turn"]) % 90, 0., bool(b and np.hypot(k[0] - b[0], k[1] - b[1]) < 6))
    return out


if __name__ == "__main__":
    s = scene(snap(sys.argv[1])); print(json.dumps(s))
    if "head_to_arm" in json.loads((ROOT / "robots" / f"{sys.argv[1]}.json").read_text(encoding="utf-8")):
        print(json.dumps(find(sys.argv[1])))
