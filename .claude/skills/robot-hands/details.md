# Numbers and worked examples (moves are those of tools/llm/step.py)

True for these fingers and pieces on the day given. Start from them, let the wrist picture decide.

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

Left hand to right, done (2026-12-30): the left holds the knob with its hand level, so the foot stands on edge: `joints 51 -97.5 86 14 -113`; the right comes from
above, `joints -44 -52 4 92 -91`, then about 3 cm ahead, `close` 5.3 and 19 %, `pinch` 25 %; the left opens and the right draws the piece away sideways. With the left
turned only to 31 the right had to reach too far and stood askew; 20 degrees more (the owner's advice) brought its jaw within 5 degrees of parallel.
That is as far as the left may turn to the right: its wrist camera then just clears the post in the middle of the cart (the owner watched it). How near depends on
wrist and elbow together; the arm server does not know the post.
In the right wrist picture the rim then stands upright between the fingers and neither flat face shows. Put down on edge it falls over, here with the knob underneath.

Again with the round piece (12-30), about 2 min 40 s from the grip to both hands home, a miss included. The hexagon's last step (`-44.2 -46.8 10.5 79.8 -90.7`) closed on
nothing: the round foot is smaller, and only the LEFT wrist picture showed the right fingertips outside its edge. From `-44.1 -52.1 4.2 91.7 -90.6`: 2.4 cm "back", 1.9 ahead,
that is `-44.7 -64 16.5 91.3 -91`, then `-44.6 -63.9 24.4 83.2 -91`, `close` 5.5 and 19 %, `pinch` 25 %. Then the owner's way to part: the right stays, the left says
`open 24` and goes down 4 cm, `46.5 -98.8 93 14.8 -113.4`, `44.9 -99 95 16 -113.4`; it came free without touching. Let go on edge, the piece fell knob down.

Before that, with the left's joint angles mirrored, it failed: the left arm's joint angles were copied. The right wrist stops at -145, so its jaw stood 30-40 degrees
off the foot, and pushing on only tilted the piece. An edge that looks upright in the wrist picture does not prove the jaw is parallel to it.

## Turning a piece over (hexagon lying knob down, 12-30): handed over well, put down wrong

- The right hand gripped the foot across two flat sides from above (`close` 31.6, 19 %), knob hanging down. The piece sat about 40 degrees askew in the fingers, so the left hand had to be turned to the piece as seen in its wrist picture, not to the right hand's pose. Then it was parallel: `close` 13.4, 18 %; `pinch` 23.6 %, one finger on the knob's end, one under the foot.
- Getting apart: with the right fingers open, `up 7`, `up 3` were out of reach. Simplest, the owner's way (done since, left to right): the hand that lets go and the hand that holds need not both move; one stays, the other goes down.
- The left let go with the knob only about 26 degrees above level, so the foot was some 64 degrees from flat, and it fell back knob down. The wrist (flex at least 13, roll at most -144) gave no better pose at that place, near the base. By calculation, not tried: further out, about 42 cm from the base, the knob comes to about 40 degrees; that is still not within 20-30 degrees of flat.

## Turning a piece over with one hand (hexagon, left hand, 12-30): worked, once

The owner's idea: grip it and turn it over, no second hand.
With the right hand and the round piece it failed (12-30): the server refuses a fingertip that low, the rim never pressed on the table, the disc did not turn, and it fell knob down.
- Lying knob down, the foot is already about 35-45 degrees up. Fitting the hexagon's corners in the wrist picture gave its place and tilt to 1-2 pixels.
- Grip the two parallel flat sides whose line runs across the way the knob points, knob on the camera's side: `close` 27.7, 18 %. The fingers had to go about 0.9 cm further to the camera's side than the arm's numbers said; without that they closed behind the piece on nothing.
- Lift, turn the wrist so that the knob points outward, and reach out (about 40 cm) with the hand leaning out 45 degrees: the foot then stands upright, knob level.
- Go down until the lower edge touches (middle of the foot about 3 cm above the table), then draw the hand back 3 cm while going down another 1.3 cm: the piece turns in the fingers. `open 40`, back off along the fingers. It lay flat, knob up.
- An open empty hand goes home and closes by itself after 60 s: work out the moves first, or say `open` again before going down.
- By the thin edge, right hand, 12-30: first agent failed (two misses, fingers only about 0.3 cm over the rim). Second agent did it in 6.5 minutes with one grip: fingers either side of the upper rim, stop, look, go on ahead until deep enough, close, lift, pitch the hand forward until it lies nearly flat, reach out, low until the far edge is at the table, open, draw back. Roll was -144 (fixed finger on the knob side). An edge up to about 20 degrees off the jaw was still gripped: closing lines a loose piece up. By calculation the underside was about 40 degrees off flat when let go and it still tipped flat, once; 20-30 stays the aim.
- The right arm's cable loop hangs low and probably pushed the star 1 cm while the hand passed over it: carry higher or go round.
- Hexagon handed over from left to right, 12-30 02:03, by a sub-agent: done, flat, knob up, but 12 minutes. The left closed on nothing 4 times: the brief's note on where its fingertips really are was read the wrong way round, and low fingers pushed the piece 6 cm outward. The `ring` drawing gave the right spot at once. From the grip that held: 3.5 minutes. The right hand going home low swept the foam box 6-7 cm to the left.
- Hexagon from right to left, 12-30 02:16, poses from `reach.py meet` and `bring`: done, flat, knob up, nothing else moved. 2 min 50 s from the grip, 5 min 40 s with four stops before it. What is still done by hand and belongs into the tools: (1) nine corners read off the left wrist picture gave the plate to 3 pixels, one step then put the fingers either side of it; (2) `meet` does not know what holds the thing, so the closing finger would have hit the knob: 2 cm sideways along the edge; (3) the gripper of the left arm reads 1-3 with the 1 cm foot in it, only the load tells.
- `step.py move` took the hexagon from 37 cm out to beside the right arm in one command, 35 s. Beside the photo cards on the table the knob finder is not to be trusted: circles in the photos and the knob's own foot line are taken for it.
