"""On the Pi, beside the Joy-Con program (launch.py starts and ends it) or the leader arm's (auto.py does): what the owner shows by steering is kept, as an example of how a thing is done.
Only when ~/so101/record_on exists (ssh pi touch so101/record_on); the owner does not want it now (2027-01-02).
Records by itself from the moment an arm is up or the wheels turn until 20 s after all is at rest. One folder each in figures/llm/teach/:
    joints.jsonl                 20 times a second: where the joints are, what was ordered, wheels, which arm is up
    head_*.jpg, left_*, right_*  5 a second while something moves, else 1; named by milliseconds since the start
    depth_*.png                  the head's distances in mm, every 2 s, as tools/llm/head.py takes them

    venv/bin/python record.py joycon|leader [state file] [folder]
"""
import json
import os
import shutil
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "llm")]
LEADER = sys.argv[1:2] == ["leader"]; UP = Path("/dev/shm/leader_up")
STATE = Path(sys.argv[2] if len(sys.argv) > 2 else "/dev/shm/xle_state.json"); OUT = Path(sys.argv[3] if len(sys.argv) > 3 else ROOT / "figures" / "llm" / "teach")
ON = Path.home() / "so101" / "record_on"
REST, SHORT, FREE = 20., 8., 2e9                           # s, s, bytes that stay free on the card


def say(*a):
    print(time.strftime("[REC] %H:%M:%S"), *a, flush=True)


def ask(path):
    return urllib.request.urlopen("http://127.0.0.1:8765" + path, timeout=1).read()


class Mine:
    """A camera opened here: the arm server is off."""
    def __init__(self, c):
        self.c = c

    def get(self):
        import cv2
        return None if self.c.f is None or time.time() - self.c.t > 1 else cv2.imencode(".jpg", self.c.f, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()


class Theirs:
    """The arm server has the cameras."""
    def __init__(self, name):
        self.name = name

    def get(self):
        try:
            return ask("/frame/" + self.name) or None
        except OSError:
            return None


def state():
    if LEADER:
        try:
            r = json.loads(ask("/state")); c = r["cart"]
            at = {f"{n}_arm_{k}.pos": v for n, x in r["arms"].items() for k, v in x["joints"].items()}
            return {"t": time.time(), "arms": {n: "up" if UP.exists() and n == "right" else "off" for n in r["arms"]}, "goal": {}, "at": {**at, "head_motor_1.pos": c["pan"], "head_motor_2.pos": c["tilt"], "x.vel": .1 if c["driving"] else 0., "gone": c["gone"]}}
        except (OSError, ValueError, KeyError):
            return None
    try:
        s = json.loads(STATE.read_text()); return s if time.time() - s["t"] < 1 else None
    except (OSError, ValueError, KeyError):
        return None


def driving(s):
    return any(abs(s["at"].get(k, 0)) > lim for k, lim in (("x.vel", .01), ("theta.vel", 2)))


def main():
    import cv2
    import head as eye
    import numpy as np
    from devices import config
    if not LEADER:
        from arm_server import Cam, finger_visible
    os.nice(10); cv2.setNumThreads(1); C = config("cart_arms")["cameras"]; cams = {}      # opened with the first thing to record
    folder = log = None; began = last = pic = deep = told = 0.; before = {}; moved = 0.; n = 0; worker = None

    def distances(f):
        try:
            cv2.imwrite(str(f), (np.nan_to_num(eye.snap("cart_arm", 2, False)) * 10).clip(0, 65535).astype(np.uint16), [cv2.IMWRITE_PNG_COMPRESSION, 1])
        except Exception as e:
            say("no distances:", type(e).__name__, e)

    while True:
        time.sleep(.1 if LEADER else .04); s, t = state(), time.time()
        active = bool(s) and ON.exists() and (driving(s) or any(v != "off" for k, v in s["arms"].items() if k != "head"))
        if active:
            last = t
        if folder is None:
            if not active or shutil.disk_usage(ROOT).free < FREE:
                if active and t - told > 60:
                    told = t; say("the card is full: nothing is recorded")
                continue
            if not cams:
                cams = {n: Theirs(k) for n, k in (("head", "head"), ("left", "left_wrist"), ("right", "right_wrist"))} if LEADER else {"head": Mine(Cam(C["head"], size=(1280, 720))), "left": Mine(Cam(C["left_wrist"], finger_visible)), "right": Mine(Cam(C["right_wrist"], finger_visible))}
            folder = OUT / time.strftime("%m-%d_%H%M%S"); folder.mkdir(parents=True); log = open(folder / "joints.jsonl", "w"); began, n, before, moved = t, 0, {}, t; say("records", folder.name)
        ms = int((t - began) * 1000)
        if s and s["t"] != before.get("t"):
            old = before.get("ref", {}); far = max((abs(v - old.get(k, 1e9)) for k, v in s["at"].items() if k.endswith(".pos")), default=0)
            ref = old
            if far > 1 or driving(s):
                moved = t; ref = s["at"]
            before = {"t": s["t"], "ref": ref}; log.write(json.dumps({"ms": ms, **{k: s[k] for k in ("arms", "at", "goal")}}) + "\n")
        if t - pic >= (.2 if t - moved < 1 else 1):
            pic = t
            for name, c in cams.items():
                f = c.get()
                if f:
                    (folder / f"{name}_{ms:07d}.jpg").write_bytes(f); n += 1
            if t - deep > 2 and (worker is None or not worker.is_alive()):
                deep = t; worker = threading.Thread(target=distances, args=(folder / f"depth_{ms:07d}.png",), daemon=True); worker.start()
        if t - last > REST or shutil.disk_usage(ROOT).free < FREE:
            log.close()
            if worker:
                worker.join(5)
            (folder / "about.json").write_text(json.dumps({"seconds": round(last - began, 1), "pictures": n, "by": "leader" if LEADER else "joycon", "start": began}))
            if last - began < SHORT:
                shutil.rmtree(folder); say("too short, thrown away")      # its own folder, made above
            else:
                say("kept", folder.name, round(last - began), "s,", n, "pictures,", round(sum(f.stat().st_size for f in folder.iterdir()) / 1e6), "MB")
            folder = None


if __name__ == "__main__":
    main()
