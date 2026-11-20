"""Check tools/kinematics/so101_kinematics.py against placo, LeRobot's own solver.

placo has no Windows wheels, so this runs under Linux (WSL), in any venv that
has placo, numpy and LeRobot's extra deps:

    uv venv -p 3.12 /tmp/placo_check
    VIRTUAL_ENV=/tmp/placo_check uv pip install "placo>=0.9.6,<0.9.16" "cmeel-urdfdom>=4,<5" "cmeel-tinyxml2<11" numpy
    /tmp/placo_check/bin/python tools/kinematics/compare_with_placo.py

The placo calls copy lerobot/model/kinematics.py (LeRobot 0.6.1) line for line,
so agreement here means the numpy class gives LeRobot's answers.
"""

import sys
from pathlib import Path

import numpy as np
import placo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from so101_kinematics import ARM_JOINTS, DEFAULT_URDF, RobotKinematics  # noqa: E402

FRAME = "gripper_frame_link"
robot = placo.RobotWrapper(str(DEFAULT_URDF))
solver = placo.KinematicsSolver(robot)
solver.mask_fbase(True)
tip = solver.add_frame_task(FRAME, np.eye(4))


def placo_fk(q_deg):
    for n, v in zip(ARM_JOINTS, np.deg2rad(q_deg)):
        robot.set_joint(n, v)
    robot.update_kinematics()
    return robot.get_T_world_frame(FRAME)


ours = RobotKinematics()
rng = np.random.default_rng(1)
lo, hi = np.rad2deg(ours.lower), np.rad2deg(ours.upper)

pos_err, rot_err = [], []
for _ in range(1000):
    q = rng.uniform(lo, hi)
    A, B = ours.forward_kinematics(q), placo_fk(q)
    pos_err.append(np.linalg.norm(A[:3, 3] - B[:3, 3]))
    rot_err.append(np.abs(A[:3, :3] - B[:3, :3]).max())
print(f"FK, 1000 random joint sets: max position difference {max(pos_err)*1e6:.3f} um, "
      f"max rotation-matrix entry difference {max(rot_err):.2e}")

# IK: placo, run the way LeRobot runs it (one solve per call), repeated until it settles.
ik_ours, ik_placo = [], []
for _ in range(100):
    q_true = rng.uniform(lo * 0.8, hi * 0.8)
    T = ours.forward_kinematics(q_true)
    start = q_true + rng.normal(0, 15, size=5)

    q = ours.inverse_kinematics(start, T, orientation_weight=0.0)
    ik_ours.append(np.linalg.norm(ours.forward_kinematics(q)[:3, 3] - T[:3, 3]))

    for n, v in zip(ARM_JOINTS, np.deg2rad(start)):
        robot.set_joint(n, v)
    tip.T_world_frame = T
    tip.configure(FRAME, "soft", 1.0, 0.0)
    for _ in range(50):
        solver.solve(True)
        robot.update_kinematics()
    qp = np.rad2deg([robot.get_joint(n) for n in ARM_JOINTS])
    ik_placo.append(np.linalg.norm(placo_fk(qp)[:3, 3] - T[:3, 3]))
print(f"IK position only, 100 reachable targets: ours worst {max(ik_ours)*1000:.3f} mm, "
      f"placo (50 steps) worst {max(ik_placo)*1000:.3f} mm")
