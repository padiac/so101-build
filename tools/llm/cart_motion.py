"""Head and wheels inside the arm server: speed limits, distances, stall check, stopping.

Distances come from the wheels' own angle sensors, not from time. A slipping wheel still counts as
driven, so the model has to look again after a move instead of trusting the number.

The motors have no time-out of their own: a wheel keeps its last speed when nobody talks to it. So a
speed only lasts while this loop runs, wheels are stopped at every start and exit, and the speeds are low.
If the whole computer hangs while driving, only the power switch stops the cart.
"""
import threading
import time

HZ, ACC, TURN_ACC = 30, 0.25, 90.0      # m/s^2, deg/s^2
HOLD_S = 0.5                            # a held button must repeat within this, as in XLeRobot
STUCK_S = 0.8                           # told to move, but the sensor says no: something blocks a wheel
HOT = 60


class CartMotion(threading.Thread):
    def __init__(self, head, base, stopfile):
        super().__init__(daemon=True)
        self.head, self.base, self.stopfile = head, base, stopfile
        self.h, self.b = head.c, base.c
        self.frozen, self.event, self.alive = False, "", True
        self.at = [float(v) for v in head.read()]; self.cmd = list(self.at); self.goal = list(self.at)
        self.temp = []; self.job = None; self.held = None; self.v = [0.0, 0.0]; self.gone = [0.0, 0.0]; self.idle = True
        self.base.stop(); self.base.moved()
        self.start()

    def freeze(self, why):
        self.frozen, self.event = True, time.strftime("%H:%M:%S ") + why
        job, self.job, self.held = self.job, None, None; self.v = [0.0, 0.0]; self.goal = list(self.cmd)
        try:
            self.base.stop()
        except Exception as e:
            print("[cart] could not stop the wheels:", e, flush=True)
        if job:                                            # let the waiting command return at once
            job["done"].set()
        print("[FREEZE cart]", why, flush=True)

    def resume(self):
        self.frozen, self.event = False, ""

    # ---- commands (called from the server's threads) ----
    def look(self, pan=None, tilt=None):
        if self.frozen:
            return "frozen: " + self.event
        want = [self.goal[0] if pan is None else float(pan), self.goal[1] if tilt is None else float(tilt)]
        self.goal = [min(max(v, lo), hi) for v, (lo, hi) in zip(want, (self.h["pan"], self.h["tilt"]))]
        end = time.time() + 4 + max(abs(g - a) for g, a in zip(self.goal, self.at)) / 10      # these motors turn 13 degrees/s whatever speed they are given; 6 s for any turn called a long one stuck (2026-12-30)
        while time.time() < end and not self.frozen and max(abs(g - a) for g, a in zip(self.goal, self.at)) > 3:
            time.sleep(0.02)
        off = max(abs(g - a) for g, a in zip(self.goal, self.at))
        if self.frozen:
            return "frozen: " + self.event
        return "ok" if off <= 3 else f"the head is {off:.0f} degrees off: something holds it"

    def drive(self, metres=0.0, degrees=0.0):
        """Forward (or back) by metres, or turn left by degrees; returns when done."""
        if self.frozen:
            return "frozen: " + self.event
        if metres and degrees:
            return "refused: drive or turn, one at a time"
        if abs(metres) > self.b["max_drive_m"] or abs(degrees) > 180:
            return f"refused: at most {self.b['max_drive_m']} m or 180 degrees at a time, then look again"
        k, goal = (0, float(metres)) if metres else (1, float(degrees))
        if abs(goal) < (0.005 if k == 0 else 1):
            return "ok"
        self.gone = [0.0, 0.0]; done = threading.Event()
        self.job = job = {"k": k, "goal": goal, "done": done, "late": 0.0}
        top = self.b["speed"] if k == 0 else self.b["turn_speed"]
        done.wait(abs(goal) / top * 1.5 + 4)
        if self.job is job:
            self.job = None; return "stopped: it took too long"
        was = None                                         # they roll on a little: read at once, a turn was 1.1 degrees more than it said (2026-12-31)
        while not self.frozen and was != (was := tuple(round(v, 3) for v in self.gone)):
            time.sleep(0.1)
        return "frozen: " + self.event if self.frozen else "ok"

    def hold(self, x=0.0, turn=0.0):
        """A speed that lasts HOLD_S: a held button, a joystick."""
        if self.frozen:
            return "frozen: " + self.event
        if self.job:
            return "refused: a move is running"
        s, t = self.b["speed"], self.b["turn_speed"]
        self.held = (time.time(), [min(max(float(x), -s), s), min(max(float(turn), -t), t)]); return "ok"

    def state(self):
        return {"pan": round(self.at[0], 1), "tilt": round(self.at[1], 1), "driving": any(self.v),
                "gone": {"m": round(self.gone[0], 3), "deg": round(self.gone[1], 1)}, "temp": self.temp,
                "frozen": self.frozen, "event": self.event}

    # ---- the loop ----
    def wanted(self):
        """The speed to aim for now."""
        j = self.job
        if j:
            k, left = j["k"], j["goal"] - self.gone[j["k"]]
            acc, top = (ACC, self.b["speed"]) if k == 0 else (TURN_ACC, self.b["turn_speed"])
            if left * (1 if j["goal"] > 0 else -1) <= (0.003 if k == 0 else 0.7):
                self.job = None; j["done"].set(); return [0.0, 0.0], True
            v = min(top, max((2 * acc * abs(left) * 0.7) ** 0.5, top * 0.15)) * (1 if left > 0 else -1)
            return ([v, 0.0] if k == 0 else [0.0, v]), False
        if self.held:
            t, v = self.held
            if time.time() - t < HOLD_S:
                return v, False
            self.held = None
        return [0.0, 0.0], False

    def step(self, dt):
        d = self.base.moved(); self.gone = [a + b for a, b in zip(self.gone, d)]
        want, now = self.wanted()
        self.v = want if now else [v + min(max(w - v, -a * dt), a * dt) for v, w, a in zip(self.v, want, (ACC, TURN_ACC))]
        if any(self.v) or not self.idle:
            self.base.speed(*self.v); self.idle = not any(self.v)
        j = self.job
        if j:
            slow = abs(d[j["k"]]) < 0.2 * abs(self.v[j["k"]]) * dt
            j["late"] = j["late"] + dt if slow else 0.0
            if j["late"] > STUCK_S:
                self.freeze("the wheels do not turn: something blocks them"); return
        lim = self.h["speed"] * dt
        self.at = self.head.read()
        if max(abs(g - c) for g, c in zip(self.goal, self.cmd)) > 0.01:
            self.cmd = [c + min(max(g - c, -lim), lim) for c, g in zip(self.cmd, self.goal)]
            self.head.write(*self.cmd)

    def run(self):
        misses, checked, hot, last = 0, 0.0, 0, time.perf_counter()
        while self.alive:
            t = time.perf_counter(); dt = min(t - last, 0.2); last = t
            try:
                if self.stopfile.exists() and not self.frozen:
                    self.freeze("STOP file")
                if self.frozen:
                    self.base.speed(0, 0)              # every time: a speed may have gone out just as freeze() stopped the wheels
                    self.v = [0.0, 0.0]; self.base.moved()
                    self.at = self.head.read()
                else:
                    self.step(dt)
                if time.time() - checked > (1 if hot else 10):
                    checked = time.time(); self.temp = self.head.temperature() + self.base.temperature()
                    hot = hot + 1 if max(self.temp) >= HOT else 0      # three in a row: single reads can be corrupt
                    if hot >= 3 and not self.frozen:
                        self.freeze(f"head or wheel motor hot: {self.temp}")
                misses = 0
            except Exception as e:
                misses += 1; print("[cart bus]", e, flush=True)
                if misses > 10 and not self.frozen:
                    self.freeze(f"cart motors lost: {e}")
                time.sleep(0.05)
            time.sleep(max(0, 1 / HZ - (time.perf_counter() - t)))
        self.base.stop()
