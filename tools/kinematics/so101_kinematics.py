"""Forward and inverse kinematics for the SO-101, in plain numpy.

LeRobot ships the same thing as ``lerobot.model.kinematics.RobotKinematics``,
but it is built on placo, and placo publishes no Windows wheels (building it
from source pulls in boost and fails). The robot is driven from Windows, so
this module reimplements the class with numpy only. It reads the official
URDF and keeps LeRobot's interface:

    kin = RobotKinematics()                       # urdf/so101/so101_new_calib.urdf
    T = kin.forward_kinematics(joints_deg)        # 4x4, metres, base frame
    q = kin.inverse_kinematics(joints_deg, T_target)

Joint values are the numbers the robot reports and records (LeRobot's
``use_degrees=True`` mode: 0 is the middle of the calibrated range). The URDF
"new calibration" puts each joint's zero at the middle of its range too, so the
two line up without an offset table. How well they line up on this particular
arm is something to measure, see ``tools/kinematics/check_fk_on_data.py``.

Coordinates of the base frame, as defined by the URDF: origin under the
shoulder at the bottom of the base, z up. ``python -m tools.kinematics.so101_kinematics``
prints a few poses as a quick self test.

``use_in_lerobot()`` swaps this class into LeRobot, so its end-effector
processors (``robots/so_follower/robot_kinematic_processor.py``) work on
Windows without placo.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_URDF = ROOT / "urdf" / "so101" / "so101_new_calib.urdf"
ARM_JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll"]


def _rpy_to_matrix(r: float, p: float, y: float) -> np.ndarray:
    """URDF convention: fixed-axis roll about x, then pitch about y, then yaw about z."""
    cr, sr, cp, sp, cy, sy = np.cos(r), np.sin(r), np.cos(p), np.sin(p), np.cos(y), np.sin(y)
    return np.array(
        [
            [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
            [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
            [-sp, cp * sr, cp * cr],
        ]
    )


def _axis_angle(axis: np.ndarray, angle: float) -> np.ndarray:
    k = axis / np.linalg.norm(axis)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(angle) * K + (1 - np.cos(angle)) * K @ K


def _rotation_log(R: np.ndarray) -> np.ndarray:
    """Rotation vector (axis times angle) of a rotation matrix."""
    cos = np.clip((np.trace(R) - 1) / 2, -1.0, 1.0)
    angle = np.arccos(cos)
    if angle < 1e-9:
        return np.zeros(3)
    if np.pi - angle < 1e-6:
        # Near 180 degrees the antisymmetric part vanishes; take the axis from R + I.
        M = (R + np.eye(3)) / 2
        axis = np.sqrt(np.clip(np.diag(M), 0, None))
        i = int(np.argmax(axis))
        axis = M[i] / axis[i]
        return axis / np.linalg.norm(axis) * angle
    w = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    return w / (2 * np.sin(angle)) * angle


@dataclass
class _Joint:
    name: str
    kind: str  # revolute, continuous, prismatic, fixed
    parent: str
    child: str
    origin: np.ndarray  # 4x4
    axis: np.ndarray
    lower: float
    upper: float


def _parse_urdf(path: Path) -> dict[str, _Joint]:
    joints = {}
    for j in ET.parse(path).getroot().findall("joint"):
        o = j.find("origin")
        xyz = np.array([float(v) for v in (o.get("xyz", "0 0 0") if o is not None else "0 0 0").split()])
        rpy = [float(v) for v in (o.get("rpy", "0 0 0") if o is not None else "0 0 0").split()]
        T = np.eye(4)
        T[:3, :3] = _rpy_to_matrix(*rpy)
        T[:3, 3] = xyz
        a = j.find("axis")
        axis = np.array([float(v) for v in a.get("xyz").split()]) if a is not None else np.array([1.0, 0, 0])
        lim = j.find("limit")
        lower = float(lim.get("lower", -np.inf)) if lim is not None else -np.inf
        upper = float(lim.get("upper", np.inf)) if lim is not None else np.inf
        if j.get("type") == "continuous":
            lower, upper = -np.inf, np.inf
        joints[j.get("name")] = _Joint(
            name=j.get("name"),
            kind=j.get("type"),
            parent=j.find("parent").get("link"),
            child=j.find("child").get("link"),
            origin=T,
            axis=axis,
            lower=lower,
            upper=upper,
        )
    return joints


class RobotKinematics:
    """Drop-in replacement for ``lerobot.model.kinematics.RobotKinematics``."""

    def __init__(
        self,
        urdf_path: str | Path = DEFAULT_URDF,
        target_frame_name: str = "gripper_frame_link",
        joint_names: list[str] | None = None,
    ):
        all_joints = _parse_urdf(Path(urdf_path))
        by_child = {j.child: j for j in all_joints.values()}

        chain = []
        link = target_frame_name
        while link in by_child:
            j = by_child[link]
            chain.append(j)
            link = j.parent
        if not chain:
            raise ValueError(f"no joint leads to frame {target_frame_name!r} in {urdf_path}")
        self.chain = chain[::-1]
        self.base_frame = link
        self.target_frame_name = target_frame_name

        movable = [j.name for j in self.chain if j.kind != "fixed"]
        if joint_names is None:
            joint_names = movable
        unknown = [n for n in joint_names if n not in movable]
        if unknown:
            raise ValueError(f"joints {unknown} are not on the chain to {target_frame_name!r}")
        self.joint_names = list(joint_names)
        self.lower = np.array([all_joints[n].lower for n in self.joint_names])
        self.upper = np.array([all_joints[n].upper for n in self.joint_names])

    # ------------------------------------------------------------------ FK
    def _frames(self, q_rad: dict[str, float]):
        """Pose of the target frame, plus each driven joint's world axis and origin."""
        T = np.eye(4)
        axes = {}
        for j in self.chain:
            T = T @ j.origin
            if j.kind == "fixed":
                continue
            v = q_rad.get(j.name, 0.0)
            M = np.eye(4)
            if j.kind == "prismatic":
                M[:3, 3] = j.axis * v
            else:
                M[:3, :3] = _axis_angle(j.axis, v)
            axes[j.name] = (T[:3, :3] @ (j.axis / np.linalg.norm(j.axis)), T[:3, 3].copy(), j.kind)
            T = T @ M
        return T, axes

    def forward_kinematics(self, joint_pos_deg: np.ndarray) -> np.ndarray:
        """4x4 pose of the target frame in the base frame, metres. Input in degrees."""
        q = np.deg2rad(np.asarray(joint_pos_deg, dtype=float)[: len(self.joint_names)])
        T, _ = self._frames(dict(zip(self.joint_names, q)))
        return T

    def jacobian(self, joint_pos_deg: np.ndarray) -> np.ndarray:
        """6 x n geometric Jacobian [linear; angular] in the base frame, per radian."""
        q = np.deg2rad(np.asarray(joint_pos_deg, dtype=float)[: len(self.joint_names)])
        T, axes = self._frames(dict(zip(self.joint_names, q)))
        p = T[:3, 3]
        J = np.zeros((6, len(self.joint_names)))
        for i, n in enumerate(self.joint_names):
            z, o, kind = axes[n]
            if kind == "prismatic":
                J[:3, i] = z
            else:
                J[:3, i] = np.cross(z, p - o)
                J[3:, i] = z
        return J

    # ------------------------------------------------------------------ IK
    def inverse_kinematics(
        self,
        current_joint_pos: np.ndarray,
        desired_ee_pose: np.ndarray,
        position_weight: float = 1.0,
        orientation_weight: float = 0.01,
        max_iters: int = 100,
        tol_m: float = 1e-4,
        damping: float = 1e-3,
        max_step_deg: float = 10.0,
    ) -> np.ndarray:
        """Joint angles in degrees that bring the target frame to ``desired_ee_pose``.

        Damped least squares from ``current_joint_pos``, with the pose error
        weighted like placo's soft frame task: ``orientation_weight=0`` asks for
        position only. Five joints cannot reach an arbitrary 6D pose, so with a
        nonzero orientation weight the result is the best compromise.

        Unlike placo, which takes one solver step per call (LeRobot calls it
        every control tick), this iterates to convergence. Results stay inside
        the URDF joint limits. Extra entries past the arm joints (the gripper)
        are passed through unchanged, as LeRobot does.
        """
        current = np.asarray(current_joint_pos, dtype=float)
        n = len(self.joint_names)
        q = np.deg2rad(current[:n]).copy()
        target = np.asarray(desired_ee_pose, dtype=float)
        W = np.diag([position_weight] * 3 + [orientation_weight] * 3)
        max_step = np.deg2rad(max_step_deg)

        for _ in range(max_iters):
            T, _ = self._frames(dict(zip(self.joint_names, q)))
            e_pos = target[:3, 3] - T[:3, 3]
            e_rot = T[:3, :3] @ _rotation_log(T[:3, :3].T @ target[:3, :3])
            e = np.concatenate([e_pos, e_rot])
            if np.linalg.norm(e_pos) < tol_m and (orientation_weight == 0 or np.linalg.norm(e_rot) < 1e-3):
                break
            J = self.jacobian(np.rad2deg(q))
            A = J.T @ W @ J + damping * np.eye(n)
            dq = np.linalg.solve(A, J.T @ W @ e)
            dq = np.clip(dq, -max_step, max_step)
            q = np.clip(q + dq, self.lower, self.upper)

        out = current.copy()
        out[:n] = np.rad2deg(q)
        return out


def use_in_lerobot() -> None:
    """Make LeRobot's end-effector code use this class instead of the placo one."""
    import lerobot.model as m
    import lerobot.model.kinematics as k

    k.RobotKinematics = RobotKinematics
    m.RobotKinematics = RobotKinematics
    try:
        import lerobot.robots.so_follower.robot_kinematic_processor as p

        p.RobotKinematics = RobotKinematics
    except ImportError:
        pass


if __name__ == "__main__":
    np.set_printoptions(precision=4, suppress=True)
    kin = RobotKinematics()
    print("chain:", " -> ".join([kin.base_frame] + [j.child for j in kin.chain]))
    print("joints:", kin.joint_names)
    for name, q in [
        ("zero (middle of every range)", [0, 0, 0, 0, 0]),
        ("rest pose from the recordings", [26.4, -105.7, 98.9, 73.8, -123.5]),
    ]:
        p = kin.forward_kinematics(np.array(q))[:3, 3]
        print(f"{name:32s} tip at x={p[0]*100:6.1f} y={p[1]*100:6.1f} z={p[2]*100:6.1f} cm")

    rng = np.random.default_rng(0)
    worst = 0.0
    for _ in range(200):
        q_true = rng.uniform(np.rad2deg(kin.lower) * 0.8, np.rad2deg(kin.upper) * 0.8)
        T = kin.forward_kinematics(q_true)
        start = q_true + rng.normal(0, 15, size=5)
        q = kin.inverse_kinematics(start, T, orientation_weight=0.0)
        worst = max(worst, np.linalg.norm(kin.forward_kinematics(q)[:3, 3] - T[:3, 3]))
    print(f"IK round trip, 200 random poses, start 15 deg off: worst position error {worst*1000:.2f} mm")
