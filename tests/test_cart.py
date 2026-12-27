r"""Everything that can be checked without a robot, on simulated motors (devices/fake.py).

    .venv-win\Scripts\python.exe -m unittest discover tests        about a minute

What this cannot show: which way the real wheels and head turn, slipping, gravity, the cameras.
"""
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "llm")]
PORTS = {"desk": 8791, "cart": 8792}


def post(robot, path, timeout=60, **body):
    r = urllib.request.Request(f"http://127.0.0.1:{PORTS[robot]}/{path}", json.dumps(body).encode(), method="POST")
    return json.loads(urllib.request.urlopen(r, timeout=timeout).read())


class Servers(unittest.TestCase):
    """The real arm server, once for each robot."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); cls.p = {}
        for name, port in PORTS.items():
            cls.p[name] = subprocess.Popen([sys.executable, str(ROOT / "tools/llm/arm_server.py"), "--robot", name, "--fake", "--http", str(port),
                                            "--out", cls.tmp.name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=ROOT)
        end = time.time() + 60
        for name in PORTS:
            while True:
                try:
                    post(name, "state", 2); break
                except OSError:
                    if time.time() > end or cls.p[name].poll() is not None:
                        cls.tearDownClass(); raise
                    time.sleep(0.3)

    @classmethod
    def tearDownClass(cls):
        for p in cls.p.values():
            p.kill(); p.wait()
        cls.tmp.cleanup()

    def setUp(self):
        for n in PORTS:
            post(n, "resume")

    def test_desk_is_as_before(self):
        s = post("desk", "state")
        self.assertEqual((len(s["temp"]), s["motors"], s["robot"]), (6, 6, "desk"))
        self.assertNotIn("cart", s)
        r = post("desk", "tip", x=24, y=-6, z=12, yaw=90)
        self.assertEqual(r["result"], "ok"); self.assertLess(max(abs(a - b) for a, b in zip(r["tip_cm"], (24, -6, 12))), 0.5)
        self.assertLess(post("desk", "grip", pos=-6)["gripper"], -4)          # my_follower's fingers close past zero (P22)
        self.assertIn("refused", post("desk", "drive", m=0.1)["result"])
        self.assertEqual(post("desk", "snap", top=1)["result"], "ok")

    def test_arms_are_separate(self):
        a = post("cart", "tip", arm="left", x=24, y=5, z=14, yaw=90); b = post("cart", "tip", arm="right", x=22, y=-8, z=12, yaw=90)
        self.assertEqual((a["result"], b["result"]), ("ok", "ok"))
        s = post("cart", "state")["arms"]
        for side, want in (("left", (24, 5, 14)), ("right", (22, -8, 12))):
            self.assertLess(max(abs(x - y) for x, y in zip(s[side]["tip_cm"], want)), 0.5)
        self.assertIn("no arm called", post("cart", "grip", arm="middle", pos=3)["result"])

    def test_drive_and_turn(self):
        for body, key, want, tol in (({"m": 0.15}, "m", 0.15, 0.01), ({"m": -0.1}, "m", -0.1, 0.01), ({"deg": 45}, "deg", 45, 2), ({"deg": -30}, "deg", -30, 2)):
            r = post("cart", "drive", **body); g = r["cart"]["gone"]
            self.assertEqual(r["result"], "ok"); self.assertAlmostEqual(g[key], want, delta=tol)
            self.assertAlmostEqual(g["deg" if key == "m" else "m"], 0, delta=1)
        self.assertIn("refused", post("cart", "drive", m=5)["result"])

    def test_stop_while_driving(self):
        out = {}; t = threading.Thread(target=lambda: out.update(post("cart", "drive", m=0.9))); t.start(); time.sleep(1.0)
        t0 = time.time(); s = post("cart", "stop"); self.assertLess(time.time() - t0, 0.5)
        t.join(3); self.assertIn("frozen", out["result"]); self.assertTrue(s["frozen"])
        time.sleep(0.2); a = post("cart", "state")["cart"]["gone"]; time.sleep(0.5)
        self.assertEqual(a, post("cart", "state")["cart"]["gone"]); self.assertIn("frozen", post("cart", "head", pan=10)["result"])

    def test_held_button_runs_out(self):
        post("cart", "hold", x=0.1); time.sleep(0.4); self.assertTrue(post("cart", "state")["cart"]["driving"])
        time.sleep(1.2); self.assertFalse(post("cart", "state")["cart"]["driving"])

    def test_head_and_point(self):
        r = post("cart", "head", pan=30, tilt=200)                               # tilt is cut to its limit
        self.assertEqual(r["result"], "ok"); self.assertAlmostEqual(r["cart"]["pan"], 30, delta=3); self.assertAlmostEqual(r["cart"]["tilt"], 60, delta=3)
        self.assertEqual(post("cart", "point", u=320, v=240)["cm"], [0, 0, 80])


class NoServer(unittest.TestCase):
    def test_blocked_wheel_stops(self):
        from cart_motion import CartMotion
        from devices import open_robot
        r = open_robot("cart", fake=True); m = CartMotion(r.head, r.base, ROOT / "tests" / "no_such_file")
        for i in r.base.c["ids"]:
            r.cart.bus2.fake[i].stuck = True
        try:
            self.assertIn("blocks", m.drive(metres=0.5)); self.assertEqual([r.cart.bus2.fake[i].reg[46] & 0x7FFF for i in r.base.c["ids"]], [0, 0])
        finally:
            m.alive = False; m.join(2)

    def test_swapped_boards_are_refused(self):
        from devices import config
        from devices.cart import make_cart
        cart = make_cart(config("cart"), fake=True)
        for f, g in zip(list(cart.bus1.fake.values())[:6], list(cart.bus2.fake.values())[:6]):
            f.reg[31], g.reg[31] = g.reg[31], f.reg[31]
        with self.assertRaises(SystemExit):
            cart.connect()

    def test_direction(self):
        from cart_skills import direction
        d = direction((0, 0, 100), 20, 0); self.assertEqual((d["turn"], d["metres"], d["below_camera_cm"]), (20, 1.0, 0))
        d = direction((0, 0, 100), 0, 60); self.assertEqual((d["metres"], d["below_camera_cm"]), (0.5, 87))   # looking down at the floor
        self.assertLess(direction((50, 0, 100), 0, 0)["turn"], 0)                                          # right of the middle: turn right


if __name__ == "__main__":
    unittest.main()
