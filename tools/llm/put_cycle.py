"""Pick a cube with the stacking grip and put it back where the nip says it was; nip again.
How far one grab+put moves it is the in-hand error, with no target cube involved.

    python tools/llm/put_cycle.py blue 3

Note: this calls stack.put directly, so it does not include stack.PUT_OUT (the place_on correction):
it measures the raw shift that PUT_OUT is there to cancel."""
import sys, math; sys.path.insert(0, 'tools/llm')
import numpy as np, cubes as C, stack as S
from tool import look
col = sys.argv[1]; n = int(sys.argv[2])
cubes = look(); c = cubes[col]; log = []
m = S.measure_top(col, (c["x"], c["y"]), C.TABLE_Z, log)
c = {**c, "x": m[0], "y": m[1], "th": m[3] % 90}
yaw = S.square(c); c = S.centre(c, yaw, log)
for i in range(n):
    p0 = np.array([c["x"], c["y"]]); yaw = S.square(c)
    z = C.TABLE_Z + S.HOLD_Z; travel = max(z + 2.8, 9)
    lean = S.common_lean(c, yaw, p0, z, travel)
    h = S.grab(c, yaw, lean, log)
    if h is None:
        print("missed", log[-2:]); break
    r = S.put(*p0, C.TABLE_Z + h, S.tangential(*p0), lean, travel)
    log2 = []; c2 = S.centre({**c}, S.square(c), log2)
    # centre only corrects along one axis; re-measure with the wrist for the other
    m2 = S.measure_top(col, (c2["x"], c2["y"]), C.TABLE_Z, log2)
    d = np.array([c2["x"], c2["y"]]) - p0
    rad = np.array([p0[0] - S.BASE_X, p0[1]]); rad /= np.linalg.norm(rad); tan = np.array([-rad[1], rad[0]])
    dw = np.array([m2[0], m2[1]]) - np.array([m[0], m[1]]) if m2 else None
    print(i + 1, "grab yaw", round(yaw, 1), "put yaw", round(S.tangential(*p0), 1), "lean", lean,
          "nip shift out", round(float(d @ rad), 2), "side", round(float(d @ tan), 2),
          "wrist shift out", None if dw is None else round(float(dw @ rad), 2), "side", None if dw is None else round(float(dw @ tan), 2), r, log2, flush=True)
    c = c2; m = m2 or m
C.ready(); C.cmd("home")
