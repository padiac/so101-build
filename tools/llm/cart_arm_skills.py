r"""Skills of one arm on the cart, one command each. tool.py passes every command here when the arm server runs cart_arm
(the old arm) or cart_arm_2 (the second one). Where each looks and puts a cube down: "skill" in robots/<name>.json.

    bot look      photo of the head camera: figures/llm/head.jpg
    bot take_out  pick the cube out of the bowl and put it on the free table beside it
    bot put_in    pick up the cube on the table and put it into the bowl
    bot stack     put all cubes on the table on top of one another
    bot shapes    put the pieces of the shape box into their holes in the lid (round, hexagon, star; or only those named: bot shapes round)
    bot home      fold the arm

The motion runs on the Raspberry Pi (this same file, with --here): over Wi-Fi only the command and the answer travel,
so a lost packet cannot stop the arm half way. The Pi's copy of the repo must be up to date (~/so101/repo).
"""
import json
import math
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "kinematics")]
from arm import send  # noqa: E402

OUT = HERE.parents[1] / "figures" / "llm"
PICS = OUT / "cart_arm"
LOOK = "x={} y={} z=17 yaw=90 lean=28"      # look_out: the bowl in the middle of the picture; look_in: the bowl and the free table
#                                            beside it (a cube at the picture's edge came out 2 cm off, 2026-12-28)
OPEN, HOLD, GAP = 31, 1.98, .4             # gripper; cube centre to fixed finger when held; room beside the finger going down
LIFT = 3.5                                  # carried over a tower: with 2 a leaning cube swept the top one off (2026-12-29)
CARRY = 3.5                                 # a piece of the shape box goes this high above the lid: over the knobs of those that are in
OPEN_KNOB = 27, 18                          # for a knob (held at about 8): wide; less only where the box is so near that a finger would come down on it
MID = 1.5                                   # room between knob and fixed finger going down; with .4 that finger came down on top of the knob (2026-12-29)
GRAB, OVER, DROP = 2.7, 11.0, 5.0         # fingertip height above the table, cm: gripping, carrying, letting go


class Stop(Exception):
    pass


def frame(camera):
    return urllib.request.urlopen("http://127.0.0.1:8765/frame/" + camera, timeout=5).read()


def cmd(text, must=True):
    r = send(text)
    if r["result"] != "ok" and (must or r["result"].startswith(("frozen", "error"))):
        raise Stop(f"{text}: {r['result']}")
    return r


def lowest():
    """The fingertip never goes lower than this: a little above the table, wherever the table is now (head.same)."""
    import table
    return table.M["z"] + .6


def shot(name, wait=.3):
    """One picture of the wrist camera and the gripper's pose. The arm has just stopped."""
    import cv2
    import numpy as np
    time.sleep(wait); T = pose(send("state")); jpg = frame("wrist"); (PICS / f"{name}.jpg").write_bytes(jpg)
    return cv2.imdecode(np.frombuffer(jpg, np.uint8), 1), T


def pose(state):
    """Gripper pose (metres) from an answer of the arm server."""
    import numpy as np
    from so101_kinematics import RobotKinematics
    return RobotKinematics().forward_kinematics(np.array(list(state["joints"].values())[:5]))


def see(name, in_bowl=None, near=None):
    """One picture of the wrist camera and what stands where in it (near: all cubes about there instead). The arm has just stopped."""
    import table
    im, T = shot(name)
    # the first look is from high up with the hand leaning 28 degrees: there the angles are off a little and the cube came
    # out 2.5 cm away (2026-12-29), so that one posture may have its own camera numbers
    cam = table.M["wrist"]; table.M["wrist"] = table.M.get("wrist_look", cam) if name == "1_look" else cam
    try:
        if near:
            return table.cubes(im, T, near)
        return table.find(im, T, in_bowl)
    finally:
        table.M["wrist"] = cam


def unit(yaw):
    return math.cos(math.radians(yaw)), math.sin(math.radians(yaw))


def yaw_for(c, b, to, down):
    """Jaw direction along the cube's sides that the wrist can turn to, here and where the cube goes, with the most room for the fingers."""
    import table
    good = []
    for y in (c[2] + 90 * k for k in range(-2, 4)):
        u = unit(y); v = (-u[0], -u[1]); roll = (y - math.degrees(math.atan2(c[1], c[0] - 3.9)) - 178 + 180) % 360 - 180
        if not -150 < roll < 50 or not reach(to, u, down):
            continue
        if c[4]:                                           # in the bowl: both fingers go down between cube and side
            good.append((min(table.room(c, u, b), table.room(c, v, b) - 1.5), y))
        else:                                              # beside it: keep the open finger off the bowl
            good.append((min(math.dist((c[0] - 6 * u[0], c[1] - 6 * u[1]), b[:2]) - 7, 5) - abs(roll + 25) / 100, y))
    best = max(good, default=(0, 0))
    if best[0] < (3.6 if c[4] else 1):
        raise Stop("no way to turn the hand: too little room for the fingers, or it cannot put the cube down at the other end")
    return best[1]


def reach(p, u, down):
    """Can a held cube be carried over p and let down there?"""
    import table
    from arm_server import ik_fast                         # not ik: that one searches 3 s before it says no
    yaw = math.degrees(math.atan2(u[1], u[0])); x, y = p[0] + HOLD * u[0], p[1] + HOLD * u[1]
    return all(ik_fast(x, y, max(table.on_table([[p[0], p[1], h]])[0][2], lowest()), yaw, (20, 12, 28, 6, 0))[0] is not None for h in (OVER, down))   # any lean will do; upright first takes seconds where it cannot


def level(c, u, off, top, w, up, leans=(0, 3, 6, 9, 12, 16, 20), hold=HOLD, down_from=0.):
    """The owner's rule: a cube is picked up lying flat and must be let go lying flat. (degrees its bottom is off level, lean) for the best lean
    of the hand, the same at both ends. Equal leans alone are not enough: a leaning hand that turns its wrist tilts the cube as well. down_from: the last so many cm down are to be possible at that lean too."""
    import table
    from arm_server import ik_fast, tip as pose
    best = (99, None)
    for lean in leans:
        R = []
        for p, v, o, h in ((c, u, off, GRAB), (top, w, hold, up)):
            z = max(table.on_table([[p[0], p[1], h]])[0][2], lowest())
            q = ik_fast(p[0] + o * v[0], p[1] + o * v[1], z, math.degrees(math.atan2(v[1], v[0])), (lean,))[0]
            if q is None:
                break
            R.append(pose([*q[:5], 20])[:3, :3])
        if len(R) == 2 and (not down_from or ik_fast(top[0] + hold * w[0], top[1] + hold * w[1], table.on_table([[*top[:2], up + down_from]])[0][2], math.degrees(math.atan2(w[1], w[0])), (lean,))[0] is not None):
            best = min(best, (math.degrees(math.acos(min((R[1] @ R[0].T)[2, 2], 1))), lean))
        if best[0] < 1:
            break
    return best


def head_look(robot):
    """Take the head camera's picture now; the answer comes from a thread, while the arm already lifts its hand: call .result().
    Where cube and bowl stand, or None: then the wrist camera has the first look."""
    import head
    z = head.snap(robot)

    def work():
        try:
            s = head.find(robot, z)
        except (KeyError, RuntimeError) as x:              # not matched to this arm, or the head was turned
            print("head camera:", x, file=sys.stderr); return None
        return s if s["cube"] and s["bowl"] else None
    return ThreadPoolExecutor(1).submit(work)


def carry(log, want_in, first=None, free=None):
    """Look, pick up the cube, let it go in the bowl or on the free table beside it.
    first: where they stand, from head_look(); without it the arm flies over for a first look with the wrist camera.
    free: put it down there instead, wherever it is now."""
    import table
    place = table.use(send("state")["robot"]); move = free is not None; free = free if move else place["free"]
    if 10 < send("state")["gripper"] < 25.5:               # opening it would drop the cube wherever the arm is (2026-12-29: off the table)
        raise Stop("there is still something in the hand: take it out first")
    cmd("joints shoulder_lift=-60 elbow_flex=60 wrist_flex=80 speed=50"); cmd(f"grip pos={OPEN}");
    first = first and first.result(); log["by_head"] = bool(first)
    if not first:
        cmd(f"tip {LOOK.format(*place["look_in" if want_in else "look_out"])} speed=70 trims=0"); first = see("1_look")
    s = first; c, b = s["cube"], s["bowl"]; log["look"] = s
    if not c or not b:
        raise Stop("not seen on the table: " + " and ".join(n for n in ("cube", "bowl") if not s[n]))
    if c[4] == want_in and not move:
        raise Stop("the cube is already " + ("in the bowl" if want_in else "on the table"))
    if math.hypot(c[0], c[1]) > 33.5 or c[0] < 17:
        raise Stop(f"the cube is out of reach (x {c[0]:.0f}, y {c[1]:.0f} cm)")
    r = math.hypot(b[0], b[1]); near = (b[0] * (1 - 1.5 / r), b[1] * (1 - 1.5 / r))       # the middle is at the edge of the reach
    to, down = (near, DROP) if want_in else (free, GRAB + .3)
    if not want_in and math.dist(free, b[:2]) < 12:
        raise Stop("the bowl stands where the cube is to be put down")

    yaw = yaw_for(c, b, to, down); u = unit(yaw); floor = table.M["bowl"]["floor"] if c[4] else 0; log["yaw"] = yaw

    def tip(p, off, up, speed, more="", must=True):
        x, y = p[0] + off * u[0], p[1] + off * u[1]; z = table.on_table([[p[0], p[1], up]])[0][2]
        return cmd(f"tip x={x:.2f} y={y:.2f} z={max(z, lowest()):.2f} yaw={yaw:.1f} speed={speed} {more}", must)
    tip(c, HOLD + GAP, 9.6, 60, "trims=2")
    d = see("2_above", c[4])["cube"]; log["above"] = d            # on the way down: closer, so better; only a small correction is believed
    off = math.dist(d[:2], c[:2]) if d else 0
    if d and off < 2.5:
        c = d; turn = (d[2] - yaw + 45) % 90 - 45; yaw += turn if abs(turn) < 12 else 0; u = unit(yaw)
    else:                                                  # never go down on the first picture alone (2026-12-29: 4 cm off)
        raise Stop(f"two pictures disagree about the cube by {off:.1f} cm" if d else "the cube is not where the first picture put it")
    if off > .7:                                           # over the right place first, or the finger lands on the cube
        tip(c, HOLD + GAP, 7, 40, "trims=0 keep=1")
    tip(c, HOLD + GAP, GRAB + floor, 20, "trims=1 keep=1"); g = cmd("grip soft=3"); log["grip"] = g["gripper"], g.get("load")
    tip(c, HOLD + GAP, OVER, 40, "trims=1")
    if send("state")["gripper"] < 11:
        (PICS / "3_empty.jpg").write_bytes(frame("wrist")); raise Stop("the fingers closed on nothing")
    tip(to, HOLD, OVER, 45, "trims=1"); tip(to, HOLD, down, 30, "trims=1 keep=1", False)
    held = send("state")["gripper"] > 11; (PICS / "3_over.jpg").write_bytes(frame("wrist"))
    cmd(f"grip pos={OPEN}"); tip(to, HOLD, OVER, 45, "trims=0", False)
    if not held:
        raise Stop("the cube slipped out on the way")
    return "the cube was let go " + ("over the bowl" if want_in else "on the table")


def clear(c, u, others):
    """Room (cm) around the two open fingers at cube c, jaw direction u, to the nearest other cube."""
    best = 9.
    for d in [2 + .4 * k for k in range(5)] + [-2 - .5 * k for k in range(10)]:
        p = c[0] + d * u[0], c[1] + d * u[1]
        for o in others:
            v = unit(o[2]); dx, dy = p[0] - o[0], p[1] - o[1]
            best = min(best, math.hypot(max(abs(dx * v[0] + dy * v[1]) - 1.95, 0), max(abs(dy * v[0] - dx * v[1]) - 1.95, 0)) - .9)
    return best


def tip(p, off, u, yaw, up, speed, more="", must=True):
    """Fingertip `off` cm along u from the place p on the table, `up` cm above it."""
    import table
    x, y = p[0] + off * u[0], p[1] + off * u[1]; z = table.on_table([[p[0], p[1], up]])[0][2]
    return cmd(f"tip x={x:.2f} y={y:.2f} z={max(z, lowest()):.2f} yaw={yaw:.1f} speed={speed} {more}", must)


def stack(log):
    """Every cube on the table onto one of them. The head camera says where they stand; one look from above corrects each grab.
    The most hemmed-in one stays where it is, as the lowest; the others are taken from the outside in, by two sides that are free
    (the owner's rule: never go for the one squeezed in between others)."""
    import table
    import head
    robot = send("state")["robot"]; table.use(robot); cs = head.towers(robot, head.snap(robot)); log["head"] = cs; log["steps"] = []
    tall = max((c for c in cs if c[3] > 5), key=lambda c: c[3], default=None); cs = [c for c in cs if c[3] < 5]
    if len(cs) < (1 if tall else 2):
        raise Stop(f"the head camera sees {len(cs)} cube(s) on the table")
    if 10 < send("state")["gripper"] < 25.5:
        raise Stop("there is still something in the hand: take it out first")
    gap = lambda a, b: math.dist(a[:2], b[:2]); n = len(cs)
    crowd = lambda c: sum(max(0, 9 - gap(c, o)) for o in cs if o is not c)
    base = tall or max(cs, key=crowd); H = 3.9; have = round(base[3] / H)              # a tower that stands already is built on
    todo = sorted((c for c in cs if c is not base), key=lambda c: gap(c, base)); top = base; n = have + len(todo); cs = [*todo, base]
    log["order"] = [[round(v, 1) for v in c[:2]] for c in [base, *todo]]

    def up_to(layer, h):                                   # fingertip height for a held cube whose bottom is h above layer cubes
        return layer * H + GRAB + h
    cmd("joints shoulder_lift=-60 elbow_flex=60 wrist_flex=80 speed=50"); cmd(f"grip pos={OPEN}")
    for i, c in enumerate(todo, have):                     # i: cubes under the place it goes to
        others = [o for o in cs if o is not c and o not in todo[:i - have + 1]]; ways = []
        for y in (c[2] + 90 * k for k in range(-2, 4)):
            u = unit(y); roll = (y - math.degrees(math.atan2(c[1], c[0] - 3.9)) - 178 + 180) % 360 - 180
            turn = (top[2] - y + 45) % 90 - 45; w = unit(y + turn)
            if -150 < roll < 50 and reach(top, w, up_to(i, .3)) and reach(top, w, up_to(i, LIFT + .7)) and reach(c, u, up_to(i, LIFT + .7)) and reach(c, u, GRAB):
                off, lean = level(c, u, HOLD + GAP, top, w, up_to(i, .3)); room = clear(c, u, others)
                if room > .2 and off < 5:
                    ways.append((min(room, 1.5) - abs(turn) / 200 - off / 5, y, lean, off))
        if not ways:
            raise Stop(f"cube {i}: no way to grab it and set it down flat without touching another, or out of reach")
        _, yaw, lean, off = max(ways); u = unit(yaw)

        tip(c, HOLD + GAP, u, yaw, max(9.6, up_to(i - 1, 5)) if i > 1 else 9.6, 60, "trims=2")
        if i > 1:
            tip(c, HOLD + GAP, u, yaw, 9.6, 50, "trims=1")
        got = see(f"{i}_above", near=[o[:2] for o in cs]); log["steps"].append({"head": c, "near": got, "lean": lean, "off_level": round(off, 1)})
        me = min(got, key=lambda g: gap(g, c), default=None)
        if not me or gap(me, c) > 2:
            raise Stop(f"cube {i} is not where the head camera put it")
        if i == 1 and gap(c, base) < 6:                    # both in one picture: their distance is exact
            b = min((g for g in got if g is not me), key=lambda g: gap(g, base), default=None)
            if b and gap(b, base) < 2:
                top = b
        turn = (me[2] - yaw + 45) % 90 - 45; yaw += turn if abs(turn) < 12 else 0; u = unit(yaw)
        if gap(me, c) > .7:
            tip(me, HOLD + GAP, u, yaw, 7, 40, "trims=0 keep=1")
        tip(me, HOLD + GAP, u, yaw, GRAB, 20, f"trims=1 keep=1 lean={lean}"); g = cmd("grip soft=3"); log["steps"][-1]["grip"] = g["gripper"], g.get("load")
        low = min(max(g["tip_cm"][2] - max(table.on_table([[me[0], me[1], GRAB]])[0][2], lowest()), 0), .7)    # the hand stops short going down: held that much lower
        tip(me, HOLD + GAP, u, yaw, up_to(i, LIFT + low), 40, "trims=1")
        if send("state")["gripper"] < 11:
            raise Stop(f"cube {i}: the fingers closed on nothing")
        yaw += (top[2] - yaw + 45) % 90 - 45; u = unit(yaw)
        tip(top, HOLD, u, yaw, up_to(i, LIFT + low), 40, "trims=2"); r = tip(top, HOLD, u, yaw, up_to(i, .3), 15, f"trims=2 keep=1 lean={lean}", False)
        if r["result"] != "ok":                            # it holds the cube: better a little tilted than standing there
            log["steps"][-1]["lean"] = "other"; r = tip(top, HOLD, u, yaw, up_to(i, .3), 15, "trims=2 keep=1", False)
        (PICS / f"{i}_put.jpg").write_bytes(frame("wrist")); log["steps"][-1]["put"] = r["tip_cm"]
        cmd(f"grip pos={OPEN}"); tip(top, HOLD + .4, u, yaw, up_to(i, .3), 15, f"trims=0 keep=1 lean={lean}", False); tip(top, HOLD + .4, u, yaw, up_to(i, 4), 40, "trims=0", False)
    send("home"); seen = [c for c in head.towers(robot, head.snap(robot)) if gap(c, base) < 2.5]; log["end"] = seen
    if not seen or abs(max(c[3] for c in seen) - n * H) > 1.2:
        raise Stop(f"it is not {n} high: the head camera sees the top at {[round(c[3], 1) for c in seen]} cm")
    return f"{n} cubes on top of one another"


def deep(lid_up):
    """How high above the table a foot is let go: on the table in the hole, or, over the box, just through the lid (the fingers do not fit in)."""
    return .3 if lid_up < 2 else lid_up - .8


def gap_to_box(k, u, lid, wide):
    """Room (cm) between the two fingers, open by `wide` with knob k between them, and the box or lid. The jaw opens 0.23 cm per step."""
    import numpy as np
    import shapes as S
    near = S.KNOB + .03 + MID; far = near - 2.3 - (wide - 8.2) * .234
    p = np.abs(S.back([(k[0] + d * u[0], k[1] + d * u[1]) for d in (near, near + 1, near + 1.8, far, far - .8, far - 1.6)], lid)) - 7.5
    return float((np.hypot(*np.maximum(p, 0).T) + np.minimum(p.max(1), 0)).min()) - .9


def pick(name, p, off, u, yaw, lean, wide, find, base=0., grips=(7, 12)):
    """THE way to grip a thing, whatever it is (2026-12-29: every skill had its own and each made the others' mistakes again).
    p: about where it is, from the head camera; base: how high above the table it stands; off, u, yaw: the fixed finger goes down `off` cm
    along u from it; wide: how far to open; find(picture, hand pose, guess, far) -> ((x, y), share, clear): where it is by the wrist
    camera; grips: the gripper's reading when it is held. Returns (where it is, the arm's answer, what was seen); the hand is still down.
      1. All the way down the wrist camera corrects the hand: the arm's own numbers are 1-2 cm off, differently at every reach.
      2. The height is felt, not reckoned: small steps until the hand stays 4 mm higher than told, then a little up. No pressing: that stalled the elbow.
      3. Something held has the right width. If not, let go and go up.
      4. First sideways, above everything, then down. Doing both at once a finger knocked a piece over, and the hand went on down
         beside it, closed on the edge of the box and dragged its lid off (2026-12-29). So: a thing that jumps by more than 6 mm between
         two looks has fallen, and on a box no finger goes below its upper side."""
    import table
    import numpy as np
    p = np.array(p[:2], float); goal = p + off * np.array(u); more = np.zeros(2); seen = {"looks": [], "felt": []}

    def step(up, speed, how="trims=0"):
        """The fingertip over `goal`; where it stops beside it, it is asked for that much more the next time."""
        x, y = goal + more; z = table.on_table([[*goal, base + up]])[0][2]
        f = table.flat(np.array(cmd(f"tip x={x:.2f} y={y:.2f} z={z:.2f} yaw={yaw:.1f} speed={speed} {how} lean={lean}")["tip_cm"])); more[:] = np.clip(more + .6 * (goal - f[:2]), -1.2, 1.2)
        return f[2] - base

    def back(why):
        tip(p, off, u, yaw, base + 7.5, 40, "trims=0", False); cmd("grip pos=2"); raise Stop(f"{name}: {why}; went up again {seen}")

    def look(n, far, wait):
        """How far the thing is from where it was thought to be, cm; the hand's goal follows it."""
        im, T = shot(f"{name}_look{n}", wait); q, share, clear = find(im, T, p, far); q = np.array(q); off_by = float(np.hypot(*(q - p))); seen["looks"].append([round(off_by, 2), round(share, 2), round(clear, 2)])
        if share < .33 or clear < (.08 if far > 1 else .03):
            back("the wrist camera does not find it")
        if n > 2 and off_by > .6:
            back("it has moved or fallen over")
        p[:] = q; goal[:] = p + off * np.array(u); return off_by
    cmd(f"grip pos={wide}"); tip(p, off, u, yaw, base + 7.5, 60, "trims=1")
    if step(6.5, 40, "trims=1") > 7.6:
        back("a finger stands on something high")
    look(0, 2.6, .3); step(6.5, 30)                        # sideways only, the fingers are still above the knob
    if look(1, 1.5, .15) > .3:
        step(6.5, 25)
        if look(2, 1., .15) > .5:
            back("the hand does not get over it")
    step(5.3, 25); look(3, .9, .1); step(4.6, 20); look(4, .9, .1); up = 4.; new = step(up, 15); look(5, .9, .05); lag = new - up; seen["felt"].append(round(new, 1))
    while up > (1.2 if base else -1):                      # it sags or hangs by about the same all the way; when it stays higher than that, it touches
        up -= .4; new = step(up, 15); seen["felt"].append(round(new, 1))
        if new - up - lag > .4:
            break
        lag = min(lag, new - up) if new - up < lag else lag + .3 * (new - up - lag)
        if up > 2.3:
            look(6, .9, .05)
    else:
        back("went down as far as allowed and touched nothing")
    if new > 3.4:                                          # on top of the knob it would be about 4.3; the foot was met at 1.4 to 2.9
        back(f"a finger stands on something, {new:.1f} cm up by the arm's numbers")
    step(new + .4 - lag, 15); (PICS / f"{name}_open.jpg").write_bytes(frame("wrist")); g = cmd("grip soft=3"); (PICS / f"{name}_shut.jpg").write_bytes(frame("wrist"))
    if not grips[0] < g["gripper"] < grips[1]:             # at 19 a finger was caught on the box and the hand was empty
        cmd(f"grip pos={wide}"); back(f"the fingers stopped at {g['gripper']:.0f}, that is not it")
    return p, g, seen


def way(kind, at, hole, others, lid, base=0.):
    """How to turn the hand for a piece at `at` that goes to `hole`: (yaw at the piece, yaw at the hole, the piece's angle there, lean, off level, how wide to open).
    The knob is round, so any side of it will do: one where the hand can hang straight at both ends, so the foot stays flat."""
    import shapes as S
    sym, k = S.KINDS[kind][2], S.knob(kind, at); hold = S.KNOB + .03; ways = []; lid_up = lid[4]; beside = -9
    for y in range(-180, 180, 15):
        for turn in ([0, 25, -25, 50, -50] if sym == 1 else [S.near_turn(hole[2] - at[2], sym) + sym * j for j in range(-2, 3)]):
            t = S.knob(kind, (*hole[:2], at[2] + turn)); u, w = unit(y), unit(y + turn)
            roll = [(a - math.degrees(math.atan2(p[1], p[0] - 3.9)) - 178 + 180) % 360 - 180 for a, p in ((y, k), (y + turn, t))]
            room = min([math.dist((k[0] + d * u[0], k[1] + d * u[1]), o) - 2 for o in others for d in (2, 1, -2, -3, -4, -5)], default=9)
            if not all(-145 < r < 45 for r in roll) or room < .3:
                continue
            wide, box = (OPEN_KNOB[0], 9) if base else next(((o, b) for o in OPEN_KNOB if (b := gap_to_box(k, u, lid, o)) > .5), (0, gap_to_box(k, u, lid, OPEN_KNOB[-1]))); beside = max(beside, box)
            if box > .5:
                ways.append((abs(roll[0] + 50) + abs(roll[1] + 50) - 20 * min(room, 2) + 60 * (wide < OPEN_KNOB[0]), y, turn, k, u, t, w, wide))
    if not ways and beside > -9:
        raise Stop(f"{kind}: no room for the fingers beside the box; put the piece a few cm further from it")
    best = (99, None)
    for _, y, turn, k, u, t, w, wide in sorted(ways, key=lambda v: v[0])[:12]:
        if reach(t, w, GRAB + lid_up + CARRY) and reach(k, u, GRAB + lid_up + CARRY):
            off, lean = level(k, u, hold + MID, t, w, GRAB + deep(lid_up), hold=hold, down_from=1.6); best = min(best, (off, (y, y + turn, at[2] + turn, lean, off, wide)), key=lambda v: v[0])
            if off < 1:
                break
    if best[0] > 4:
        raise Stop(f"{kind}: cannot be gripped here and set down flat in its hole; put the piece or the lid nearer")
    return best[1]


def shapes(log, *kinds):
    """Every piece of the shape box into its hole. The head camera says where lid and pieces stand. On the way, over the hole, one picture of
    the wrist camera tells how the piece really sits in the fingers and where the hole really is; only that is corrected."""
    import numpy as np
    import head
    import shapes as S
    import table
    robot = send("state")["robot"]; table.use(robot)
    if 5 < send("state")["gripper"] < 25.5:
        raise Stop("there is still something in the hand: take it out first")
    cmd("joints shoulder_lift=-60 elbow_flex=60 wrist_flex=80 speed=50"); cmd("joints shoulder_pan=-70 speed=50")      # folded in front it hides what stands near
    s = S.scene(robot, head.snap(robot)); lid = s["lid"]; log["head"] = s; log["steps"] = []; log["table"] = round(table.M["z"], 2)
    if not lid:
        raise Stop("the head camera does not see the lid of the shape box")
    todo = sorted((p for p in s["pieces"] if p[2] in ("table", "on") and (not kinds or p[0] in kinds)), key=lambda p: list(S.KINDS).index(p[0]))
    if not todo:
        raise Stop("no such piece lies beside the lid")
    hold = S.KNOB + .03
    for kind, at, where in todo:
        step = {"kind": kind, "from": at}; log["steps"].append(step)
        hole = S.hole_pose(lid, kind); k = S.knob(kind, at)
        base = lid[4] if where == "on" else 0.             # it lies on the box, from a miss before
        yaw, yaw2, angle, lean, off, wide = way(kind, at, hole, [o for o in s["knobs"] if math.dist(o, k) > 1], lid, base); high = GRAB + lid[4] + CARRY; u, w = unit(yaw), unit(yaw2); step["lean"], step["off_level"], step["wide"] = lean, round(off, 1), wide
        k0 = k; k, g, step["pick"] = pick(kind, k, hold + MID, u, yaw, lean, wide, lambda im, T, p, far: S.see_knob(im, T, p, S.TOP + base, far), base)
        step["grip"] = g["gripper"], g.get("load"); G = pose(send("state")); G[:3, 3] -= (table.on_table([[0, 0, base]])[0] - table.on_table([[0, 0, 0]])[0]) / 100; f = table.flat(G[:3, 3] * 100)      # as if it had stood on the table
        q = at[0] + f[0] - hold * u[0] - k0[0], at[1] + f[1] - hold * u[1] - k0[1], at[2]            # the closing finger pushed the knob to the other one
        tip(k, hold + MID, u, yaw, high, 40, "trims=0")
        if send("state")["gripper"] < 5:
            raise Stop(f"{kind}: lost it on the way up")
        tip(S.knob(kind, (*hole[:2], angle)), hold, w, yaw2, high, 45, "trims=1")
        more = np.zeros(2); step["looks"] = []; low = f[2] + deep(lid[4])

        def aim(n, quick):
            """Piece and hole in one picture of the wrist camera -> where the fingertip must go: (goal, turn)."""
            nonlocal q, lid, hole
            im, T = shot(f"{kind}_hole{n}", .15 if quick else .3); mine, e1, n1 = S.see_held(im, T, G, kind, q, quick); new, e2, n2, rim = S.see_lid(im, T, lid, S.shadow(kind, mine if n1 > .2 else q, G, T), kind, quick)
            step["looks"].append({"held": (mine, e1, n1), "lid": (new, e2, n2, rim)})
            if e1 < 3 and n1 > .3 and math.dist(mine[:2], q[:2]) < 1.3:
                q = mine
            if e2 < 3 and n2 > .4 and math.dist(new[:2], lid[:2]) < (1.2 if quick else 3.8):
                lid = new; hole = S.hole_pose(lid, kind)
            elif not quick:
                raise Stop(f"{kind}: the hole is not seen well enough, so not put down")
            turn = angle - q[2] + S.near_turn(hole[2] - angle, S.KINDS[kind][2]) if S.KINDS[kind][2] > 1 else yaw2 - yaw; a = np.radians(turn)
            return np.array(hole[:2]) + [[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]] @ (f[:2] - q[:2]), turn
        goal, turn = aim(1, False)
        for up, speed, eyes in ((low + 2.2, 35, 2), (low + 1.4, 20, 3), (low + .9, 15, 0), (low + .4, 12, 0), (low, 12, 0)):      # the motors stop a few mm beside the place asked for: ask again by that much
            r = tip(goal + more, 0, w, yaw + turn, up, speed, f"trims=1 keep=1 lean={lean}", False); h = table.flat(pose(send("state"))[:3, 3] * 100)
            if r["result"] == "ok":                        # refused = it has not moved, so there is nothing to learn from where it is
                more = np.clip(more + goal - h[:2], -1, 1)
                if h[2] - up > .6 and not eyes:            # it stands on the rim: no pressing
                    break
            if eyes:
                goal, turn = aim(eyes, True)
        step["down"] = {"in": bool(h[2] - f[2] < lid[4] - .25), "beside": round(float(np.hypot(*(goal - h[:2]))), 2), "above": round(float(h[2] - f[2]), 2)}
        r = send("state"); cmd(f"grip pos={r['gripper'] + 9:.0f}"); tip(goal, .3, w, yaw + turn, high, 35, "trims=0", False)      # open only a little: the next knob is near
    cmd("grip pos=2"); send("home"); z = head.snap(robot); end = S.scene(robot, z, lid); log["end"] = end; inn = [p[0] for p in end["pieces"] if p[2] == "in"]
    if lid[4] > 2:                                         # in the box they are out of sight: the knob must be seen down in the hole
        inn = S.filled(robot, z, lid) or []
    if missing := [p[0] for p in todo if p[0] not in inn]:
        raise Stop(f"in their holes: {', '.join(inn) or 'none'}; not: {', '.join(missing)}")
    return "all in their holes: " + ", ".join(inn)


SKILLS = {"put_in": lambda log: carry(log, True, head_look(send("state")["robot"])), "take_out": lambda log: carry(log, False, head_look(send("state")["robot"])),
          "stack": stack, "shapes": shapes}


def here(name, *more):
    """On the Pi, next to the motors."""
    t0 = time.time(); log = {}; PICS.mkdir(parents=True, exist_ok=True)
    for p in PICS.glob("*.jpg"):
        p.unlink()
    try:
        ok, said = True, SKILLS[name](log, *more)
    except Stop as x:
        ok, said = False, str(x)
    if not send("state").get("frozen"):
        send("home")
    (PICS / "4_end.jpg").write_bytes(frame("head"))
    print(json.dumps({"ok": ok, "said": said, "seconds": round(time.time() - t0, 1), "detail": log}))
    return 0 if ok else 1


def main(args):
    """On the PC."""
    import ledger
    import preflight
    if args[0] == "home":
        print(json.dumps({"ok": send("home")["result"] == "ok", "said": "folded"})); return 0
    if args[0] == "look":
        (OUT / "head.jpg").write_bytes(frame("head")); print(json.dumps({"ok": True, "said": "see figures/llm/head.jpg"})); return 0
    if args[0] not in SKILLS:
        print(json.dumps({"ok": False, "said": f"no command {args[0]} for the arm on the cart: look, take_out, put_in, stack, shapes, home"})); return 1
    pf = preflight.check()
    if not pf["ok"]:
        print(json.dumps({"ok": False, "said": "hardware problem: " + "; ".join(pf["problems"])})); return 1
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "pi", f"cd ~/so101/repo && ../venv/bin/python tools/llm/cart_arm_skills.py --here {' '.join(args)}"],
                       capture_output=True, text=True, timeout=180)
    try:
        out = json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        out = {"ok": False, "said": "no answer from the Pi: " + r.stderr.strip()[-300:], "seconds": None}
    PICS.mkdir(parents=True, exist_ok=True)
    for p in PICS.glob("*.jpg"):
        p.unlink()
    subprocess.run(["scp", "-q", "-o", "BatchMode=yes", "pi:so101/repo/figures/llm/cart_arm/*.jpg", str(PICS)], timeout=60)
    ledger.record("skill", cmd=" ".join(args), ok=out["ok"], said=out["said"], seconds=out["seconds"], cart_arm=True, detail=out.get("detail"))
    print(json.dumps(out)); return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(here(*sys.argv[2:]) if sys.argv[1:2] == ["--here"] else main(sys.argv[1:] or ["look"]))
