# Context: what exists today (2026-12-16)

A home robot-arm project. One person, one SO-101 6-DoF arm (Feetech servos, a parallel gripper) on a desk at home,
a black bowl, six coloured 3.3 cm cubes, a top-down camera and a wrist camera. Windows PC, repo `E:\Repo\so101-build`.
The developer is Claude Code (an LLM coding agent) working in long chat sessions with the owner, who watches the real arm
and reports what they see.

## Two approaches have been tried

1. **Trained policies** (Aug-Dec 2026): ACT, Diffusion Policy, SmolVLA trained with LeRobot from 100-771 teleoperated
   demos. Smooth motion, but never learned colour instructions; break on unusual scenes.
2. **LLM-written program + LLM planner** (Dec 15-16, current focus), code in `tools/llm/`:
   - `arm_server.py`: the only process touching motors (HTTP :8765). IK (with a precomputed 48k-pose seed table),
     S-curve motion, guards (joint limits, floor, stall, temperature), camera threads.
   - Skills (Python, no LLM inside): `cubes.py` (look, pick, place, run "out/in all|colours"), `stack.py` (towers,
     place-on), `tool.py` (one command-line entry: `look`, `move COLOUR table|bowl|on:OTHER`, `stack A,B,C`, `spread`,
     `home`; prints JSON `{ok, said, seconds, scene}`).
   - Planner: `robot.py "<sentence>"` runs `claude -p` (Opus by default now) with a 30-line rules file
     (`figures/llm/brain/rules.txt`) and only one allowed command, `.\bot.ps1` (= tool.py). One task = one session,
     typically 2-16 skill calls, 5-30 s of model time, 2-25 min of arm time, $0.01-0.06.
   - UI: `ui.py` (:8770) live cameras, buttons, sentence box, stop.

## Where "experience" lives today

| Form | Examples | How it got there |
|---|---|---|
| Code | soft grip then +3 squeeze; release relative to held width; withdraw along cube side; contact detection on place; free-spot rule | Claude Code edited it after watching failures with the owner |
| Numbers / maps | camera intrinsics+pose (`cameras.json`), per-layer height correction table, reachable/visible workspace map (`workspace.npz`), IK seed table, gripper thresholds | measured/calibrated by scripts |
| Text | `MODELS.md` (dated lab notebook, Chinese), Claude Code's memory files (feedback/preferences), the planner's `rules.txt` | written by Claude Code by hand |

## Logs that already exist (gitignored, private)

- `figures/llm/runs.jsonl`: one line per program run (`out all`, `in red`...): timestamp, command, total seconds, cubes left,
  and per-cube entries: colour, think=0, close_look, load %, alarm, grip width, opened widths, ok, seconds, sometimes
  offsets/moved. Before/after photos in `figures/llm/runs/`.
- `figures/llm/brain/*.jsonl`: full stream-json transcript of every planner session (tool calls, JSON results, final
  summary, duration_ms, duration_api_ms, cost).
- `figures/llm/steps/` stacking step photos; `trace.npy` motion traces on demand.
- Git history of all code changes with descriptive messages; `MODELS.md` sections per day.

## What is missing

- No automatic reflection: improvements only happen when the owner and Claude Code sit together and read logs.
- No single ledger; no metrics over time; no dashboard; failures are not categorised.
- The planner starts every task with the same static rules; nothing it learns carries over.
- No regression set: saved photos are not used as offline tests; real-arm tests are expensive (~25 s per grasp,
  owner often has to reset cubes, hardware wears, gripper can overload).

## Known facts that constrain the design

- Real-robot trials are slow and noisy; a 12-grasp smoke test only catches big regressions.
- Code changes on a physical robot can damage hardware (overload, collisions); the owner wants autonomy but safety.
- Several key diagnoses came from the human watching ("one cube too close", "red LED blinking", "swept the tower");
  Claude Code's own first diagnosis was wrong at least twice.
- Hardware issues (camera USB dropouts, lost 12 V, lost calibration files) happen and must be surfaced, not worked around.
- Owner's goals: a VLA-like black box (one sentence in, task done), getting faster and more reliable over time,
  general algorithms rather than ad-hoc patches, visible progress ("what improved, what's solved, current success rates"),
  and an architecture that will carry over to future robots/tasks at home, not only cubes.
- Budget: Claude subscription via the `claude` CLI (no API key assumed); a nightly job of tens of minutes is fine.
  Scheduled tasks are available on this machine.
