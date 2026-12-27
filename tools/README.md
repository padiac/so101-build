# tools

| folder | what |
|---|---|
| `llm/` | the current system: skills (`tool.py`, `cart_skills.py`), the arm server (`arm_server.py`, `cart_motion.py`), vision, the ledger, reviews |
| `bringup/` | hardware, mostly one-time: motor IDs, torque and range diagnostics, USB watching, lens focusing. `setup_motors.py` must run **before** mechanical assembly: IDs live in servo EEPROM and the motors are unreachable once built in |
| `kinematics/` | joint angles to gripper position, and back (below) |
| `handoff.py` | taking over and handing over between agents, see `docs/handoff-protocol.md` |

Tools for recording, training and judging policies are in `imitation/tools/`.

## kinematics/ -- joint angles to gripper position, and back

Uses the official SO-101 URDF in `urdf/so101/`, pinned to SO-ARM100 commit
`5f6d2b8`. LeRobot's `RobotKinematics` needs placo, and placo has no Windows
wheels, so `so101_kinematics.py` reimplements the same class in numpy.
`use_in_lerobot()` swaps it into LeRobot's end-effector processors.

| script | answers |
|---|---|
| `so101_kinematics.py` | FK, Jacobian, damped least squares IK. Run it directly for a self test |
| `compare_with_placo.py` | Same answers as placo? Run it under WSL; the setup is in its header. Last run: FK identical to 1e-15, IK under 1 mm |
| `check_fk_on_data.py` | Does the URDF match this arm? Fingertip height at every recorded grasp. Last run: grasps sit at z about 0.5 cm with 0.8 cm spread, and the floor tilts about 0.4 cm per 10 cm of reach, roughly a 2 degree pitch offset |
