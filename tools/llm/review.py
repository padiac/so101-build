r"""An independent review of the work: another Claude, with its own rules (reviewer.md), looks at the data and
the problem list and says what is big, what is small, where the worker is digging too long, what to cut.

    python tools\llm\review.py                  review now (about a minute; does not move the arm)
    python tools\llm\review.py open             the findings not yet answered
    python tools\llm\review.py answer F12 accepted "P15 opened: ..."     (or rejected "why")

The worker (Claude Code) kept going deeper into one problem: a whole day on four-high towers while the owner
saw at a glance cubes put against the bowl's rim, a cable in the gripper, a demo on an untested code path
(2026-12-17). The owner: the review must come from someone else, and every attempt is a lesson. So the review
is a separate model call that sees only the data, and every finding stays open until the worker answers it
(CLAUDE.md). Reports go to figures/llm/review/; findings to figures/llm/review/findings.jsonl; the owner gets
at most three items on the panel.
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "figures" / "llm" / "review"
FINDINGS = OUT / "findings.jsonl"
PY = sys.executable


def findings():
    if not FINDINGS.exists():
        return []
    return [json.loads(l) for l in FINDINGS.read_text(encoding="utf-8").splitlines() if l.strip()]


def save(fs):
    OUT.mkdir(parents=True, exist_ok=True)
    FINDINGS.write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in fs), encoding="utf-8")


def brief(hours):
    att = subprocess.run([PY, "tools/llm/attempts.py", "--hours", str(hours), "--json"], cwd=ROOT,   # also rebuilds the database
                         capture_output=True, text=True, encoding="utf-8").stdout
    try:
        att = json.loads(att.strip().splitlines()[-1])
    except (ValueError, IndexError):
        att = {"error": "attempts.py gave nothing"}
    for k in ("clusters", "first_try_clusters", "grab_clusters"):
        att[k] = att.get(k, [])[:10]
    log = subprocess.run(["git", "log", f"--since={int(hours)} hours ago", "--pretty=%h %ad %s", "--date=format:%m-%d %H:%M"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout
    problems = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
    old = [f for f in findings()][-16:]
    return (f"# ISSUES.md\n{problems}\n\n# Earlier findings and the worker's answers (latest 16)\n"
            f"{json.dumps(old, ensure_ascii=False, indent=0)}\n\n"
            f"# Every grasp and put, last {hours} h: summary and failure clusters (tools/llm/attempts.py)\n"
            f"{json.dumps(att, ensure_ascii=False, indent=0)}\n\n# Commits, last {hours} h\n{log}")


def review(hours=24):
    OUT.mkdir(parents=True, exist_ok=True); stamp = time.strftime("%Y%m%d_%H%M")
    (OUT / f"{stamp}_brief.md").write_text(brief(hours), encoding="utf-8")
    import os
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "ANTHROPIC_BASE_URL")}
    # The brief travels in a file and through stdin: cmd.exe cuts arguments at a line break (robot.py).
    # It investigates on its own (owner: fixed statistics find nothing; an agent must dig through the data):
    # read-only SQL on the attempts database, the step photos and the code. It cannot run anything else.
    cmd = [shutil.which("claude") or "claude", "-p",
           "Review the brief on stdin. Investigate with the database, photos and code first; then answer with the JSON object only.",
           "--model", "claude-opus-5-5", "--system-prompt-file", str(ROOT / "tools" / "llm" / "reviewer.md"),
           "--tools", "PowerShell,Read,Grep,Glob",
           "--allowedTools", "PowerShell(.venv-win\\Scripts\\python.exe tools\\llm\\query.py:*)", "Read", "Grep", "Glob",
           "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence"]
    p = subprocess.run(cmd, cwd=ROOT, env=env, input=(OUT / f"{stamp}_brief.md").read_text(encoding="utf-8"),
                       capture_output=True, text=True, encoding="utf-8", timeout=2400)
    text = p.stdout.strip()
    try:
        res = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        (OUT / f"{stamp}_raw.txt").write_text(text + "\n" + p.stderr, encoding="utf-8")
        subprocess.run([PY, "tools/llm/board.py", "need", f"复盘失败：见 figures/llm/review/{stamp}_raw.txt"], cwd=ROOT, capture_output=True)
        print("review: no JSON back, see", OUT / f"{stamp}_raw.txt"); sys.exit(2)
    fs = findings(); n = len(fs)
    for i, f in enumerate(res.get("findings", [])):
        fs.append({"id": f"F{n + i + 1}", "t": time.strftime("%Y-%m-%d %H:%M"), "status": "open", **f})
    save(fs)
    md = [f"# 复盘 {time.strftime('%Y-%m-%d %H:%M')}（独立复盘，最近 {hours} 小时）", "", res.get("verdict", ""), ""]
    for f in fs[n:]:
        md += [f"## {f['id']} [{f.get('size')}] {f.get('title')}", f"- 证据：{f.get('evidence')}",
               f"- 对应问题：{f.get('problem')}；类别：{f.get('kind')}", f"- 建议：{f.get('action')}", ""]
    md += ["## 可以交给子代理并行查的", *[f"- {q}" for q in res.get("subagents", [])], "",
           "## 只有主人能做的", *[f"- {q}" for q in res.get("owner", [])]]
    (OUT / f"{stamp}.md").write_text("\n".join(md), encoding="utf-8")
    board = [PY, "tools/llm/board.py"]
    subprocess.run(board + ["done-need", "复盘："], cwd=ROOT, capture_output=True)   # only the latest review's asks
    for q in res.get("owner", [])[:3]:
        subprocess.run(board + ["need", f"复盘：{q}"], cwd=ROOT, capture_output=True)
    print(f"review: {len(fs) - n} findings, report {OUT / (stamp + '.md')}")
    print(res.get("verdict", ""))
    return res


def main():
    a = sys.argv[1:]
    if a[:1] == ["open"]:
        for f in findings():
            if f["status"] == "open":
                print(f"{f['id']} [{f.get('size')}] {f.get('title')} -> {f.get('action')}")
        return
    if a[:1] == ["answer"] and len(a) >= 4:
        fs = findings()
        for f in fs:
            if f["id"] == a[1]:
                f.update(status=a[2], answer=" ".join(a[3:]), answered=time.strftime("%Y-%m-%d %H:%M"))
        save(fs); return
    review(float(a[a.index("--hours") + 1]) if "--hours" in a else 24)


if __name__ == "__main__":
    main()
