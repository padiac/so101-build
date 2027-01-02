r"""The only process that touches the motors while a language model drives them.

A frontier model (Claude, GPT, Gemini) is slow (10-20 s per decision) and has no
feel for the hardware, so it never talks to the motors. It looks at saved camera
frames and sends targets such as "tip to x=24 y=9 z=10 cm" over HTTP; this
process turns them into joint motion and refuses what would hurt the arm.

    .venv-win\Scripts\python.exe tools\llm\arm_server.py --top 2 --wrist 1     the arm on the desk
    .venv-win\Scripts\python.exe tools\llm\arm_server.py --robot cart          two arms, head, wheels
    .venv-win\Scripts\python.exe tools\llm\arm_server.py --robot cart_arm      on the cart's Pi: the old arm only
    ... --fake     simulated motors and pictures: try the console or a skill without a robot

What a robot consists of is in robots/<name>.json, how to open it in devices/.

    GET  /state                      joints, tip position, last guard event
    GET  /snap   {top:1} or {wrist:1}  saves top.jpg, wrist.jpg into --out
    POST /tip   {x,y,z,yaw,speed,trims,lean}  cm in the base frame; fingers point down
                                     (lean: degrees the fingers point outward, else chosen;
                                     keep: 1 = reuse the last move's sag correction);
                                     the tip point is on the fixed finger, yaw =
                                     direction from the moving finger to it in the
                                     base frame, degrees (90 = fixed finger on +y).
                                     A held cube's centre is 1.74 cm from the tip
                                     point, opposite to yaw
    POST /grip  {pos}                0 closed .. 40 open
    POST /grip  {soft: 3}            close until contact, then hold 3 units tighter
    POST /grip  {soft: 3, to: -6}    the same for thin things: go on past 0 until the fingers touch
    GET  /effort                     gripper load (%) and alarm byte
    GET  /frame/top, /frame/wrist    the newest camera frame as JPEG; ?small = 640 wide, for the web page (ui.py)
    GET  /frame/depth                the cart's head camera: heights above the table in colours, a new one every 2 s
    POST /joints {shoulder_pan:..}   named joints, degrees
    POST /follow {q: [6], speed}     where the leader arm is held, 60 times a second (tools/leader/follow.py); ends after 0.5 s of silence
    POST /home                       fold up, then go to the rest pose
    POST /stop, /resume, /quit       freeze with torque on / clear / park and exit

Only on the cart (tools/llm/cart_motion.py). Arm commands there take arm: "left" or "right".
    POST /head  {pan, tilt}          degrees; + pan left, + tilt down; 0, 0 = straight ahead
    POST /drive {m} or {deg}         forward by metres / turn left by degrees, measured by the wheels; along=1: an arm may move meanwhile
    POST /hold  {x, turn}            a speed (m/s, degrees/s) that ends after 0.5 s unless repeated
    POST /point {u, v}               head camera pixel -> cm right, down, ahead of the camera

Guards: joint range seen in the recordings, speed limit, tip never commanded
below FLOOR, and a stall check that freezes the arm when a joint falls behind
its command (on 2026-10-16 a stalled elbow tripped and killed the power supply).
Creating a file named STOP next to this script freezes the arm too.
"""
import argparse, json, os, sys, threading, time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections import deque
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "kinematics")]
from so101_kinematics import RobotKinematics  # noqa: E402
from cart_motion import CartMotion  # noqa: E402
import way as way_  # noqa: E402
from devices import config, open_robot  # noqa: E402
from devices.cameras import DepthCam, FakeCam, Jpeg  # noqa: E402

NAMES = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]
# gripper_shut in robots/*.json: 0 is the calibrated minimum (August), but the fingers only touch at about -3 (measured by hand
                      # 2026-12-24 on my_follower: 2035-2046 ticks, stored 2083), so -6 there. Thin things (cloth) need the rest, plus a little to squeeze.
                      # The calibration file stays as it is: every dataset, model and threshold here is in its units.
LO = np.array([-68, -100, -95, 12, -165, 0])     # wrist_flex 14 and pan 68 used by the user on 2026-12-15
HI = np.array([68, 75, 96, 102, 60, 45.0])
REST = np.array([20.0, -99.0, 93.8, 76.2, -86.9, 1.0])
FLOOR = -0.6          # cm; lowest tip height in the recordings is -0.7
HZ, STALL_DEG, STALL_S = 60, 14.0, 0.5
EASE_S = 0.22         # two moving averages of this length turn a constant-speed path into an S-curve
HOT = 60              # deg C; the servos shut down at 70
SMOOTH = {"on": True}
STOPFILE = Path(__file__).with_name("STOP")
kin = RobotKinematics()


def tip(q):
    return kin.forward_kinematics(q[:5])


def solve(x, y, z, yaw, q0, lean):
    """Five equations, five joints: tip position, lean of the fingers, jaw yaw."""
    q = np.array(q0[:5], float)

    def err(q):
        T = tip(q)
        r = np.array([x, y]) / max(np.hypot(x, y), 1e-6)
        l = np.degrees(np.arctan2(T[:2, 2] @ r, -T[2, 2]))
        a = np.degrees(np.arctan2(T[1, 0], T[0, 0]))
        d = (a - yaw + 180) % 360 - 180
        return np.r_[(T[:3, 3] * 100 - [x, y, z]) * 10, l - lean, d]

    for _ in range(80):
        e = err(q)
        if np.abs(e).max() < 0.2:
            break
        J = np.stack([(err(q + np.eye(5)[i] * 0.05) - e) / 0.05 for i in range(5)], 1)
        q = q - np.clip(np.linalg.solve(J.T @ J + 0.5 * np.eye(5), J.T @ e), -12, 12)
    ok = np.abs(err(q)).max() < 1.0 and (q >= LO[:5]).all() and (q <= HI[:5]).all()
    return (q if ok else None), err(q)


SEEDS = None


def seed_table():
    """Arm poses spread over the joint ranges, indexed by where they put the tip
    (reach, height, lean). Looking a target up here gives a start the solver
    finishes from in a few steps; starting from wherever the arm happened to be
    took up to 8 s of retries (2026-12-16), which showed as a pause before moves."""
    global SEEDS
    if SEEDS is None:
        from scipy.spatial import cKDTree
        f = Path(__file__).with_name("ik_seeds.npz")
        if f.exists():
            d = np.load(f); Q, K = d["Q"], d["K"]
        else:
            Q, K = [], []
            for lift in np.arange(LO[1], HI[1] + 1, 4):
                for elbow in np.arange(LO[2], HI[2] + 1, 4):
                    for wf in np.arange(LO[3], HI[3] + 1, 4):
                        q = np.array([0, lift, elbow, wf, -90.0]); T = tip(q)
                        r = np.hypot(T[0, 3] * 100 - BASE_X, T[1, 3] * 100); zz = T[2, 3] * 100
                        lean = np.degrees(np.arctan2(T[0, 2], -T[2, 2]))
                        Q.append(q); K.append((r, zz, lean))
            Q, K = np.array(Q), np.array(K); np.savez(f, Q=Q, K=K)
        SEEDS = (Q, K, cKDTree(K * [1, 1, 0.15]))
    return SEEDS


BASE_X = 3.9


def ik_fast(x, y, z, yaw, leans):
    Q, K, tree = seed_table(); pan = -np.degrees(np.arctan2(y, x - BASE_X)); r = np.hypot(x - BASE_X, y)
    for lean in leans:
        d, ks = tree.query([r, z, lean * 0.15], k=5)
        if d[0] > 4.0:                                     # no pose in the table comes near: not reachable at this lean
            continue
        for k in ks:
            s = Q[k].copy(); s[0] = pan; s[4] = (yaw + pan - 180 + 180) % 360 - 180 - 0.0
            for roll in (s[4], s[4] + 360, s[4] - 360):
                if LO[4] <= roll <= HI[4]:
                    s[4] = roll; q, _ = solve(x, y, z, yaw, s, lean)
                    if q is not None:
                        return q, lean
    return None, None


def ik(x, y, z, yaw, q0, leans=(0, 6, 12, 20, 28, 36, -8)):
    """Straight down if reachable, else the smallest lean that is. Of several
    solutions, the one that turns the wrist least."""
    q, lean = ik_fast(x, y, z, yaw, leans)
    if q is not None:
        return q, lean
    best = None
    for lean in leans:
        for roll, bend in [(r, b) for b in (None, (10, 0), (-20, 20)) for r in (q0[4], -90, 0)]:
            if best and bend:
                break                                       # the folded rest pose is a poor start, hence the others
            s = np.array(q0[:5], float); s[4] = roll
            if bend:
                s[1:4] = *bend, 90 - sum(bend)
            s[0] = -np.degrees(np.arctan2(y, x - 3.9))
            q, _ = solve(x, y, z, yaw, s, lean)
            if q is not None:
                c = abs(q[4] - q0[4])
                if best is None or c < best[0]:
                    best = (c, q, lean)
        if best:
            return best[1], best[2]
    return None, None


class Cam(threading.Thread):
    """Keeps the newest frame. The wrist camera's stream sometimes drops when the
    wrist turns; the device stays listed, so reopening it is enough."""

    def __init__(self, i, intact=lambda f: True, size=(640, 480)):
        super().__init__(daemon=True); self.size = size
        self.i, self.f, self.t, self.drops, self.seen, self.good = i, None, 0.0, 0, 0, 0
        self.raw, self.traw, self.torn = None, 0.0, 0
        self.intact = intact; self.decode = Jpeg() if isinstance(i, str) else None
        self.open(); self.start()

    def open(self):
        if isinstance(self.i, str):                         # Linux: a path under /dev/v4l/by-path, the same after replugging
            self.c = cv2.VideoCapture(os.path.realpath(self.i), cv2.CAP_V4L2); self.c.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            self.c.set(cv2.CAP_PROP_CONVERT_RGB, 0)         # the JPEG itself, so that a damaged one can be told
        else:
            self.c = cv2.VideoCapture(self.i, cv2.CAP_MSMF)
        self.c.set(3, self.size[0]); self.c.set(4, self.size[1])

    def run(self):
        bad = 0
        while True:
            ok, f = self.c.read(); whole = True
            if ok and self.decode:
                f, whole = self.decode(f)
            if ok:
                bad = 0
                if not whole:
                    self.torn += 1; print(f"{time.strftime('%H:%M:%S')} [cam {self.i[-32:]}] damaged picture thrown away, {self.torn} of {self.seen + 1}", flush=True)
                if f is None:
                    self.seen += 1; continue
                self.seen += 1; self.raw, self.traw = f, time.time()     # kept to show what a rejected frame looked like
                if whole if self.decode and self.decode.lib else self.intact(f):      # `intact` guesses by the light: with the lamps off it threw whole wrist pictures away (2026-12-31)
                    self.f, self.t = f, time.time(); self.good += 1
                continue
            bad += 1; time.sleep(0.05)
            if bad > 10:
                self.drops += 1; print(f"[cam {self.i}] stream lost, reopening", flush=True)
                self.c.release(); time.sleep(0.5 if self.drops < 10 else 10); self.open(); bad = 0


def finger_visible(f):
    """A torn MJPEG frame loses its lower part. The fixed finger always sits
    black in the lower left corner, so if it is there the frame is whole."""
    # Or: the bottom rows are not one flat fill. In sunlight (2026-12-17, reaching over the bowl) the black finger read
    # 83, every frame was thrown away as torn for minutes, and it looked like a loose cable (wrist_rejected.jpg).
    # The flattest whole frame among 400 saved ones had 12.8 there; a torn one is a single fill, near 0.
    return (f[440:478, 120:185].mean() < 75 and f[300:478].std() > 12) or f[440:478].std() > 6


class Arm(threading.Thread):
    def __init__(self, part):
        """part: a devices.ArmPort, already connected and checked to be the right arm."""
        super().__init__(daemon=True)
        self.dev, self.lock, self.shut, self.robot = part.dev, part.lock, part.shut, part.robot; b = self.dev.bus
        self.floor = config(self.robot).get("floor_cm", FLOOR) if self.robot else FLOOR      # the desk's, unless the arm stands at another height
        mine = (config(self.robot) if self.robot else {}).get("hand") or {}
        self.zero = np.array([0, *mine.get("zero", (0, 0, 0)), 0, 0], float)      # what the motors say + this = the real angles (calib_eyes.py): the left elbow was 7 degrees off and the arm reached 3 cm farther than it said (2026-12-31)
        self.hi = HI + self.zero; self.lo = np.r_[LO[:3], -30, LO[4], self.shut] + self.zero      # "joints" may bend the wrist this far, the owner did it by hand (-32, 2026-12-30); "to" keeps to LO
        self.roll = mine.get("roll", (LO[4], HI[4]))      # farther round, and the cable pulls the plug out of the wrist camera: +28 did (2026-12-31)
        c = self.dev.calibration["gripper"]; self.g0, self.g1 = c.range_min, (c.range_max - c.range_min) / 100
        low = round(self.g0 + self.shut * self.g1)
        if int(b.read("Min_Position_Limit", "gripper", normalize=False, num_retry=3)) != low:
            b.write("Lock", "gripper", 0); b.write("Min_Position_Limit", "gripper", low, normalize=False); b.write("Lock", "gripper", 1)
        if "wrist_to" in mine:                              # the motor's own stop, stored too early when it was calibrated
            c = self.dev.calibration["wrist_flex"]; top = round((c.range_min + c.range_max) / 2 + (mine["wrist_to"] - self.zero[3]) * 4095 / 360)
            if int(b.read("Max_Position_Limit", "wrist_flex", normalize=False, num_retry=3)) != top:
                b.write("Lock", "wrist_flex", 0); b.write("Max_Position_Limit", "wrist_flex", top, normalize=False); b.write("Lock", "wrist_flex", 1)
        self.q = self.read(); self.cmd = self.q.copy(); self.goal = self.q.copy()
        self.speed, self.frozen, self.event, self.alive = 30.0, False, "", True
        self.torque_on, self.cooling, self.last_cmd_t = True, False, time.time(); self.holds = getattr(self, "holds", False)
        self.things, self.holding, self.held, self.other = [], None, [], None; self.table = float(((config(self.robot) if self.robot else {}).get("table") or {}).get("z", 0))      # what it must not run into, what it holds, where the other arm is
        self.temp = []; self.trim = np.zeros(5); self.traj = None; self.trace = deque(maxlen=HZ * 20); self.late = np.zeros(6)
        half = np.array([(self.dev.calibration[n].range_max - self.dev.calibration[n].range_min) / 2 * 360 / 4095 - 1 for n in NAMES[:5]])
        self.wide = (np.r_[-half + self.zero[:5], self.shut], np.r_[half + self.zero[:5], self.hi[5]])      # with a person at the leader arm: as far as each joint really goes. self.lo and self.hi are for programs, taken from recordings of grasping on a desk (the owner, 2027-01-02: the wrist had stopped at -36 though it goes to -97)
        self.wide[0][4], self.wide[1][4] = -165, 95        # the roll has no stop, only its camera's cable
        if "wrist_to" in mine:
            self.wide[1][3] = mine["wrist_to"]
        self.follows, self.caught, self.told, self.top = False, False, 0., 60.
        self.start()

    def follow(self, q, speed=60.):
        """One pose of the leader arm. Starts gently (25 degrees/s) until it has caught up. The only limits are where the joints end: a person steers and looks.
        What the arm runs into it leans on only lightly (run)."""
        if not self.follows:
            self.set_torque(True); self.traj = None; self.goal = self.cmd.copy(); self.caught = False
        g = np.clip(np.array(q, float) + self.zero, *self.wide)      # the leader counts from the middle between its stops, as the motors here do before zero is added: both reach their stops together
        self.top = float(np.clip(speed, 5, 90)); self.goal = g; self.told = time.time(); self.follows = True
        self.caught = self.caught or np.abs(g[:5] - self.cmd[:5]).max() < 5
        self.speed = self.top if self.caught else 25.
        self.holds = bool(self.q[5] - g[5] > 3)            # a thing is between the fingers: then it does not fold by itself

    def set_torque(self, on):
        """Enable or disable motor holding torque safely (keeps reads and temp polling alive)."""
        with self.lock:
            if self.torque_on == on:
                return
            try:
                if on:
                    self.q = self.read(); self.cmd = self.q.copy(); self.goal = self.q.copy()
                    self.late[:] = 0; self.traj = None
                    self.dev.bus.enable_torque()
                else:
                    self.dev.bus.disable_torque()
                self.torque_on = on
            except Exception as e:
                print(f"[torque {on}]", e, flush=True)

    def read(self):
        o = self.dev.get_observation()
        q = np.array([o[n + ".pos"] for n in NAMES], float) + self.zero
        if q[5] <= 0:                                       # LeRobot stops at 0; ask for the real position
            q[5] = (int(self.dev.bus.read("Present_Position", "gripper", normalize=False, num_retry=3)) - self.g0) / self.g1
        return q

    def gripper_effort(self):
        """(load %, alarm byte) of the gripper motor. Bit 5 of the alarm is overload,
        the one that makes its red light blink: over 25 % load for too long."""
        with self.lock:
            b = self.dev.bus
            load = int(b.read("Present_Load", "gripper", normalize=False, num_retry=3))
            self.raw = (load, int(b.read("Present_Current", "gripper", normalize=False, num_retry=3)), int(b.read("Torque_Limit", "gripper", normalize=False, num_retry=3)))
            try:
                alarm = int(b.read("Status", "gripper", normalize=False, num_retry=3))
            except Exception:
                alarm = -1
        return round(abs(load) / 10, 1), alarm                # already decoded to a signed number

    def close_soft(self, squeeze, to=0.0):
        """Close until something stops the fingers, then hold with a light squeeze."""
        stuck = 0; to = max(float(to), self.shut)
        while not self.frozen and self.goal[5] > to + 0.5:
            g = self.goal.copy(); g[5] = max(to, g[5] - 30 / HZ); self.goal = g
            time.sleep(1 / HZ)
            stuck = stuck + 1 if self.q[5] - self.cmd[5] > 4 else 0
            if stuck >= 0.13 * HZ:
                break
        time.sleep(0.15); g = self.goal.copy()
        if self.q[5] > to + 3 and not self.frozen:
            g[5] = max(to, self.q[5] - squeeze); self.goal = g; time.sleep(0.2)

    def freeze(self, why):
        self.traj = None
        self.frozen, self.event = True, time.strftime("%H:%M:%S ") + why
        self.cmd[:5] = self.q[:5]; self.goal = self.cmd.copy()
        if why.startswith("motor hot") and self.temp and self.temp[5] >= max(self.temp):
            # The gripper itself is the hot one: keep it closed (a cube may be up in the air) but stop squeezing.
            # Frozen at full squeeze on 2026-12-17 03:02, it kept pressing a cube on the table and warmed on.
            self.cmd[5] = self.goal[5] = max(self.shut, float(self.q[5]) - 0.5)
        print("[FREEZE]", why, flush=True)

    def run(self):
        misses, checked = 0, 0.0
        good, hot_n = [], 0                                # last believable temperatures; suspect high reads in a row
        while self.alive:
            t = time.perf_counter()
            try:
                with self.lock:
                    if time.time() - checked > 10:
                        checked = time.time()
                        # the bus sometimes returns one corrupt value (33, 67, 33): believe
                        # a high reading only if an immediate second one agrees
                        for _ in range(2):
                            T = self.dev.bus.sync_read("Present_Temperature", normalize=False, num_retry=3)
                            self.temp = [int(T[n]) for n in NAMES]
                            if max(self.temp) < HOT:
                                break
                        # 2026-12-17 16:49 both reads said wrist 75/74 C one second after 36/39, and 36/39 again
                        # right after: no motor heats 39 C in a second. A jump that big is checked again every
                        # second, and only three in a row freeze the arm. Real heating takes minutes.
                        if max(self.temp) >= HOT:
                            jump = max(a - b for a, b in zip(self.temp, good)) if good else 0
                            hot_n = hot_n + 1 if jump > 15 else 3
                            if hot_n >= 3 and not self.frozen:
                                self.freeze(f"motor hot: {self.temp}")
                            elif hot_n < 3:
                                checked = time.time() - 9; print(f"[TEMP] suspect read {self.temp}, again in 1 s", flush=True)
                        else:
                            good = list(self.temp); hot_n = 0
                            if max(self.temp) >= 45:
                                self.cooling = True
                            elif max(self.temp) < 40:
                                self.cooling = False
                    self.q = self.read()
                    if STOPFILE.exists() and not self.frozen:
                        self.freeze("STOP file")
                    if not self.frozen and self.torque_on:
                        lim = np.array([self.speed] * 5 + [60.0]) / HZ
                        if self.traj is not None and len(self.traj):
                            self.cmd[:5] = self.traj[0]; self.traj = self.traj[1:]
                        d = self.goal - self.cmd
                        if self.follows:
                            if time.time() - self.told > .5:      # nobody steers any more: stay here
                                self.follows = False; self.goal = self.cmd.copy(); d[:] = 0
                            else:                                 # never far ahead of the arm: what it runs into it only leans on, and the gripper does not overload
                                d = np.clip(self.goal, self.q - np.r_[[12.] * 5, 8.], self.q + 12) - self.cmd; d[:5] *= .7
                        if self.traj is not None:
                            d[:5] = 0
                        # all joints arrive together, so the path stays the one planned
                        k = max(1.0, (np.abs(d[:5]) / lim[:5]).max())
                        step = np.r_[d[:5] / k, np.clip(d[5], -lim[5], lim[5])]
                        lo, hi = self.wide if self.follows else (self.lo, self.hi)
                        self.cmd = np.clip(self.cmd + step, np.minimum(lo, self.q), np.maximum(hi, self.q))
                        behind = np.abs(self.cmd - self.q)[:5] > STALL_DEG
                        self.late[:5] = np.where(behind, self.late[:5] + 1 / HZ, 0)
                        if self.late.max() > STALL_S:
                            i = int(self.late.argmax()); self.late[:] = 0
                            self.freeze(f"{NAMES[i]} stalled: command {self.cmd[i]:.0f}, arm {self.q[i]:.0f}")
                    self.trace.append(np.r_[time.perf_counter(), self.cmd, self.q])
                    if self.torque_on:
                        low = self.cmd[5] < 0
                        self.dev.send_action({n + ".pos": float(v) for n, v in zip(NAMES[:5] if low else NAMES, self.cmd - self.zero)})
                        if low:
                            self.dev.bus.write("Goal_Position", "gripper", round(self.g0 + self.cmd[5] * self.g1), normalize=False, num_retry=1)
                misses = 0
            except Exception as e:
                misses += 1; print("[bus]", e, flush=True)
                if misses > 15:
                    self.frozen, self.event = True, f"bus lost: {e}"; time.sleep(1)
            time.sleep(max(0, 1 / HZ - (time.perf_counter() - t)))

    def play(self, way, speed):
        """Follow joint waypoints (n x 5) without stopping at them, starting and
        ending gently. Blocks until the last one has been commanded."""
        W = np.vstack([self.cmd[:5], way]); seg = np.abs(np.diff(W, axis=0)).max(1) / speed
        keep = np.r_[True, seg > 1e-6]; W = W[keep]; t = np.r_[0, np.cumsum(seg[seg > 1e-6])]
        if len(W) < 2 or self.frozen:
            return
        n = max(2, int(np.ceil(t[-1] * HZ)) + 1); ts = np.linspace(0, t[-1], n)
        P = np.stack([np.interp(ts, t, W[:, j]) for j in range(5)], 1); k = int(np.clip(np.sqrt(np.abs(np.diff(W, axis=0)).sum(0).max() / 300), 0.04, EASE_S) * HZ)   # ~300 deg/s^2
        for _ in range(2):
            P = np.vstack([np.repeat(P[:1], k, 0), P, np.repeat(P[-1:], k, 0)])
            c = np.cumsum(np.vstack([np.zeros((1, 5)), P]), 0); P = (c[k:] - c[:-k]) / k
        self.goal[:5] = W[-1]; self.traj = np.vstack([P, W[-1:]])
        while not self.frozen and self.traj is not None and len(self.traj):
            time.sleep(0.005)
        self.traj = None

    def go(self, goal, speed=None, wait=20.0, settle=0.25):
        """Returns when the command has arrived and the arm has settled."""
        if self.frozen:
            return
        if speed:
            self.speed = float(np.clip(speed, 5, 90))
        goal = np.array(goal, float)
        if SMOOTH["on"] and np.abs(goal[:5] - self.cmd[:5]).max() > 0.05:
            self.goal[5] = goal[5]; self.play(goal[None, :5], self.speed)
            if self.frozen:
                return
        self.goal = goal
        end = time.time() + wait
        while time.time() < end and not self.frozen and np.abs(self.goal - self.cmd).max() > 0.05:
            time.sleep(0.02)
        time.sleep(settle)

    def route(self, start, end, to):
        """Joint poses from start to end with the tip on a straight line, the last one being end."""
        T = tip(start); p0 = T[:3, 3] * 100; p1 = np.array(to, float); start = np.array(start, float)
        # A straight tip path only matters near things (going down to a cube, leaving it).
        # High up it was a solver run every 1.5 cm, seconds of pause on a long move.
        straight = min(p0[2], p1[2]) < 11 or np.linalg.norm(p1 - p0) < 6
        n = max(1, int(np.linalg.norm(p1 - p0) / 1.5)) if straight else 1; way = []
        for i in range(1, n + 1):
            s = i / n; g = start.copy(); g[:5] = start[:5] + s * (end - start[:5])
            p = p0 + s * (p1 - p0)
            # bend the joint-space path back onto the line, position only
            TT = tip(g).copy(); TT[:3, 3] = p / 100
            if i < n:
                g[:5] = np.clip(kin.inverse_kinematics(g[:5], TT, orientation_weight=0.002), self.lo[:5], self.hi[:5])
            else:
                g[:5] = end
            way.append(g)
        return way

    def hits(self, Q, touch=()):
        """What this arm would run into on joints Q (way.py); None while nobody has said what stands there (scene.py)."""
        return way_.hits(kin, Q, [t for t in self.things if t["name"] != self.holding], self.table, touch or (), self.held, self.other() if self.other else None) if self.things else None

    def line(self, x, y, z, yaw, speed, trims=4, lean=None, keep=False, touch=(), dry=False):
        """Straight line for the tip, then trim out sag so the MEASURED tip is on target."""
        z = max(z, self.floor); tops = max([t["z"][1] for t in self.things], default=0) + self.table if self.things else None
        end, lean = ik(x, y, z, yaw, self.cmd, *([(lean,)] if lean is not None else []))
        if end is None:
            return f"refused: x={x} y={y} z={z} yaw={yaw} is out of reach"
        if (end < self.lo[:5]).any() or (end > self.hi[:5]).any():
            return f"refused: x={x} y={y} z={z} yaw={yaw} is out of reach"
        if not self.roll[0] <= end[4] <= self.roll[1]:
            return f"refused: x={x} y={y} z={z} yaw={yaw} would turn the wrist to {end[4]:.0f}, its camera cable allows {self.roll[0]} to {self.roll[1]}"
        if keep:                                            # carry the sag correction over from the last move
            end = np.clip(end + self.trim, self.lo[:5], self.hi[:5])
        way = self.route(self.cmd, end, (x, y, z)); hit = self.hits([self.cmd, *way], touch)
        if hit and tops is not None:                        # as a person does: up, over, and straight down
            T = tip(self.cmd); x0, y0, z0 = T[:3, 3] * 100; yaw0 = float(np.degrees(np.arctan2(T[1, 0], T[0, 0]))); best = None
            for high in (tops + 3, tops + 6, tops + 9):
                a, _ = ik(x0, y0, max(high, z0), yaw0, self.cmd); b, _ = ik(x, y, max(high, z), yaw, self.cmd)
                if a is None or b is None or not all(self.roll[0] <= q[4] <= self.roll[1] for q in (a, b)):
                    continue
                w1 = self.route(self.cmd, a, (x0, y0, max(high, z0))); w2 = self.route(w1[-1], b, (x, y, max(high, z))); w3 = self.route(w2[-1], end, (x, y, z))
                if not self.hits([self.cmd, *w1, *w2, *w3], touch):
                    best = [*w1, *w2, *w3]; break
            if best:
                way, hit = best, None
        if hit:
            return f"refused: on its way it would run into {hit}"
        if dry:
            return "ok"
        if SMOOTH["on"]:
            self.speed = speed; self.play(np.array([g[:5] for g in way]), speed); way = []
            if self.frozen:
                return "frozen: " + self.event
        for g in way:
            if self.frozen:
                return "frozen: " + self.event
            self.speed = speed; self.goal = np.r_[g[:5], self.goal[5]]
            while not self.frozen and np.abs(self.goal - self.cmd)[:5].max() > 1.0:
                time.sleep(0.01)
        self.go(np.r_[end, self.goal[5]], speed, settle=0.25 if trims else 0.0)
        trim = np.zeros(5)
        if trims:
            self.trim = trim
        for _ in range(trims):
            e = end - self.q[:5]
            if np.abs(e).max() < 0.5 or self.frozen:
                break
            trim = np.clip(trim + 0.7 * e, -7, 7)
            self.trim = trim
            g = np.r_[np.clip(end + trim, self.lo[:5], self.hi[:5]), self.goal[5]]
            self.go(g, speed)
        return "ok" if not self.frozen else "frozen: " + self.event


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--robot", default="desk"); ap.add_argument("--fake", action="store_true")
    ap.add_argument("--port", help="only for the desk arm; normally found by the board's serial number")
    ap.add_argument("--top", type=int, default=2)
    ap.add_argument("--wrist", type=int, default=1); ap.add_argument("--http", type=int, default=8765)
    ap.add_argument("--out", default=str(ROOT / "figures" / "llm"))
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    parts = open_robot(a.robot, a.fake, a.port)
    index = {**parts.cameras, **({"top": a.top, "wrist": a.wrist} if a.robot == "desk" else {})}
    cams = {n: FakeCam(n) if a.fake else DepthCam() if i == "orbbec" else Cam(i, finger_visible if "wrist" in n else lambda f: True, (1280, 720) if n == "head" else (640, 480))
            for n, i in index.items() if i is not None or a.fake}
    arms = {n: Arm(p) for n, p in parts.arms.items()}

    def seen_by(me, you):
        """The balls of the other arm in this one's numbers, through the head camera's table that both were matched to."""
        a, b = ((config(x.robot) if x.robot else {}).get("head_to_arm") for x in (you, me))
        if not a or not b:
            return None

        def now():
            C, R, _ = way_.balls(kin, you.q, you.held); t = np.radians(b["turn"] - a["turn"]); M = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]]); D = C.copy(); D[:, :2] = (C[:, :2] - a["at"]) @ M.T + b["at"]; D[:, 2] += me.table - you.table; return D, R
        return now
    if len(arms) == 2:
        L, R_ = arms.values(); L.other, R_.other = seen_by(L, R_), seen_by(R_, L)
    cart = CartMotion(parts.head, parts.base, STOPFILE) if parts.base else None

    def state(arm=None):
        """The desk's one arm, or the arm that was asked for; on the cart also the other arm, head and wheels."""
        r = arm_state(arm or arms[parts.main])
        if cart:
            each = {n: arm_state(x) for n, x in arms.items()}; c = cart.state()
            r.update(arms=each, cart=c, frozen=c["frozen"] or any(x["frozen"] for x in each.values()),
                     event=" | ".join(x["event"] for x in [*each.values(), c] if x["event"]),
                     temp=[t for x in each.values() for t in x["temp"]] + c["temp"],
                     cooling=any(x["cooling"] for x in each.values()))
        return {**r, "robot": (arm or arms[parts.main]).robot or parts.name, "arms_on": list(arms), "motors": parts.motors, "fake": a.fake, "cameras": list(cams),
                "damaged": {n: [getattr(c, "torn", 0), c.seen] for n, c in cams.items()}}       # pictures thrown away, of all

    def arm_state(arm):
        T = tip(arm.q)
        return {"joints": {n: round(float(v), 1) for n, v in zip(NAMES, arm.q)},
                "tip_cm": [round(float(v) * 100, 1) for v in T[:3, 3]],
                "yaw": round(float(np.degrees(np.arctan2(T[1, 0], T[0, 0]))), 0),
                "gripper": round(float(arm.q[5]), 1), "temp": arm.temp, "frozen": arm.frozen, "event": arm.event,
                "cooling": arm.cooling, "torque_on": arm.torque_on}

    def home_way(arm, pan=None):
        """Up first, round to where it folds while it is up, and down there. pan: folded another way round."""
        rest = REST + arm.zero
        if pan is not None:
            rest[0] = pan
        if 10 < arm.q[5] < 25.5:
            rest[5] = max(float(arm.cmd[5]), float(arm.q[5]))
        g = arm.cmd.copy(); g[1], g[2] = min(g[1], -40), min(max(g[2], 20), 60); g[3] = 80; h = g.copy(); h[0], h[4], h[5] = rest[0], rest[4], rest[5]; return [arm.cmd.copy(), g, h, rest]

    def fold(arm, touch=None):
        """The way to rest that runs into nothing: the usual place, or folded another way round when something stands there (the owner). (way, None) or (None, what is in the way).
        Until 2027-01-01 the arm gave up without a word when the box stood beside its usual place, and hung in the air getting hot."""
        out = -1 if next(iter(arms.values())) is arm else 1; first = None
        far = lambda w: max(-90, arm.lo[0] + 2) if w < 0 else min(90, arm.hi[0] - 2)
        for pan in (None, far(out), far(out) * .8, far(-out), far(-out) * .8):
            way = home_way(arm, pan); hit = arm.hits(way, touch); first = first or hit
            if not hit:
                return way, None
        return None, first

    def home(arm, way=None):
        rest = (way or home_way(arm))[-1]                  # holding or wedged cube: home_way never closes to REST[5]
        if np.max(np.abs(arm.q[:5] - rest[:5])) < 3.0 and abs(arm.q[5] - rest[5]) < 3.0:
            if not (10 < arm.q[5] < 25.5):
                arm.set_torque(False)
            return
        arm.set_torque(True)
        _, g1, g2, end = way or home_way(arm); arm.go(g1, 40); arm.go(g2, 50); arm.go(end, 40)
        if not (10 < arm.q[5] < 25.5):
            arm.set_torque(False)

    def handle(path, b):
        r = "ok"
        if b.get("arm") and b["arm"] not in arms:
            return {"result": f"refused: no arm called {b['arm']}, there are {list(arms)}", **state()}
        arm = arms[b.get("arm") or parts.main]
        if path in ("/head", "/drive", "/hold", "/point") and not cart:
            return {"result": "refused: this robot has no head and no wheels", **state()}
        if path == "/snap":
            time.sleep(0.15)
            for n, c in cams.items():
                if any(b.get(k) for k in cams) and not b.get(n):
                    continue
                end = time.time() + 15                      # long enough for a reopen
                while time.time() < end and time.time() - c.t > 0.3:
                    time.sleep(0.05)
                if c.f is None or time.time() - c.t > 1.0:
                    r = f"{n} camera gives no fresh frame"
                    if c.raw is not None and time.time() - c.traw < 1.0:     # frames arrive, but are judged torn
                        cv2.imwrite(str(out / f"{n}_rejected.jpg"), c.raw); r += " (frames arrive but are rejected as torn)"
                else:
                    cv2.imwrite(str(out / f"{n}.jpg"), c.f)
                    print(f"[cam {n}] {c.good}/{c.seen} frames whole, {c.drops} reopens", flush=True)
        elif path == "/tip":
            r = arm.line(float(b["x"]), float(b["y"]), float(b["z"]), float(b.get("yaw", 90)), float(b.get("speed", 30)),
                         trims=int(b.get("trims", 4)), lean=b.get("lean"),
                         keep=bool(b.get("keep")), touch=b.get("touch"), dry=bool(b.get("dry")))
        elif path == "/grip":
            if b.get("soft"):
                arm.close_soft(float(b["soft"]), float(b.get("to", 0)))
                load, alarm = arm.gripper_effort(); arm.holds = load >= 11                       # 6-9 % on nothing, 14 and more on a thing
                return {"result": "ok" if not arm.frozen else "frozen: " + arm.event, "load": load, "alarm": alarm, **state(arm)}
            g = arm.goal.copy(); g[5] = np.clip(float(b["pos"]), arm.lo[5], arm.hi[5]); arm.go(g, wait=3)
            time.sleep(0.3); arm.holds = arm.q[5] - g[5] > 3              # told to close further than it got: a thing is in the way
        elif path == "/smooth":
            SMOOTH["on"] = bool(b.get("on", 1))
        elif path == "/trace":                              # last 20 s: time, 6 commands, 6 readings
            np.save(out / "trace.npy", np.array(arm.trace))
        elif path == "/effort":
            load, alarm = arm.gripper_effort()
            return {"result": "ok", "load": load, "alarm": alarm, "raw_load_current_limit": arm.raw, **state(arm)}
        elif path == "/joints":
            g = arm.goal.copy()
            for k, v in b.items():
                if k in NAMES:
                    i = NAMES.index(k); g[i] = np.clip(float(v), arm.lo[i], arm.hi[i])
            if tip(g)[2, 3] * 100 < arm.floor and tip(g)[2, 3] < tip(arm.q)[2, 3]:
                r = "refused: tip would go below the table"
            elif not arm.roll[0] <= g[4] <= arm.roll[1]:
                r = f"refused: the wrist at {g[4]:.0f}, its camera cable allows {arm.roll[0]} to {arm.roll[1]}"
            elif hit := arm.hits([arm.cmd, g], b.get("touch")):
                r = f"refused: on its way it would run into {hit}"
            else:
                arm.go(g, float(b.get("speed", 30)))
        elif path == "/follow":
            arm.last_cmd_t = time.time()
            if moving[b.get("arm") or parts.main].locked():
                r = "busy: the arm is doing something else"
            elif not arm.frozen:
                arm.follow(b["q"], b.get("speed", 60))
        elif path == "/head":
            r = cart.look(b.get("pan"), b.get("tilt"))
        elif path == "/scene":
            for n, x in arms.items():
                if "things" in b:
                    x.things = b["things"].get(n, [])
            if "holds" in b:
                arm.holding, arm.held = b["holds"], b.get("points", [])
        elif path == "/drive":
            for x in arms.values():                         # everything stands elsewhere now
                x.things = []
            r = cart.drive(float(b.get("m", 0)), float(b.get("deg", 0)))
        elif path == "/hold":
            r = cart.hold(b.get("x", 0), b.get("turn", 0))
        elif path == "/point":
            at = cams["head"].point(b["u"], b["v"]) if "head" in cams else None
            return {"result": "ok" if at else "no depth at that pixel", "cm": at, **state()}
        elif path == "/home":
            for x in ([arm] if b.get("arm") else arms.values()):
                way, hit = fold(x, b.get("touch"))
                if hit:
                    r = f"refused: on its way home it would run into {hit}"
                else:
                    home(x, way)
        elif path == "/stop":
            if cart:                                        # the wheels first: they are what can hit somebody
                cart.freeze("stop command")
            for x in arms.values():
                x.freeze("stop command")
        elif path == "/resume":
            STOPFILE.unlink(missing_ok=True)
            for x in arms.values():
                if "verload" in x.event:                    # a motor that protects itself takes no orders until it was switched off once (gripper at 40 % for ten seconds, 2026-12-31)
                    with x.lock:
                        try:
                            x.dev.bus.write("Torque_Enable", "gripper", 0, normalize=False, num_retry=3)
                        except Exception as e:             # its answer still carries the old alarm
                            print("[resume]", e, flush=True)
                        time.sleep(.1)
                        try:
                            x.dev.bus.write("Torque_Enable", "gripper", 1, normalize=False, num_retry=3)
                        except Exception as e:             # so may this one's; if it was not taken, the arm says so at its next order
                            print("[resume]", e, flush=True)
                        x.q = x.read(); x.cmd = x.q.copy()
                x.set_torque(True); x.goal = x.cmd.copy(); x.late[:] = 0
                x.frozen, x.event = False, ""; x.last_cmd_t = time.time()
            if cart:
                cart.resume()
        elif path == "/quit":
            for x in arms.values():
                home(x, fold(x)[0]); x.alive = False
            if cart:
                cart.alive = False
            time.sleep(0.2)
            try:
                parts.close()
            except Exception as e:                          # an overloaded gripper refuses the write
                print("[quit]", e, flush=True); r = "parked, but a motor refused to switch off"
            threading.Thread(target=srv.shutdown).start()
        elif path != "/state":
            r = "unknown command"
        stuck = arm.frozen and path not in ("/stop", "/head", "/drive", "/hold")
        return {"result": "frozen: " + arm.event if stuck else r, **state(arm)}

    depth = __import__("head").View(arms[parts.main].robot) if a.robot.startswith("cart_arm") and not a.fake else None      # heights, for the web page
    moving = {n: threading.Lock() for n in [*arms, "wheels"]}            # one motion at a time for each arm; looking, state and stop never wait for it

    @contextmanager
    def alone(names):
        got = [moving[n] for n in moving if n in names]      # always in the same order, so two callers cannot wait for each other
        for x in got:
            x.acquire()
        try:
            yield
        finally:
            for x in got:
                x.release()


    class H(BaseHTTPRequestHandler):
        protocol_version, disable_nagle_algorithm = "HTTP/1.1", True      # one connection for a whole stream of poses (/follow)

        def do(self):
            if self.path.startswith("/frame/"):           # a live JPEG for the web page
                name = self.path.split("/")[2].split("?")[0]; c = cams.get(name) or cams.get(f"{parts.main}_{name}")
                f = c.f if c is not None and time.time() - c.t < 1.5 else None; q = 95      # a camera that is gone shows nothing, not its last picture
                if f is not None and "?small" in self.path:   # for people to watch over Wi-Fi; the skills take the full picture
                    f = cv2.resize(f, (640, f.shape[0] * 640 // f.shape[1]), interpolation=cv2.INTER_AREA); q = 70
                ok, buf = cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, q]) if f is not None else (False, None)
                body = buf.tobytes() if ok else depth.get() if name == "depth" and depth else b""
                self.send_response(200 if body else 404); self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(body))); self.end_headers()
                self.wfile.write(body); return
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
                if self.path in ("/tip", "/grip", "/joints", "/home", "/quit", "/drive"):
                    one = body.get("arm") or (parts.main if self.path in ("/tip", "/grip", "/joints") else None)
                    with alone(["wheels"] if self.path == "/drive" and body.get("along") else [one] if one else list(moving)):      # along: the caller moves an arm meanwhile and knows that it is clear
                        arm = arms.get(body.get("arm") or parts.main, arms[parts.main])
                        if self.path in ("/tip", "/grip", "/joints"):
                            arm.last_cmd_t = time.time()
                            if not arm.frozen:
                                arm.set_torque(True)
                        elif self.path == "/home":
                            arm.last_cmd_t = time.time()
                        res = handle(self.path, body)
                else:
                    res = handle(self.path, body)
            except Exception as e:
                res = {"result": f"error: {type(e).__name__}: {e}"}
            if self.path not in ("/state", "/effort", "/hold", "/point", "/follow"):
                print(time.strftime("%H:%M:%S"), self.path, json.dumps(res), flush=True)
            body = json.dumps(res).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body)
        do_GET = do_POST = do

        def log_message(self, *x):
            pass

    def idle_park(name, arm):
        moving_one, idle = moving[name], lambda: time.time() - max(x.last_cmd_t for x in arms.values()) > (12 if arm.things else 60)      # at a table where it is known what stands there: at once, whatever the program above is working out (the owner, told many times). one hand may be holding still for the other
        while arm.alive:
            time.sleep(3)
            if arm.torque_on and not arm.frozen and idle():
                if moving_one.acquire(blocking=False):
                    try:
                        if arm.torque_on and not arm.frozen and idle() and not arm.holds:      # never home by itself with a thing in the hand (2026-12-30: it dragged one along)
                            way, hit = fold(arm)
                            if way:
                                print("[idle] folds to cool its motors", flush=True); home(arm, way); arm.event = "" if arm.event.startswith("cannot fold") else arm.event
                            else:
                                arm.event = f"cannot fold: {hit} is in the way"; print("[idle]", arm.event, flush=True); arm.last_cmd_t = time.time() - 2
                    except Exception as e:
                        print("[idle]", e, flush=True)
                    finally:
                        moving_one.release()

    for n, x in arms.items():
        threading.Thread(target=idle_park, args=(n, x), daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", a.http), H)
    print("ready", json.dumps(state()), flush=True)
    try:
        srv.serve_forever()
    finally:
        if cart:
            cart.alive = False; time.sleep(0.1)
            try:
                parts.base.stop()
            except Exception as e:                          # after /quit the port is closed, the wheels off
                print("[end]", e, flush=True)
    sys.stdout.flush(); os._exit(0)                         # camera threads would keep the process and the port


if __name__ == "__main__":
    main()
