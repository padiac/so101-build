r"""The shape box: a lid with four holes, and pieces with a round knob on top (P24). Where they stand, from the head camera's
heights and from the wrist camera's edges. Centimetres. The model is "Robot training box" on MakerWorld (2909330, CC BY-NC):
only its measures are here, not its files.

A pose is (x, y, angle). A lid is (x, y, angle, flip, height of its upper side). A piece is a flat foot 1 cm high with a knob 2.3 cm thick on it, 3 cm high in all.
"""
import cv2
import numpy as np
from scipy.optimize import least_squares

import table

FOOT, TOP, KNOB, LID, BOXED, REACH = 1.0, 3.0, 1.15, 1.0, 5.1, 31           # height of the foot and of the whole piece, radius of the knob, height of the lid's
# upper side when it lies on the table and when it is on its box, how far the arm gets


def star(n, r, inner=None):
    """Outline with n corners at distance r, the first at angle 0; inner: notches between them."""
    a = np.radians(np.arange(0, 360, 360 / n / (2 if inner else 1))); d = np.where(np.arange(len(a)) % 2, inner, r) if inner else np.full(len(a), r)
    return np.c_[d * np.cos(a), d * np.sin(a)]


#        outline of the foot, of the hole, turns that look the same, knob off the middle, hole in the lid (x, y, angle; bottom side up)
KINDS = {"round": (star(36, 2.5), star(36, 3.0), 1, (0., 0.), (-3.75, -3.75, 0.)),
         "hexagon": (star(6, 3.0), star(6, 3.464), 60, (1.26 * np.cos(np.radians(3.4)), 1.26 * np.sin(np.radians(3.4))), (-3.75, 3.75, 45.)),
         "star": (star(5, 2.47, .943), star(5, 3.708, 1.416), 72, (0., 0.), (3.75, 3.75, 45.))}
_a = np.radians(np.arange(-65, 246, 10))
KEYHOLE = np.r_[np.c_[np.cos(_a), np.sin(_a) + .62], [[-.45, -2.2], [.45, -2.2]]] + (3.75, -4.41)
SQUARE = np.array([[-7.5, -7.5], [7.5, -7.5], [7.5, 7.5], [-7.5, 7.5]])


def move(P, q):
    """Points of a thing's own drawing -> where they are when it stands at pose q."""
    a = np.radians(q[2]); return np.asarray(P, float) @ [[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]] + q[:2]


def back(P, q):
    a = np.radians(q[2]); return (np.asarray(P, float) - q[:2]) @ [[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]


def near_turn(a, sym):
    """The smallest turn that looks like a turn by a."""
    return (a + sym / 2) % sym - sym / 2


def inside(P, poly):
    P = np.atleast_2d(P); a, b = poly, np.roll(poly, -1, 0); y = P[:, 1:2]; up = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        return (up & (P[:, :1] < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / (b[:, 1] - a[:, 1]) + a[:, 0])).sum(1) % 2 == 1


def holes(flip):
    """Hole outlines in the lid's own drawing: [(kind, outline)]; flip: the way it goes on the box, step down."""
    out = [(k, move(v[1], v[4])) for k, v in KINDS.items()] + [("key", KEYHOLE)]
    return [(k, p * (-1, 1) if flip else p) for k, p in out]


def hole_pose(lid, kind):
    """Pose of a hole."""
    x, y, a = KINDS[kind][4]; x, a = (-x, 180 - a) if lid[3] else (x, a)
    return (*move([[x, y]], lid)[0], (a + lid[2]) % 360)


def knob(kind, q):
    """Where the knob is of a piece that stands at q."""
    return move([KINDS[kind][3]], q)[0]


# ---- the head camera: heights ----

def lid_from(h, q):
    """The lid, head numbers, or None. h: heights above the table, q: places on it."""
    a, b = lid_at(h, q, LID, 4.6), lid_at(h, q, BOXED, 9); return max(a, b, key=lambda v: v[0])[1]


def lid_at(h, q, up, to):
    """(score, lid) with its upper side `up` high; the pieces standing in it are lower than `to`."""
    m = cv2.morphologyEx(((h > up - .45) & (h < to)).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)); n, lab, st, _ = cv2.connectedComponentsWithStats(m); best = (0, None); flat = (h > up - .45) & (h < up + .6)
    for i in range(1, n):
        if st[i, 4] < 20000:
            continue
        (x, y), (a, b), t = cv2.minAreaRect(q[(lab == i) & flat].astype(np.float32)) if ((lab == i) & flat).sum() > 9000 else ((0, 0), (0, 0), 0)
        if not (13.5 < min(a, b) and max(a, b) < 17):
            continue
        near = np.hypot(*np.moveaxis(q - [x, y], 2, 0)) < 11; P, z = q[near], h[near]; s = slice(None, None, 9); P, z = P[s], z[s]
        solid, floor = np.abs(z - up) < .45, z < up - .65

        def score(g, flip):
            p = back(P, g); lidded = np.abs(p).max(1) < 7.5; gone = np.any([inside(p, o) for _, o in holes(flip)], 0)
            on = lidded & ~gone; return ((solid & on).sum() - (floor & on).sum() - (solid & ~on).sum()) / 1e3
        S = [(score((x, y, t + 90 * k), f), (x, y, t + 90 * k), f) for k in range(4) for f in (False, True)]
        s, g, f = max(S, key=lambda v: v[0])
        for step in (.4, .15, .05):
            for _ in range(6):
                c = [(score(p, f), p) for p in [tuple(np.add(g, d)) for d in ((step, 0, 0), (-step, 0, 0), (0, step, 0), (0, -step, 0), (0, 0, 5 * step), (0, 0, -5 * step))]]; c = max(c)
                if c[0] <= s:
                    break
                s, g = c
        if s > best[0]:
            best = s, (*map(float, g), f, up)
    return best


def knobs_from(h, q):
    """[(place, height)] of round flat tops as wide as a knob, head numbers."""
    out = []; m = cv2.morphologyEx(((h > 2.3) & (h < 9)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)); n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    for i in range(1, n):
        if not 300 < st[i, 4] < 6000:
            continue
        t = lab == i; top = float(np.percentile(h[t], 70)); t &= np.abs(h - top) < .3; c = q[t].mean(0) if t.sum() > 200 else None
        if c is None or not .8 < (r := np.sqrt(cv2.contourArea(cv2.convexHull(q[t].astype(np.float32))) / np.pi)) < 1.45:
            continue
        out.append((c, top))
    return out


def pieces_from(h, q, knobs):
    """[(kind, pose)] of the pieces lying on the table, head numbers: the knob gives the place, the foot around it the kind and the angle."""
    out = []
    for c, _ in knobs:
        near = np.hypot(*np.moveaxis(q - c, 2, 0)) < 5; P, z = q[near][::3], h[near][::3]
        foot, low = (z > .55) & (z < 1.5), np.abs(z) < .4; W = np.where(foot, 1., np.where(low, -1., 0.)); res = []
        for kind, (o, _, sym, off, _) in KINDS.items():
            turns = 360 if any(off) else sym; g = lambda a, d=(0, 0): (*(c + d - move([off], (0, 0, a))[0]), a)
            score = lambda p: (W * np.where(inside(back(P, p), o), 1, -1)).sum() / (foot.sum() + low.sum())
            s, a = max((score(g(a)), a) for a in np.arange(0, turns, 4 if turns > 1 else 5)); d = np.zeros(2)
            for step in (2, 1, .5):
                s, a = max((score(g(a + k * step, d)), a + k * step) for k in (-1, 0, 1)) if turns > 1 else (s, a)
                s, d = max(((score(g(a, d + e)), tuple(d + e)) for e in np.array([(0, 0), (.08, 0), (-.08, 0), (0, .08), (0, -.08)])), key=lambda v: v[0]); d = np.array(d)
            res.append((s, kind, g(a, d)))
        s, kind, g = max(res)
        if s > .5:
            out.append((kind, tuple(map(float, g))))
    return out


def scene(robot, z, known=None):
    """{"lid": lid or None, "pieces": [(kind, pose, "table" | "in" | "rim")], "knobs": [(x, y) of all that stands on the table]} in the arm's numbers. Of a piece over the lid only
    the knob is looked at (its foot is as high as the lid): beside which hole it is, and whether it has sunk in.
    The key is told by its lower knob; nothing is done with it yet. known: the lid, if it has been seen before: with its holes full, one cannot tell which side is up."""
    import head
    c = head.match(robot); h, q, up, tilt = head.table(z); head.same(c, up, tilt); h = np.nan_to_num(h, nan=9.); lid = known; out = []; free = []
    turn = lambda p: (*head.to_arm(p, c), (p[2] + c["turn"]) % 360)
    if not known and (lid := lid_from(h, q)):
        lid = (*turn(lid), *lid[3:])
    for k, top in knobs_from(h, q):
        a = np.array(head.to_arm(k, c))
        side = np.abs(back([a], lid)).max() if lid else 99
        if side > 8.5 and top < TOP + .35:
            free.append((k, top))
        if side > 7.5 or top < lid[4] + .9:                # what lies in the box is not seen well enough to tell
            continue
        far, kind = min((abs(np.hypot(*(a - hole_pose(lid, n)[:2])) - np.hypot(*KINDS[n][3])), n) for n in KINDS)
        out.append((kind, hole_pose(lid, kind), "in" if far < 1.4 and top < lid[4] + TOP - .5 else "rim"))
    out += [(kind, turn(p), "table") for kind, p in pieces_from(h, q, [k for k in free if k[1] > TOP - .25])]
    return {"lid": lid, "knobs": [head.to_arm(k, c) for k, _ in free], "pieces": [p for p in out if p[2] != "table" or np.hypot(p[1][0] - 3.9, p[1][1]) < REACH]}      # farther off stand other things


def filled(robot, z, lid):
    """Which holes of a lid on its box have a piece in them: its knob stands in the hole, 3 cm above the table. It looks for the lid
    anew, it may have been pushed; lid: what is known, for the side that is up. None: the lid is not seen."""
    import head
    c = head.match(robot); h, q, _, _ = head.table(z); h = np.nan_to_num(h, nan=9.); now = lid_from(h, q)
    if not now:
        return None
    now = (*now[:3], lid[3], now[4]); out = []
    for k, v in KINDS.items():
        t = inside(back(q.reshape(-1, 2), hole_pose(now, k)), v[1] * .85).reshape(h.shape) & (np.abs(h - TOP) < .7)
        out += [k] if t.sum() > 250 else []
    return out


# ---- the wrist camera: edges ----

def dense(o, step=.25):
    return np.vstack([np.linspace(a, b, max(2, int(np.hypot(*(b - a)) / step)), endpoint=False) for a, b in zip(o, np.roll(o, -1, 0))])


def border(o, lift, T, solid):
    """What the camera sees of an upright-walled thing: pixels along its border and the outward direction there. o: its outline;
    lift(points, 0 or 1) -> the arm's frame at its lower and its upper rim. Of a hole one sees what both rims leave open.
    solid None: the upper rim alone, all of it."""
    D = dense(o); U = [table.project(lift(D, k), T) for k in (0, 1)]; px, n = [], []
    for k in (0, 1):
        t = np.roll(U[k], -1, 0) - np.roll(U[k], 1, 0); m = np.c_[t[:, 1], -t[:, 0]] / np.maximum(np.hypot(*t.T), 1e-6)[:, None]
        if inside(U[k] + m * .5, U[k]).mean() > .5:
            m = -m
        keep = inside(U[k], U[1 - k]) != solid if solid is not None else np.full(len(D), k == 1); px.append(U[k][keep]); n.append(m[keep])
    return np.vstack(px), np.vstack(n)


def snap(G, px, n, R, sign=0):
    """How far along the direction n the strongest edge is, in pixels, and whether there is one."""
    s = np.arange(-R, R + 1); X = px[:, None] + s[None, :, None] * n[:, None]; X = X.reshape(-1, 1, 2).astype(np.float32)
    g = np.stack([cv2.remap(k, X, None, cv2.INTER_LINEAR, borderValue=0).reshape(len(px), -1) for k in G], 2); e = (g * n[:, None]).sum(2)
    e = np.abs(e) if not sign else np.maximum(e * sign, 0); e = e * (1 - .5 * np.abs(s) / R); i = e.argmax(1)
    ok = (e.max(1) > 7) & (px[:, 0] > R) & (px[:, 0] < 639 - R) & (px[:, 1] > R) & (px[:, 1] < 479 - R); return s[i], ok


def align(im, T, q0, parts, prior, hide=None, reach=(28, 28, 18, 12, 8, 8)):
    """Move the pose q0 until its borders lie on edges of the picture. parts(q) -> [(outline, lift, solid, sign)];
    prior: how far each number may reasonably be off; reach: how many pixels away edges are looked for, round by round. Returns (q, median misfit px, share of the border that lies on an edge)."""
    g = cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32); G = cv2.Scharr(g, cv2.CV_32F, 1, 0) / 32, cv2.Scharr(g, cv2.CV_32F, 0, 1) / 32
    q = np.array(q0, float); fit = 99., 0.
    for R in reach:
        B = [(border(o, f, T, s), sg) for o, f, s, sg in parts(q)]; rows = [(*snap(G, p, n, R, sg), p, n) for (p, n), sg in B if len(p)]
        d, ok, p, n = (np.concatenate([r[i] for r in rows]) for i in range(4)); seen = (p[:, 0] > R) & (p[:, 0] < 639 - R) & (p[:, 1] > R) & (p[:, 1] < 479 - R)
        if hide is not None:
            free = hide[p[:, 1].astype(int).clip(0, 479), p[:, 0].astype(int).clip(0, 639)] == 0; ok &= free; seen &= free
        if ok.sum() < 15:
            return q, 99., 0.
        goal = (p + d[:, None] * n)[ok]; m = n[ok]; J = []
        for i in range(len(q)):
            e = np.zeros(len(q)); e[i] = (.02, .02, .3, .05, .2, .2)[i]; J.append(np.concatenate([border_at(o, f, T, s, b[0]) for (o, f, s, _), (b, _) in zip(parts(q + e), B)])[ok] / e[i])
        base = p[ok]; J = np.stack(J, 1); r0 = ((goal - base) * m).sum(1); A = (J * m[:, None]).sum(2)
        s = least_squares(lambda v: np.r_[A @ v - r0, 3 * (q + v - q0) / prior], np.zeros(len(q)), loss="soft_l1", f_scale=2).x; q = q + s; left = np.abs(A @ s - r0); fit = float(np.median(left)), float((np.abs(d)[ok] <= 2).sum() / max(seen.sum(), 1))
    return q, *fit


def border_at(o, lift, T, solid, px0):
    """How the border's pixels move when the pose changes a little: nearest points of the two rims, minus px0."""
    D = dense(o); U = np.vstack([table.project(lift(D, k), T) for k in (0, 1)]); d = np.linalg.norm(U[None] - px0[:, None], axis=2); i = d.argmin(1)
    return U[i] - px0


def see_knob(im, T, guess, up=TOP, far=2.6):
    """Where a knob really is, by a wrist picture taken from close above: a ring as wide as a knob, bright inside and darker outside, that lies
    at most `far` cm from the guess. The arm's own numbers are 1-2 cm off, differently at every reach (2026-12-29), so what counts is
    this look from almost the place where the fingers close. Returns ((x, y), how much of the ring is there 0..1, how clear it is against the next best)."""
    g = cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32); G = cv2.Scharr(g, cv2.CV_32F, 1, 0) / 32, cv2.Scharr(g, cv2.CV_32F, 0, 1) / 32
    a = np.radians(np.arange(0, 360, 6)); c = np.c_[np.cos(a), np.sin(a)]; out = []; hide = np.zeros((480, 640), np.uint8); cv2.fillPoly(hide, [np.array([[60, 480], [215, 325], [240, 325], [240, 480]]), np.array([[400, 480], [400, 325], [440, 325], [560, 480]])], 1)

    def ring(x, y, r):
        p = table.project(table.on_table(np.c_[c * r + [x, y], np.full(len(c), up)]), T).astype(np.float32); o = table.project(table.on_table([[x, y, up]]), T)[0]; n = p - o; n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-3)
        on = (p[:, 0] > 3) & (p[:, 0] < 636) & (p[:, 1] > 3) & (p[:, 1] < 476); i = p.astype(int).clip(0, [639, 479]); on &= hide[i[:, 1], i[:, 0]] == 0
        e = np.stack([cv2.remap(k, p.reshape(-1, 1, 2), None, cv2.INTER_LINEAR)[:, 0] for k in G], 1); e = -(e * n).sum(1); return float(np.clip(e / 6, 0, 1)[on].sum() / max(on.sum(), 40)), p
    for step, reach, keep in ((.15, far, 12), (.04, .16, 1)):
        d = np.arange(-reach, reach + .01, step); cs = [guess] if not out else [o[1][:2] for o in out]
        out = [(ring(gx + i, gy + j, r)[0], (gx + i, gy + j, r)) for gx, gy in cs for i in d for j in d if np.hypot(i, j) <= reach + .1 for r in (KNOB * .95, KNOB * 1.07)]
        out.sort(key=lambda v: -v[0]); best = out[0]; other = max((v[0] for v in out if np.hypot(v[1][0] - best[1][0], v[1][1] - best[1][1]) > .8), default=0.) if keep > 1 else other; out = out[:keep]
    return (float(best[1][0]), float(best[1][1])), round(best[0], 2), round(best[0] - other, 2)


def see_lid(im, T, lid, hide=None, kind=None):
    """The lid's pose, corrected by a wrist picture. Its height and tilt are let free as well: the hand hangs up to 1 cm higher and
    a few degrees more askew than its joints say, and with both held fixed the size in the picture did not fit (2026-12-29).
    kind: the hole that matters; the last few mm are taken from its own rim. Returns (lid, misfit px, share, share of that rim)."""
    def up(q):
        s = np.tan(np.radians(q[4:6]))
        return lambda P, k: table.on_table(np.c_[(m := move(P, q)), lid[4] * k + q[3] + (m - q[:2]) @ s])
    boxed = lid[4] != LID; parts = lambda q: [(SQUARE, up(q), True, 1)] + [(o, up(q), None if boxed else False, 0 if boxed else -1) for _, o in holes(lid[3])]      # on the box the holes are black in black
    fingers = np.zeros((480, 640), np.uint8); fingers[330:, 40:560] = 255; hide = fingers if hide is None else hide | fingers
    # over the box the arm's numbers were 3 cm off and the piece was put on the rim: start from many places (2026-12-29)
    starts = [(x, y, a) for x in (-2.5, -1, .5) for y in (-2.5, -1, .5, 2) for a in (0, 5)] if boxed else [(0, 0, 0), (1, 0, 3), (-1, 0, 3), (0, 1, -3), (0, -1, -3)]
    wide = (2, 2, 6, 1.5, 6, 6) if boxed else (1.5, 1.5, 6, .8, 4, 4)
    tries = sorted((align(im, T, (lid[0] + x, lid[1] + y, lid[2] + a, 0., 0., 0.), parts, wide, hide, (28, 18, 12, 8) if boxed else (28, 28, 18, 12, 8, 8)) for x, y, a in starts), key=lambda v: -v[2])
    if boxed:
        tries = sorted((align(im, T, v[0], parts, wide, hide, (18, 12, 8, 6, 5, 4)) for v in tries[:3]), key=lambda v: -v[2])
    q, e, share = tries[0]; rim = 0.
    if kind:
        o = dict(holes(lid[3]))[kind]; r, _, rim = align(im, T, q, lambda q: [(o, up(q), None, 0)], (.6, .6, 3, .3, 1, 1), hide, (16, 12, 9, 6, 5, 4))
        q = r if rim > .35 else q
    return (*map(float, q[:3]), *lid[3:]), e, share, rim


def held(kind, q, grip, T):
    """lift() for a piece that stood at q on the table when the hand gripped it in pose `grip` and now is at T; k feet high."""
    R = T[:3, :3] @ grip[:3, :3].T
    return lambda P, k: (table.on_table(np.c_[move(P, q), np.full(len(P), FOOT * k)]) - grip[:3, 3] * 100) @ R.T + T[:3, 3] * 100


def see_held(im, T, grip, kind, q0):
    """How the piece really sits in the fingers: its pose on the table that would explain this picture of it in the air."""
    parts = lambda q: [(KINDS[kind][0], held(kind, q, grip, T), s, g) for s, g in ((True, 0), (None, -1))]; a = np.arctan2(grip[1, 0], grip[0, 0])
    f = held(kind, q0, grip, T); o = star(24, KNOB) + KINDS[kind][3]; P = np.vstack([table.project(f(o, k), T) for k in (1, TOP / FOOT)]); hide = np.zeros((480, 640), np.uint8)
    cv2.fillPoly(hide, [cv2.convexHull(P.clip(-2000, 2000).astype(np.int32))], 255); hide = cv2.dilate(hide, np.ones((25, 25), np.uint8)); hide[330:] = 255      # knob, fingers
    tries = [(q0[0] - s * np.sin(a), q0[1] + s * np.cos(a), q0[2] + t) for s in (0, .35, -.35) for t in ((0, 7, -7) if KINDS[kind][2] > 1 else (0,))]      # along the fingers and turned
    q, e, share = max((align(im, T, p, parts, (.4, .4, 12), hide, (14, 10, 7, 5, 4)) for p in tries), key=lambda v: v[2]); return tuple(map(float, q)), e, share


def shadow(kind, q, grip, T, grow=14):
    """Mask of the picture that the held piece and the fingers cover."""
    f = held(kind, q, grip, T); P = np.vstack([table.project(f(KINDS[kind][0], k), T) for k in (0, 1)]); m = np.zeros((480, 640), np.uint8)
    cv2.fillPoly(m, [cv2.convexHull(P.clip(-2000, 2000).astype(np.int32))], 255); return cv2.dilate(m, np.ones((2 * grow + 1,) * 2, np.uint8))
