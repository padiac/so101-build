"""The leader arm on this PC moves one arm of the cart. The leader is only read, its motors stay off.

    .venv-win\\Scripts\\python.exe tools\\leader\\follow.py --arm right        until Ctrl+C or the file figures/llm/LEADER_STOP

Needs the tunnel to the cart's arm server (127.0.0.1:8765). The leader has a 5 V supply, never 12 V.
Limits are in the server (Arm.follow): gentle start, speed, table, wrist cable. Put the leader down folded to end:
the arm folds too, and lets go of its motors a minute later.
"""
import argparse, json, socket, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERIAL = "5B61033038"
# Sensor ranges: joints 1 to 5 as stored in the motors, confirmed by moving each to both ends (2027-01-01);
# the trigger measured the same day, after the handle was refitted: [fingers shut, fingers open]
RANGE = [(785, 3273), (807, 3210), (960, 3166), (817, 3173), (0, 4095)]
TRIGGER = (1110, 2337)
OPEN = 45.            # what the cart's gripper is told when the trigger is fully open
STOP = ROOT / "figures" / "llm" / "LEADER_STOP"
UP = Path("/dev/shm/leader_up" if Path("/dev/shm").exists() else ROOT / "figures" / "llm" / "leader_up")      # there while the arm follows: tools/joycon/record.py records then


def degrees(raw, trigger=TRIGGER):
    q = [(v - (a + b) / 2) * 360 / 4095 for v, (a, b) in zip(raw, RANGE)]
    return [round(v, 2) for v in q] + [round(OPEN * min(1, max(0, (raw[5] - trigger[0]) / (trigger[1] - trigger[0]))), 2)]


class Leader:
    def __init__(self):
        from scservo_sdk import PacketHandler, PortHandler
        from serial.tools import list_ports
        port = next((p.device for p in list_ports.comports() if p.serial_number == SERIAL), None)
        if not port:
            raise SystemExit("the leader arm is not on USB")
        self.port = PortHandler(port); self.port.openPort(); self.port.setBaudRate(1000000); self.bus = PacketHandler(0)

    def read(self):
        """Six sensor values, or None when one did not answer."""
        raw = []
        for i in range(1, 7):
            v, bad, _ = self.bus.read2ByteTxRx(self.port, i, 56)
            if bad:
                return None
            raw.append(v)
        return raw


class Line:
    """Poses go out without waiting for the answers, so the delay is one way only."""
    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), 5); self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); self.s.settimeout(3)
        self.sent, self.back, self.last, self.delay, self.dead = [], 0, {}, [], False
        threading.Thread(target=self.listen, daemon=True).start()

    def send(self, body):
        b = json.dumps(body).encode(); self.sent.append(time.time())
        self.s.sendall(b"POST /follow HTTP/1.1\r\nHost: cart\r\nContent-Length: %d\r\n\r\n" % len(b) + b)

    def listen(self):
        try:
            f = self.s.makefile("rb")
            while True:
                n = 0
                while (h := f.readline()) not in (b"\r\n", b""):
                    if h.lower().startswith(b"content-length"):
                        n = int(h.split(b":")[1])
                if not n:
                    break
                self.last = json.loads(f.read(n)); self.delay.append(time.time() - self.sent[self.back]); self.back += 1
        except OSError:
            pass
        self.dead = True


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--arm", default="right"); ap.add_argument("--speed", type=float, default=90); ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(); leader = Leader(); line = None; said, t_said = "", 0.
    STOP.unlink(missing_ok=True); print("the", a.arm, "arm follows the leader", flush=True)
    up, down = False, None                                              # starts when the leader is lifted off its folded place: the cart's hand turns its wrist by 90 degrees on the way and must not do that on the table
    while not STOP.exists():
        t = time.time(); raw = leader.read()
        if raw and not up:
            up = degrees(raw)[1] > -85 or degrees(raw)[2] < 70
            if up:
                UP.touch(); print(time.strftime("%H:%M:%S"), "lifted, starts", flush=True)
            else:
                time.sleep(.05); continue
        if raw:                                             # put back folded for 5 s: no more poses, so the arm folds and switches off a minute later
            down = (down or t) if degrees(raw)[1] < -95 and degrees(raw)[2] > 80 else None
            if down and t - down > 5:
                up, down = False, None; UP.unlink(missing_ok=True); print(time.strftime("%H:%M:%S"), "put down, waits to be lifted", flush=True); continue
        try:
            if raw:
                if line is None or line.dead:
                    line = Line(a.port)
                if len(line.sent) - line.back < 15:         # Wi-Fi is stuck: do not queue up old poses
                    line.send({"arm": a.arm, "q": degrees(raw), "speed": a.speed})
        except OSError as e:
            line = None; print("no connection:", e, flush=True); time.sleep(1)
        r = line.last.get("result", "") if line else ""
        if r and (r != said or t - t_said > 10):
            d = sorted(line.delay[-300:]); print(time.strftime("%H:%M:%S"), r, "| there and back ms, usual", round(d[len(d) // 2] * 1000), "worst", round(d[-1] * 1000), "| leader", [round(v) for v in degrees(raw)] if raw else None, "| arm", [round(v) for v in line.last["joints"].values()], flush=True); said, t_said = r, t
        time.sleep(max(0, 1 / 60 - (time.time() - t)))
    STOP.unlink(missing_ok=True); UP.unlink(missing_ok=True); print("stopped", flush=True)


if __name__ == "__main__":
    main()
