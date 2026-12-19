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
    """Smallest lean that reaches the table cube and the placement height z (keeping cube level
    with the ground at both pickup and release). Also returns travel_lean for high crossings."""
    for lean in (0, 6, 12, 20, 30):
        t_g = C.tip_for(c["x"], c["y"], yaw, 0.8)
        if reachable(*t_g, (C.TABLE_Z + HOLD_Z, C.TABLE_Z + 7.5), yaw, lean) and reachable(*at, (z, z + 0.9), tangential(*at), lean):
            if reachable(*at, (travel,), tangential(*at), lean):
                return lean, lean
            for tl in (25, 30, 35):
                if reachable(*at, (travel,), tangential(*at), tl):
                    return lean, tl
    return None, None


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
        if all(common_lean(dict(x=p[0], y=p[1]), tangential(*p), at, z, travel)[0] is not None for p in (s, s + 1.2 * out, s - 1.2 * out)):
            return s
    return grid[0]


def tip_keep(x, y, z, yaw, lean, speed):
    """Small move that keeps the sag correction of the last settled one."""
    return C.cmd(f"tip x={x:.2f} y={y:.2f} z={z:.2f} yaw={yaw:.1f} speed={speed} trims=0 lean={lean} keep=1", must=False)


def width_in_fingers():
    """How wide the thing between the fingers looks in the last wrist photo, px, whatever its colour (bowl and
    fingers are black). A cube at finger height is 190-260 wide; one a layer down or fallen away looks smaller.
    Colour failed here: over the black bowl the camera's white balance bleached yellow out of its range, and a
    yellow standing on purple was called fallen (2026-12-18 21:20). On 28 before/after pairs this got 28 right."""
    h = cv2.cvtColor(cv2.GaussianBlur(cv2.imread(str(C.OUT / "wrist.jpg")), (5, 5), 0), cv2.COLOR_BGR2HSV)
    m = ((h[..., 2] > 95) | ((h[..., 1] > 110) & (h[..., 2] > 55))).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8)); w = []
    for y in range(270, 391, 10):
        xs = np.flatnonzero(m[y, 150:490])
        w.append(max(len(r) for r in np.split(xs, np.flatnonzero(np.diff(xs) > 1) + 1)) if len(xs) else 0)
    return float(np.median(w))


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
    """Pick a table cube up; returns (tip height above the table while held, how far the cube's centre sits
    outwards of the fingers' middle, cm), or None. One photo on the way down, just before closing, says where the
    cube really is: the jaws turn and shift onto it once, and what is left over is measured, for put() to take off.
    A fixed shift for every put (0, 0.7, then 1.0 cm in one day) was a guess at this number: cubes sat 0.2-0.6 cm
    out already, and with 1.0 more the third and fourth layers toppled outwards on release (P18, 2026-12-18)."""
    t = C.tip_for(c["x"], c["y"], yaw, 0.8); C.cmd(f"grip pos={C.GRIP_OPEN}")
    for z, speed, trims in ((7, C.FAST, 1), (HOLD_Z, C.SLOW, 4)):
        if tip(*t, C.TABLE_Z + z, yaw, lean, speed=speed, trims=trims, must=False)["result"] != "ok":
            log.append(("refused", z)); return None
    at = np.array([c["x"], c["y"]])
    if color and C.cmd("snap wrist=1", must=False)["result"] == "ok":
        log.append(("look", "grab_before_close"))
        f = in_fingers(color); log.append(("before_close", f)); wframe("0_before_close")
        if f["area"] < 8000 or not 200 <= f["cx"] <= 580 or not 270 <= f.get("cy", 0) <= 420:
            log.append(("not_between_fingers",)); tip(*t, C.TABLE_Z + 8, yaw, lean, must=False); return None
        m = C.look_wrist(color, (c["x"], c["y"]), C.TABLE_Z, list(send("state")["joints"].values()))
        if m and m[1] < 16:                                # the fit's error in pixels; the top camera's place otherwise
            q = m[0]; at = np.array([q["x"], q["y"]])
            turn = (q["th"] - yaw + 45) % 90 - 45; new = yaw + turn if abs(turn) > 4 else yaw
            log.append(("seen", round(q["x"], 2), round(q["y"], 2), "turn", round(turn, 1), "err", round(m[1], 1)))
            # Onto its middle, by where the arm really is, not where it was sent (it stops 0.2-0.35 cm short). The jaw
            # swings on a pivot: a cube held 0.4-0.5 cm out is squeezed outwards and shot 6 cm off the tower when let
            # go (3 of 4 such puts, 2026-12-18); held within 0.2 it stood every time.
            goal = C.tip_for(*at, new, 0.8); aim = goal.copy()
            if abs(turn) > 12:                             # turning around the cube shoved it away (38 deg, grip closed on nothing)
                if tip(*t, C.TABLE_Z + 6.5, yaw, lean, speed=C.FAST, must=False)["result"] == "ok" and \
                        tip(*goal, C.TABLE_Z + 6.5, new, lean, speed=C.FAST, must=False)["result"] == "ok" and \
                        tip(*goal, C.TABLE_Z + HOLD_Z, new, lean, speed=C.SLOW, trims=2, must=False)["result"] == "ok":
                    yaw, t = new, goal
            for k in range(3):
                miss = goal - np.array(send("state")["tip_cm"][:2])
                if (np.linalg.norm(miss) < 0.12 and new == yaw) or np.linalg.norm(aim + miss - t) > 2.5:
                    break
                aim = aim + miss if k or new == yaw else aim
                if tip(*aim, C.TABLE_Z + HOLD_Z, new, lean, speed=C.SLOW, trims=1, must=False)["result"] != "ok":
                    break
                yaw, t = new, aim
    r = C.cmd(f"grip soft={FIRM}"); h = r["tip_cm"][2] - C.TABLE_Z; log.append(("grip", r["gripper"]))
    if not C.HELD_MIN < r["gripper"] < C.DIAGONAL:
        C.cmd(f"grip pos={C.GRIP_OPEN + 2}")
        for z_l, ln in ((8, lean), (7, min(lean + 12, 30)), (5.5, lean)):     # out of reach here ended two towers (21:59, 22:03)
            if tip(*t, C.TABLE_Z + z_l, yaw, ln, must=False)["result"] == "ok":
                break
        return None
    u = C.unit(yaw); n = np.array([-u[1], u[0]]); n = n * np.sign(n @ radial(*at))     # outwards, along the fingers
    out = float((at - (np.array(r["tip_cm"][:2]) - C.HOLD * u)) @ n); log.append(("held_out", round(out, 2)))
    # P20: r["tip_cm"] after grip can sit slightly outside the original lean's reach at z=6.57 (5 crashes in a row).
    # Retry lift with slightly steeper lean (still keeping the cube secure) before failing.
    for z_l, ln in ((C.TABLE_Z + 7.5, lean), (C.TABLE_Z + 7.5, min(lean + 12, 30)), (C.TABLE_Z + 7.5, 30), (C.TABLE_Z + 5.5, lean)):
        if tip(r["tip_cm"][0], r["tip_cm"][1], z_l, yaw, ln, must=False)["result"] == "ok":
            break
    else:
        tip(*t, C.TABLE_Z + 4.5, yaw, lean, must=False)
    return h, float(np.clip(out, -1.2, 1.2))


LEVEL = [0]


DEBUG_FRAMES = os.environ.get("SO101_DEBUG_FRAMES") == "1"


def frame(name):
    """Photo of this step, to see afterwards which one upset the tower."""
    if not DEBUG_FRAMES:
        return
    C.cmd("snap top=1"); keep(C.OUT / "top.jpg", f"L{LEVEL[0] + 1}_{name}.jpg")


def wframe(name):
    """The wrist camera's view of this step: the top camera cannot see past the arm when placing."""
    if not DEBUG_FRAMES and not name.startswith(("0_before_close", "2_", "3_opened", "4_up")):
        return
    if C.cmd("snap wrist=1", must=False)["result"] == "ok":
        keep(C.OUT / "wrist.jpg", f"L{LEVEL[0] + 1}_{name}_wrist.jpg")


def keep(src, name):
    """A copy under steps/ (newest) and under steps/<task id>/ (kept, to look at afterwards)."""
    d = C.OUT / "steps" / ledger.run_id(); d.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, C.OUT / "steps" / name); shutil.copy(src, d / name)


def feel_down(t, z, yaw, lean):
    """Lower the held cube onto the one below: to the height the model gives, stopping sooner if it rests already.
    Returns how far above the model it stopped. The model is right: a yellow pressed onto purple three times met it
    0.1 cm above (2026-12-18). Moved and settled, a free arm ends 0.2-0.7 cm below the command; resting on
    something, within 0.1. The old test, 1.5 mm steps and "stopped following by 1.7 mm", reported contact at the
    second step in empty air, because the motors stick and do not follow steps that small: cubes were let go of
    0.5-1 cm up and stood or fell by luck. Whether it stands is judged after letting go (width_in_fingers)."""
    want = z + 1.5; tip(*t, want, yaw, lean, speed=25, trims=2); FELT.clear()
    while True:
        want -= 0.3; tip(*t, want, yaw, lean, speed=15, trims=1); here = send("state")["tip_cm"][2]; FELT.append(round(here - want, 2))
        if here < z + 0.12 or (here < z + 0.5 and here - want > -0.22) or want < z - 0.3:
            return round(here - z, 2)


FELT = []                                                  # here - want at each step of the last descent, for the log


def put(x, y, z, yaw, lean, travel, gap=0.25, need_touch=False, travel_lean=None, color=None, centre=None, under_z=0.0):
    """Lower the held cube's centre onto x, y and leave without touching it.
    `lean` MUST match the grab lean so the cube's bottom face stays parallel to the ground;
    `travel_lean` may be larger during the high transit over the tower."""
    tl = lean if travel_lean is None else travel_lean
    t = C.tip_for(x, y, yaw)
    here = np.array(send("state")["tip_cm"][:2], float); d = here - np.array(t[:2], float); n = np.linalg.norm(d)
    if n > 7 and tip(*(np.array(t[:2], float) + 5.0 * d / n), travel, yaw, tl, speed=45, trims=2, must=False)["result"] == "ok":
        frame("1_short"); tip_keep(*t[:2], travel, yaw, tl, 15)
    else:
        tip(*t, travel, yaw, tl, speed=45, trims=2)
    frame("1_above")
    if send("state")["gripper"] < C.HELD_MIN:              # lost while crossing over: do not poke the tower empty-handed
        return None
    touch = feel_down(t, z, yaw, lean); time.sleep(0.2); frame("2_lowered")
    wframe("2_lowered"); w0 = width_in_fingers(); moved = None
    # The whole error, once, before letting go: where the cube in the fingers is against the one below, both in the
    # wrist camera's frame. Held too far out, it slid off outwards: of the cubes whose middle was above line 312 in
    # this photo 5 of 6 fell, of those below nearly none (2026-12-18). Too far off: up a little, over, down again.
    if touch is not None and touch >= -0.25 and color and centre is not None:
        m = C.look_wrist(color, centre, under_z, list(send("state")["joints"].values()))
        if m and m[1] < 16:
            d = np.array([m[0]["x"], m[0]["y"]]) - np.array(centre); moved = [round(float(v_), 2) for v_ in (*d, m[1])]
            if 0.4 < np.linalg.norm(d) < 2.5:
                up = send("state")["tip_cm"][2] + 1.2; t2 = t - d
                if tip_keep(*t, up, yaw, lean, 20)["result"] == "ok" and tip_keep(*t2, up, yaw, lean, 20)["result"] == "ok":
                    t = t2; again = feel_down(t, z, yaw, lean); touch = again if again is not None else touch
                    moved.append("shifted"); wframe("2_shifted"); w0 = width_in_fingers()
    if need_touch and (touch is None or touch < -0.25):                       # nothing felt, or fell below expected top
        wframe("2_no_touch"); tip(*t, travel, yaw, tl, speed=25, trims=1, must=False)
        return dict(touch=None, held=True)
    z = send("state")["tip_cm"][2]; gap = 0.0
    if touch is not None:
        # A free arm hangs 0.35 cm below its command: ordered to where it is, it leans on the cube with its weight and
        # drops when the jaws open (0.7 cm at 21:56: the tower burst). Ordered 0.35 higher it carries itself.
        tip_keep(*t, z + 0.35, yaw, lean, 8); z = send("state")["tip_cm"][2]
    before = send("state")["tip_cm"][2]; C.let_go({}); drop = round(before - send("state")["tip_cm"][2], 2); frame("3_opened"); wframe("3_opened")
    fell = False; landed = log_w = None
    if color and need_touch:
        w1 = width_in_fingers(); fell = w1 < 175 or w1 < 0.78 * w0
        if fell:
            log_w = (w0, w1)
        elif centre is not None:                           # where it landed, from this same photo (nothing moves)
            m = C.look_wrist(color, centre, under_z, list(send("state")["joints"].values()))
            if m:
                d = np.array([m[0]["x"], m[0]["y"]]) - np.array(centre); rr = radial(*centre)
                landed = (round(float(d @ rr), 2), round(float(d @ np.array([-rr[1], rr[0]])), 2), round(m[1], 1))
    C.cmd("grip pos=34", must=False)
    # P18: lift straight up BEFORE pulling radially back so open jaws never drag or clip an overhanging cube.
    tip_keep(*t, max(z + 3.0, travel), yaw, lean, 18); wframe("4_up")
    back = t - 5.5 * np.array([t[0] - BASE_X, t[1]]) / np.hypot(t[0] - BASE_X, t[1])
    frame("4_back"); tip(*back, max(z + 3.0, travel), yaw, tl, speed=40, trims=1, must=False); frame("5_up")
    return dict(touch=touch, sprang=drop, fell=fell, landed=landed, held_off=moved, felt=list(FELT), **({'width': log_w} if log_w else {}))                                  # how far the arm sprang down on release: it was pressing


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



def radial(x, y):
    r = np.array([x - BASE_X, y]); return r / np.linalg.norm(r)


def square(c):
    """Of the four jaw directions that fit this cube, the one closest to square to the arm."""
    base = tangential(c["x"], c["y"])
    return min((c["th"] + 90 * k for k in range(4)), key=lambda a: abs((a - base + 180) % 360 - 180)) % 360


def measure_top(color, guess, z0, log):
    """Hover above a cube with the empty hand and read where it is with the wrist camera: (x, y, z0 of its
    underside, angle). None if not seen. The layer is taken as known (look() counts the hidden cubes): letting this
    photo correct it by one pressed one tower apart (read a layer low, fit error 15) and dropped a cube from a
    layer too high (error 13.5), both on 2026-12-18."""
    if send("state")["tip_cm"][2] < 9:
        C.ready()
    for back in (1.5, 3.0):
        yaw = tangential(*guess); t = C.tip_for(*guess, yaw, 0.3) - back * radial(*guess)
        if C.move(*t, z0 + 9, yaw, trims=2, must=False)["result"] != "ok":
            continue
        C.cmd("snap wrist=1")
        m = C.look_wrist(color, guess, z0, list(send("state")["joints"].values()))
        if m:
            p = m[0]; log.append(("wrist_top", color, round(p["x"], 2), round(p["y"], 2), "level", p["dlevel"], round(m[1], 1)))
            return p["x"], p["y"], z0 + p["dlevel"] * LAYER, p["th"]
    return None


LAST_PUT = {}
# Steps left out on purpose, to see whether they earn their time (SO101_SKIP=nip,stage): the owner
# watched the preparations and suspected some are redundant (2026-12-17).
SKIP = set(filter(None, os.environ.get("SO101_SKIP", "").split(",")))
def out_by(at, d):
    """(x, y) moved d cm away from the base."""
    r = np.array([at[0] - BASE_X, at[1]], float); return tuple(np.array(at, float) + d * r / np.linalg.norm(r))


ZH = dict(red="红", yellow="黄", green="绿", blue="蓝", purple="紫", pink="粉")


def place_on(color, c, at, z0, cubes, known=None):
    """Put a table cube down on whatever top is at `at`, whose upper face is at z0.
    Follows owner motion rules: no nip-to-calibrate, no separate wrist hover over the
    carried cube, and no post-place hover check (trust touch + release)."""
    t0 = time.time(); log = []; under = cubes.get("_under"); looks = 0
    if known:
        at, z0 = (known[0], known[1]), known[2]; log.append(("aim_at_own_put", round(known[0], 2), round(known[1], 2)))
    elif under:
        B.step(f"到{ZH.get(under, under)}正上方，用腕部相机量它的准确位置")
        looks += 1
        m = measure_top(under, at, z0 - LAYER, log)
        if not m:
            return False, f"could not see {under} from right above, so did not put {color} down (nothing moved)"
        at, z0 = (m[0], m[1]), m[2] + LAYER
    yaw = square(c); z = z0 + HOLD_Z; travel = max(z + (4.2 if z > 13.0 else 3.3 if z > 10 else 2.8), 9)
    lean, t_lean = common_lean(c, yaw, np.array(at), z, travel)
    if lean is None:
        return False, f"{color} cannot be picked and placed level there"
    log.append(("lean", lean, t_lean))
    t_pick = time.time()
    B.step(f"夹起{ZH.get(color, color)}（下探时用腕部相机核对）"); held = grab(c, yaw, lean, log, color)
    looks += sum(1 for e in log if isinstance(e, tuple) and e[:1] == ("look",))
    if held is None and not any(e[0] == "refused" for e in log if isinstance(e, tuple)):
        looks += 1
        m = measure_top(color, (c["x"], c["y"]), C.TABLE_Z, log)
        if m:
            c = {**c, "x": m[0], "y": m[1], "th": m[3] % 90}; yaw = square(c)
            lean, t_lean = common_lean(c, yaw, np.array(at), z, travel)
            if lean is None:
                return False, f"{color} cannot be picked and placed level there"
            B.step(f"刚才没夹好，重新量过，再夹一次{ZH.get(color, color)}")
            log.append(("again",)); held = grab(c, yaw, lean, log, color)
            looks += sum(1 for e in log if isinstance(e, tuple) and e[:1] == ("look",) and e not in log[:-2])
    pick_s = round(time.time() - t_pick, 2)
    if held is None:
        return False, f"could not pick up {color}: {log}"
    h, out = held
    if under:
        seen_bowl = C.look_top("bowl")
        if under in seen_bowl:
            u_lvl = cubes.get(under, {}).get("level", 0)
            dx, dy = READ_SHORT[min(u_lvl, len(READ_SHORT) - 1)]
            ux, uy = seen_bowl[under]["x"] + dx, seen_bowl[under]["y"] + dy
            if math.hypot(ux - at[0], uy - at[1]) > (7.5 + 1.5 * u_lvl if u_lvl >= 1 else 4.5):
                C.ready(); C.place("table", {k: v for k, v in cubes.items() if not k.startswith("_")}, 90, {}, held=color)
                return False, f"tower collapsed: {under} seen off-target in bowl at ({ux:.1f}, {uy:.1f})"
    here = send("state")["tip_cm"]

    def set_down(why):
        C.ready(); C.place("table", {k: v for k, v in cubes.items() if not k.startswith("_")}, 90, {}, held=color)
        return False, why + f" (put {color} back on the table)"
    if tip(here[0], here[1], travel, yaw, t_lean, speed=30, must=False)["result"] != "ok":
        r = math.hypot(at[0] - BASE_X, at[1]); a0 = math.atan2(at[1], at[0] - BASE_X)
        towards = 1 if math.atan2(c["y"], c["x"] - BASE_X) > a0 else -1
        ways = [(BASE_X + r * math.cos(a0 + sg * 2 * math.asin(d / (2 * r))), r * math.sin(a0 + sg * 2 * math.asin(d / (2 * r))))
                for sg in (towards, -towards) for d in (10, 13, 16) if d < 2 * r]
        ways = [w for w in ways if reachable(*w, (travel,), tangential(*w), t_lean)]
        if not ways or tip(*ways[0], travel, tangential(*ways[0]), t_lean, must=False)["result"] != "ok":
            return set_down("cannot climb that high from where the cube was, nor beside the target")
        log.append(("climbed_at", round(ways[0][0], 1), round(ways[0][1], 1)))
    t_put = time.time()
    LAST_PUT.clear(); LAST_PUT.update(x=float(at[0]), y=float(at[1]), z0=float(z0) + LAYER)
    B.step(f"把{ZH.get(color, color)}放到{ZH.get(under, under) if under else '目标'}上")
    done = put(*out_by(at, -out), z0 + h, tangential(*at), lean, travel, need_touch=True, travel_lean=t_lean, color=color, centre=at, under_z=z0)
    if done is None:
        return False, f"dropped {color} in transit {log}"
    if done and done.get("held") and under:
        log.append(("no_touch", round(float(at[0]), 2), round(float(at[1]), 2)))
        tip(20, -4, min(travel, 14), tangential(20, -4), t_lean, must=False)
        looks += 1
        m = measure_top(under, at, z0 - LAYER, log)
        # Only the same height, seen again: a layer lower would press the cube into the tower. It stands or it does not.
        if m and abs(m[2] + LAYER - z0) < 1:
            at = (m[0], m[1])
            done = put(*out_by(at, -out), z0 + h, tangential(*at), lean, travel, need_touch=True, travel_lean=t_lean, color=color, centre=at, under_z=z0)
    if done is None:
        return False, f"dropped {color} in transit {log}"
    if done and done.get("held"):
        log.append(("no_touch_again",)); C.ready(); C.place("table", {k: v for k, v in cubes.items() if not k.startswith("_")}, 90, {}, held=color)
        return False, f"felt nothing where {under or 'the target'} should be, so put {color} back on the table {log}"
    if done and done.get("fell"):
        LAST_PUT.clear()
        return False, f"cube {color} fell off {under or 'target'} on release {log + [done]}"
    put_s = round(time.time() - t_put, 2)
    LAST_PUT["on_top"] = True
    if done.get("landed"):
        LAST_PUT["landed_out"], LAST_PUT["landed_side"], LAST_PUT["landed_err"] = done["landed"]
    LAST_PUT["looks"] = looks
    LAST_PUT["phase_s"] = {"pick_s": pick_s, "put_s": put_s, "total_s": round(time.time() - t0, 2)}
    return True, f"placed on {under or 'target'} (touch confirmed) {log + [done]}"
