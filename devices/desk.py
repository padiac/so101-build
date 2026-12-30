"""One SO-101 follower on its own control board: LeRobot's SO101Follower, opened carefully."""
from . import ArmPort, RobotParts, find_port

JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]


def wrong_arm(bus, calibration, names=JOINTS):
    """Joints whose stored zero is not the calibration's: another arm is plugged in."""
    return [n for n in names if int(bus.read("Homing_Offset", n, normalize=False, num_retry=3)) != calibration[n].homing_offset]


def open_desk(name, c, fake=False, port=None):
    import lerobot_patch
    lerobot_patch.apply(verbose=False, recording=False)
    from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig
    (arm, a), = c["arms"].items()
    port = "FAKE" if fake else port or find_port(c["boards"][arm])
    dev = SO101Follower(SO101FollowerConfig(port=port, id=a["calibration"], max_relative_target=None))
    if fake:
        from .fake import fake_bus
        dev.bus = fake_bus(dev.bus.motors, dev.calibration)
    dev.bus.connect()                                     # two follower arms share this board since 2026-12-24
    wrong = wrong_arm(dev.bus, dev.calibration)
    dev.bus.disconnect(disable_torque=False)
    if wrong:
        raise SystemExit(f"another arm is on {port}: {wrong} do not match {a['calibration']}'s calibration. Nothing was moved.")
    dev.connect(calibrate=False)
    return RobotParts(name, {arm: ArmPort(dev, shut=a["gripper_shut"], robot=name)}, arm, c["cameras"], close=dev.disconnect)
