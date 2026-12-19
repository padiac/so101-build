"""Find the coloured cubes in a camera frame."""
import cv2
import numpy as np

# hue ranges, min saturation, min value (OpenCV HSV)
COLORS = {
    "red": ([(0, 7), (166, 180)], 120, 60),
    "yellow": ([(15, 33)], 75, 80),
    "green": ([(48, 95)], 50, 50),
    "blue": ([(102, 121)], 130, 50),
    "purple": ([(116, 152)], 28, 90),
    "pink": None,                                          # see mask()
}


def mask(im, color):
    if color == "pink":
        # Nearly white under the lamp: only a little redder than the table, and how red the
        # table itself looks differs per camera (a* 127 overhead, 129-132 on the wrist camera,
        # where a fixed threshold took the whole table for pink). So: redder than this
        # picture's own bright background by 3.5.
        lab = cv2.cvtColor(cv2.GaussianBlur(im, (3, 3), 0), cv2.COLOR_BGR2LAB)
        bright = (lab[..., 0] > 160) & (np.abs(lab[..., 2].astype(int) - 128) < 10)
        if not bright.any():
            bright = lab[..., 0] > 120
        base = float(np.median(lab[..., 1][bright])) if bright.any() else 128.0
        m = cv2.inRange(lab, (110, int(round(base + 3.5)), 121), (255, 150, 138))
        m[cv2.dilate(cv2.inRange(lab, (40, 156, 120), (255, 255, 200)), np.ones((5, 5), np.uint8)) > 0] = 0   # the pale rim of a red cube
        return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    if color not in COLORS:
        lab = cv2.cvtColor(cv2.GaussianBlur(im, (3, 3), 0), cv2.COLOR_BGR2LAB)
        return ((lab[..., 0] < 172) | (np.abs(lab[..., 1].astype(int) - 128) > 12)).astype(np.uint8) * 255
    h = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    ranges, s, v = COLORS[color]
    m = np.zeros(h.shape[:2], np.uint8)
    for a, b in ranges:
        m |= cv2.inRange(h, (a, s, v), (b, 255, 255))
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))


def unknown_objects(im, known_px=(), region=None, min_area=400):
    """Find non-cube foreground objects on the white table (e.g. a stone, eraser, cap).
    Masks out the white background, known cube positions, and small black tape marks."""
    lab = cv2.cvtColor(cv2.GaussianBlur(im, (3, 3), 0), cv2.COLOR_BGR2LAB)
    bright = lab[..., 0] > 180
    bg_l = float(np.median(lab[..., 0][bright])) if bright.any() else 210.0
    # Foreground = clearly darker than white table (excluding black arm L<=50) OR clearly coloured
    fg = (((lab[..., 0] > 50) & (lab[..., 0] < min(175, bg_l - 25))) | (np.abs(lab[..., 1].astype(int) - 128) > 12) |
          (np.abs(lab[..., 2].astype(int) - 128) > 14)).astype(np.uint8) * 255
    if region is not None:
        fg &= region
    for c in COLORS:
        fg[cv2.dilate(mask(im, c), np.ones((15, 15), np.uint8)) > 0] = 0
    for px in known_px:
        cv2.circle(fg, (int(px[0]), int(px[1])), 36, 0, -1)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    cs, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cs:
        area = cv2.contourArea(c)
        if area < min_area:
            continue
        (cx, cy), (w, h), ang = cv2.minAreaRect(c.astype(np.float32))
        # Gripper closes along yaw: align across the narrower dimension of the object
        th = ang if w <= h else ang + 90
        out.append({"px": [float(cx), float(cy)], "area": int(area), "th": float(th % 180)})
    return sorted(out, key=lambda o: -o["area"])


def hulls(im, color, min_area=250, region=None):
    """Convex hulls of that colour, largest first. The white ? marks split a
    face into pieces, so nearby pieces are joined before taking the hull."""
    m = mask(im, color)
    if region is not None:
        m &= region
    k = max(5, im.shape[1] // 60) | 1
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hs = [cv2.convexHull(c)[:, 0, :].astype(float) for c in cs if cv2.contourArea(c) > min_area]
    return sorted(hs, key=lambda h: -cv2.contourArea(h.astype(np.float32)))


def core_hulls(im, color, min_area=2500):
    """Hulls of the pixels at least 0.65 as saturated as the colour's own typical one. Over the black bowl the
    white balance tints a neighbour's white ? marks lilac, and they joined purple into one outline two cubes wide
    (2026-12-18 21:28): no cube fits that. A cube's own face is far more saturated than such tints."""
    if color == "pink":
        return []
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV); sat = hsv[..., 1]
    m = cv2.inRange(hsv, (15, 38, 100), (33, 255, 255)) if color == "yellow" else mask(im, color)   # bleached over the bowl: 58, not 75+
    if not m.any():
        return []
    m[sat < 0.65 * np.percentile(sat[m > 0], 70)] = 0
    m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)), cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hs = [cv2.convexHull(c)[:, 0, :].astype(float) for c in cs if cv2.contourArea(c) > min_area]
    return sorted(hs, key=lambda h: -cv2.contourArea(h.astype(np.float32)))


def centroid(h):
    m = cv2.moments(np.asarray(h, np.float32).reshape(-1, 1, 2))
    return np.array([m["m10"], m["m01"]]) / max(m["m00"], 1e-6)


def top_faces(im, color, region=None, min_area=250):
    """Outlines of the cubes' top faces: the bright part of each colour blob.
    Light comes from above, so side faces are clearly darker. [(4 corners, overlap)]"""
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV); m = mask(im, color); V = cv2.GaussianBlur(hsv[..., 2], (3, 3), 0)
    if region is not None:
        m &= region
    k = max(5, im.shape[1] // 80) | 1; K = np.ones((k, k), np.uint8); out = []
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_CLOSE, K))
    for i in range(1, n):
        if st[i, 4] < min_area:
            continue
        blob = (lab == i) & (m > 0); vals = V[blob]
        t, _ = cv2.threshold(vals.reshape(-1, 1), 0, 255, cv2.THRESH_OTSU)
        hi, lo = vals[vals > t], vals[vals <= t]
        if len(lo) and len(hi) > 0.35 * len(vals) and np.median(hi) > 1.18 * np.median(lo):
            blob &= V > (np.median(hi) + np.median(lo)) / 2
        b = cv2.morphologyEx(blob.astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((k + 2, k + 2), np.uint8))
        core = cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((k + 4, k + 4), np.uint8))
        cs, _ = cv2.findContours(core, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if cs:
            c = max(cs, key=cv2.contourArea)
            if cv2.contourArea(c) > 0.6 * min_area:
                out.append(fit_quad(b, c))
    return sorted([o for o in out if o[1] > 0.6], key=lambda o: -cv2.contourArea(o[0].astype(np.float32)))


def fit_quad(m, contour, up=4):
    """Parallelogram that best overlaps the mask: (4 corners px, overlap 0..1)."""
    from scipy.optimize import minimize
    r = cv2.minAreaRect(contour); q = cv2.boxPoints(r); c = q.mean(0); half = max(r[1]) * 1.1 + 4
    x0, y0 = np.maximum((c - half).astype(int), 0); crop = m[y0:y0 + int(2 * half) + 1, x0:x0 + int(2 * half) + 1]
    big = cv2.resize(crop, None, fx=up, fy=up, interpolation=cv2.INTER_LINEAR) > 127; total = big.sum()
    corners = lambda p: np.array([p[:2] + a * p[2:4] + b * p[4:6] for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])

    def cost(p):
        t = np.zeros(big.shape, np.uint8); cv2.fillConvexPoly(t, np.round(((corners(p) - [x0, y0] + .5) * up - .5) * 16).astype(np.int32), 1, shift=4)
        i = (big & (t > 0)).sum(); return -i / max(total + t.sum() - i, 1)
    best = None
    for f in (1.0, 1.12):
        e1, e2 = (q[1] - q[0]) / 2 * f, (q[2] - q[1]) / 2 * f
        sx = np.vstack([np.r_[c, e1, e2]] + [np.r_[c, e1, e2] + d for d in np.diag([3, 3, 3, 3, 3, 3.0])])
        o = minimize(cost, np.r_[c, e1, e2], method="Nelder-Mead", options=dict(initial_simplex=sx, maxfev=350, xatol=.02, fatol=1e-4))
        if best is None or o.fun < best.fun:
            best = o
    return corners(best.x), -best.fun


def fit_cube(im, color, pose, project, up=3):
    """Refine (x, y, th) of a cube by laying a true-size cube over the image: its
    upper face on the bright part of the colour, its outline on all of it.
    project(x, y, th) -> 8 corners px, lower four first. Returns pose, score."""
    from scipy.optimize import minimize
    P = project(*pose); x0, y0 = np.maximum(P.min(0).astype(int) - 8, 0); x1, y1 = P.max(0).astype(int) + 9
    crop = im[y0:y1, x0:x1]; m = mask(crop, color); V = cv2.GaussianBlur(cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)[..., 2], (3, 3), 0)
    vals = V[m > 0]
    if len(vals) < 80:
        return pose, 0.0
    t, _ = cv2.threshold(vals.reshape(-1, 1), 0, 255, cv2.THRESH_OTSU); hi, lo = vals[vals > t], vals[vals <= t]
    split = len(lo) and np.median(hi) > 1.12 * np.median(lo); face = m.copy()
    if split:
        face[V <= (np.median(hi) + np.median(lo)) / 2] = 0
    def solid(a):
        """The cube is convex: fill its ? marks by taking the hull of the main pieces."""
        cs = [c for c in cv2.findContours(a, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0] if len(c) > 6]
        out = np.zeros_like(a)
        if cs:
            cv2.fillConvexPoly(out, cv2.convexHull(np.vstack(cs)), 255)
        return out
    big = lambda a: cv2.resize(solid(a), None, fx=up, fy=up, interpolation=cv2.INTER_LINEAR) > 127
    F, A = big(face), big(m)

    def iou(M, poly):
        t = np.zeros(M.shape, np.uint8); cv2.fillConvexPoly(t, np.round(((poly - [x0, y0] + .5) * up - .5) * 16).astype(np.int32), 1, shift=4)
        i = (M & (t > 0)).sum(); return i / max(M.sum() + t.sum() - i, 1)

    def score(p):
        q = project(*p); s = iou(A, cv2.convexHull(q.astype(np.float32))[:, 0])
        return 0.65 * iou(F, q[[4, 5, 7, 6]]) + 0.35 * s if split else s
    best = None
    for dth in (0, 30, 60):
        s0 = np.array([pose[0], pose[1], pose[2] + dth]); sx = np.vstack([s0] + [s0 + d for d in np.diag([.8, .8, 15.0])])
        o = minimize(lambda p: -score(p), s0, method="Nelder-Mead", options=dict(initial_simplex=sx, maxfev=160, xatol=.01, fatol=1e-4))
        if best is None or o.fun < best.fun:
            best = o
    return (float(best.x[0]), float(best.x[1]), float(best.x[2] % 90)), float(-best.fun)
