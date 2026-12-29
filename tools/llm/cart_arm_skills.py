r"""Skills of one arm on the cart, one command each. tool.py passes every command here when the arm server runs cart_arm
(the old arm) or cart_arm_2 (the second one). Where each looks and puts a cube down: "skill" in robots/<name>.json.

    bot look      photo of the head camera: figures/llm/head.jpg
    bot take_out  pick the cube out of the bowl and put it on the free table beside it
    bot put_in    pick up the cube on the table and put it into the bowl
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


def see(name, in_bowl=None):
    """One picture of the wrist camera and what stands where in it. The arm has just stopped."""
    import cv2
    import numpy as np
    import table
    from so101_kinematics import RobotKinematics
    time.sleep(.3); q = list(send("state")["joints"].values())[:5]; jpg = frame("wrist")
    (PICS / f"{name}.jpg").write_bytes(jpg)
    # the first look is from high up with the hand leaning 28 degrees: there the angles are off a little and the cube came
    # out 2.5 cm away (2026-12-29), so that one posture may have its own camera numbers
    T = RobotKinematics().forward_kinematics(np.array(q)); cam = table.M["wrist"]; table.M["wrist"] = table.M.get("wrist_look", cam) if name == "1_look" else cam
    try:
        return table.find(cv2.imdecode(np.frombuffer(jpg, np.uint8), 1), T, in_bowl)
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
    return all(ik_fast(x, y, max(table.on_table([[p[0], p[1], h]])[0][2], -3), yaw, (0, 6, 12, 20, 28))[0] is not None for h in (OVER, down))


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
        return cmd(f"tip x={x:.2f} y={y:.2f} z={max(z, -3):.2f} yaw={yaw:.1f} speed={speed} {more}", must)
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


def here(name):
    """On the Pi, next to the motors."""
    t0 = time.time(); log = {}; PICS.mkdir(parents=True, exist_ok=True)
    for p in PICS.glob("*.jpg"):
        p.unlink()
    try:
        ok, said = True, carry(log, name == "put_in", head_look(send("state")["robot"]))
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
    if args[0] not in ("put_in", "take_out"):
        print(json.dumps({"ok": False, "said": f"no command {args[0]} for the arm on the cart: look, take_out, put_in, home"})); return 1
    pf = preflight.check()
    if not pf["ok"]:
        print(json.dumps({"ok": False, "said": "hardware problem: " + "; ".join(pf["problems"])})); return 1
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "pi", f"cd ~/so101/repo && ../venv/bin/python tools/llm/cart_arm_skills.py --here {args[0]}"],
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
    sys.exit(here(sys.argv[2]) if sys.argv[1:2] == ["--here"] else main(sys.argv[1:] or ["look"]))
