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

A cube hemmed in by others is freed with one planned push first (nudge).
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
SIZE, TABLE_Z, BOWL_Z = CAM["size"], CAM["table_z"], CAM["bowl_z"]   # SIZE: the edge as the cameras fit it, 4 % small
LAYER = CAM["cube"]                                        # the cube's real edge, cm: one layer of a tower
BOWL = np.array([26.0, 8.8]); BOWL_R = 11.5                # centre and reach of the rim, cm
RIM_CLEAR = BOWL_R + 2.1 + LAYER / 2                                   # a table cube's centre at least this far from BOWL
HOLD = LAYER / 2 + 0.03                                                # cube centre to fixed finger surface when held
GAP, GRIP_OPEN, HELD_MIN = 5.6, 31, 11                     # cm between fingers when open; gripper units
ROOM = LAYER + 0.4                                         # least distance between the centres of two cubes put down
DROP = 1.4                                                 # finger tips this high when letting go: the cube hangs 0.4 cm up.
                                                           # It was 3.0 / 2.2: the cube fell 1-2 cm, bounced, turned
                                                           # and lay ~2 cm nearer the base (2026-12-22). Grabbing goes
                                                           # to 1.0 with the fingers open, so they have the space
FEEL = 3.0                                                 # stop here first: held up already = a cube is lying there
# Room beside a cube for a finger, cm. Of 404 grasps on record: from -0.5 to 0.3 60 of 61 worked, below -0.5 11 of 16.
NEED = -0.5                                                # less than this: nudge first (about 15 s)
FREE = 0.3                                                 # what a nudge must make, also if it falls SHORT
SHORT = 0.6                                                # cm a push may fall short of its plan (push_cal.py, 2026-12-22)
DIAGONAL = 24             # held by its faces a 3.9 cm cube reads about 20, across the corners about 28 (3.42 cm: 17, 24)
HOLDS = 10              # % motor load that means something is held. 929 grasps on record: below it 49 of 49 empty, above 870 of 880 fine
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


def settle(x, y, z, yaw):
    """A small slow move that keeps the sag correction of the last one (without it the tip drops back ~0.4 cm)."""
    return cmd(f"tip x={x:.2f} y={y:.2f} z={z:.2f} yaw={yaw:.1f} speed=15 trims=0 keep=1", must=False)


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
            ok = np.hypot(pose[0] - BOWL[0], pose[1] - BOWL[1]) < 13 if inside else (-23.5 < pose[1] < -2 and 9 < pose[0] < 42 and not (pose[0] < 17 and pose[1] > -9))
            if ok and score > 0.55:
                cands.append((score, dict(x=pose[0], y=pose[1], th=pose[2], where="bowl" if inside else "table", px=np.round(u).tolist(), score=round(float(score), 2))))
        if cands:
            found[c] = max(cands, key=lambda k: k[0])[1]
    return found if only is None else {c: p for c, p in found.items() if p["where"] == only}


BOWL_PX = np.array([[207, 190], [268, 128], [360, 119], [436, 164], [457, 250], [403, 332], [292, 348], [213, 283]], np.float32)


WARM = ("red", "brown", "peach")


def look_wrist(color, guess, z0, joints, levels=(0,)):
    """Cube pose from the wrist photo. With several levels (layer offsets from z0),
    the one that explains the outline best wins and is returned as "dlevel"."""
    im = cv2.imread(str(OUT / "wrist.jpg")); T = kin.forward_kinematics(np.array(joints[:5])); best = None
    # Red, brown and peach look alike here (another exposure than above: a red cube in full view was twice "not found",
    # 2026-12-22 19:27). The top camera has said which is where; within 3 cm of that place there is only one cube.
    names = WARM if guess is not None and color in WARM else (color,)
    for h, dl in [(h, dl) for c in names for h in v.hulls(im, c, 2500)[:2] for dl in levels]:
        w = np.ones(16)
        if h[:, 1].max() > 472 or h[:, 0].min() < 4 or h[:, 0].max() > 635 or (h[:, 1].min() < 1 and cv2.contourArea(h.astype(np.float32)) < 12000):
            continue
        g0 = guess if guess is not None else g.unproject_wrist(v.centroid(h), z0 + SIZE / 2, CAM["wrist"], T)
        (x, y, th), err = g.locate(h, CAM["wrist"], SIZE, z0 + dl * LAYER, g0, T, w)
        if len(names) > 1 and math.hypot(x - guess[0], y - guess[1]) > 3.0:
            continue
        if best is None or err < best[1]:
            best = (dict(x=x, y=y, th=th, dlevel=dl), err)
    if best and best[1] < 22 and (guess is None or math.hypot(best[0]["x"] - guess[0], best[0]["y"] - guess[1]) < (5.0 if len(levels) > 1 else 3.0)):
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


def beside(color, cubes):
    """The other cubes on the same side (bowl or table) as this one, by name."""
    return {k: p for k, p in cubes.items() if k != color and not k.startswith("_") and p.get("where") == cubes[color]["where"]}


def clearance(color, cubes):
    """What the fingers have to spare beside this cube with the better of its two pairs of sides, cm. -9: no way in."""
    o = grasp_options(cubes[color], list(beside(color, cubes).values()))
    return o[0]["clear"] if o else -9.0


def plan_nudge(color, cubes, need=FREE):
    """The shortest single push that frees two opposite sides of this cube, or None. Tried on paper first: the cube
    itself or one near it, square on one of its four faces, 1.5 to 5 cm. The closed fingers must have room to come
    down beside it, and neither they nor the pushed cube may run into another. (The owner, 2026-12-22: a cube asked
    for by colour may be hemmed in; nudge it gently so that both sides come free.)"""
    import arm_server as A
    c = cubes[color]; near = beside(color, cubes); h = SIZE / 2; z0 = BOWL_Z if c["where"] == "bowl" else TABLE_Z; best = None
    names = [color] + [k for k, p in near.items() if math.hypot(p["x"] - c["x"], p["y"] - c["y"]) < 8 and not p.get("level")]
    for k in names:
        p = cubes[k]; at = np.array([p["x"], p["y"]]); rest = [footprint(q) for j, q in cubes.items() if j != k and q.get("where") == c["where"] and not j.startswith("_")]
        for a in (p["th"] + 90 * i for i in range(4)):
            u = unit(a)
            # Half width and front of the closed fingers, measured by push_cal.py (12 pushes, 2026-12-22). Broad side
            # on pushes straight (1.2 +- 0.4); the narrow side fits a tighter gap but is less sure (2.0 +- 0.6).
            for wide, deep, d in ((w, q, d) for d in np.arange(1.5, 5.1, 0.5) for w, q in ((1.9, 1.2), (1.2, 2.0))):
                s = at - u * (h + deep + 0.8)              # 0.8 cm off the face to begin with
                e = at + d * u; cost = d + (0.7 if k != color else 0) + (1.0 if wide < 1.5 else 0)
                if best and cost >= best["cost"]:
                    continue
                if c["where"] == "bowl":
                    ok = np.hypot(*(e - BOWL)) < 5.6
                else:
                    ok = 18 < e[0] < 33 and -21.5 < e[1] < -4 and np.hypot(*(e - BOWL)) > RIM_CLEAR
                ahead = box(at, a, h, h + d, 0.3 - h, h - 0.3); hand = box(s, a, -deep, deep + 0.8 + d, -wide, wide)
                if not ok or any(separation(ahead, r) < -0.25 or separation(hand, r) < 0.15 for r in rest):
                    continue
                free = min(clearance(color, {**cubes, k: {**p, "x": float(q[0]), "y": float(q[1])}}) for q in (e, e - SHORT * u))
                if free < need:
                    continue
                for yaw in ((a + 90) % 360, (a - 90) % 360) if wide > 1.5 else (a % 360, (a + 180) % 360):
                    f = s + (0.8 + d) * u
                    if wrist_ok(*s, yaw) and wrist_ok(*f, yaw) and all(A.ik_fast(*q, z, yaw, (0, 6, 12, 20))[0] is not None
                                                                      for q in (s, f) for z in (z0 + 1.5, z0 + 6)):
                        best = dict(cost=float(cost), push=k, cm=float(d), dir=float(a % 360), yaw=float(yaw), start=s, end=f, free=round(float(free), 2)); break
    return best


def nudge(color, cubes, log):
    """Push once, gently, so that the fingers fit beside this cube. True if something was pushed."""
    n = plan_nudge(color, cubes)
    if n is None:
        log["nudge"] = "no push frees it"; return False
    log["nudge"] = {"push": n["push"], "cm": n["cm"], "dir": round(n["dir"]), "clear_before": round(clearance(color, cubes), 2), "clear_planned": n["free"]}
    z0 = BOWL_Z if cubes[color]["where"] == "bowl" else TABLE_Z
    if send("state")["tip_cm"][2] < 9:
        ready()
    cmd("grip pos=1")
    (x, y), up = n["start"], max(z0 + 7, 9)
    if move(x, y, up, n["yaw"], trims=0, must=False)["result"] != "ok" or move(x, y, z0 + 1.5, n["yaw"], speed=45, trims=2, must=False)["result"] != "ok" \
            or settle(*n["end"], z0 + 1.5, n["yaw"])["result"] != "ok":
        log["nudge"]["stopped"] = True
    p = send("state")["tip_cm"]; move(p[0], p[1], up, n["yaw"], must=False)
    return "stopped" not in log["nudge"]


def let_go(log):
    """Open past the width being held and check that it happened. A cube held
    across its corners reads about 28; open wide enough to clear corners."""
    held = send("state")["gripper"]; r = cmd(f"grip pos={min(max(GRIP_OPEN, held + 9), 40):.1f}")
    log["opened"] = [held, r["gripper"]]
    if r["gripper"] < held + 3:
        raise ArmError(f"gripper did not open: {held} -> {r['gripper']}")


CAME_BACK = []                                             # cubes that came home in the fingers during this command


def safe_home():
    """Park at home, never leaving a cube held and never dropping one from mid-air (P19)."""
    st = send("state")
    if HELD_MIN < st.get("gripper", 0) < 25.5:
        if st.get("tip_cm", [0, 0, 0])[2] > 4.0:
            try:
                place("table", look_top("table"), 90, {})
            except Exception:
                # Fallback: lower gently over a safe table spot before releasing
                move(22.0, -10.0, 2.0, 90, speed=30, must=False)
                cmd("grip pos=37", must=False)
        else:
            cmd("grip pos=37", must=False)
        if HELD_MIN < send("state").get("gripper", 0) < 25.5:
            ready(); place("table", look_top("table"), 90, {})
    r = cmd("home")
    # Home closes the gripper, so this costs nothing: empty it reads about 1. A cube wedged across the open fingers
    # when it was put down comes along unseen (2026-12-22: reported as "in the bowl", it was in the hand).
    if r["gripper"] > HELD_MIN and not CAME_BACK:
        CAME_BACK.append(r["gripper"]); ready(); place("table", look_top("table"), 90, {}); ready(); cmd("home")


def held_area(color):
    """Size in the wrist picture of the largest blob of that colour in its lower part (where a held cube is)."""
    im = cv2.imread(str(OUT / "wrist.jpg")); hs = [h for h in v.hulls(im, color, 3000) if v.centroid(h)[1] > 200]
    return float(cv2.contourArea(hs[0].astype(np.float32))) if hs else 0.0


def still_held(color, tip, yaw, log):
    """Lift 3 cm more and compare: a held cube keeps its size in the wrist picture, one left behind shrinks."""
    if cmd("snap wrist=1", must=False)["result"] != "ok":
        return True
    a1 = held_area(color); move(tip[0], tip[1], max(12.5, tip[2] + 2.5), yaw, must=False)
    if cmd("snap wrist=1", must=False)["result"] != "ok":
        return True
    a2 = held_area(color); log["held_check"] = [round(a1), round(a2)]
    return a1 == 0 or a2 / a1 >= 0.8                        # not in view at all: no judgement


def close_on(squeeze=SQUEEZE):
    """Close until something is really held. A cube that slides as a finger touches it feels like contact: the
    fingers stopped half way with no load, and the arm carried nothing to the bowl twice (red, 2026-12-22 19:18)."""
    r = cmd(f"grip soft={squeeze}")
    for _ in range(2):
        if r["load"] >= HOLDS or r["gripper"] <= HELD_MIN:
            break
        r = cmd(f"grip soft={squeeze}")
    return r


def pick(color, cubes, yaw, log, again=False):
    """True if the cube is in the gripper, held clear of everything. When a close look
    is taken and the wrist camera does not find the cube, never close blindly (P15)."""
    t_pick = time.time(); ps = log.setdefault("phase_s", {})
    c = cubes[color]; z0 = (BOWL_Z if c["where"] == "bowl" else TABLE_Z) + c.get("level", 0) * LAYER
    others = [p for k, p in cubes.items() if k != color and p["where"] == c["where"] and not c.get("level")]
    t_r = time.time()
    if send("state")["tip_cm"][2] < 9:                     # from the rest pose a straight line to the hover goes through the
        ready()                                            # bowl's rim (elbow stalled on it on 2026-12-15): lift first
    ps["ready_s"] = round(time.time() - t_r, 2)
    cmd(f"grip pos={GRIP_OPEN}")
    # Conditional close look on first try (F25): far table (x>28, y<-16), or towers.
    back = 1.5
    close = bool(again or c.get("level") or c["x"] > 28 or c["x"] < 18 or c["y"] < -16)
    t = tip_for(c["x"], c["y"], yaw, 0.3); n = np.array([-unit(yaw)[1], unit(yaw)[0]]); hover = t + back * n * (-1 if n[0] > 0 else 1)
    hover_z = min(z0 + 10.0, max(17.8, z0 + 4.5))
    t_h = time.time()
    r = move(*hover, hover_z, yaw, trims=2 if close else 0, must=False) if close else {"result": "ok"}
    ps["hover_s"] = round(time.time() - t_h, 2)
    if r["result"] != "ok":
        log["why"] = "hover " + r["result"]; c.setdefault("bad", []).append(yaw); return False
    m = None; log["close_look"] = close
    if WRIST["ok"] and close:
        log["looks"] = log.get("looks", 0) + 1
        WRIST["ok"] = cmd("snap wrist=1", must=False)["result"] == "ok"       # gone once: do not wait for it again
        if WRIST["ok"]:
            levels = tuple(range(-min(c.get("level", 0), 2), 2)) if c.get("level") else (0,)
            m = look_wrist(color, (c["x"], c["y"]), z0, list(send("state")["joints"].values()), levels)
            if m is None and hover_z < 17.0:
                log["looks"] = log.get("looks", 0) + 1
                hz2 = min(hover_z + 4.0, 17.8)
                if move(*hover, hz2, yaw, trims=1, must=False)["result"] == "ok" and cmd("snap wrist=1", must=False)["result"] == "ok":
                    m = look_wrist(color, None, z0, list(send("state")["joints"].values()), levels)
            if m and m[0]["dlevel"]:
                z0 += m[0]["dlevel"] * LAYER; log["level_fixed"] = m[0]["dlevel"]
    if m:
        p, err = m; log["moved"] = round(math.hypot(p["x"] - c["x"], p["y"] - c["y"]), 2); p["where"] = c["where"]
        opts = grasp_options(p, others)
        if not opts:
            log["why"] = "no valid yaw after wrist look"; return False
        near = [o for o in opts if abs((o["yaw"] - yaw + 180) % 360 - 180) < 46]
        yaw = (near or opts)[0]["yaw"]; c = {**c, **p}; log["clear"] = round((near or opts)[0]["clear"], 2)
    elif close:
        try:
            ref_dir = OUT / "steps" / "refused"; ref_dir.mkdir(parents=True, exist_ok=True)
            dst = ref_dir / f"{time.strftime('%m%d_%H%M%S')}_{color}_refused_wrist.jpg"
            if (OUT / "wrist.jpg").exists():
                dst.write_bytes((OUT / "wrist.jpg").read_bytes())
                log["refused_photo"] = str(dst.relative_to(OUT.parents[1])).replace("\\", "/")
        except OSError:
            pass
        log["wrist"] = "not found"
        log["why"] = "wrist not found; refused blind close"
        log.setdefault("phase_s", {})["pick_s"] = round(time.time() - t_pick, 2)
        return False
    gap = (GAP - SIZE) / 2; t = tip_for(c["x"], c["y"], yaw, gap - 0.1)
    log["aim"] = [round(float(c["x"]), 2), round(float(c["y"]), 2), round(float(yaw))]
    z_grip = z0 + 1.0
    t_d = time.time()
    for z, s in ((z0 + 5.2, FAST), (z_grip, SLOW)):
        r = move(*t, z, yaw, speed=s, trims=3 if z == z_grip else 1, must=False)
        if r["result"] != "ok":
            log["why"] = r["result"]; ps["descend_s"] = round(time.time() - t_d, 2); ps["pick_s"] = round(time.time() - t_pick, 2); return False
    ps["descend_s"] = round(time.time() - t_d, 2)
    t_g = time.time()
    r = close_on()
    if r["gripper"] > DIAGONAL:                            # caught across the corners: turn 45 degrees and close again
        log["diagonal"] = r["gripper"]; move(*t, z0 + 2.4, yaw, speed=SLOW, must=False); cmd("grip pos=36")
        for turn in (45, -45):
            if wrist_ok(*tip_for(c["x"], c["y"], yaw + turn), yaw + turn) and \
                    move(*tip_for(c["x"], c["y"], yaw + turn, gap), z0 + 1.0, yaw + turn, speed=SLOW, trims=3, must=False)["result"] == "ok":
                yaw += turn; break
        r = close_on()
    ps["grip_s"] = round(time.time() - t_g, 2)
    tip = r["tip_cm"]; log["load"], log["alarm"] = r["load"], r["alarm"]; held = r["load"] >= HOLDS
    lift_z = max(13.0, z0 + 4.5)
    t_l = time.time()
    for z in (lift_z, z0 + 9, z0 + 7):                     # by the table's far edge 13 cm is out of reach: lift less, not nothing
        r = move(tip[0], tip[1], z, yaw, speed=55, must=False)
        if r["result"] == "ok":
            break
    ps["lift_s"] = round(time.time() - t_l, 2)
    log["grip"] = r["gripper"]
    ps["pick_s"] = round(time.time() - t_pick, 2)
    if held and HELD_MIN < r["gripper"] < 18.5 and WRIST["ok"] and not still_held(color, tip, yaw, log):
        move(tip[0], tip[1], z0 + 2.0, yaw, speed=SLOW, must=False); cmd(f"grip pos={GRIP_OPEN}")
        move(tip[0], tip[1], lift_z, yaw, must=False); return False
    if held and r["gripper"] > HELD_MIN:
        return True
    if not close and not again and WRIST["ok"] and r["result"] == "ok":
        log["missed_first"] = {k: log.pop(k) for k in ("load", "alarm", "grip") if k in log}
        return pick(color, cubes, yaw, log, again=True)
    return False


# Anything that is not a cube: the caller points at its two ends in the top camera's picture and says how wide it is;
# the fingers close across it, half way. Nothing here knows what the thing is. (Asked instead for the two sides the
# fingers should touch, the model was 10 degrees off, once 56: on a pen they are 10 pixels apart. By the ends: 1 degree
# on pens and rulers, 5 to 12 on a short eraser, 0.1 cm off in place. 9 drawn things, 2026-12-27.)
SHUT, EMPTY = -6, -1.5                                     # gripper units: fingers pressed together; less than this, nothing in them
WIDEST = 6.0                                               # cm, the widest thing to try
width_at = lambda grip: 0.5 + 0.17 * grip                  # cm between the fingers (3.42 cm reads 17, 3.9 reads 20, touching -3)


def plan_grab(p1, p2, w, cubes, height=None):
    """(plan, None) or (None, why not). p1, p2: pixels of the top camera on the two ends of the thing; w: its width, cm."""
    import arm_server as A
    mid = (np.array(p1, float) + p2) / 2
    where = "bowl" if cv2.pointPolygonTest(BOWL_PX, (float(mid[0]), float(mid[1])), False) >= 0 else "table"
    z0 = BOWL_Z if where == "bowl" else TABLE_Z
    if not 0 < w <= WIDEST:
        return None, f"{w} cm wide: the fingers take up to {WIDEST:.0f} cm; hold it by a narrower part"
    height = min(w, 3.0) if height is None else height     # as high as wide, like a pen
    a, b = g.unproject(np.array([p1, p2], float), z0 + height / 2, **CAM["top"]); ctr = (a + b) / 2
    if np.linalg.norm(b - a) < 1:
        return None, "the two points are less than 1 cm apart: give the two ends of the thing"
    opened = min(max(GRIP_OPEN, (w + 1.2 - 0.5) / 0.17), 40); room = min((width_at(opened) - w) / 2, 0.7)   # to the fixed finger
    z = z0 + float(np.clip(height / 2, 0.2, 1.0)); best, bad = None, "out of reach"
    yaw0 = math.degrees(math.atan2(*(b - a)[::-1])) + 90
    for yaw in (yaw0 % 360, (yaw0 + 180) % 360):           # the fixed finger on one side or the other
        t = ctr + (w / 2 + 0.03 + room) * unit(yaw); far = width_at(opened) - w - room
        if not wrist_ok(*t, yaw) or any(A.ik_fast(*t, q, yaw, (0, 6, 12, 20, 28))[0] is None for q in (z0 + 5.2, z)):
            continue
        fingers = box(ctr, yaw, w / 2 + room - 0.3, w / 2 + room + 1.0, -1, 1), box(ctr, yaw, -w / 2 - far - 1.4, -w / 2 - far, -1, 1)
        near = [(separation(f, footprint(c)), k) for k, c in cubes.items() if not k.startswith("_") and c.get("where") == where for f in fingers]
        clear, k = min(near, default=(5.0, None))
        if clear < NEED:
            bad = f"no room for the fingers beside {k}"; continue
        if best is None or clear > best["clear"]:
            best = dict(t=t, yaw=yaw, z=z, z0=z0, opened=opened, width=w, where=where, x=float(ctr[0]), y=float(ctr[1]), clear=clear)
    return (best, None) if best else (None, f"cannot grab at ({ctr[0]:.1f}, {ctr[1]:.1f}): {bad}")


def grab(p, log):
    """Go to the plan and close. True if something is between the fingers after lifting."""
    if send("state")["tip_cm"][2] < 9:
        ready()
    cmd(f"grip pos={p['opened']:.1f}")
    for z, s, k in ((p["z0"] + 5.2, FAST, 1), (p["z"], SLOW, 3)):
        r = move(*p["t"], z, p["yaw"], speed=s, trims=k, must=False)
        if r["result"] != "ok":
            log["why"] = r["result"]; break
    else:
        r = cmd(f"grip soft={SQUEEZE} to={SHUT}"); log.update(load=r["load"], grip=r["gripper"], held_cm=round(width_at(r["gripper"]), 1))
        if r["load"] >= HOLDS and r["gripper"] > EMPTY:
            for z in (13.0, p["z0"] + 7):
                r = move(*p["t"], z, p["yaw"], speed=55, must=False)
                if r["result"] == "ok":
                    break
            log["grip_up"] = r["gripper"]
            if r["gripper"] > max(EMPTY, log["grip"] - 3):
                return True
            log["why"] = "it slipped out while lifting"
        else:
            log["why"] = "the fingers closed on nothing"
    tip = send("state")["tip_cm"]; move(tip[0], tip[1], max(tip[2], p["z0"] + 7), p["yaw"], must=False)
    cmd(f"grip pos={GRIP_OPEN}")                           # left half open it would be taken for holding a cube
    return False


def put(dest, p, cubes, log):
    """Lower what is held until it touches or is as low as it was picked, and let go. dest: bowl, table or (x, y)."""
    spots = [tuple(BOWL)] if dest == "bowl" else free_spots("table", cubes)[0][:5] if dest == "table" else [dest]
    for x, y in spots:
        z0 = BOWL_Z if math.hypot(x - BOWL[0], y - BOWL[1]) < BOWL_R else TABLE_Z; w = 90 + math.degrees(math.atan2(y, x - 3.9))
        for yaw in (90, w, w - 90, w + 90, 0, 180):
            t = np.array([x, y]) + (p["width"] / 2) * unit(yaw)
            if wrist_ok(*t, yaw) and move(*t, 13.5, yaw, speed=65, must=False)["result"] == "ok":
                break
        else:
            continue
        end = z0 + p["z"] - p["z0"] + 0.3; z = end + 4; move(*t, z, yaw, speed=40, trims=2, must=False)
        while z > end:                                     # 1 cm at a time: a long thing may meet the bowl's wall early
            z = max(z - 1, end); r = settle(*t, z, yaw)
            if r["result"] != "ok" or r["tip_cm"][2] - z > 0.6:
                log["touched_at"] = r["tip_cm"][2]; break
        log["grip_down"] = send("state")["gripper"]; let_go(log); move(*t, 13.0, yaw, speed=65, must=False)
        return [round(float(x), 1), round(float(y), 1)]
    raise ArmError(f"cannot reach {dest}")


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
        # in the bowl: a 3.9 cm cube reaches 0.3 cm further to its corner than the 3.42 cm ones this was worked out for
        out["bowl"] = out["bowl"][np.hypot(out["bowl"][:, 0] - BOWL[0], out["bowl"][:, 1] - BOWL[1]) <= 5.3]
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
            if A.ik_fast(*t, z0 + 2.2, 90, (0, 6, 12, 20))[0] is not None and A.ik_fast(*t, 12, 90, (0, 6, 12, 20, 28))[0] is not None:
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
    if where == "table":
        vis = np.array([q for q in pts if 20.0 <= q[0] <= 32.0]).reshape(-1, 2)
        if len(vis):
            pts = vis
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
    if where == "bowl" and keep is None:
        ring = [(BOWL[0], BOWL[1])] + [(BOWL[0] + 4.5 * math.cos(2 * math.pi * k / 5), BOWL[1] + 4.5 * math.sin(2 * math.pi * k / 5)) for k in range(5)]
        good = []
        for rx, ry in ring:
            d_grid = np.linalg.norm(pts - np.array([rx, ry]), axis=1)
            j = int(np.argmin(d_grid))
            if d_grid[j] < 1.5 and room[j] >= ROOM:
                good.append((room[j], tuple(pts[j])))
        if good:
            good.sort(key=lambda t: -t[0])
            return [p for _, p in good], np.array([r for r, _ in good])
    # Full: the roomiest places, even at the wall. (2026-12-22: blue went 3.1 cm from peach, half on it, because
    # places near the wall scored lower still; it came back up between the open fingers.)
    ok_idx = np.where(room >= min(ROOM, room.max() - 0.1))[0]
    pts, edge, room = pts[ok_idx], edge[ok_idx], room[ok_idx]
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
        if (at is not None and not wrist_ok(*t, yaw)) or move(*t, 13.5, yaw, speed=65, must=False)["result"] != "ok":
            taken.append(s); continue
        move(*t, z0 + FEEL + 1.5, yaw, speed=40, trims=2, must=False)
        want = z0 + FEEL; r = settle(*t, want, yaw)
        if r["result"] != "ok":
            taken.append(s); move(*t, 13.5, yaw, speed=65, must=False); continue
        if r["tip_cm"][2] - want > 0.9:      # resting on something
            log.setdefault("touched", []).append(s); taken.append(s); move(*t, 13.5, yaw, speed=65, must=False)
            if at is not None:
                raise ArmError(f"something is already at {tuple(round(q, 1) for q in s)}")
            continue
        settle(*t, z0 + DROP, yaw); let_go(log); move(*t, 13.0, yaw, speed=65, must=False)
        g_now = send("state")["gripper"]
        if HELD_MIN < g_now < 25.5:
            cmd("grip pos=37", must=False)
            g_now = send("state")["gripper"]
            if HELD_MIN < g_now < 25.5:
                raise ArmError(f"cube {held or ''} still stuck in gripper after release ({g_now:.1f})")
        log["spot"] = [round(float(s[0]), 1), round(float(s[1]), 1)]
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
SIDE = (18, -17, 14, 90)                                   # arm at the right corner: bowl and table both in view


def wrist_parked(cubes):
    if not WRIST["ok"]:
        return cubes
    missing = [c for c in v.COLORS if c not in cubes]
    if not missing:
        return cubes
    if cmd("snap wrist=1", must=False)["result"] != "ok":
        return cubes
    joints = list(send("state")["joints"].values())
    im = cv2.imread(str(OUT / "wrist.jpg")); T = kin.forward_kinematics(np.array(joints[:5]))
    def taken(x, y, r=3.0):
        return any(math.hypot(x - p["x"], y - p["y"]) < r for p in cubes.values())
    for c in missing:
        m = look_wrist(c, None, TABLE_Z, joints)
        if m and not taken(m[0]["x"], m[0]["y"]):
            where = "bowl" if math.hypot(m[0]["x"] - BOWL[0], m[0]["y"] - BOWL[1]) < BOWL_R else "table"
            if where == "table" and m[0]["x"] < 17 and m[0]["y"] > -9:
                continue
            cubes[c] = dict(m[0], where=where, score=0.5, seen_by="wrist")
    return cubes


def scan(full=False):
    """Every cube. From the rest pose the arm hides only a corner of the table, so one
    photo taken there usually finds them all and nothing moves. Only when a colour is
    missing does the arm go to SIDE for one more, and only if that fails too does it
    swing out of the way twice (bowl uncovered, then table)."""
    if not full:
        s = send("state")
        if s["tip_cm"][2] < 1.5 and abs(s["joints"]["shoulder_pan"] - 20) < 4:      # parked
            cubes = look_top(); img = cv2.imread(str(OUT / "top.jpg")); wrist_parked(cubes)
            # A rough wrist sighting (cut by the frame edge) is a hint, not a place to grab: once it was 8 cm off.
            # Only when every cube is properly placed is the quick look enough; else the arm swings aside.
            if {c for c, p in cubes.items() if p.get("score", 1) > 0.3} >= expected():
                return cubes, img
            # Something is under the parked arm. One look from the right shows bowl and table together.
            ready()
            if move(*SIDE, must=False)["result"] == "ok":
                seen = look_top(); img = cv2.imread(str(OUT / "top.jpg"))
                cubes = {**{c: p for c, p in cubes.items() if c not in seen and p.get("score", 1) > 0.3}, **seen}
            if set(cubes) >= expected():
                return cubes, img
    ready(); cubes = look_top("bowl"); img = cv2.imread(str(OUT / "top.jpg"))
    move(*ASIDE, must=False); cubes.update({c: p for c, p in look_top("table").items() if c not in cubes or p["score"] > cubes[c]["score"]})
    both = cv2.imread(str(OUT / "top.jpg")); both[:, :470] = img[:, :470]
    safe_home(); wrist_parked(cubes)                       # else a cube beside the base drops off the expected list
    EXPECT_FILE.write_text(json.dumps(sorted(cubes)))      # what a full look finds is what to expect next time
    return cubes, both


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
    elif sys.argv[1] == "stir":
        stir(); send("home")
    else:
        sys.exit("cubes.py: use tool.py for move/all_out/all_in/stack (one code path)")
