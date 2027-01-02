# On the Pi: fit XLeRobot's two-wheel program to this cart. Wiring, sizes and limits only; how it is steered stays theirs.
import re
import shutil

X = "/home/padiac/so101/xle/"
D = X + "pkg/lerobot_robot_xlerobot_2wheels/"
for f in ("xlerobot_2wheels.py", "config_xlerobot_2wheels.py"):
    shutil.copy(X + "src/software/src/robots/xlerobot_2wheels/" + f, D + f)
shutil.copy(X + "src/software/examples/7_xlerobot_2wheels_teleop_joycon.py", X + "pkg/teleop.py")


def sub(p, pairs):
    t = open(p).read()
    for a, b, n in pairs:
        assert t.count(a) == n, (t.count(a), a)
        t = t.replace(a, b)
    open(p, "w").write(t)


M = "MotorNormMode.RANGE_M100_100"
sub(D + "xlerobot_2wheels.py", [
    # here the wheels hang on the left arm's board, the head on the right arm's, both as 7 and 8
    ('"head_motor_1": Motor(7, "sts3215", norm_mode_body)', '"@1": Motor(7, "sts3215", %s)' % M, 1),
    ('"head_motor_2": Motor(8, "sts3215", norm_mode_body)', '"@2": Motor(8, "sts3215", %s)' % M, 1),
    ('"base_left_wheel": Motor(9, "sts3215", %s)' % M, '"head_motor_1": Motor(7, "sts3215", norm_mode_body)', 1),
    ('"base_right_wheel": Motor(10, "sts3215", %s)' % M, '"head_motor_2": Motor(8, "sts3215", norm_mode_body)', 1),
    ('"@1": Motor', '"base_left_wheel": Motor', 1), ('"@2": Motor', '"base_right_wheel": Motor', 1),
    ('for motor in self.bus1.motors if motor.startswith("head")', 'for motor in self.bus2.motors if motor.startswith("head")', 1),
    ('for motor in self.bus2.motors if motor.startswith("base")', 'for motor in self.bus1.motors if motor.startswith("base")', 1),
    ('self.bus1.sync_read("Present_Position", self.head_motors', 'self.bus2.sync_read("Present_Position", self.head_motors', 2),
    ('self.bus2.sync_read("Present_Velocity", self.base_motors', 'self.bus1.sync_read("Present_Velocity", self.base_motors', 1),
    ('self.bus1.sync_write("Goal_Position", head_pos_raw)', 'self.bus2.sync_write("Goal_Position", head_pos_raw)', 1),
    ('self.bus2.sync_write("Goal_Velocity"', 'self.bus1.sync_write("Goal_Velocity"', 2),
    ('self.bus2.write("Operating_Mode", name, OperatingMode.VELOCITY.value)', 'self.bus1.write("Operating_Mode", name, OperatingMode.VELOCITY.value)', 1),
])
sub(D + "xlerobot_2wheels.py", [      # one speed limit for every joint
    ("from .config_xlerobot_2wheels import XLerobot2WheelsConfig\n", "from .config_xlerobot_2wheels import XLerobot2WheelsConfig\nfrom gentle import Arms\n", 1),
    ("        self.cameras = make_cameras_from_configs(config.cameras)\n", "        self.cameras = make_cameras_from_configs(config.cameras)\n        self.arms = Arms(self)\n", 1),
    ('        left_arm_pos = {k: v for k, v in action.items()', '        action = self.arms(action)\n        left_arm_pos = {k: v for k, v in action.items()', 1),
])
t = open(D + "xlerobot_2wheels.py").read()
a = t.index("for name in self.head_motors:"); b = t.index("for name in self.right_arm_motors:", a)
t = t[:a] + t[a:b].replace("self.bus1.write", "self.bus2.write") + t[b:]
open(D + "xlerobot_2wheels.py", "w").write(t)

sub(D + "xlerobot_2wheels.py", [("max_raw: int = 3000,", "max_raw: int = 2250,", 1)])
sub(D + "config_xlerobot_2wheels.py", [
    ("wheel_radius: float = 0.05 ", "wheel_radius: float = 0.0633 ", 2),
    ("wheelbase: float = 0.25 ", "wheelbase: float = 0.521 ", 2),
    ("max_relative_target: float | dict[str, float] | None = None", "max_relative_target: float | dict[str, float] | None = 10.0", 1),      # their own brake
    ("disable_torque_on_disconnect: bool = True", "disable_torque_on_disconnect: bool = False", 1),      # or both arms drop when it ends; motors.py folds them
])
sub(X + "pkg/teleop.py", [
    ('    init_rerun(session_name="xlerobot_2wheels_teleop_joycon")\n', "", 1),      # no screen here
    ("            log_rerun_data(obs, action)\n", "", 1),
    # + and - lift and fold their own arm
    ("                self.reset_button = 1\n                self.reset_joycon()\n", "                self.position = self.offset_position_m.copy(); press('right' if self.joycon.is_right() else 'left')\n", 1),
    # driving by where the keys lie: X on top ahead, B back, Y left, A right (the owner)
    ("if joycon_right.joycon.get_button_x() == 1:\n                pressed_keys.add(robot.teleop_keys['rotate_left'])", "if joycon_right.joycon.get_button_x() == 1:\n                pressed_keys.add(robot.teleop_keys['forward'])", 1),
    ("if joycon_right.joycon.get_button_b() == 1:\n                pressed_keys.add(robot.teleop_keys['rotate_right'])", "if joycon_right.joycon.get_button_b() == 1:\n                pressed_keys.add(robot.teleop_keys['backward'])", 1),
    ("if joycon_right.joycon.get_button_y() == 1:\n                pressed_keys.add(robot.teleop_keys['forward'])", "if joycon_right.joycon.get_button_y() == 1:\n                pressed_keys.add(robot.teleop_keys['rotate_left'])", 1),
    ("if joycon_right.joycon.get_button_a() == 1:\n                pressed_keys.add(robot.teleop_keys['backward'])", "if joycon_right.joycon.get_button_a() == 1:\n                pressed_keys.add(robot.teleop_keys['rotate_right'])", 1),
    ("button_x = joycon.joycon.get_button_x()", "button_x = joycon.joycon.get_button_y()", 1),
    ("button_b = joycon.joycon.get_button_b()", "button_b = joycon.joycon.get_button_a()", 1),
    ("button_y = joycon.joycon.get_button_y()", "button_y = joycon.joycon.get_button_x()", 1),
    ("button_a = joycon.joycon.get_button_a()", "button_a = joycon.joycon.get_button_b()", 1),
    # a line or more in every round would fill the card
    ('print(f"pose_right', '0 and print(f"pose_right', 1), ('print(f"pose_left', '0 and print(f"pose_left', 1), ('print(f"[{self.prefix}] pitch', '0 and print(f"[{self.prefix}] pitch', 1), ('print(f"[BASE]', '0 and print(f"[BASE]', 3),
    # half of everything: the owner found it too sensitive (2027-01-01)
    ("dof_speed=[2, 2, 2, 1, 1, 1]", "dof_speed=[.5, .5, .5, 1, 1, 1]", 2),      # the hand, sticks and up/down: 5 to 6 cm/s, a quarter of theirs; half was still too much
    ("self.gripper_speed = 0.4 ", "self.gripper_speed = 0.2 ", 1),
    ("BASE_ACCELERATION_RATE = 10.0 ", "BASE_ACCELERATION_RATE = 6.0 ", 1),      # half a second to full speed
    ("BASE_MAX_SPEED = 5.0 ", "BASE_MAX_SPEED = 2.25 ", 1),      # with max_raw: 22 cm/s, 48 degrees/s, three quarters of what the motors can (the owner, 2027-01-02: full was too fast); head at full speed, arms at half
    ("roll = roll_ * 45", "roll = roll_ * 45 * 180 / 93 / 2\n        pitch, roll = self.steady(pitch, roll)", 1),      # 100 is 93 degrees here, 180 with them; half
    ("pitch = -pitch_ * 60 + 10", "pitch = -pitch_ * 60 / 2 + 45", 1),      # half too; the Joy-Con held level is 45 degrees down, so that it still reaches from level to straight down (with + 10 it ended at 55)
    ("        self.kinematics = kinematics\n", "        self.kinematics = kinematics\n        self.steady = Steady()\n", 1),
    ("from joyconrobotics import JoyconRobotics\n", "from joyconrobotics import JoyconRobotics\nfrom gentle import Steady, note, press\n", 1),
    ("            obs = robot.get_observation()\n    finally:", "            obs = robot.get_observation(); note(obs, robot.arms)\n    finally:", 1),
])
# When Bluetooth drops out, their program goes on with the last keys: the cart would drive on. After 0.3 s of silence all keys count as let go
# and the sticks as centred; only + and - keep their state, or they would count as pressed twice.
J = X + "pkg/joyconrobotics/joycon.py"
shutil.copy(X + "src/software/joyconrobotics/joycon.py", J)
sub(J, [
    ("            self._input_report = report\n", "            self._input_report = report; self._heard = time.time()\n", 1),
    ("        self._update_input_report_thread.start()\n", "        self._update_input_report_thread.start()\n        self._heard = time.time(); threading.Thread(target=self._let_go, daemon=True).start()\n", 1),
    ("    def _update_input_report(self):", """    def _let_go(self):
        quiet = False
        while self.enable:
            time.sleep(.05); gone = time.time() - self._heard
            if gone > .3:
                r = bytearray(self._input_report); r[3] = r[5] = 0; r[4] &= 3
                for i, (h, v) in ((6, (2000, 2300)), (9, (2100, 1900))):      # the middles teleop.py counts from
                    r[i], r[i + 1], r[i + 2] = h & 255, h >> 8 | (v & 15) << 4, v >> 4
                if time.time() - self._heard > .3:
                    self._input_report = bytes(r)
                if not quiet:
                    print("[JOYCON]", time.strftime("%H:%M:%S"), "right" if self.is_right() else "left", "is silent: keys let go", flush=True)
            quiet = gone > .3

    def _update_input_report(self):""", 1),
])
print("patched")
