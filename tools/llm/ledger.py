r"""The arm's ledger: one append-only file of everything that ran, stamped with the code version.

    python tools\llm\ledger.py                 summary: grasps and tasks per day, with 95% intervals
    python tools\llm\ledger.py tail [N]        the last N records
    python tools\llm\ledger.py backfill        import the logs written before the ledger existed (once)
    python tools\llm\ledger.py backup          copy the ledger to the backup disk now

Records go to figures/ledger/events.jsonl (kept out of git, like all of figures/). Each line is one
JSON object: t (unix time), when (local time), kind, robot, run (the task it belongs to), ver (code
version), plus the kind's own fields. Kinds:
    task_start / task_end   one sentence given to robot.py, or one button/command line run
    skill                   one tool.py command: what was asked, ok, said, seconds, scene after
    grasp                   one pick attempt and where it ended
    preflight / alert       the hardware check before a run; alerts are hardware, never lessons
    event                   stop pressed, protection triggered
Nothing here may stop the arm: a failed write prints a warning and is dropped.
"""
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DIR = ROOT / "figures" / "ledger"
FILE = DIR / "events.jsonl"
BACKUP = Path(os.environ.get("SO101_BACKUP", r"D:\so101-backup\ledger"))
ROBOT = "so101-a"
# The code whose version matters for a result: the skills, the planner and the calibration.
WATCHED = ["tools/llm/cubes.py", "tools/llm/stack.py", "tools/llm/tool.py", "tools/llm/vision.py",
           "tools/llm/camgeom.py", "tools/llm/arm_server.py", "devices/desk.py", "robots/desk.json", "robot.py", "tools/llm/cameras.json"]
_VER = {}


def version():
    """git commit, whether the watched files differ from it, and a hash of their current contents."""
    if _VER:
        return _VER
    h = hashlib.sha256()
    for f in WATCHED:
        p = ROOT / f
        h.update(f.encode() + (p.read_bytes() if p.exists() else b"-"))
    try:
        git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=5).stdout.strip()
        commit = git("rev-parse", "--short", "HEAD")
        dirty = bool(git("status", "--porcelain", "--untracked-files=no", "--", *WATCHED[:-1]))
    except (OSError, subprocess.SubprocessError):
        commit, dirty = "?", True
    cal = ROOT / "tools/llm/cameras.json"
    _VER.update(commit=commit, dirty=dirty, code=h.hexdigest()[:12],
                calib=hashlib.sha256(cal.read_bytes()).hexdigest()[:8] if cal.exists() else None)
    return _VER


def run_id():
    """The task this process belongs to: set by whoever started it, or a new one."""
    r = os.environ.get("SO101_RUN")
    if not r:
        r = os.environ["SO101_RUN"] = time.strftime("%m%d_%H%M%S_") + uuid.uuid4().hex[:4]
    return r


def record(kind, **fields):
    try:
        e = {"t": round(time.time(), 2), "when": time.strftime("%F %T"), "kind": kind, "robot": ROBOT,
             "run": run_id(), "ver": version(), **fields}
        DIR.mkdir(parents=True, exist_ok=True)
        with open(FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(e, ensure_ascii=False, default=_plain) + "\n")
        if kind == "task_end":
            backup()
        return e
    except Exception as x:                                  # the ledger never stops the arm
        print(f"[ledger] not written: {x}", file=sys.stderr, flush=True)


def _plain(o):
    for t in ("item", "tolist"):
        if hasattr(o, t):
            return getattr(o, t)()
    return str(o)


def backup(force=False):
    """Copy the ledger to another disk, at most once every 12 hours unless forced."""
    try:
        dst = BACKUP / FILE.name
        if not FILE.exists() or not BACKUP.drive or not Path(BACKUP.drive + "\\").exists():
            return None
        if not force and dst.exists() and time.time() - dst.stat().st_mtime < 12 * 3600:
            return None
        BACKUP.mkdir(parents=True, exist_ok=True); shutil.copy2(FILE, dst)
        return dst
    except OSError as x:
        print(f"[ledger] backup failed: {x}", file=sys.stderr, flush=True)


def read(kinds=None):
    if not FILE.exists():
        return []
    out = []
    for line in FILE.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if kinds is None or e["kind"] in kinds:
            out.append(e)
    return out


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 1.0
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); s = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - s) / d, (c + s) / d


# ---------- importing what was logged before the ledger ----------

def backfill():
    if any(e.get("backfilled") for e in read()):
        sys.exit("already backfilled")
    old = {"commit": "unknown (before the ledger)", "dirty": None, "code": None, "calib": None}
    rows = []
    runs = ROOT / "figures" / "llm" / "runs.jsonl"
    for line in (runs.read_text(encoding="utf-8").splitlines() if runs.exists() else []):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        t = time.mktime(time.strptime(r["when"], "%Y-%m-%d %H:%M:%S")); run = f"old_{r.get('stamp', int(t))}"
        rows.append(dict(t=t, when=r["when"], kind="task_start", run=run, source="program", task=r.get("cmd"), brain=r.get("brain")))
        for g in r.get("log", []):
            rows.append(dict(t=t, when=r["when"], kind="grasp", run=run, color=g.get("color"), ok=bool(g.get("ok")),
                             why=g.get("why"), sec=g.get("sec"), detail={k: v for k, v in g.items() if k not in ("color", "ok", "why", "sec")}))
        rows.append(dict(t=t + (r.get("total") or 0), when=r["when"], kind="task_end", run=run, ok=not r.get("left"),
                         seconds=r.get("total"), left=r.get("left")))
    for p in sorted((ROOT / "figures" / "llm" / "brain").glob("*.jsonl")):
        res, first, goal = None, None, None
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if m.get("type") == "system" and m.get("subtype") == "init":
                first = m
            if m.get("type") == "result":
                res = m
        if not res:
            continue
        t = p.stat().st_mtime - (res.get("duration_ms") or 0) / 1000; run = f"old_brain_{p.stem}"; when = time.strftime("%F %T", time.localtime(t))
        rows.append(dict(t=t, when=when, kind="task_start", run=run, source="sentence", model=(first or {}).get("model"), task=None,
                         note="the sentence was not logged before the ledger"))
        rows.append(dict(t=t + (res.get("duration_ms") or 0) / 1000, when=when, kind="task_end", run=run, ok=None,
                         claim=res.get("result"), seconds=round((res.get("duration_ms") or 0) / 1000), model_seconds=round((res.get("duration_api_ms") or 0) / 1000, 1),
                         cost=res.get("total_cost_usd"), turns=res.get("num_turns")))
    rows.sort(key=lambda e: e["t"]); DIR.mkdir(parents=True, exist_ok=True)
    with open(FILE, "a", encoding="utf-8") as f:
        for e in rows:
            f.write(json.dumps({**e, "robot": ROBOT, "ver": old, "backfilled": True}, ensure_ascii=False) + "\n")
    print(f"imported {len(rows)} records ({sum(e['kind'] == 'grasp' for e in rows)} grasps)")


# ---------- a first summary (the progress page comes later) ----------

def summary():
    ev = read()
    if not ev:
        print("the ledger is empty"); return
    days = {}
    for e in ev:
        d = days.setdefault(e["when"][:10], {"grasp": [0, 0], "tasks": 0, "alerts": 0})
        if e["kind"] == "grasp":
            d["grasp"][0] += bool(e.get("ok")); d["grasp"][1] += 1
        elif e["kind"] == "task_start":
            d["tasks"] += 1
        elif e["kind"] == "alert":
            d["alerts"] += 1
    print(f"{'day':10s}  {'tasks':>5s}  {'grasps':>12s}  {'95% interval':>14s}  alerts")
    k = n = 0
    for day, d in sorted(days.items()):
        a, b = d["grasp"]; k += a; n += b; lo, hi = wilson(a, b)
        print(f"{day}  {d['tasks']:5d}  {a:5d} of {b:<4d}  {'' if not b else f'{lo:4.0%} - {hi:4.0%}':>14s}  {d['alerts'] or ''}")
    lo, hi = wilson(k, n); print(f"{'all':10s}  {'':5s}  {k:5d} of {n:<4d}  {f'{lo:4.0%} - {hi:4.0%}':>14s}")
    vers = {}
    for e in ev:
        if e["kind"] == "grasp" and not e.get("backfilled"):
            v = e["ver"]; key = v["commit"] + ("+" if v["dirty"] else "")
            vers.setdefault(key, [0, 0]); vers[key][0] += bool(e.get("ok")); vers[key][1] += 1
    if vers:
        print("\ngrasps by code version (+ = uncommitted changes)")
        for key, (a, b) in vers.items():
            lo, hi = wilson(a, b); print(f"  {key:12s} {a} of {b}  ({lo:.0%} - {hi:.0%})")


if __name__ == "__main__":
    a = sys.argv[1:] or ["summary"]
    if a[0] == "tail":
        for e in read()[-int(a[1] if len(a) > 1 else 15):]:
            print(json.dumps({k: v for k, v in e.items() if k not in ("ver", "robot", "t")}, ensure_ascii=False)[:300])
    elif a[0] == "backfill":
        backfill()
    elif a[0] == "backup":
        print(backup(force=True) or "no backup disk")
    else:
        summary()
