# so101-build: working rules for Claude Code

(Other agents take turns here too. Handoffs go through the repo only: `docs/handoff-protocol.md`, `HANDOFF.md`,
`python tools\handoff.py start|state|check`. Keep `HANDOFF.md` current after every finished step.)

**The goal:** finish whole tasks from one sentence, as fast and as reliably as possible (the owner films them as
demos). Big problems before small ones. The worker (you) cannot judge its own work: you dig into one problem and
lose sight of the rest (2026-12-17: a whole day on four-high towers while the owner saw at a glance a cable in the
gripper, cubes put against the bowl's rim, and a demo on an untested code path). Hence the rules below.

- **The owner's rules for how the arm moves (2026-12-17). Hard limits, enforced in code and counted in the ledger:**
  1. At most two looks per cube. Every arm move that is not grabbing or carrying counts as a look
     (hovering to measure, swinging aside, going in and out of the bowl to view).
  2. Never grab a cube and put it down again (no "nip to calibrate"); once held, carry it to where it goes.
  3. No moving a cube to a "good position" first and grabbing it again, unless a very high layer truly needs it.
  4. No looking back and forth (bowl, outside the bowl, bowl again).
  5. No waiting or checking whether a placed cube is steady: if it was not, it has already fallen; go on.
  6. Hide latency, nothing strictly in sequence: look and plan while the arm moves (the top camera sees the table
     while the arm is over the bowl: find the next cube while placing this one). Never stop the arm just to look.
  7. Do not fly the wrist camera close to a cube just to look at it. The top camera sees everything; the wrist
     camera only uses what it sees on the way down to grab.
  Before adding any step to a skill, it must show from the attempts database that it pays for its time.
- **An independent reviewer judges the work, not you.** `python tools\llm\review.py` starts another agent with its
  own rules (`tools/llm/reviewer.md`). It digs through the attempts database, the step photos and the code, and
  says what is big, what is over-dug, what to cut. It runs after every batch (`tower_trials.py` calls it) and on a schedule.
  - Every finding stays open until you answer it: `review.py open`, then
    `review.py answer F7 accepted "P16 opened"` or `... rejected "why"`. Answer them before new work.
  - Its "only the owner can do" items go to the panel by themselves (at most three).
- **Every attempt is a lesson, not a count.** One row per grasp and put is in `figures/ledger/attempts.sqlite`
  (`tools/llm/attempts.py` rebuilds it; `tools/llm/query.py "SELECT ..."` asks it anything, read-only).
  After a failure, look at its photos and ask why, then and there. Do not repeat a task 50 times for a success rate:
  watch what each try shows. A correlation (a colour, an hour) is a lead, not a finding, until a mechanism explains it.
- **Use sub-agents on your own initiative.** When a question has independent parts, or needs a second opinion
  (a critic of time, of success rate, of the code), spawn several sub-agents in parallel instead of grinding alone.
- **Test what you demo: one code path per job.** Whatever a sentence (`robot.py`) runs must be the code the tests
  run (`tower_trials.py` calls `tool.py stack`). After changing scripts, remove the duplicate or old path, and fix
  the docs that describe it. Keep the repo clean as you go.
- **Start from the problem list.** Read `ISSUES.md` first. Work comes from a problem, biggest first.
- **Each real-arm failure goes into the list.** Add it as a case under an existing problem, or open a new problem.
- **One bug is rarely isolated — generalize, sweep, and file issues proactively.** Whenever you hit a code or logic bug (an undefined name, stale state, hardcoded height/offset, or wrong assumption), ask *"Where else in the repo does this same pattern appear?"* Spawn a read-only `research` sub-agent to sweep sibling files, or immediately open a follow-up issue in `ISSUES.md` so the sweep is tracked and never forgotten across sessions. Always run `py_compile` (and static checks) before driving the real arm.
- **Record every fix tried under its problem,** with how it was checked and the result: works / no evidence / worse.
  - A small, noisy improvement is "no evidence". The problem stays open.
  - Then try another fix, or park the problem and move on.
- **Do not dig the same hole.**
  - Every problem has a written `预算:` line: a session, or N real-arm trials, or 3 fixes. No budget, no work on it.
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
- **At the start of a session:** read the open review findings (`review.py open`) and the latest report in
  `figures/llm/review/`. `tools\llm\reflect.py` (failure reasons by count, cubes "not seen" that were there) is a
  quick extra view, not the review.
- **Every anomaly is a triage point, not a one-off Q&A.** Whenever a bug, overheat, stall, or surprise appears:
  1. Decide immediately whether it is an isolated flaw or a systemic class of issues / optimization opportunity.
  2. When systemic or uncertain, spawn an independent `research` sub-agent to sweep the whole codebase (never stop at patching the one line the owner noticed).
  3. File or update an issue in `ISSUES.md` and link the commit hash both ways (`P<N>: ...`).
- **Continuous loop — never end a turn idle.** Unless blocked on hardware, owner input, or quota (if `HANDOFF.md`
  says to wait for the owner, that is owner input: wait, and do not move the arm):
  1. At the start of every turn/session, run `python tools\handoff.py state` and `python tools\llm\review.py open`.
  2. Answer every open `F#` finding before starting new feature work (`accepted` -> issue/fix, or `rejected` with evidence).
  3. After every real-arm batch or multi-file fix, run `review.py --hours 24`; if it fails or hits quota, spawn an independent read-only adversarial sub-agent using `tools/llm/reviewer.md`.
  4. Never finish a turn with just a summary while `review.py open`, `ISSUES.md` `[大]`/`[中]`, or `NEXT.md` items remain — always have the next task or background run queued/launched.
- **Keep asking what comes next.** See `NEXT.md`.
  - Look at it when the top problems are fixed or parked, and at least once a week.
  - Ask three questions:
    - Would clearing the problem list unlock anything, or only make things smoother?
    - If the list were empty, what would be the next goal?
    - What are others doing now? Send sub-agents to search, and put their reports in `docs/next/`.
  - Propose new tasks that build general abilities. List any props they need, for the owner to decide.
- **Keep the console's progress panel current.** The owner may not be in the room, and checks it at a glance.
  - Use `python tools\llm\board.py now "..."`, `next "..." "..."`, `need "..."` and `done-need <text>`.
  - Say what is being done and what comes next.
  - Say anything only a person can do: a cube knocked out of reach, a prop to buy, a decision.
  - Cubes that cannot be seen, and hardware alerts, appear there by themselves.
- **Photos and videos are short-term; the ledger and ISSUES.md are long-term.**
  - Each skill records a 5 fps clip under `figures/llm/clips/<task>/`.
  - `tools/llm/retention.py --apply` deletes anything older than 14 days. It keeps files that ISSUES.md or NEXT.md point to,
    and keeps key frames of failures for 60 days.
  - When a clip or photo is evidence for a problem, write its path into ISSUES.md.
- **Check the hardware before blaming the code.** `tools/llm/preflight.py` refuses to run on a hardware fault.
  - Hardware faults are for the owner to fix. Ask for them to be fixed.
  - They never become "lessons".
- **Everything the arm does is recorded** in `figures/ledger/events.jsonl` by `tools/llm/ledger.py`. Run `python tools\llm\ledger.py` for a summary.
  - The ledger records what happened. `ISSUES.md` records what it means.
- **Where things are:**
  - design: `docs/learning-loop/40-architecture.md`
  - models and data history: `MODELS.md`
  - what this is, how it fits together, setting up a new PC: `README.md`
- Commit and push finished work. Keep `datasets/`, `figures/`, `logs/` and `policies/` out of git.
  - Problems work like issues and commits reference them, as on GitHub but kept local (owner, 2026-12-17):
    start the commit subject with the problem number, e.g. `P13: carry in short of the tower`;
    and under the problem, write the short hash next to each fix tried, so either side leads to the other.
