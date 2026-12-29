r"""The cart's skills, one command each, for a language model to call through .\bot.ps1.

    bot look [PAN TILT]      turn the head there (degrees, + left, + down), photo to figures/llm/head.jpg
    bot around               three photos side by side, left to right: figures/llm/around.jpg
    bot where U V            the thing at that pixel of head.jpg: how far, which way to turn
    bot drive M              forward M metres (negative: back), at most 1
    bot turn DEG             turn left DEG degrees (negative: right), at most 180
    bot grip left|right open|close
    bot home                 fold both arms, head straight ahead, wheels stopped

tool.py passes every command here when the arm server runs the cart. The cube skills are not offered: they
rely on the desk's camera calibration. Taking things from a table with the cart needs the head camera's
place relative to the arms, which can only be measured on the built cart.
"""
import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import ledger  # noqa: E402
import preflight  # noqa: E402

LOCK = HERE / "tool.lock"
OUT = HERE.parents[1] / "figures" / "llm"
URL = os.environ.get("SO101_SERVER", "http://127.0.0.1:8765")
MOVES = ("look", "around", "drive", "turn", "grip")


def send(path, **body):
    req = urllib.request.Request(f"{URL}/{path}", json.dumps(body).encode(), method="POST")
    return json.loads(urllib.request.urlopen(req, timeout=90).read())


def mine():
    try:
        return "cart" in send("state")
    except OSError:
        return False


def robot():
    try:
        return send("state").get("robot")
    except OSError:
        return None


def frame():
    b = urllib.request.urlopen(f"{URL}/frame/head", timeout=5).read()
    return cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)


def look(pan=None, tilt=None):
    if pan is not None:
        r = send("head", pan=pan, tilt=tilt)
        if r["result"] != "ok":
            return None, r["result"]
        time.sleep(0.3)                                    # the picture must be from after the head stopped
    return frame(), "ok"


def direction(cm, pan, tilt):
    """Camera (right, down, ahead) in cm -> degrees to turn left, metres along the floor, cm below the camera."""
    x, y, z = cm; t = math.radians(tilt)
    ahead, below = z * math.cos(t) - y * math.sin(t), z * math.sin(t) + y * math.cos(t)
    return {"turn": round(pan - math.degrees(math.atan2(x, ahead)), 1), "metres": round(math.hypot(x, ahead) / 100, 2),
            "below_camera_cm": round(below)}


def run(args):
    """(ok, said, extra)"""
    cmd, a = args[0], args[1:]; OUT.mkdir(parents=True, exist_ok=True)
    if cmd == "look":
        f, said = look(*(float(v) for v in a[:2])) if len(a) >= 2 else look()
        if f is None:
            return False, said, {}
        cv2.imwrite(str(OUT / "head.jpg"), f); c = send("state")["cart"]
        return True, "see figures/llm/head.jpg", {"pan": c["pan"], "tilt": c["tilt"]}
    if cmd == "around":
        pics = []
        for pan in (60, 0, -60):
            f, said = look(pan, 20)
            if f is None:
                return False, said, {}
            cv2.putText(f, f"pan {pan}", (12, 36), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 255, 255), 2); pics.append(f)
        send("head", pan=0, tilt=20); cv2.imwrite(str(OUT / "around.jpg"), cv2.hconcat(pics))
        return True, "see figures/llm/around.jpg: left (pan 60), ahead, right (pan -60)", {}
    if cmd == "where":
        r = send("point", u=float(a[0]), v=float(a[1])); c = r["cart"]
        if r["result"] != "ok":
            return False, r["result"] + ": pick a pixel nearer the middle of the thing", {}
        d = direction(r["cm"], c["pan"], c["tilt"])
        return True, f"{d['metres']} m away; turn {d['turn']} to face it", d
    if cmd in ("drive", "turn"):
        r = send("drive", **{"m" if cmd == "drive" else "deg": float(a[0])}); g = r["cart"]["gone"]
        did = f"drove {g['m']:.2f} m" if cmd == "drive" else f"turned {g['deg']:.0f} degrees"
        return r["result"] == "ok", did + " (by the wheels)" if r["result"] == "ok" else r["result"], {}
    if cmd == "grip":
        if len(a) != 2 or a[0] not in ("left", "right") or a[1] not in ("open", "close"):
            return False, "usage: grip left|right open|close", {}
        r = send("grip", arm=a[0], **({"pos": 37} if a[1] == "open" else {"soft": 3}))
        return r["result"] == "ok", r["result"], {"gripper": r["gripper"]}
    if cmd == "home":
        r = send("home"); h = send("head", pan=0, tilt=0)["result"]
        return r["result"] == "ok" and h == "ok", f"arms: {r['result']}; head: {h}", {}
    if cmd == "state":
        s = send("state"); return True, "see state", {"cart": s["cart"], "arms": {n: x["joints"] for n, x in s["arms"].items()}}
    return False, f"the cart has no skill called {cmd}. It has: {', '.join(MOVES)}, where, home, state", {}


def main(args):
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 600:
        print(json.dumps({"ok": False, "said": "another command is running"})); return 1
    LOCK.write_text(json.dumps({"pid": os.getpid(), "cmd": " ".join(args), "t": time.time()}))
    t0 = time.time(); s = send("state"); own = "SO101_RUN" not in os.environ
    try:
        if s["frozen"] and args[0] != "state":
            ok, said, extra = False, "the robot is stopped: " + s["event"], {}
        elif args[0] in ("drive", "turn", "grip") and (s["cooling"] or max(s["temp"] or [0]) >= preflight.WARM):
            ok, said, extra = False, f"a motor is hot ({max(s['temp'])} C): let it cool for a few minutes", {}
        else:
            ok, said, extra = run(args)
    except (OSError, ValueError, IndexError) as e:
        ok, said, extra = False, f"stopped: {type(e).__name__}: {e}", {}
    finally:
        LOCK.unlink(missing_ok=True)
    out = {"ok": ok, "said": said, "seconds": round(time.time() - t0, 1), **extra}
    if not s.get("fake"):                                  # simulated runs are not experience
        if own:
            ledger.record("task_start", source="command", task=" ".join(args))
        ledger.record("skill", cmd=" ".join(args), ok=ok, said=said, seconds=out["seconds"], cart=True)
        if own:
            ledger.record("task_end", ok=ok, seconds=out["seconds"])
    print(json.dumps(out, ensure_ascii=False)); return 0 if ok else 1


RULES = r"""You control a small home robot through one command: .\bot.ps1 (PowerShell). It is a cart with two driven
wheels, a head with a camera that turns and tilts, and two arms. It is about 40 cm wide.

.\bot.ps1 look               photo from the head as it stands now: figures/llm/head.jpg
.\bot.ps1 look PAN TILT      turn the head first; degrees, + is left and down; pan -90..90, tilt -30..60
.\bot.ps1 around             three photos side by side, left / ahead / right: figures/llm/around.jpg
.\bot.ps1 where U V          how far the thing at pixel U,V of the last head.jpg is and how much to turn to face it
.\bot.ps1 drive M            forward M metres, negative is back; at most 1 at a time
.\bot.ps1 turn DEG           turn the cart left by DEG degrees, negative is right
.\bot.ps1 grip SIDE open|close      SIDE is left or right
.\bot.ps1 home               fold the arms, head straight, wheels stopped

Every command prints JSON: {"ok": ..., "said": ..., ...}.

How to work:
- Before your first command, write one line that starts with GOAL: and says what will be true at the end.
- Read the photo file after each look or around: you see nothing otherwise.
- Look before every drive, with the head straight (look 0 20), and drive only over floor you can see is free.
  Never drive towards stairs, a step, a pet or a person closer than 1 m. If you are not sure, do not drive.
- Drive distances are what the wheels did; they slip. After each drive or turn, look again before the next one.
- Going to something: look, where, turn to face it, drive half the distance, look again. Stop 0.5 m short of it.
- The arms cannot reach for things yet: if the task needs that, go there, say so and stop.
- Do not repeat a failing command more than twice. Use at most 30 commands.
- Run one command at a time with a timeout of 600000 ms, never in the background. Use no other command or tool,
  except Read on those two photos.
- Finish with one short paragraph in the user's language: what you did and whether it worked."""
