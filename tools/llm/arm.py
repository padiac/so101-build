r"""Send commands to arm_server.py, one after another; stops at the first one refused.

    python tools\llm\arm.py state
    python tools\llm\arm.py "tip x=22 y=-4 z=14 yaw=90 speed=20" "grip pos=32" snap
"""
import json
import sys
import time
import urllib.request


TOUCH = None                                               # names of what the fingers may touch now (scene.py); everything else the arms refuse to run into
ARM = None                                                 # "left" or "right" where the robot has two; None: its first


def ask(path, body=None, port=8765, timeout=90):
    """One request, its raw answer. The network to the robot drops for a few seconds now and then (2026-12-30, a finger was left standing on a
    switch): what may safely be said twice, a place to go to or a question, is said again for 15 s. A drive is not: it would go twice as far."""
    t = time.time(); end = t + 15
    while True:
        try:
            r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/{path}", None if body is None else json.dumps(body).encode()), timeout=timeout).read()
            if time.time() - t > 2 and path.split("/")[0] in ("state", "frame"):      # these take .1 s: the network, or a camera without a fresh picture
                print(f"  ({path} took {time.time() - t:.1f} s)", flush=True)
            return r
        except OSError:
            if path.split("/")[0] not in ("state", "joints", "home", "head", "frame") or time.time() > end:
                raise
            time.sleep(1)


def send(text, port=8765):
    path, *kv = text.split()
    body = {k: float(v) for k, v in (p.split("=") for p in kv)}
    if ARM:
        body["arm"] = ARM
    if TOUCH:
        body["touch"] = TOUCH
    return json.loads(ask(path, body, port))


if __name__ == "__main__":
    for cmd in sys.argv[1:]:
        r = send(cmd)
        j = r.get("joints", {})
        print(f"{cmd:44s} {r['result']:10s} tip {r.get('tip_cm')} yaw {r.get('yaw')} grip {r.get('gripper')} "
              f"q {[round(v) for v in j.values()]}")
        if r["result"] != "ok":
            sys.exit(1)
