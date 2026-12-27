r"""Check the hardware before the arm moves: about half a second when everything is fine.

    python tools\llm\preflight.py

Checks that the arm server answers, the arm is not stopped, every motor reports a temperature
below the warning level, and both cameras give a fresh frame. A failure is a hardware problem for
a person to fix: it is written to the ledger as an alert, never as something the program learned.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import ledger  # noqa: E402

WARM = 45          # deg C; AGENTS.md: hot motors must rest from 45 C until under 40 C (server stops at 60)


def _post(path, timeout):
    req = urllib.request.Request(f"http://127.0.0.1:8765/{path}", b"{}", method="POST")
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def check():
    t0 = time.time(); problems = []; facts = {}
    try:
        s = _post("state", 3)
    except OSError:
        return _done(t0, ["the arm server is not running: open 控制台.cmd (or start tools/llm/arm_server.py)"], facts)
    facts["temp"] = s.get("temp"); facts["robot"] = s.get("robot", "desk"); facts["fake"] = bool(s.get("fake"))
    if s.get("frozen"):
        problems.append(f"the arm is stopped ({s.get('event')}): check it, then press resume in the console")
    temp = s.get("temp") or []
    if len(temp) != s.get("motors", 6) or any(t is None or t <= 0 for t in temp):
        problems.append(f"not every motor reports a temperature ({temp}): check the motor cable and power")
    elif s.get("cooling") or max(temp) >= WARM:
        problems.append(f"a motor is hot ({max(temp)} C, limit {WARM}, cool to < 40 C): let it cool for a few minutes")
    if s.get("frozen"):                                    # the server refuses everything while stopped
        return _done(t0, problems, facts)
    try:
        r = _post("snap", 20)["result"]
        if r != "ok":
            which = r.split()[0] if r.split()[0] in s.get("cameras", ("top", "wrist")) else None
            problems.append(f"{r}: check the {which} camera's USB cable" if which else f"photo failed: {r}")
    except OSError as x:
        problems.append(f"could not take a photo: {x}")
    return _done(t0, problems, facts)


def _done(t0, problems, facts):
    res = {"ok": not problems, "problems": problems, "seconds": round(time.time() - t0, 2), **facts}
    if problems and not facts.get("fake"):
        ledger.record("alert", source="preflight", problems=problems, **facts)
    return res


if __name__ == "__main__":
    r = check(); print(json.dumps(r, ensure_ascii=False)); sys.exit(0 if r["ok"] else 1)
