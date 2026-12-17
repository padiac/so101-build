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
