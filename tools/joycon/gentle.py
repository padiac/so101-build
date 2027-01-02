"""Between XLeRobot's program and the motors, so that nothing is sudden (the owner, 2027-01-01: the start and Home shot off, a trembling hand went into the arm).
Gentle: every joint starts softly and stops softly; a far jump (start, Home, +) goes at JUMP, following the sticks at most at FAST.
Arms: + lifts the right arm out of its rest or folds it again, - the left one; the owner wanted them apart (theirs: + sends both to the start pose).
Steady: the wrist follows the tilt of the Joy-Con only when it has moved by more than a tremble."""
import json
import os
import signal
import time

FAST = {"wrist": 45., "gripper": 25., "head": 150.}          # degrees/s, about; the other joints 50: near the body the elbow needs that for a hand of 6 cm/s
JUMP, FAR = 25., 15.                                       # degrees/s, degrees
SOFT, NEAR = 100., .2                                      # degrees/s gained per second; s it stays behind, which makes the soft stop


HEAD = 3000., .05                                          # the same two for the head: as quick as theirs, the owner found half too slow


class Gentle:
    def __init__(self):
        self.at, self.v, self.t, self.jump = {}, {}, 0., set()

    def __call__(self, action, now, t=None, slow=()):
        """action: what theirs wants, {"left_arm_elbow_flex.pos": ..}; now: () -> where the joints are, asked only when it starts."""
        t = time.perf_counter() if t is None else t; dt = min(t - self.t, .1); self.t = t; out = dict(action)
        for k, goal in action.items():
            if not k.endswith(".pos"):
                continue
            if k not in self.at:
                self.at.update({n: float(x) for n, x in now().items() if n not in self.at}); dt = 0.
            off = goal - self.at[k]; v = self.v.get(k, 0.)
            if abs(off) > FAR or k.startswith(tuple(slow)):
                self.jump.add(k)
            elif abs(off) < 1:
                self.jump.discard(k)
            top = next((s for n, s in FAST.items() if n in k), 50.); top = min(top, JUMP) if k in self.jump else top
            soft, near = HEAD if "head" in k else (SOFT, NEAR); want = max(-top, min(top, off / near)); v += max(-soft * dt, min(soft * dt, want - v))
            if abs(off) < .05 and abs(v) < 2:
                v = 0.; self.at[k] = goal
            self.v[k] = v; self.at[k] += v * dt; out[k] = self.at[k]
        return out


PRESSED = []                                               # "left" / "right", put in by the Joy-Con threads
press = PRESSED.append
VIA = {"shoulder_lift": -25., "elbow_flex": 15., "wrist_flex": 60., "wrist_roll": 0.}      # up and close to the body, on the way to the rest
HOT, COOL = 45, 40


class Arms:
    """What each arm does: "off" (folded, no power), "up" (follows its Joy-Con), "via" and "fold" (on its way to the rest). The head has only "up" and, when hot, "off"."""

    def __init__(self, robot):
        self.r, self.gentle, self.state, self.rest, self.checked, self.hot = robot, Gentle(), {}, {}, 0., set()
        self.of = {"left": (robot.bus1, robot.left_arm_motors), "right": (robot.bus2, robot.right_arm_motors), "head": (robot.bus2, robot.head_motors)}

    def power(self, side, on):
        bus, motors = self.of[side]
        if on:                                             # from where it is, not to where it was last told
            at = bus.sync_read("Present_Position", motors, num_retry=5); bus.sync_write("Goal_Position", at)
            for m, x in at.items():
                self.gentle.at[m + ".pos"] = float(x); self.gentle.v[m + ".pos"] = 0.
        for m in motors:
            try:
                (bus.enable_torque if on else bus.disable_torque)(m, num_retry=5)
            except Exception as e:                         # an overloaded gripper refuses
                print("[ARMS]", m, e, flush=True)

    def go(self, side, state):
        print(time.strftime("[ARMS] %H:%M:%S"), side, state, flush=True); self.state[side] = state

    def heat(self, t):
        if t - self.checked < 10:
            return
        self.checked = t
        for side, (bus, motors) in self.of.items():
            T = [max(bus.sync_read("Present_Temperature", motors, normalize=False, num_retry=3).values()) for _ in range(2)]      # one reading may be corrupt
            if min(T) >= HOT and side not in self.hot:
                self.hot.add(side); print("[ARMS]", side, "is hot:", T, flush=True)
                if side == "head":
                    self.power(side, False); self.go(side, "off")
                elif self.state[side] == "up":
                    self.go(side, "via")
            elif max(T) < COOL and side in self.hot:
                self.hot.discard(side)
                if side == "head":
                    self.power(side, True); self.go(side, "up")

    def __call__(self, action, t=None):
        t = time.perf_counter() if t is None else t
        if not self.state:                                 # the program has just started, everything lies folded
            at = self.r.get_observation(); self.state = {"left": "off", "right": "off", "head": "up"}
            for side in ("left", "right"):
                self.rest[side] = {m + ".pos": float(at[m + ".pos"]) for m in self.of[side][1] if "gripper" not in m}; self.power(side, False)
        while PRESSED:
            side = PRESSED.pop(0); s = self.state[side]
            if s == "up":
                self.go(side, "via")
            elif side in self.hot:
                print("[ARMS]", side, "rests until it is below", COOL, flush=True)
            else:
                if s == "off":
                    self.power(side, True)
                self.go(side, "up")
        self.heat(t); out = dict(action)
        for side, (_, motors) in self.of.items():
            s = self.state[side]
            if s in ("via", "fold"):
                to = self.rest[side] if s == "fold" else {k: VIA.get(k[len(side) + 5:-4], self.gentle.at[k]) for k in self.rest[side]}; out.update(to)
                if all(abs(to[k] - self.gentle.at[k]) < 1 for k in to):
                    if s == "via":
                        self.go(side, "fold"); out.update(self.rest[side])
                    else:
                        self.go(side, "off"); time.sleep(.3); self.power(side, False)
            if self.state[side] == "off":
                for m in motors:
                    out.pop(m + ".pos", None)
        return self.gentle(out, self.r.get_observation, t, slow=[s for s in ("left", "right") if self.state[s] != "up"])


TOLD = [0., {}]


def note(obs, arms, where="/dev/shm/xle_state.json"):
    """20 times a second, for record.py: where everything is and where it was sent."""
    if time.time() - TOLD[0] < .05:
        return
    TOLD[0] = time.time(); s = {"t": TOLD[0], "arms": arms.state, "at": {k: round(float(v), 3) for k, v in obs.items() if k.endswith((".pos", ".vel"))}, "goal": {k: round(float(v), 2) for k, v in arms.gentle.at.items()}}
    try:
        with open(where + ".new", "w") as f:
            json.dump(s, f)
        os.replace(where + ".new", where)
    except OSError:
        pass


class Steady:
    def __init__(self, play=2.):                           # degrees of the hand; the Joy-Con has to tilt by twice that
        self.play, self.x = play, None

    def __call__(self, *x):
        self.x = list(x) if self.x is None else [o + max(0., abs(n - o) - self.play) * (1 if n > o else -1) for n, o in zip(x, self.x)]
        return self.x


if __name__ != "__main__":                                 # the keys from outside: kill -USR1 is +, -USR2 is -
    signal.signal(signal.SIGUSR1, lambda *_: press("right")); signal.signal(signal.SIGUSR2, lambda *_: press("left"))
else:
    import math
    K = "left_arm_elbow_flex.pos"
    for name, a, path, most in (("start", 97, lambda t: 0, 25), ("home", -60, lambda t: 0, 25), ("stick held 1 s", 0, lambda t: min(t, 1) * 45, 50)):
        g, x = Gentle(), [a]; g({K: a}, lambda: {K: a}, .98)
        for i in range(600):
            x.append(g({K: path(i / 50)}, None, 1 + i / 50)[K])
        v = [(q - p) * 50 for p, q in zip(x, x[1:])]; end = path(99); done = next(i for i in range(600) if all(abs(z - end) < 1 for z in x[i:])) / 50
        over = max((z - end) * (1 if a <= end else -1) for z in x); jerk = max(abs(q - p) for p, q in zip(v, v[1:])) * 50
        print(f"{name}: fastest {max(map(abs, v)):.0f} degrees/s, gains at most {jerk:.0f} a second, there after {done:.1f} s, {over:.1f} too far"); assert max(map(abs, v)) <= most + .5 and over < 2 and jerk <= 230      # the last snap onto the goal, under 2 degrees/s, counts too
    g, x = Gentle(), [0.]; g({"head_motor_1.pos": 0.}, lambda: {"head_motor_1.pos": 0.}, 1 - 1 / 65)
    for i in range(130):
        x.append(g({"head_motor_1.pos": min(i, 32) * 2.}, None, 1 + i / 65)["head_motor_1.pos"])
    print(f"head, key held half a second: fastest {max(q - p for p, q in zip(x, x[1:])) * 65:.0f}, {64 - x[33]:.0f} left to go when the key is let go, {max(x) - 64:.1f} too far"); assert 64 - x[33] < 12 and max(x) < 66 and abs(x[-1] - 64) < .5
    s = Steady(); y = [s(1.5 * math.sin(i / 5), 0)[0] for i in range(300)]; print("trembling by 1.5 either way moves the hand", round(max(y) - min(y), 2)); assert max(y) - min(y) < 1.1
    assert abs(s(30, 0)[0] - 28) < .01

    J = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]; REST = dict(zip(J, (10, -98, 97, 77, 0, 2)))

    class Bus:
        def __init__(self, at): self.at, self.on, self.T = dict(at), set(), 35
        def sync_read(self, what, motors, **k): return {m: self.T if "Temp" in what else self.at[m] for m in motors}
        def sync_write(self, what, x): self.at.update({m: v for m, v in x.items() if m in self.on})
        def enable_torque(self, m, **k): self.on.add(m)
        def disable_torque(self, m, **k): self.on.discard(m)

    class Robot:
        left_arm_motors, right_arm_motors, head_motors = [f"left_arm_{j}" for j in J], [f"right_arm_{j}" for j in J], ["head_motor_1", "head_motor_2"]
        def __init__(self):
            self.bus1 = Bus({f"left_arm_{j}": x for j, x in REST.items()}); self.bus2 = Bus({**{f"right_arm_{j}": x for j, x in REST.items()}, "head_motor_1": 0, "head_motor_2": 0})
            for b in (self.bus1, self.bus2): b.on = set(b.at)
        def get_observation(self): return {m + ".pos": x for b in (self.bus1, self.bus2) for m, x in b.at.items()}
    r = Robot(); a = Arms(r); clock = [100.]; want = {m + ".pos": 0. for m in r.left_arm_motors + r.right_arm_motors + r.head_motors}

    def run(secs):
        for _ in range(int(secs * 50)):
            clock[0] += .02; o = a(want, clock[0])
            for b in (r.bus1, r.bus2): b.sync_write("Goal_Position", {k[:-4]: v for k, v in o.items() if k[:-4] in b.at})
    lift = lambda s: (r.bus1 if s == "left" else r.bus2).at[f"{s}_arm_shoulder_lift"]; on = lambda s: f"{s}_arm_elbow_flex" in (r.bus1 if s == "left" else r.bus2).on
    run(3); assert not on("left") and not on("right") and lift("left") == lift("right") == -98                                  # nothing moves by itself
    press("right"); run(6); assert on("right") and abs(lift("right")) < 1 and not on("left") and lift("left") == -98             # + only the right one
    press("left"); run(6); press("right"); run(9); assert not on("right") and abs(lift("right") + 98) < 1.1 and abs(lift("left")) < 1      # + again folds it, the left one stays up
    press("left"); run(1); press("left"); run(6); assert abs(lift("left")) < 1                                                   # thought better of it on the way
    r.bus1.T = 46; run(20); assert not on("left"); press("left"); run(2); assert not on("left"); r.bus1.T = 38; run(11); press("left"); run(6); assert on("left") and abs(lift("left")) < 1
    print("both arms, each by its own key: all right")
