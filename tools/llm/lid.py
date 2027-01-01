"""The lid of the shape box: off to the left of the box, and on again (P24). Always the same way, nothing to be measured by hand.

    python tools/llm/lid.py off | on
    python tools/llm/lid.py practice N            off and on again N times, every try in figures/llm/lid_practice.jsonl
    python tools/llm/lid.py aside                 the lid lies on the table: slides it to its place left of the box
    python tools/llm/lid.py box X Y ANGLE        takes the open box by its right wall and drags it there: after some rounds it has wandered off (the owner's idea)

The bar between the hexagon and the round hole is gripped, 1.2 cm thick: with the jaw nearly shut both fingers reach equally low. Wide grips do not work on a lid that lies on the table:
the moving finger swings up as it opens, 6 cm apart it passed over the lid, and 3 cm apart its thin end slid into the star's arm (2026-12-31). Poses are x, y, angle in the left arm's numbers, for a lid seen from above.
"""
import json
import sys
import time

import cv2
import numpy as np
from scipy.optimize import least_squares

import calib_eyes as C
import eyes
import hand
import head
import scene
import shapes
import table

ARM, KEEP = "left", hand.PICS.parent / "lid.json"          # where box and lid were last
BAR, WAY = np.array([-3.14, -.92]), 255.                   # on the lid's drawing: where the fixed finger presses, on the round hole's edge straight over its middle (1 cm beside it the lid turned
                                                           # 11 degrees in the hand, along the round, 2026-12-31), and the way from the hexagon to there
RIMMED = .75                                               # cm of lid between its left edge and the round hole
WIDE, ROOM, OPEN = 1.35, .55, 3.2                                     # cm between the two, how far from it the fixed finger goes down, and how wide the hand is then: at 2.45 the other finger came down on the bar, half a centimetre short of its hole (2026-12-31)
HELD, SHIFT, RISEN = 10.6, (.62, -.21), .8                 # how the lid sits in the hand once it hangs there: turned by so many degrees round the fixed finger, moved (cm, arm directions at yaw 21.6) and
                                                           # higher than it was gripped. From the wrist picture before letting go; 11 degrees also in the landing before (2026-12-31)
LAID = 90                                                  # degrees the lid lies turned on the box: it is square and fits all four ways, and the way it was made the wrist would have to go to -156, past its camera cable
CROOKED = (20, -20, 16, -16)                               # degrees besides, so that all four corners lie outside on the rim: at 20 the lid may be 2.4 cm off before one comes inside and drops in, at 13 only 1.8 (the owner saw a corner inside)
HIGH = 9.                                                  # cm the hand rises before it goes anywhere: at home it is beside the box and lower than its wall, and took the box along (2026-12-31)
OVER = 17.                                                 # cm over the table while the lid hangs in the hand, which is as high as the arm gets over the box: it hangs down by its far side nearly upright, and at 15 (and the hand sinks) took the box 3 to 5 cm along (film, 2026-12-31)
BESIDE, NEARER, TURN = 20.5, 5., LAID                                   # cm the lid lies to the left of the box and nearer to the cart, and degrees turned


def fit(D, project, v, h, thick, ok=lambda q: np.ones(len(q), bool)):
    """Pose of the lid (or of the box: only its outline, 5 cm thick) whose edges lie on the edges of the picture, from about v. Returns it and how many pixels off."""
    top = lambda q: np.full(len(q), h); best = (99, v); ends = np.array(D.shape[::-1]) - 5
    for da in (-10, 0, 10):
        for dx, dy in ((0, 0), (1.5, 0), (-1.5, 0), (0, 1.5), (0, -1.5)):
            w = np.array(v, float) + (dx, dy, da)
            for cap in (50, 25, 10, 5, 5):
                b = C.border(w, top, project, thick)[::3]; b = b if thick < 2 else b[(np.abs(b[:, :2]).max(1) > 7.45)]; at = lambda w: project(C.laid(b[:, :2], w, top) - b[:, 2:] * (0, 0, thick)); q = at(w); b = b[(q > 4).all(1) & (q < ends).all(1) & ok(q)]
                if len(b) < 60:
                    break
                o = w.copy(); w = o + (least_squares(lambda d: np.minimum(C.read(D, at(o + (d - 1) * (1, 1, 3))), cap), np.ones(3), diff_step=.01, loss="soft_l1", max_nfev=12).x - 1) * (1, 1, 3)
            else:
                e = float(np.mean(np.minimum(C.read(D, at(w)), 9)))
                if e < best[0]:
                    best = e, w
                if e < 1.5:
                    return best[1], e
    return best[1], best[0]


def look(v, up):
    """Where the lid is, from one wrist picture taken from over its front; up: how high its upper side is over the table."""
    x, y = v[:2] + np.array([-5., 0.]); hand.cmd(f"tip x={x:.2f} y={y:.2f} z={table.M['z'] + up + 7:.2f} yaw=90 speed=60 trims=0"); im, T = hand.shot("lid_look"); w = table.M["wrist"]; c = np.r_[w["rvec"], w["t"], w["f"] / 100, w["k1"], 0]; far = C.fingers()
    v, e = fit(C.edges(im, far < 1, up > 2), lambda P: C.wrist(c, T, P), v, table.M["z"] + up, shapes.LID, lambda q: (C.read(far, q) > 6) & (np.hypot(*(q - (320, 240)).T) < 330))
    for q in C.wrist(c, T, C.laid(np.vstack(C.HOLES + [C.RIM]), v, lambda q: np.full(len(q), table.M["z"] + up))):
        cv2.circle(im, tuple(int(k) for k in q.round()), 1, (0, 255, 0), -1)
    cv2.imwrite(str(hand.PICS / "lid_seen.jpg"), im); print("lid at", v.round(2), "px off", round(e, 2), flush=True)
    if e > (5.5 if up > 2 else 3):                         # on the box many edges are black on black: 4.9 was within 2 mm by eye (2026-12-31)
        raise hand.Stop(f"the lid is not found near there ({e:.1f} pixels off)")
    return v


def box(v):
    """Where the open box is, from the head camera; the hands must not hide it."""
    im, z = eyes.shots(); N, x, y, A = eyes.plane(z); _, _, up, tilt = head.table(z); c = head.match(eyes.ROBOT[ARM]); head.same(c, up, tilt); a = np.radians(c["turn"]); R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    project = lambda P: eyes.lens(A + (k := (P[:, :2] - c["at"]) @ R)[:, :1] * x + k[:, 1:] * y + P[:, 2:] * N); v, e = fit(C.edges(im), project, v, shapes.BOXED, shapes.BOXED)
    for q in project(C.laid(C.RIM, v, lambda q: np.full(len(q), shapes.BOXED))):
        cv2.circle(im, tuple(int(k) for k in q.round()), 1, (0, 255, 0), -1)
    cv2.imwrite(str(hand.PICS / "box_seen.jpg"), im); print("box at", v.round(2), "px off", round(e, 2), flush=True)
    if e > 4.5:
        raise hand.Stop(f"the box is not found near there ({e:.1f} pixels off)")
    return v


def hold(v, room):
    """Fingertip and yaw with the fixed finger in the round hole, `room` cm from the bar."""
    d = np.radians(WAY); x, y = shapes.move([(BAR + room * np.array([np.cos(d), np.sin(d)])) * (1, -1)], v)[0]; return x, y, (v[2] - WAY + 180) % 360 - 180


def above(b):
    """Fingertip and yaw that put the hanging lid over pose b."""
    turn = lambda p, d: np.array([[np.cos(d), -np.sin(d)], [np.sin(d), np.cos(d)]]) @ p
    v = np.array(b, float) - (0, 0, HELD); x, y, yaw = hold(v, 0); c = turn(v[:2] - (x, y), np.radians(HELD)) + turn(np.array(SHIFT), np.radians(yaw - 21.6)); return *(v[:2] - c), yaw


def reaches(x, y, yaw):
    return hand.reaches([(x, y, OVER), (x, y, shapes.BOXED)], yaw)


def go(x, y, yaw, up, speed, trims=1, must=True):
    return hand.cmd(f"tip x={x:.2f} y={y:.2f} z={table.M['z'] + up:.2f} yaw={yaw:.1f} speed={speed} trims={trims}", must)


def grip(a, top, deep):
    """The bar of the lid between the fingers; top: height of its upper side over the table, deep: how far under it the fingertip goes."""
    wide = hand.reads(OPEN); x, y, yaw = hold(a, ROOM); hand.cmd(f"grip pos={wide:.0f}"); go(x, y, yaw, top + 3, 50); go(x, y, yaw, top - deep, 25, 2); r = hand.cmd("grip soft=3 to=-6"); print("gripped", r["gripper"], "load", r.get("load"), flush=True)
    if not .7 < hand.opens(r["gripper"]) < WIDE + .5 or r.get("load", 0) < hand.HOLDS:
        leave(top); raise hand.Stop(f"not the lid between the fingers: {hand.opens(r['gripper']):.1f} cm wide instead of {WIDE:.1f}, load {r.get('load')}")      # shut on nothing it reads .5; on the bar .8 to 1.4, with both fingers seen on it (2026-12-31)


def leave(top, tries=2):
    """As wide open as it came in, and straight up WITHOUT tilting; then the fingers close a little: if something stops them the lid still hangs there, and it is put down again. Only then up and away.
    (2026-12-31: leaning over as it rose it lifted the lid off its place; opened only .9 cm the lid stayed on the fingers and took the box along to the edge of the table.)"""
    import arm_server as A
    s = hand.send("state"); x, y, z = s["tip_cm"]; yaw = s["yaw"]; T = A.tip(np.array(list(s["joints"].values()))); r = np.array([x, y]) / np.hypot(x, y); lean = float(np.degrees(np.arctan2(T[:2, 2] @ r, -T[2, 2]))); u = hand.unit(yaw); x, y = x + ROOM * u[0], y + ROOM * u[1]; low = z - table.M["z"]

    def to(h, v, k=0):
        if hand.cmd(f"tip x={x:.2f} y={y:.2f} z={table.M['z'] + h:.2f} yaw={yaw:.1f} speed={v} trims={k} lean={lean:.1f}", False)["result"] != "ok":
            go(x, y, yaw, h, v, k, False)
    for k in range(tries + 1):
        hand.cmd(f"grip pos={hand.reads(OPEN):.0f}"); to(low, 15, 1)
        for h in np.arange(top + 1, top + 8, 1.):          # until it IS out of the hole: told 9.1 cm it came to 7.5, half a centimetre out, and took the lid along (2026-12-31)
            to(h, 15)
            if hand.send("state")["tip_cm"][2] - table.M["z"] > top + 2:
                break
        else:
            raise hand.Stop("the hand does not get up out of the lid; it stays there")
        r = hand.cmd(f"grip soft=3 to={hand.reads(.7):.0f}")
        if hand.opens(r["gripper"]) < 1.3:                 # told .7, the empty hand shuts to 1.1, with the bar in it to 1.5-1.7
            break
        print("the lid still hangs on the fingers:", round(hand.opens(r["gripper"]), 1), "cm apart", flush=True); to(low, 15, 1)
    else:
        hand.cmd(f"grip pos={hand.reads(OPEN):.0f}"); raise hand.Stop("the lid does not come off the fingers; it is down and the hand stays with it")
    home = np.array([x - 3.9, y]) * (1 - 4 / np.hypot(x - 3.9, y)) + [3.9, 0]; go(*home, yaw, top + 7, 40, 0, False)      # out of the hole: now on up and away from it in one go (the owner)


@scene.touching("lid", "box")
def slide(a, b, top=shapes.LID, over=9):
    """The lid over the table (or over the box: top is how high its upper side is) from pose a to pose b, by its left rim beside the round hole: the wrist reaches it there at every angle the lid comes to lie, the bar not."""
    at = lambda v, room: (*shapes.move([(-7.5 - room, 3.75)], v)[0], (v[2] + 360) % 360 - 180)
    hand.cmd(f"grip pos={hand.reads(RIMMED + 1.4):.0f}"); x, y, yaw = at(a, .6); go(x, y, yaw, top + 4, 50); go(x, y, yaw, top - .8, 25, 2); r = hand.cmd("grip soft=3 to=-6"); wide = hand.opens(r["gripper"]); print("rim gripped", round(wide, 2), r.get("load"), flush=True)
    good = abs(wide - RIMMED) < .35 and r.get("load", 0) >= hand.HOLDS
    for k in (.25, .5, .75, 1) if good else ():
        x, y, yaw = at(a + k * (b - a), 0); go(x, y, yaw, top - .7, 25, 1 if k == 1 else 0)
    u = hand.unit(yaw); hand.cmd(f"grip pos={hand.reads(RIMMED + 1.4):.0f}"); go(x + .4 * u[0], y + .4 * u[1], yaw, top - .6, 15, 1, False); go(x + .4 * u[0], y + .4 * u[1], yaw, over, 30, 0, False)
    if not good:
        raise hand.Stop("the rim is not between the fingers")


def carry(a, top_a, b, top_b, deep):
    """The lid through the air from pose a to pose b. Its middle is 4 cm beside the grip and hangs down on the way, so it goes high (2026-12-31: at 9 cm it took the box along)."""
    with scene.touching("lid", "box"):
        grip(a, top_a, deep); s = hand.send("state"); p = np.array([*s["tip_cm"][:2], deep - 0.]); w = np.radians(s["yaw"]); u = np.array([np.cos(w), np.sin(w)]); f = np.array([u[1], -u[0]])
        rim = shapes.move([(i, j) for i in (-7, 0, 7) for j in (-7, 0, 7)], a) - p[:2]; scene.holds("lid", [(q @ u, q @ f, -deep + .5, .5) for q in rim]); x, y, yaw = hold(a, 0); go(x, y, yaw, OVER, 30, 0)
    r = hand.cmd("grip soft=3 to=-6"); (hand.PICS / "lid_hangs.jpg").write_bytes(hand.frame("head"))
    if r.get("load", 0) < hand.HOLDS:
        raise hand.Stop("the lid slipped out on the way up")
    x0, y0, yaw0 = x, y, yaw; x, y, yaw = above(b); turn = (yaw - yaw0 + 180) % 360 - 180
    for k in (.25, .5, .75):                               # over there as high as it goes at every place on the way
        p = (x0 + k * (x - x0), y0 + k * (y - y0)); w = (yaw0 + k * turn + 180) % 360 - 180; h = next((h for h in (21, 20, 19, 18, 17) if hand.reaches([(*p, h)], w)), None)
        if h:
            go(*p, w, h, 50, 0, False)
    go(x, y, yaw, OVER, 40); (hand.PICS / "lid_put.jpg").write_bytes(hand.frame("wrist"))
    with scene.touching("lid", "box"):
        scene.holds("lid"); go(x, y, yaw, top_b - deep + .2, 15, 2); go(x, y, yaw, top_b - deep + .1 - RISEN, 10, 1); leave(top_b)
    scene.holds(None); scene.gone("lid")


@scene.touching("box")
def drag(a, b):
    """The open box from pose a to pose b: to the right by its right wall, to the left by its left one, for on the other side something may stand against it."""
    wall = 7.3 if b[1] < a[1] else -7.5

    def at(v, room):                                       # the fixed finger left of the wall, `room` cm from it, near the front
        x, y = shapes.move([(wall - room, -5.)], v)[0]; return x, y, (v[2] + 360) % 360 - 180
    x, y, yaw = at(a, .7); hand.cmd("grip pos=14"); go(x, y, yaw, shapes.BOXED + 3, 60); go(x, y, yaw, shapes.BOXED - 1, 25); r = hand.cmd("grip soft=3 to=-6"); print("wall gripped", r["gripper"], r.get("load"), flush=True)
    if r.get("load", 0) < hand.HOLDS:
        hand.cmd("grip pos=14"); go(x, y, yaw, shapes.BOXED + 4, 30, 0, False); raise hand.Stop("the wall is not between the fingers")
    x, y, yaw = at(b, 0); go(x, y, yaw, shapes.BOXED - 1, 15, 2); hand.cmd("grip pos=14"); go(x, y, yaw, shapes.BOXED + 4, 30, 0, False)


@scene.touching("lid", "box")
def nudge(v, way, far, top=shapes.BOXED + .6, hole=(-3.75, 3.75), room=2.9):
    """The lid lies at v and wants `far` cm more along `way` (on its drawing: (0, 1) is toward the cart): closed fingers go into the hexagon and draw it along by the hole's edge. Nearer than the far side of the box."""
    w = np.array(way, float) * (1, -1); a = np.radians(v[2]); n = np.array([w[0] * np.cos(a) - w[1] * np.sin(a), w[0] * np.sin(a) + w[1] * np.cos(a)]); m = shapes.move([np.array(hole) * (1, -1)], v)[0]; yaw = next(y for y in (90, 70, 110, 50, 130, 30, 150) if hand.reaches([(*(m + d * n), h) for d, h in ((0, top + 4), (0, top - .8), (room, top - .8))], y))
    at = lambda d, h, s, k=0: hand.cmd(f"tip x={(m + d * n)[0]:.2f} y={(m + d * n)[1]:.2f} z={table.M['z'] + h:.2f} yaw={yaw} speed={s} trims={k}"); hand.cmd("grip pos=2"); at(0, top + 4, 45); at(0, top - .8, 25, 1)
    for d in np.arange(room - 1, room + far, .3):
        at(d, top - .8, 15)
    r = at(room + far, top - .8, 12, 2); print("drawn", round(float((np.array(r["tip_cm"][:2]) - m) @ n), 2), "of", round(room + far, 2), flush=True); at(0, top - .8, 25); at(0, top + 6, 40)


def off(s):
    """The lid, in its seat or lying crooked on the box, to its place on the left."""
    import square
    w = square.look("box_shut"); b, v = w.pose(w.box, ARM), w.pose(w.lid, ARM); top = shapes.BOXED if w.shut else square.LIES
    v[2] += 90 * round((s["lid"][2] - v[2]) / 90); print("box", b.round(1), "lid", v.round(1), "shut" if w.shut else "not in its seat", flush=True)      # the outline does not tell which of the four ways it lies
    square.use(ARM); hand.leave(HIGH)
    try:
        v = look(v, top)
    except hand.Stop as x:
        print(x, "- goes by the head camera", flush=True)
    a = np.radians(b[2]); to = b + np.array([-BESIDE * np.cos(a) + NEARER * np.sin(a), -BESIDE * np.sin(a) - NEARER * np.cos(a), TURN]); carry(v, top, to, shapes.LID, .9); s.update(box=b.tolist(), lid=to.tolist())


def on(s):
    """The lid onto the box, CROOKED on purpose: its four corners then lie on the rim and none can fall in (the owner's idea), and both hands turn it into its seat. Returns how many moves that took."""
    import square
    w = square.look("box_open"); b = w.pose(w.box, ARM); print("open box", b.round(1), "outline", round(w.alone.fun, 3), flush=True)
    if w.slab is None:
        raise hand.Stop("the lid does not lie on the table")
    to = next((b + (0, 0, LAID + d) for d in CROOKED if reaches(*above(b + (0, 0, LAID + d)))), None)
    if to is None:
        raise hand.Stop("the wrist cannot turn so that the lid lies crooked on the box")
    square.use(ARM); hand.leave(HIGH); v = look(w.pose(square.lies(w), ARM), shapes.LID); carry(v, shapes.LID, to, square.LIES, .8); s.update(box=b.tolist(), lid=to.tolist()); KEEP.write_text(json.dumps(s)); n = square.seat(LAID); w = square.View().find(); b = w.pose(w.box, ARM); s.update(box=b.tolist(), lid=(b + (0, 0, LAID)).tolist())
    if n is None:
        raise hand.Stop("the lid lies on the box but not in its seat")
    return n


def main(what, *to):
    import square
    square.use(ARM); s = json.loads(KEEP.read_text()); t = time.time()
    try:
        if what == "off":
            off(s)
        elif what == "on":
            print("seated after", on(s), "moves")
        elif what == "practice":
            for k in range(int(to[0])):
                row = {"at": time.strftime("%m-%d %H:%M:%S")}; t0 = time.time()
                try:
                    for name, job in (("off", lambda: off(s)), ("place", square.place), ("on", lambda: on(s)), ("place2", square.place)):      # the owner's order
                        t0 = time.time(); square.use(ARM); r = job(); row.update({"moves": r} if name == "on" else {}); KEEP.write_text(json.dumps(s)); row[name + "_s"] = round(time.time() - t0); print("==", name, row[name + "_s"], "s", flush=True)
                except hand.Stop as x:
                    row["stop"] = str(x); raise
                finally:
                    KEEP.write_text(json.dumps(s)); print("TRY", k + 1, row, flush=True)
                    with open(hand.PICS.parent / "lid_practice.jsonl", "a", encoding="utf-8") as f:
                        f.write(json.dumps(row) + "\n")
                if max(hand.send("state")["temp"]) >= 45:
                    raise hand.Stop("a motor is at 45 degrees: rest until it is under 40")
        elif what == "aside":
            b, a = np.array(s["box"]), np.radians(s["box"][2]); hand.leave(HIGH); v = look(np.array(s["lid"]), shapes.LID); to = b + np.array([-BESIDE * np.cos(a) + NEARER * np.sin(a), -BESIDE * np.sin(a) - NEARER * np.cos(a), TURN]); slide(v, to); s.update(lid=to.tolist())
        elif what == "box":
            b = np.array([float(v) for v in to]); a = box(np.array(s["box"])); hand.leave(HIGH); drag(a, b); s.update(box=b.tolist())
        square.clear()                                     # not home: beside the box that is lower than its wall, and the lid came along (2026-12-31)
        KEEP.write_text(json.dumps(s)); print("lid", what, "in", round(time.time() - t), "s")
    except hand.Stop as x:
        print("STOP", x)


if __name__ == "__main__":
    main(*sys.argv[1:])
