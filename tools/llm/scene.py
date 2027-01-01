"""What stands on the table: one list for all skills, given to the arms, which refuse a way that runs into any of it (way.py).

    scene.tell(view)                    after every look: box, lid and everything else the depth camera sees
    with scene.touching("box"): ...     the fingers are going to touch this, on purpose
    scene.clear_way("box", poses)       a thing that is PUSHED cannot be lifted over the others: would it run into one?
"""
import json
from contextlib import contextmanager

import cv2
import numpy as np

import arm
import hand
import head
import eyes
import way

VIEW, THINGS = None, {}                                                # name -> [(corners in the head's table numbers, from height, to height)]


def grown(P, by):
    c = P.mean(0); d = P - c; return c + d * (1 + by / np.linalg.norm(d, axis=1, keepdims=True))


def hands(view):
    """Where the arms themselves are: [x, y, radius] of the balls of way.py, in the head's table numbers."""
    from so101_kinematics import RobotKinematics
    kin, out = RobotKinematics(), []; s = json.loads(arm.ask("state"))["arms"]
    for who, a in s.items():
        C, R, _ = way.balls(kin, list(a["joints"].values())); c = view.map[who]; t = np.radians(c["turn"]); out.append(np.c_[(C[:, :2] - c["at"]) @ np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]]), R])
    return np.vstack(out)


def others(view, known):
    """Everything else over 1.5 cm high, from the depth camera, as upright blocks; not the arms themselves. Black things it may miss: those are found by their outline (square.py)."""
    h, q = head.table(view.z)[:2]; near = np.isfinite(h) & (h > 1.5) & (h < 25) & (np.abs(q[..., 0]) < 40) & (q[..., 1] > 5) & (q[..., 1] < 50); G = .5; c = ((q[near] + [40, 0]) / G).astype(int); tall = np.zeros((100, 160), np.float32); np.maximum.at(tall, (c[:, 1], c[:, 0]), h[near]); many = np.zeros_like(tall); np.add.at(many, (c[:, 1], c[:, 0]), 1)
    m = cv2.morphologyEx((many > 3).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)); out = {}
    for parts in known.values():
        H = cv2.convexHull(np.vstack([p[0] for p in parts]).astype(np.float32))[:, 0]; cv2.fillConvexPoly(m, cv2.convexHull(((grown(H, 4.) + [40, 0]) / G).round().astype(np.int32)), 0)      # the depth camera sees false points round the edges of black things
    for x, y, r in hands(view):
        cv2.circle(m, (round((x + 40) / G), round(y / G)), round((r + 4) / G), 0, -1)
    n, lab, st, mid = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)))
    for i in range(1, n):
        on = lab == i; P = (np.argwhere(on)[:, ::-1] + .5) * G - [40, 0]
        if st[i][4] >= 8 and min(np.hypot(*(view.arm(P.mean(0), a) - np.array([3.9, 0]))) for a in eyes.ROBOT) < 50:
            out[f"thing {len(out) + 1}"] = [(cv2.convexHull(P.astype(np.float32))[:, 0].astype(float), 0., float(np.percentile(tall[on], 90)))]
    return out


def tell(view, **known):
    """known: name=[(corners, from, to)]. Sends the whole list to the arms in their own numbers."""
    global VIEW
    VIEW = view; THINGS.clear(); THINGS.update({k: [(np.array(P, float), a, b) for P, a, b in v] for k, v in known.items()}); THINGS.update(others(view, THINGS))
    post(); print("on the table:", ", ".join(f"{k} {np.vstack([p[0] for p in v]).mean(0).round(0).tolist()} {max(p[2] for p in v):.0f} high" for k, v in THINGS.items()), flush=True)


def gone(name):
    """It is not there any more; where it is now the next look tells."""
    THINGS.pop(name, None); post()


def post():
    view = VIEW; arm.ask("scene", {"things": {who: [{"name": k, "poly": [list(map(float, view.arm(p, who))) for p in P], "z": [a, b]} for k, v in THINGS.items() for P, a, b in v] for who in eyes.ROBOT}})


def holds(name=None, points=()):
    """The hand now holds the thing of this name; points: [u, f, p, radius] of it in the hand. Nothing: it was put down, a new look tells where."""
    arm.ask("scene", {"arm": arm.ARM, "holds": name, "points": [list(map(float, p)) for p in points]})


@contextmanager
def touching(*names):
    old, arm.TOUCH = arm.TOUCH, [*(arm.TOUCH or []), *names]
    try:
        yield
    finally:
        arm.TOUCH = old


def clear_way(name, outlines, room=.5):
    """Raises Stop if an outline that is pushed along (corners at every step) comes nearer than `room` to another thing. What it stands at already does not count, unless it comes nearer still."""
    first = {}
    for P in outlines:
        for k, parts in THINGS.items():
            for Q, _, _ in parts if k != name else ():
                both = cv2.intersectConvexConvex(cv2.convexHull(grown(np.array(P), room * 1.4).astype(np.float32)), cv2.convexHull(Q.astype(np.float32)))[0]
                if both > first.setdefault(k, both) + .5:
                    raise hand.Stop(f"on its way the {name} would run into the {k}")
