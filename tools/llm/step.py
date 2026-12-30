"""Small moves for whoever looks at the pictures (an AI or a person): do one or a few, look, decide the next.

    python tools/llm/step.py PICTURE.jpg "to 21 3 2 135" "left .5" "down 1" close

    left right forward back CM     as seen in the wrist picture (the fixed finger is on the left)
    up down CM   turn DEGREES      turn: counter-clockwise from above
    lean DEGREES                   tilt the hand, for places too far to reach upright
    to X Y Z YAW                   a place in the arm's own numbers; only to get near, they are 1-2 cm off
    open READING   close   home

The head camera is only for getting near. From there the wrist picture decides, as the owner put it on 2026-12-29: is it straight between the
fingers, deep enough, over the hole? If not, a small move and another look; do not close before it is. The fingers are always at the same
place in the picture, so a good grip always looks the same: a round knob (2.3 cm) stands close to the left finger with the middle of its top
at about y = 400 of 480. At 370 it slipped out forwards, at 430 backwards.

Nothing here knows any object. What stops a move by itself: something in the way (then it stays there and does not press on), the limits of
the arm server, and going home with something in the hand. Every line says what the arm felt; the wrist picture is saved at the end.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

import hand
import table

GOAL = hand.PICS / "goal.json"                             # where the hand was last sent: its own reading sags, adding to that would creep down


def move(g):
    r = hand.cmd("tip x={:.2f} y={:.2f} z={:.2f} yaw={:.1f} speed=20 trims=2 lean={:.0f}".format(*g[:4], g[5])); got = np.array(r["tip_cm"]); return r, got


def do(word, a, g):
    if word in ("open", "close"):
        r = hand.cmd("grip soft=3" if word == "close" else f"grip pos={a[0]}"); return g, f"gripper {r['gripper']}" + (f", load {r['load']} %: {'holds something' if r['load'] >= hand.HOLDS else 'EMPTY'}" if "load" in r else "")
    if word == "home":
        hand.home(); GOAL.unlink(missing_ok=True); return None, "home"
    if word == "to":
        g = [*a, 0., 0.]
    elif g is None:
        raise hand.Stop("say first where to go: to X Y Z YAW")
    else:
        d = {"left": 0, "right": 180, "forward": -90, "back": 90}.get(word); g = list(g)
        if d is not None:
            u = hand.unit(g[3] + d); g[0] += a[0] * u[0]; g[1] += a[0] * u[1]
        elif word in ("up", "down"):
            g[2] += a[0] if word == "up" else -a[0]
        elif word == "turn":
            g[3] += a[0]
        elif word == "lean":
            g[5] = a[0]
        else:
            raise hand.Stop(f"no such move: {word}")
    r, got = move(g); lag = float(got[2] - g[2]); said = f"at {got.tolist()} yaw {r['yaw']:.0f}, gripper {r['gripper']}"
    if word == "down" and lag - g[4] > hand.TOUCH:
        g[2] = float(got[2]); move(g); return [*g[:4], 0., g[5]], said + " TOUCHES something: stopped there"
    return [*g[:4], lag, g[5]], said


def main(out, *moves):
    table.use(hand.send("state")["robot"]); g = json.loads(GOAL.read_text()) if GOAL.exists() else None
    try:
        for m in moves:
            word, *a = m.split(); g, said = do(word, [float(v) for v in a], g); print(f"{m}: {said}", flush=True)
            if g:
                GOAL.write_text(json.dumps(g))
            if "TOUCHES" in said:
                break
    except hand.Stop as x:
        print("STOP", x)
    time.sleep(.3); Path(out).write_bytes(hand.frame("wrist"))


if __name__ == "__main__":
    main(*sys.argv[1:])
