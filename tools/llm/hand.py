"""What the hand of an arm on the cart can do: pick a thing up, put it down, go home. One copy, for every thing and every task.

    a thing   Thing(...): its measures and how the wrist camera finds it. Only data, no motion.
    the hand  this file. Heights and openings are worked out from the thing's measures and from what the hand measured itself
              ("hand" in robots/<name>.json); no skill has numbers of its own for them.
    a task    cart_arm_skills.py: which thing goes where.

The rules, each paid for once on the real arm:
  pick   first sideways above the thing, then down; the wrist camera corrects the hand all the way (the arm's own numbers are 1-2 cm off)
         and stops it if the thing jumps. By the upper half, as a person would: not down to the foot or the table; what is between the fingers must be as wide as the thing.
  put    the thing's own height counts, not the fingers': lowered until it hangs CLEAR over the ground, or touches something, whichever
         comes first; then not one step more (cubes.put, cubes.place on the desk did the same).
  home   never with something in the hand.
"""
import math
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "kinematics")]
import table  # noqa: E402
import arm  # noqa: E402
from arm import send  # noqa: E402

PICS = HERE.parents[1] / "figures" / "llm" / "cart_arm"
CLEAR = .4                                  # cm, a thing still hangs this far over the ground when it is let go
FINGER = 1.3                                # cm, the ends of the fingers are this far below the "tip" of the arm's numbers
WRONG = 2.2                                 # cm, how far off the arm's numbers may be in height before the hand has felt anything
NEAR = .5                                   # cm between the fixed finger and the thing before the hand closes
HOLDS = 10                                  # % load of the gripper: less than this and nothing is held, whatever the opening says (cubes.py: 929 grasps)
TOUCH = .3                                  # cm, the hand stays this much higher than told, against the step before: it touches


class Stop(Exception):
    pass


@dataclass
class Thing:
    """Measures in cm. width: where it is gripped; height: of its top; under: how high whatever sticks out below the grip is (the foot of a
    knob), 0 if nothing does. find(picture, hand pose, guess, how far off at most, height it stands at) -> ((x, y), share seen, how clear), and if it
    also sees how the thing is turned, the yaw to grip it with. slack: cm the fingers may stop off that width."""
    name: str
    width: float
    height: float
    under: float
    find: Callable
    slack: float = .26

    def grip(self):                                        # height of the tip when gripping: finger ends half way up what sticks out over its foot, never at the foot
        return FINGER + (self.under + self.height) / 2

    def above(self):                                       # height at which the fingers pass over it, even with the arm's numbers wrong
        return self.height + FINGER + WRONG


@dataclass
class Held:
    """What is in the hand. hang: from its bottom up to the fingertip, as measured when it was gripped."""
    thing: Thing
    hang: float
    place: tuple                                           # where it stood: p, u, yaw, height of the ground there


HELD = None


# ---- moves ----

def frame(camera):
    camera = f"{arm.ARM}_wrist" if camera == "wrist" and arm.ARM else camera
    try:
        return urllib.request.urlopen("http://127.0.0.1:8765/frame/" + camera, timeout=5).read()
    except OSError as x:                                   # its plug came off in the middle of a move and the last picture was taken for a new one (2026-12-29)
        raise Stop(f"the {camera} camera gives no new picture: check its cable") from x


KNOWN = {}


def reaches(points, yaw):
    """Does this arm get to all of these (x, y, height over the table) with this yaw? By the same limits as the arm itself: its joints' own, and the wrist as far as its camera cable allows."""
    import arm_server as A
    m = table.M["hand"]; zero = np.array([0, *m.get("zero", (0, 0, 0)), 0]); lo, hi = np.r_[A.LO[:3], -30, A.LO[4]] + zero, A.HI[:5] + zero; r0, r1 = m.get("roll", (A.LO[4], A.HI[4])); yaw = (yaw + 180) % 360 - 180

    def one(x, y, h):
        key = (arm.ARM, round(x, 1), round(y, 1), round(h, 1), round(yaw)); z = table.M["z"]
        if key not in KNOWN:                               # asked hundreds of times over; out of reach costs over a second each, so what is plainly too far is not worked out (38 cm: 34 from the shoulder)
            q = A.ik_fast(x, y, z + h, yaw, (0, 6, 12, 20))[0] if np.hypot(x - A.BASE_X, y) < 34 else None
            KNOWN[key] = q is not None and bool((q >= lo + .5).all() and (q <= hi - .5).all() and r0 + 1 < q[4] < r1 - 1)
        return KNOWN[key]
    return all(one(*p) for p in points)


def cmd(text, must=True):
    r = send(text)
    if r["result"] != "ok" and (must or r["result"].startswith(("frozen", "error"))):
        raise Stop(f"{text}: {r['result']}")
    return r


def pose(state):
    """Gripper pose (metres) from an answer of the arm server."""
    from so101_kinematics import RobotKinematics
    return RobotKinematics().forward_kinematics(np.array(list(state["joints"].values())[:5]))


def shot(name, wait=.3):
    """One picture of the wrist camera and the gripper's pose. The arm has just stopped."""
    import cv2
    time.sleep(wait); T = pose(send("state")); jpg = frame("wrist"); (PICS / f"{name}.jpg").write_bytes(jpg)
    return cv2.imdecode(np.frombuffer(jpg, np.uint8), 1), T


def unit(yaw):
    return math.cos(math.radians(yaw)), math.sin(math.radians(yaw))


def lowest():
    """The fingertip never goes lower than this: a little above the table, wherever the table is now (head.same)."""
    return table.M["z"] + .6


def tip(p, off, u, yaw, up, speed, more="", must=True):
    """Fingertip `off` cm along u from the place p on the table, `up` cm above it."""
    x, y = p[0] + off * u[0], p[1] + off * u[1]; z = table.on_table([[p[0], p[1], up]])[0][2]
    return cmd(f"tip x={x:.2f} y={y:.2f} z={max(z, lowest()):.2f} yaw={yaw:.1f} speed={speed} {more}", must)


def where(r):
    """x, y and height above the table of the fingertip, from an answer of the arm."""
    return table.flat(np.array(r["tip_cm"]))


# ---- fingers ----

def reads(width):
    """What the gripper reads with something that wide in it: a line through two things it has held."""
    (w1, g1), (w2, g2) = table.M["hand"]["held"]; return g1 + (width - w1) * (g2 - g1) / (w2 - w1)


def opens(reading):
    (w1, g1), (w2, g2) = table.M["hand"]["held"]; return w1 + (reading - g1) * (w2 - w1) / (g2 - g1)


def empty(r=None):
    return (r or send("state"))["gripper"] < table.M["hand"]["empty"]


def side(thing, wide):
    """From the middle of the thing to the fixed finger's face: that finger goes down close beside it and the other one closes. With the
    hand centred the closing finger pushed the star 1.5 cm by the top of its knob, and it popped out (2026-12-29)."""
    return thing.width / 2 + min(NEAR, (opens(wide) - thing.width) / 2)


# ---- the four things a hand does ----

class Touch:
    """Told step by step how high the hand was sent and how high it is: True once something holds it up."""
    def __init__(self):
        self.lag = None

    def __call__(self, told, got):
        lift = got - told
        if self.lag is not None and lift - self.lag > TOUCH:
            return True
        self.lag = lift if self.lag is None else min(self.lag, lift) if lift < self.lag else self.lag + .3 * (lift - self.lag)
        return False


def pick(thing, p, u, yaw, wide, lean=0, ground=0.):
    """Grip the thing that stands at about p on `ground`. The hand is still down afterwards. Returns (where it was, what was seen)."""
    global HELD
    off = side(thing, wide); p = np.array(p[:2], float); goal = p + off * np.array(u); more = np.zeros(2); seen = {"looks": [], "felt": []}; n = [0]

    def go(up, speed):
        """The fingertip over `goal`; where it stops beside it, it is asked for that much more the next time."""
        z = table.on_table([[*goal, ground + up]])[0][2]
        for k in (1, .5, 0):                               # at the end of its reach it goes without the few mm more: it stood right over a cube and gave up (2026-12-30)
            x, y = goal + k * more; r = cmd(f"tip x={x:.2f} y={y:.2f} z={z:.2f} yaw={yaw:.1f} speed={speed} trims=0 lean={lean}", False)
            if not r["result"].startswith("refused"):
                break
        if r["result"] != "ok":
            back(r["result"])
        f = where(r); more[:] = np.clip(more + .6 * (goal - f[:2]), -1.2, 1.2); return f[2] - ground

    def back(why):
        cmd(f"grip pos={wide}"); tip(p, off, u, yaw, ground + thing.above() + 1, 30, "trims=0", False); raise Stop(f"{thing.name}: {why}; let go and went up {seen}")

    def look(far):
        nonlocal yaw, u
        im, T = shot(f"{thing.name}_look{n[0]}", .3 if not n[0] else .1); n[0] += 1; q, share, clear, *turn = thing.find(im, T, p, far, ground); q = np.array(q); d = float(np.hypot(*(q - p))); seen["looks"].append([round(float(v), 2) for v in (d, share, clear)])
        if share < .33 or clear < (.08 if far > 1 and share < .65 else .03):
            back("the wrist camera does not find it")
        if turn:
            yaw, u = turn[0], unit(turn[0])
        p[:] = q; goal[:] = p + side(thing, wide) * np.array(u); return d
    cmd(f"grip pos={wide}"); tip(p, off, u, yaw, ground + thing.above() + 1, 60, "trims=1"); up = thing.above()
    if go(up, 40) > up + 1.1:
        back("a finger stands on something high")
    look(1.8); go(up, 30)
    for _ in range(2):                                     # sideways only, until the hand is over it
        if (d := look(1.5)) < .3:
            break
        go(up, 25)
    if d > .5:
        back("the hand does not get over it")
    feel, end, beside = Touch(), thing.grip(), thing.height + FINGER
    while up > end:                                        # nothing is to be touched on the way: the fingers stay clear of its foot and of the table
        fast = up > beside + .4; up = max(up - (.8 if fast else .4), end); h = go(up, 20 if fast else 15); seen["felt"].append(round(float(h), 1))
        if feel(up, h) and not fast:
            if h < thing.height + FINGER - .5:             # far enough down its sides already: that is its own foot; a little up, and close
                h = go(h + .3, 15); end = h; break
            back(f"a finger touched something {h:.1f} cm up")
        if up > beside and look(.9) > .6:                  # once it is between the fingers there is nothing left to correct, and their shadow spoils the picture
            back("it has moved or fallen over")
    low = end
    for _ in range(3):                                     # the hand hangs a little higher than told; 3 mm too high and only the end of a knob was held (2026-12-30)
        if h < end + .15 or feel(low, h) and h < beside - .5:
            break
        low -= h - end; h = go(max(low, end - .8), 15)
    seen["felt"].append(round(float(h), 1))
    r = cmd("grip soft=3"); seen["grip"], seen["load"] = r["gripper"], r.get("load", 0)
    if seen["load"] < HOLDS:                               # the opening alone was right twice with an empty hand
        back(f"nothing is held: load {seen['load']} %")
    if abs(opens(r["gripper"]) - thing.width) > thing.slack:
        back(f"the fingers stopped at {r['gripper']:.1f}, that is not {thing.width} cm wide")
    HELD = Held(thing, float(where(r)[2] - ground), (p.copy(), u, yaw, ground)); (PICS / f"{thing.name}_shut.jpg").write_bytes(frame("wrist")); return p, seen


def rise(up, lean):
    """Straight up with what is held until the fingertip really is `up` cm over the table. Far out the arm sags: told 5 cm it rose 1.4, went
    across like that and swept the box aside (2026-12-30)."""
    s = send("state"); at = where(s)[:2]; yaw = s["yaw"]; ask = up
    for _ in range(4):
        h = where(tip(at, 0, unit(yaw), yaw, ask, 35, f"trims=0 lean={lean}", False))[2]
        if h > up - .7:
            if cmd("grip soft=3").get("load", 0) < HOLDS:  # the fingers stay where they were when a thing slips out, so ask them again
                forget(); raise Stop("it slipped out of the hand on the way up")
            return
        ask += min(up - h, 4)
    raise Stop(f"it does not get higher than {h:.1f} cm here, {up:.1f} are needed to go across")


def leave(up):
    """From home straight up before it goes anywhere: it set out low and swept the box beside its home aside (2026-12-30)."""
    s = send("state"); x, y, _ = s["tip_cm"]
    if where(s)[2] > up - 1:
        return
    for lean in (0, 12, 24):
        if tip((x, y), 0, unit(s["yaw"]), s["yaw"], up, 40, f"trims=0 lean={lean}", False)["result"] == "ok":
            return
    raise Stop("it cannot go straight up from here")


def ways(spots, prefer=90., yaws=None, leans=(0, 12, 24, 34, 44)):
    """Yaw and lean with which the hand, coming from above, reaches every spot (x, y, height of the tip over the table, cm it is beside the
    middle toward the fixed finger), with 2 cm to spare for what the camera corrects. The most upright first, then the nearest to `prefer`; yaws: only these."""
    import arm_server
    for lean in leans:
        for yaw in sorted(yaws or range(-180, 180, 30), key=lambda y: abs((y - prefer + 180) % 360 - 180)):
            u = unit(yaw); ok = True
            for x, y, up, off in spots:
                far = 1 + 2 / math.hypot(x, y); t = table.on_table([[x * far + off * u[0], y * far + off * u[1], up]])[0]; q, _ = arm_server.ik_fast(*t, yaw, (lean,)); ok = q is not None
                if not ok:
                    break
            if ok:
                return yaw, lean
    raise Stop("out of reach from above, at every lean and turn")


def move_over(thing, a, b, wide=26):
    """From place a to place b, both free table, gripped from above."""
    off = side(thing, wide); hold = thing.grip()
    yaw, lean = ways([(*a, thing.above() + 1, off), (*a, hold, off), (*a, hold + 6, off)]); p, seen = pick(thing, a, unit(yaw), yaw, wide, lean)
    tip(p, thing.width / 2, unit(yaw), yaw, hold + 6, 50, f"trims=0 lean={lean}")
    yaw, lean = ways([(*b, hold + 6, thing.width / 2), (*b, HELD.hang + CLEAR, thing.width / 2)], yaw); u = unit(yaw); at = np.array(b) + thing.width / 2 * np.array(u)
    tip(at, 0, u, yaw, hold + 6, 60, f"trims=0 lean={lean}"); lower(at, u, yaw, CLEAR, lean); let_go(at, u, yaw); return seen


def lower(at, u, yaw, bottom, lean=0, aim=None, start=2.5):
    """Bring what is held down until its bottom is `bottom` cm above the table, or until it touches something: no step more after that.
    at: where the fingertip goes. aim(near) -> (at, u, yaw), corrected on the way as long as it is up. Returns the height it touched at, or None."""
    end = bottom + HELD.hang; up = end + start; feel = Touch(); more = np.zeros(2); eyes = [up, end + start / 2] if aim else []
    while True:
        x, y = np.array(at) + more; z = table.on_table([[*at, up]])[0][2]; r = cmd(f"tip x={x:.2f} y={y:.2f} z={max(z, lowest()):.2f} yaw={yaw:.1f} speed=15 trims=0 lean={lean}"); h = where(r)
        if empty():
            forget(); raise Stop("it slipped out of the hand on the way down")
        if feel(up, h[2]):
            return float(h[2] - HELD.hang)
        if h[2] <= end + .1 or up <= end - WRONG:
            return None
        more = np.clip(more + .6 * (np.array(at) - h[:2]), -1, 1)
        if eyes and up <= eyes[0] + .01:
            eyes.pop(0); at, u, yaw = aim()
        up -= .25


def forget():
    global HELD
    HELD = None


def let_go(at, u, yaw, wide=None):
    """Open, go straight up, and see that nothing came along."""
    thing = HELD.thing; cmd(f"grip pos={wide or reads(thing.width + 2):.0f}"); up = where(send("state"))[2] + thing.height + 1
    tip(at, 0, u, yaw, up, 25, "trims=0", False)
    if not empty(cmd("grip pos=2")):
        HELD.hang += thing.height                          # clamped again, higher up on it: it hangs lower now, the touch will tell
        raise Stop(f"{thing.name}: it came up with the fingers")
    forget()


def put_back():
    """What is held goes back where it was picked up."""
    p, u, yaw, ground = HELD.place; at = p + (HELD.thing.width / 2) * np.array(u); tip(at, 0, u, yaw, ground + HELD.hang + 5, 35, "trims=0")
    lower(at, u, yaw, ground + CLEAR, start=3.5); let_go(at, u, yaw)


def home():
    """The only way home: with an empty hand."""
    if HELD:
        put_back()
    if not empty(cmd("grip soft=3")):                      # not known what it is: neither dropped from up here nor taken home
        raise Stop("something is still in the hand; stayed where it is")
    cmd("home")
