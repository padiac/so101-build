"""Motors that exist only in memory, for tests and for trying the console without a robot.

LeRobot's own Feetech class still does all the work (names, numbers, degrees, signs, retries); only the
last step, the bytes on the wire, goes to these registers. So a wrong motor number, a wrong register or
a wrong sign fails here the way it would on the robot. Forces, slipping and gravity are not simulated.
"""
import time


class FakeMotor:
    def __init__(self, id_, model_number, pos=2047, offset=0):
        self.reg = {3: model_number, 31: offset, 33: 0, 40: 0, 42: int(pos), 46: 0, 63: 30, 18: 0, 62: 120}
        self.pos, self.t, self.stuck = float(pos), time.perf_counter(), False

    def step(self):
        now = time.perf_counter(); dt = now - self.t; self.t = now
        v = 0.0
        if self.reg.get(40) and not self.stuck:
            if self.reg.get(33) == 1:                      # speed mode; sign is bit 15
                g = self.reg[46]; v = -(g & 0x7FFF) if g & 0x8000 else g
            else:
                d = self.reg[42] - self.pos; v = max(-4000, min(4000, d / max(dt, 1e-3)))
        self.pos = (self.pos + v * dt) % 4096
        self.reg[58] = int(abs(v)) | (0x8000 if v < 0 else 0)

    def read(self, addr):
        self.step()
        return int(self.pos) if addr == 56 else self.reg.get(addr, 0)

    def write(self, addr, value):
        self.step(); self.reg[addr] = value


def fake_bus(motors, calibration):
    from lerobot.motors.feetech import FeetechMotorsBus

    class FakeBus(FeetechMotorsBus):
        def __init__(self):
            super().__init__("FAKE", motors, calibration)
            sm = self.model_number_table["sts3215"]; self.open = False; self.fake = {}
            for n, m in motors.items():
                c = calibration[n]; h = c.homing_offset
                self.fake[m.id] = FakeMotor(m.id, sm, (c.range_min + c.range_max) / 2, abs(h) | (0x800 if h < 0 else 0))

        is_connected = property(lambda s: s.open)

        def connect(self, handshake=True):
            self.open = True
            if handshake:
                self._assert_motors_exist()

        def disconnect(self, disable_torque=True):
            if disable_torque:
                self.disable_torque()
            self.open = False

        def ping(self, motor, num_retry=0, raise_on_error=False):
            m = self.fake.get(self._get_motor_id(motor)); return m.reg[3] if m else None

        def _read(self, address, length, motor_id, **kw):
            if motor_id not in self.fake:
                raise ConnectionError(f"no motor {motor_id}")
            return self.fake[motor_id].read(address), 0, 0

        def _write(self, addr, length, motor_id, value, **kw):
            if motor_id not in self.fake:
                raise ConnectionError(f"no motor {motor_id}")
            self.fake[motor_id].write(addr, value); return 0, 0

        def _sync_read(self, addr, length, motor_ids, **kw):
            return {i: self._read(addr, length, i)[0] for i in motor_ids}, 0

        def _sync_write(self, addr, length, ids_values, **kw):
            for i, v in ids_values.items():
                self._write(addr, length, i, v)
            return 0
    return FakeBus()
