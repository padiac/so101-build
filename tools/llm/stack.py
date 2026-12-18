r"""Build a tower in the bowl from cubes on the table.

    stack.py 3                  three high, colours chosen by reach
    stack.py red,blue,green     bottom to top
    stack.py 4 on yellow,blue   carry on with a tower that stands already
    stack.py down yellow,blue   take it apart again

High up the wrist cannot point the fingers straight down any more, so they lean
outward. A cube leaves the gripper level only if it was picked up with the same
lean and the same jaw direction relative to the arm. Cubes lying at another
angle are therefore set down once on a free spot, turned to fit, and picked up
again. After every layer the top camera measures where that cube really is and
the next one is aimed there.
"""
import json
import math
import os
import shutil
import sys
import time

import cv2
import numpy as np

import arm_server as A
import cubes as C
import ledger
import board as B
import camgeom as g
import vision as v
from arm import send

TOWER = np.array([25.0, 7.5]); BASE_X = 3.9
LAYER = 3.42            # real height of a cube. The fitted SIZE (3.28) is a little small: at layer 3 the
                        # cube touched early, the arm pressed on and sprang down 7 mm on release
LEANS = (5, 10, 15, 20, 25, 30, 35, 40)


HOLD_Z = 1.75           # finger tips this far above the cube's underside. At 0.7 the cube's weight sits above
                        # the line the fingers hold it by, and with a light squeeze it tips over on the way;
                        # at 2.2 so little of it is held that it slips out


FAR, FAR6 = (28.3, -14.8), (31.9, -17.5)
FIRM = 3.6              # a little more than cubes.py: about 21 % load, the alarm is at 25 %. 3.0 dropped one on the way


def tangential(x, y):
    """Jaw direction square to the arm, so the lean does not tilt the cube sideways."""
    return 90 + math.degrees(math.atan2(y, x - BASE_X))


def tip(x, y, z, yaw, lean, speed=C.FAST, trims=1, must=True):
    return C.cmd(f"tip x={x:.2f} y={y:.2f} z={z:.2f} yaw={yaw:.1f} speed={speed} trims={trims} lean={lean}", must)


def reachable(x, y, zs, yaw, lean):
    t = C.tip_for(x, y, yaw, 0.8); q0 = np.array([-math.degrees(math.atan2(y, x - BASE_X)), 10, 0, 80, -90, 20.0])
    return all(A.ik(*t, z, yaw, q0, (lean,))[0] is not None for z in zs)


def common_lean(c, yaw, at, z, travel):
    """Smallest lean that works both where the cube lies and on its layer."""
    for lean in ((37,) if z > 17 else (30, 35) if z > 13 else LEANS):
        if reachable(c["x"], c["y"], (C.TABLE_Z + HOLD_Z, C.TABLE_Z + 7), yaw, lean) and reachable(*at, (z, travel), tangential(*at), lean):
            return lean
    return None


def free_spot(others, at, z, travel):
    """The emptiest place on the table that the parked arm does not hide."""
    if z > 17:                                             # sixth: 37 degrees, and the very edge of the reach
        return FAR6
    if z > 13:                                             # fifth layer: 30 degrees of lean, which reaches the
        return FAR                                         # table only 26-32 cm out. Searching for it took minutes
    grid = [(x, y) for x in np.arange(21, 28, 1.0) for y in np.arange(-17, -8.5, 1.0) if not (x < 23.5 and y > -13)]
    grid += [(x, y) for x in (28.5, 30.0) for y in (-13.0, -14.5, -16.0)]
    grid.sort(key=lambda s: -min([math.hypot(p["x"] - s[0], p["y"] - s[1]) for p in others] + [9]))
    for s in grid:                                         # from here it must be possible to go on to this layer
        out = np.array([s[0] - BASE_X, s[1]]) / np.hypot(s[0] - BASE_X, s[1])       # and still so if it lands 1.2 cm off
        if all(common_lean(dict(x=p[0], y=p[1]), tangential(*p), at, z, travel) is not None for p in (s, s + 1.2 * out, s - 1.2 * out)):
            return s
    return grid[0]


def tip_keep(x, y, z, yaw, lean, speed):
    """Small move that keeps the sag correction of the last settled one."""
    return C.cmd(f"tip x={x:.2f} y={y:.2f} z={z:.2f} yaw={yaw:.1f} speed={speed} trims=0 lean={lean} keep=1", must=False)


def parked_view():
    C.ready(); C.cmd("home"); seen = C.look_top()
    # the folded arm hides a patch beside it: swing it 15 degrees towards the bowl and look again
    C.cmd("joints shoulder_lift=-60 elbow_flex=75 wrist_flex=80 speed=40"); C.cmd("joints shoulder_pan=5 speed=25")
    for c, p in C.look_top("table").items():
        if c not in seen or (seen[c]["where"] == "table" and p["score"] > seen[c]["score"]):
            seen[c] = p
    C.cmd("joints shoulder_pan=20 speed=25"); C.cmd("home"); return seen


def centre(c, yaw, log):
    if send("state")["tip_cm"][2] < 9:
        C.ready()
    """Nip the cube crosswise and let go. The fixed finger is where the arm says it
    is, so afterwards the cube's place along that direction is known to a
    millimetre or two, which no camera here gives. Returns the corrected cube."""
    for across in (yaw + 90, yaw - 90):
        t = C.tip_for(c["x"], c["y"], across, 0.8)
        if not C.wrist_ok(*t, across) or C.move(*t, C.TABLE_Z + 6, across, must=False)["result"] != "ok":
            continue
        C.cmd(f"grip pos={C.GRIP_OPEN}")
        if C.move(*t, C.TABLE_Z + 1.0, across, speed=C.SLOW, trims=3, must=False)["result"] != "ok":
            continue
        r = C.cmd(f"grip soft={C.SQUEEZE}"); u = C.unit(across); ok = C.HELD_MIN < r["gripper"] < C.DIAGONAL
        if ok:
            p = np.array([c["x"], c["y"]]); q = np.array(r["tip_cm"][:2]) - C.HOLD * u; d = float((q - p) @ u)
            c = {**c, "x": float(p[0] + d * u[0]), "y": float(p[1] + d * u[1]), "th": across % 90}; log.append(("centred_by", round(d, 2)))
        C.cmd(f"grip pos={C.GRIP_OPEN}"); C.move(*t, C.TABLE_Z + 6, across)
        if ok:
            break
    else:
        # No nip: the wrist reading alone is ~1 cm too far out (nips tonight said 0.7 to 1.15 in), and all three
        # stack.grab misses of 2026-12-16 late came after a skipped nip (PROBLEMS.md P8). Take the known offset off.
        r = np.array([c["x"] - BASE_X, c["y"]]); r = r / np.linalg.norm(r)
        c = {**c, "x": float(c["x"] - NIP_IN * r[0]), "y": float(c["y"] - NIP_IN * r[1])}; log.append(("no_nip_moved_in", NIP_IN))
    return c


NIP_IN = 0.95


def in_fingers(color):
    """The cube of that colour in the last wrist photo, where it is against the fingers: area, centre
    and tilt of its outline. With the grip open around a cube it fills the lower middle (2026-12-16:
    centre near (400, 350), area ~45000 px); held and lifted, it sits between the fingers (~(340, 350))."""
    if color is None:
        return None
    im = cv2.imread(str(C.OUT / "wrist.jpg")); hs = [h for h in v.hulls(im, color, 3000) if v.centroid(h)[1] > 200]
    if not hs:
        return {"area": 0}
    h = hs[0]; (cx, cy), _, ang = cv2.minAreaRect(h.astype(np.float32))
    return {"area": int(cv2.contourArea(h.astype(np.float32))), "cx": int(cx), "cy": int(cy), "tilt": int(round((ang + 45) % 90 - 45))}


def grab(c, yaw, lean, log, color=None):
    """Pick a table cube up; returns the tip height above the table while held. With the colour,
    the wrist camera checks the cube is between the open fingers before closing (the owner saw the
    grip close beside a cube whose place had been misjudged) and in them after lifting."""
    t = C.tip_for(c["x"], c["y"], yaw, 0.8); C.cmd(f"grip pos={C.GRIP_OPEN}")
    for z, speed, trims in ((7, C.FAST, 1), (HOLD_Z, C.SLOW, 4)):
        if tip(*t, C.TABLE_Z + z, yaw, lean, speed=speed, trims=trims, must=False)["result"] != "ok":
            log.append(("refused", z)); return None
    if color and C.cmd("snap wrist=1", must=False)["result"] == "ok":
        f = in_fingers(color); log.append(("before_close", f)); wframe("0_before_close")
        # Loose on purpose: only the plain misses for now. cy: held right, the cube's middle is 330-350 down
        # the picture; at 254 the fingers had stopped above it (the arm stretched to a misread place, shoulder
        # high, the owner saw) and closed on air.
        if f["area"] < 8000 or not 200 <= f["cx"] <= 580 or not 270 <= f.get("cy", 0) <= 420:   # misses: 242, 254; holds: 287-346
            log.append(("not_between_fingers",)); tip(*t, C.TABLE_Z + 8, yaw, lean, must=False); return None
    r = C.cmd(f"grip soft={FIRM}"); h = r["tip_cm"][2] - C.TABLE_Z; log.append(("grip", r["gripper"]))
    if not C.HELD_MIN < r["gripper"] < C.DIAGONAL:
        C.cmd(f"grip pos={C.GRIP_OPEN + 2}"); tip(*t, C.TABLE_Z + 8, yaw, lean); return None
    tip(r["tip_cm"][0], r["tip_cm"][1], C.TABLE_Z + 7.5, yaw, lean)
    if color and C.cmd("snap wrist=1", must=False)["result"] == "ok":
        # Held or not, by moving: a cube in the fingers rides with the camera and keeps its size in the picture;
        # one left on the table shrinks as the camera rises. On 2026-12-16 23:24 the grip read 17.8 as if
        # holding while purple had slipped out (seen on the table, 18401 px); a size threshold alone then
        # judged a held purple (25672 px) not held, and letting go in the air dropped it by the base.
        f = in_fingers(color); wframe("0_after_lift")
        tip(r["tip_cm"][0], r["tip_cm"][1], C.TABLE_Z + 10.0, yaw, lean, must=False)
        C.cmd("snap wrist=1", must=False); f2 = in_fingers(color)
        ratio = round(f2["area"] / f["area"], 2) if f["area"] else 0.0
        log.append(("after_lift", f, "higher", f2.get("area"), "ratio", ratio))
        if ratio < 0.8:
            # Not in the fingers. Open low where it was picked, not in the air: if this is wrong, it is only put back.
            log.append(("not_held_after_lift",)); B.step("没夹住：降回原处再松手（如果其实夹住了，也只是放回原地）"); tip(*t, C.TABLE_Z + HOLD_Z + 0.3, yaw, lean, speed=C.SLOW, must=False)
            C.cmd(f"grip pos={C.GRIP_OPEN}"); tip(*t, C.TABLE_Z + 8, yaw, lean, must=False); return None
        tip(r["tip_cm"][0], r["tip_cm"][1], C.TABLE_Z + 7.5, yaw, lean, must=False)
    return h


LEVEL = [0]


def frame(name):
    """Photo of this step, to see afterwards which one upset the tower."""
    C.cmd("snap top=1"); keep(C.OUT / "top.jpg", f"L{LEVEL[0] + 1}_{name}.jpg")


def wframe(name):
    """The wrist camera's view of this step: the top camera cannot see past the arm when placing."""
    if C.cmd("snap wrist=1", must=False)["result"] == "ok":
        keep(C.OUT / "wrist.jpg", f"L{LEVEL[0] + 1}_{name}_wrist.jpg")


def keep(src, name):
    """A copy under steps/ (newest) and under steps/<task id>/ (kept, to look at afterwards)."""
    d = C.OUT / "steps" / ledger.run_id(); d.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, C.OUT / "steps" / name); shutil.copy(src, d / name)


def feel_down(t, z, yaw, lean):
    """Go down in 1.5 mm steps until the arm stops following, then ease off.
    With the sag correction frozen, a free arm lands within half a millimetre of
    each step; once the cube sits on something the measured height stays behind."""
    tip(*t, z + 0.9, yaw, lean, speed=25, trims=4); r = send("state"); bias = r["tip_cm"][2] - (z + 0.9); want = z + 0.9
    for _ in range(10):
        want -= 0.15
        r = C.cmd(f"tip x={t[0]:.2f} y={t[1]:.2f} z={want:.2f} yaw={yaw:.1f} speed=10 trims=0 lean={lean} keep=1"); time.sleep(0.15)
        here = send("state")["tip_cm"][2]
        if here - want - bias > 0.17:
            C.cmd(f"tip x={t[0]:.2f} y={t[1]:.2f} z={here - bias + 0.03:.2f} yaw={yaw:.1f} speed=10 trims=0 lean={lean} keep=1")
            return round(here - z, 2)                       # contact, this far above where the model expected it
    return None


def put(x, y, z, yaw, lean, travel, gap=0.25, need_touch=False):
    """Lower the held cube's centre onto x, y and leave without touching it. With need_touch, a
    cube that meets nothing where the one below should be is not let go of: lifted, still held."""
    t = C.tip_for(x, y, yaw)
    # Stop short of the tower, let the sag be trimmed there, then slide the last bit over it keeping that
    # trim. At travel the carried cube clears the top by 2.8 cm only once the sag is trimmed; on the way it
    # was not, and twice blue swept yellow off a three-high tower while being carried in (2026-12-17 14:37 and
    # 14:47, clip frames 391-393). Crossing higher is no way out: at layer 4 the lean of 20 reaches 0.5 cm more.
    here = np.array(send("state")["tip_cm"][:2], float); d = here - np.array(t[:2], float); n = np.linalg.norm(d)
    if n > 7 and tip(*(np.array(t[:2], float) + 5.0 * d / n), travel, yaw, lean, speed=45, trims=2, must=False)["result"] == "ok":
        frame("1_short"); tip_keep(*t[:2], travel, yaw, lean, 15)
    else:
        tip(*t, travel, yaw, lean, speed=45, trims=2)
    frame("1_above")
    if send("state")["gripper"] < C.HELD_MIN:              # lost while crossing over: do not poke the tower empty-handed
        return None
    touch = feel_down(t, z, yaw, lean); time.sleep(0.2); frame("2_lowered")
    wframe("2_lowered")     # was it on top before opening? 15:55 by 3_opened it was beside yellow (P13)
    if touch is None and need_touch:                       # twice on 2026-12-16 nothing was felt, and the cube fell
        wframe("2_no_touch"); tip(*t, travel, yaw, lean, speed=25, trims=1, must=False)
        return dict(touch=None, held=True)
    z = send("state")["tip_cm"][2]; gap = 0.0
    # Unload before opening. Pressing down, the arm springs on release (0.3 cm in run 1217_093946_54ba) and,
    # leaned 20 degrees for the fourth layer, kicks the tower sideways: yellow and blue fell off in the 0.4 s
    # of opening, while the two puts below, released unloaded (0.0), stayed. Rise by what is being pressed.
    if touch is not None:
        tip_keep(*t, z + 0.3, yaw, lean, 8); z = send("state")["tip_cm"][2]
    before = send("state")["tip_cm"][2]; C.let_go({}); drop = round(before - send("state")["tip_cm"][2], 2); frame("3_opened"); wframe("3_opened")
    # Open wide before drawing back: just open (22), the fingers still brushed the faces, caught on the raised
    # question marks and dragged the top two cubes off a four-high tower towards the base (wrist photos
    # 2026-12-17 06:00, steps/1217_055929_a0fb). The same pull is likely what moved the base inwards (P13).
    C.cmd("grip pos=34", must=False)
    away = t + 0.35 * C.unit(yaw)
    # Slide the fixed finger off its face, then draw both fingers back towards the
    # base, along the faces. Rising first and crossing over swept the cube off:
    # the arm sags and the fingertips were level with its top.
    back = away - 5.5 * np.array([t[0] - BASE_X, t[1]]) / np.hypot(t[0] - BASE_X, t[1])
    for i, (q, v_) in enumerate(((away, 12), (back, 22))):
        tip_keep(*q, z, yaw, lean, v_); wframe(f"4_back{i}")
    frame("4_back"); tip(*back, travel, yaw, lean, speed=40, trims=1, must=False); frame("5_up")
    return dict(touch=touch, sprang=drop)                                             # how far the arm sprang down on release: it was pressing


def side_px(q):
    return float(np.mean(np.linalg.norm(np.diff(np.vstack([q, q[:1]]), axis=0), axis=1)))


CAM_HEIGHT = 51.0       # cm above the table, from how much bigger tower tops look


def face_px(x, y, level):
    """Expected side, in pixels, of the upper face of a cube on this layer at x, y."""
    q = g.project(g.cube_corners(x, y, 0, C.SIZE, C.BOWL_Z), **C.CAM["top"])[[4, 5, 7, 6]]
    h = (level + 1) * LAYER
    return side_px(q) * (CAM_HEIGHT - C.SIZE) / (CAM_HEIGHT - h)


# How far towards the base the top camera misreads a cube on each layer (cm, x and y),
# measured on towers of known place. It is right at table height only.
READ_SHORT = [(0, 0), (0.7, 0.1), (2.4, 0.1), (3.8, 1.2), (4.4, 1.2), (6.3, 2.0)]


def top_of(color, level, guess, shot=None):
    """Centre of the cube that should be on this level, or None if it is not there.
    With shot (a photo already taken) nothing moves and the result also carries the
    size of the upper face in pixels."""
    if shot is None:
        C.cmd("snap top=1"); im = cv2.imread(str(C.OUT / "top.jpg"))
    else:
        im = shot
    z = C.BOWL_Z + level * LAYER; cam = C.CAM["top"]
    P = lambda x, y, th: g.project(g.cube_corners(x, y, th, C.SIZE, z), **cam)
    cands = [((*g.face_pose(q, cam, C.SIZE, z), side_px(q)), s) for q, s in v.top_faces(im, color) if s > 0.85]
    if shot is None:
        cands += [(v.fit_cube(im, color, (*guess, 20), P))]
    dx, dy = READ_SHORT[level]; cands = [((p[0] + dx, p[1] + dy, *p[2:]), s) for p, s in cands]
    cands = [(p, s) for p, s in cands if math.hypot(p[0] - guess[0], p[1] - guess[1]) < 2.5 and s > 0.45]
    return max(cands, key=lambda k: k[1])[0] if cands else None


def build(colors=None, high=3, on=None):
    """The old tower builder, for `stack.py N` by hand only. It has not had the fixes of 2026-12-17 (base place,
    carry height, rim clearance); the skills build towers with tool.tower, which tests and demos share."""
    t0 = time.time(); seen = parked_view(); table = {c: p for c, p in seen.items() if p["where"] == "table"}
    print("on the table:", {c: (round(p["x"], 1), round(p["y"], 1)) for c, p in table.items()}, flush=True)
    used, at = [], TOWER.copy(); base = [(c, p) for c, p in seen.items() if p["where"] == "bowl"]
    if on:                                                 # a tower already stands: its colours, bottom to top
        used = list(on); p = top_of(used[-1], len(used) - 1, TOWER)
        if p is None:
            sys.exit(f"do not see {used[-1]} on top of a tower of {len(used)}")
        # Only to see that it stands. Not to aim by: at layer 4 the camera puts it 3 cm
        # too close, and the fifth cube was let go of beside the tower because of that.
        at = TOWER.copy(); base = []
    elif len(base) > 1:
        sys.exit("the bowl must be empty or hold just the bottom cube")
    high = len(colors) if colors else high; pos = None
    if base:
        used, at = [base[0][0]], np.array([base[0][1]["x"], base[0][1]["y"]]); print("building on", used[0], at.round(1), flush=True)
    stamp = time.strftime("%m%d_%H%M%S"); D = C.OUT / "towers"; D.mkdir(exist_ok=True)
    fails, axis = {}, at.copy()
    retry = 0
    while len(used) < high:
        level = len(used); t = time.time()
        for attempt in range(4):
            left = {c: p for c, p in table.items() if c not in used}
            if not left:
                sys.exit("no cubes left on the table")

            def turn(c):                                   # how far this cube is from square to the arm
                return abs((c["th"] - tangential(c["x"], c["y"]) + 45) % 90 - 45)

            def room(k):
                return C.grasp_options(left[k], [p for o, p in left.items() if o != k])[0]["clear"]
            z = C.BOWL_Z + level * LAYER + HOLD_Z; travel = max(z + (2.8 if level < 5 else 2.0), 9)

            def square(c):
                base = tangential(c["x"], c["y"]); return min((c["th"] + 90 * k for k in range(4)), key=lambda a: abs((a - base + 180) % 360 - 180)) % 360

            def ease(k):                                   # ready to go as it lies beats having to be turned first
                c = left[k]; fits = turn(c) <= 22 and common_lean(c, square(c), at, z, travel) is not None
                return 10 * fits + min(room(k), 1.0) - math.hypot(c["x"] - BASE_X, c["y"]) / 40 - 5 * fails.get(k, 0) \
                    - 6 * (left[k]["x"] < 23 and left[k]["y"] > -12.5)      # half hidden by the parked arm, measured badly
            color = colors[level] if colors else max(left, key=ease)
            c = left[color]; log = []
            if turn(c) > 22 or (common_lean(c, square(c), at, z, travel) is None and fails.get(color, 0) < 2):                               # set it down square first
                log.append(("turned", round(turn(c)))); e = {}
                o = C.grasp_options(c, [p for k, p in left.items() if k != color])[0]
                if not C.pick(color, left, o["yaw"], e):
                    print("missed", color, e, flush=True)
                    ledger.record("grasp", skill="stack", color=color, layer=level + 1, ok=False, why="missed while turning it square", detail=e); table = C.look_top("table") if not C.ready() else {}; continue
                s = free_spot([p for k, p in left.items() if k != color], at, z, travel)
                yaw = tangential(*s); p = C.tip_for(*s, yaw); C.move(*p, 9, yaw); C.move(*p, C.TABLE_Z + 1.4, yaw, speed=35, trims=3); C.let_go({}); C.move(*p, 9, yaw)
                now = parked_view(); table = {k: q for k, q in now.items() if q["where"] == "table"}
                if color not in table:
                    print("lost sight of", color, flush=True); continue
                c = table[color]
            yaw = square(c)
            lean = common_lean(c, yaw, at, z, travel)
            if lean is None:
                print(color, "cannot be reached with one lean for both ends", flush=True); fails[color] = fails.get(color, 0) + 1; continue
            log.append(("lean", lean)); c = centre(c, yaw, log); h = grab(c, yaw, lean, log, color)
            if h is not None:
                break
            fails[color] = fails.get(color, 0) + 1; print("missed", color, log, flush=True)
            ledger.record("grasp", skill="stack", color=color, layer=level + 1, ok=False, why="missed", detail=log); table = {k: q for k, q in parked_view().items() if q["where"] == "table"}
        else:
            print("gave up on layer", level + 1); break
        z = C.BOWL_Z + level * LAYER + h
        # climb on the table side, then cross over to the tower
        side = (TOWER[0], -TOWER[1])                       # as far out as the tower, so it is reachable at the same lean
        if tip(*side, travel, tangential(*side), lean, must=False)["result"] != "ok":
            print("cannot climb to", round(travel, 1)); break
        if send("state")["gripper"] < C.HELD_MIN:
            print("dropped", color, "on the way", flush=True); table = {k: q for k, q in parked_view().items() if q["where"] == "table"}
            retry += 1
            if retry > 3:
                break
            continue
        LEVEL[0] = level
        done = put(*at, z, tangential(*at), lean, travel)
        if done is None:
            print("dropped", color, "while crossing", flush=True); retry += 1
            table = {k: q for k, q in parked_view().items() if q["where"] == "table"}
            if retry > 3:
                break
            continue
        log.append(("put", done)); used.append(color); del table[color]
        tip(20, -4, min(travel, 14), tangential(20, -4), lean, must=False); frame("6_away"); C.cmd("home"); frame("7_home")
        pos = top_of(color, level, at); shutil.copy(C.OUT / "top.jpg", D / f"{stamp}_{level + 1}.jpg")
        off = None if pos is None else round(math.hypot(pos[0] - at[0], pos[1] - at[1]), 2)
        print(json.dumps(dict(layer=level + 1, color=color, off_cm=off, sec=round(time.time() - t, 1), log=log)), flush=True)
        ledger.record("grasp", skill="stack", color=color, layer=level + 1, ok=pos is not None, off_cm=off,
                      sec=round(time.time() - t, 1), why=None if pos is not None else "the tower is not standing", detail=log)
        if pos is None:
            print("the tower is not standing"); break
        if np.linalg.norm(axis - TOWER) < 0.01:                            # every cube was put there by the arm: its own repeatability
            at = axis                                      # beats the camera, so keep aiming at the same point
        else:
            below = np.array(pos[:2]); axis = below if level == 0 else axis; d = axis - below
            at = below + d * min(1.0, 0.9 / max(np.linalg.norm(d), 1e-6))
        now = C.look_top("table"); table.update({k: q for k, q in now.items() if k not in used})
        # every lower cube must still be hidden under this one, not lying beside it
    n = len(used) if pos is not None or (on and len(used) == len(on)) else 0
    print(f"tower of {n} standing, {time.time() - t0:.0f} s, {' < '.join(used)}" if n else f"fell when placing layer {len(used)}", flush=True)
    return n


SIDE, DOWN_LEAN = 75, -15    # fingers held out flat to reach a high layer, and tilted back the same 90 degrees to
                             # put the cube down level on the table (the user's way of placing layer 6 by hand)


def radial(x, y):
    r = np.array([x - BASE_X, y]); return r / np.linalg.norm(r)


def peek(color, z0, log):
    """Where the wrist camera sees this cube, standing on z0. None if it does not."""
    C.cmd("snap wrist=1")
    m = C.look_wrist(color, None, z0, list(send("state")["joints"].values()))
    if m:
        log.append(("peek_err_px", round(m[1], 1)))
        return m[0]


def take_side(color, level, guess, spot, log, side=SIDE):
    """Take the cube on this layer off sideways, the fingers held out flat, and set
    it down on the table at spot. Returns True when it is down there."""
    z = C.BOWL_Z + level * LAYER + LAYER / 2; yaw0 = tangential(*guess)
    def pose(c, yaw, back, gap, dz=0.0):
        return np.array(c[:2]) + (C.HOLD + gap) * C.unit(yaw) - back * radial(*c[:2]), z + dz
    C.ready(); C.cmd(f"grip pos={C.GRIP_OPEN + 4}")
    t, zz = pose(guess, yaw0, 8, 0.8, 2.0)
    if tip(*t, zz, yaw0, side, speed=40, trims=2, must=False)["result"] != "ok":
        log.append("approach out of reach"); return False
    c = peek(color, z - LAYER / 2, log)
    if c:
        log.append(("wrist_says", round(c["x"], 2), round(c["y"], 2), "guess", round(guess[0], 2), round(guess[1], 2)))
        guess = (c["x"], c["y"]); yaw0 = min((c["th"] + 90 * k for k in range(4)), key=lambda a: abs((a - tangential(c["x"], c["y"]) + 180) % 360 - 180)) % 360
    t, zz = pose(guess, yaw0, 8, 0.8); tip(*t, zz, yaw0, side, speed=25, trims=2)
    t, zz = pose(guess, yaw0, 0, 0.8); tip(*t, zz, yaw0, side, speed=12, trims=3)
    r = C.cmd(f"grip soft={FIRM}"); log.append(("grip", r["gripper"]))
    if not C.HELD_MIN < r["gripper"] < C.DIAGONAL:
        C.cmd(f"grip pos={C.GRIP_OPEN + 4}"); tip(*pose(guess, yaw0, 8, 0.8)[0], zz, yaw0, side, speed=12, trims=0, must=False); return False
    h = r["tip_cm"]; tip_keep(h[0], h[1], h[2] + 1.0, yaw0, side, 10)     # lift it off the one below
    b = np.array(h[:2]) - 8 * radial(*h[:2]); tip_keep(*b, h[2] + 1.0, yaw0, side, 15)
    w = tangential(*spot); p = C.tip_for(*spot, w)
    tip(18, -6, 12, tangential(18, -6), 30, speed=40, must=False)
    tip(*p, C.TABLE_Z + 6, w, DOWN_LEAN, speed=40, trims=1); tip(*p, C.TABLE_Z + HOLD_Z + 0.35, w, DOWN_LEAN, speed=20, trims=3)
    C.let_go({}); tip(*p, C.TABLE_Z + 7, w, DOWN_LEAN, speed=30, trims=0, must=False)
    return True


def square(c):
    """Of the four jaw directions that fit this cube, the one closest to square to the arm."""
    base = tangential(c["x"], c["y"])
    return min((c["th"] + 90 * k for k in range(4)), key=lambda a: abs((a - base + 180) % 360 - 180)) % 360


def measure_top(color, guess, z0, log):
    """Hover above a cube with the empty hand and read it with the wrist camera:
    (x, y, z0 of its underside), the layer corrected by up to one. None if not seen."""
    if send("state")["tip_cm"][2] < 9:
        C.ready()
    for back in (1.5, 3.0):
        yaw = tangential(*guess); t = C.tip_for(*guess, yaw, 0.3) - back * radial(*guess)
        if C.move(*t, z0 + 9, yaw, trims=2, must=False)["result"] != "ok":
            continue
        C.cmd("snap wrist=1")
        m = C.look_wrist(color, guess, z0, list(send("state")["joints"].values()), (-1, 0, 1))
        if m:
            p = m[0]; log.append(("wrist_top", color, round(p["x"], 2), round(p["y"], 2), "level", p["dlevel"], round(m[1], 1)))
            return p["x"], p["y"], z0 + p["dlevel"] * LAYER, p["th"]
    return None


LAST_PUT = {}
# Steps left out on purpose, to see whether they earn their time (SO101_SKIP=nip,stage): the owner
# watched the preparations and suspected some are redundant (2026-12-17).
SKIP = set(filter(None, os.environ.get("SO101_SKIP", "").split(",")))
# One grab with this grip and one put, aimed back at the same spot, leave a table cube ~1 cm nearer the
# base: -1.03, -0.93, -0.93 by the nip, three in a row, sideways under 0.2 (2026-12-16, tools/llm/put_cycle.py).
# stack.build never noticed: every layer shifts alike. Onto a cube put there by anything else it is the error.
# Not in the bowl: there, with this 1 cm added, five landings came out 0.5 to 1.1 cm too far out (mean 0.89),
# so the shift is a table-side thing (by the base); in the bowl nothing is added.
PUT_OUT = 1.0


def out_by(at, d):
    """(x, y) moved d cm away from the base."""
    r = np.array([at[0] - BASE_X, at[1]], float); return tuple(np.array(at, float) + d * r / np.linalg.norm(r))


ZH = dict(red="红", yellow="黄", green="绿", blue="蓝", purple="紫", pink="粉")


def place_on(color, c, at, z0, cubes, known=None):
    """Put a table cube down on whatever top is at `at`, whose upper face is at z0. With known,
    (x, y, z0) of where the arm itself put the cube below: aimed at directly. Measured from above,
    a cube one layer up read up to 2.4 cm towards the base and the next one fell off (2026-12-16)."""
    log = []; under = cubes.get("_under")
    if known:
        at, z0 = (known[0], known[1]), known[2]; log.append(("aim_at_own_put", round(known[0], 2), round(known[1], 2)))
    elif under:                                            # where the target really is, from right above it
        B.step(f"到{ZH.get(under, under)}正上方，用腕部相机量它的准确位置（还没开始叠）")
        m = measure_top(under, at, z0 - LAYER, log)
        if not m:                                          # placing blind knocked a tower over (2026-12-16 19:05)
            C.ready(); C.cmd("home")
            return False, f"could not see {under} from right above, so did not put {color} down (nothing moved)"
        at, z0 = (m[0], m[1]), m[2] + LAYER
    B.step(f"到{ZH.get(color, color)}正上方，用腕部相机量它的位置")
    m = measure_top(color, (c["x"], c["y"]), C.TABLE_Z, log)   # and the cube to be carried, the same way
    if m:
        c = {**c, "x": m[0], "y": m[1], "th": m[3] % 90}
    # Over a tower three high, clear it by 3.3 cm, not 2.8: each layer meets its cube ~0.6 cm above the model and
    # the leaned cube hangs lower, so at 2.8 the carried blue slid into yellow (2026-12-17 16:44, steps/
    # 1217_164341_b05b L1_1_short -> L1_1_above). 3.3 is all the lean of 20 has left there. Tried 4.3, which takes
    # a lean of 25: the slide was clear, but twice the whole tower toppled towards the arm as the fingers opened
    # and once the grab closed on air (17:01-17:22, 0/3). Worse; back to 20.
    yaw = square(c); z = z0 + HOLD_Z; travel = max(z + (3.3 if z > 10 else 2.8), 9)
    lean = common_lean(c, yaw, np.array(at), z, travel)
    if lean is None:
        return False, f"{color} cannot be carried up there with one lean: move it nearer to the base first"
    log.append(("lean", lean))                             # the fourth layer's misses came at a bigger lean (P8)
    if "nip" in SKIP:                                      # trying without the nip: the known wrist offset instead
        r_ = np.array([c["x"] - BASE_X, c["y"]]); r_ = r_ / np.linalg.norm(r_)
        c = {**c, "x": float(c["x"] - NIP_IN * r_[0]), "y": float(c["y"] - NIP_IN * r_[1])}; log.append(("skip_nip_moved_in", NIP_IN))
    else:
        B.step(f"轻夹一下{ZH.get(color, color)}再松开：校准它的确切位置（不拿起来）"); c = centre(c, yaw, log)
    B.step(f"正式夹起{ZH.get(color, color)}（合拢前、抬起后各用腕部相机核对一次）"); h = grab(c, yaw, lean, log, color)
    if h is None and not any(e[0] == "refused" for e in log if isinstance(e, tuple)):
        # The wrist saw it miss (not between the fingers, or not held after lifting): it is still on the
        # table, so measure it again from above and try once more, instead of giving up or pushing on.
        C.ready(); m = measure_top(color, (c["x"], c["y"]), C.TABLE_Z, log)
        if m:
            c = {**c, "x": m[0], "y": m[1], "th": m[3] % 90}; yaw = square(c)
            lean = common_lean(c, yaw, np.array(at), z, travel) or lean
            B.step(f"刚才没夹好，重新量过，再夹一次{ZH.get(color, color)}")
            log.append(("again",)); c = centre(c, yaw, log); h = grab(c, yaw, lean, log, color)
    if h is None:
        C.ready(); return False, f"could not pick up {color}: {log}"
    # Climb straight up where the cube was picked, then cross over high. The fixed climbing point of
    # the bowl tower, (25, -7.5), is where towers on the table stand: rising towards it diagonally,
    # the carried cube swept their top cube off, every time at the third layer (2026-12-16).
    # If the lean cannot rise that high where the cube was, climb at a point as far out as the target
    # (reachable at the same lean), turned about the base 10-16 cm away from it, on the side it came from.
    here = send("state")["tip_cm"]

    def set_down(why):
        C.ready(); C.place("table", {k: v for k, v in cubes.items() if not k.startswith("_")}, 90, {}, held=color)
        C.ready(); C.cmd("home"); return False, why + f" (put {color} back on the table)"
    if tip(here[0], here[1], travel, yaw, lean, speed=30, must=False)["result"] != "ok":
        r = math.hypot(at[0] - BASE_X, at[1]); a0 = math.atan2(at[1], at[0] - BASE_X)
        towards = 1 if math.atan2(c["y"], c["x"] - BASE_X) > a0 else -1
        ways = [(BASE_X + r * math.cos(a0 + sg * 2 * math.asin(d / (2 * r))), r * math.sin(a0 + sg * 2 * math.asin(d / (2 * r))))
                for sg in (towards, -towards) for d in (10, 13, 16) if d < 2 * r]
        ways = [w for w in ways if reachable(*w, (travel,), tangential(*w), lean)]
        if not ways or tip(*ways[0], travel, tangential(*ways[0]), lean, must=False)["result"] != "ok":
            return set_down("cannot climb that high from where the cube was, nor beside the target")
        log.append(("climbed_at", round(ways[0][0], 1), round(ways[0][1], 1)))
    LAST_PUT.clear(); LAST_PUT.update(x=float(at[0]), y=float(at[1]), z0=float(z0) + LAYER)
    shift = PUT_OUT if not under or cubes.get(under, {}).get("where") != "bowl" else 0.0
    B.step(f"把{ZH.get(color, color)}放到{ZH.get(under, under) if under else '目标'}上")
    done = put(*out_by(at, shift), z0 + h, tangential(*at), lean, travel, need_touch=True)
    if done and done.get("held") and under:                # nothing felt: look again from above, one more try
        log.append(("no_touch", round(float(at[0]), 2), round(float(at[1]), 2)))
        tip(20, -4, min(travel, 14), tangential(20, -4), lean, must=False)
        m = measure_top(under, at, z0 - LAYER, log)
        if m:
            at, z0 = (m[0], m[1]), m[2] + LAYER          # put() goes over the target at travel height itself
            done = put(*out_by(at, shift), z0 + h, tangential(*at), lean, travel, need_touch=True)
    if done and done.get("held"):                          # still nothing: set it down on the table, not in the air
        log.append(("no_touch_again",)); C.ready(); C.place("table", {k: v for k, v in cubes.items() if not k.startswith("_")}, 90, {}, held=color); C.ready(); C.cmd("home")
        return False, f"felt nothing where {under or 'the target'} should be, so put {color} back on the table {log}"
    tip(20, -4, min(travel, 14), tangential(20, -4), lean, must=False)
    B.step(f"从上面确认{ZH.get(color, color)}有没有稳稳地在上面")
    m = measure_top(color, at, z0, log) if done is not None else None   # did it stay up there?
    keep(C.OUT / "wrist.jpg", f"on_{color}_check_wrist.jpg"); C.cmd("snap top=1"); keep(C.OUT / "top.jpg", f"on_{color}_check_top.jpg")
    C.ready(); C.cmd("home")
    # Read a layer too HIGH is still on top: nothing was put above it, and a cube that came off reads lower.
    # Under the evening lamp the purple mask took in the lit sides (11.8k px against 8.5k by day), the face read
    # near, a layer up, and two purples sitting square on green counted as failed (2026-12-17 20:48, 20:52).
    up = m is not None and -1 < m[2] - z0 < LAYER + 1
    ok = up and math.hypot(m[0] - at[0], m[1] - at[1]) < 1.6
    # Up there at all, even if too far off centre to count as done: the arm must remember what it buried (P12).
    LAST_PUT["on_top"] = bool(up)
    if m is not None:                                      # where it landed against where it was aimed: the data for P3
        LAST_PUT["landed_dx"], LAST_PUT["landed_dy"] = round(m[0] - at[0], 2), round(m[1] - at[1], 2)
        rad = np.array([at[0] - BASE_X, at[1]]); rad = rad / np.linalg.norm(rad)
        LAST_PUT["landed_out"] = round(float(np.dot([m[0] - at[0], m[1] - at[1]], rad)), 2)
    return ok, ("on top, checked from above" if ok else "not on top when checked from above") + f" {log + [done]}"


def take_down(colors):
    """Take a standing tower apart from the top; the last cube is taken like any other."""
    table = {c: p for c, p in parked_view().items() if p["where"] == "table"}
    for level in range(len(colors) - 1, -1, -1):
        p = top_of(colors[level], level, TOWER)
        if p is None:
            sys.exit(f"do not see {colors[level]} on layer {level + 1}")
        c = dict(x=p[0], y=p[1], th=p[2]); z = C.BOWL_Z + level * LAYER + 1.2; base = tangential(p[0], p[1])
        yaw = min((p[2] + 90 * k for k in range(4)), key=lambda a: abs((a - base + 180) % 360 - 180)) % 360; t = C.tip_for(p[0], p[1], yaw, 0.8)
        C.ready(); C.cmd(f"grip pos={C.GRIP_OPEN}"); C.move(*t, max(z + 4, 8), yaw); C.move(*t, z, yaw, speed=C.SLOW, trims=3)
        r = C.cmd(f"grip soft={C.SQUEEZE}"); C.move(*r["tip_cm"][:2], max(z + 4, 8), yaw, speed=35)
        if r["gripper"] < C.HELD_MIN:
            sys.exit(f"missed {colors[level]}")
        table[colors[level]] = C.place("table", table, yaw, {}, held=colors[level]); C.ready(); C.cmd("home"); print("down:", colors[level], flush=True)


if __name__ == "__main__":
    sys.argv = [a for a in sys.argv if a != "--top-only"]; C.WRIST["ok"] = False; a = sys.argv[1]
    try:
        if a == "down":
            take_down(sys.argv[2].split(",")); sys.exit()
        build(high=int(a), on=sys.argv[3].split(",") if len(sys.argv) > 3 else None) if a.isdigit() else build(colors=a.split(","))
    finally:
        s = send("state")
        if not s["frozen"] and s["tip_cm"][2] > 1:
            C.move(*C.READY, must=False); send("home")
