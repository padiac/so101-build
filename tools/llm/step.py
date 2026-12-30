"""Small moves for whoever looks at the pictures (an AI or a person): do one or a few, look, decide the next.

    python tools/llm/step.py PICTURE.jpg "to 21 3 2 135" "left .5" "down 1" close
    python tools/llm/step.py right PICTURE.jpg ...      which arm, when both are on; two calls at once move both

    left right forward back CM     as seen in the wrist picture (the fixed finger is on the left)
    up down CM   turn DEGREES      turn: counter-clockwise from above
    lean DEGREES                   tilt the hand, for places too far to reach upright
    to X Y Z YAW [SPEED [LEAN]]    a place in the arm's own numbers; only to get near, they are 1-2 cm off
    joints PAN LIFT ELBOW FLEX ROLL [SPEED]   a whole pose, for what `to` cannot do, a hand lying flat. Best shown by the owner: with the
                                   motors off they set the arm by hand, and the state gives the numbers
    open READING   close   home   pinch (close on something thinner than 1 cm: a bare hand also reads "holds" then, so look)
    ring WIDE DOWN                 no move: draws where a round top WIDE cm across must be now to be gripped after going DOWN cm straight down
    hole WIDE DOWN                 no move: draws where a round hole must be now, its rim DOWN cm under the fingertip, to let go over it

The head camera is only for getting near. From there the wrist picture decides, as the owner put it on 2026-12-29: is it straight between the
fingers, deep enough, over the hole? If not, a small move and another look; do not close before it is. The fingers are always at the same
place in the picture, so a good grip always looks the same: a round knob (2.3 cm) stands close to the left finger with the middle of its top
at about y = 400 of 480. At 370 it slipped out forwards, at 430 backwards.
From higher up use `ring`: move until the knob's top lies on the green ring. Same place but another size: the height is wrong, not the place.
Two looks per piece are enough (the owner's idea; third round, 2026-12-29: three pieces in 3 min 19 s instead of 10 min, no miss):
  grip   go straight to about 3 cm over the grip, with `ring 2.3 3`; look; correct, "down 2.8" and `close` in one call.
  place  go straight over the hole, foot about 1 cm over the rim; look; fit.py (kind "round" too, with points read off the edges); correct, "down 1.6",
         `open` and `up` in one call.
  Look once more only if the correction was over 1 cm or something looks wrong. Second arm, ten good grips: the knob's top was 127-133
pixels wide with its middle at y 400-420, close to the left finger. 140 wide was too deep: the moving finger met the foot and pushed the piece out.
Over a hole: if the piece suddenly tips in the fingers, its edge rests on the rim. Do not press: up, shift, and lean the hand to level it again.
For a star or a hexagon over its hole: fit.py.
A flat lid (2026-12-29): grip the narrowest bridge between two holes, one finger in each, with `pinch`; `close` holds it so loosely that it hangs
down. Carry it far higher than seems needed (8 cm or more): it hit the box twice, and "to" does not go in a straight line. Let go when it is roughly on, do not
grip again for the last bit: closed fingers into a hole of the lid, "back .5" and so on, and it drops into place.
A box that stands askew is turned from OUTSIDE, both hands at once on two opposite sides near opposite corners (the owner's correction: that day it was done
with a finger of each hand in the lid's holes, which works but takes aiming and turning the wrist for nothing).
Better still, as a person does it (the owner, not tried yet): one hand on the left side, one on the right, both close in together until the box is held
between them, then turn or shift it with both.
From hand to hand in the air (2026-12-30, twice, pose shown by the owner): the right hand holds the knob, hand upright, tip at (18.9, 11.7, 11.9) yaw 85. The left
hand lies nearly flat, one finger over the foot and one under: `joints 42.5 -98 73 61 5` drawn back, `joints 42.5 -89 84 30 -18` in front of the piece, then ahead
in steps of about 1 cm, the edge kept between the fingers in the LEFT WRIST picture and the wrist rolled until the edge stands upright in it. The arms' own numbers
were 1-2 cm off for a hand lying flat, only the picture is right. Look at `close` before going on ("EMPTY" went all the way to the meeting point once).
The second time went without a single step back: 42.5 -98 73 61 5; 42.5 -89 84 30 -18; 41 -80 86 18 -19, look; 41 -72 84 12.5 -27; 41 -59 76 12.5 -29, `close`.
Left `close` read 2.7-3.7 and 14-18 %, `pinch` after it 23 %, then the right opens and goes straight up. Put down on the table: about 1 cm above it, tilted or not, let go.
Since 2026-12-30 all four fingers have rubber tape on the inside; empty still reads 1.5 and 6-8 %, the knob 12.4 and 19 %.
Never down to the table, it is hard on the motors: to push something, the fingertips at about half its height (a 5 cm box: 2.5 cm over the table).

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


def move(g, speed=20):
    r = hand.cmd("tip x={:.2f} y={:.2f} z={:.2f} yaw={:.1f} speed={} trims=2 lean={:.0f}".format(*g[:4], speed, g[5])); got = np.array(r["tip_cm"]); return r, got


def do(word, a, g):
    if word in ("open", "close", "pinch"):
        r = hand.cmd({"close": "grip soft=3", "pinch": "grip soft=4 to=-8"}.get(word) or f"grip pos={a[0]}"); return g, f"gripper {r['gripper']}" + (f", load {r['load']} %: {'holds something' if r['load'] >= hand.HOLDS else 'EMPTY'}" if "load" in r else "")
    if word == "home":
        hand.home(); GOAL.unlink(missing_ok=True); return None, "home"
    if word == "joints":                                          # twice, the second time against the sag
        n = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll"]; want = np.array(a[:5]); ask = want
        for _ in range(2):
            r = hand.cmd("joints speed={:.0f} ".format(a[5] if len(a) > 5 else 25) + " ".join(f"{k}={v:.1f}" for k, v in zip(n, ask))); got = np.array([r["joints"][k] for k in n]); ask = ask + np.clip(want - got, -5, 5)
        p = hand.pose(r)[:3, 2]; at = np.array(r["tip_cm"]); lean = float(np.degrees(np.arctan2(p[:2] @ at[:2] / np.hypot(*at[:2]), -p[2])))
        return [*at.tolist(), r["yaw"], 0., lean], f"at {at.tolist()} yaw {r['yaw']:.0f} lean {lean:.0f}, off by {np.round(got - want, 1).tolist()} degrees"
    if word == "to":
        g = [*a[:4], 0., a[5] if len(a) > 5 else 0.]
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
    r, got = move(g, {"to": a[4] if len(a) > 4 else 50, "up": 35}.get(word, 20)); lag = float(got[2] - g[2]); said = f"at {got.tolist()} yaw {r['yaw']:.0f}, gripper {r['gripper']}"
    if word == "down" and lag - g[4] > hand.TOUCH:
        g[2] = float(got[2]); move(g); return [*g[:4], 0., g[5]], said + " TOUCHES something: stopped there"
    return [*g[:4], lag, g[5]], said


def ring(im, what, wide, down):
    """Green ring in the picture: where the top of a round thing `wide` cm across must be NOW, for it to stand right between the fingers after going
    straight down `down` cm. For "hole": where a round hole whose rim is `down` cm under the fingertip must be, for what is held to drop in. The camera looks in at an angle, so by eye alone that is hard to tell from high up. Good to 2 mm (2026-12-29)."""
    import cv2
    s = hand.send("state"); T = hand.pose(s); u, f = np.array(hand.unit(s["yaw"])), np.array(hand.unit(s["yaw"] - 90)); tip = T[:3, 3] * 100
    side = hand.opens(s["gripper"]) / 2 if what == "hole" else wide / 2 + .3
    c = tip[:2] - side * u - .3 * f; a = np.radians(np.arange(0, 360, 10)); z = tip[2] - down + .3 * (what == "ring")
    p = table.project(np.c_[c + wide / 2 * np.c_[np.cos(a), np.sin(a)], np.full(36, z)], T); m = table.project(np.array([[*c, z]]), T)[0]
    cv2.polylines(im, [np.round(p).astype(np.int32)], True, (0, 255, 0), 1, cv2.LINE_AA); cv2.drawMarker(im, tuple(int(v) for v in np.round(m)), (0, 255, 0), cv2.MARKER_CROSS, 12, 1); return im


def main(out, *moves):
    global GOAL
    if out in ("left", "right"):
        hand.arm.ARM = out; GOAL = hand.PICS / f"goal_{out}.json"; out, *moves = moves
    table.use(hand.send("state")["robot"]); g = json.loads(GOAL.read_text()) if GOAL.exists() else None
    marks = [(m.split()[0], *map(float, m.split()[1:])) for m in moves if m.startswith(("ring", "hole"))]
    try:
        for m in (m for m in moves if not m.startswith(("ring", "hole"))):
            word, *a = m.split(); g, said = do(word, [float(v) for v in a], g); print(f"{m}: {said}", flush=True)
            if g:
                GOAL.write_text(json.dumps(g))
            if "TOUCHES" in said:
                break
    except hand.Stop as x:
        print("STOP", x)
    time.sleep(.3); jpg = hand.frame("wrist"); Path(out).write_bytes(jpg)
    if marks:
        import cv2
        im = cv2.imdecode(np.frombuffer(jpg, np.uint8), 1)
        for m in marks:
            ring(im, *m)
        cv2.imwrite(out, im)


if __name__ == "__main__":
    main(*sys.argv[1:])
