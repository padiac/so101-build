"""The cart: XLeRobot's two-wheel robot class, with what our build and our rules need different.

- The motor numbers are ours (robots/cart.json); theirs has the wheels at 9 and 10.
- Each arm keeps the calibration it already has as a LeRobot follower. Theirs asks at the keyboard
  whether to rewrite the calibration of all motors on every start; ours never writes one, and
  refuses to start when an arm is not the one the configuration says.
- Theirs prepares the right board twice and the left one never; ours prepares both.
- The grippers get LeRobot's burn-out limits, which theirs leaves out.
"""
import json
import threading
import time
from pathlib import Path

from . import ArmPort, RobotParts, find_port
from .desk import JOINTS, wrong_arm

HEAD, WHEELS = ["head_motor_1", "head_motor_2"], ["base_left_wheel", "base_right_wheel"]
TICKS = 4096


def make_cart(c, fake=False):
    import lerobot_patch
    lerobot_patch.apply(verbose=False, recording=False)
    from lerobot.motors import Motor, MotorCalibration
    from lerobot.motors.feetech import FeetechMotorsBus
    from lerobot.utils.constants import HF_LEROBOT_CALIBRATION, ROBOTS

    from .xlerobot import XLerobot2Wheels, XLerobot2WheelsConfig

    class Cart(XLerobot2Wheels):
        def __init__(self, config):
            super().__init__(config)
            cal = {}
            for side, a in c["arms"].items():
                f = Path(HF_LEROBOT_CALIBRATION) / ROBOTS / "so_follower" / f"{a['calibration']}.json"
                if not f.exists():
                    raise SystemExit(f"no calibration for the {side} arm: {f}")
                for joint, v in json.loads(f.read_text()).items():
                    cal[f"{side}_arm_{joint}"] = MotorCalibration(**v)
            ids = dict(zip(HEAD + WHEELS, c["head"]["ids"] + c["base"]["ids"]))
            for n, i in ids.items():                       # full turn: 0 degrees is tick 2047, where centring the head puts it
                cal[n] = MotorCalibration(id=i, drive_mode=0, homing_offset=0, range_min=0, range_max=TICKS - 1)
            self.calibration = cal

            def bus(old):
                motors = {n: Motor(ids.get(n, m.id), m.model, m.norm_mode) for n, m in old.motors.items()}
                k = {n: cal[n] for n in motors}
                if fake:
                    from .fake import fake_bus
                    return fake_bus(motors, k)
                return FeetechMotorsBus(port=old.port, motors=motors, calibration=k)
            self.bus1, self.bus2 = bus(self.bus1), bus(self.bus2)

        def connect(self, calibrate=False):
            # Not their handshake: it also wants one firmware version on a board, and arm and wheels were bought apart.
            for b, side in ((self.bus1, "left"), (self.bus2, "right")):
                b.connect(handshake=False); b._assert_motors_exist()
                names = [f"{side}_arm_{j}" for j in JOINTS]
                wrong = wrong_arm(b, b.calibration, names)
                if wrong:
                    for x in (self.bus1, self.bus2):
                        if x.is_connected:
                            x.disconnect(disable_torque=False)
                    raise SystemExit(f"the {side} board has another arm: {wrong} do not match {c['arms'][side]['calibration']}. "
                                     "Are the two boards swapped in robots/cart.json? Nothing was moved.")
            self.stop_base()                               # a wheel keeps turning at its last speed if a program died
            self.bus1.disable_torque(); self.bus1.configure_motors()
            self.configure()                               # theirs: modes and gains
            for b, side in ((self.bus1, "left"), (self.bus2, "right")):
                g = f"{side}_arm_gripper"
                b.disable_torque(g)
                b.write("Max_Torque_Limit", g, 500); b.write("Protection_Current", g, 250); b.write("Overload_Torque", g, 25)
                b.enable_torque(g)

    c_ = XLerobot2WheelsConfig(port1="FAKE1" if fake else find_port(c["boards"]["left"]),
                               port2="FAKE2" if fake else find_port(c["boards"]["right"]),
                               use_degrees=True, cameras={}, id="cart",
                               wheel_radius=c["base"]["wheel_radius_m"], wheelbase=c["base"]["wheelbase_m"])
    return Cart(c_)


class ArmBus:
    """One arm's six motors on a shared board, under their plain names."""

    def __init__(self, bus, prefix):
        self.bus, self.p = bus, prefix

    def _all(self, motors):
        m = JOINTS if motors is None else [motors] if isinstance(motors, str) else motors
        return [self.p + n for n in m]

    def read(self, item, n, **kw):
        return self.bus.read(item, self.p + n, **kw)

    def write(self, item, n, value, **kw):
        self.bus.write(item, self.p + n, value, **kw)

    def sync_read(self, item, motors=None, **kw):
        return {n.removeprefix(self.p): v for n, v in self.bus.sync_read(item, self._all(motors), **kw).items()}

    def sync_write(self, item, values, **kw):
        self.bus.sync_write(item, {self.p + n: v for n, v in values.items()}, **kw)

    def enable_torque(self, motors=None, **kw):            # never the head or the wheels next to it
        self.bus.enable_torque(self._all(motors), **kw)

    def disable_torque(self, motors=None, **kw):
        self.bus.disable_torque(self._all(motors), **kw)


class CartArm:
    """Looks like LeRobot's SO101Follower to the arm server."""

    def __init__(self, bus, side):
        self.bus = ArmBus(bus, f"{side}_arm_")
        self.calibration = {j: bus.calibration[f"{side}_arm_{j}"] for j in JOINTS}

    def get_observation(self):
        return {f"{n}.pos": v for n, v in self.bus.sync_read("Present_Position", num_retry=2).items()}

    def send_action(self, action):
        self.bus.sync_write("Goal_Position", {k.removesuffix(".pos"): v for k, v in action.items()})

    def disconnect(self):
        self.bus.disable_torque(num_retry=5)


class Head:
    """Pan and tilt in degrees: 0, 0 looks straight ahead and level, + pan left, + tilt down."""

    def __init__(self, bus, lock, c):
        self.bus, self.lock, self.c = bus, lock, c

    def read(self):
        with self.lock:
            p = self.bus.sync_read("Present_Position", HEAD, num_retry=2)
        return [p[n] * s for n, s in zip(HEAD, self.c["sign"])]

    def write(self, pan, tilt):
        with self.lock:
            self.bus.sync_write("Goal_Position", {n: v * s for n, v, s in zip(HEAD, (pan, tilt), self.c["sign"])})

    def temperature(self):
        with self.lock:
            t = self.bus.sync_read("Present_Temperature", HEAD, normalize=False, num_retry=3)
        return [int(t[n]) for n in HEAD]


class Wheels:
    """The two wheels: a speed goes in, the distance they really turned comes out."""

    def __init__(self, cart, lock, c):
        self.cart, self.lock, self.c, self.last = cart, lock, c, None

    def speed(self, x, turn):
        """x m/s forward, turn degrees/s to the left."""
        raw = self.cart._body_to_wheel_raw(x * self.c["sign"], turn)
        with self.lock:
            self.cart.bus2.sync_write("Goal_Velocity", raw)

    def stop(self):
        with self.lock:
            self.cart.stop_base()

    def moved(self):
        """(metres, degrees) since the last call, from the motors' own angle sensors.
        Call it at least a few times per wheel turn: the sensor wraps around every turn."""
        with self.lock:
            p = self.cart.bus2.sync_read("Present_Position", WHEELS, normalize=False, num_retry=2)
        p = [int(p[n]) for n in WHEELS]
        if self.last is None:
            self.last = p
        d = [(a - b + TICKS // 2) % TICKS - TICKS // 2 for a, b in zip(p, self.last)]
        self.last = p
        v = self.cart._wheel_raw_to_body(*d)               # ticks in place of ticks/s: distance in place of speed
        return v["x.vel"] * self.c["sign"], v["theta.vel"]

    def temperature(self):
        with self.lock:
            t = self.cart.bus2.sync_read("Present_Temperature", WHEELS, normalize=False, num_retry=3)
        return [int(t[n]) for n in WHEELS]


class BoardMotors:
    """Two motors that hang on an arm's board but are not the arm's: LeRobot's arm must not know them, or it would set them up as joints."""

    def __init__(self, port, c):
        self.bus, self.lock, self.c = port.dev.bus, port.lock, c
        if hasattr(self.bus, "fake"):
            from .fake import FakeMotor
            self.bus.fake.update({i: FakeMotor(i, 777, z) for i, z in zip(c["ids"], c.get("zero", (100, 4000)))})

    def get(self, addr, size=2):
        with self.lock:
            return [self.bus._read(addr, size, i, num_retry=3, raise_on_error=True)[0] for i in self.c["ids"]]

    def put(self, addr, size, values):
        with self.lock:
            for i, v in zip(self.c["ids"], values):
                self.bus._write(addr, size, i, int(v), num_retry=3, raise_on_error=True)

    def temperature(self):
        return self.get(63, 1)


class BoardHead(BoardMotors):
    """Pan and tilt in degrees from "zero"; + pan left, + tilt down. No torque until it is first told to move."""
    on = False

    def read(self):
        return [(p - z) * s * 360 / TICKS for p, z, s in zip(self.get(56), self.c["zero"], self.c["sign"])]

    def write(self, *at):
        self.put(42, 2, [min(max(z + a * s * TICKS / 360, 0), TICKS - 1) for a, z, s in zip(at, self.c["zero"], self.c["sign"])])
        if not self.on:
            self.put(40, 1, (1, 1)); self.on = True

    def off(self):
        self.put(40, 1, (0, 0)); self.on = False


class BoardWheels(BoardMotors):
    """A speed goes in, the distance the wheels really turned comes out. The left motor sits mirrored."""

    def __init__(self, port, c):
        super().__init__(port, c); self.last, self.ticks = None, TICKS / (6.283185 * c["wheel_radius_m"]); self.put(46, 2, (0, 0))
        if self.get(33, 1) != [1, 1]:                      # stored in the motor: only when it is not yet a wheel
            self.put(40, 1, (0, 0)); self.put(55, 1, (0, 0)); self.put(33, 1, (1, 1)); self.put(55, 1, (1, 1))
        self.put(46, 2, (0, 0)); self.put(40, 1, (1, 1))

    def speed(self, x, turn):
        """x m/s forward, turn degrees/s to the left."""
        x, w = x * self.c["sign"], turn / 57.29578 * self.c["wheelbase_m"] / 2
        self.put(46, 2, [min(abs(round(v)), 3000) | (0x8000 if v < 0 else 0) for v in (-(x - w) * self.ticks, (x + w) * self.ticks)])

    def stop(self):
        self.speed(0, 0)

    def off(self):
        self.stop(); self.put(40, 1, (0, 0))

    def moved(self):
        """(metres, degrees) since the last call; call it several times per wheel turn, the sensor wraps around."""
        p = self.get(56); a, b = [((n - o + TICKS // 2) % TICKS - TICKS // 2) / self.ticks for n, o in zip(p, self.last or p)]; self.last = p
        return (b - a) / 2 * self.c["sign"], (a + b) / self.c["wheelbase_m"] * 57.29578


def open_cart(name, c, fake=False):
    cart = make_cart(c, fake); cart.connect()
    l1, l2 = threading.RLock(), threading.RLock()          # one per board: everything on a board shares its port
    side = {"left": (cart.bus1, l1), "right": (cart.bus2, l2)}
    arms = {s: ArmPort(CartArm(side[s][0], s), side[s][1], a["gripper_shut"]) for s, a in c["arms"].items()}

    def close():
        with l1, l2:
            cart.stop_base(); time.sleep(0.05); cart.disconnect()
    r = RobotParts(name, arms, c["main_arm"], c["cameras"], Head(cart.bus1, l1, c["head"]), Wheels(cart, l2, c["base"]), close)
    r.cart = cart
    return r
