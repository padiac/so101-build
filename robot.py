r"""Tell the arm what to do in plain words; a language model works out the steps.

    .venv-win\Scripts\python.exe robot.py 把红色和蓝色的拿出来
    .venv-win\Scripts\python.exe robot.py "stack the green cube on the blue one"
    .venv-win\Scripts\python.exe robot.py --model claude-sonnet-5-5 把所有方块放进碗里

On the cart with both arms one sentence is one job: a fresh agent (.claude/agents/robot-job.md) looks, drives, uses the hands through the general
programs in tools/llm (act.py, eyes.py, step.py, reach.py, roam.py), judges the pictures and reports. The console shows what it thinks and does.

On the desk the model (Claude, through the `claude` command line, already logged in) gets
only the skills in tools/llm/tool.py (tools/llm/cart_skills.py when the server runs the cart), called as ./bot. It looks, acts one skill at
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
import cart_skills  # noqa: E402
from palette import CUBES  # noqa: E402
LOG = ROOT / "figures" / "llm" / "brain"

RULES = """You control a small robot arm (SO-101) on a desk, through one command: .\\bot.ps1 (PowerShell)
There is a black bowl, the table to its right, and six cubes (the names to use, and what they look like):
""" + "\n".join(f"  {c}: {d[2]}" for c, d in CUBES.items()) + """

.\\bot.ps1 look               what is where. JSON: each colour's place (bowl or table), x, y in cm, and
                            "level" if it sits on other cubes (1 = on one cube). Cubes hidden under
                            others are not listed. Also writes figures/llm/look.jpg.
.\\bot.ps1 move COLOUR table     onto the table (from the bowl, or off the top of a stack)
.\\bot.ps1 move COLOUR bowl      into the bowl
.\\bot.ps1 grab NAME U1 V1 U2 V2 WIDTH bowl|table|at:X,Y [HEIGHT]
                            pick up a thing that is not a cube. The program does not know what it is: you look at
                            figures/llm/look.jpg (640 x 480 pixels) and give the pixels of the two ends of its long
                            side's middle line (for a pen: tip and tail) and its WIDTH in cm across that line, at most
                            6 (the cubes are 3.9 cm wide). The fingers close across it, half way between the two pixels.
                            HEIGHT in cm only if it is much flatter or taller than it is wide (a ruler lying flat: 0.3).
.\\bot.ps1 move COLOUR on:OTHER  on top of OTHER. COLOUR must be on the table first. Towers are built in the bowl: if OTHER is on the table it is carried into the bowl first.
.\\bot.ps1 move COLOUR at:X,Y    onto that spot (cm); in the bowl it is squared to the arm
.\\bot.ps1 stack A,B,C,D         a tower in the bowl, A at the bottom, the tested way (clears the bowl,
                            base at 23.5,10, then one layer at a time). Use it for any tower.
.\\bot.ps1 stack N               a tower of N cubes the program picks (the easiest ones)
.\\bot.ps1 all_in                put all cubes from the table into the bowl in one call (use when moving all/remaining cubes into the bowl without a specific colour order)
.\\bot.ps1 all_out               take all cubes out of the bowl onto the table in one call (use when emptying the bowl without a specific colour order)
.\\bot.ps1 spread                push the cubes in the bowl apart (helps when they are packed)
.\\bot.ps1 home                  park the arm

Every command prints JSON: {"ok": ..., "said": ..., "seconds": ..., "scene": {...}}, and "covered": {"green": "under brown"} for cubes not seen because one stands on them (they are there; do not report them lost). Each takes 20-120 s.

How to work:
- Before your first command, write one line that starts with GOAL: and says the end state you will
  aim for, in terms of where each cube should be (e.g. "GOAL: red in the bowl; the others where they are").
- Commands are slow. Always give the PowerShell tool a timeout of 600000 ms and never run a command in
  the background; wait for its result.
- Start with .\\bot.ps1 look. Run one command at a time and read its result before the next.
- To build a tower, use one stack command. If the colours are not given ("叠四个", "any four"), write
  the number only, e.g. .\\bot.ps1 stack 4: the program picks the easiest cubes. Do not choose colours yourself.
  If stack fails or collapses, retry at most once as a whole stack command, then stop and report; do NOT manually run move X on:Y layer by layer.
- A cube can only be taken from the top of a stack. To reach one underneath, move the ones above it
  to the table first.
- If a command fails, read "said". Try once more, or another way (spread, or move a neighbour away).
  Do not repeat the same failing command more than twice.
- If the instruction can be read more than one way (e.g. "put peach on blue red"), do the most likely
  reading and say in your final paragraph how you understood it.
- Use at most 20 commands. If the task cannot be done, stop and say why.
- "look" lists only the cubes. For anything else, Read figures/llm/look.jpg after a look. A grab
  renews that picture by itself: Read it again to see whether the thing left its place; do not run look just to check.
- Do not use any other command or tool, except Read on figures/llm/look.jpg.
- Finish with one short paragraph in the user's language: what you did, whether it worked, and what
  is where now."""


def job_rules():
    """What the agent for one job is told: its description and the owner's experience with the hands, both without their headers."""
    return "\n\n".join((ROOT / f).read_text(encoding="utf-8").split("---", 2)[2].strip() for f in (".claude/agents/robot-job.md", ".claude/skills/robot-hands/SKILL.md"))


def main():
    args = [a for a in sys.argv[1:]]
    model = "claude-opus-5-5"
    if "--model" in args:
        i = args.index("--model"); model = args[i + 1]; del args[i:i + 2]
    task = " ".join(args).strip()
    if not task:
        sys.exit(__doc__)
    pf = preflight.check()
    if pf.get("fake"):                                    # simulated runs are not experience
        ledger.record = lambda *a, **k: None
    ledger.record("task_start", source="sentence", task=task, model=model, preflight=pf)
    if not pf["ok"]:
        print("hardware problem, not starting:\n  " + "\n  ".join(pf["problems"]), flush=True)
        ledger.record("task_end", ok=False, seconds=pf["seconds"], said="hardware problem: " + "; ".join(pf["problems"]))
        return 2
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "ANTHROPIC_BASE_URL")}
    env["SO101_RUN"] = ledger.run_id()                    # the skills it calls log under this task
    rules = LOG / "rules.txt"; LOG.mkdir(parents=True, exist_ok=True); on_cart = pf.get("robot") == "cart"
    whole = (pf.get("robot") or "").startswith("cart_arm")   # cart and arms together
    rules.write_text(job_rules() if whole else cart_skills.RULES if on_cart else RULES, encoding="utf-8")
    # A list of arguments goes through cmd.exe on Windows (claude is a .cmd): a line break in one
    # of them cut the rest off, so the rules travel in a file.
    cmd = [shutil.which("claude") or "claude", "-p", task, "--model", model, "--system-prompt-file", str(rules),
           "--tools", "PowerShell,Read", "--allowedTools", "PowerShell(.\\bot.ps1:*)",
           *(["Read(figures/llm/head.jpg)", "Read(figures/llm/around.jpg)"] if on_cart else ["Read(figures/llm/look.jpg)"]),
           "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
           "--output-format", "stream-json", "--verbose"]
    if whole:                                             # its record is kept: the console reads what it does from there (board.story)
        i = cmd.index("--tools"); cmd[i:cmd.index("--strict-mcp-config")] = ["--tools", "PowerShell,Read", "--allowedTools", *(f"PowerShell(.venv-win/Scripts/python.exe tools/llm/{n}.py:*)" for n in ("act", "eyes", "step", "reach", "roam")), "Read"]      # started like this it has no Bash on Windows
        cmd.remove("--no-session-persistence")
    LOG.mkdir(parents=True, exist_ok=True); stamp = time.strftime("%m%d_%H%M%S"); t0 = time.time(); calls = []
    goal, res = None, {}
    live = ROOT / "figures" / "llm" / "live.json"            # what the model is doing now, for the panel

    def tell(**kw):
        try:
            d = json.loads(live.read_text(encoding="utf-8")) if live.exists() else {}
        except ValueError:
            d = {}
        d.update(kw, task=task, t0=t0, t=time.time(), pid=os.getpid())
        live.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    live.unlink(missing_ok=True); tell(state="thinking")
    print(f"[{model}] {task}", flush=True)
    try:
        with open(LOG / f"{stamp}.jsonl", "w", encoding="utf-8") as log:
            p = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                                 encoding="utf-8")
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
                    print(f"\n{m.get('result')}\n\n{time.time() - t0:.0f} s, {len(calls)} commands, "
                          f"model time {m.get('duration_api_ms', 0) / 1000:.0f} s", flush=True)
            p.wait()
    finally:
        live.unlink(missing_ok=True)
        try:
            if not whole:                                 # tool.py is the desk's; on the cart the agent brings the hands home, and act.py does whatever happens
                subprocess.run([sys.executable, str(ROOT / "tools" / "llm" / "tool.py"), "home"],
                               cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        except Exception:
            pass
    ledger.record("task_end", ok=None, goal=goal, claim=res.get("result"), commands=calls, seconds=round(time.time() - t0),
                  model_seconds=round((res.get("duration_api_ms") or 0) / 1000, 1), cost=res.get("total_cost_usd"),
                  exit=p.returncode, transcript=f"figures/llm/brain/{stamp}.jsonl")
    return p.returncode


if __name__ == "__main__":
    sys.exit(main())
