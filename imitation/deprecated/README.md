# Deprecated

`eval_loop.py`, `loop_diag.py` — a hand-rolled control loop that drove the policy
directly with `robot.send_action`, bypassing lerobot's rollout pipeline. It issued
commands at 27 fps and the arm never moved, while the identical checkpoint driven
through `lerobot-rollout` did move.

Rather than debug a reimplementation of a path that already works, use the official
one: `lerobot-rollout --strategy.type=episodic` runs N attempts with reset phases
and a return to the start pose between them. `robot.ps1 eval -Trials N` wraps it.

The lesson is the general one: when a proven path exists, reuse it. Debugging your
own copy of it is work that teaches nothing about the actual problem.

## 2026-12-16 moved here from the top level

Nothing referenced these any more: `st.sh`, `inst.sh`, `preflight.sh`, `start_training.sh` and
`train_resume.sh` (replaced by `training/train_*.sh` with `RESUME_OUT`), `pipeline_v3.sh`,
`pipeline_color6.sh`, `watchdog_color6.sh`, `arm_color6.sh` (the September colour runs),
`smoke_smolvla.sh`, `patch_act_nostate.py`, `camera_map.json.bak`. They still use their old paths.
