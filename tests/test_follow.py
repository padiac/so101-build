"""The follow mode of the arm server with made-up motors: gentle start, holds when nobody steers, every joint goes to its end. About 20 seconds, no robot.

    python tests/test_follow.py
"""
import json, subprocess, sys, time, urllib.request
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT / "tools" / "leader")]
import follow  # noqa: E402

PORT = 8799
def ask(path, **b):
    return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", json.dumps(b).encode(), timeout=5).read())
def steer(line, q, s):
    out = []
    for _ in range(int(s * 30)):
        line.send({"arm": "right", "q": list(q)}); time.sleep(1 / 30)
        if line.last:
            out.append([time.time(), *line.last["arms"]["right"]["joints"].values(), line.last["arms"]["right"]["tip_cm"][2]])
    return np.array(out)

assert abs(follow.degrees([2029, 2008, 2063, 1995, 2047, 1110])[0]) < .1 and follow.degrees([2029] * 5 + [2337])[5] == 45
srv = subprocess.Popen([sys.executable, str(ROOT / "tools/llm/arm_server.py"), "--robot", "cart_arms", "--fake", "--http", str(PORT), "--out", str(ROOT / "figures/llm/fake")], stdout=subprocess.DEVNULL)
try:
    for _ in range(60):
        try: s = ask("/state"); break
        except OSError: time.sleep(.5)
    q0 = np.array(list(s["arms"]["right"]["joints"].values())); line = follow.Line(PORT)
    ZERO = np.array([0, 1.89, -5.01, -5.84, 0]); up = np.array([0, -40, 40, 60, -40, 20.]); a = steer(line, up, 6)
    v = lambda a: np.abs(np.diff(a[:, 1:6], axis=0)).max(1).sum() / (a[-1, 0] - a[0, 0])
    print("start", q0, "-> reached", a[-1, 1:7], "| first second", round(np.abs(a[30, 1:6] - a[0, 1:6]).max()), "degrees")
    assert np.abs(a[-1, 1:6] - up[:5] - ZERO).max() < 1.5 and np.abs(a[30, 1:6] - a[0, 1:6]).max() < 32
    b = steer(line, up + [40, 0, 0, 0, 0, 0], 1.2); print("caught up, 40 degrees in 1.2 s:", round(b[-1, 1]))
    assert 30 < b[-1, 1]
    for q, want in (([90, -40, 40, 60, -90, 20], [90, -38.1, 35, 54.2, -90]), ([-90, -40, 40, 60, 90, 20], [-90, -38.1, 35, 54.2, 90])):
        c = steer(line, q, 4.5); print("far round:", c[-1, 1:6]); assert np.abs(c[-1, 1:6] - want).max() < 1.5
    time.sleep(1); x = ask("/state")["arms"]["right"]["joints"]; time.sleep(1); y = ask("/state")["arms"]["right"]; print("nobody steers: stays", y["event"] or "without alarm"); assert x == y["joints"] and not y["frozen"]
    d = steer(line, up, 7); assert np.abs(d[-1, 1:6] - up[:5] - ZERO).max() < 1.5; e = steer(line, [0, -40, 40, 103, -40, 20], 2); print('wrist bent to the end:', e[-1, 4]); assert 95 < e[-1, 4] < 97; e = steer(line, [0, -40, 40, -85, -40, 20], 3.5); print('and up:', e[-1, 4]); assert -93 < e[-1, 4] < -88; print("goes on after a break\nall right")
finally:
    srv.kill()
