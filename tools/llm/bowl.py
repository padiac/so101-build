r"""Bowl close-up with a base-frame grid, for the model to read positions from.

H maps top-camera pixels to the tip position (cm, base frame) that grasps a cube
seen there; fitted on recorded grasps, see fit_camera.py. Valid while the top
camera stays where it was during so101_emptybowl.

    bowl.py                 crop with a 5 cm grid -> figures/llm/bowl.jpg
    bowl.py 405,238 ...     pixel -> tip x y
"""
import sys
from pathlib import Path
import cv2, numpy as np
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "figures" / "llm"
H = np.load(Path(__file__).with_name("top_to_base.npy"))

def to_base(u, v):
    p = H @ [u, v, 1.0]; return p[:2] / p[2]

def to_px(x, y):
    p = np.linalg.inv(H) @ [x, y, 1.0]; return p[:2] / p[2]

if __name__ == "__main__":
    if len(sys.argv) > 1:
        for a in sys.argv[1:]:
            u, v = map(float, a.split(",")); x, y = to_base(u, v); print(f"px {u:.0f},{v:.0f} -> x={x:.1f} y={y:.1f}")
    else:
        im = cv2.imread(str(OUT / "top.jpg")); u0, v0, u1, v1, k = 195, 105, 600, 365, 3
        c = cv2.resize(im[v0:v1, u0:u1], None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
        f = lambda p: (int((p[0] - u0) * k), int((p[1] - v0) * k))
        for x in range(10, 41, 5):
            cv2.polylines(c, [np.array([f(to_px(x, y)) for y in range(-15, 26, 5)])], False, (0, 220, 220), 1)
        for y in range(-15, 26, 5):
            cv2.polylines(c, [np.array([f(to_px(x, y)) for x in range(10, 41, 5)])], False, (0, 220, 220), 1)
            for x in range(10, 41, 5):
                cv2.putText(c, f"{x},{y}", f(to_px(x, y)), 0, 0.45, (0, 255, 0), 1)
        cv2.imwrite(str(OUT / "bowl.jpg"), c)
