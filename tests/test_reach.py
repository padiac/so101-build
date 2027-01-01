"""tools/llm/reach.py: the poses it gives do what they say, for things of any size. No arm needed."""
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "tools" / "llm")]
import reach as r  # noqa: E402


def test_grip_puts_the_edge_between_the_fingers():
    for arm, wide in (("left", 2.3), ("right", 1.), ("right", 4.)):
        at, jaw = np.array([25., 3., 1.]), r.way("90,0"); q, cm, off, _ = r.grip(arm, at, jaw, None, wide, .8)[0]
        assert cm < .5 and off < 10 and np.linalg.norm(r.between(arm, q, wide, .8) - at) < .5


def test_bring_turns_the_thing_and_keeps_it_in_the_hand():
    q0 = np.array([5., 20, 40, 60, -60]); t, u, f, p = r.axes(q0); a, na = t + 1.5 * p, u; b, nb = np.array([30., 0, 3]), r.way("90,0")
    q, cm, deg = r.bring("right", q0, a, na, b, nb)[0]; T, U, F, P = r.axes(q)
    assert cm < .5 and deg < 10 and np.linalg.norm(T + 1.5 * P - b) < .5


def test_places_of_the_two_arms_agree():
    there, G = r.across("right"); back, _ = r.across("left"); p = np.array([15.7, 9.3, 2.])
    assert np.linalg.norm(there(p)[:2] - [16.9, -17.7]) < .3                        # both arms calibrated against the lid on 2026-12-31
    assert np.linalg.norm(back(there(p)) - p) < .1


def test_hand_over_that_worked_was_parallel():
    left, right = np.array([46.5, -98.8, 93, 14.8, -113.4]), np.array([-44.6, -63.9, 24.4, 83.2, -91]); _, G = r.across("left")
    n, U = G @ r.axes(left)[3], r.axes(right)[1]; assert min(r.angle(U, n), r.angle(-U, n)) < 12


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)
