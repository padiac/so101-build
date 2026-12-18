# so101-build: working rules for Claude Code

- **Start from the problem list.** Read `PROBLEMS.md` first. Work comes from a problem, biggest first.
- **Each real-arm failure goes into the list.** Add it as a case under an existing problem, or open a new problem.
- **Record every fix tried under its problem,** with how it was checked and the result: works / no evidence / worse.
  - A small, noisy improvement is "no evidence". The problem stays open.
  - Then try another fix, or park the problem and move on.
- **Do not dig the same hole.**
  - Give each problem a budget: a session, or N real-arm trials.
  - When the budget is spent with no fix that works, step back before going on:
    - Is the suspected cause really what makes it fail? A measured imperfection that tasks survive is not a problem.
    - Would this direction solve the problem even if it worked?
    - Is the ranking still right? Re-rank by what solving it would unlock, divided by what it still costs.
    - Then go on, change direction, or park it.
- **When reviewing the list, question the problem itself.**
  - Ask how each "cannot be done" was concluded. Was it impossible, or impossible only under some assumption?
    - Example: P2. "Layer 6 is beyond the arm" held only for placing from above. Placing sideways reached it.
  - Ask whether it is a tuning problem or an approach problem.
    - After two or three rounds of tuning (force, speed, threshold, offset) without success, change the approach:
      posture, order, grip, which camera, how the task is split.
- **Look back after every batch of real-arm work, and at the start of a session.** Run `python tools\llm\reflect.py` (`--hours N` or `--all`).
  - It lists the small failures that keep coming back, by count and time lost. It also lists cubes reported
    "not seen" that later turned up where they were, meaning nobody moved them and the looking failed.
  - Ask of the top lines: was it really what it seemed? Is it one cause appearing in many places?
    Fix that cause once, rather than patching each symptom.
  - Put what you find under a problem in `PROBLEMS.md`. `tower_trials.py` runs it at the end by itself. Reports go to `figures/llm/reflect/`.
- **Keep asking what comes next.** See `NEXT.md`.
  - Look at it when the top problems are fixed or parked, and at least once a week.
  - Ask three questions:
    - Would clearing the problem list unlock anything, or only make things smoother?
    - If the list were empty, what would be the next goal?
    - What are others doing now? Send sub-agents to search, and put their reports in `docs/next/`.
  - Propose new tasks that build general abilities. List any props they need, for the owner to decide.
- **Keep the console's progress panel current.** The owner may not be in the room, and checks it at a glance.
  - Use `python tools\llm\board.py now "..."`, `next "..." "..."`, `need "..."` and `done-need N`.
  - Say what is being done and what comes next.
  - Say anything only a person can do: a cube knocked out of reach, a prop to buy, a decision.
  - Cubes that cannot be seen, and hardware alerts, appear there by themselves.
- **Photos and videos are short-term; the ledger and PROBLEMS.md are long-term.**
  - Each skill records a 5 fps clip under `figures/llm/clips/<task>/`.
  - `tools/llm/retention.py --apply` deletes anything older than 14 days. It keeps files that PROBLEMS.md or NEXT.md point to,
    and keeps key frames of failures for 60 days.
  - When a clip or photo is evidence for a problem, write its path into PROBLEMS.md.
- **Check the hardware before blaming the code.** `tools/llm/preflight.py` refuses to run on a hardware fault.
  - Hardware faults are for the owner to fix. Ask for them to be fixed.
  - They never become "lessons".
- **Everything the arm does is recorded** in `figures/ledger/events.jsonl` by `tools/llm/ledger.py`. Run `python tools\llm\ledger.py` for a summary.
  - The ledger records what happened. `PROBLEMS.md` records what it means.
- **Where things are:**
  - design: `docs/learning-loop/40-architecture.md`
  - models and data history: `MODELS.md`
  - folder map: `README.md`
- Commit and push finished work. Keep `datasets/`, `figures/`, `logs/` and `policies/` out of git.
  - Problems work like issues and commits reference them, as on GitHub but kept local (owner, 2026-12-17):
    start the commit subject with the problem number, e.g. `P13: carry in short of the tower`;
    and under the problem, write the short hash next to each fix tried, so either side leads to the other.
