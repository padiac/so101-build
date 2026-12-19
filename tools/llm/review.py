r"""Two other agents keep the worker honest: a judge (reviewer.md) and a scout (scout.md). Neither moves the arm.

    python tools\llm\review.py                      the judge: what was the last day worth, what should stop (daily)
    python tools\llm\review.py scout                the scout: one new experiment from outside (twice a week)
    python tools\llm\review.py open                 findings not closed, and proposals waiting for the owner
    python tools\llm\review.py claim F49 "commit abc1234, runs 1219_..."     the worker says it is done, with the evidence
    python tools\llm\review.py dispute F49 "why"    the worker disagrees; the judge decides
    python tools\llm\review.py decide E3 "做"        what the owner said about a proposal (only the owner's own words)

Until 2026-12-18 the worker answered the findings about itself: 48 findings, 45 "accepted", 24 of them closed within one
minute, about 13 with an effect one can see; and nobody looked outside unless the owner asked (docs/review/
2026-12-18-value-audit.md). So only the judge closes a finding, "later" keeps it open, and the scout is a separate agent.
Findings and reports are in docs/review, in git, so that every PC and every agent sees them; proposals are the table in
NEXT.md.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "docs" / "review"
FINDINGS = OUT / "findings.jsonl"
NEXT = ROOT / "NEXT.md"
END = "<!-- proposals:end -->"
PY = sys.executable
OPEN = ("open", "claimed", "disputed")
MAX_WAITING = 5         # more proposals than this waiting for the owner is a pile, not a choice
DIRECTIONS = ["家里和书桌上省事的活：谁真的反复在用便宜机械臂，用来干什么", "能 3D 打印的工具、夹具、手指：让不准的手臂也能做成",
              "工作台和小实验室：测试、拍照、称量、分拣、递东西", "别人最近的真机实验：哪种做法带来大提升，这台机器几天内能照做",
              "和人一起用：一个人两只手都占着、或行动不便时，它能帮什么", "手臂不在场时自己练：自动复位、自动判断成败、夜里能做什么"]


def findings():
    if not FINDINGS.exists():
        return []
    return [json.loads(l) for l in FINDINGS.read_text(encoding="utf-8").splitlines() if l.strip()]


def save(fs):
    OUT.mkdir(parents=True, exist_ok=True)
    FINDINGS.write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in fs), encoding="utf-8")


def proposals():
    """Rows of the table in NEXT.md: (id, title, the owner's decision)."""
    rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in NEXT.read_text(encoding="utf-8").splitlines()
            if re.match(r"\| E\d+ \|", l)]
    return [(r[0], r[1], r[-1]) for r in rows]


def add_proposal(p):
    text = NEXT.read_text(encoding="utf-8"); n = max([int(i[1:]) for i, _, _ in proposals()] + [0]) + 1
    cell = lambda k: " ".join(str(p.get(k, "")).split()).replace("|", "∣")
    row = f"| E{n} | {cell('title')} | {cell('use')} | {cell('first_evening')} | {cell('stop_if')} | {cell('cost')} | {cell('evidence')} | 等主人 |\n"
    assert text.count(END) == 1, "NEXT.md has lost its proposals:end marker"
    NEXT.write_text(text.replace(END, row + END), encoding="utf-8"); return f"E{n}"


def ask(system, prompt, brief, tools, allowed, timeout=2400):
    """One separate model call, read-only. The brief goes through stdin: cmd.exe cuts arguments at a line break."""
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "ANTHROPIC_BASE_URL")}
    cmd = [shutil.which("claude") or "claude", "-p", prompt, "--model", "claude-opus-5-5", "--system-prompt-file", str(HERE / system),
           "--tools", tools, "--allowedTools", *allowed, "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence"]
    p = subprocess.run(cmd, cwd=ROOT, env=env, input=brief, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    text = p.stdout.strip()
    try:
        return json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        raw = ROOT / "figures" / "llm" / "review"; raw.mkdir(parents=True, exist_ok=True)
        raw = raw / f"{time.strftime('%Y%m%d_%H%M')}_{system[:-3]}_raw.txt"; raw.write_text(text + "\n" + p.stderr, encoding="utf-8")
        print(f"{system}: no JSON back, nothing changed, see {raw}\n{text[:300]}"); sys.exit(2)


def need(items):
    board = [PY, "tools/llm/board.py"]
    subprocess.run(board + ["done-need", "复盘："], cwd=ROOT, capture_output=True)     # only the latest asks
    for q in items:
        subprocess.run(board + ["need", f"复盘：{q}"], cwd=ROOT, capture_output=True)


def review(hours=24):
    att = subprocess.run([PY, "tools/llm/attempts.py", "--hours", str(hours), "--json"], cwd=ROOT,        # also rebuilds the database
                         capture_output=True, text=True, encoding="utf-8").stdout
    try:
        att = json.loads(att.strip().splitlines()[-1])
    except (ValueError, IndexError):
        att = {"error": "attempts.py gave nothing: no ledger on this PC?"}
    for k in ("clusters", "first_try_clusters", "grab_clusters"):
        att[k] = att.get(k, [])[:6]
    log = subprocess.run(["git", "log", f"--since={int(hours)} hours ago", "--pretty=%h %ad %s", "--date=format:%m-%d %H:%M"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout
    live = [f for f in findings() if f["status"] in OPEN]
    res = ask("reviewer.md", "Judge the brief on stdin. Investigate first; then answer with the JSON object only.",
              f"# NEXT.md\n{NEXT.read_text(encoding='utf-8')}\n\n# Findings not closed (judge the claimed and disputed ones)\n"
              f"{json.dumps(live, ensure_ascii=False, indent=0)}\n\n# Attempts, last {hours} h\n{json.dumps(att, ensure_ascii=False, indent=0)}\n\n"
              f"# Commits, last {hours} h\n{log}\n\n# ISSUES.md\n{(ROOT / 'ISSUES.md').read_text(encoding='utf-8')}",
              "PowerShell,Read,Grep,Glob",
              ["PowerShell(.venv-win\\Scripts\\python.exe tools\\llm\\query.py:*)", "Read", "Grep", "Glob"])
    now = time.strftime("%Y-%m-%d %H:%M"); fs = findings(); done = {j.get("id"): j for j in res.get("judgements", [])}
    for f in fs:
        j = done.get(f["id"])
        if j and f["status"] in ("claimed", "disputed"):   # no_effect and not_done go back to the worker
            f["status"] = {"effective": "effective", "dropped": "dropped"}.get(j.get("verdict"), "open")
            f["judged"] = f"{now} {j.get('verdict')}: {j.get('why', '')}"
    n = max([int(f["id"][1:]) for f in fs] + [0]); new = []
    for i, f in enumerate(res.get("findings", [])[:2]):
        new.append({"id": f"F{n + i + 1}", "t": now, "status": "open", **f})
    save(fs + new)
    md = [f"# 评估 {now}（最近 {hours:g} 小时）", "", res.get("verdict", ""), "", f"- **这段时间换来了什么：** {res.get('bought', '')}",
          f"- **该停的：** {res.get('stop') or '没有'}", ""]
    md += ["## 查过的旧意见", *[f"- {j.get('id')} {j.get('verdict')}：{j.get('why')}" for j in done.values()], ""] if done else []
    for f in new:
        md += [f"## {f['id']} {f.get('title')}", f"- 值在哪：{f.get('worth')}", f"- 证据：{f.get('evidence')}", f"- 做什么：{f.get('action')}",
               f"- 怎样算成：{f.get('done_when')}；预算：{f.get('budget')}", ""]
    md += ["## 只有主人能定的", *[f"- {q}" for q in res.get("owner", [])[:2]]]
    rep = OUT / f"{time.strftime('%Y-%m-%d_%H%M')}-judge.md"; rep.write_text("\n".join(md) + "\n", encoding="utf-8")
    need(res.get("owner", [])[:2]); print(rep.relative_to(ROOT)); print("\n".join(md))


def scout():
    waiting = [p for p in proposals() if p[2].startswith("等主人")]
    if len(waiting) >= MAX_WAITING:
        print(f"{len(waiting)} proposals already wait for the owner: not adding to the pile"); return
    past = sorted((ROOT / "docs" / "next").glob("*-scout.md")); d = DIRECTIONS[len(past) % len(DIRECTIONS)]
    res = ask("scout.md", "Scout the direction named in the brief on stdin; then answer with the JSON object only.",
              f"# TODAY'S DIRECTION\n{d}\n\n# Date\n{time.strftime('%Y-%m-%d')}\n\n# NEXT.md\n{NEXT.read_text(encoding='utf-8')}",
              "Read,Grep,Glob,WebSearch,WebFetch", ["Read", "Grep", "Glob", "WebSearch", "WebFetch"])
    p = res.get("proposal"); eid = add_proposal(p) if p else None
    rep = ROOT / "docs" / "next" / f"{time.strftime('%Y-%m-%d_%H%M')}-scout.md"
    rep.write_text(f"# 探路 {time.strftime('%Y-%m-%d')}：{d}\n\n提案：{eid + ' ' + str(p.get('title')) if p else '这次没有值得提的'}\n\n"
                   f"{res.get('report', '')}\n\n没能核实的：{res.get('could_not_check', '')}\n", encoding="utf-8")
    print(rep.relative_to(ROOT)); print(json.dumps({"id": eid, "proposal": p}, ensure_ascii=False, indent=1))


def show_open():
    for f in findings():
        if f["status"] in OPEN:
            print(f"{f['id']} [{f['status']}] {f.get('title')} -> {f.get('action')}" + (f"  (judge: {f['judged']})" if f.get("judged") else ""))
    for i, title, d in proposals():
        if d.startswith("等主人"):
            print(f"{i} [等主人] {title}")


def main():
    a = sys.argv[1:]
    if a[:1] == ["open"]:
        return show_open()
    if a[:1] == ["scout"]:
        return scout()
    if a[:1] in (["claim"], ["dispute"]) and len(a) >= 3:
        fs = findings(); hit = [f for f in fs if f["id"] == a[1] and f["status"] in OPEN]
        if not hit:
            sys.exit(f"{a[1]}: no such open finding")
        hit[0].update(status="claimed" if a[0] == "claim" else "disputed", answer=" ".join(a[2:]), answered=time.strftime("%Y-%m-%d %H:%M"))
        return save(fs)
    if a[:1] == ["decide"] and len(a) >= 3:
        text = NEXT.read_text(encoding="utf-8"); row = next((l for l in text.splitlines() if l.startswith(f"| {a[1]} |")), None)
        if not row:
            sys.exit(f"{a[1]}: no such proposal in NEXT.md")
        new = row.rstrip().rstrip("|").rsplit("|", 1)[0] + f"| {' '.join(a[2:])}（主人 {time.strftime('%Y-%m-%d')}） |"
        return NEXT.write_text(text.replace(row, new), encoding="utf-8")
    if a and a[0] != "--hours":
        sys.exit(__doc__)
    review(float(a[1]) if a else 24)


if __name__ == "__main__":
    main()
