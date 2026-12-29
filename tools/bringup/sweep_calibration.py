r"""Check a follower arm's zeros with one sweep by hand, after a motor or horn was off, and put a moved one right.

    python tools/bringup/sweep_calibration.py record PORT sweep.json    limp arm: move every joint to both stops; stop with Ctrl-C / kill
    python tools/bringup/sweep_calibration.py show   sweep.json OLD.json     compare each joint's travel with the old calibration
    python tools/bringup/sweep_calibration.py rezero PORT OLD.json JOINT DEG    motor and file, for a joint whose zero moved

Only the joints that really moved are changed, so old recordings and policies stay valid. The files keep 60 counts (5.3 deg)
clear of each stop (shrink_range.py), so a full sweep shows about 10 deg more travel. The wrist roll has printed
stops too, about 336 deg apart, zero in the middle, though its range in the file is the full turn.
"""
import json
import sys
import time

J = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]
DEG = 360 / 4096


def bus(port):
    from lerobot.motors import Motor, MotorNormMode
    from lerobot.motors.feetech import FeetechMotorsBus
    b = FeetechMotorsBus(port=port, motors={n: Motor(i + 1, "sts3215", MotorNormMode.DEGREES) for i, n in enumerate(J)})
    b.connect()
    return b


def record(port, out):
    b = bus(port)
    on = [n for n in J if b.read("Torque_Enable", n, normalize=False, num_retry=3)]
    if on:
        raise SystemExit(f"these joints hold torque, stop what drives the arm first: {on}")
    off = {n: b.read("Homing_Offset", n, normalize=False, num_retry=3) for n in J}
    last = b.sync_read("Present_Position", normalize=False, num_retry=5)
    now = dict(last); lo = dict(last); hi = dict(last); t = 0
    while True:
        try:
            p = b.sync_read("Present_Position", normalize=False, num_retry=3)
        except Exception as e:                          # the port drops when something else on the hub is unplugged
            print(time.strftime("%H:%M:%S"), "lost the port, opening it again:", str(e)[:160], flush=True)
            time.sleep(1)
            try:
                b.port_handler.closePort(); b = bus(port)
            except Exception as e:
                print(" ", str(e)[:100], flush=True)
            continue
        for n in J:                                     # unwrapped: a stop may lie past the 0/4095 seam
            now[n] += (p[n] - last[n] + 2048) % 4096 - 2048
            lo[n] = min(lo[n], now[n]); hi[n] = max(hi[n], now[n])
        last = p
        if time.time() - t > .5:
            t = time.time()
            json.dump({"offset": off, "min": lo, "max": hi, "now": now, "time": t}, open(out, "w"))
        time.sleep(.01)


def show(sweep, old):
    s, old = json.load(open(sweep)), json.load(open(old))
    print("%.0f s ago" % (time.time() - s["time"]))
    for n in J:
        o = old[n]; w = s["max"][n] - s["min"][n]; was = o["range_max"] - o["range_min"]
        shift = (s["offset"][n] + (s["min"][n] + s["max"][n]) / 2) - (o["homing_offset"] + (o["range_min"] + o["range_max"]) / 2)
        print("%-14s travel %6.1f deg (was %6.1f)   zero moved %+6.1f deg" % (n, w * DEG, was * DEG, ((shift + 2048) % 4096 - 2048) * DEG))


def rezero(port, old, joint, deg):
    """The horn went back on turned by `deg` (from show): move this joint's zero so that every angle means what it meant before."""
    cal = json.load(open(old))
    b = bus(port)
    b.disable_torque(num_retry=5)
    was = b.read("Present_Position", joint, normalize=False, num_retry=5)
    assert b.read("Homing_Offset", joint, normalize=False, num_retry=5) == cal[joint]["homing_offset"], "motor and file do not agree"
    h = cal[joint]["homing_offset"] + round(float(deg) / DEG)          # Present = Actual - Homing_Offset
    assert abs(h) <= 2047, h
    b.write("Homing_Offset", joint, h, normalize=False, num_retry=5)
    time.sleep(.3)
    assert b.read("Homing_Offset", joint, normalize=False, num_retry=5) == h
    cal[joint]["homing_offset"] = h
    json.dump(cal, open(old, "w"), indent=4)
    print(joint, "zero", h, "position", was, "->", b.read("Present_Position", joint, normalize=False, num_retry=5))


if __name__ == "__main__":
    {"record": record, "show": show, "rezero": rezero}[sys.argv[1]](*sys.argv[2:])
