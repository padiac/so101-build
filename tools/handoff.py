r"""Handoff between agents (docs/handoff-protocol.md): generate the machine state into HANDOFF.md and check the file.

    python tools\handoff.py start <agent>    take over: set the header, regenerate the state, print the file
    python tools\handoff.py state            regenerate section 7 (machine state) only
    python tools\handoff.py check            verify the handoff is complete; exit 1 if not

Facts are generated here, never typed by hand; agents write only sections 1-6.
"""
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "HANDOFF.md"
SECTIONS = ["1. 目标与阶段", "2. 正在做", "3. 接下来", "4. 等主人", "5. 不要做", "6. 本次决定与主人新规矩", "7. 机器状态"]
BEGIN, END = "<!-- state:begin (tools/handoff.py) -->", "<!-- state:end -->"


def sh(*a):
    p = subprocess.run(list(a), cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    return p.stdout.strip()


def arm():
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8765/state", data=b"{}"), timeout=3).read())
        return {"server": "up", "frozen": r.get("frozen"), "event": r.get("event"), "temp": r.get("temp"), "tip_cm": r.get("tip_cm")}
    except Exception as e:
        return {"server": f"down ({type(e).__name__})"}


def jobs():
    out = []
    lock = ROOT / "tools" / "llm" / "tool.lock"
    if lock.exists() and time.time() - lock.stat().st_mtime < 600:
        out.append("arm command running: " + lock.read_text(encoding="utf-8"))
    ps = sh("powershell", "-NoProfile", "-Command",
            "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | ForEach-Object { $_.CommandLine }")
    for line in ps.splitlines():
        if re.search(r"tower_trials|robot\.py|review\.py", line):
            out.append("process: " + line.strip()[-160:])
    try:
        s = json.loads(urllib.request.urlopen("http://127.0.0.1:8770/status", timeout=3).read().decode("utf-8"))
        if s.get("busy"):
            out.append(f"console job: {s.get('title')} ({s.get('seconds')} s)")
    except Exception:
        out.append("console (ui.py, :8770) not reachable")
    return out or ["none"]


def state():
    ahead = sh("git", "rev-list", "--count", "@{u}..HEAD") or "?"
    dirty = sh("git", "status", "--short", "--untracked-files=no")
    sys.path.insert(0, str(ROOT / "tools" / "llm"))
    try:
        import board
        ag = board.agenda()
        panel = {"now": ag.get("now"), "next": ag.get("next"), "needs": [n["what"] for n in ag.get("needs", [])]}
    except Exception as e:
        panel = {"error": str(e)}
    fpath = ROOT / "docs" / "review" / "findings.jsonl"
    findings = [json.loads(l) for l in fpath.read_text(encoding="utf-8").splitlines() if l.strip()] if fpath.exists() else []
    open_f = [f"{f['id']} [{f.get('status')}] {f.get('title')}" for f in findings if f.get("status") in ("open", "claimed", "disputed")]
    lines = [BEGIN, f"生成于 {time.strftime('%Y-%m-%d %H:%M:%S')}（`python tools\\handoff.py state`，勿手改）", "",
             f"- git：分支 {sh('git', 'branch', '--show-current')}；未推送提交 {ahead}；未提交改动："
             + ("无" if not dirty else dirty.replace(chr(10), "; ")),
             "- 最近提交：", *[f"  - {l}" for l in sh("git", "log", "-5", "--pretty=%h %ad %s", "--date=format:%m-%d %H:%M").splitlines()],
             f"- 手臂：{json.dumps(arm(), ensure_ascii=False)}",
             "- 运行中：", *[f"  - {j}" for j in jobs()],
             f"- 面板：{json.dumps(panel, ensure_ascii=False)}",
             f"- 没关掉的评估意见（{len(open_f)} 条，`python tools\\llm\\review.py open`）：",
             *[f"  - {f}" for f in open_f[:20]], END]
    text = FILE.read_text(encoding="utf-8")
    block = "\n".join(lines)
    text = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), lambda m: block, text, flags=re.S) if BEGIN in text \
        else text.rstrip() + "\n\n## 7. 机器状态\n\n" + block + "\n"
    FILE.write_text(text, encoding="utf-8")
    return block


def sections(text):
    parts = re.split(r"^## ", text, flags=re.M)
    return {p.split("\n", 1)[0].strip(): (p.split("\n", 1)[1] if "\n" in p else "").strip() for p in parts[1:]}


def check():
    text = FILE.read_text(encoding="utf-8"); bad = []
    sec = sections(text)
    for s in SECTIONS:
        if s not in sec:
            bad.append(f"missing section: {s}")
        elif not sec[s] or sec[s] in ("TODO", "待填"):
            bad.append(f"empty section: {s}")
    m = re.search(r"当前接手者：\s*(\S+)", text)
    if not m or m.group(1) in ("?", "待定"):
        bad.append("header: no current agent (当前接手者：...)")
    g = re.search(r"生成于 (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", text)
    if not g or time.time() - time.mktime(time.strptime(g.group(1), "%Y-%m-%d %H:%M:%S")) > 1800:
        bad.append("section 7 older than 30 minutes: run `python tools\\handoff.py state`")
    if sh("git", "status", "--short", "--untracked-files=no"):
        bad.append("uncommitted changes to tracked files")
    if (sh("git", "rev-list", "--count", "@{u}..HEAD") or "0") != "0":
        bad.append("commits not pushed")
    running = [j for j in jobs() if j != "none" and not j.startswith("console (ui.py")]
    if running and "运行中" not in sec.get("2. 正在做", ""):
        bad.append("a job is running but section 2 does not say so (write 运行中: ...): " + "; ".join(running))
    a = arm()
    if a.get("frozen"):
        bad.append(f"arm is frozen: {a.get('event')}")
    if a.get("temp") and max(a["temp"]) >= 45 and "休息" not in sec.get("2. 正在做", ""):
        bad.append(f"motors hot {a['temp']} and section 2 does not say the arm is resting")
    for rule in re.findall(r"「([^」]{4,})」\s*→\s*`([^`]+)`", sec.get("6. 本次决定与主人新规矩", "")):
        p = ROOT / rule[1]
        if not p.exists() or rule[0] not in p.read_text(encoding="utf-8", errors="ignore"):
            bad.append(f"section 6 says 「{rule[0]}」 is in {rule[1]}, but it is not there")
    print("HANDOFF CHECK: " + ("PASS" if not bad else "FAIL"))
    for b in bad:
        print("  - " + b)
    return not bad


def main():
    a = sys.argv[1:] or ["check"]
    if a[0] == "start":
        who = a[1] if len(a) > 1 else "?"
        text = FILE.read_text(encoding="utf-8")
        text = re.sub(r"当前接手者：.*", f"当前接手者：{who}（{time.strftime('%Y-%m-%d %H:%M')} 接手）", text, count=1)
        FILE.write_text(text, encoding="utf-8"); state()
        print(FILE.read_text(encoding="utf-8"))
    elif a[0] == "state":
        print(state())
    elif a[0] == "check":
        sys.exit(0 if check() else 1)


if __name__ == "__main__":
    main()
