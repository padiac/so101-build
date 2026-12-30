r"""Send commands to arm_server.py, one after another; stops at the first one refused.

    python tools\llm\arm.py state
    python tools\llm\arm.py "tip x=22 y=-4 z=14 yaw=90 speed=20" "grip pos=32" snap
"""
import json
import sys
import urllib.request


ARM = None                                                 # "left" or "right" where the robot has two; None: its first


def send(text, port=8765):
    path, *kv = text.split()
    body = {k: float(v) for k, v in (p.split("=") for p in kv)}
    if ARM:
        body["arm"] = ARM
    req = urllib.request.Request(f"http://127.0.0.1:{port}/{path}", json.dumps(body).encode(), method="POST")
    return json.loads(urllib.request.urlopen(req, timeout=90).read())


if __name__ == "__main__":
    for cmd in sys.argv[1:]:
        r = send(cmd)
        j = r.get("joints", {})
        print(f"{cmd:44s} {r['result']:10s} tip {r.get('tip_cm')} yaw {r.get('yaw')} grip {r.get('gripper')} "
              f"q {[round(v) for v in j.values()]}")
        if r["result"] != "ok":
            sys.exit(1)
