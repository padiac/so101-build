"""The lid of the shape box: off to the left of the box, and on again (P24). Always the same way, nothing to be measured by hand.

    python tools/llm/lid.py off | on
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

import arm_server
import calib_eyes as C
import eyes
import hand
import head
import shapes
import table

ARM, KEEP = "left", hand.PICS.parent / "lid.json"          # where box and lid were last
BAR, WAY = np.array([-3.14, -.92]), 255.                   # on the lid's drawing: where the fixed finger presses, on the round hole's edge straight over its middle (1 cm beside it the lid turned
                                                           # 11 degrees in the hand, along the round, 2026-12-31), and the way from the hexagon to there
RIMMED = .75                                               # cm of lid between its left edge and the round hole
WIDE, ROOM = 1.35, .55                                     # cm between the two, and how far from it the fixed finger goes down
HELD, SHIFT, RISEN = 10.6, (.62, -.21), .8                 # how the lid sits in the hand once it hangs there: turned by so many degrees round the fixed finger, moved (cm, arm directions at yaw 21.6) and
                                                           # higher than it was gripped. From the wrist picture before letting go; 11 degrees also in the landing before (2026-12-31)
HIGH = 9.                                                  # cm the hand rises before it goes anywhere: at home it is beside the box and lower than its wall, and took the box along (2026-12-31)
OVER = 15.                                                 # cm over the table while the lid hangs in the hand
BESIDE, TURN = 18.9, 56                                    # cm the lid lies to the left of the box, and degrees turned: else the wrist would have to turn farther than its camera cable allows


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
    v, e = fit(C.edges(im, far < 1), lambda P: C.wrist(c, T, P), v, table.M["z"] + up, shapes.LID, lambda q: (C.read(far, q) > 6) & (np.hypot(*(q - (320, 240)).T) < 330))
    for q in C.wrist(c, T, C.laid(np.vstack(C.HOLES + [C.RIM]), v, lambda q: np.full(len(q), table.M["z"] + up))):
        cv2.circle(im, tuple(int(k) for k in q.round()), 1, (0, 255, 0), -1)
    cv2.imwrite(str(hand.PICS / "lid_seen.jpg"), im); print("lid at", v.round(2), "px off", round(e, 2), flush=True)
    if e > 3:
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


def go(x, y, yaw, up, speed, trims=1, must=True):
    return hand.cmd(f"tip x={x:.2f} y={y:.2f} z={table.M['z'] + up:.2f} yaw={yaw:.1f} speed={speed} trims={trims}", must)


def grip(a, top, deep):
    """The bar of the lid between the fingers; top: height of its upper side over the table, deep: how far under it the fingertip goes."""
    wide = hand.reads(WIDE + 2 * ROOM); x, y, yaw = hold(a, ROOM); hand.cmd(f"grip pos={wide:.0f}"); go(x, y, yaw, top + 3, 50); go(x, y, yaw, top - deep, 25, 2); r = hand.cmd("grip soft=3 to=-6"); print("gripped", r["gripper"], "load", r.get("load"), flush=True)
    if abs(hand.opens(r["gripper"]) - WIDE) > .5 or r.get("load", 0) < hand.HOLDS:
        leave(top); raise hand.Stop(f"not the lid between the fingers: {hand.opens(r['gripper']):.1f} cm wide instead of {WIDE:.1f}, load {r.get('load')}")


def leave(top):
    """Open, a little away from the bar, and only then up: straight up the finger still clung to it and took the lid 1 cm along."""
    s = hand.send("state"); x, y, z = s["tip_cm"]; u = hand.unit(s["yaw"]); hand.cmd(f"grip pos={hand.reads(WIDE + 2 * ROOM):.0f}"); x, y = x + .4 * u[0], y + .4 * u[1]; go(x, y, s["yaw"], z - table.M["z"], 15, 2, False); go(x, y, s["yaw"], top + 5, 30, 0, False)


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
    grip(a, top_a, deep); x, y, yaw = hold(a, 0); go(x, y, yaw, OVER, 30, 0); r = hand.cmd("grip soft=3 to=-6"); (hand.PICS / "lid_hangs.jpg").write_bytes(hand.frame("head"))
    if r.get("load", 0) < hand.HOLDS:
        raise hand.Stop("the lid slipped out on the way up")
    x, y, yaw = above(b); go(x, y, yaw, OVER, 40); go(x, y, yaw, top_b - deep + .2, 15, 2); go(x, y, yaw, top_b - deep + .1 - RISEN, 10, 1); (hand.PICS / "lid_put.jpg").write_bytes(hand.frame("wrist")); leave(top_b)


def drag(a, b):
    """The open box from pose a to pose b: to the right by its right wall, to the left by its left one, for on the other side something may stand against it."""
    wall = 7.3 if b[1] < a[1] else -7.5

    def at(v, room):                                       # the fixed finger left of the wall, `room` cm from it, near the front
        x, y = shapes.move([(wall - room, -5.)], v)[0]; return x, y, (v[2] + 360) % 360 - 180
    x, y, yaw = at(a, .7); hand.cmd("grip pos=14"); go(x, y, yaw, shapes.BOXED + 3, 60); go(x, y, yaw, shapes.BOXED - 1, 25); r = hand.cmd("grip soft=3 to=-6"); print("wall gripped", r["gripper"], r.get("load"), flush=True)
    if r.get("load", 0) < hand.HOLDS:
        hand.cmd("grip pos=14"); go(x, y, yaw, shapes.BOXED + 4, 30, 0, False); raise hand.Stop("the wall is not between the fingers")
    x, y, yaw = at(b, 0); go(x, y, yaw, shapes.BOXED - 1, 15, 2); hand.cmd("grip pos=14"); go(x, y, yaw, shapes.BOXED + 4, 30, 0, False)


def nudge(v, way, far, top=shapes.BOXED + .6, hole=(-3.75, 3.75), room=2.9):
    """The lid lies at v and wants `far` cm more along `way` (on its drawing: (0, 1) is toward the cart): closed fingers go into the hexagon and draw it along by the hole's edge. Nearer than the far side of the box."""
    w = np.array(way, float) * (1, -1); a = np.radians(v[2]); n = np.array([w[0] * np.cos(a) - w[1] * np.sin(a), w[0] * np.sin(a) + w[1] * np.cos(a)]); m = shapes.move([np.array(hole) * (1, -1)], v)[0]; yaw = next(y for y in (90, 70, 110, 50, 130, 30, 150) if all(arm_server.ik_fast(*(m + d * n), table.M["z"] + h, y, (0, 6, 12))[0] is not None and -143 < arm_server.ik_fast(*(m + d * n), table.M["z"] + h, y, (0, 6, 12))[0][4] < 8 for d, h in ((0, top + 4), (0, top - .8), (room, top - .8))))
    at = lambda d, h, s, k=0: hand.cmd(f"tip x={(m + d * n)[0]:.2f} y={(m + d * n)[1]:.2f} z={table.M['z'] + h:.2f} yaw={yaw} speed={s} trims={k}"); hand.cmd("grip pos=2"); at(0, top + 4, 45); at(0, top - .8, 25, 1)
    for d in np.arange(room - 1, room + far, .3):
        at(d, top - .8, 15)
    r = at(room + far, top - .8, 12, 2); print("drawn", round(float((np.array(r["tip_cm"][:2]) - m) @ n), 2), "of", round(room + far, 2), flush=True); at(0, top - .8, 25); at(0, top + 6, 40)


def main(what, *to):
    hand.arm.ARM = ARM; table.use(eyes.ROBOT[ARM]); s = json.loads(KEEP.read_text()); t = time.time()
    try:
        if what == "off":
            hand.leave(HIGH); b = look(np.array(s["box"]), shapes.BOXED); a = np.radians(b[2]); to = b + BESIDE * np.array([-np.cos(a), -np.sin(a), 0]) + (0, 0, TURN); carry(b, shapes.BOXED, to, shapes.LID, .9); s.update(box=b.tolist(), lid=to.tolist())
        elif what == "on":
            b = box(np.array(s["box"])); hand.leave(HIGH); v = look(np.array(s["lid"]), shapes.LID); carry(v, shapes.LID, b, shapes.BOXED, .8); s.update(box=b.tolist(), lid=b.tolist())
        elif what == "aside":
            b, a = np.array(s["box"]), np.radians(s["box"][2]); hand.leave(HIGH); v = look(np.array(s["lid"]), shapes.LID); to = b + BESIDE * np.array([-np.cos(a), -np.sin(a), 0]) + (0, 0, TURN); slide(v, to); s.update(lid=to.tolist())
        elif what == "box":
            b = np.array([float(v) for v in to]); a = box(np.array(s["box"])); hand.leave(HIGH); drag(a, b); s.update(box=b.tolist())
        hand.cmd("grip pos=2"); hand.home()
        if what == "box":                                  # where it really is now, not where it was to go
            s.update(box=box(b).tolist())
        KEEP.write_text(json.dumps(s)); print("lid", what, "in", round(time.time() - t), "s")
    except hand.Stop as x:
        print("STOP", x)


if __name__ == "__main__":
    main(*sys.argv[1:])
