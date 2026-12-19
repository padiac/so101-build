r"""The arm's skills, one command each, for a language model to call.

    bot look                     what is where; also writes figures/llm/look.jpg
    bot move red table           take red out of the bowl (or off a stack) onto the table
    bot move red bowl            put red into the bowl
    bot move red at:25.5,9.5     put red down at that point (cm), in the bowl or on the table
    bot move red on:blue         put red on top of blue (blue may itself be on a stack); towers are built in the bowl, so a blue on the table is carried there first
    bot stack blue,red,green     build a tower in the bowl from table cubes, bottom first
    bot spread                   push the cubes in the bowl apart
    bot home                     park the arm

Every command prints one JSON object: ok, what happened, and the scene after it.
arm_server.py must be running. Only one command at a time (a lock file enforces it).
"""
import json
import math
import os
import re
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import cubes as C  # noqa: E402
import stack as S  # noqa: E402
from arm import send  # noqa: E402
import ledger  # noqa: E402
import board  # noqa: E402
import preflight  # noqa: E402
from clip import Clip  # noqa: E402

LOCK = HERE / "tool.lock"
C.WRIST["ok"] = True


def scene(cubes):
    return {c: {"where": p["where"], "x": round(p["x"], 1), "y": round(p["y"], 1), **({"level": p["level"]} if p.get("level") else {})}
            for c, p in sorted(cubes.items())}


SEEN = HERE.parents[1] / "figures" / "llm" / "seen.json"
PUT = HERE.parents[1] / "figures" / "llm" / "own_puts.json"
NEAR_BASE = 20.0        # cm from the base: closer than this, the stacking grip missed (P8)     # where the arm itself put cubes on others


def good_grab(x, y, margin=0.0):
    """Where the stacking grip has worked. It leans in from above and trusts one wrist photo for the
    cube's angle; at the table's corners and by the base that photo fitted badly (error 8.8 against 1-2)
    and the fingers closed on an edge or on nothing: (31.2,-15.6), (28.3,-13.2), (27.2,-17.6), (26.0,-17.0),
    (16.5,-16.4) all missed on 2026-12-16; the hits came from x 23-29, y -6 to -13. A cube elsewhere is first
    carried in with the ordinary grip, which looks closer and corrects itself (it did not miss that night)."""
    # x from 25.5, not 23: below that the parked arm hides the table (P7), and a cube carried there was
    # found only roughly by the wrist camera, 8 cm off, and the grab went to the wrong place (23:18).
    # Not against the bowl's rim either: there one open finger lands on the rim (owner, 2026-12-17 19:15).
    return 25.5 + margin <= x <= 29.5 - margin and -12.5 + margin <= y <= -5.5 - margin and \
        math.hypot(x - C.BOWL[0], y - C.BOWL[1]) >= C.RIM_CLEAR + margin


def own_puts():
    try:
        return json.loads(PUT.read_text())
    except (OSError, ValueError):
        return {}


def in_the_way(x, y, cubes, skip=()):
    """A tower the arm itself built on the table that stands beside the path from the base to (x, y):
    reaching past one, the forearm swept its top cube off (2026-12-16 19:18, ISSUES.md P10)."""
    for c, k in own_puts().items():
        p = cubes.get(c)
        if c in skip or p is None or math.hypot(p["x"] - k["x"], p["y"] - k["y"]) > 3.5:
            continue                                       # no longer standing where it was put
        a = np.array([S.BASE_X, 0.0]); b = np.array([x, y]) - a; q = np.array([k["x"], k["y"]]) - a
        s = float(np.clip(q @ b / (b @ b), 0, 1.2))
        if np.linalg.norm(q - s * b) < 6.0 and np.linalg.norm(q) < np.linalg.norm(b) + 2.5:
            return c
    return None


def forget_put(color):
    d = own_puts()
    if d.pop(color, None) is not None:
        PUT.write_text(json.dumps(d))


def recent():
    """The scene the previous command ended with, if nothing has moved since (two minutes at most)."""
    try:
        d = json.loads(SEEN.read_text())
        if time.time() - d["t"] < 120 and np.allclose(d["joints"], list(send("state")["joints"].values()), atol=1.5):
            return {c: {**p, "px": p.get("px")} for c, p in d["cubes"].items()}
    except (OSError, ValueError, KeyError):
        pass
    return look()


def side_effects(before, after, color=None, dest=None):
    """What happened besides what was asked: other cubes bumped or gone from sight, the moved one
    landing on another cube without being told to. Logged even when the task does not care."""
    out = []
    for c, p in before.items():
        if c.startswith("_"):
            continue
        q = after.get(c)
        if q is None:
            if dest != f"on:{c}":                          # covered by the cube put on it: as asked
                out.append(f"{c} out of sight")
        elif c != color:
            d = math.hypot(q["x"] - p["x"], q["y"] - p["y"])
            if d > 1.0 or q["where"] != p["where"]:        # the top camera repeats within 0.5 cm
                out.append(f"{c} bumped {d:.1f} cm" + (f" ({p['where']} -> {q['where']})" if q["where"] != p["where"] else ""))
    m = after.get(color) if color else None
    if m and m.get("level") and not str(dest).startswith("on:"):
        out.append(f"{color} landed on another cube (level {m['level']})")
    for c, q in after.items():
        if c not in before and not c.startswith("_"):
            out.append(f"{c} came into sight")
    return out


def look():
    """Both sides in view, plus which cubes stand on others."""
    cubes, img = C.scan()
    # A cube on top of another shows a bigger upper face, and the top camera reads it
    # short of where it is; per layer the difference is known (stack.READ_SHORT).
    im = img; levels = {}                                 # the bowl half comes from the photo with the bowl in view
    for c, p in cubes.items():
        if p["where"] != "bowl":                           # on the far table the sizes misled it (2026-12-15): flat
            continue                                       # cubes came out as stacked
        best = None
        quads = [q for q, s in C.v.top_faces(im, c) if s > 0.85 and np.hypot(*(q.mean(0) - p["px"])) < 60]
        if not quads:
            continue
        size = S.side_px(quads[0])
        for k in range(0, 6):
            err = abs(size - S.face_px(p["x"], p["y"], k))
            if best is None or err < best[0]:
                best = (err, k)
        if best[1] > 0 and p["where"] == "bowl":
            q = S.top_of(c, best[1], (p["x"] + S.READ_SHORT[best[1]][0], p["y"] + S.READ_SHORT[best[1]][1]), shot=im)
            best = (*best, q if q is not None else (p["x"], p["y"]))
        if best and best[1] > 0:
            p["level"] = best[1]
            if len(best) > 2:
                p["x"], p["y"] = best[2][0], best[2][1]       # +-1: the wrist camera settles it before a grasp
    # Two colours read at one spot on the table are one cube: cubes are 3.4 cm wide. 2026-12-17 16:24 blue on the
    # table was read as purple too, 0.9 cm from blue; purple then counted as off the tower, the record of yellow on
    # purple was dropped, the grab went for yellow's misread place and knocked the tower over. Drop the one the
    # arm's own record buries under another cube, else the weaker read.
    buried = {k.get("on") for k in own_puts().values()}
    flat = [c for c in cubes if not c.startswith("_") and cubes[c]["where"] == "table"]
    for a in flat:
        for b in flat:
            if a < b and a in cubes and b in cubes and math.hypot(cubes[a]["x"] - cubes[b]["x"], cubes[a]["y"] - cubes[b]["y"]) < 2.0:
                drop = a if a in buried and b not in buried else b if b in buried and a not in buried else \
                    min((a, b), key=lambda c: cubes[c].get("score", 1))
                print(f"look: {a} and {b} read at one spot; dropping {drop}", file=sys.stderr); cubes.pop(drop)
    # The top camera does not tell layers on the table, so a cube put on another there read as flat and
    # "move it table" did nothing (2026-12-16). The arm's own record says what it put on what: trust it while
    # the cube still stands where it was put and the one under it is not seen anywhere else.
    # People move cubes too. All six exist, so the ones not in sight are under the one tower in the bowl: that many
    # layers stand below its top. When the arm's record says otherwise, somebody rebuilt it: drop the records.
    # 2026-12-18 21:24 the owner stacked green, purple, yellow by hand; the record still had yellow on the second
    # layer, blue was carried in a layer too low and knocked it off.
    tall = [c for c, p in cubes.items() if not c.startswith("_") and p["where"] == "bowl" and p.get("level", 0) >= 1]
    unseen = [c for c in C.v.COLORS if c not in cubes]
    if not tall and unseen:                                # its size read flat: but a hidden cube was last seen right there
        try:
            last = json.loads(LAST.read_text())
        except (OSError, ValueError):
            last = {}
        spots = [last[c] for c in unseen if last.get(c, {}).get("where") == "bowl"]
        near = sorted((min(math.hypot(p["x"] - q["x"], p["y"] - q["y"]) for q in spots), c) for c, p in cubes.items()
                      if spots and not c.startswith("_") and p["where"] == "bowl")
        if near and near[0][0] < 3.0:
            tall = [near[0][1]]; cubes[tall[0]]["level"] = len(unseen)
    if len(tall) == 1 and unseen and abs(cubes[tall[0]]["level"] - len(unseen)) <= 1:
        under, k = set(), tall[0]; rec = own_puts()
        while rec.get(k, {}).get("on") and len(under) < 6:
            k = rec[k]["on"]; under.add(k)
        cubes[tall[0]]["level"] = len(unseen)
        if under != set(unseen):
            for c in list(rec):
                forget_put(c)
    puts = own_puts()
    def put_level(c, depth=0):
        k = puts.get(c)
        if not k or depth > 6 or k.get("on") in (None, c):
            return 0
        return 1 + put_level(k["on"], depth + 1)
    # In the bowl too: on a four-high tower the top camera read blue a layer too high and 5 cm out, so the
    # wrist looked in the wrong place and the fifth cube was not put down (2026-12-16). The read drifts out
    # about 1.7 cm a layer, so how far off the record may be grows with the height.
    for c, p in sorted(cubes.items(), key=lambda cp: -put_level(cp[0])):   # from the top of a stack down
        k = puts.get(c); n = put_level(c)
        if not k or c.startswith("_") or c not in cubes:
            continue
        # The stack came apart: the cube it was put on is in plain sight, away from where this one was put on it.
        # Believe the camera and drop the record: 2026-12-17 03:24 a fallen purple still counted as standing on
        # green and blocked the clean-up. But on a four-high tower the top camera sees the side of the cube below
        # the top one and reports it as seen, right where it should be, while the top one reads a layer too high
        # and 8 cm out (look.jpg 2026-12-17 14:16, the tower standing). Measure from where it was put, not from the
        # misread top: there the one below is covered, and the record stands.
        u = k.get("on")
        if u in cubes:
            # Where the one below is: its own record when it was put there too and reads near it. Its side seen
            # from above reads out like any raised cube (yellow, level 2, 2026-12-17 15:19): measured raw, the
            # four-high tower that had just been checked counted as fallen, and the take-down looped 36 times.
            q = cubes[u]; ku = puts.get(u); nu = put_level(u)
            if ku and nu and math.hypot(ku["x"] - q["x"], ku["y"] - q["y"]) < 3.5 + 1.8 * nu:
                q = ku
            if math.hypot(q["x"] - k["x"], q["y"] - k["y"]) > 2.5 or not p.get("level"):
                forget_put(c); puts.pop(c, None); continue
            cubes.pop(u)                                   # its side seen below the top one: covered (remember() says so)
        if p["where"] in ("table", "bowl") and n and math.hypot(k["x"] - p["x"], k["y"] - p["y"]) < 3.5 + 1.8 * n + 6.0 * (n >= 3):
            p["level"] = n
            p["x"], p["y"] = k["x"], k["y"]                # the top camera reads a raised cube ~2 cm out; the close
                                                            # look missed it from there and the grab hit the tower
    trust_memory(cubes); covered = {}; under = remember(cubes)
    for c, o in under.items():
        top, depth = o, 1                                  # the visible cube at the top of its stack, and how far down
        while top in under and depth < 6:
            top, depth = under[top], depth + 1
        try:
            q = cubes[top]                             # the whole body under the visible top is searched
            covered[c] = {"under": o, "seen": seen_under(img, c, q)}
        except Exception as e:                             # a check that fails must not cost the look
            covered[c] = {"under": o, "seen": None, "error": str(e)[:80]}
    annotate(img, cubes); C.safe_home()
    objs = C.look_objects(cubes)
    keep = {c: {k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in p.items() if k in ("x", "y", "th", "where", "level", "px", "score")} for c, p in cubes.items()}
    SEEN.write_text(json.dumps({"t": time.time(), "joints": list(send("state")["joints"].values()), "cubes": keep, "covered": covered, "objects": objs}))
    return cubes


LAST = HERE.parents[1] / "figures" / "llm" / "last_seen.json"


def trust_memory(cubes):
    """A cube the arm itself buried, yet reported somewhere else by the wrist camera alone (score <= 0.5):
    the wrist misread a neighbour (purple under yellow came out as the blue by the base, 2026-12-17)."""
    puts = own_puts()
    for c, k in puts.items():
        u = k.get("on")
        if u in cubes and cubes[u].get("score", 1) <= 0.5 and c in cubes and cubes[c]["where"] == "bowl":
            del cubes[u]


def remember(cubes):
    """Where every cube was last seen, and which unseen ones are covered: {colour: the cube on top}.
    Three times on 2026-12-16 the panel asked the owner to find a cube the arm itself had just buried
    under another (blue under yellow, green under a tower twice): the record of its own puts was missing
    whenever a put was reported failed, or a cube landed somewhere by accident. A cube that vanished where
    another one now stands is under it, whoever put it there. (Raised cubes read ~1.7 cm a layer outwards.)"""
    try:
        last = json.loads(LAST.read_text())
    except (OSError, ValueError):
        last = {}
    puts = own_puts(); covered = {}; now = time.time()
    for c, k in puts.items():                              # the arm's own record first, down the whole stack
        if now - k.get("t", 0) > 600:
            continue
        while c in cubes or c in covered:
            u = puts.get(c, {}).get("on")
            if not u or u in cubes or u in covered:
                break
            covered[u] = c; c = u
    for c, q in last.items():
        if c in cubes or c in covered or now - q.get("t", 0) > 300:
            continue
        # Only a cube that stands a layer up can have one under it: a cube lying on the table covers nothing.
        # (2026-12-17 the arm had just put purple down on the table where yellow had been, and this said
        # yellow was under purple; yellow was leaning on the bowl's rim. The owner had called this rule
        # a guess, not memory; it is the last resort now, after the arm's own record.)
        near = [(math.hypot(p["x"] - q["x"], p["y"] - q["y"]), o) for o, p in cubes.items()
                if not o.startswith("_") and p.get("level", 0) >= 1
                and math.hypot(p["x"] - q["x"], p["y"] - q["y"]) < 3.5 + 1.8 * p["level"]]
        if near:
            covered[c] = min(near)[1]
    for c, p in cubes.items():
        if not c.startswith("_"):
            last[c] = {"x": float(p["x"]), "y": float(p["y"]), "where": p["where"], "level": int(p.get("level", 0)), "t": now}
    LAST.write_text(json.dumps(last))
    return covered


SIDE_HUE = {"red": [(0, 7), (166, 180)], "yellow": [(15, 33)], "green": [(48, 95)], "blue": [(102, 115)],
            "purple": [(116, 152)], "pink": [(160, 175)]}


def seen_under(img, color, top):
    """Memory says `color` is in the stack under the visible cube `top`: look for it in the top photo, on
    the tower's body below the top face, where the owner sees the edges of the lower layers by eye.
    The column is placed by the camera model but shifted onto where the top face was actually seen (the
    model alone put it a cube off). Sides are in shade, so hue only, with low saturation and value floors.
    Pixels of that colour on the body; 2026-12-16 three-high tower: green 163, purple 453, red/blue/pink 0."""
    if top.get("px") is None:
        return None
    g, cam = C.g, C.CAM["top"]; base = C.BOWL_Z if top["where"] == "bowl" else C.TABLE_Z; n = max(top.get("level", 1), 1)
    def proj(z0, z1):
        return g.project(np.vstack([g.cube_corners(top["x"], top["y"], top.get("th", 0), C.SIZE, base + z * S.LAYER)[:4]
                                    for z in (z0, z1)]), **cam)
    d = np.array(top["px"], float) - g.project(g.cube_corners(top["x"], top["y"], top.get("th", 0), C.SIZE,
                                                              base + n * S.LAYER)[4:], **cam).mean(0)
    body = np.zeros(img.shape[:2], np.uint8); face = np.zeros_like(body)
    cv2.fillConvexPoly(body, cv2.convexHull((proj(0, n + 1) + d).astype(np.int32)), 255)
    cv2.fillConvexPoly(face, cv2.convexHull((proj(n, n + 1) + d).astype(np.int32)), 255)
    reg = (cv2.dilate(body, np.ones((15, 15), np.uint8)) > 0) & (face == 0)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV); hue = np.zeros(reg.shape, bool)
    for a, b in SIDE_HUE[color]:
        hue |= (hsv[..., 0] >= a) & (hsv[..., 0] <= b)
    hue &= (hsv[..., 1] >= 40) & (hsv[..., 2] >= 30)
    hue = cv2.morphologyEx(hue.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    return int((hue & reg).sum())


SEEN_UNDER = 60         # pixels of the colour on the tower body to count as seen


def annotate(img, cubes):
    for c, p in cubes.items():
        u = p.get("px")
        if u:
            cv2.putText(img, f"{c}{' L' + str(p['level'] + 1) if p.get('level') else ''}", (int(u[0]) - 20, int(u[1]) - 22), 0, 0.5, (0, 255, 255), 2)
    cv2.imwrite(str(C.OUT / "look.jpg"), img)


def _refresh_after_move(cubes, color, dest, placed=None):
    """Update the scene without parking or doing a full look(): while the arm is over the
    bowl, the top camera sees the table unobstructed (and vice versa)."""
    after = {k: dict(v) for k, v in cubes.items() if not k.startswith("_")}
    if placed is not None:
        after[color] = {**after.get(color, {}), **placed}
        if dest.startswith("on:"):
            after.pop(dest[3:], None)
    # Look at the unobstructed half of the workspace without moving the arm (CLAUDE.md rule 6).
    side = "table" if (dest == "bowl" or (placed and placed.get("where") == "bowl")) else "bowl"
    seen = C.look_top(side)
    for k, v in seen.items():
        if k == color and placed is not None:
            continue
        if after.get(k, {}).get("level"):                  # a standing tower, the arm's or a person's: this quick photo
            continue                                       # reads no layers, and lost purple's (2026-12-18 21:28)
        after[k] = v
    under = remember(after)
    covered = {c: {"under": o, "seen": None} for c, o in under.items()}
    keep = {c: {k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in p.items()
                if k in ("x", "y", "th", "where", "level", "px", "score")} for c, p in after.items()}
    objs = recent_objects()
    SEEN.write_text(json.dumps({"t": time.time(), "joints": list(send("state")["joints"].values()),
                                "cubes": keep, "covered": covered, "objects": objs}))
    return after


def recent_objects():
    try:
        d = json.loads(SEEN.read_text())
        return d.get("objects") or {}
    except (OSError, ValueError):
        return {}


def move(color, dest):
    t_move = time.time(); cubes = recent(); log = {}
    if color not in cubes:
        objs = recent_objects()
        if color in objs or color in ("object", "obj", "stone", "obj1"):
            if color not in objs and "obj1" not in objs:
                C.move(*C.ASIDE, must=False); C.cmd("snap top=1")
                objs = C.look_objects(cubes)
            if color in objs or ("obj1" in objs and color in ("object", "obj", "stone")):
                key = color if color in objs else "obj1"
                obj = objs[key]
                o = C.grasp_options(obj, [p for p in cubes.values() if p["where"] == "table"])
                yaw = o[0]["yaw"] if o else obj["th"]
                if not C.pick(key, {key: obj}, yaw, log):
                    return False, f"could not pick up {key}: {log}", cubes
                C.place(dest, cubes, 90, log, held=key)
                after = _refresh_after_move(cubes, key, dest, placed=None)
                rem = C.look_objects(after)
                still = any(math.hypot(v["x"] - obj["x"], v["y"] - obj["y"]) < 3.0 for v in rem.values())
                ok = (dest != "bowl") or not still
                return ok, f"{key} moved to the {dest}" if ok else f"{key} slipped and is still on the table", after
        return False, f"{color} not seen", cubes
    c = cubes[color]
    if dest == c["where"] and not c.get("level"):
        return True, f"{color} is already in the {dest}", cubes   # ("at:x,y" is never equal to a where)
    if dest.startswith("on:"):
        under = dest[3:]
        if under not in cubes:
            return False, f"{under} not seen", cubes
        if c["where"] != "table":
            return False, f"{color} must be on the table first (move {color} table)", cubes
        if cubes[under]["where"] == "table" and not cubes[under].get("level"):
            board.step(f"塔都建在碗里：先把{S.ZH.get(under, under)}搬进碗"); ok, said, cubes = move(under, "bowl")
            if not ok or under not in cubes or color not in cubes:
                return False, f"towers are built in the bowl, and moving {under} there first failed: {said}", cubes
            c = cubes[color]
            if c["where"] != "table":
                return False, f"{color} ended up in the {c['where']} while {under} was moved", cubes
        t = in_the_way(c["x"], c["y"], cubes, skip=(color,))
        if t:
            return False, f"the tower topped by {t} stands in the way of reaching {color}: move {color} somewhere nearer first", cubes
        u = cubes[under]; level = u.get("level", 0) + 1
        z0 = (C.BOWL_Z if u["where"] == "bowl" else C.TABLE_Z) + level * S.LAYER
        cubes["_under"] = under
        k = own_puts().get(under)
        known = (k["x"], k["y"], k["z0"]) \
            if k and math.hypot(k["x"] - u["x"], k["y"] - u["y"]) < 3.5 + 1.8 * u.get("level", 0) else None
        forget_put(color)
        ok, why = S.place_on(color, c, (u["x"], u["y"]), z0, cubes, known=known)
        if S.LAST_PUT and (ok or S.LAST_PUT.get("on_top")):
            d = own_puts(); d[color] = dict(S.LAST_PUT, t=time.time(), on=under, checked=bool(ok)); PUT.write_text(json.dumps(d))
        del cubes["_under"]
        placed = {"where": u["where"], "x": float(S.LAST_PUT.get("x", u["x"])), "y": float(S.LAST_PUT.get("y", u["y"])),
                  "th": c.get("th", 0.0), "level": level} if ok and S.LAST_PUT else None
        after = _refresh_after_move(cubes, color, dest, placed=placed)
        miss = None if color not in after else round(math.hypot(after[color]["x"] - u["x"], after[color]["y"] - u["y"]), 1)
        looks = S.LAST_PUT.get("looks", 0) if S.LAST_PUT else 0
        phase_s = S.LAST_PUT.get("phase_s") if S.LAST_PUT else None
        ledger.record("grasp", skill="move on", color=color, src="table", dest=dest, ok=bool(ok), why=None if ok else why, steps=why,
                      off_target_cm=miss, side_effects=side_effects(cubes, after, color, dest), looks=looks, phase_s=phase_s,
                      aim=[round(S.LAST_PUT.get("x", 0), 2), round(S.LAST_PUT.get("y", 0), 2)] if S.LAST_PUT else None,
                      landed={k: S.LAST_PUT[k] for k in ("landed_out", "landed_side", "landed_err") if k in S.LAST_PUT})
        if ok and color in after:
            after[color]["level"] = level
        return ok, (f"{color} is on {under} (touch confirmed)" if ok else why), after
    src = c["where"]
    board.step(f"把{S.ZH.get(color, color)}{'从塔顶' if c.get('level') else ''}{'拿到桌上' if dest == 'table' else '放进碗里'}")
    t = in_the_way(c["x"], c["y"], cubes, skip=(color,))
    if t:
        return False, f"the tower topped by {t} stands in the way of reaching {color}: take another cube, or take the tower down first", cubes
    if c.get("level"):
        w = S.tangential(c["x"], c["y"])
        o = sorted(C.grasp_options(c, []), key=lambda q: abs((q["yaw"] - w + 90) % 180 - 90))
        if not o:
            return False, f"no way to grip {color} on the tower", cubes
        ok = False
        for opt in o:
            log.clear()
            log["square_to_arm"] = round(abs((opt["yaw"] - w + 90) % 180 - 90), 1)
            ok = C.pick(color, cubes, opt["yaw"], log)
            if ok or not str(log.get("why", "")).startswith("hover "):
                break
    else:
        o = C.grasp_options(c, [p for k, p in cubes.items() if k != color and p["where"] == src])
        if not o:
            return False, f"no way to grip {color} without hitting a neighbour", cubes
        ok = C.pick(color, cubes, o[0]["yaw"], log)
    if not ok:
        if src == "bowl":
            C.ready()
        after = _refresh_after_move(cubes, color, dest, placed=None)
        ledger.record("grasp", skill="move", color=color, src=src, dest=dest, ok=False, why=log.get("why", "not picked up"),
                      detail=log, looks=log.get("looks", 0), phase_s=log.get("phase_s"),
                      side_effects=side_effects(cubes, after, color, dest))
        return False, f"could not pick up {color}: {log}", after
    forget_put(color)
    keep = None; at = None
    if dest.startswith("at:"):
        x, y = (float(v) for v in dest[3:].split(","))
        w = S.tangential(x, y)
        at = (x, y, (w, w - 90, w + 90, 90, 0, 180)); dest = "bowl" if math.hypot(x - C.BOWL[0], y - C.BOWL[1]) < C.BOWL_R else "table"
        if math.hypot(c["x"] - x, c["y"] - y) < 1.0 and c["where"] == dest:
            return True, f"{color} is already at ({x}, {y})", cubes
    if dest.startswith("at:"):
        pass
    elif dest == "aside":
        dest = "table"
        clear = lambda x, y: not good_grab(x, y, margin=-1.5) and not in_the_way(x, y, cubes, skip=(color,)) and \
            all(math.hypot(x - p["x"], y - p["y"]) >= 5.0 for k, p in cubes.items() if k != color and not k.startswith("_"))
        if C.free_spots("table", cubes, held=color, keep=clear)[0]:
            keep = clear
    elif dest == "table":
        good = lambda x, y: good_grab(x, y, margin=0.3) and not in_the_way(x, y, cubes, skip=(color,)) and \
            all(math.hypot(x - p["x"], y - p["y"]) >= 5.0 for k, p in cubes.items() if k != color and not k.startswith("_"))
        if C.free_spots("table", cubes, held=color, keep=good)[0]:
            keep = good
    t_place = time.time()
    placed = C.place(dest, cubes, 90, log, held=color, keep=keep, at=at)
    placed["level"] = 0
    log.setdefault("phase_s", {})["place_s"] = round(time.time() - t_place, 2)
    log["phase_s"]["total_s"] = round(time.time() - t_move, 2)
    after = _refresh_after_move(cubes, color, dest, placed=placed)
    ok = color in after and after[color]["where"] == dest
    if ok and at:
        ok = math.hypot(after[color]["x"] - at[0], after[color]["y"] - at[1]) < 2.0
    ledger.record("grasp", skill="move", color=color, src=src, dest=dest, ok=ok,
                  why=None if ok else f"ended up {after.get(color, {}).get('where', 'out of sight')}", detail=log,
                  looks=log.get("looks", 0), phase_s=log.get("phase_s"),
                  side_effects=side_effects(cubes, after, color, dest))
    return ok, f"{color} moved to the {dest}" if ok else f"{color} ended up {after.get(color, {}).get('where', 'out of sight')}", after


TOWER_HOME = (23.5, 10.0)      # where the base stands; every layer is squared to the arm there


def pick_easiest(n):
    """The n cubes cheapest to stack, chosen by the program, not guessed by the planner: the layers are the
    cubes nearest the middle of the stacking grip's area (no carrying in first), the base the one nearest its
    place in the bowl. Pale pink last (the wrist misreads it). The owner, 2026-12-17: asked for any four, the
    planner went for one in the far corner and the grab missed twice."""
    cubes = recent()
    try:
        cov = json.loads(SEEN.read_text()).get("covered", {})
    except (OSError, ValueError):
        cov = {}
    for c in cov:
        if c not in cubes:
            cubes[c] = {"where": "bowl", "x": TOWER_HOME[0], "y": TOWER_HOME[1]}
    seen = [c for c, p in cubes.items() if not c.startswith("_") and p["where"] in ("table", "bowl")]
    # All n from the easy area, the base too: chosen apart, "nearest the bowl", the base was the cube half hidden
    # by the parked arm and was fetched first (22:31, the owner: "明明有近的好抓的，非要抓一个远的").
    # Last the cubes the jaws cannot get around: against the bowl one finger closes on its wall (grip 22-25, red at
    # (26.1, -4.1), two towers lost at the fourth layer, 2026-12-18 20:01 and 20:09), or on a neighbour.
    def blocked(c):
        p = cubes[c]; y = S.square({"th": 0.0, **p})
        o = [q for q in C.grasp_options({"th": 0.0, **p}, [v for k, v in cubes.items() if k != c and v["where"] == "table"])
             if abs((q["yaw"] - y + 90) % 180 - 90) < 5]
        return not o or o[0]["clear"] < 0.1
    # A cube already in the bowl can only be the base: as a layer it would be carried out and back in first (F42).
    inside = sorted((c for c in seen if cubes[c]["where"] == "bowl"), key=lambda c: math.hypot(cubes[c]["x"] - TOWER_HOME[0], cubes[c]["y"] - TOWER_HOME[1]))
    grab = lambda c: (cubes[c]["where"] == "table" and blocked(c), c in inside[1:], c == "pink",
                      0 if cubes[c]["where"] == "bowl" else math.hypot(cubes[c]["x"] - 27.5, cubes[c]["y"] + 10.0))
    chosen = sorted(seen, key=grab)[:n]
    if not chosen:
        return []
    home = lambda c: math.hypot(cubes[c]["x"] - TOWER_HOME[0], cubes[c]["y"] - TOWER_HOME[1])
    base = min(chosen, key=lambda c: (cubes[c]["where"] != "bowl", home(c)))   # one already in the bowl stays as the base
    order = sorted([c for c in chosen if c != base], key=grab)   # the easiest goes on first, while the tower is low
    print(json.dumps({"chose": [base] + order}), file=sys.stderr)
    return [base] + order


def tower(colors):
    """A tower in the bowl, A at the bottom: the one way towers are built, for the planner (robot.py) and the
    tests (tower_trials.py) alike. The demo of 2026-12-17 21:46 took an older builder that had not had the day's
    fixes: base elsewhere, one layer, then two failures. Returns (ok, said, cubes, layers)."""
    cubes = look()
    for c in list(own_puts()):
        if c in cubes and not cubes[c].get("level"):
            forget_put(c)
    # 0. What already stands stays: after a miss at the fourth layer a retry used to take three good layers down first.
    puts = own_puts(); n = 0
    for i in range(len(colors) - 1, 0, -1):
        p = cubes.get(colors[i], {})
        if p.get("where") == "bowl" and p.get("level") == i and (all(puts.get(b, {}).get("on") == a for a, b in zip(colors[:i], colors[1:i + 1]))
                                                                 or {c for c in C.v.COLORS if c not in cubes} == set(colors[:i])):
            n = i + 1; break
    if n:
        print(json.dumps({"standing": colors[:n]}), file=sys.stderr)
        return layers_on(colors, n, cubes)
    # 1. Clear only cubes needed for the tower or within 5.5 cm of TOWER_HOME (F31).
    for _ in range(8):
        up = sorted([c for c, p in cubes.items() if not c.startswith("_") and p["where"] == "bowl" and c != colors[0]
                     and (c in colors[1:] or math.hypot(p["x"] - TOWER_HOME[0], p["y"] - TOWER_HOME[1]) < 5.5)],
                    key=lambda c: -cubes[c].get("level", 0))
        if not up:
            break
        ok, said, cubes = move(up[0], "table" if len(colors) > 1 and up[0] == colors[1] else "aside")
        if not ok:
            return False, f"could not clear the bowl: {said}", cubes, 0
    # 2. The base at TOWER_HOME, squared: record it in own_puts so layer 2 skips measure_top (CLAUDE.md rule 7).
    b = cubes.get(colors[0])
    bx, by = (b["x"], b["y"]) if b else TOWER_HOME
    if not b or b["where"] != "bowl" or math.hypot(b["x"] - TOWER_HOME[0], b["y"] - TOWER_HOME[1]) > 2.0:
        board.step(f"把底座{S.ZH.get(colors[0], colors[0])}放到碗里固定的位置")
        ok, said, cubes = move(colors[0], f"at:{TOWER_HOME[0]},{TOWER_HOME[1]}")
        if not ok:
            return False, f"base: {said}", cubes, 0
        bx, by = TOWER_HOME; near = send("state")["tip_cm"]
        if math.hypot(near[0] - bx, near[1] - by) < 4:      # still right above it: one photo says where it really landed
            C.cmd("snap wrist=1", must=False)              # (0.5 cm short in the wrist's frame, 2026-12-18; the top
            m = C.look_wrist(colors[0], (bx, by), C.BOWL_Z, list(send("state")["joints"].values()))   # camera reads
            if m and m[1] < 16:                            # cubes in the bowl another 0.7-1 cm short of that)
                bx, by = float(m[0]["x"]), float(m[0]["y"]); print(json.dumps({"base_at": [round(bx, 2), round(by, 2)], "err": round(m[1], 1)}), file=sys.stderr)
    elif b:                                                # it stood there already: the top camera's place is short, look from above
        m = S.measure_top(colors[0], (bx, by), C.BOWL_Z, [])
        if m:
            bx, by = float(m[0]), float(m[1]); print(json.dumps({"base_at": [round(bx, 2), round(by, 2)]}), file=sys.stderr)
    d = own_puts(); d[colors[0]] = {"x": bx, "y": by, "z0": C.BOWL_Z + S.LAYER, "t": time.time(), "on": None, "checked": True}
    PUT.write_text(json.dumps(d))
    return layers_on(colors, 1, cubes)


def layers_on(colors, n, cubes):
    """Put the layers above the first n on, one at a time, resting a hot motor first (P14/P17)."""
    for under, c in list(zip(colors, colors[1:]))[n - 1:]:
        LOCK.touch()                                       # still running: a lock older than 10 minutes counts as stale
        S.LEVEL[0] = n
        cool_down(S.ZH.get(c, c))
        if cubes.get(c, {}).get("where") == "bowl":        # fell beside the tower: the stacking grip takes it from the table
            ok, said, cubes = move(c, "table")
            if not ok:
                return False, f"tower of {n}, then {said}", cubes, n
        ok, said, cubes = move(c, f"on:{under}")
        print(json.dumps({"layer": n + 1, "color": c, "ok": ok, "said": str(said)[:200]}, ensure_ascii=False), file=sys.stderr)
        if not ok:
            return False, f"tower of {n}, then {said}", cubes, n
        n += 1
    C.ready(); C.safe_home(); cubes = look()
    top = cubes.get(colors[-1], {})
    if top.get("where") != "bowl" or top.get("level", 0) < len(colors) - 1:
        for c in colors:
            forget_put(c)
        return False, f"tower collapsed (top {colors[-1]} at level {top.get('level', 0)} in {top.get('where', 'out of sight')})", cubes, top.get("level", 0) + (1 if top.get("where") == "bowl" else 0)
    return True, f"tower of {n}: {', '.join(colors)} from the bottom", cubes, n


def cool_down(label=""):
    """If any motor is >= 45 C (or server cooling latch is on), park with torque off until < 40 C."""
    for _ in range(60):
        st = send("state"); mx = max(st.get("temp") or [0])
        if not st.get("cooling") and mx < 45:
            break
        if C.HELD_MIN < st.get("gripper", 0) < 25.5:
            C.ready(); C.place("table", C.look_top("table"), 90, {})
        if st.get("tip_cm", [0, 0, 0])[2] > 1 or st.get("torque_on", True):
            C.ready(); C.safe_home()
        if mx < 40:
            break
        board.step(f"电机热了({mx}°C)，归位卸力冷却到<40°C再继续{label}"); time.sleep(30)


def main():
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 600:
        print(json.dumps({"ok": False, "said": "another command is running"})); return 1
    LOCK.write_text(json.dumps({"pid": os.getpid(), "cmd": " ".join(sys.argv[1:]) or "look", "t": time.time()}))   # read by the panel
    t0 = time.time(); cmd = sys.argv[1] if len(sys.argv) > 1 else "look"; layers = None
    own = "SO101_RUN" not in os.environ                    # run by hand or by a button, not inside a sentence
    if own:
        ledger.record("task_start", source="command", task=" ".join(sys.argv[1:]))
    pf = preflight.check() if cmd not in ("state", "home") else {"ok": True}
    rec = Clip(" ".join(sys.argv[1:])) if pf["ok"] and cmd in ("move", "stack", "spread") else None
    if rec:
        rec.__enter__()
    try:
        if not pf["ok"]:
            ok, said, cubes = False, "hardware problem, a person must fix it first: " + "; ".join(pf["problems"]), {}
        elif send("state")["frozen"]:
            ok, said, cubes = False, "the arm is stopped: " + send("state")["event"], {}
        elif cmd == "look":
            cubes = look(); ok, said = True, "see figures/llm/look.jpg"
        elif cmd == "move":
            if len(sys.argv) < 4:
                ok, said, cubes = False, "usage: tool.py move COLOR DEST", {}
            else:
                ok, said, cubes = move(sys.argv[2], ",".join(sys.argv[3:]))
        elif cmd in ("all_in", "all_out"):
            src, dst = ("table", "bowl") if cmd == "all_in" else ("bowl", "table")
            cubes = recent() or look(); moved, fails = 0, {}
            for _ in range(12):
                want = sorted([c for c, p in cubes.items() if not c.startswith("_") and p.get("where") == src and fails.get(c, 0) < 2],
                              key=lambda c: -cubes[c].get("level", 0))
                if not want:
                    break
                c_pick = want[0]
                cool_down(S.ZH.get(c_pick, c_pick))
                ok1, _, cubes = move(c_pick, dst)
                if ok1:
                    moved += 1
                else:
                    fails[c_pick] = fails.get(c_pick, 0) + 1
            left = [c for c, p in cubes.items() if not c.startswith("_") and p.get("where") == src]
            ok, said = (len(left) == 0), f"moved {moved} to {dst}; left in {src}: {left or 'none'}"
        elif cmd == "stack":
            # "stack green,purple,yellow,blue" or "stack green purple yellow blue": the planner wrote the second
            # at 22:14 and got a tower of one (only "green" was read)
            words = [c for c in re.split(r"[,\s]+", " ".join(sys.argv[2:])) if c]
            want_n = None
            if len(words) == 1 and words[0].isdigit():     # "stack 4": any four, the easiest ones (pick_easiest)
                want_n = int(words[0]); words = pick_easiest(want_n)
            if not words:
                ok, said, cubes = False, "no cubes seen to stack", {}
            elif want_n is not None and len(words) < want_n:
                ok, said, cubes = False, f"only {len(words)} cube(s) available ({', '.join(words)}); need {want_n}", recent()
            else:
                ok, said, cubes, layers = tower(words)
        elif cmd == "spread":
            C.stir(); cubes = look(); ok, said = True, "pushed the cubes in the bowl around"
        elif cmd == "state":
            r = send("state"); cubes = {}; ok, said = True, f"arm at {r['tip_cm']}, gripper {r['gripper']}"
        elif cmd == "home":
            C.safe_home(); cubes = {}; ok, said = True, "parked"
        else:
            ok, said, cubes = False, f"unknown command {cmd}", {}
    except (C.ArmError, SystemExit) as e:
        ok, said, cubes = False, f"stopped: {e}", {}
    finally:
        LOCK.unlink(missing_ok=True)
        if rec:
            rec.__exit__(None, None, None)
        try:
            s = send("state")
            if (own or not ok) and not s["frozen"] and cmd not in ("home", "state"):
                if s["tip_cm"][2] > 1 or C.HELD_MIN < s["gripper"] < 25.5:
                    C.ready(); C.safe_home()
        except OSError:
            pass
    out = {"ok": ok, "said": said, "seconds": round(time.time() - t0), "scene": scene(cubes)}
    if layers is not None:
        out["layers"] = layers
    try:                                                   # unseen but known to be under another cube
        d = json.loads(SEEN.read_text())
        if d["t"] >= t0 and d.get("covered"):
            out["covered"] = {c: f"under {v['under']}, " + ("its edge seen below it" if (v.get("seen") or 0) >= SEEN_UNDER
                                  else "remembered, not seen") for c, v in d["covered"].items()}
        if d.get("objects"):
            out["objects"] = {k: {"where": v["where"], "x": round(v["x"], 1), "y": round(v["y"], 1)} for k, v in d["objects"].items()}
    except (OSError, ValueError, KeyError):
        pass
    # covered: so that a look back (reflect.py) can tell a buried cube from one that was not seen
    ledger.record("skill", cmd=" ".join(sys.argv[1:]) or "look", ok=ok, said=said, seconds=out["seconds"], scene=out["scene"],
                  covered=out.get("covered") or None,
                  hardware=pf["ok"], clip=str(rec.path.relative_to(HERE.parents[1])).replace("\\", "/") if rec and rec.n else None)
    if own:
        ledger.record("task_end", ok=ok, seconds=out["seconds"])
    print(json.dumps(out, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
