"""On the Pi, from switching on (crontab: @reboot): our arm server runs; once both Joy-Cons are connected their program takes over; when they are gone, our server again.

    press any key on each Joy-Con             they come back by themselves
    they were on the Switch meanwhile         hold the small round key between SL and SR until the lights run: paired anew here
    the leader arm plugged in (USB and 5 V)   the right arm follows it once it is lifted (tools/leader/follow.py); the Joy-Cons go first
    ssh pi touch /tmp/xle_stop                ends the Joy-Con program; it starts again when a Joy-Con connects anew
    ssh pi touch /tmp/auto_off                this program only watches (while somebody works on the cart); rm it to go on

Log: ~/so101/auto.log
"""
import os
import re
import subprocess as sp
import time
from pathlib import Path

WANT = {"80:D2:E5:DE:C1:B2": "right", "80:D2:E5:DF:2A:AF": "left"}
HOME = Path.home() / "so101"; GO = Path(__file__).with_name("go.sh"); REPO = Path(__file__).resolve().parents[2]
LEADER, LEADER_STOP = Path("/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B61033038-if00"), REPO / "figures" / "llm" / "LEADER_STOP"
STOP, OFF = Path("/tmp/xle_stop"), Path("/tmp/auto_off")


def say(*a):
    print(time.strftime("%m-%d %H:%M:%S"), *a, flush=True)


def run(*a, t=20):
    try:
        return sp.run(a, capture_output=True, text=True, timeout=t).stdout
    except Exception as e:
        return f"{type(e).__name__}"


def alive(name):
    return any(name in " ".join(w) for w in ((p / "cmdline").read_bytes().decode(errors="ignore").split("\0") for p in Path("/proc").glob("[0-9]*") if (p / "cmdline").exists()) if w and "python" in w[0])


def nodes():
    """The two Joy-Cons' device files; they are new ones after every connecting."""
    r = {}
    for h in Path("/sys/class/hidraw").glob("hidraw*"):
        try:
            m = re.search(r"HID_UNIQ=(\S+)", (h / "device/uevent").read_text())
            if m and m[1].upper() in WANT:
                r[m[1].upper()] = (h.name, os.stat(h).st_ino)
        except OSError:
            pass
    return r


def follow(on):
    """Starts or ends the leader arm's program."""
    if on:
        LEADER_STOP.unlink(missing_ok=True)
        sp.Popen([str(HOME / "venv/bin/python"), "-u", "tools/leader/follow.py", "--arm", "right"], cwd=REPO, stdout=open(HOME / "follow.log", "w"), stderr=sp.STDOUT, stdin=sp.DEVNULL, start_new_session=True)
        sp.Popen([str(HOME / "venv/bin/python"), "-u", "tools/joycon/record.py", "leader"], cwd=REPO, stdout=open(HOME / "record.log", "a"), stderr=sp.STDOUT, stdin=sp.DEVNULL, start_new_session=True); say("leader arm: the right arm follows it")
    elif alive("leader/follow.py"):
        LEADER_STOP.touch()
        for _ in range(20):
            time.sleep(.2)
            if not alive("leader/follow.py"):
                break
        run("pkill", "-f", "record.py leader"); say("leader arm: ended")


class Blue:
    """Looks for Joy-Cons whose lights run and pairs them."""
    def __init__(self):
        self.p, self.tried = None, {}

    def say(self, s):
        try:
            if self.p is None or self.p.poll() is not None:
                self.p = sp.Popen(["bluetoothctl"], stdin=sp.PIPE, stdout=sp.DEVNULL, stderr=sp.DEVNULL, text=True, bufsize=1); time.sleep(1)
                for x in ("power on", "agent NoInputNoOutput", "default-agent", "scan on"):
                    self.p.stdin.write(x + "\n"); self.p.stdin.flush()
            if s:
                self.p.stdin.write(s + "\n"); self.p.stdin.flush()
        except OSError:
            self.p = None

    def look(self, missing):
        self.say("")
        for m in missing:
            i = run("bluetoothctl", "info", m)
            if "Connected: yes" in i or "RSSI" not in i or time.time() - self.tried.get(m, 0) < 10:
                continue
            self.tried[m] = time.time()
            if "Paired: yes" in i:                         # it asks to be paired though we know it: the Switch had it, the old keys are worth nothing
                say(WANT[m], "wants to be paired anew"); run("bluetoothctl", "remove", m); self.tried[m] = time.time() - 8
            else:
                say(WANT[m], "found, pairing"); self.say("pair " + m); time.sleep(5); self.say("trust " + m); self.say("connect " + m)

    def rest(self):
        if self.p is not None:
            self.say("scan off"); time.sleep(.5); self.say("quit"); self.p = None


def main():
    say("started"); blue, began, seen, since, server_gone, lost = Blue(), None, {}, time.time(), time.time() - 20, None; tried = 0.
    while True:
        time.sleep(1.5)
        if OFF.exists():
            blue.rest(); server_gone = time.time(); continue
        now = nodes(); steering = alive("launch.py")
        if now != seen:
            say("connected:", ", ".join(WANT[m] for m in now) or "none"); seen, since = now, time.time()
        if len(now) < 2:
            lost = lost or time.time(); blue.look([m for m in WANT if m not in now])
        else:
            lost = None; blue.rest()
        if steering:
            server_gone = time.time()
            began = began or (now if len(now) == 2 else None)
            if (lost and time.time() - lost > 20) or (len(now) == 2 and began and now != began and time.time() - since > 3):
                say("Joy-Cons gone: arms fold, our server" if lost else "a Joy-Con came back: start again"); STOP.touch()
                for _ in range(60):
                    time.sleep(1)
                    if not alive("launch.py"):
                        break
        elif len(now) == 2 and now != began and time.time() - since > 4:
            follow(False); began = now; r = sp.run(["sh", str(GO)], capture_output=True, text=True); say("Joy-Con program:", r.stdout.strip().splitlines()[-1:] or r.stderr[-300:]); server_gone = time.time()
        elif alive("arm_server.py"):
            server_gone = time.time(); plugged = LEADER.exists()
            if plugged and not alive("leader/follow.py") and time.time() - tried > 15 and "ready" in (HOME / "arm.log").read_text(errors="ignore"):
                tried = time.time(); follow(True)
            elif not plugged:
                follow(False)
        elif time.time() - server_gone > 20:
            say("arm server:", run("sh", str(HOME / "start_cart.sh")).strip()); server_gone = time.time() + 20


if __name__ == "__main__":
    main()
