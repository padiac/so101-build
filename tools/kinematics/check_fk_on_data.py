"""Does the URDF agree with this arm? Check it against the recordings, no motion needed.

Every recorded grasp happened with the fingers around a cube sitting on a
surface (the bowl floor or the table). If the URDF and the calibration agree
with the real arm, forward kinematics at the moment the gripper closes should
put the fingertips at nearly the same height every time, a centimetre or two
above that surface. A wrong sign or a large zero offset on any joint would
smear those heights over many centimetres instead.

    .venv-win/Scripts/python.exe tools/kinematics/check_fk_on_data.py [dataset ...]

Prints, per dataset, the spread of tip heights and positions at grasp moments,
the rest pose, and the reach of the recorded motion.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from so101_kinematics import ROOT, RobotKinematics  # noqa: E402

GRIP_CLOSED, GRIP_OPEN = 16.0, 22.0  # same thresholds as tools/dataset/review_server.py


def find_dataset(name):
    return next((ROOT / "datasets").glob(f"*/{name}"), ROOT / "datasets" / name)


def grasp_frames(grip_cmd):
    """Indices where the commanded gripper closes (with hysteresis)."""
    out, armed = [], grip_cmd[0] > GRIP_OPEN
    for i, g in enumerate(grip_cmd):
        if armed and g < GRIP_CLOSED:
            out.append(i)
            armed = False
        elif g > GRIP_OPEN:
            armed = True
    return out


def describe(name, kin):
    ds = find_dataset(name)
    frames = pd.concat(
        [pd.read_parquet(f, columns=["episode_index", "observation.state", "action"])
         for f in sorted((ds / "data").glob("*/*.parquet"))]
    )
    tips, rest, everything = [], [], []
    for _, ep in frames.groupby("episode_index"):
        state = np.stack(ep["observation.state"].values)
        action = np.stack(ep["action"].values)
        # The arm is still closing for a few frames after the command; take the
        # state a third of a second later, when the fingers are on the cube.
        for i in grasp_frames(action[:, 5]):
            j = min(i + 10, len(state) - 1)
            tips.append(kin.forward_kinematics(state[j, :5])[:3, 3])
        rest.append(kin.forward_kinematics(state[0, :5])[:3, 3])
        everything.append(np.array([kin.forward_kinematics(s[:5])[:3, 3] for s in state[::15]]))
    tips, rest, everything = np.array(tips) * 100, np.array(rest) * 100, np.concatenate(everything) * 100

    def pct(a):
        return f"{np.percentile(a, 10):6.1f} {np.median(a):6.1f} {np.percentile(a, 90):6.1f}"

    print(f"\n== {name}: {frames.episode_index.nunique()} episodes, {len(tips)} grasps "
          f"(cm, base frame; 10th / median / 90th percentile)")
    print(f"  grasp tip x  {pct(tips[:, 0])}")
    print(f"  grasp tip y  {pct(tips[:, 1])}")
    print(f"  grasp tip z  {pct(tips[:, 2])}   spread 10-90: {np.percentile(tips[:, 2], 90) - np.percentile(tips[:, 2], 10):.1f} cm")
    print(f"  rest tip     x {np.median(rest[:, 0]):.1f}  y {np.median(rest[:, 1]):.1f}  z {np.median(rest[:, 2]):.1f}")
    print(f"  lowest tip in all motion (1st percentile) z {np.percentile(everything[:, 2], 1):.1f}, "
          f"farthest reach {np.percentile(np.linalg.norm(everything[:, :2], axis=1), 99):.1f}")
    return tips


if __name__ == "__main__":
    np.set_printoptions(precision=1, suppress=True)
    kin = RobotKinematics()
    for name in sys.argv[1:] or ["so101_emptybowl", "so101_color6", "so101_v3"]:
        describe(name, kin)
