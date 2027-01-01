"""tools/llm/way.py and scene.py: what ran into something on 2026-12-31 is refused now, what is meant to touch is not. No arm needed."""
import sys
import time
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "tools" / "llm")]
import arm_server as A  # noqa: E402
import hand  # noqa: E402
import scene  # noqa: E402
import way  # noqa: E402

FLOOR = -2.7
SQ = np.array([[-7.5, -7.5], [7.5, -7.5], [7.5, 7.5], [-7.5, 7.5]])
BOX = {"name": "box", "poly": SQ + [26, -7], "z": [0, 5.1]}


def at(x, y, h, yaw=90):
    q, _ = A.ik_fast(x, y, FLOOR + h, yaw, (0, 6, 12, 20)); assert q is not None; return np.r_[q, 2.]


def test_low_across_the_box_is_refused_and_high_is_not():
    low, high = [at(20, 8, 2), at(28, -9, 2)], [at(20, 8, 2), at(20, 8, 9), at(26, -7, 9)]
    assert "box" in way.hits(A.kin, low, [BOX], FLOOR); assert way.hits(A.kin, high, [BOX], FLOOR) is None


def test_fingers_may_touch_what_is_named_but_the_hand_may_not():
    q = [at(24, 5, 3), at(24, 0, 3)]; assert way.hits(A.kin, q, [BOX], FLOOR) and way.hits(A.kin, q, [BOX], FLOOR, ("box",)) is None
    tall = {**BOX, "z": [0, 14.]}; assert "arm or wrist" in way.hits(A.kin, [at(24, 8, 3), at(24, -6, 3)], [tall], FLOOR, ("box",))


def test_it_may_always_leave_what_it_is_at():
    assert way.hits(A.kin, [at(24, 1.2, 3), at(24, 6, 3)], [BOX], FLOOR) is None


def test_what_the_hand_holds_counts():
    lid = [(u, f, 1., .5) for u in (-9, 0, 9) for f in (-9, 0, 9)]
    assert "holds" in way.hits(A.kin, [at(16, 14, 3.5), at(20, 8, 3.5)], [BOX], FLOOR, held=lid)


def test_the_box_is_not_pushed_into_the_lid():
    scene.THINGS.clear(); scene.THINGS.update(box=[(SQ + [-6, 23], 0, 5.1)], lid=[(SQ + [-23, 12], 0, 1.)])
    scene.clear_way("box", [SQ + [-6, 23 - d] for d in range(3)]); scene.THINGS["lid"] = [(SQ + [-15, 5], 0, 1.)]
    try:
        scene.clear_way("box", [SQ + [-6, 23 - d] for d in range(8)])
    except hand.Stop as x:
        assert "lid" in str(x)
    else:
        raise AssertionError("the box was pushed into the lid (2026-12-31)")


def test_the_number_of_balls_never_changes():
    rng = np.random.default_rng(0); assert len({len(way.balls(A.kin, rng.uniform(-60, 60, 6))[0]) for _ in range(300)}) == 1


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            t = time.time(); f(); print("ok", k, round(time.time() - t, 2), "s")
