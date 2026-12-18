# Agents working in this repo

The rules are in `CLAUDE.md` and apply to every agent, not only Claude Code. Read, in this order:

1. `CLAUDE.md`: the goal, the owner's seven hard limits on how the arm moves, how work is reviewed.
2. The roadmap at the top of `PROBLEMS.md`, then the problem list.
3. The latest handoff in `docs/` (now `docs/HANDOFF-2026-12-17.md`) for what was being done and what comes next.

The arm is real and live: check `tools/llm/preflight.py` and motor temperatures before moving it, and never run two
commands that drive it at once (`tools/llm/tool.lock`). Reply to the owner in Chinese.
