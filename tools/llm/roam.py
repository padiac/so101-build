"""Drive the cart around with open eyes: every look goes into a map of the floor, and it only drives where the map shows free floor.

    roam.py new              forget the map, look
    roam.py look             a picture for whoever decides: head camera, map (cart in the middle, ahead is up), both wrist cameras
    roam.py glance           turns only the head, all the way round, and finds by it where the cart stands; the kept map stays as it is
    roam.py glance add       the same, and what it sees goes into the kept map: only when the owner wants a room added or changed ("new glance": the map anew)
    roam.py M [M|DEGd ...]   e.g. "0.4 30d 0.3": forward metres, or degrees to the left with a d; looks before every leg, stops at the first refusal
    roam.py to U V           drive to that spot of the floor in the head picture (add "dry" to only see the way, "legs N" for at most N legs):
                             it finds a way round what stands there, looks again and plans anew after every leg
    roam.py at X Y DEG       to that place of the map (cm, as printed after "at") and turned that way; "dry", "legs N" as above
    near                     as a word before the legs: the floor right in front, which the head camera cannot see, was checked in the wrist pictures

Nothing watches while a leg is driven, so legs are short. Runs on the PC, depth comes over ssh (eyes.shots).
"""
import heapq
import json
import sys
import time
import urllib.request

import cv2
import numpy as np

import arm
import eyes
from eyes import head

FILE = eyes.HERE.parents[1] / "figures/llm/roam.npz"
CELL, N = 5., 400                                           # cm, cells: 20 m square, the start in the middle
FRONT, SIDE, SPARE, NEAR, FAR = 9.6, 28., 15., 100., 350.  # cm from the middle between the wheels: where the cart ends, half its breadth (32: would not go where 64 cm were free, and it went through; 26: caught a door frame, 2026-12-31), what stays free, seen from here on, trusted to here
LEG = 1.
YAW = 5.5                                                  # with the head at pan 0 the camera looks this many degrees left of where the cart drives
NECK, CAMERA = (-6.2, -.4), (5., 1.6)                      # cm: the head's axis from the middle between the wheels (ahead, left), and the depth camera before and left of that axis: it swings
                                                           # round when the head turns. Taken for fixed 3 cm ahead, one switch moved 5 cm with the head and 16 from behind; now .3 (17 looks, 4 headings, 2026-12-31)
PITCH, DRIVE, HIGH = 22., 25., 112.                                     # degrees the camera looks down at tilt 0; the tilt for driving: floor from the bumper to some metres away in one look; the camera over the floor, cm
PAN = [0., 0.]
T0 = time.time()


def say(*a):
    print(f"  {time.time() - T0:.1f} s,", *a, flush=True)


def camera(pan):
    """Where the depth camera is with the head turned so: cm ahead of the wheels, left; and the way it looks (radians left)."""
    a = np.radians(YAW + pan); return NECK[0] + CAMERA[0] * np.cos(a) - CAMERA[1] * np.sin(a), NECK[1] + CAMERA[0] * np.sin(a) + CAMERA[1] * np.cos(a), a


def post(k, **b):
    return json.loads(arm.ask(k, b, timeout=60))


def shots():
    for _ in range(20):                                    # the head swings on for a moment after a turn: read at once it was up to 2.4 degrees wrong (2026-12-31)
        c = post("state")["cart"]; still = abs(c["pan"] - PAN[0]) < .3 and abs(c["tilt"] - PAN[1]) < .3; PAN[:] = c["pan"], c["tilt"]
        if still:
            break
        time.sleep(.12)
    return eyes.shots()


def solid(z):
    """Which of every fourth pixel to believe: at the rims of things the camera makes up points between front and back."""
    a = np.nan_to_num(z).astype(np.float32); k = np.ones((9, 9)); d = a[::4, ::4]; return (d > 20) & (d < FAR * 1.3) & ((cv2.dilate(a, k) - cv2.erode(a, k))[::4, ::4] < 3 + d * .06)


def floor(z):
    """(points ahead, left, height over the floor; the same for the camera's height). The floor is the widest plane roughly under the camera."""
    v, u = np.mgrid[0:head.H:4, 0:head.W:4]; d = z[::4, ::4]; ok = solid(z); P = np.c_[(u[ok] - head.W / 2) * d[ok] / head.FX, (v[ok] - head.H / 2) * d[ok] / head.FY, d[ok]]
    r = np.random.default_rng(0); best = (0, None, 0.); d = np.radians(PITCH + PAN[1]); up = np.array([0, -np.cos(d), -np.sin(d)])
    for _ in range(400):
        a, b, c = P[r.choice(len(P), 3, replace=False)]; n = np.cross(b - a, c - a); s = np.linalg.norm(n)
        if s < 1:
            continue
        n = n / s * (-1 if n @ up < 0 else 1); h = -n @ a            # n points up, h: camera over the plane
        if n @ up < .985 or not 80 < h < 150:
            continue
        k = (np.abs(P @ n + h) < 2).sum()
        if k > best[0]:
            best = k, n, h
    if best[0] < 1500:                                     # close before a wall there is none in sight: by the head's own angles
        n, h = up, HIGH
    else:
        k = np.abs(P @ best[1] + best[2]) < 2; q = P[k]; m = q.mean(0); n = np.linalg.svd(q - m, full_matrices=False)[2][2]; n = n * (-1 if n @ up < 0 else 1); h = -n @ m
    ahead = np.array([0, 0, 1.]) - n[2] * n; ahead /= np.linalg.norm(ahead); left = np.cross(n, ahead); cx, cy, a = camera(PAN[0]); x, y = P @ ahead, P @ left; return np.c_[x * np.cos(a) - y * np.sin(a) + cx, x * np.sin(a) + y * np.cos(a) + cy, P @ n + h], h


class Map:
    def __init__(self, fresh=False):
        s = None if fresh or not FILE.exists() else np.load(FILE)
        self.g, self.at = (np.zeros((N, N), np.uint8), np.zeros(3)) if s is None else (s["g"], s["at"])      # 0 unknown, 1 free floor, 2 something; x, y cm, degrees left
        self.sure = None if s is None or "sure" not in s else s["sure"]      # where it last knew for certain where it was
        self.room = None if s is None or "room" not in s else s["room"]      # the same as it was when the head last went all the way round: what `settle` compares with

    def save(self):
        # once there is a room it stays as it is (the owner, 2026-12-31): what is seen in passing serves this one drive, against chairs and legs
        np.savez_compressed(FILE, g=self.g if self.room is None else self.room, at=self.at, **{k: v for k, v in (("room", self.room), ("sure", self.sure)) if v is not None})

    def cells(self, p):                                      # from (ahead, left) of the cart to the map
        t = np.radians(self.at[2]); c, s = np.cos(t), np.sin(t); return (np.c_[p[:, 0] * c - p[:, 1] * s + self.at[0], p[:, 0] * s + p[:, 1] * c + self.at[1]] / CELL + N / 2).astype(int).clip(0, N - 1)

    def settle(self, p):
        """Puts the cart's place right by what it sees: the wheels lose up to 14 degrees in a few turns, and then the walls were painted anew, askew, over
        the right ones (the owner saw it, 2026-12-31). p: things seen, (ahead, left) in cm. Along a bare wall nothing says how far: there the wheels keep their word."""
        if self.room is None or len(p) < 200:
            return None
        q = np.unique((p / CELL).round().astype(int), axis=0) * CELL
        d = np.minimum(cv2.distanceTransform((self.room != 2).astype(np.uint8), cv2.DIST_L2, 5) * CELL, 60).astype(np.float32); q = q[:: max(len(q) // 400, 1)]
        def fit(at, wide):
            t = np.radians(at[:, 2])[:, None]; c, s = np.cos(t), np.sin(t); x, y = (q[:, 0] * c - q[:, 1] * s + at[:, :1]) / CELL + N / 2 - .5, (q[:, 0] * s + q[:, 1] * c + at[:, 1:2]) / CELL + N / 2 - .5
            return np.exp(-(cv2.remap(d, y.astype(np.float32), x.astype(np.float32), cv2.INTER_LINEAR, borderValue=60) / wide) ** 2 / 2).mean(1)
        old = self.at.copy(); best = old.copy()
        for step, turn, n, wide, hold in ((10, 3, 5, 12., .06), (4, 1, 3, 7., .02), (4, 1, 3, 7., .01), (1.5, .4, 3, 5., .005), (1.5, .4, 3, 5., .005)):
            k = np.arange(-n, n + 1); a = np.stack(np.meshgrid(k * step, k * step, k * turn, indexing="ij"), -1).reshape(-1, 3) + best; off = a - old
            best = a[np.argmax(fit(a, wide) - hold * ((off[:, 0] ** 2 + off[:, 1] ** 2) / 900 + off[:, 2] ** 2 / 100))]
        was, now = fit(np.array([old, best]), 6.)
        far = np.hypot(*(best - old)[:2]) + 1.5 * abs(best[2] - old[2])          # the farther, the clearer it must be: legs beside a bare wall once moved a standing cart 33 cm for .15 (2026-12-31)
        e = best - old; gone = (np.inf, np.inf) if self.sure is None else (np.hypot(*(old - self.sure)[:2]), abs(old[2] - self.sure[2]))      # nor farther than the wheels can have lost since: looking into a new room it once jumped 46 cm after half a metre
        if np.hypot(*e[:2]) > 3 + .08 * gone[0] + .05 * gone[1] or abs(e[2]) > 2 + .06 * gone[1] or far > 12 and now < .9:      # far off and right fitted .92 to .99 that night, but for one .88; far off and wrong .61 to .87
            return was
        if now > .6 and (far < 4 or now > was + .03 + .006 * far):
            self.sure = best.copy()
        if now > .45 and now > was + .03 + .006 * far:
            self.at = best; print(f"  put right by the walls: {np.hypot(*(best - old)[:2]):.0f} cm, {best[2] - old[2]:+.1f} deg (fits {was:.2f} -> {now:.2f})", flush=True)
        return now

    def where(self, walls, low):
        """The same by a whole round, over a wide field: only what falls on known ground counts (a new room says nothing), and floor seen must not fall on a
        wall. It found the cart 40 cm and 34 degrees off, after the wheels had spun against a door frame (2026-12-31); by one look alone it is worse than `settle`."""
        if self.room is None:
            return None
        few = lambda a, n: (lambda k: k[:: max(len(k) // n, 1)])(np.unique((a / CELL).round().astype(int), axis=0) * CELL)
        d = np.minimum(cv2.distanceTransform((self.room != 2).astype(np.uint8), cv2.DIST_L2, 5) * CELL, 60); q, l = few(walls, 500), few(low, 500)
        def fit(at):
            t = np.radians(at[:, 2])[:, None]; c, s = np.cos(t), np.sin(t); on = lambda q: tuple((v / CELL + N / 2).astype(int).clip(0, N - 1) for v in (q[:, 0] * c - q[:, 1] * s + at[:, :1], q[:, 0] * s + q[:, 1] * c + at[:, 1:2]))
            k = on(q); D = d[k]; known = (self.room[k] > 0) | (D < 5); return (np.exp(-(D / 5) ** 2 / 2) * known).sum(1) / np.maximum(known.sum(1), .3 * len(q)) - (self.room[on(l)] == 2).mean(1)
        old = best = self.at.copy()
        for step, turn, n, m in ((5, 3, 12, 15), (2, 1, 3, 4), (1, .5, 2, 2)):
            k = np.arange(-n, n + 1); a = np.stack(np.meshgrid(k * step, k * step, np.arange(-m, m + 1) * turn, indexing="ij"), -1).reshape(-1, 3) + best; v = np.concatenate([fit(b) for b in np.array_split(a, len(a) // 300 + 1)]); best = a[np.argmax(v)]
        was, now = fit(np.array([old, best])); ok = now > .6 and now > was + .03
        if ok:
            self.at = best
        if now > .6:
            self.sure = self.at.copy()
        print(f"  place by the whole round: {'moved' if ok else 'kept, best would be'} {np.hypot(*(best - old)[:2]):.0f} cm, {best[2] - old[2]:+.1f} deg (fits {was:.2f} -> {now:.2f})", flush=True); return now

    def look(self, z):
        """What one look shows, (ahead, left) in cm: things to find the place by, free floor, things in the way; and the camera's height."""
        # looking level, the floor some metres off comes out a few cm too high: there only what is higher than 15 cm is something
        p, h = floor(z); walls = p[(p[:, 0] < FAR) & (p[:, 2] > 15) & (p[:, 2] < 150) & (np.hypot(p[:, 0], p[:, 1]) > 45)]; p = p[(p[:, 0] < FAR) & ~((p[:, 0] > -35) & (p[:, 0] < FRONT + 4) & (np.abs(p[:, 1]) < SIDE + 2) & (p[:, 2] > 4))]
        return walls[:, :2], p[np.abs(p[:, 2]) < 3 + p[:, 0] / 100][:, :2], p[(p[:, 2] > (15 if PAN[1] < 10 else 4 + p[:, 0] / 70)) & (p[:, 2] < 150)][:, :2], h

    def paint(self, low, up):
        f, o = np.zeros((N, N), int), np.zeros((N, N), int); np.add.at(f, tuple(self.cells(low).T), 1); np.add.at(o, tuple(self.cells(up).T), 1)
        self.g[f >= 2] = 1; self.g[o >= 3] = 2
        x, y = np.mgrid[-22.:FRONT:2.5, -SIDE:SIDE:2.5]; here = tuple(self.cells(np.c_[x.ravel(), y.ravel()]).T)      # where the cart stands there is nothing: old specks in front of a switch once shut it in (2026-12-31)
        self.g[here] = 1
        if self.room is not None:
            self.room[here] = 1

    def see(self, z):
        walls, low, up, h = self.look(z); self.settle(walls); self.paint(low, up); return h

    def why_not(self, a, b, half, near):
        """What speaks against the floor between a and b cm ahead, half to each side; None if it is free."""
        x, y = np.mgrid[a:b:CELL / 2, -half:half + 1:CELL / 2]; p = np.c_[x.ravel(), y.ravel()]; k = self.g[tuple(self.cells(p).T)]
        if (k == 2).sum() > 1:
            return f"something stands {p[k == 2][:, 0].min():.0f} cm ahead"
        blind = (k == 0) & (p[:, 0] > (NEAR if near else 0)); return f"{blind.mean():.0%} of the floor there was not seen, from {p[blind][:, 0].min():.0f} cm on" if blind.mean() > .1 else None

    def leg(self, w, near):
        deg = w.endswith("d"); v = float(w.rstrip("d"))
        if deg:
            a = np.radians(np.arange(0, 360, 4)); r = np.arange(SIDE, FRONT + 6, 4); p = np.c_[np.outer(r, np.cos(a)).ravel(), np.outer(r, np.sin(a)).ravel()]; t = np.arctan2(p[:, 1], p[:, 0]) * np.sign(v); p = p[(t > -.6) & (t < np.radians(abs(v)) + .6)]
            if (self.g[tuple(self.cells(p).T)] == 2).sum() > 2:
                return "something stands where the front would swing"
        elif not 0 < v <= LEG:
            return f"forward only, at most {LEG} m at a time"
        elif w := self.why_not(FRONT, FRONT + v * 100 + SPARE, SIDE, near):
            return w
        r = self.drive(**{"deg" if deg else "m": v}); return None if r["result"] == "ok" else r["result"]

    def drive(self, **k):
        """The wheels, and what they say was driven goes into the place. An arm may be folding meanwhile, within the cart's own circle."""
        r = post("drive", along=1, **k); g = r["cart"]["gone"]; t = np.radians(self.at[2] + g["deg"] / 2); self.at += [g["m"] * 100 * np.cos(t), g["m"] * 100 * np.sin(t), g["deg"]]; self.save(); return r

    def free(self, a, b):
        """Whether all the floor between a and b cm ahead was seen, and nothing on it."""
        x, y = np.mgrid[a:b:CELL / 2, -SIDE:SIDE + 1:CELL / 2]; return bool((self.g[tuple(self.cells(np.c_[x.ravel(), y.ravel()]).T)] == 1).mean() > .97)

    def way(self, goal, close=20.):
        """[(kind, value)]: legs to within `close` cm of goal (map, cm), as "deg" and "m"; None if there is none. Cells of 5 cm, headings of 5 degrees."""
        yy = np.hypot(*(np.indices((N, N)) - N / 2 + .5 - (self.at[:2] / CELL)[:, None, None])) * CELL; bad = ((self.g == 2) | (self.g == 0) & (yy > NEAR + 15)).astype(np.float32); hit = []
        for a in np.radians(np.arange(72) * 5.):
            k = np.zeros((31, 31), np.float32); i, j = (np.indices((31, 31)) - 15) * CELL; x, y = i * np.cos(a) + j * np.sin(a), -i * np.sin(a) + j * np.cos(a); k[(x > -25) & (x < FRONT + 6) & (np.abs(y) <= SIDE)] = 1; hit.append(cv2.filter2D(bad, -1, k, borderType=cv2.BORDER_REPLICATE) > 1.5)
        s = (*(int(v) for v in np.round(self.at[:2] / CELL)), int(round(self.at[2] / 5)) % 72); G = goal / CELL; Q = [(0, 0., s)]; cost = {s: 0.}; back = {}; end = None
        while Q and len(cost) < 400000:
            _, c, n = heapq.heappop(Q); x, y, a = n
            if c > cost[n]:
                continue
            if np.hypot(x - G[0], y - G[1]) * CELL < close:
                end = n; break
            d = np.radians(a * 5); nx = [((x, y, (a + e) % 72), 1.2 + .8 * (n not in back or back[n][1] != "deg"), "deg") for e in (1, -1)] + [((x + int(round(2 * np.cos(d))), y + int(round(2 * np.sin(d))), a), 2., "m")]
            for m, w, kind in nx:
                i, j = m[0] + N // 2, m[1] + N // 2
                if not (0 <= i < N and 0 <= j < N) or hit[m[2]][i, j] and not hit[a][x + N // 2, y + N // 2] or hit[m[2]][i, j] and kind == "m":
                    continue
                if c + w < cost.get(m, 1e9):
                    cost[m] = c + w; back[m] = n, kind; heapq.heappush(Q, (c + w + np.hypot(m[0] - G[0], m[1] - G[1]), c + w, m))
        if end is None:
            return None
        path = [end]
        while path[-1] in back:
            path.append(back[path[-1]][0])
        path = path[::-1]; self.path = np.array([p[:2] for p in path]) * CELL; legs = []; h = self.at[2]; i = 0; here = self.at[:2]
        def clear(p, q):                                       # straight from p to q (cm), turned that way
            d = q - p; a = int(round(np.degrees(np.arctan2(d[1], d[0])) / 5)) % 72; k = np.round(np.linspace(p, q, int(np.hypot(*d) / 4) + 2) / CELL).astype(int) + N // 2; return not hit[a][k[1:, 0], k[1:, 1]].any()
        while i < len(path) - 1:                               # the farthest point of the path that a straight line reaches, and on from there
            far = [k for k in range(i + 1, len(path)) if np.hypot(*(self.path[k] - here)) > 8]
            if not far:
                break
            i = next((k for k in far[::-1] if clear(here, self.path[k])), far[0]); e = self.path[i] - here; to = np.degrees(np.arctan2(e[1], e[0])); turn = (to - h + 180) % 360 - 180; legs += [("deg", float(turn))] * int(abs(turn) > 2) + [("m", float(np.hypot(*e)) / 100)]; h = to; here = self.path[i]
        return legs

    def picture(self, im, z):
        s = 100; y, x = np.mgrid[-s:s, -s:s]; k = self.g[tuple(self.cells(np.c_[(s * .5 - y.ravel()) * CELL / 1.25, -x.ravel() * CELL / 1.25]).T)].reshape(2 * s, 2 * s)
        m = np.array([[90, 90, 90], [235, 235, 235], [40, 40, 220]], np.uint8)[k]; m = cv2.resize(m, (720, 720), interpolation=cv2.INTER_NEAREST); px = 720 / 200 / (CELL / 1.25); o = (360, int(360 + s * .5 * 3.6))
        if hasattr(self, "path"):
            t = np.radians(self.at[2]); e = self.path - self.at[:2]; f = np.c_[e[:, 0] * np.cos(t) + e[:, 1] * np.sin(t), -e[:, 0] * np.sin(t) + e[:, 1] * np.cos(t)]; cv2.polylines(m, [np.int32(np.c_[o[0] - f[:, 1] * px, o[1] - f[:, 0] * px])], False, (0, 160, 0), 3)
        cv2.rectangle(m, (int(o[0] - SIDE * px), int(o[1] - FRONT * px)), (int(o[0] + SIDE * px), int(o[1] + 20 * px)), (200, 120, 0), 2); [cv2.circle(m, o, int(r * px), (150, 150, 150), 1) for r in (100, 200, 300)]
        w = [cv2.imdecode(np.frombuffer(urllib.request.urlopen(f"http://127.0.0.1:8765/frame/{c}_wrist", timeout=5).read(), np.uint8), 1) for c in ("left", "right")]
        cv2.imwrite(str(FILE.with_name("roam.jpg")), np.hstack([im, m, np.vstack([cv2.resize(k, (480, 360)) for k in w])]))


def gap(z):
    """cm free before the front, by this look alone: the map's cells of 5 cm are too coarse close to a wall."""
    p, _ = floor(z); x = np.sort(p[(p[:, 0] > FRONT + 1) & (p[:, 0] < 150) & (np.abs(p[:, 1]) < SIDE + 2) & (p[:, 2] > 4) & (p[:, 2] < 130), 0]); return float(x[20]) - FRONT if len(x) > 20 else 99.


def spot(z, u, v):
    """Where the floor at this pixel of the head picture is: cm ahead, cm left."""
    y, x = np.mgrid[0:head.H:4, 0:head.W:4]; d = np.nan_to_num(z[::4, ::4]); P = np.dstack([(x - head.W / 2) * d / head.FX, (y - head.H / 2) * d / head.FY, d]); off = np.hypot(*np.moveaxis(eyes.lens(P) - [u, v], 2, 0)) + 999 * (d < 20); k = np.unravel_index(off.argmin(), off.shape)
    if off[k] > 12:
        raise SystemExit("no depth at that pixel")
    p, h = floor(z); ok = solid(z); return p[np.flatnonzero(np.flatnonzero(ok.ravel()) == np.ravel_multi_index(k, off.shape))[0], :2]


def eyes_front():
    c = post("state")["cart"]
    if abs(c["tilt"] - DRIVE) > 3 or abs(c["pan"]) > 3:
        post("head", pan=0, tilt=DRIVE)


def travel(m, u, v, dry, most, goal=None, close=20., last=False):
    eyes_front()
    im, z = shots(); m.see(z)
    for n in range(most + 1):
        if goal is None:
            a = spot(z, u, v); t = np.radians(m.at[2]); goal = m.at[:2] + [a[0] * np.cos(t) - a[1] * np.sin(t), a[0] * np.sin(t) + a[1] * np.cos(t)]; print(f"goal {a[0]:.0f} cm ahead, {a[1]:.0f} left", flush=True)
        legs = m.way(goal, close)
        if n == 0 or not legs:
            say("way:", "none" if legs is None else "there" if not legs else ", ".join(f"{v:+.0f} deg" if k == "deg" else f"{v:.2f} m" for k, v in legs))
        if not legs or dry or n == most:
            break
        for k, v in legs[:1 if legs[0][0] == "m" or abs(legs[0][1]) > 20 else 2]:
            v = float(np.clip(v, -175, 175) if k == "deg" else min(v, LEG)); r = m.drive(**{k: v}); say(f"{k} {v:.2f}: {r['result']}")
            if r["result"] != "ok":
                return im, z
        if last and np.hypot(*(goal - m.at[:2])) < close:      # there by the wheels, and the caller looks for himself
            return im, z
        im, z = shots(); m.see(z); m.save(); say("looked")
    return im, z


def main(words):
    if "at" in words:
        m = Map(); i = words.index("at"); x, y, a = (float(k) for k in words[i + 1:i + 4]); dry = "dry" in words; most = int(words[words.index("legs") + 1]) if "legs" in words else 12; im, z = travel(m, 0, 0, dry, most, np.array([x, y]), 6.)
        turn = (a - m.at[2] + 180) % 360 - 180
        if not dry and np.hypot(*(m.at[:2] - [x, y])) < 9 and abs(turn) > 1:
            print("turn", round(turn), m.leg(f"{turn:.1f}d", True) or "ok"); im, z = shots(); m.see(z)
        m.save(); m.picture(im, z); print(f"at {m.at.round(1).tolist()}"); return
    if "to" in words:
        m = Map(); i = words.index("to"); most = int(words[words.index("legs") + 1]) if "legs" in words else 12; im, z = travel(m, float(words[i + 1]), float(words[i + 2]), "dry" in words, most); m.save(); m.picture(im, z); print(f"at {m.at.round(0).tolist()}"); return
    if "glance" in words:
        m = Map("new" in words); m.g[:] = 0; seen = []                  # what was seen before may have moved; the place stays
        if "new" in words:                                   # remembered places count from the old map's start
            FILE.with_name("places.json").unlink(missing_ok=True)
        for a, b in [(a, -6) for a in range(150, -151, -60)] + [(a, 34) for a in range(-150, 151, 60)]:      # level for the walls, then down for the floor near by
            post("head", pan=a, tilt=b); im, z = shots(); seen.append(m.look(z)[:3]); cv2.imwrite(str(FILE.with_name(f"glance{a}{'_down' * (b > 0)}.jpg")), im)
        m.where(np.vstack([w for w, _, _ in seen]), np.vstack([l for _, l, _ in seen]))         # once, by all of it: put right half way round, the walls came out double
        for _, low, up in seen:
            m.paint(low, up)
        if m.room is None or "add" in words:
            m.room = m.g.copy() if m.room is None else np.where(m.g > 0, m.g, m.room)
        m.g = m.room.copy(); m.save(); m.picture(im, z); return
    eyes_front(); m = Map("new" in words); near = "near" in words; legs = [w for w in words if w not in ("new", "look", "near")]
    for w in [*legs, None]:
        im, z = shots(); h = m.see(z); m.save(); cv2.imwrite(str(FILE.with_name(f"roam_{m.at[2] % 360:03.0f}.jpg")), im)
        if w is None:
            break
        if no := m.leg(w, near):
            print(f"STOP before {w}: {no}"); break
        print(w, "done", flush=True)
    m.picture(im, z); d = [v for v in range(5, 300, 5) if not m.why_not(FRONT, FRONT + v + SPARE, SIDE, True)]
    print(f"at {m.at.round(0).tolist()}, camera {h:.0f} cm over the floor, free ahead {d[-1] if d else 0} cm; picture {FILE.with_name('roam.jpg')}")


if __name__ == "__main__":
    main(sys.argv[1:])
