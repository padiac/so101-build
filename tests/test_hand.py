"""tools/llm/hand.py against a made-up arm that can only do one thing: be held up by what it touches. No camera, no motors, 3 seconds.

    python tests/test_hand.py

It replays what went wrong on the real arm on 2026-12-29. That the arm really grips something it does not show.
"""
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "tools" / "llm")]
import hand  # noqa: E402
import table  # noqa: E402

table.use("cart_arm"); P = np.array([21., 0.]); KNOB = hand.Thing("knob", 2.3, 3., 1., lambda im, T, p, far, ground: (P, .6, .3))


class Arm:
    """wrong: the real fingertip is that much higher than told. what: width between the closing fingers, 0 nothing."""
    def __init__(self, wrong=0., what=2.3):
        self.wrong, self.what, self.up, self.grip, self.bottom, self.pressed, self.opened_at, self.stuck = wrong, what, 8., 2., None, 0., None, False

    def send(self, t):
        name, *kv = t.split(); b = dict(z.split("=") for z in kv)
        if name == "tip":
            real = table.flat([float(b["x"]), float(b["y"]), float(b["z"])])[2] + self.wrong; low = self.bottom if self.bottom is not None else hand.FINGER + (KNOB.under if self.what == 2.3 else -9)
            self.pressed = max(self.pressed, low - real); self.up = max(real, low); self.xy = float(b["x"]), float(b["y"])
        if name == "grip":
            if "soft" in b or self.stuck:
                self.grip = hand.reads(self.what) if self.what and self.up < 4 or self.stuck else 2.
            else:
                self.grip = float(b["pos"])
                if self.grip > 12 and self.bottom is not None:
                    self.opened_at, self.bottom = self.up - self.bottom, None
        x = table.on_table([[*getattr(self, "xy", P), self.up]])[0]
        return dict(result="ok", gripper=self.grip, load=18 if self.what else 6, tip_cm=list(np.round(x - [0, 0, self.wrong], 1)), joints={})



def pick(arm, **k):
    hand.send, hand.frame, hand.shot = arm.send, lambda c: b"", lambda n, w: (None, None); hand.PICS = Path(__import__("tempfile").mkdtemp()); hand.forget(); hand.pick(KNOB, P, hand.unit(165), 165, 27, **k); arm.what = 2.3
    arm.bottom = arm.up; hand.tip(P, 1.15, hand.unit(165), 165, 8, 30)


for wrong in (-.6, 0., .6):                                # picked up and put back
    a = Arm(wrong); pick(a); assert a.pressed <= 0, a.pressed; a.what = 0; hand.home(); assert a.opened_at < .75 and a.pressed < .45 and not hand.HELD, (wrong, a.opened_at, a.pressed); print("up and back, heights wrong by", wrong, "| let go", round(a.opened_at, 2), "cm over the ground, pressed", round(a.pressed, 2))
a = Arm(); pick(a); a.bottom += 3; a.pressed = 0; a.what = 0; hand.home(); assert a.opened_at < .1 and a.pressed < .45; print("hangs 3 cm lower than thought | pressed", round(a.pressed, 2))
for what, why in ((1.9, "edge of the lid"), (0, "nothing")):
    a = Arm(what=2.3); a.what = 2.3; real = a.send
    a.send = lambda t, real=real, a=a, what=what: (r := real(t), r.update(gripper=hand.reads(what) if what else 2.) if "soft" in t else None)[0]
    try:
        pick(a); raise AssertionError("took it for the knob: " + why)
    except hand.Stop as x:
        print(why, "|", str(x)[:75]); assert not hand.HELD and a.grip > 12
a = Arm(); hand.send = a.send; a.grip = 15; a.stuck = True; hand.forget(); a.what = 3.9
try:
    hand.home(); raise AssertionError("went home with something in the hand")
except hand.Stop as x:
    print("something unknown in the hand |", x)
print("all right")
