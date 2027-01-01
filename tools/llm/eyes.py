"""The eyes: everything that stands on the table, each with its outline, place and height, and where a hand could grip it. Knows no object, colour or shape.

    eyes.py ARM [OUT.jpg]                 look now: a numbered picture and one line per thing, places in ARM's numbers (left or right)
    eyes.py ARM OUT.jpg HEAD.jpg DEPTH.npy    the same from saved pictures
    eyes.py ARM OUT.jpg "U V to U V" ...      take what is at that pixel of the head's picture and put it down at the other pixel, on whatever is there;
                                          several in a row are done one after the other, and it stops only when something goes wrong
    eyes.py ARM OUT.jpg "try U V to U V" ...  only says whether and how it would be done, no move

Depth (head.py) says what is a thing: whatever stands higher than the table, so prints, shadows and light do not matter. SAM 2.1 says where one
thing ends and the next begins. Which number is the wanted one, whoever looks at the picture decides. Runs on the PC with the graphics card.
Numbers are the head camera's, good to about 1 cm in the arm's; the wrist picture decides at the end (`outline`).
"""
import atexit
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import zlib
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import head  # noqa: E402

MODEL = "facebook/sam2.1-hiera-large"
ROBOT = {"left": "cart_arm", "right": "cart_arm_2"}
# the colour lens against the depth picture: turn (rad), move (cm), focal length, middle. Fitted on two pictures (2026-12-30), 2 px
LENS = [0.013, -0.011, 0.018, -0.398, 0.442, 0.52, 686.419, 635.896, 362.8]
SSH = r"C:\Windows\System32\OpenSSH\ssh.exe" if os.path.exists(r"C:\Windows\System32\OpenSSH\ssh.exe") else "ssh"      # Git's own ssh, first in a Git Bash window, spoils the quotes and hangs
LOW = .5                                                    # cm over the table: lower is table
CELL = .2                                                   # cm, grid of the height map
WIDEST, ROOM, PAD, THICK = 6.5, .5, .8, 1.2                 # cm: jaw opening, room beside the thing, half breadth and thickness of a finger
UPRIGHT = 0, 12, 24                                         # degrees the hand may lean: farther out only the finger ends get there and nothing is held (the owner, 2026-12-30)
_sam, _loading = None, threading.Lock()
_feed, _opening = None, threading.Lock()


# ---- outlines ----

def sam():
    global _sam
    with _loading:
        if _sam is None:
            os.environ.setdefault("HF_HOME", str(HERE.parents[2] / "hf-cache")); os.environ.setdefault("HF_HUB_OFFLINE", "1"); os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")      # here only: set for everybody, lerobot looked for the arms' calibration in there
            import torch
            from transformers import Sam2Model, Sam2Processor
            _sam = torch, Sam2Model.from_pretrained(MODEL, dtype=torch.float16).to("cuda").eval(), Sam2Processor.from_pretrained(MODEL)
    return _sam


def ask(im, groups):
    """SAM's answers for every group of points (all points of a group lie on one thing), as small pictures on the card: logits (n, 3, 256, 256), scores (n, 3)."""
    torch, model, proc = sam(); x = proc(images=im[:, :, ::-1].copy(), return_tensors="pt").to("cuda"); L, S = [], []
    with torch.no_grad():
        e = model.get_image_embeddings(x["pixel_values"].half())
        for i in range(0, len(groups), 128):
            g = [[list(map(float, p)) for p in k] for k in groups[i:i + 128]]
            y = proc(input_points=[g], input_labels=[[[1] * len(k) for k in g]], original_sizes=x["original_sizes"].cpu(), return_tensors="pt").to("cuda")
            o = model(image_embeddings=e, input_points=y["input_points"].half(), input_labels=y["input_labels"], multimask_output=True); L.append(o.pred_masks[0].float()); S.append(o.iou_scores[0].float())
    return torch.cat(L), torch.cat(S)


def full(logit, shape):
    torch = sam()[0]; return (torch.nn.functional.interpolate(logit[None, None], shape, mode="bilinear")[0, 0] > 0).cpu().numpy()


def outline(im, points):
    """The thing these points lie on, in any picture: [(mask, score)], the surest first. For the wrist camera: points from where the head camera says it is."""
    L, S = ask(im, [points]); return sorted(((full(L[0, k], im.shape[:2]), float(S[0, k])) for k in range(3)), key=lambda v: -v[1])


# ---- depth ----

def lens(P):
    c = P @ cv2.Rodrigues(np.array(LENS[:3]))[0].T + LENS[3:6]; return c[..., :2] / np.maximum(c[..., 2:3], 1) * LENS[6] + LENS[7:9]


def things(im, z):
    """[{mask, top, cells}], biggest first, and the height map. cells: the map's cells it covers."""
    torch = sam()[0]; h, q, up, tilt = head.table(z); u, v = np.meshgrid(np.arange(head.W), np.arange(head.H))
    px = lens(np.dstack([(u - head.W / 2) * z / head.FX, (v - head.H / 2) * z / head.FY, z])); ok = ~np.isnan(h) & (px >= 0).all(2) & (px[..., 0] < im.shape[1] - 1) & (px[..., 1] < im.shape[0] - 1)
    p = px[ok]; hh, qq = h[ok], q[ok]; seen = np.zeros(im.shape[:2], np.float32); iu = p.astype(int); np.maximum.at(seen, (iu[:, 1], iu[:, 0]), hh)
    seen = cv2.dilate(seen, np.ones((3, 3))); high = cv2.erode((seen > LOW).astype(np.uint8), np.ones((5, 5)))
    L, S = ask(im, [[(x, y)] for y in range(10, im.shape[0], 20) for x in range(10, im.shape[1], 20) if high[y, x]])
    M = L > 0; stable = (L > 1).sum((-1, -2)) / (L > -1).sum((-1, -2)).clamp(min=1); area = M.sum((-1, -2)); tall = torch.tensor(cv2.resize((seen > LOW * .7).astype(np.float32), (256, 256), interpolation=cv2.INTER_AREA), device="cuda") > .4
    good = (area > 20) & (area < 9000) & (stable > .75) & (S > .4) & ((M & tall).sum((-1, -2)) > .6 * area); F = M[good].flatten(1).float(); s = (S * stable)[good]
    order = s.argsort(descending=True); F, s = F[order], s[order]; both = F @ F.T; a = F.sum(1); iou = both / (a[:, None] + a[None] - both); keep = []
    iou, both, a, s = (t.cpu().numpy() for t in (iou, both, a, s))
    for i in range(len(s)):
        if all(iou[i, k] < .7 for k in keep):
            keep.append(i)
    big = sorted(keep, key=lambda i: -a[i]); whole = []; gone = set()
    for i in big:                                          # one thing, or two that touch: two, if surer masks inside it do not overlap and make it up
        if i in gone or any(both[i, w] > .6 * a[i] for w in whole):
            continue
        parts = []
        for k in keep:
            if k != i and s[k] > max(s[i], .6) and both[i, k] > .85 * a[k] and all(both[k, o] < .2 * min(a[k], a[o]) for o in parts):
                parts.append(k)
        if len(parts) > 1 and s[i] < .85 and a[parts].sum() > .7 * a[i]:
            whole += [k for k in parts if not any(both[k, w] > .6 * a[k] for w in whole)]
        else:
            whole.append(i)
    lo = np.floor(np.percentile(qq, 1, 0)); size = ((np.percentile(qq, 99, 0) - lo) / CELL).astype(int) + 1; ij = ((qq - lo) / CELL).astype(int); inn = (ij >= 0).all(1) & (ij < size).all(1)
    grid = np.full(size, -9., np.float32); np.maximum.at(grid, tuple(ij[inn].T), hh[inn]); out = []
    def one(m, score):                                     # what the map has under this outline
        on = cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8))[iu[:, 1], iu[:, 0]].astype(bool) & inn & (hh > LOW * .7)
        if on.sum() < 60:
            return None
        g = np.zeros(size, np.uint8); g[tuple(ij[on].T)] = 1; g = cv2.morphologyEx(cv2.morphologyEx(g, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(g)
        if n < 2:
            return None
        g = lab == 1 + st[1:, 4].argmax()                  # stray points at the edges belong to what stands behind
        return {"mask": m, "top": float(np.percentile(grid[g], 95)), "cells": g, "score": score}
    for i in whole:
        if k := one(cv2.resize(F[i].reshape(256, 256).cpu().numpy(), im.shape[1::-1], interpolation=cv2.INTER_LINEAR) > .5, float(s[i])):
            out.append(k)
    return out, {"grid": grid, "lo": lo, "up": up, "tilt": tilt, "one": one}


# ---- where to grip ----

def grips(thing, field, most=3):
    """Places to grip from above, best first: {"at" (x, y, head numbers), "jaw" (degrees, from finger to finger), "wide", "ends" (cm over the table)}.
    Between two free sides that lie across from each other, whatever the thing is: a cube by the faces nobody touches, a piece with a knob by its knob.
    The fingers go half way down what sticks out over the ground beside it, as the owner showed."""
    G, lo, N = field["grid"], field["lo"], 60; ii = np.argwhere(thing["cells"]); a, b = ii.min(0) - 18, ii.max(0) + 19; pad = lambda A, fill: np.pad(A, N, constant_values=fill)[a[0] + N:b[0] + N, a[1] + N:b[1] + N]
    own = pad(thing["cells"], False); g = pad(G, -9.); high = np.where(own, g, -9.).astype(np.float32); body = own & (g > thing["top"] - .7); org = lo + a * CELL; out = []
    if body.sum() < 12:
        return []
    mid = np.argwhere(body).mean(0); w, gap, t = int(PAD / CELL), int(round(ROOM / CELL)), int(THICK / CELL); blind = (g < -5).astype(np.uint8); g = np.maximum(g, 0).astype(np.float32)

    def turned(jaw):                                       # columns along the jaw, the thing's middle at N, N
        R = cv2.getRotationMatrix2D((float(N), float(N)), jaw, 1.); R[:, 2] = N - R[:, :2] @ [mid[1], mid[0]]
        return R, *(cv2.warpAffine(k, R, (2 * N + 1, 2 * N + 1), flags=cv2.INTER_NEAREST) for k in (body.astype(np.uint8), g, blind))

    def tries(jaw, rows_at):
        R, B, K, Z = turned(jaw)
        for r in rows_at:
            rows = B[r - w:r + w + 1]; there = rows.any(1)
            if there.mean() < .75:
                continue
            first, last = rows.argmax(1)[there], 2 * N - rows[:, ::-1].argmax(1)[there]; L, H = int(round(np.percentile(first, 10))), int(round(np.percentile(last, 90))); wide = (H - L + 1) * CELL
            if not .6 < wide < WIDEST or L < gap + t or H > 2 * N - gap - t:
                continue
            beside = max(float(np.percentile(k, 90)) for k in (K[r - w:r + w + 1, L - gap - t:L - 2], K[r - w:r + w + 1, H + 3:H + gap + t + 1])); up = thing["top"] - beside
            if up < .5:                                    # no room for a finger, or nothing sticks out
                continue
            dark = max(float(k.mean()) for k in (Z[r - w:r + w + 1, L - gap - t:L - 2], Z[r - w:r + w + 1, H + 3:H + gap + t + 1]))     # where the camera sees nothing, something may stand
            c = cv2.invertAffineTransform(R) @ [(L + H) / 2, r, 1]; off = float(np.hypot(*(c[[1, 0]] - mid))) * CELL; even = float(np.std(first) + np.std(last)) * CELL
            yield 1.5 * even + 1.5 * dark + .5 * off + .5 * wide - .5 * min(up, 2.), org + (c[[1, 0]] + .5) * CELL, jaw, wide, max(beside + up / 2, LOW + .3), r
    for jaw in range(0, 180, 10):
        out += tries(jaw, range(N - 20, N + 21, 2))
    best = []
    for k in sorted(out, key=lambda v: v[0]):
        if len(best) < most and all(np.hypot(*(k[1] - o["at"])) > 1 or abs((k[2] - o["raw"] + 90) % 180 - 90) > 25 for o in best):
            s, at, jaw, wide, ends, _ = min((v for d in range(-8, 9, 2) for v in tries(k[2] + d, range(k[5] - 2, k[5] + 3))), key=lambda v: v[0])
            best.append({"at": at, "raw": jaw, "jaw": (90 + jaw) % 180, "wide": round(wide, 1), "ends": round(ends, 1), "cost": round(s, 2)})
    return best


# ---- for the hand ----

def as_seen(t, field, g, c):
    """A hand.Thing for hand.pick: found again in the wrist picture by its outline, which also corrects the turn and the width."""
    import hand
    import table
    slab = np.argwhere(t["cells"] & (field["grid"] > t["top"] - .7)) * CELL + field["lo"] + CELL / 2; S = np.array([head.to_arm(p, c) for p in slab]); at0 = np.array(g["arm"][:2]); S = S - at0; size = len(S) * CELL ** 2
    state = {"yaw": None}                                  # set by carry to the way the hand comes

    def flat(P):                                           # its shape alone, wherever it lies: a small picture, 1 mm a pixel
        m = np.zeros((120, 120), np.uint8); cv2.fillPoly(m, [np.round((P - P.mean(0)) * 10 + 60).astype(np.int32)], 1); return m > 0
    state.update(want=flat(cv2.convexHull(S.astype(np.float32))[:, 0]), mid=S.mean(0), r=np.sqrt(size / np.pi) * .55, least=.22)

    def find(im, T, guess, far, ground):
        import camgeom
        z = table.M["z"] + t["top"] + ground; best = (0, None, None); want, mid, r = state["want"], state["mid"], state["r"]; look = lambda q: table.project(table.on_table(np.c_[q, np.full(len(q), t["top"] + ground)]), T)
        # three points spread over its top, a little beside where it is thought to be too: one point alone gave half a top where a shadow cut it (2026-12-30)
        tri = mid + r * np.array([[np.cos(k), np.sin(k)] for k in np.radians([0, 120, 240])]); step = min(far, 1.) * .8
        groups = [p for i in (0, -step, step) for j in (0, -step, step) if ((p := look(tri + guess + [i, j])) > 2).all() and (p < [638, 478]).all()]
        if not groups:
            return tuple(guess), 0., 0.
        L_, S_ = ask(im, groups)
        for n, k in {(int(n), int(k)) for n, k in zip(*np.where(((L_ > 0).sum((-1, -2)) > 60).cpu().numpy()))}:
            cs = cv2.findContours(cv2.resize((L_[n, k] > 0).cpu().numpy().astype(np.uint8), (640, 480), interpolation=cv2.INTER_NEAREST), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]; edge = max(cs, key=cv2.contourArea)[:, 0]
            if len(edge) < 20:
                continue
            P = np.array([camgeom.unproject_wrist(p, z, table.M["wrist"], T)[:2] for p in edge[::max(1, len(edge) // 90)]], np.float32); have = flat(P); same = (want & have).sum() / (want | have).sum(); d = float(np.hypot(*(P.mean(0) - guess - mid)))
            v = same * (.6 + .4 * float(S_[n, k])) - .05 * d
            if d < far + .8 and v > best[0]:
                best = v, P, bool((edge < 3).any() or (edge[:, 0] > 636).any() or (edge[:, 1] > 476).any()), edge
        v, P, cut, *edge = best; pic = im.copy()
        if edge:
            cv2.polylines(pic, [edge[0].reshape(-1, 1, 2)], True, (0, 0, 255), 2)
        cv2.putText(pic, f"{v:.2f}", (10, 30), 0, 1, (0, 0, 255), 2); state["n"] = state.get("n", -1) + 1; cv2.imwrite(str(hand.PICS / f"thing_seen{state['n']}.jpg"), pic)
        if P is None or v < state["least"]:
            return tuple(guess), 0., 0.
        if cut:                                            # only a part of it is in the picture: the place, not the turn
            q = P.mean(0); return tuple(np.array(guess) + np.clip(q - guess, -1, 1) * .5), .66, .5
        def across(yaw):                                   # between two lines square to the jaw: where they are, and how far apart
            u = np.array([np.cos(np.radians(yaw)), np.sin(np.radians(yaw))]); f = np.array([-u[1], u[0]]); mid = P.mean(0); s = P[np.abs((P - mid) @ f) < PAD]
            if len(s) < 6:
                s = P
            d = (s - mid) @ u; lo, hi = np.percentile(d[d < 0], 25) if (d < 0).any() else d.min(), np.percentile(d[d > 0], 75) if (d > 0).any() else d.max(); e = np.std(d[d < 0]) + np.std(d[d > 0]); return hi - lo, mid + (lo + hi) / 2 * u, e
        near = [state["yaw"] + k for k in range(-20, 21, 4)]; yaw = min(near, key=lambda y: (r := across(y))[0] * .5 + 1.5 * r[2] + .012 * abs(y - state["yaw"])); wide, q, _ = across(yaw); state["yaw"] = yaw
        thing.width = float(np.clip(wide, thing.width - 1, thing.width + 1)); state.update(want=flat(P), mid=P.mean(0) - q, r=np.sqrt(cv2.contourArea(P) / np.pi) * .55, least=.45)     # from close by it is seen better than from the head, where a hand may hide a part: from now on this is what it looks like
        return (float(q[0]), float(q[1])), .66 + .3 * v, .5, yaw
    thing = hand.Thing("thing", g["wide"], t["top"], 2 * g["ends"] - t["top"], find, 1.); thing.start = state; return thing


def carry(arm, im, z, jobs, dry=False, placed=None):
    """jobs: [((u, v), (u, v))], pixels of the head's picture: take what is there, put it down there. One look for all of them. placed: a list that gets what was put down, also when it stops half way."""
    import hand
    import table
    hand.arm.ARM = arm; table.use(ROBOT[arm]); c = head.match(ROBOT[arm]); T, field = things(im, z); head.same(c, field["up"], field["tilt"]); h, q, _, _ = head.table(z); N, x, y, A = plane(z); G, lo = field["grid"], field["lo"]
    placed = [] if placed is None else placed
    for (a, b) in jobs:
        t0 = time.time(); t = field["one"](*outline(im, [a])[0])       # what is pointed at counts, not what the overview took for one thing: pieces that touch were one there
        if t is None:
            raise hand.Stop(f"nothing stands at {a}")
        up = 0.                                            # the place under pixel b: on the table, or on what stands there
        for _ in range(4):
            I = np.argwhere(G > -99) * CELL + lo + CELL / 2; p = lens(A + I[:, :1] * x + I[:, 1:] * y + up * N); k = I[np.hypot(*(p - b).T).argmin()]; cell = ((k - lo) / CELL).astype(int); near = G[max(cell[0] - 4, 0):cell[0] + 5, max(cell[1] - 4, 0):cell[1] + 5]; up = max(0., float(np.percentile(near[near > -5], 80))) if (near > -5).any() else 0.; up = up if up > LOW else 0.
        B = head.to_arm(k, c); s = None; own = np.argwhere(t["cells"]); shape = own - own.mean(0).astype(int); there = shape + cell; there = there[((there >= 0) & (there < G.shape)).all(1)]
        ground = G[tuple(there.T)]; ground = ground[(ground > -5) & ~t["cells"][tuple(there.T)]]
        if len(ground) and np.percentile(ground, 97) > up + 1:
            raise hand.Stop(f"no room at {b}: something {np.percentile(ground, 97):.1f} cm high is in the way")
        why = "no two free sides to grip"
        for g in grips(t, field):
            g["arm"] = [*head.to_arm(g["at"], c), (g["jaw"] + c["turn"]) % 180]; th = as_seen(t, field, g, c); wide = min(hand.reads(g["wide"] + 1.6), hand.reads(WIDEST + 1)); off = hand.side(th, wide); hold = th.grip(); two = [g["arm"][2], g["arm"][2] - 180]
            way = np.linspace(g["at"], k, 60); near = np.argwhere(~(cv2.dilate(t["cells"].astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & (G > LOW)); d = np.min(np.hypot(*(near[:, None] * CELL + lo - way[None]).transpose(2, 0, 1)), 1) if len(near) else np.array([99.])
            over = float(np.percentile(G[tuple(near[d < 4].T)], 98)) if (d < 4).any() else 0.; fly = max(over, up) + hold + 1.5   # what it hangs over on the way, itself left out
            try:
                yaw, lean = hand.ways([(*g["arm"][:2], th.above() + 1, off), (*g["arm"][:2], hold, off), (*g["arm"][:2], fly, off)], yaws=two, leans=UPRIGHT); yaw2, lean2 = hand.ways([(*B, fly, th.width / 2), (*B, up + hold + hand.CLEAR, th.width / 2)], yaw); s = g; break
            except hand.Stop as e:
                why = f"too far for the {arm} hand" if "out of reach" in str(e) else e
        if s is None:
            raise hand.Stop(f"what is at {a}: {why}")
        print(f"{a}: {s['wide']} wide, {t['top']:.1f} high, at {np.round(s['arm'], 1).tolist()} yaw {yaw:.0f} lean {lean} -> {np.round(B, 1).tolist()}, {up:.1f} up, yaw {yaw2} lean {lean2}", flush=True)
        def moved():                                       # so that the next one in the row knows
            G[cv2.dilate(t["cells"].astype(np.uint8), np.ones((7, 7), np.uint8)) > 0] = 0; G[tuple(there.T)] = up + t["top"]
        if dry:
            moved(); continue
        th.start["yaw"] = yaw; hand.leave(fly); _, seen = hand.pick(th, s["arm"][:2], hand.unit(yaw), yaw, wide, lean); t1 = time.time(); hand.rise(fly, lean); u = hand.unit(yaw2); at = np.array(B) + th.width / 2 * np.array(u); hand.tip(at, 0, u, yaw2, fly, 60, f"trims=0 lean={lean2}")
        hand.lower(at, u, yaw2, up + hand.CLEAR, lean2); hand.let_go(at, u, yaw2); moved(); placed.append((b, k, up + t["top"])); print(f"  let go: gripped after {t1 - t0:.0f} s, down after {time.time() - t0:.0f} s; {seen}", flush=True)
    return placed


def stands(z, k, top):
    """Does something about `top` high stand at k (head numbers)? Only this counts as done: a hand that had lost a piece on the way reported it put down (2026-12-30)."""
    h, q, _, _ = head.table(z); near = h[np.hypot(q[..., 0] - k[0], q[..., 1] - k[1]) < 2.5]; near = near[~np.isnan(near)]; return len(near) > 50 and abs(np.percentile(near, 95) - top) < .8


# ---- a look ----

def there(p):
    """Tells head.feed every 3 s that somebody is still there."""
    while p.poll() is None:
        try:
            p.stdin.write(b"."); p.stdin.flush()
        except (OSError, ValueError):
            return
        time.sleep(3)


def feed():
    """The line to the depth camera, opened once."""
    global _feed
    with _opening:
        if _feed is None or _feed.poll() is not None:
            _feed = subprocess.Popen([SSH, "-o", "ServerAliveInterval=5", "pi", "so101/venv/bin/python so101/repo/tools/llm/head.py feed cart_arm"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); atexit.register(_feed.kill); threading.Thread(target=there, args=(_feed,), daemon=True).start()
    return _feed


def shots():
    """Colour and depth of the head camera now. Depth comes over ssh from the Pi (head.feed)."""
    import arm; jpg = arm.ask("frame/head", timeout=5)
    for last in (0, 0, 1):                                 # Wi-Fi drops packets now and then
        p = feed(); late = threading.Timer(12, p.kill); late.start()
        try:
            p.stdin.write(b"\n"); p.stdin.flush(); raw = p.stdout.read(int.from_bytes(p.stdout.read(4), "big")); raw = zlib.decompress(raw); break
        except (OSError, zlib.error):
            p.kill(); p.wait()
            if last:
                raise RuntimeError("no depth picture from the Pi")
        finally:
            late.cancel()
    z = np.frombuffer(raw, np.uint16).reshape(head.H, head.W) / 10.
    return cv2.imdecode(np.frombuffer(jpg, np.uint8), 1), np.where(z > 0, z, np.nan)


def look(arm, im, z):
    """(numbered picture, [(line, thing)]) with places in the arm's numbers."""
    T, field = things(im, z); c = head.match(ROBOT[arm]); head.same(c, field["up"], field["tilt"]); v = im.copy(); out = []; N, x, y, A = plane(z)
    for n, t in enumerate(T, 1):
        col = tuple(int(k) for k in cv2.applyColorMap(np.uint8([[n * 47 % 256]]), cv2.COLORMAP_HSV)[0, 0]); cv2.drawContours(v, cv2.findContours(t["mask"].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], -1, col, 2)
        k = np.argwhere(t["cells"]) * CELL + field["lo"]; (cx, cy), wh, _ = cv2.minAreaRect(k.astype(np.float32)); t["grips"] = grips(t, field); X, Y = head.to_arm((cx, cy), c)
        for i, g in enumerate(t["grips"][:1]):
            d = np.radians(g["jaw"]); d = np.array([np.cos(d), np.sin(d)]); f = np.array([-d[1], d[0]])
            for s in (-1, 1):
                e = [g["at"] + s * d * (g["wide"] / 2 + .3) + o * f * PAD for o in (-1, 1)]; a, b = lens(np.array([A + p[0] * x + p[1] * y + g["ends"] * N for p in e])); cv2.line(v, *(tuple(int(q) for q in p) for p in (a, b)), (255, 0, 255), 4)
            g["arm"] = [round(q, 1) for q in head.to_arm(g["at"], c)] + [round((g["jaw"] + c["turn"]) % 180)]
        _, _, _, (px, py) = cv2.minMaxLoc(cv2.distanceTransform(np.pad(t["mask"].astype(np.uint8), 1), cv2.DIST_L2, 3)); [cv2.putText(v, str(n), (px - 10, py + 8), 0, .8, c_, w) for c_, w in (((0, 0, 0), 5), ((255, 255, 255), 2))]
        g = t["grips"][0] if t["grips"] else None
        out.append((f"{n}: at {X:.1f} {Y:.1f}, {max(wh):.1f} x {min(wh):.1f}, {t['top']:.1f} high" + (f"; grip at {g['arm'][0]} {g['arm'][1]} yaw {g['arm'][2]}, {g['wide']} wide, finger ends {g['ends']} over the table" if g else "; no grip from above"), t))
    return v, out


def plane(z):
    """Where head.table's numbers lie in the depth camera's space: up, right, away, and the point under the camera."""
    h, q, up, _ = head.table(z); ok = np.argwhere(~np.isnan(h))[::997]; u, v = ok[:, 1], ok[:, 0]; d = z[v, u]; P = np.c_[(u - head.W / 2) * d / head.FX, (v - head.H / 2) * d / head.FY, d]
    S = np.linalg.lstsq(np.c_[q[v, u], h[v, u], np.ones(len(d))], P, rcond=None)[0]; return S[2], S[0], S[1], S[3]


if __name__ == "__main__":
    arm, out, *saved = [*sys.argv[1:], str(HERE.parents[1] / "figures/llm/eyes.jpg")][:4] if len(sys.argv) < 3 else sys.argv[1:]
    jobs = [(re.findall(r"\d+", k), k.startswith("try")) for k in saved if " to " in k]; im, z = (cv2.imread(saved[0]), np.load(saved[1])) if saved and not jobs else shots()
    if jobs:
        import hand
        placed = []
        try:
            carry(arm, im, z, [((int(a[0]), int(a[1])), (int(a[2]), int(a[3]))) for a, _ in jobs], jobs[0][1], placed)
            if not jobs[0][1]:
                hand.home()
        except hand.Stop as e:
            print("STOP", e)
        im, z = shots(); [print(f"{b}: {'STANDS THERE' if stands(z, k, top) else 'NOT THERE'}") for b, k, top in placed]
    sam(); t = time.time(); v, L = look(arm, im, z); cv2.imwrite(out, v); print("\n".join(k for k, _ in L)); print(f"{time.time() - t:.1f} s")
