r"""The hardware layer: what a robot is made of, read from robots/<name>.json.

    from devices import open_robot
    r = open_robot("desk")          one arm (SO-101)
    r = open_robot("cart")          two arms, a head and two wheels (XLeRobot)
    r = open_robot("cart", fake=True)   the same with simulated motors, for tests and for trying the console

r.arms    {name: ArmPort}   .dev reads and moves the six joints; .lock guards its serial port
r.head    Head or None      pan / tilt
r.base    Base or None      drive / turn
r.cameras {name: index, "orbbec" or None}

Only tools/llm/arm_server.py opens these: a serial port has one owner. Adding a robot means adding a json
file; adding a kind of device means adding a file here. Limits, stall checks and stopping belong to the server.
"""
import json
import threading
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class ArmPort:
    dev: object                       # has bus, calibration, get_observation(), send_action(), disconnect()
    lock: object = field(default_factory=threading.RLock)
    shut: float = 0.0                 # gripper position where the fingers really touch (0 = the calibrated minimum)
    robot: str = ""                   # whose measures it goes by: robots/<robot>.json


@dataclass
class RobotParts:
    name: str
    arms: dict
    main: str
    cameras: dict
    head: object = None
    base: object = None
    close: object = lambda: None

    @property
    def motors(self):
        return 6 * len(self.arms) + (2 if self.head else 0) + (2 if self.base else 0)


def config(name):
    f = ROOT / "robots" / f"{name}.json"
    if not f.exists():
        raise SystemExit(f"no robot called {name}: there are {[p.stem for p in (ROOT / 'robots').glob('*.json')]}")
    return json.loads(f.read_text(encoding="utf-8"))


def find_port(board):
    """The port of a control board. By serial number: COM numbers move when a cable is replugged."""
    from serial.tools import list_ports
    if board.get("serial"):
        for p in list_ports.comports():
            if p.serial_number == board["serial"]:
                return p.device
    if board.get("port"):
        return board["port"]
    raise SystemExit(f"no control board {board}: plug it in, or put its serial number into robots/*.json")


def open_robot(name="desk", fake=False, port=None):
    c = config(name)
    from .desk import open_desk
    if all(isinstance(x, str) for x in c["arms"].values()):        # several arms, each with a file of its own
        each = {n: open_desk(x, config(x), fake) for n, x in c["arms"].items()}
        arms = {n: r.arms[r.main] for n, r in each.items()}; from .cart import BoardHead, BoardWheels
        head, base = (k(arms[c[n]["on"]], c[n]) if n in c else None for n, k in (("head", BoardHead), ("base", BoardWheels)))
        return RobotParts(name, arms, next(iter(each)), c["cameras"], head, base, lambda: [x.off() for x in (base, head) if x] + [r.close() for r in each.values()])
    if "base" in c or "head" in c:
        from .cart import open_cart
        return open_cart(name, c, fake)
    return open_desk(name, c, fake, port)
