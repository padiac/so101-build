# On the Pi, only while nothing else uses the boards.
#   save: what is stored in the motors now, and a calibration file for XLeRobot's program made from it; the head turns straight ahead
#   fold: wheels stop, both arms go up and then fold as they were, torque off, everything stored put back
import json
import sys
import time

sys.path.insert(0, "/home/padiac/so101/xle/pkg")
from lerobot.motors import MotorCalibration
from lerobot_robot_xlerobot_2wheels import XLerobot2Wheels, XLerobot2WheelsConfig

SAVED = "/home/padiac/so101/xle/motors.json"
REGS = ["Homing_Offset", "Min_Position_Limit", "Max_Position_Limit", "P_Coefficient", "I_Coefficient", "D_Coefficient", "Operating_Mode", "Maximum_Acceleration", "Acceleration", "Return_Delay_Time"]
CAL = {"left": "/home/padiac/so101/repo/hardware/calibration/my_follower.json", "right": "/home/padiac/.cache/huggingface/lerobot/calibration/robots/so_follower/my_follower_2.json"}
r = XLerobot2Wheels(XLerobot2WheelsConfig(id="my_xlerobot_2wheels_lab"))
buses = [r.bus1, r.bus2]
for b in buses:
    b.connect()
rd = lambda b, reg, m: int(b.read(reg, m, normalize=False, num_retry=5))
wr = lambda b, reg, m, v: b.write(reg, m, int(v), normalize=False, num_retry=5)

if sys.argv[1] == "save":
    s = {m: {reg: rd(b, reg, m) for reg in REGS} | {"at": rd(b, "Present_Position", m), "torque": rd(b, "Torque_Enable", m), "T": rd(b, "Present_Temperature", m), "V": rd(b, "Present_Voltage", m)} for b in buses for m in b.motors}
    cal = {}
    for b in buses:
        for m, mot in b.motors.items():
            x = s[m]; lo, hi, dm = x["Min_Position_Limit"], x["Max_Position_Limit"], 0
            if "arm" in m:
                side, j = m.split("_arm_"); c = json.load(open(CAL[side]))[j]; lo, hi = c["range_min"], c["range_max"]
                if j == "gripper":
                    lo = x["Min_Position_Limit"]
                if j == "wrist_roll":      # level hand in the middle, as far as the sensor goes on both sides (93 degrees)
                    mid = 2047.5 - 87 * 4096 / 360; lo, hi = 0, round(2 * mid)
            elif "head" in m:      # + is left and up with them, the other way with these motors
                lo, hi = {"head_motor_1": (1887 - 1024, 1887 + 1024), "head_motor_2": (2047 - 600, 2047 + 600)}[m]; dm = 1
            else:
                lo, hi = 0, 4095
            cal[m] = MotorCalibration(id=mot.id, drive_mode=dm, homing_offset=x["Homing_Offset"], range_min=lo, range_max=hi)
    json.dump(s, open(SAVED, "w"), indent=1)
    r.calibration = cal; r._save_calibration()
    print("coldest and warmest:", min(x["T"] for x in s.values()), max(x["T"] for x in s.values()), "volts:", min(x["V"] for x in s.values()) / 10)
    at, z = {m: s[m]["at"] for m in r.head_motors}, {"head_motor_1": 1887, "head_motor_2": 2047}
    for i in range(121):
        buses[1].sync_write("Goal_Position", {m: int(at[m] + (z[m] - at[m]) * i / 120) for m in at}, normalize=False)
        if not i:
            for m in at:
                wr(buses[1], "Torque_Enable", m, 1)
        time.sleep(.025)
else:
    s = json.load(open(SAVED))
    for m in r.base_motors:
        buses[0].write("Goal_Velocity", m, 0, normalize=False, num_retry=5)
    joints = [(b, m) for b in buses for m in b.motors if "arm" in m and "gripper" not in m]
    live = [(b, m) for b, m in joints if rd(b, "Torque_Enable", m)]
    print("holding:", len(live), "of", len(joints))
    up = {"shoulder_pan": None, "shoulder_lift": -25, "elbow_flex": 15, "wrist_flex": 60, "wrist_roll": -87}
    cal = {(side, j): c for side in CAL for j, c in json.load(open(CAL[side])).items()}
    at = {m: rd(b, "Present_Position", m) for b, m in live}

    def go(goal):
        global at
        secs = max([2.] + [abs(goal[m] - at[m]) * 360 / 4096 / 20 for m in at])      # the fastest joint 30 degrees/s at its fastest
        n = int(secs * 40)
        for i in range(1, n + 1):
            f = i / n; f = f * f * (3 - 2 * f)
            for b in buses:
                g = {m: int(at[m] + (goal[m] - at[m]) * f) for bb, m in live if bb is b}
                if g:
                    b.sync_write("Goal_Position", g, normalize=False)
            time.sleep(1 / 40)
        at = goal
    if live:
        goal = {}
        for _, m in live:
            side, j = m.split("_arm_"); c = cal[side, j]
            goal[m] = at[m] if up[j] is None else round((c["range_min"] + c["range_max"]) / 2 + up[j] * 4096 / 360)
        go(goal)
        go({m: s[m]["at"] for _, m in live}); time.sleep(.5)
    print("off from folded:", {m: rd(b, "Present_Position", m) - s[m]["at"] for b, m in joints})
    for b in buses:
        for m in b.motors:
            wr(b, "Torque_Enable", m, 0); wr(b, "Lock", m, 0)
            for reg in REGS:
                if rd(b, reg, m) != s[m][reg]:
                    print("back:", m, reg, rd(b, reg, m), "->", s[m][reg]); wr(b, reg, m, s[m][reg])
            wr(b, "Lock", m, 1)
    print("temperatures", [rd(b, "Present_Temperature", m) for b in buses for m in b.motors])
for b in buses:
    b.disconnect(False)
