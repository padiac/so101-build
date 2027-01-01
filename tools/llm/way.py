"""Is the way clear? Every move of an arm is worked out to its end and checked here BEFORE the arm stirs (arm_server.py asks; nobody can forget to).

Until 2026-12-31 each skill thought of this by itself, or did not: a hand on its way home took the lid along, the box ran into the lid beside it. The owner: this check comes first, always.
As planners do it (MoveIt's planning scene): one list of what stands there, what the hand holds counts as part of the hand, and what is to be touched has to be said.

A thing: {"name", "poly": corners of a convex outline in this arm's numbers, "z": [from, to]}, cm, heights over the table. An arm: balls along its links.
"""
import numpy as np

FINGER, SPARE = 1.3, .4                                    # cm the fingers end beyond the arm's tip; room kept to everything


def balls(kin, q, held=()):
    """Centres (cm), radii, and whether each belongs to the fingers (only these may touch what is to be touched), of an arm at joints q. held: points [u, f, p, radius] of a thing in the hand."""
    T, ax = kin._frames(dict(zip(kin.joint_names, np.radians(q[:5])))); t, u, p = T[:3, 3] * 100, T[:3, 0], T[:3, 2]; f = np.cross(p, u); J = [ax[n][1] * 100 for n in ("shoulder_lift", "elbow_flex", "wrist_flex")]
    wide = np.clip((q[5] if len(q) > 5 else 0) / 6.4, 0, 9); C, R, F = [], [], []

    def rod(a, b, r, n, finger=False):                     # n: always the same number, one ball is compared with itself along the way
        for s in np.linspace(0, 1, n):
            C.append(a + s * (b - a)); R.append(r); F.append(finger)
    rod(J[0], J[1], 3., 9); rod(J[1], J[2], 3., 10); rod(J[2], t - 12 * p, 3., 6); rod(t - 12 * p, t - 8 * p, 3.3, 4); rod(t - 7 * p, t + (FINGER - .5) * p, .6, 7, True); rod(t - 7 * p, t + (FINGER - .5) * p - wide * u, .6, 9, True); rod(t - 6.5 * p + 5.3 * f, t - 6.5 * p + 5.3 * f, 2., 1)
    for a, b, c, r in held:
        C.append(t + a * u + b * f + c * p); R.append(r); F.append(False)
    return np.array(C), np.array(R), np.array(F)


def away(C, thing, floor):
    """How far points are from a thing (0 inside). floor: height of the table in this arm's numbers."""
    P = np.array(thing["poly"], float); E = np.roll(P, -1, 0) - P; d = C[:, None, :2] - P; s = np.clip((d * E).sum(2) / (E ** 2).sum(1), 0, 1); near = np.linalg.norm(d - s[..., None] * E, axis=2).min(1)
    side = d[..., 1] * E[:, 0] - d[..., 0] * E[:, 1]; near[(side >= 0).all(1) | (side <= 0).all(1)] = 0; z = C[:, 2] - floor; return np.hypot(near, np.maximum(0, np.maximum(thing["z"][0] - z, z - thing["z"][1])))


def hits(kin, Q, things, floor, touch=(), held=(), other=None):
    """What an arm going through joints Q would run into, or None. What it is already at does not hold it: it may not come nearer than it is. other: (centres, radii) of the other arm."""
    Q = [np.asarray(q, float) for q in Q]; path = [Q[0]]
    for a, b in zip(Q, Q[1:]):
        path += [a + s * (b - a) for s in np.linspace(0, 1, int(np.ceil(np.abs(b - a)[:5].max() / 4)) + 1)[1:]]
    first = {}
    for q in path:
        C, R, F = balls(kin, q, held)
        for k, t in enumerate(things):
            room = away(C, t, floor) - R - SPARE
            if t["name"] in touch:
                room = np.where(F, 9., room)
            at = first.setdefault(k, np.minimum(room, 0)); i = int((room - at).argmin())
            if room[i] < at[i] - .4:
                return f"the {t['name']} ({'fingers' if F[i] else 'what it holds' if i >= len(R) - len(held) else 'arm or wrist camera'}, {C[i].round(0).tolist()})"
        if other is not None and "hand" not in touch:
            room = (np.linalg.norm(C[:, None] - other[0][None], axis=2) - other[1]).min(1) - R; at = first.setdefault("hand", np.minimum(room, 0))
            if (room < at - .4).any():
                return "the other arm"
    return None
