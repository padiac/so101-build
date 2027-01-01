"""The lid lies crooked on the open box: both hands push the corners that stick out, it turns and drops in (P24; the owner's idea: like the T block, and no gripping).

    python tools/llm/square.py see | lid | place      where both are | the lid into its seat | the box, open or shut, to its place and THEN straight

Poses are x, y (cm), angle (degrees) on the table as the head camera sees it: x right, y away from the cart; 0 is parallel to the picture. Box and lid are found by their common dark outline.
Each hand takes the corner of its side that sticks out. Where one is already flush, that hand stands at the wall and is what the lid turns against. What is left afterwards is drawn
along with the fingers in a hole of the lid (`lid.nudge`). 2026-12-31: three times out of three with the corners marked by eye.
"""
import sys

import cv2
import numpy as np
from scipy.optimize import least_squares, minimize

import eyes
import hand
import head
import scene
import table

ROBOT = eyes.ROBOT
ONE = .008                                                 # share of the box's area by which a lid must explain the outline better before it counts as sticking out (.5 cm is .025)
RIM, LIES = 5.1, 6.1                            # cm: the box's rim, the upper side of a lid that lies on it
MIDDLE = (2., 17.)                                        # where the box belongs: midway between the arms (the owner). There, with the lid a quarter turned, both arms reach all of it; 7 cm farther left neither did
NEAR = 2.                                                  # cm from there that do not matter
CLEAR = (12, 18, 12, 100)                                  # where the left hand waits: it hides nothing from the head camera there
K = np.array([(-7.5, 7.5), (7.5, 7.5), (7.5, -7.5), (-7.5, -7.5)])      # corners: back left, back right, front right, front left
SIDE = {"left": (0, 3), "right": (1, 2)}


def corners(v):
    a = np.radians(v[2]); return K @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]) + v[:2]


class View:
    """One head picture: between its pixels, the table and the numbers of either arm."""
    def __init__(self, im=None, z=None):
        self.im, z = eyes.shots() if im is None else (im, z); self.z = z; self.N, self.x, self.y, self.O = eyes.plane(z); self.map = {a: head.match(ROBOT[a]) for a in ROBOT}

    def px(self, p, h):
        p = np.atleast_2d(p); return eyes.lens(self.O + p[:, :1] * self.x + p[:, 1:] * self.y + h * self.N)

    def at(self, px, h):
        return least_squares(lambda k: self.px(k, h)[0] - px, [0, 40]).x

    def arm(self, p, who):
        return np.array(head.to_arm(p, self.map[who]))

    def pose(self, v, who):
        """The same pose in an arm's numbers, as shapes.py and lid.py have it."""
        o, e = self.arm(v[:2], who), self.arm(np.array(v[:2]) + [np.cos(np.radians(v[2])), np.sin(np.radians(v[2]))], who) - self.arm(v[:2], who); return np.array([*o, np.degrees(np.arctan2(e[1], e[0]))])

    def outline(self, box, lid, size, k):
        m = np.zeros(size, np.uint8); q = corners(box)
        for c, hs in ((q, (RIM, 0)), (None if lid is None else corners(lid), (LIES, RIM))):
            if c is not None:
                cv2.fillConvexPoly(m, cv2.convexHull((np.vstack([self.px(c, h) for h in hs]) * k * 8).round().astype(np.int32)), 255, shift=3)
        return m

    def find(self):
        for o in (5, 15, 25):                              # a lid on the table whose corner touches the box in the picture has to be cut off it
            try:
                return self.parts(o)
            except hand.Stop as x:
                why = x
        raise why

    def parts(self, o):
        """Box and lid from their common outline on the white table. The lid may be anything from seated to 45 degrees off."""
        k = .5; g = cv2.cvtColor(cv2.resize(self.im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY); m = cv2.morphologyEx((g < 75).astype(np.uint8), cv2.MORPH_OPEN, np.ones((o, o), np.uint8)); n, lab, st, mid = cv2.connectedComponentsWithStats(m); best = None
        for i in range(1, n):                              # the dark thing about as big as the box where the hands reach; a black tool box stands behind (2026-12-31)
            p = self.at(mid[i] / k, 4); a = st[i][4]; full = self.outline((*p, 0), None, g.shape, k).astype(bool).sum() if abs(p).max() < 60 and min(np.hypot(*self.arm(p, a)) for a in ROBOT) < 36 else 0
            if full and .8 < a / full < 2 and (best is None or abs(a / full - 1.1) < best[0]):
                best = abs(a / full - 1.1), i, p
        if best is None:
            raise hand.Stop("no box in the head picture")
        _, i, p = best; seen = (lab == i).astype(np.uint8); c, _ = cv2.findContours(seen, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); seen = cv2.drawContours(np.zeros_like(seen), c, -1, 1, -1).astype(bool); area = self.outline((*p, 0), None, g.shape, k).astype(bool).sum()
        cost = lambda v: float(np.logical_xor(self.outline(v[:3], v[3:], g.shape, k) > 0, seen).sum()) / area; out = []
        for a in (-20, 0, 20):
            for d in (-20, -10, 0, 10, 20):
                v = np.array([*p, a, *p, a + d], float); out.append((cost(v), v))
        out.sort(key=lambda o: o[0]); done = []
        for _, v in out[:5]:
            for step in (2., .7):
                r = minimize(cost, v, method="Nelder-Mead", options={"maxfev": 350, "xatol": .02, "fatol": 1e-4, "initial_simplex": np.vstack([v, v + np.diag([step, step, 6 * step, step, step, 6 * step])])}); v = r.x
            done.append((r.fun, v))
        e, v = min(done, key=lambda o: o[0]); self.box, self.lid, self.e = v[:3], v[3:], e
        one = lambda v: float(np.logical_xor(self.outline(v, None, g.shape, k) > 0, seen).sum()) / area; self.alone = min((minimize(one, np.array([*p, a], float), method="Nelder-Mead", options={"maxfev": 250, "xatol": .02, "fatol": 1e-4, "initial_simplex": np.array([*p, a]) + np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 6)])}) for a in (-25, -10, 0, 10, 25)), key=lambda r: r.fun)
        if min(e, self.alone.fun) > .06:
            self.draw(); raise hand.Stop(f"box and lid do not explain what is dark there ({min(e, self.alone.fun):.2f}): a hand before them?")
        h = self.heights(self.alone.x); empty = len(h) > 12 and np.median(h) < 2.5; self.shut = self.alone.fun < .05 and (self.closed() or empty and self.alone.fun < self.e + ONE)      # one plain box, open or with its lid in
        if self.shut:
            self.box = self.lid = self.alone.x
        turn = 90 * np.round(self.box[2] / 90); self.box = self.box - [0, 0, turn]; self.lid = self.lid - [0, 0, turn]      # a square: the angle nearest to straight
        return self

    def heights(self, v):
        """How high it is over the table along the four edges of what lies at v, 25 patches, holes left out (cm)."""
        h, q = head.table(self.z)[:2]; a = np.radians(v[2]); d = q[..., :2] - v[:2]; x, y = d @ [np.cos(a), np.sin(a)], d @ [-np.sin(a), np.cos(a)]; ok = np.isfinite(h); out = []
        for i in np.arange(-7, 6, 2.8):
            for j in np.arange(-7, 6, 2.8):
                m = ok & (x > i) & (x < i + 2.8) & (y > j) & (y < j + 2.8); out += [np.percentile(h[m], 70)] if m.sum() > 5 else []
        return np.array(out)

    def closed(self):
        """The lid in its seat? By depth: its upper side is then 5.0 cm over the table everywhere, 6.1 where it lies on the rim, and an open box is 0 inside. The outline cannot tell: a seated lid was taken for one that sticks out .5 cm, and pushed on (2026-12-31, the owner saw it)."""
        h = self.heights(self.alone.x); return bool(len(h) > 12 and np.median(h) > 4.3 and np.percentile(h, 90) < 5.55)

    def off(self):
        """How the lid lies on the box: right, away (in the box's directions), degrees, and how far its worst corner is off."""
        a = np.radians(self.box[2]); d = self.lid[:2] - self.box[:2]; return np.array([d[0] * np.cos(a) + d[1] * np.sin(a), -d[0] * np.sin(a) + d[1] * np.cos(a), self.lid[2] - self.box[2], np.hypot(*(corners(self.lid) - corners(self.box)).T).max()])

    def draw(self, name="square"):
        im = self.im.copy()
        for v, h, c in ((self.box, RIM, (0, 200, 255)), (self.lid, LIES, (0, 255, 0))):
            cv2.polylines(im, [self.px(corners(v), h).round().astype(np.int32)], True, c, 1)
        cv2.imwrite(str(hand.PICS.parent / f"{name}.jpg"), im)


def slab(view):
    """The lid lying on the table: corners in table numbers, or None. By its dark outline beside the box, for it is too thin for the depth camera."""
    g = cv2.GaussianBlur(cv2.cvtColor(view.im, cv2.COLOR_BGR2GRAY), (5, 5), 0); m = (g < 75).astype(np.uint8); cv2.fillConvexPoly(m, cv2.convexHull(np.vstack([view.px(scene.grown(corners(view.box), .5), h) for h in (RIM, 0)]).round().astype(np.int32)), 0)
    for o in (3, 11):                                      # 11: cuts off a cable that the lid touches
        n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((o, o), np.uint8)))
        for i in range(1, n):
            if st[i][4] > 8000:
                c, _ = cv2.findContours((lab == i).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE); P = np.array([view.at(q, 1.) for q in cv2.approxPolyDP(cv2.convexHull(max(c, key=cv2.contourArea)), 6, True)[:, 0].astype(float)], np.float32)
                (_, size, _) = r = cv2.minAreaRect(P)
                if 12 < min(size) and max(size) < 18.5 and cv2.contourArea(cv2.convexHull(P)) > 130:
                    return cv2.boxPoints(r).astype(float)
    return None


def lies(view):
    """Pose of the lid on the table in table numbers, the right one of its four ways: the white table shows through its holes."""
    import shapes
    P = view.slab; c = P.mean(0); a = np.degrees(np.arctan2(*(P[1] - P[0])[::-1])); g = cv2.cvtColor(view.im, cv2.COLOR_BGR2GRAY) > 110; best = None
    for q in range(4):
        v = np.array([*c, (a + 90 * q + 180) % 360 - 180]); m = np.zeros(g.shape, np.uint8); [cv2.fillPoly(m, [view.px(shapes.move(np.asarray(h) * (1, -1), v), .5).round().astype(np.int32)], 1) for _, h in shapes.holes(False)]; s = (g & (m > 0)).sum() / max((m > 0).sum(), 1)
        if best is None or s > best[0]:
            best = s, v
    return best[1]


def look(name="square"):
    """Hands out of the picture, then where box and lid are and what else stands on the table: told to the arms, which refuse every way that runs into any of it. Before every step."""
    clear(); v = View().find(); v.draw(name); B = corners(v.box); t = .5; walls = [(np.array([B[i], B[(i + 1) % 4], (B[(i + 1) % 4] - v.box[:2]) * (1 - t / 7.5) + v.box[:2], (B[i] - v.box[:2]) * (1 - t / 7.5) + v.box[:2]]), 0., RIM) for i in range(4)]
    v.slab = slab(v); known = {"box": walls}
    if v.slab is not None:
        known["lid"] = [(v.slab, 0., 1.)]
    elif not v.shut or v.closed():
        known["lid"] = [(corners(v.lid), 4.1, RIM if v.shut else LIES)]
    scene.tell(v, **known); return v


def use(who):
    hand.arm.ARM = who; table.use(ROBOT[who])


def plan(view, now, goal, low, more, both=True):
    """For both arms (or, not both, for whichever reaches): where the finger starts on the edge, which way, how far to the goal's edge, and the yaw."""
    out, ends = {}, []
    for who, side in SIDE.items():
        use(who); L, B = [[view.arm(p, who) for p in corners(v)] for v in (now, goal)]; a, b = side; e = (B[b] - B[a]) / np.hypot(*(B[b] - B[a])); n = np.array([-e[1], e[0]]); n = n if (sum(B) / 4 - B[a]) @ n > 0 else -n
        i, j = sorted(side, key=lambda k: (L[k] - B[a]) @ n); ends.append(i < 2); p = L[i] + 1.2 * (L[j] - L[i]) / np.hypot(*(L[j] - L[i])); far = (B[a] - p) @ n
        for w in (0, 180, 20, 200, -20, 160, 45, 225, -45, 135, 90, -90):
            yaw = (np.degrees(np.arctan2(e[1], e[0])) + w + 180) % 360 - 180
            if hand.reaches([(*(p + d * n), h) for d, h in ((-2.5, 11), (-2.5, low), *((d, low) for d in np.linspace(0, far + more, 5)))], yaw):
                break
        else:
            if both:
                raise hand.Stop(f"the {who} hand does not reach {p.round(1)}")
            print(f"the {who} hand does not reach {p.round(1)}: without it", flush=True); ends.pop(); continue
        out[who] = p, n, far, yaw; print(who, "back" if i < 2 else "front", "corner sticks out", round(float(far), 2), flush=True)
    if not out or len(ends) == 2 and ends[0] == ends[1] or sum(v[2] for v in out.values()) < .5:
        raise hand.Stop("not two opposite corners: that would not turn it")
    return out


def push(todo, low, more, name="lid", outlines=(), stay=False):
    """name: what is pushed; outlines: its corners along the way; stay: the hands stay there."""
    scene.clear_way(name, outlines)

    def go(who, d, h, speed, trims=0, must=False):
        use(who); p, n, _, yaw = todo[who]; q = p + d * n; r = hand.cmd(f"tip x={q[0]:.2f} y={q[1]:.2f} z={table.M['z'] + h:.2f} yaw={yaw:.1f} speed={speed} trims={trims}", must)
        if r["result"] != "ok":
            print(who, r["result"][:60], flush=True); r = hand.send("state")      # it has pushed as far as it can
        return round(float((np.array(r["tip_cm"][:2]) - p) @ n), 2)
    for who in todo:
        use(who); hand.leave(11); hand.cmd("grip pos=2"); go(who, -2.5, 11, 45, 0, True)
    for who in todo:
        go(who, -2.5, low, 30, 1, True)
    try:
      with scene.touching("box", "lid"):
          for t in np.linspace(0, 1, max(6, int((max(v[2] for v in todo.values()) + more + 1.5) / .4) + 2)):
              at = [go(who, -2 + t * (todo[who][2] + more + 1.5), low, 20, 2 * int(t == 1)) for who in todo]
          print("fingers got to", at, "of", [round(float(v[2]), 2) for v in todo.values()], flush=True)
    finally:
        with scene.touching("box", "lid"):                 # it still stands against it when it goes back: the check held it there (2026-12-31)
            for who in () if stay else todo:
                go(who, -1.5, low, 25); hand.leave(11)


def stand(view, who, p, n, far, low=4.6):                             # as plan() has it: start, way, how far, yaw; None: out of reach
    use(who); q = view.arm(p, who); m = view.arm(p + n, who) - q; m /= np.hypot(*m); base = np.degrees(np.arctan2(m[1], m[0])) + 90
    for w in (0, 180, 20, 200, -20, 160, 45, 225, -45, 135, 90, -90):
        yaw = (base + w + 180) % 360 - 180
        if hand.reaches([(*(q + t * m), h) for t, h in ((-2.5, 11), (-2.5, low), (0, low), (far + .7, low))], yaw):
            return q, m, far, yaw


def press(view, i, d, over=False):
    """The lid lies straight but sticks out on one side (i: 0 sideways, 1 along): one hand stands behind the box on the other side and holds it, the other pushes the lid in from where it sticks out, to the wall (the owner). over: the lid is far off, pushed at the middle and not yet against the wall."""
    a = np.radians(view.box[2]); X = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); way = -np.sign(d[i]) * X[i]; far = abs(d[i]); edge = view.lid[:2] - 7.5 * way; wall = view.box[:2] + 7.5 * way

    out = [(-(q - view.box[:2]) @ way, (q - view.lid[:2]) @ X[1 - i]) for q in corners(view.lid)]; c = np.sign(max(out)[1])

    spots = ((0, 0), (1.5, 0), (-1.5, 0), (0, 3), (0, -3), (3, 0), (-3, 0)) if over else ((6.3 * c, -6.3 * c), (5 * c, -5 * c), (5 * c, 0), (3 * c, -3 * c), (0, 0), (-3 * c, 3 * c))      # as near as can be to the corner that sticks out most, the holder at the opposite one: there it turns most (the owner)
    for held in (True, False):                             # nobody reaches behind the box: then alone. The lid slides on the box sooner than the box on the table
        for pusher, holder in (("left", "right"), ("right", "left")):
            for s, t in spots:
                one, two = stand(view, pusher, edge + s * X[1 - i], way, far), stand(view, holder, wall + t * X[1 - i], -way, 0.) if held else None
                if not one or held and not two:
                    continue
                print(pusher, "pushes", round(float(far), 1), "cm,", f"{holder} holds the box" if held else "alone", flush=True)
                with scene.touching("box", "lid"):
                    if held:
                        push({holder: two}, 4.6, 0., stay=True)
                    push({pusher: one}, 4.6, -.3 if over else .9)
                    if held:
                        use(holder); q, m, _, yaw = two; r = q - 1.5 * m; hand.cmd(f"tip x={r[0]:.2f} y={r[1]:.2f} z={table.M['z'] + 4.6:.2f} yaw={yaw:.1f} speed=25 trims=0", False); hand.leave(11)
                return
    raise hand.Stop("no hand reaches the side where the lid sticks out")


def clear():
    """Both hands out of the head camera's sight."""
    use("right"); hand.leave(11); hand.home(); use("left"); hand.leave(11); x, y, h, yaw = CLEAR; hand.cmd("grip pos=2"); hand.cmd(f"tip x={x} y={y} z={table.M['z'] + h:.2f} yaw={yaw} speed=45 trims=0")


def seat(turned=0, tries=5):
    """The lid that lies on the box into its seat; turned: 0, 90, 180 or 270 degrees, how it lies on the box, for the outline does not tell. Returns how many moves it took, or None."""
    for k in range(tries + 1):
        v = look(); d = v.off(); print(f"look {k}: lid {d[0]:+.1f} right {d[1]:+.1f} away {d[2]:+.0f} degrees, corner off {d[3]:.1f} cm, outline {v.e:.3f}, as one box {v.alone.fun:.3f}", flush=True)
        if v.shut or k == tries:
            return k if v.shut else None
        t = np.radians(d[2]); far = abs(K @ np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]]) + d[:2]).max(1); print("corners inside the box:", int((far < 7.2).sum()), flush=True)
        if abs(d[2]) > 8 and (far < 7.2).any() and max(abs(d[:2])) > .7:      # a corner that is inside drops in while it turns (the owner): first over, then turned, as with the box: turned from there, one hand came down on the box (2026-12-31)
            press(v, int(abs(d[1]) > abs(d[0])), d, True)
        elif abs(d[2]) > 8 or max(abs(d[:2])) < .4:           # a few degrees come right by themselves along the wall
            push(plan(v, v.lid, v.box, 4.6, .7), 4.6, .7, "lid")
        else:                                              # straight, but beside its seat: the longer way first
            press(v, int(abs(d[1]) > abs(d[0])), d)


def shove(v, goal):
    """The box with its lid on to its place: one hand pushes from outside against the middle of a wall, above the pieces that lie beside it. First the longer way; a centimetre along does not matter."""
    for k in range(2):
        a = np.radians(v.box[2]); X = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); far = X @ (np.array(goal) - v.box[:2]); i = int(abs(far[1]) > abs(far[0])); print("box", v.box.round(1), "to go", far.round(1), flush=True)
        if abs(far[i]) < 1.5:
            return
        n = np.sign(far[i]) * X[i]; todo = None
        for who in ("right", "left") if n[0] < 0 else ("left", "right"):
            s = stand(v, who, v.box[:2] - 7.5 * n, n, abs(far[i]), 4.3)
            if s:
                todo = {who: s}; break
        if not todo:
            raise hand.Stop("no hand reaches the wall to push")
        push(todo, 4.3, -.4, "box", [corners((*(v.box[:2] + t * abs(far[i]) * n), v.box[2])) for t in np.linspace(0, 1, 6)]); v = look()


def middle(goal, v):
    """The OPEN box to its place, by one hand (the owner: one hand moves it, two hands turn it): the closed fingers go into it and press against the middle of a wall from inside, first sideways, then along."""
    if v.closed():
        return shove(v, goal)
    at, low = v.box[:2].copy(), 2.2; a = np.radians(v.box[2]); X = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); far = X @ (np.array(goal) - at); print("box", v.box.round(1), "to go", far.round(1), flush=True); legs = []
    for i in (0, 1):
        if abs(far[i]) > .7:
            w = np.sign(far[i]) * X[i]; legs.append([at + d * w for d in np.linspace(0 if legs else 3.5, 6.6 + abs(far[i]), 8)]); at = at + far[i] * X[i]; legs[-1].append(at)
    if not legs:
        return
    scene.clear_way("box", [corners((*(v.box[:2] + s * far[0] * X[0] + u * far[1] * X[1]), v.box[2])) for s, u in [*((s, 0) for s in np.linspace(0, 1, 6)), *((1, u) for u in np.linspace(0, 1, 6))]])
    for who in ("right", "left") if far[0] > 0 else ("left", "right"):      # the one on whose side it goes to
        use(who); path = [v.arm(p, who) for l in legs for p in l]; yaw = next((y for y in range(0, 360, 15) if hand.reaches([(*p, h) for p, h in [(path[0], 9), *((p, low) for p in path), (path[-1], 11)]], y)), None)
        if yaw is not None:
            break
    else:
        raise hand.Stop("neither hand reaches all of that way")
    print(who, "hand, yaw", yaw, flush=True)
    go = lambda p, h, s, k=0: hand.cmd(f"tip x={p[0]:.2f} y={p[1]:.2f} z={table.M['z'] + h:.2f} yaw={(yaw + 180) % 360 - 180} speed={s} trims={k}"); hand.leave(11); hand.cmd("grip pos=2"); go(path[0], 9, 45); go(path[0], low, 30, 1)
    with scene.touching("box"):
        for p in path:
            go(p, low, 20)
        go(path[-1], 11, 40)


def place(angle=0., goal=MIDDLE):
    """The box, with or without its lid, to its place and THEN parallel to the cart (or `angle` from that). The only way to turn a box: it is never turned where it does not belong, for moving it turns it again
    (the owner, three times on 2026-12-31; I had turned it 8 cm beside its place because the two were separate commands)."""
    for k in range(5):
        v = look(); print("box", v.box.round(1), flush=True)
        if np.hypot(*(v.box[:2] - goal)) > NEAR and k < 3:
            middle(goal, v); v = look(); print("box", v.box.round(1), "after moving", flush=True)
        if abs(v.box[2] - angle) < 8 or k == 4:             # good enough (the owner): the lid is laid by where the box is
            return abs(v.box[2] - angle) < 8
        more = .4 if abs(v.box[2] - angle) > 20 else -.1      # the lid is stopped by the walls, the box by nothing: pushed .4 on, 7 degrees became 10 the other way; -.6 turned it by 1 (2026-12-31)
        push(plan(v, v.box, np.array([*v.box[:2], angle]), 3.2, more, False), 3.2, more, "box", [corners((*v.box[:2], a)) for a in np.linspace(v.box[2], angle, 8)])


if __name__ == "__main__":
    try:
        what = sys.argv[1]
        if what == "see":
            v = View().find(); v.draw(); print("box", v.box.round(2), "lid", v.lid.round(2), "off", v.off().round(2), "outline", round(v.e, 3), "as one box", round(v.alone.fun, 3), "shut (or no lid)" if v.shut else "lid sticks out")
        elif what == "lid":
            n = seat(float(sys.argv[2]) if len(sys.argv) > 2 else 0); print("seated after", n, "moves" if n is not None else "")
        elif what == "place":
            place(float(sys.argv[2]) if len(sys.argv) > 2 else 0.)
    except hand.Stop as x:
        print("STOP", x)
