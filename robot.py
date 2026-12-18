r"""Tell the arm what to do in plain words; a language model works out the steps.

    .venv-win\Scripts\python.exe robot.py 把红色和蓝色的拿出来
    .venv-win\Scripts\python.exe robot.py "stack the green cube on the blue one"
    .venv-win\Scripts\python.exe robot.py --model claude-sonnet-5-5 把所有方块放进碗里

The model (Claude, through the `claude` command line, already logged in) gets
only the skills in tools/llm/tool.py, called as ./bot. It looks, acts one skill at
a time, reads what each one reports, and retries or works around failures.
tools/llm/arm_server.py must be running. Each run is logged in figures/llm/brain/.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools" / "llm"))
import ledger  # noqa: E402
import preflight  # noqa: E402
LOG = ROOT / "figures" / "llm" / "brain"

RULES = """You control a small robot arm (SO-101) on a desk, through one command: .\\bot.ps1 (PowerShell)
There is a black bowl, the table to its right, and six cubes: red, yellow, green, blue, purple, pink.

.\\bot.ps1 look               what is where. JSON: each colour's place (bowl or table), x, y in cm, and
                            "level" if it sits on other cubes (1 = on one cube). Cubes hidden under
                            others are not listed. Also writes figures/llm/look.jpg.
.\\bot.ps1 move COLOUR table     onto the table (from the bowl, or off the top of a stack)
.\\bot.ps1 move COLOUR bowl      into the bowl
.\\bot.ps1 move COLOUR on:OTHER  on top of OTHER. COLOUR must be on the table first. Towers are built in the bowl: if OTHER is on the table it is carried into the bowl first.
.\\bot.ps1 move COLOUR at:X,Y    onto that spot (cm); in the bowl it is squared to the arm
.\\bot.ps1 stack A,B,C,D         a tower in the bowl, A at the bottom, the tested way (clears the bowl,
                            base at 23.5,10, then one layer at a time). Use it for any tower.
.\\bot.ps1 stack N               a tower of N cubes the program picks (the easiest ones)
.\\bot.ps1 spread                push the cubes in the bowl apart (helps when they are packed)
.\\bot.ps1 home                  park the arm

Every command prints JSON: {"ok": ..., "said": ..., "seconds": ..., "scene": {...}}, and "covered": {"green": "under purple"} for cubes not seen because one stands on them (they are there; do not report them lost). Each takes 20-120 s.

How to work:
- Before your first command, write one line that starts with GOAL: and says the end state you will
  aim for, in terms of where each cube should be (e.g. "GOAL: red in the bowl; the others where they are").
- Commands are slow. Always give the PowerShell tool a timeout of 600000 ms and never run a command in
  the background; wait for its result.
- Start with .\\bot.ps1 look. Run one command at a time and read its result before the next.
- To build a tower, use one stack command. If the colours are not given ("叠四个", "any four"), write
  the number only, e.g. .\\bot.ps1 stack 4: the program picks the easiest cubes. Do not choose colours yourself.
  If it stops partway, read "said", fix that one thing with move, and go on layer by layer with move X on:Y.
- A cube can only be taken from the top of a stack. To reach one underneath, move the ones above it
  to the table first.
- If a command fails, read "said". Try once more, or another way (spread, or move a neighbour away).
  Do not repeat the same failing command more than twice.
- If the instruction can be read more than one way (e.g. "put pink on blue red"), do the most likely
  reading and say in your final paragraph how you understood it.
- Use at most 20 commands. If the task cannot be done, stop and say why.
- Do not use any other command or tool, except Read on figures/llm/look.jpg when you are unsure.
- Finish with one short paragraph in the user's language: what you did, whether it worked, and what
  is where now."""


def _run_claude(task, model, rules, env, log, tell, t0):
    cmd = [shutil.which("claude") or "claude", "-p", task, "--model", model, "--system-prompt-file", str(rules),
           "--tools", "PowerShell,Read", "--allowedTools", "PowerShell(.\\bot.ps1:*)", "Read(figures/llm/look.jpg)",
           "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
           "--output-format", "stream-json", "--verbose"]
    goal, res, calls, quota_hit = None, {}, [], False
    p = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8")
    for line in p.stdout:
        log.write(line)
        try:
            m = json.loads(line)
        except ValueError:
            continue
        for b in (m.get("message") or {}).get("content", []) if isinstance(m.get("message"), dict) else []:
            if b.get("type") == "text" and b.get("text", "").strip():
                tell(said=b["text"].strip().splitlines()[0][:160])
            if b.get("type") == "text" and goal is None and "GOAL:" in b.get("text", ""):
                goal = b["text"].split("GOAL:", 1)[1].strip().splitlines()[0].strip()
                print(f"  goal: {goal}", flush=True); tell(goal=goal)
            if b.get("type") == "tool_use":
                what = b["input"].get("command") or b["input"].get("file_path"); calls.append(what)
                print(f"  {time.time() - t0:6.0f}s  > {what}", flush=True); tell(state="command", last=what, n=len(calls))
            elif b.get("type") == "tool_result":
                c = b.get("content"); c = c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)
                print(f"           {c[:220]}", flush=True)
        if m.get("type") == "result":
            res = m
            txt = str(m.get("result") or "")
            if any(k in txt.lower() for k in ("limit", "usage credits", "rate_limit", "quota")):
                quota_hit = True
            print(f"\n{txt}\n\n{time.time() - t0:.0f} s, {len(calls)} commands, "
                  f"model time {m.get('duration_api_ms', 0) / 1000:.0f} s", flush=True)
    p.wait()
    return p.returncode, goal, res.get("result"), calls, (res.get("duration_api_ms") or 0) / 1000, res.get("total_cost_usd"), quota_hit


def _run_codex(task, model, env, log, tell, t0):
    codex_bin = shutil.which("codex") or "codex"
    cmd = [codex_bin, "exec", "--json", "-s", "danger-full-access", "--skip-git-repo-check"]
    if model and not model.startswith("claude"):
        cmd += ["-m", model]
    cmd += ["-"]
    prompt = RULES + f"\n\nUser instruction: {task}\n"
    goal, last_text, calls = None, "", []
    p = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True, encoding="utf-8")
    p.stdin.write(prompt); p.stdin.close()
    for line in p.stdout:
        log.write(line)
        try:
            m = json.loads(line)
        except ValueError:
            continue
        item = m.get("item") if isinstance(m.get("item"), dict) else {}
        itype = item.get("type")
        if m.get("type") == "item.completed" and itype == "agent_message":
            txt = (item.get("text") or "").strip()
            if txt:
                last_text = txt
                tell(said=txt.splitlines()[0][:160])
                if goal is None and "GOAL:" in txt:
                    goal = txt.split("GOAL:", 1)[1].strip().splitlines()[0].strip()
                    print(f"  goal: {goal}", flush=True); tell(goal=goal)
        elif m.get("type") == "item.started" and itype == "command_execution":
            what = item.get("command") or ""; calls.append(what)
            print(f"  {time.time() - t0:6.0f}s  > {what}", flush=True); tell(state="command", last=what, n=len(calls))
        elif m.get("type") == "item.completed" and itype == "command_execution":
            out = (item.get("aggregated_output") or "").strip()
            if out:
                print(f"           {out[:220]}", flush=True)
    p.wait()
    print(f"\n{last_text}\n\n{time.time() - t0:.0f} s, {len(calls)} commands (codex)", flush=True)
    return p.returncode, goal, last_text, calls, None, None


def main():
    args = [a for a in sys.argv[1:]]
    backend = os.environ.get("SO101_BRAIN", "auto").lower()
    model = None
    if "--backend" in args:
        i = args.index("--backend"); backend = args[i + 1].lower(); del args[i:i + 2]
    if "--model" in args:
        i = args.index("--model"); model = args[i + 1]; del args[i:i + 2]
    task = " ".join(args).strip()
    if not task:
        sys.exit(__doc__)
    pf = preflight.check()
    ledger.record("task_start", source="sentence", task=task, model=model or backend, preflight=pf)
    if not pf["ok"]:
        print("hardware problem, not starting:\n  " + "\n  ".join(pf["problems"]), flush=True)
        ledger.record("task_end", ok=False, seconds=pf["seconds"], said="hardware problem: " + "; ".join(pf["problems"]))
        return 2
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "ANTHROPIC_BASE_URL")}
    env["SO101_RUN"] = ledger.run_id()                    # the skills it calls log under this task
    rules = LOG / "rules.txt"; LOG.mkdir(parents=True, exist_ok=True); rules.write_text(RULES, encoding="utf-8")
    LOG.mkdir(parents=True, exist_ok=True); stamp = time.strftime("%m%d_%H%M%S"); t0 = time.time()
    live = ROOT / "figures" / "llm" / "live.json"            # what the model is doing now, for the panel

    def tell(**kw):
        try:
            d = json.loads(live.read_text(encoding="utf-8")) if live.exists() else {}
        except ValueError:
            d = {}
        d.update(kw, task=task, t0=t0, t=time.time(), pid=os.getpid())
        live.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    live.unlink(missing_ok=True); tell(state="thinking")
    use = "codex" if backend == "codex" else "claude"
    cmodel = model or ("claude-opus-5-5" if use == "claude" else "codex")
    print(f"[{use}: {cmodel}] {task}", flush=True)
    with open(LOG / f"{stamp}.jsonl", "w", encoding="utf-8") as log:
        if use == "claude":
            rc, goal, claim, calls, api_s, cost, quota_hit = _run_claude(task, cmodel, rules, env, log, tell, t0)
            if backend == "auto" and rc != 0 and len(calls) == 0 and (quota_hit or not shutil.which("claude")):
                print("[auto] Claude unavailable/quota hit, switching to Codex...", flush=True)
                rc, goal, claim, calls, api_s, cost = _run_codex(task, model, env, log, tell, t0)
        else:
            rc, goal, claim, calls, api_s, cost = _run_codex(task, model, env, log, tell, t0)
    live.unlink(missing_ok=True)
    ledger.record("task_end", ok=None, goal=goal, claim=claim, commands=calls, seconds=round(time.time() - t0),
                  model_seconds=round(api_s, 1) if api_s is not None else None, cost=cost,
                  exit=rc, transcript=f"figures/llm/brain/{stamp}.jsonl")
    return rc


if __name__ == "__main__":
    sys.exit(main())
