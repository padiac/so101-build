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
from so101_kinematics import RobotKinematics  # noqa: E402

OUT = HERE.parents[1] / "figures" / "llm"
kin = RobotKinematics()
CAM = g.load()
SIZE, TABLE_Z, BOWL_Z = CAM["size"], CAM["table_z"], CAM["bowl_z"]
BOWL = np.array([25.5, 7.8]); BOWL_R = 11.5                # centre and reach of the rim, cm
TABLE_SLOTS = [(21, -15.5), (26, -9.5), (31, -9.5), (26, -15.5), (30.5, -15), (21, -9.5)]   # the last one is hidden by the parked arm
BOWL_SLOTS = [tuple(BOWL + 5.2 * np.array([math.cos(a), math.sin(a)])) for a in np.radians(range(0, 360, 60))] + [tuple(BOWL)]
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


def pick(color, cubes, yaw, log):
    """True if the cube is in the gripper, held clear of everything."""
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
    close = bool(c.get("level") or c["x"] > 29 or color == "pink" or c.get("score", 1) < 0.85)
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
    return r["gripper"] > HELD_MIN


def place(where, cubes, yaw, log):
    """Set the held cube on the free spot farthest from the others. Returns its new pose."""
    slots = TABLE_SLOTS if where == "table" else BOWL_SLOTS; z0 = TABLE_Z if where == "table" else BOWL_Z
    there = [np.array([p["x"], p["y"]]) for p in cubes.values() if p["where"] == where]
    order = sorted(slots, key=lambda s: -min([np.linalg.norm(q - s) for q in there] + [12]))
    if where == "table" and order[0] == TABLE_SLOTS[-1]:
        order = order[1:] + order[:1]
    for s in order:
        yaw = 90 if where == "table" else 90
        t = tip_for(*s, yaw)
        if move(*t, 12, yaw, must=False)["result"] != "ok":
            continue
        if WRIST["ok"] and occupied(s, z0):                # the top camera's list missed one: on 2026-12-15 a cube was
            log.setdefault("slot_taken", []).append(s)     # set down on another and knocked it off the table
            continue
        if move(*t, z0 + DROP[where], yaw, speed=40, trims=2, must=False)["result"] != "ok":
            continue
        let_go(log); r = move(*t, 11, yaw, must=False)
        return dict(x=float(s[0]), y=float(s[1]), th=yaw % 90, where=where)
    if where == "table":                                   # every usual spot taken or unreachable: any free patch
        there = [np.array([p["x"], p["y"]]) for p in cubes.values() if p["where"] == "table"]
        grid = sorted([(x, y) for x in range(17, 33, 2) for y in range(-18, -6, 2)],
                      key=lambda s: -min([np.linalg.norm(q - s) for q in there] + [12]))
        for s in grid[:6]:
            t = tip_for(*s, 90)
            if move(*t, 12, 90, must=False)["result"] == "ok" and not (WRIST["ok"] and occupied(s, z0)) and \
                    move(*t, z0 + DROP[where], 90, speed=40, trims=2, must=False)["result"] == "ok":
                let_go(log); move(*t, 11, 90, must=False); return dict(x=float(s[0]), y=float(s[1]), th=0.0, where=where)
    raise ArmError("no reachable free spot")


def occupied(spot, z0, clear=3.3):
    """Does the wrist camera, from above the spot, see a cube within `clear` cm of it?"""
    if cmd("snap wrist=1", must=False)["result"] != "ok":
        return False
    im = cv2.imread(str(OUT / "wrist.jpg")); T = kin.forward_kinematics(np.array(list(send("state")["joints"].values())[:5]))
    for c in v.COLORS:
        for h in v.hulls(im, c, 1500)[:3]:
            x, y = g.unproject_wrist(v.centroid(h), z0 + SIZE / 2, CAM["wrist"], T)
            if math.hypot(x - spot[0], y - spot[1]) < clear:
                return True
    return False


def ready():
    s = send("state")["joints"]
    if s["shoulder_lift"] < -60:
        cmd("joints shoulder_lift=-40 elbow_flex=60 wrist_flex=80 speed=50")
    move(*READY)


EXPECTED = [c for c in v.COLORS]            # cubes on the desk; drop one here if it is put away
ASIDE = (16, 12, 14, 90)                                   # arm over the left side: the table is in view


def scan(full=False):
    """Every cube. From the rest pose the arm hides only a corner of the table, so one
    photo taken there usually finds them all and nothing moves. Only when a colour is
    missing does the arm swing out of the way twice (bowl uncovered, then table)."""
    if not full:
        s = send("state")
        if s["tip_cm"][2] < 1.5 and abs(s["joints"]["shoulder_pan"] - 20) < 4:      # parked
            cubes = look_top(); img = cv2.imread(str(OUT / "top.jpg"))
            if len(cubes) == len(EXPECTED):
                return cubes, img
    ready(); cubes = look_top("bowl"); img = cv2.imread(str(OUT / "top.jpg"))
    move(*ASIDE, must=False); cubes.update({c: p for c, p in look_top("table").items() if c not in cubes or p["score"] > cubes[c]["score"]})
    both = cv2.imread(str(OUT / "top.jpg")); both[:, :470] = img[:, :470]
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
            cubes[color] = place(dst, cubes, yaw, e)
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
