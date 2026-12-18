r"""Cube chores on the SO-101 without a trained policy.

    cubes.py out all            take every cube out of the bowl
    cubes.py out red,blue       only these
    cubes.py in  all            put every cube from the table into the bowl
    cubes.py in  yellow
    cubes.py look               print what is where

arm_server.py must be running. Each pick: top camera finds the cubes, the
planner ranks cubes and jaw directions by the free space the two fingers have
next to the neighbours (free-standing cubes first), the wrist camera measures
the chosen cube from 7 cm above, the gripper closes, and its reading tells
whether something is in it. The picture is taken again after every cube.

The decisions live in Planner methods so that a language model can replace them:
see agent.py.
"""
import json
import math
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "kinematics")]
import camgeom as g  # noqa: E402
import vision as v  # noqa: E402
from arm import send  # noqa: E402
import ledger  # noqa: E402
from so101_kinematics import RobotKinematics  # noqa: E402

OUT = HERE.parents[1] / "figures" / "llm"
kin = RobotKinematics()
CAM = g.load()
SIZE, TABLE_Z, BOWL_Z = CAM["size"], CAM["table_z"], CAM["bowl_z"]
BOWL = np.array([25.5, 7.8]); BOWL_R = 11.5                # centre and reach of the rim, cm
RIM_CLEAR = BOWL_R + 3.8                                   # a table cube's centre at least this far from BOWL
HOLD = 1.74                                                # cube centre to fixed finger surface when held
GAP, GRIP_OPEN, HELD_MIN = 5.1, 28, 11                     # cm between fingers when open; gripper units
LAYER = 3.42            # one cube's height on top of another
DROP = {"bowl": 3.0, "table": 2.2}                         # let go this high: the moving finger dips as it opens
DIAGONAL = 20.5         # a cube held by its faces reads 16-18, across the corners 24
SQUEEZE = 3             # held 3 units past contact: 18 % motor load. 5 trips the overload alarm (red light, limit 25 %)
FAST, SLOW = 75, 32
READY = (22, -4, 14, 90)


WRIST = {"ok": "--top-only" not in sys.argv}


class ArmError(RuntimeError):
    pass


def cmd(text, must=True):
    r = send(text)
    if r["result"].startswith("frozen") or r["result"].startswith("error"):
        raise ArmError(r["result"])
    if must and r["result"] != "ok":
        raise ArmError(f"{text}: {r['result']}")
    return r


def unit(yaw):
    return np.array([math.cos(math.radians(yaw)), math.sin(math.radians(yaw))])


def tip_for(cx, cy, yaw, gap=0.0):
    """Tip command that puts the cube centre between the fingers, `gap` cm off the fixed one."""
    return np.array([cx, cy]) + (HOLD + gap) * unit(yaw)


def move(x, y, z, yaw, speed=FAST, trims=1, must=True):
    return cmd(f"tip x={x:.2f} y={y:.2f} z={z:.2f} yaw={yaw:.1f} speed={speed} trims={trims}", must)


def box(centre, yaw, x0, x1, y0, y1):
    u = unit(yaw); n = np.array([-u[1], u[0]])
    return np.array([centre + a * u + b * n for a, b in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])


def wrist_ok(x, y, yaw):
    """The wrist roll this jaw direction needs, against the roll joint's range."""
    roll = (yaw - math.degrees(math.atan2(y, x - 3.9)) - 178 + 180) % 360 - 180
    return -162 < roll < 57


def separation(A, B):
    """Gap between two convex polygons (negative = overlap), by separating axes."""
    best = -1e9
    for P in (A, B):
        for i in range(len(P)):
            e = P[(i + 1) % len(P)] - P[i]; n = np.array([e[1], -e[0]]) / (np.linalg.norm(e) + 1e-9)
            a, b = A @ n, B @ n
            best = max(best, b.min() - a.max(), a.min() - b.max())
    return best


def footprint(c):
    h = SIZE / 2
    return box(np.array([c["x"], c["y"]]), c["th"], -h, h, -h, h)


def look_top(only=None):
    """{colour: {x, y, th, where}} from the top camera. The arm must not cover the cubes."""
    cmd("snap top=1")
    im = cv2.imread(str(OUT / "top.jpg")); reg = np.full(im.shape[:2], 255, np.uint8); reg[:75] = 0; reg[:, :130] = 0
    found = {}; cam = CAM["top"]
    for c in v.COLORS:
        cands = []
        quads = v.top_faces(im, c, reg); blobs = [(v.centroid(h), None) for h in v.hulls(im, c, 200, reg)[:3]]
        for u, q in [(q.mean(0), q) for q, s in quads if s > 0.9] + blobs:
            inside = cv2.pointPolygonTest(BOWL_PX, (float(u[0]), float(u[1])), False) >= 0; z0 = BOWL_Z if inside else TABLE_Z
            if q is not None:
                side = np.linalg.norm(np.diff(np.vstack([P := g.unproject(q, z0 + SIZE, **cam), P[:1]]), axis=0), axis=1)
                if abs(side - SIZE).max() > 0.45:          # not one upper face: a side face is in it
                    continue
                pose, score = g.face_pose(q, cam, SIZE, z0), 1.0
            else:
                if cands:
                    break
                x, y = g.unproject(u, z0 + SIZE / 2, **cam)[0]
                pose, score = v.fit_cube(im, c, (x, y, 20), lambda x, y, th, z=z0: g.project(g.cube_corners(x, y, th, SIZE, z), **cam))
            ok = np.hypot(pose[0] - BOWL[0], pose[1] - BOWL[1]) < 13 if inside else (-22 < pose[1] < -2 and 9 < pose[0] < 42)
            if ok and score > 0.55:
                cands.append((score, dict(x=pose[0], y=pose[1], th=pose[2], where="bowl" if inside else "table", px=np.round(u).tolist(), score=round(float(score), 2))))
        if cands:
            found[c] = max(cands, key=lambda k: k[0])[1]
    return found if only is None else {c: p for c, p in found.items() if p["where"] == only}


BOWL_PX = np.array([[207, 190], [268, 128], [360, 119], [436, 164], [457, 250], [403, 332], [292, 348], [213, 283]], np.float32)


def look_wrist(color, guess, z0, joints, levels=(0,)):
    """Cube pose from the wrist photo. With several levels (layer offsets from z0),
    the one that explains the outline best wins and is returned as "dlevel"."""
    im = cv2.imread(str(OUT / "wrist.jpg")); T = kin.forward_kinematics(np.array(joints[:5])); best = None
    for h, dl in [(h, dl) for h in v.hulls(im, color, 2500)[:2] for dl in levels]:
        w = np.ones(16)
        if h[:, 1].max() > 325 or h[:, 0].min() < 4 or h[:, 0].max() > 635 or h[:, 1].min() < 3:
            continue
        g0 = guess if guess is not None else g.unproject_wrist(v.centroid(h), z0 + SIZE / 2, CAM["wrist"], T)
        (x, y, th), err = g.locate(h, CAM["wrist"], SIZE, z0 + dl * LAYER, g0, T, w)
        if best is None or err < best[1]:
            best = (dict(x=x, y=y, th=th, dlevel=dl), err)
    if best and best[1] < 14 and (guess is None or math.hypot(best[0]["x"] - guess[0], best[0]["y"] - guess[1]) < 3):
        return best
    return None


def grasp_options(c, others):
    """Jaw directions for cube c with the clearance the fingers keep from the other cubes."""
    out = []; ctr = np.array([c["x"], c["y"]]); g0 = (GAP - SIZE) / 2
    for k in range(4):
        yaw = (c["th"] + 90 * k) % 360
        lo = SIZE / 2 + g0 - 0.3; fixed = box(ctr, yaw, lo, lo + 1.3, -1.0, 1.0); moving = box(ctr, yaw, -lo - 1.4, -lo, -1.0, 1.0)
        clear = min([separation(f, footprint(o)) for f in (fixed, moving) for o in others] or [5.0])
        if c.get("where") == "bowl":                       # the wall rises towards the rim
            far = max(np.linalg.norm(np.vstack([fixed, moving]) - BOWL, axis=1)); clear = min(clear, (10.0 - far) * 0.6)
        turn = abs((yaw - 90 + 180) % 360 - 180)
        if wrist_ok(*tip_for(c["x"], c["y"], yaw), yaw) and not any(abs((yaw - b + 180) % 360 - 180) < 20 for b in c.get("bad", [])):
            out.append(dict(yaw=yaw, clear=min(clear, 2.5), turn=turn))
    return sorted(out, key=lambda o: -(o["clear"] - o["turn"] / 300))


class Planner:
    """Geometry only, no model calls."""
    name = "program"

    def choose(self, cubes, wanted):
        ranked = []
        for c in wanted:
            opts = grasp_options(cubes[c], [p for k, p in cubes.items() if k != c and p["where"] == cubes[c]["where"]])
            if opts:
                ranked.append((opts[0]["clear"] - opts[0]["turn"] / 300, c, opts))
        ranked.sort(key=lambda r: -r[0])
        return (ranked[0][1], ranked[0][2][0]["yaw"]) if ranked else (None, None)

    def check(self, color, cube, yaw):
        return True


def let_go(log):
    """Open past the width being held and check that it happened. A cube held
    across its corners reads 24; a fixed opening of 22 never released it."""
    held = send("state")["gripper"]; r = cmd(f"grip pos={min(max(22, held + 5), 40):.1f}")
    log["opened"] = [held, r["gripper"]]
    if r["gripper"] < held + 3:
        raise ArmError(f"gripper did not open: {held} -> {r['gripper']}")


def held_area(color):
    """Size in the wrist picture of the largest blob of that colour in its lower part (where a held cube is)."""
    im = cv2.imread(str(OUT / "wrist.jpg")); hs = [h for h in v.hulls(im, color, 3000) if v.centroid(h)[1] > 200]
    return float(cv2.contourArea(hs[0].astype(np.float32))) if hs else 0.0


def still_held(color, tip, yaw, log):
    """Lift 3 cm more and compare: a held cube keeps its size in the wrist picture, one left behind shrinks."""
    if cmd("snap wrist=1", must=False)["result"] != "ok":
        return True
    a1 = held_area(color); move(tip[0], tip[1], 12.5, yaw, must=False)
    if cmd("snap wrist=1", must=False)["result"] != "ok":
        return True
    a2 = held_area(color); log["held_check"] = [round(a1), round(a2)]
    return a1 == 0 or a2 / a1 >= 0.8                        # not in view at all: no judgement


def pick(color, cubes, yaw, log, again=False):
    """True if the cube is in the gripper, held clear of everything. A miss without a close look
    is tried once more on the spot, with one: the top camera was wrong about this cube."""
    c = cubes[color]; z0 = (BOWL_Z if c["where"] == "bowl" else TABLE_Z) + c.get("level", 0) * LAYER
    others = [p for k, p in cubes.items() if k != color and p["where"] == c["where"] and not c.get("level")]
    if send("state")["tip_cm"][2] < 9:                     # from the rest pose a straight line to the hover goes through the
        ready()                                            # bowl's rim (elbow stalled on it on 2026-12-15): lift first
    cmd(f"grip pos={GRIP_OPEN}")
    # look from a little short of the cube: the fingers cover what is right below them
    back = 1.5
    # A close look only where the top camera is not good enough: towers, the far right of the
    # table (up to 1 cm off there), pale pink, or a doubtful outline. Elsewhere it is 0.2-0.5 cm
    # against 0.9 cm of room on each side of the open fingers (44 of 46 held with it alone).
    close = bool(again or c.get("level") or c["x"] > 29 or color == "pink" or c.get("score", 1) < 0.85)
    t = tip_for(c["x"], c["y"], yaw, 0.3); n = np.array([-unit(yaw)[1], unit(yaw)[0]]); hover = t + back * n * (-1 if n[0] > 0 else 1)
    r = move(*hover, z0 + 8.0, yaw, trims=2 if close else 0, must=False) if close else {"result": "ok"}
    if r["result"] != "ok":
        log["why"] = "hover " + r["result"]; c.setdefault("bad", []).append(yaw); return False
    m = None; log["close_look"] = close
    if WRIST["ok"] and close:
        WRIST["ok"] = cmd("snap wrist=1", must=False)["result"] == "ok"       # gone once: do not wait for it again
        if WRIST["ok"]:
            m = look_wrist(color, (c["x"], c["y"]), z0, list(send("state")["joints"].values()), (-1, 0, 1) if c.get("level") else (0,))
            if m and m[0]["dlevel"]:
                z0 += m[0]["dlevel"] * LAYER; log["level_fixed"] = m[0]["dlevel"]
    if m:
        p, err = m; log["moved"] = round(math.hypot(p["x"] - c["x"], p["y"] - c["y"]), 2); p["where"] = c["where"]
        opts = grasp_options(p, others); near = [o for o in opts if abs((o["yaw"] - yaw + 180) % 360 - 180) < 46]
        yaw = (near or opts)[0]["yaw"]; c = {**c, **p}; log["clear"] = round((near or opts)[0]["clear"], 2)
    elif close:
        log["wrist"] = "not found"
    gap = (GAP - SIZE) / 2; t = tip_for(c["x"], c["y"], yaw, gap - 0.1)
    log["aim"] = [round(float(c["x"]), 2), round(float(c["y"]), 2), round(float(yaw))]
    for z, s in ((z0 + 5.2, FAST), (z0 + 1.0, SLOW)):
        r = move(*t, z, yaw, speed=s, trims=3 if z < 3 else 1, must=False)
        if r["result"] != "ok":
            log["why"] = r["result"]; return False
    r = cmd(f"grip soft={SQUEEZE}")
    if r["gripper"] > DIAGONAL:                            # caught across the corners: turn 45 degrees and close again
        log["diagonal"] = r["gripper"]; move(*t, z0 + 2.4, yaw, speed=SLOW, must=False); cmd("grip pos=31")
        for turn in (45, -45):
            if wrist_ok(*tip_for(c["x"], c["y"], yaw + turn), yaw + turn) and \
                    move(*tip_for(c["x"], c["y"], yaw + turn, gap), z0 + 1.0, yaw + turn, speed=SLOW, trims=3, must=False)["result"] == "ok":
                yaw += turn; break
        r = cmd(f"grip soft={SQUEEZE}")
    tip = r["tip_cm"]; log["load"], log["alarm"] = r["load"], r["alarm"]
    r = move(tip[0], tip[1], 9.5, yaw, must=False)
    log["grip"] = r["gripper"]
    # Only a grip that already reads small (on an edge) is checked: at a full 18.1 the size test once said
    # "not held" for a cube held fine (31670 -> 17190 px) and put it back for nothing (2026-12-17 02:38).
    if HELD_MIN < r["gripper"] < 15.5 and WRIST["ok"] and not still_held(color, tip, yaw, log):
        # The grip reads like holding, but the cube is not riding with the camera: caught by an edge and
        # slipping (13.6 instead of 16.5-18 on 2026-12-17, dropped on the way). Put it back down low.
        move(tip[0], tip[1], z0 + 2.0, yaw, speed=SLOW, must=False); cmd(f"grip pos={GRIP_OPEN}")
        move(tip[0], tip[1], 9.5, yaw, must=False); return False
    if r["gripper"] > HELD_MIN:
        return True
    if not close and not again and WRIST["ok"] and r["result"] == "ok":
        log["missed_first"] = {k: log.pop(k) for k in ("load", "alarm", "grip") if k in log}
        return pick(color, cubes, yaw, log, again=True)
    return False


def workspace():
    """Where on the table and on the bowl's floor a cube can be put down: points (1 cm apart)
    the fingers reach at the drop height and above, and that the top camera sees with the
    arm parked. Depends only on the arm and the cameras, so it is worked out once and kept."""
    f = HERE / "workspace.npz"
    if f.exists():
        d = np.load(f); out = {"table": d["table"], "bowl": d["bowl"]}
        # keep clear of the picture's edge, where the table ends too
        u = lambda P, z0: g.project(np.c_[P, np.full(len(P), z0)], **CAM["top"])
        out["table"] = out["table"][u(out["table"], TABLE_Z)[:, 0] < 595]
        # and clear of the bowl's rim by half a cube and an open finger: cubes put down 2 cm from it were
        # grabbed with a finger on the rim (the owner saw it, 2026-12-17 19:15; blue at (26.3, -5.7) slipped)
        out["table"] = out["table"][np.hypot(out["table"][:, 0] - BOWL[0], out["table"][:, 1] - BOWL[1]) >= RIM_CLEAR]
        return out
    import arm_server as A
    out = {}
    for where, z0, pts in (("table", TABLE_Z, [(x, y) for x in np.arange(14, 40) for y in np.arange(-24, -4)]),
                           ("bowl", BOWL_Z, [(x, y) for x in np.arange(17, 35) for y in np.arange(0, 17)
                                              if math.hypot(x - BOWL[0], y - BOWL[1]) <= 5.6])):     # a cube's corner off the wall
        keep = []
        for x, y in pts:
            u = g.project(g.cube_corners(x, y, 0, SIZE, z0), **CAM["top"])
            if u[:, 0].max() > 630 or u[:, 1].max() > 470 or u[:, 1].min() < 80:
                continue
            if where == "table" and (cv2.pointPolygonTest(PARKED_ARM_PX, tuple(map(float, u.mean(0))), False) >= 0 or
                                     min(cv2.pointPolygonTest(BOWL_PX, tuple(map(float, c)), True) for c in u) > -25):
                continue                                   # behind the parked arm, or against the bowl's rim
            t = tip_for(x, y, 90)
            if A.ik_fast(*t, z0 + DROP[where], 90, (0, 6, 12, 20))[0] is not None and A.ik_fast(*t, 12, 90, (0, 6, 12, 20, 28))[0] is not None:
                keep.append((x, y))
        out[where] = np.array(keep, float)
    np.savez(f, **out)
    return out


PARKED_ARM_PX = np.array([[470, 255], [560, 255], [560, 480], [470, 480]], np.float32)   # what the folded arm covers


def free_spots(where, cubes, held=None, taken=(), keep=None):
    """Spots of the workspace ordered best first: farthest from every other cube (and from
    spots found taken), then nearest the base. One rule for the table and the bowl.
    keep(x, y) -> bool, if given, leaves out the spots it refuses."""
    pts = workspace()[where]
    if keep is not None:
        pts = np.array([q for q in pts if keep(*q)]).reshape(-1, 2)
        if not len(pts):
            return [], np.zeros(0)
    # how far each spot is from where the workspace ends (table edge, bowl wall, reach)
    grid = {(round(x), round(y)) for x, y in pts}
    edge = np.array([min([math.hypot(dx, dy) for dx in range(-6, 7) for dy in range(-6, 7)
                          if (round(x) + dx, round(y) + dy) not in grid] + [6.0]) for x, y in pts])
    others = [np.array([p["x"], p["y"]]) for c, p in cubes.items() if c != held and p.get("where") in ("table", "bowl")] + [np.array(t) for t in taken]
    room = np.min([np.linalg.norm(pts - q, axis=1) for q in others], axis=0) if others else np.full(len(pts), 12.0)
    score = np.minimum(np.minimum(room, 8.0), 2 * edge + 1) - 0.04 * np.hypot(pts[:, 0] - 3.9, pts[:, 1])
    return [tuple(pts[i]) for i in np.argsort(-score)], room


def place(where, cubes, yaw, log, held=None, keep=None, at=None):
    """Put the held cube down on the free spot farthest from the others. If the arm touches
    something early on the way down (it stops short of where it was sent), a cube the list
    missed is there: lift and take the next spot. (A look with the wrist camera first was
    dropped: the held cube hides what is below it, and it misread empty spots as taken.)"""
    z0 = TABLE_Z if where == "table" else BOWL_Z; taken = []
    # at=(x, y): that spot and no other (a board cell). The fingers point along the yaws given in
    # turn, so they can be kept off the neighbours; something felt there is a failure, not a reason to move on.
    yaws = [90] if at is None else [a for a in (at[2] if len(at) > 2 else (90,))]
    for k in range(4 if at is None else len(yaws)):
        order, room = free_spots(where, cubes, held, taken, keep) if at is None else ([tuple(at[:2])], None)
        if not order:
            break
        s = order[0]; yaw = yaws[k] if at is not None else 90; t = tip_for(*s, yaw)
        if (at is not None and not wrist_ok(*t, yaw)) or move(*t, 12, yaw, must=False)["result"] != "ok":
            taken.append(s); continue
        move(*t, z0 + DROP[where] + 1.5, yaw, speed=40, trims=2, must=False)
        want = z0 + DROP[where]; r = move(*t, want, yaw, speed=15, trims=0, must=False)
        if r["result"] == "ok" and r["tip_cm"][2] - want > 0.9:      # resting on something
            log.setdefault("touched", []).append(s); taken.append(s); move(*t, 12, yaw, must=False)
            if at is not None:
                raise ArmError(f"something is already at {tuple(round(q, 1) for q in s)}")
            continue
        let_go(log); move(*t, 11, yaw, must=False); log["spot"] = [round(float(s[0]), 1), round(float(s[1]), 1)]
        return dict(x=float(s[0]), y=float(s[1]), th=yaw % 90, where=where)
    raise ArmError("no free spot found")


def occupied(spot, z0, clear=3.3, held=None):
    """Does the wrist camera, from above the spot, see a cube within `clear` cm of it?
    The cube in the fingers is in the picture too (lower middle): it is not counted.
    Before this it was, every spot looked taken and the arm wandered from one to the next."""
    if cmd("snap wrist=1", must=False)["result"] != "ok":
        return False
    im = cv2.imread(str(OUT / "wrist.jpg")); T = kin.forward_kinematics(np.array(list(send("state")["joints"].values())[:5]))
    for c in v.COLORS:
        if c == held:
            continue
        for h in v.hulls(im, c, 1500)[:3]:
            if h[:, 1].max() > 440 and 150 < v.centroid(h)[0] < 490:   # touching the bottom between the fingers
                continue
            x, y = g.unproject_wrist(v.centroid(h), z0 + SIZE / 2, CAM["wrist"], T)
            if math.hypot(x - spot[0], y - spot[1]) < clear:
                return True
    return False


def ready():
    s = send("state")["joints"]
    if s["shoulder_lift"] < -60:
        cmd("joints shoulder_lift=-40 elbow_flex=60 wrist_flex=80 speed=50")
    move(*READY)


EXPECT_FILE = OUT / "expected.json"


def expected():
    """Colours the last full look found (a cube buried under others, or off the desk, is not expected)."""
    try:
        return set(json.loads(EXPECT_FILE.read_text()))
    except (OSError, ValueError):
        return set(v.COLORS)
ASIDE = (16, 12, 14, 90)                                   # arm over the left side: the table is in view


def wrist_parked(cubes):
    """Colours the top camera missed, from the wrist camera of the parked arm. The parked arm and its
    cable hide the patch beside the base from the top camera, and the wrist camera looks straight at
    it: green and then yellow sat there and were reported "not seen" (2026-12-16). A cube cut by the
    frame edge gets a rough place (its visible part, half a cube up); the grasp looks closer anyway."""
    missing = [c for c in v.COLORS if c not in cubes]
    if not missing:
        return cubes
    cmd("snap wrist=1"); joints = list(send("state")["joints"].values())
    im = cv2.imread(str(OUT / "wrist.jpg")); T = kin.forward_kinematics(np.array(joints[:5]))
    def taken(x, y, r=3.0):                                # an already found cube of another colour stands there: with
        return any(math.hypot(x - p["x"], y - p["y"]) < r for p in cubes.values())   # purple under yellow, the wrist read the
    for c in missing:                                      # blue by the base as purple (their hues overlap), 2026-12-17
        m = look_wrist(c, None, TABLE_Z, joints)
        if m and not taken(m[0]["x"], m[0]["y"]):
            cubes[c] = dict(m[0], where="table", score=0.5, seen_by="wrist")
            continue
        hs = v.hulls(im, c, 2500)
        if hs:
            x, y = g.unproject_wrist(v.centroid(hs[0]), TABLE_Z + SIZE / 2, CAM["wrist"], T)[:2]
            if not taken(x, y, 4.0):                       # rough: the false purple was 3.1 cm from the blue
                cubes[c] = dict(x=float(x), y=float(y), th=0.0, where="table", score=0.3, seen_by="wrist, rough")
    return cubes


def scan(full=False):
    """Every cube. From the rest pose the arm hides only a corner of the table, so one
    photo taken there usually finds them all and nothing moves. Only when a colour is
    missing does the arm swing out of the way twice (bowl uncovered, then table)."""
    if not full:
        s = send("state")
        if s["tip_cm"][2] < 1.5 and abs(s["joints"]["shoulder_pan"] - 20) < 4:      # parked
            cubes = look_top(); img = cv2.imread(str(OUT / "top.jpg")); wrist_parked(cubes)
            # A rough wrist sighting (cut by the frame edge) is a hint, not a place to grab: once it was 8 cm off.
            # Only when every cube is properly placed is the quick look enough; else the arm swings aside.
            if {c for c, p in cubes.items() if p.get("score", 1) > 0.3} >= expected():
                return cubes, img
            # a cube in the patch the folded arm hides: swing it 15 degrees towards the bowl, still folded
            cmd("joints shoulder_lift=-60 elbow_flex=75 wrist_flex=80 speed=45"); cmd("joints shoulder_pan=5 speed=35")
            for k, p in look_top("table").items():
                if k not in cubes or cubes[k].get("score", 1) <= 0.3:
                    cubes[k] = p
            cmd("joints shoulder_pan=20 speed=35"); cmd("home")
            if set(cubes) >= expected():
                return cubes, img
    ready(); cubes = look_top("bowl"); img = cv2.imread(str(OUT / "top.jpg"))
    move(*ASIDE, must=False); cubes.update({c: p for c, p in look_top("table").items() if c not in cubes or p["score"] > cubes[c]["score"]})
    both = cv2.imread(str(OUT / "top.jpg")); both[:, :470] = img[:, :470]
    cmd("home"); wrist_parked(cubes)                       # else a cube beside the base drops off the expected list
    EXPECT_FILE.write_text(json.dumps(sorted(cubes)))      # what a full look finds is what to expect next time
    return cubes, both


def run(direction, colors, brain=None, limit=None):
    """Moves cubes one at a time; returns one record per attempt."""
    brain = brain or Planner(); src, dst = ("bowl", "table") if direction == "out" else ("table", "bowl")
    log, t0 = [], time.time()
    if HELD_MIN < send("state")["gripper"] < 24:           # something left in the fingers from before
        ready(); place("table", look_top("table"), 90, {})
    cubes, before = scan(); missing = [c for c in v.COLORS if c not in cubes]
    if missing:
        print("not visible anywhere:", missing, flush=True)
    print("seen:", {c: (p["where"], round(p["x"], 1), round(p["y"], 1)) for c, p in cubes.items()}, flush=True)
    fails = {}; t0 = time.time()
    while True:
        want = [c for c, p in cubes.items() if p["where"] == src and (colors == "all" or c in colors) and fails.get(c, 0) < 3]
        if limit and len(log) >= limit:
            break
        if not want:
            break
        t = time.time(); e = dict(brain=brain.name); color, yaw = brain.choose(cubes, want)
        if color is None:
            break
        e["color"], e["think"] = color, round(time.time() - t, 1)
        ok = pick(color, cubes, yaw, e)
        if ok:
            cubes[color] = place(dst, cubes, yaw, e, held=color)
        else:
            fails[color] = fails.get(color, 0) + 1
        if src == "table" or not ok:
            move(*READY) if src == "bowl" else move(*ASIDE, must=False)
        bad = [] if ok else cubes[color].get("bad", [])
        if src == "bowl":
            cmd("home")                                    # from the rest pose one photo shows both sides
        seen = look_top(src)
        e["ok"] = bool(ok and color not in seen)
        for c in [c for c, p in cubes.items() if p["where"] == src]:
            del cubes[c]
        if color in seen and bad:
            seen[color]["bad"] = bad
        cubes.update({c: p for c, p in seen.items() if not (c == color and e["ok"])})
        e["sec"] = round(time.time() - t, 1); log.append(e); print(json.dumps(e), flush=True)
    total = time.time() - t0; cubes, after = scan()
    for e in log:                                          # leaving the source is not enough: is it where it should be?
        at = cubes.get(e["color"], {}).get("where", "not visible")
        if e["ok"] and at != dst:
            e["ok"], e["why"] = False, f"ended up: {at}"; print(f"{e['color']}: {e['why']}", flush=True)
    stamp = time.strftime("%m%d_%H%M%S"); (OUT / "runs").mkdir(exist_ok=True)
    cv2.imwrite(str(OUT / "runs" / f"{stamp}_{brain.name}_{direction}.jpg"), np.hstack([before, after])); left = [c for c, p in cubes.items() if p["where"] == src and (colors == "all" or c in colors)]
    print(f"{sum(e['ok'] for e in log)} moved in {total:.0f} s, {len(log)} attempts, still in {src}: {left or 'none'}", flush=True)
    for e in log:
        ledger.record("grasp", skill=f"cubes {direction}", color=e.get("color"), ok=bool(e.get("ok")), why=e.get("why"),
                      sec=e.get("sec"), dest=dst, detail={k: x for k, x in e.items() if k not in ("color", "ok", "why", "sec")})
    with open(OUT / "runs.jsonl", "a") as f:
        f.write(json.dumps(dict(when=time.strftime("%F %T"), cmd=f"{direction} {colors}", stamp=stamp, wrist=WRIST["ok"], brain=brain.name, total=round(total, 1), left=left, log=log)) + "\n")
    return log, left


def stir(times=3, seed=None):
    """Push the cubes in the bowl into a random heap with the closed gripper."""
    rng = np.random.default_rng(seed); cmd("grip pos=1")
    for _ in range(times):
        ready(); cs = [np.array([p["x"], p["y"]]) for p in look_top("bowl").values()]
        if len(cs) < 2:
            return
        ring = [BOWL + r * unit(a) for a in range(0, 360, 15) for r in (6.5, 7.5)]
        ring = [p for p in ring if min(np.linalg.norm(p - c) for c in cs) > 3.4]
        if not ring:
            return
        a = ring[rng.integers(len(ring))]; far = max(cs, key=lambda c: np.linalg.norm(c - a) * rng.uniform(.5, 1)); b = BOWL + 0.45 * (far - BOWL) + rng.uniform(-1.5, 1.5, 2)
        if move(*a, 8, 90, must=False)["result"] != "ok" or move(*a, BOWL_Z + 1.4, 90, speed=40, must=False)["result"] != "ok":
            continue
        move(*b, BOWL_Z + 1.4, 90, speed=30, trims=0, must=False); p = send("state")["tip_cm"]; move(p[0], p[1], 9, 90, must=False)


if __name__ == "__main__":
    sys.argv = [a for a in sys.argv if a != "--top-only"]
    LOCK = HERE / "tool.lock"                              # the same lock as tool.py: one job on the arm at a time
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 600:
        sys.exit("another command is running")
    LOCK.write_text(str(os.getpid())); import atexit; atexit.register(lambda: LOCK.unlink(missing_ok=True))
    import preflight
    pf = preflight.check()
    if not pf["ok"]:
        sys.exit("hardware problem, not starting: " + "; ".join(pf["problems"]))
    own = "SO101_RUN" not in os.environ; t_start = time.time()
    if own:
        ledger.record("task_start", source="program", task=" ".join(sys.argv[1:]), preflight=pf)
        atexit.register(lambda: ledger.record("task_end", seconds=round(time.time() - t_start, 1)))
    if sys.argv[1] == "look":
        for c, p in scan()[0].items():
            print(f"{c:7s} {p['where']:5s} x {p['x']:.1f} y {p['y']:.1f} angle {p['th']:.0f} px {p['px']} score {p['score']}")
        send("home")
    elif sys.argv[1] == "bench":                           # bench ROUNDS: heap -> all out -> all in -> heap ...
        for k in range(int(sys.argv[2])):
            while max(send("state")["temp"] or [0]) > 52:
                send("home"); time.sleep(30)
            print(f"== round {k + 1}, motors {send('state')['temp']}", flush=True)
            for what in ("out", "in"):
                run(what, "all")
            stir()
        send("home")
    elif sys.argv[1] == "stir":
        stir(); send("home")
    else:
        try:
            run(sys.argv[1], sys.argv[2] if sys.argv[2] == "all" else sys.argv[2].split(","),
                limit=int(sys.argv[3]) if len(sys.argv) > 3 else None)
        finally:
            if not send("state")["frozen"]:
                send("home")
