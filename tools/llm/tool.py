r"""The arm's skills, one command each, for a language model to call.

    bot look                     what is where; also writes figures/llm/look.jpg
    bot move red table           take red out of the bowl (or off a stack) onto the table
    bot move red bowl            put red into the bowl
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


def own_puts():
    try:
        return json.loads(PUT.read_text())
    except (OSError, ValueError):
        return {}


def in_the_way(x, y, cubes, skip=()):
    """A tower the arm itself built on the table that stands beside the path from the base to (x, y):
    reaching past one, the forearm swept its top cube off (2026-12-16 19:18, PROBLEMS.md P10)."""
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
    # The top camera does not tell layers on the table, so a cube put on another there read as flat and
    # "move it table" did nothing (2026-12-16). The arm's own record says what it put on what: trust it while
    # the cube still stands where it was put and the one under it is not seen anywhere else.
    puts = own_puts()
    def put_level(c, depth=0):
        k = puts.get(c)
        if not k or depth > 6 or k.get("on") in (None, c):
            return 0
        return 1 + put_level(k["on"], depth + 1)
    # In the bowl too: on a four-high tower the top camera read blue a layer too high and 5 cm out, so the
    # wrist looked in the wrong place and the fifth cube was not put down (2026-12-16). The read drifts out
    # about 1.7 cm a layer, so how far off the record may be grows with the height.
    for c, p in cubes.items():
        k = puts.get(c); n = put_level(c)
        if p["where"] in ("table", "bowl") and k and n and k.get("on") not in cubes \
                and math.hypot(k["x"] - p["x"], k["y"] - p["y"]) < 3.5 + 1.8 * n:
            p["level"] = n
            p["x"], p["y"] = k["x"], k["y"]                # the top camera reads a raised cube ~2 cm out; the close
                                                            # look missed it from there and the grab hit the tower
    annotate(img, cubes); C.cmd("home")
    keep = {c: {k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in p.items() if k in ("x", "y", "th", "where", "level", "px", "score")} for c, p in cubes.items()}
    SEEN.write_text(json.dumps({"t": time.time(), "joints": list(send("state")["joints"].values()), "cubes": keep}))
    return cubes


def annotate(img, cubes):
    for c, p in cubes.items():
        u = p.get("px")
        if u:
            cv2.putText(img, f"{c}{' L' + str(p['level'] + 1) if p.get('level') else ''}", (int(u[0]) - 20, int(u[1]) - 22), 0, 0.5, (0, 255, 255), 2)
    cv2.imwrite(str(C.OUT / "look.jpg"), img)


def move(color, dest):
    cubes = recent(); log = {}
    if color not in cubes:
        return False, f"{color} not seen", cubes
    c = cubes[color]
    if dest == c["where"] and not c.get("level"):
        return True, f"{color} is already in the {dest}", cubes
    if dest.startswith("on:"):
        under = dest[3:]
        if under not in cubes:
            return False, f"{under} not seen", cubes
        if c["where"] != "table":
            return False, f"{color} must be on the table first (move {color} table)", cubes
        if cubes[under]["where"] == "table" and not cubes[under].get("level"):
            # Towers go in the bowl. On the table, by the base, the top camera is blocked by the arm and the
            # wrist sees part of it: 7/20 there, 5/5 onto a cube in the bowl (2026-12-16, PROBLEMS.md P3).
            ok, said, cubes = move(under, "bowl")
            if not ok or under not in cubes or color not in cubes:
                return False, f"towers are built in the bowl, and moving {under} there first failed: {said}", cubes
            c = cubes[color]
            if c["where"] != "table":
                return False, f"{color} ended up in the {c['where']} while {under} was moved", cubes
        t = in_the_way(c["x"], c["y"], cubes, skip=(color,))
        if t:
            return False, f"the tower topped by {t} stands in the way of reaching {color}: move {color} somewhere nearer first", cubes
        if math.hypot(c["x"] - S.BASE_X, c["y"]) < NEAR_BASE:
            # The stacking grip leans over the cube; this close to the base it closed on nothing three times
            # (PROBLEMS.md P8). The ordinary grip works there: carry it out to open table first.
            log = {}; o = C.grasp_options(c, [p for k, p in cubes.items() if k != color and p["where"] == "table"])
            if not o or not C.pick(color, cubes, o[0]["yaw"], log):
                C.ready(); return False, f"{color} is too near the base to stack from, and could not be carried out: {log}", look()
            far = lambda x, y: math.hypot(x - S.BASE_X, y) >= NEAR_BASE + 2 and not in_the_way(x, y, cubes, skip=(color, under))
            C.place("table", cubes, 90, log, held=color, keep=far); C.ready()
            ledger.record("grasp", skill="move", color=color, src="table", dest="table (out from the base)", ok=True, detail=log)
            cubes = look()
            if color not in cubes or under not in cubes:
                return False, f"lost sight of {color if color not in cubes else under} while carrying {color} out from the base", cubes
            c, u = cubes[color], cubes[under]
        u = cubes[under]; level = u.get("level", 0) + 1
        z0 = (C.BOWL_Z if u["where"] == "bowl" else C.TABLE_Z) + level * S.LAYER
        cubes["_under"] = under
        k = own_puts().get(under)                          # the arm put `under` there itself, and it still stands there
        known = (k["x"], k["y"], k["z0"]) if k and math.hypot(k["x"] - u["x"], k["y"] - u["y"]) < 3.5 else None   # the top camera does not tell layers on the table
        forget_put(color)
        ok, why = S.place_on(color, c, (u["x"], u["y"]), z0, cubes, known=known)
        if ok and S.LAST_PUT:
            d = own_puts(); d[color] = dict(S.LAST_PUT, t=time.time(), on=under); PUT.write_text(json.dumps(d))
        del cubes["_under"]; after = look()
        miss = None if color not in after else round(math.hypot(after[color]["x"] - u["x"], after[color]["y"] - u["y"]), 1)
        ledger.record("grasp", skill="move on", color=color, src="table", dest=dest, ok=bool(ok), why=None if ok else why, steps=why,
                      off_target_cm=miss, side_effects=side_effects(cubes, after, color, dest),
                      aim=[round(S.LAST_PUT.get("x", 0), 2), round(S.LAST_PUT.get("y", 0), 2)] if S.LAST_PUT else None,
                      landed={k: S.LAST_PUT[k] for k in ("landed_dx", "landed_dy", "landed_out") if k in S.LAST_PUT})
        if ok and color in after:                          # the wrist camera checked it: trust that over the top camera
            after[color]["level"] = level         # the wrist checked the height; the top camera over-reads tall towers
        return ok, (f"{color} is on {under} (checked from above)" if ok else why), after
    src = c["where"]
    t = in_the_way(c["x"], c["y"], cubes, skip=(color,))
    if t:
        return False, f"the tower topped by {t} stands in the way of reaching {color}: take another cube, or take the tower down first", cubes
    forget_put(color)
    if c.get("level"):                                     # off the top of a stack: from above, after a close look
        o = C.grasp_options(c, []); ok = C.pick(color, cubes, o[0]["yaw"], log)
    else:
        o = C.grasp_options(c, [p for k, p in cubes.items() if k != color and p["where"] == src])
        if not o:
            return False, f"no way to grip {color} without hitting a neighbour", cubes
        ok = C.pick(color, cubes, o[0]["yaw"], log)
    if not ok:
        C.ready(); after = look()
        ledger.record("grasp", skill="move", color=color, src=src, dest=dest, ok=False, why="not picked up", detail=log,
                      side_effects=side_effects(cubes, after, color, dest))
        return False, f"could not pick up {color}: {log}", after
    C.place(dest, cubes, 90, log, held=color); C.ready()
    after = look(); ok = color in after and after[color]["where"] == dest
    ledger.record("grasp", skill="move", color=color, src=src, dest=dest, ok=ok,
                  why=None if ok else f"ended up {after.get(color, {}).get('where', 'out of sight')}", detail=log,
                  side_effects=side_effects(cubes, after, color, dest))
    return ok, f"{color} moved to the {dest}" if ok else f"{color} ended up {after.get(color, {}).get('where', 'out of sight')}", after


def main():
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 600:
        print(json.dumps({"ok": False, "said": "another command is running"})); return 1
    LOCK.write_text(str(os.getpid()))
    t0 = time.time(); cmd = sys.argv[1] if len(sys.argv) > 1 else "look"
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
            ok, said, cubes = move(sys.argv[2], sys.argv[3])
        elif cmd == "stack":
            n = S.build(colors=sys.argv[2].split(",")); cubes = look(); ok, said = n == len(sys.argv[2].split(",")), f"tower of {n}"
        elif cmd == "spread":
            C.stir(); cubes = look(); ok, said = True, "pushed the cubes in the bowl around"
        elif cmd == "state":
            r = send("state"); cubes = {}; ok, said = True, f"arm at {r['tip_cm']}, gripper {r['gripper']}"
        elif cmd == "home":
            send("home"); cubes = {}; ok, said = True, "parked"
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
        if pf["ok"] and not s["frozen"] and s["tip_cm"][2] > 1 and cmd not in ("home", "state"):
            C.ready(); send("home")
    except OSError:
        pass
    out = {"ok": ok, "said": said, "seconds": round(time.time() - t0), "scene": scene(cubes)}
    ledger.record("skill", cmd=" ".join(sys.argv[1:]) or "look", ok=ok, said=said, seconds=out["seconds"], scene=out["scene"],
                  hardware=pf["ok"], clip=str(rec.path.relative_to(HERE.parents[1])).replace("\\", "/") if rec and rec.n else None)
    if own:
        ledger.record("task_end", ok=ok, seconds=out["seconds"])
    print(json.dumps(out, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
