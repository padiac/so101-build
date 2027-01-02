"""On the Pi: pair the two Joy-Cons again, after they were on the Switch. Hold the small round key between SL and SR until the lights run. One that is connected is left alone.

    ssh pi python3 -u so101/repo/tools/joycon/pair.py
"""
import os
import subprocess
import time

WANT = {"80:D2:E5:DE:C1:B2": "right", "80:D2:E5:DF:2A:AF": "left"}


def run(*a):
    return subprocess.run(["bluetoothctl", *a], capture_output=True, text=True, timeout=20).stdout


def on(m):
    i = run("info", m); return "Connected: yes" in i and "Paired: yes" in i


for m in WANT:
    if not on(m):
        run("remove", m)                                   # the old keys are no good once the Switch has paired them anew
p = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, bufsize=1)


def say(s):
    p.stdin.write(s + "\n"); p.stdin.flush()


for s in ("agent NoInputNoOutput", "default-agent", "scan on"):
    say(s)
t, tried, done = time.time(), {}, set()
while time.time() - t < 240 and len(done) < 2:
    time.sleep(1)
    for m, n in WANT.items():
        if m in done:
            continue
        if on(m):
            say("trust " + m); done.add(m); print(round(time.time() - t), n, "connected", flush=True)
        elif "RSSI" in (i := run("info", m)) and time.time() - tried.get(m, 0) > 12:
            tried[m] = time.time(); print(round(time.time() - t), n, "seen", flush=True)
            say("trust " + m); say(("connect " if "Paired: yes" in i else "pair ") + m); time.sleep(5); say("connect " + m)
say("scan off"); time.sleep(1); say("quit")
print("both" if len(done) == 2 else "missing: " + ", ".join(n for m, n in WANT.items() if m not in done))
