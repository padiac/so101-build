r"""Rebuild LeRobot's calibration files from the values stored in the motors.

The files live in ~/.cache/huggingface/lerobot/calibration, which a disk
clean-up deletes along with the model cache (it happened before 2026-12-15).
The same numbers are in the servos' EEPROM, so nothing has to be recalibrated;
recalibrating would shift every joint zero and orphan all datasets and models.
Read-only on the bus. A copy is kept in hardware/calibration.

    .venv-win\Scripts\python.exe tools\bringup\restore_calibration.py [--force]
"""
import json, sys
from dataclasses import asdict
from pathlib import Path

from serial.tools import list_ports

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import lerobot_patch  # noqa: E402

lerobot_patch.apply(verbose=False)
from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig  # noqa: E402
from lerobot.teleoperators.so_leader import SO101Leader, SO101LeaderConfig  # noqa: E402

ports = {p.serial_number: p.device for p in list_ports.comports()}
JOBS = [("5B3E090575", SO101Follower, SO101FollowerConfig, "my_follower"),
        ("5B61033038", SO101Leader, SO101LeaderConfig, "my_leader")]
for serial, cls, cfg, name in JOBS:
    if serial not in ports:
        print(name, "not connected"); continue
    dev = cls(cfg(port=ports[serial], id=name))
    dev.bus.connect()
    cal = {k: asdict(v) for k, v in dev.bus.read_calibration().items()}
    dev.bus.disconnect(disable_torque=False)
    text = json.dumps(cal, indent=4)
    copy = ROOT / "hardware" / "calibration" / f"{name}.json"
    for path in (Path(dev.calibration_fpath), copy):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and "--force" not in sys.argv:
            print("same" if json.loads(path.read_text()) == cal else "DIFFERS, kept", path); continue
        path.write_text(text); print("wrote", path)
