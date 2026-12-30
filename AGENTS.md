# Agents working in this repo

Several AI agents take turns here (Claude Code, Antigravity, ...), each with a limited quota. They hand work to each
other through the repository only: **read `docs/handoff-protocol.md` and follow it.** In short:

- Taking over: `git pull`, then `python tools\handoff.py start <your-name>`, then read, in order:
  `README.md` (what this is, how it fits together, setting up a new PC), `CLAUDE.md` (the goal, how work is reviewed), `.claude/skills/robot-hands/SKILL.md` (how to move the hands, the owner's experience: read it before any arm motion), the roadmap at the top of
  `ISSUES.md`, and `HANDOFF.md` (what is being done, what comes next, what waits on the owner).
- While working: after every finished step, update `HANDOFF.md` sections 2-6, run `python tools\handoff.py state`,
  commit and push. Quotas end without warning; this is what makes the switch seamless.
- Handing over: park the arm, write `HANDOFF.md` for a reader who knows nothing of your session, run
  `python tools\handoff.py check` until it passes, commit, push, tell the owner the commit hash.

The rules in `CLAUDE.md` apply to every agent, not only Claude Code.

## The owner's standing preferences (kept here because agents' private memories are not shared)

- Reply to the owner in Chinese. Be direct; do the work rather than asking when you can check it yourself.
- "提交" (commit) means commit and push. Keep `datasets/`, `figures/`, `logs/`, `policies/` out of git.
- Suspect hardware only after looking at the evidence (the rejected camera frame, the server log); then ask the owner
  to fix it plainly, and stop rather than run on broken hardware.
- Hot motors must rest (from 45 °C until under 40 °C); never keep the arm working hot.
- Work from the problem list, biggest first; do not dig one hole; every step added to a skill must prove it pays.
- Keep the console panel (`python tools\llm\board.py`) current; the owner reads it at a glance. Plain words only.

## The arm is live

Check `python tools\llm\preflight.py` and motor temperatures before moving it. Never run two commands that drive
it at once (`tools/llm/tool.lock`). `arm_server.py` (port 8765) is the only process that talks to the motors; always
use `.venv-win\Scripts\python.exe`.
