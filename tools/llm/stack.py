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
LAYER = C.LAYER         # real height of a cube. The fitted C.SIZE is a little small: used here, at layer 3 the
                        # cube touched early, the arm pressed on and sprang down 7 mm on release
LEANS = (5, 10, 15, 20, 25, 30, 35, 40)


HOLD_Z = 0.51 * LAYER   # finger tips this far above the cube's underside. At 0.7 the cube's weight sits above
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
    """Pick a table cube up; returns the tip height above the table while held. Uses the wrist
    camera on the way down before closing: refuses to close if not between the fingers, and
    aligns the wrist if tilt exceeds 8 deg (F5/F13/F21)."""
    t = C.tip_for(c["x"], c["y"], yaw, 0.8); C.cmd(f"grip pos={C.GRIP_OPEN}")
    for z, speed, trims in ((7, C.FAST, 1), (HOLD_Z, C.SLOW, 4)):
        if tip(*t, C.TABLE_Z + z, yaw, lean, speed=speed, trims=trims, must=False)["result"] != "ok":
            log.append(("refused", z)); return None
    if color and C.cmd("snap wrist=1", must=False)["result"] == "ok":
        log.append(("look", "grab_before_close"))
        f = in_fingers(color); log.append(("before_close", f)); wframe("0_before_close")
        if f["area"] < 8000 or not 200 <= f["cx"] <= 580 or not 270 <= f.get("cy", 0) <= 420:
            log.append(("not_between_fingers",)); tip(*t, C.TABLE_Z + 8, yaw, lean, must=False); return None
        if abs(f.get("tilt", 0)) > 8:
            yaw_aligned = (yaw - f["tilt"]) % 360
            t_aligned = C.tip_for(c["x"], c["y"], yaw_aligned, 0.8)
            if tip(*t_aligned, C.TABLE_Z + HOLD_Z, yaw_aligned, lean, speed=C.SLOW, trims=2, must=False)["result"] == "ok":
                log.append(("aligned_tilt", f["tilt"], round(yaw_aligned, 1)))
                yaw, t = yaw_aligned, t_aligned
                if C.cmd("snap wrist=1", must=False)["result"] == "ok":
                    f = in_fingers(color)
        if abs(f.get("cy", 345) - 345) > 15 or abs(f.get("cx", 400) - 400) > 15:
            joints = list(send("state")["joints"].values())
            T = C.kin.forward_kinematics(np.array(joints[:5]))
            p_cube = g.unproject_wrist((f["cx"], f["cy"]), C.TABLE_Z + C.SIZE / 2, C.CAM["wrist"], T)[:2]
            p_mid = g.unproject_wrist((400, 345), C.TABLE_Z + C.SIZE / 2, C.CAM["wrist"], T)[:2] - (C.HOLD - 1.74) * C.unit(yaw)   # (400, 345): a 3.42 cm cube
            delta = p_cube - p_mid
            n_d = float(np.linalg.norm(delta))
            if 0.25 < n_d < 1.6:
                if n_d > 0.9:
                    delta = delta * (0.9 / n_d)
                t_adj = t + delta
                if tip(*t_adj, C.TABLE_Z + HOLD_Z, yaw, lean, speed=C.SLOW, trims=2, must=False)["result"] == "ok":
                    log.append(("centered_xy", f["cx"], f["cy"], [round(float(delta[0]), 2), round(float(delta[1]), 2)]))
                    t = t_adj
    r = C.close_on(FIRM); h = r["tip_cm"][2] - C.TABLE_Z; log.append(("grip", r["gripper"]))
    if not C.HELD_MIN < r["gripper"] < C.DIAGONAL or r["load"] < C.HOLDS:
        C.cmd(f"grip pos={C.GRIP_OPEN + 2}"); tip(*t, C.TABLE_Z + 8, yaw, lean); return None
    # P20: r["tip_cm"] after grip can sit slightly outside the original lean's reach at z=6.57 (5 crashes in a row).
    # Retry lift with slightly steeper lean (still keeping the cube secure) before failing.
    for z_l, ln in ((C.TABLE_Z + 7.5, lean), (C.TABLE_Z + 7.5, min(lean + 12, 30)), (C.TABLE_Z + 7.5, 30), (C.TABLE_Z + 5.5, lean)):
        if tip(r["tip_cm"][0], r["tip_cm"][1], z_l, yaw, ln, must=False)["result"] == "ok":
            break
    else:
        tip(*t, C.TABLE_Z + 7.5, yaw, lean)
    return h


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


def put(x, y, z, yaw, lean, travel, gap=0.25, need_touch=False, travel_lean=None, color=None):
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
    wframe("2_lowered")     # was it on top before opening? 15:55 by 3_opened it was beside yellow (P13)
    if need_touch and (touch is None or touch < -0.25):                       # nothing felt, or fell below expected top
        wframe("2_no_touch"); tip(*t, travel, yaw, tl, speed=25, trims=1, must=False)
        return dict(touch=None, held=True)
    z = send("state")["tip_cm"][2]; gap = 0.0
    if touch is not None:
        tip_keep(*t, z + 0.05, yaw, lean, 8); z = send("state")["tip_cm"][2]
    before = send("state")["tip_cm"][2]; C.let_go({}); drop = round(before - send("state")["tip_cm"][2], 2); frame("3_opened"); wframe("3_opened")
    fell = False
    if color and need_touch:
        f_rel = in_fingers(color)
        if f_rel.get("area", 0) < 5000 or f_rel.get("cy", 0) < 180:
            fell = True
    C.cmd("grip pos=37", must=False)
    # P18: lift straight up BEFORE pulling radially back so open jaws never drag or clip an overhanging cube.
    tip_keep(*t, max(z + 3.0, travel), yaw, lean, 18); wframe("4_up")
    back = t - 5.5 * np.array([t[0] - BASE_X, t[1]]) / np.hypot(t[0] - BASE_X, t[1])
    frame("4_back"); tip(*back, max(z + 3.0, travel), yaw, tl, speed=40, trims=1, must=False); frame("5_up")
    return dict(touch=touch, sprang=drop, fell=fell)                                  # how far the arm sprang down on release: it was pressing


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
# Measured with 3.42 cm cubes; scaled by height for the ones in use.
READ_SHORT = [(dx * LAYER / 3.42, dy * LAYER / 3.42) for dx, dy in ((0, 0), (0.7, 0.1), (2.4, 0.1), (3.8, 1.2), (4.4, 1.2), (6.3, 2.0))]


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


from palette import ZH  # noqa: E402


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
    lean, t_lean = common_lean(c, yaw, np.array(out_by(at, PUT_OUT)), z, travel)
    if lean is None:
        return False, f"{color} cannot be picked and placed level there"
    log.append(("lean", lean, t_lean))
    t_pick = time.time()
    B.step(f"夹起{ZH.get(color, color)}（下探时用腕部相机核对）"); h = grab(c, yaw, lean, log, color)
    looks += sum(1 for e in log if isinstance(e, tuple) and e[:1] == ("look",))
    if h is None and not any(e[0] == "refused" for e in log if isinstance(e, tuple)):
        looks += 1
        m = measure_top(color, (c["x"], c["y"]), C.TABLE_Z, log)
        if m:
            c = {**c, "x": m[0], "y": m[1], "th": m[3] % 90}; yaw = square(c)
            lean, t_lean = common_lean(c, yaw, np.array(out_by(at, PUT_OUT)), z, travel)
            if lean is None:
                return False, f"{color} cannot be picked and placed level there"
            B.step(f"刚才没夹好，重新量过，再夹一次{ZH.get(color, color)}")
            log.append(("again",)); h = grab(c, yaw, lean, log, color)
            looks += sum(1 for e in log if isinstance(e, tuple) and e[:1] == ("look",) and e not in log[:-2])
    pick_s = round(time.time() - t_pick, 2)
    if h is None:
        return False, f"could not pick up {color}: {log}"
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
    # P18 / Wrist Offset Analyst (1218_183435_8c6e vs 1218_184436_5e12, perspective-corrected):
    # shift=0.0 was -1.0..-1.7 cm short, shift=0.7 was still -0.4..-1.1 cm short. Apply PUT_OUT (1.0 cm) in bowl too.
    shift = PUT_OUT
    B.step(f"把{ZH.get(color, color)}放到{ZH.get(under, under) if under else '目标'}上")
    done = put(*out_by(at, shift), z0 + h, tangential(*at), lean, travel, need_touch=True, travel_lean=t_lean, color=color)
    if done is None:
        return False, f"dropped {color} in transit {log}"
    if done and done.get("held") and under:
        log.append(("no_touch", round(float(at[0]), 2), round(float(at[1]), 2)))
        tip(20, -4, min(travel, 14), tangential(20, -4), t_lean, must=False)
        looks += 1
        m = measure_top(under, at, z0 - LAYER, log)
        if m:
            at, z0 = (m[0], m[1]), m[2] + LAYER
            done = put(*out_by(at, shift), z0 + h, tangential(*at), lean, travel, need_touch=True, travel_lean=t_lean, color=color)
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
    LAST_PUT["looks"] = looks
    LAST_PUT["phase_s"] = {"pick_s": pick_s, "put_s": put_s, "total_s": round(time.time() - t0, 2)}
    return True, f"placed on {under or 'target'} (touch confirmed) {log + [done]}"
