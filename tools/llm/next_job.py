r"""Deterministic next-job decider for SO-101 continuous optimization.

    .venv-win\Scripts\python.exe tools\llm\next_job.py
    .venv-win\Scripts\python.exe tools\llm\next_job.py --no-snap
    .venv-win\Scripts\python.exe tools\llm\next_job.py --strict

Read-only: never moves the arm or calls an LLM. Returns JSON describing the single
next runnable action based on preflight, seen.json, findings.jsonl, and events.jsonl.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE)]
import ledger  # noqa: E402
import preflight  # noqa: E402

LOCK = HERE / "tool.lock"
SEEN = ROOT / "figures" / "llm" / "seen.json"
FINDINGS = ROOT / "figures" / "llm" / "review" / "findings.jsonl"


def _state():
    req = urllib.request.Request("http://127.0.0.1:8765/state", b"{}", method="POST")
    return json.loads(urllib.request.urlopen(req, timeout=3).read())


def _open_findings():
    if not FINDINGS.exists():
        return []
    out = []
    for line in FINDINGS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            d = json.loads(line)
            if d.get("status") == "open":
                out.append(d.get("id"))
        except ValueError:
            continue
    return [x for x in out if x]


def _recent_events():
    try:
        rows = list(ledger.read(("skill", "task_end")))
    except Exception:
        return [], 0
    non_trivial = [r for r in rows if r.get("kind") == "skill" and str(r.get("cmd", "")).split(" ")[0] not in ("look", "state", "home")]
    fails = 0
    for r in reversed(non_trivial[-10:]):
        if r.get("ok") is False:
            fails += 1
        elif r.get("ok") is True:
            break
    return rows, fails


def _top_issue():
    try:
        import board
        for p in board.problems():
            if p.get("tier") in ("大", "中") and not any(k in p.get("status", "") for k in ("已修", "搁置", "不修", "硬件")):
                return p.get("title", "")
    except Exception:
        pass
    return ""


def _pick_demo(rows):
    last_ok = {"all_in": 0.0, "demo2": 0.0, "stack4": 0.0}
    for r in rows:
        if r.get("ok") is not True:
            continue
        cmd = str(r.get("cmd", ""))
        t = float(r.get("t", 0) or 0)
        if "all_in" in cmd or ("bowl" in cmd and "move " in cmd):
            last_ok["all_in"] = max(last_ok["all_in"], t)
        elif "all_out" in cmd or ("table" in cmd and "move " in cmd):
            last_ok["demo2"] = max(last_ok["demo2"], t)
        elif cmd.startswith("stack "):
            last_ok["stack4"] = max(last_ok["stack4"], t)
    oldest = min(last_ok, key=last_ok.get)
    cmds = {
        "all_in": '.\\bot.ps1 all_in',
        "demo2": 'robot.py "take all cubes out of the bowl in colour order (red, yellow, green, blue, purple, pink) and place them on the table"',
        "stack4": 'robot.py "stack four cubes into a tower in the bowl"',
    }
    return oldest, cmds[oldest]


def decide(snap=True):
    ts = int(time.time())
    vis, cov, age_s = [], [], None
    if SEEN.exists():
        try:
            d = json.loads(SEEN.read_text(encoding="utf-8"))
            vis = sorted(d.get("cubes", {}).keys())
            cov = sorted(d.get("covered", {}).keys())
            age_s = round(time.time() - float(d.get("t", 0) or 0))
        except (OSError, ValueError):
            pass
    usable = sorted(set(vis) | set(cov))
    cubes = {"visible": vis, "covered": cov, "usable": len(usable), "age_s": age_s}
    open_f = _open_findings()
    rows, cons_fails = _recent_events()
    top = _top_issue()

    base = {
        "cubes": cubes,
        "temp_max": None,
        "cooling": False,
        "open_findings": open_f,
        "consecutive_fails": cons_fails,
        "top_issue": top,
        "ts": ts,
    }

    if LOCK.exists() and (time.time() - LOCK.stat().st_mtime) < 600:
        return {**base, "action": "wait", "reason": "busy", "cmd": None, "detail": "tool.lock active (<600s)"}

    try:
        st = _state()
    except OSError:
        return {**base, "action": "blocked", "reason": "hardware", "cmd": None, "detail": "arm_server unreachable"}

    temp = st.get("temp") or []
    base["temp_max"] = max(temp) if temp else None
    base["cooling"] = bool(st.get("cooling"))

    if st.get("frozen"):
        return {**base, "action": "blocked", "reason": "hardware", "cmd": None, "detail": f"arm frozen: {st.get('event')}"}
    if len(temp) != 6 or any(t is None or t <= 0 for t in temp):
        return {**base, "action": "blocked", "reason": "hardware", "cmd": None, "detail": f"bad motor temp read: {temp}"}
    if base["cooling"] or (base["temp_max"] is not None and base["temp_max"] >= preflight.WARM):
        return {**base, "action": "cooldown", "reason": "thermal", "cmd": ".\\bot.ps1 home",
                "detail": f"motor hot ({base['temp_max']} C), park and cool to <40 C"}

    if snap:
        pf = preflight.check()
        if not pf.get("ok"):
            return {**base, "action": "blocked", "reason": "hardware", "cmd": None,
                    "detail": "; ".join(pf.get("problems", []))}

    if cons_fails >= 3:
        return {**base, "action": "blocked", "reason": "circuit_breaker", "cmd": None,
                "detail": f"{cons_fails} consecutive failed skills; inspect before continuing"}

    if open_f:
        fid = open_f[0]
        return {**base, "action": "answer_review", "reason": "open_review",
                "cmd": f'python tools/llm/review.py answer {fid} accepted|rejected "..."',
                "detail": f"{len(open_f)} open review finding(s): {', '.join(open_f[:5])}"}

    if age_s is None or age_s > 900:
        return {**base, "action": "run_task", "reason": "stale_scene", "cmd": ".\\bot.ps1 look",
                "detail": "scene cache missing or >15 min old"}

    if len(usable) >= 4:
        name, cmd = _pick_demo(rows)
        return {**base, "action": "run_task", "reason": "demo_cycle", "cmd": cmd,
                "detail": f"{len(usable)} usable cubes; least-recently-succeeded demo: {name}"}

    return {**base, "action": "blocked", "reason": "insufficient_cubes", "cmd": None,
            "detail": f"only {len(usable)} usable cube(s) in seen.json (<4)"}


def main():
    args = sys.argv[1:]
    res = decide(snap="--no-snap" not in args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if "--strict" in args:
        code = {"run_task": 0, "answer_review": 3}.get(res["action"], 2)
        sys.exit(code)


if __name__ == "__main__":
    main()
