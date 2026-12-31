"""The cart finds its place again by the walls (roam.Map.settle), in a made-up room. No robot."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "tools/llm"))
import act
import roam


def walls():
    a, b = np.arange(-200, 150, 2.), np.arange(-150, 180, 2.)
    return np.vstack([np.c_[a, a * 0 + 180], np.c_[a, a * 0 - 150], np.c_[b * 0 + 150, b], np.c_[np.arange(60, 150, 2.), np.arange(60, 150, 2.) * 0 + 40]])


def seen(at):
    t = np.radians(at[2]); d = walls() - at[:2]; p = np.c_[d[:, 0] * np.cos(t) + d[:, 1] * np.sin(t), -d[:, 0] * np.sin(t) + d[:, 1] * np.cos(t)]; return p[(p[:, 0] > 20) & (np.abs(p[:, 1]) < p[:, 0])].repeat(5, 0)


def room():
    m = roam.Map(True); m.g[tuple(m.cells(walls()).T)] = 2; m.room = m.g.copy(); return m


def test_found_again():
    for true in ([0, 0, 0], [-40, 30, 70], [60, -60, -50]):
        for off in ([20, -15, 12], [-25, 10, -10], [0, 0, 0]):
            m = room(); m.at = np.array(true, float) + off; m.settle(seen(np.array(true, float))); e = m.at - true
            assert np.hypot(*e[:2]) < 6 and abs(e[2]) < 2, (true, off, e)


def test_bare_wall_says_nothing_along_it():
    true = np.array([20., -60, -100]); m = room(); m.at = true + [20, -15, 12]; m.settle(seen(true)); e = m.at - true; assert abs(e[1]) < 4 and abs(e[2]) < 2 and abs(e[0] - 20) < 5, e


def test_strange_view_changes_nothing():
    m = room(); m.at = np.array([5., 5, 5]); p = np.random.default_rng(0).uniform([40, -150], [300, 150], (900, 2)); m.settle(p); assert np.allclose(m.at, 5)


def test_a_known_thing_puts_the_cart_right():
    s = {"at": np.array([50., 20, 3]), "into": 7.}; true = np.array([-30., 40, 110]); p = act.on_map(true, {**s, "size": (3, 7)}); a = p["into"] - s["into"]
    at = np.r_[np.array(p["at"][:2]) - act.turned(np.array([*s["at"][:2], 0.]), a)[:2], a]; assert np.allclose(at, true)


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)
