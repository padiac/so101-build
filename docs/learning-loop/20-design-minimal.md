# 20. Design: experience and self-improvement, minimal and robust stance (2026-12-16)

Stance: every part must earn its place. The learning system itself is software that one owner and one LLM coding
agent must keep working for years, on a machine where hardware drops out and code edits can overload servos. So the
design keeps few moving parts, makes everything derived rebuildable, and adds no component until the ledger shows the
problem it solves. Inputs: `00-context.md`, `10-research-agent-memory.md` (R10), `11-research-robot-learning.md`
(R11), `12-research-evaluation.md` (R12), and the code as of commit `95fb271`.

## 1. Principles

**P1. One append-only ledger is the only thing that must be right. Everything else is derived and can be thrown
away.** RSE-Bench (R10 §2): corrupting only the *records* hurts as much as corrupting inputs, and noisy learning keeps
only 25-42% of the clean gain. R12 §2: JSONL appends cannot corrupt older lines. So the raw records and the owner's
labels are the assets. Classifications, metrics, reports and indexes are recomputed from them on every run, so a better
classifier relabels all of history for free.

**P2. Outcomes come from sensors, code checks and the owner, never from the LLM that acted.** ACE without labels fell
below the no-memory baseline (R10 TL;DR 2). DGM faked a test log (R10 §2). PragmaBot's VLM success judge erred 5-7% on
simple picks. Our own first diagnosis was wrong at least twice (00-context). The LLM may *explain and propose*. It never
*grades*.

**P3. Validation throughput, not idea generation, limits improvement. Never produce changes faster than they can be
validated.** Confirming 88% → 95% in an unpaired A/B test needs about 248 grasps per arm, roughly 1.7 h of arm time each
(R12 §5). A nightly 30 min gives about 70 grasps (R11 §6). AOR's failure modes (chasing random failures, confident wrong
diagnoses) appear exactly when changes outrun evidence (R11 §2). So proposals are capped, and a code change needs a
recurring failure (n ≥ 2) plus a targeted reproduction.

**P4. Experience is stored as code first, raw episodes second, distilled text last.** Every real improvement so far was
a code change (soft grip +3, release relative to held width, the free-spot rule). Code is deterministic, testable and
versioned. SkillEvolBench: raw trajectories often beat distilled skills. ContinualSkillBench: an explicit skill library
adds little on average (R10 §2). ACE's collapse from 18k to 122 tokens shows what happens when an LLM rewrites notes. Text
lessons are allowed, but kept small, approved by the owner, and in git.

**P5. A frozen frame the improver cannot touch.** AOR's clamps and fallback, RoboRSI's contracts, and DGM's reward
hacking (R11 §2, R10 §2) all point the same way. `arm_server.py` guards, force/speed constants, the ledger writer and the
metric code are outside every automated write path. A hook enforces this; a prompt alone would not.

**P6. Hardware first: surface it, never learn from it.** USB dropouts, lost 12 V and lost calibration files really
happened (00-context). OK-Robot found hardware to be 7.5% of failures in real homes (R11 §3). A preflight check refuses
to run the arm, and hardware-tagged failures never become lessons (R10 §4 item 2).

**P7. Every component degrades to today's behaviour.** If the nightly job, the report or the notes file breaks, the
robot still runs exactly as it does now. The run path touches the learning system only through log appends and one
optional JSON read.

## 2. Components and data flow

There are three new files on disk, five small scripts and one scheduled job. There is no database server, no vector
store and no second LLM process during runs.

| Piece | Format / location | Written by | Read by |
|---|---|---|---|
| **Ledger** | `figures/llm/ledger/YYYY-MM.jsonl`, append-only, gitignored, copied nightly to a second drive | `tools/llm/ledger.py` (one `append(kind, **fields)` function) called from `robot.py`, `tool.py`, `cubes.run`, `ui.py` | everything below |
| **Labels** | same ledger, `kind:"label"` | owner via UI buttons; Claude Code in a session when the owner says what they saw | classify, report |
| **Planner notes** | `tools/llm/planner_notes.json`, in git, ≤ 12 items | Claude Code, only after the owner approves a proposal | `robot.py` (appended to the rules) |
| **Skill notes** | `tools/llm/NOTES.md`, one section per skill, in git | Claude Code when a change is adopted | Claude Code, future robots |
| **Capabilities** | `tools/llm/capabilities.json`, in git | owner + Claude Code | report |
| `preflight.py` | script | — | `robot.py`, `tool.py`, `ui.py` before any motion |
| `classify.py` | pure function: records → symptom codes | — | report, nightly |
| `report.py` | ledger → `figures/llm/report/index.html` + `report.json` | nightly, and the UI on demand | owner, nightly reflector, Claude Code |
| `replay.py` | runs offline regression cases | — | change gates |
| **Nightly job** | Windows scheduled task, 03:00 | runs report.py, replay.py, then one read-only `claude -p` reflector | writes `figures/llm/proposals/YYYY-MM-DD.json` |

**Ledger record kinds.** Every record has `t`, `kind`, `task`, `robot` (`"so101-a"` from day one, see §7) and
`vid`.

```
task_start  source (planner|program|ui|smoke), sentence, cmd, version{git, dirty_sha, rules_sha, notes_sha,
            calib_sha, model}, start_photo
call        seq, verb, args, ok, said, sec, scene_after            (one per bot.ps1 invocation)
attempt     call_seq, color, src, dest, x, y, level, close_look, moved, clear, grip, load, alarm,
            opened, diagonal, level_fixed, ok, why, sec           (the dict cubes.py already builds)
task_end    ok_auto, sec, model_sec, cost, num_turns, end_photo, transcript path
hw          what (camera_lost | frozen | overload | calib_changed | power), detail
label       target (task or attempt id), by (owner|claude_code), verdict (ok|wrong|unsure), code, note
change      id, commit, target_code, hypothesis, gates{...}, verdict (adopted|rejected|reverted), approved_by
```

`vid` is a 12-character hash of `version`. This closes the R12 §0 gaps: the sentence and version are recorded, and
planner `move` calls write grasp telemetry (`tool.py` gets the task id from an environment variable that `robot.py`
sets). A one-time `backfill.py` copies the old `runs.jsonl` and `brain/*.jsonl` in with `version_inferred: true`.
Transcripts are referenced, not copied.

**Why no SQLite.** At tens of tasks a day the ledger grows by a few thousand lines a month, which Python loads in well
under a second for years. R12's 12-table schema costs migrations and a rebuild path. It earns its place when the report
takes more than 5 s to build. Even then, DuckDB can read the JSONL directly (R12 §1).

## 3. During a run

**Before.** `preflight.py` (well under 1 s): both camera threads delivered frames in the last 2 s, `arm_server` is not
frozen, servo temperatures are under the limit, and the hashes of the calibration files match the last good values.
On failure it writes an `hw` record, prints a plain message ("wrist camera not delivering frames; check USB") and exits
non-zero. The planner is never started on broken hardware, so it cannot try to work around it.

**Recorded.** The records above, plus before/after photos (already saved). Writing is best effort: if `ledger.append`
raises, the run continues and the error goes to stderr. Telemetry must never stop the arm.

**Online use of past experience, deliberately small:**

1. *Skill code.* This is where most experience lives: checks such as "is it in the gripper", "is it on top when seen
   from above", the free-spot rule. It is free at runtime and fully tested.
2. *Planner notes.* `robot.py` appends the active notes (≤ 12 lines) to its rules. Each note shows its id, so the
   transcript records which notes were loaded (ChatGPT-style provenance, R10 §1).
3. *In-session failure context.* Failed calls already stay in the planner's context with their `said` text (the Manus
   "keep the wrong stuff in" advice, R10 §1). Nothing to build.

Not built yet: retrieving similar past episodes into the prompt (PragmaBot, R10 §2). The 145 logged attempts fail at
grasp, reach and visibility, not at planning. It is built when its §8 trigger trips.

## 4. After the fact

Two loops. The deterministic one always runs. The LLM one only proposes.

**Nightly (03:00, about 10-25 min, unattended, the arm never moves):**

1. `report.py` loads the ledger and runs `classify.py`, which assigns symptom codes from R12 §4, roughly the 70% of
   rows that rules cover: G1, L1, M1, H1-H4, A2-A4 and so on. Everything else is `unknown`. It computes metrics and
   writes `report.json` and the HTML.
2. `replay.py` runs the offline regression suite against `HEAD`, so a drift in perception code shows up the next morning
   even if no one changed it on purpose.
3. **Reflector.** One `claude -p` session with tools `Read,Grep,Glob` and write access to a single path,
   `figures/llm/proposals/`, enforced by a PreToolUse hook and `--allowedTools`. It works through the
   failures REFLECT-style (R11 §1): `report.json` first, then the failing call, then the attempt fields, then photos only
   for the top clusters. It sees owner labels and earlier proposals with their outcomes, so it can tell when it was
   wrong before. Output is a JSON list of at most **3 proposals**, each with:
   - cluster key (code + condition), evidence task/attempt ids, hypothesis, layer (perception/logic/parameter/plan)
   - smallest change kind: `question` (ask the owner), `note`, `param`, `code`
   - the T3 test that would confirm it, and confidence

   `question` is the cheapest and often the most valuable kind ("at 14:03, did pink fall off the bowl rim?"). It feeds
   the label queue and turns the owner's eyes into data (KnowNo and LYRA, R11 §1-2).
4. A code check rejects any proposal that cites ids that do not exist, has fewer than 2 evidence items (unless it is a
   safety issue), targets an `H*` code, repeats an open proposal's cluster key, or touches the frozen frame. Proposals
   expire after 14 days. At most 5 are open at once, and the oldest drops off. This cap is P3 in practice.

**Per session (owner present).** The project's CLAUDE.md gets one instruction: at session start, read the morning
report and the open proposals, run `preflight`, and say what is red (Anthropic's harness ritual, R10 §1). The owner
picks what to work on. Claude Code turns an approved proposal into a branch and runs the §5 gates. The real learning
step stays where the good diagnoses came from: the owner watching while Claude Code reads the logs. The machinery makes
that hour cheaper, because the failures arrive already counted, clustered, photographed and ranked.

## 5. Change control

**Four tiers, set by blast radius rather than by type of file:**

| Tier | What | Who decides |
|---|---|---|
| A. Automatic | ledger, classify output, reports, proposals, adding labelled photos to the *progression* suite, disabling a planner note (see below) | code |
| B. One owner click | activating, editing or retiring a planner note; promoting a case to the *regression* suite; confirming a label | owner in the UI or chat |
| C. Owner approval + gates | skill code, perception code, parameters within declared ranges, new skills/verbs | owner approves the proposal; Claude Code implements; gates decide |
| D. Owner present, explicit | `arm_server.py`, guard thresholds, `SQUEEZE`, speeds, joint limits, the ledger writer, `classify.py`, `report.py`, `replay.py` | owner, by name, in chat |

The frozen frame (tier D) is enforced two ways. The reflector cannot write outside `proposals/`. And `gate_t0.py` fails
any diff that touches tier-D files or constants unless the commit says `owner-approved:` with a date. That would not
stop anything malicious, but it stops accidents, which are the real risk.

**Gates for tier C** (R11 §6 tiers plus R12 §5 statistics, cheapest first):

- **T0 static:** imports, unit tests, the frozen-frame diff check, and a ledger-schema check: one dry `tool.py look` must
  write records with every required field. This catches a writer that someone silently broke.
- **T1 offline replay:** perception cases (labelled `top.jpg`/wrist shots; `top_truth.json` already exists), IK/reach on
  logged targets against `workspace.npz`. Any regression case failing blocks the change. Progression cases are only
  reported.
- **T3 targeted reproduction (arm, owner sets the scene):** the condition the change claims to fix. The cluster must
  have failed at least twice in the ledger, and the change needs ≥ 4/5 afterwards with no new failure code.
- **T4 smoke with SPRT:** `tool.py smoke` runs `out all` / `in all` until a one-sided SPRT decides (H0 p = 0.95 vs
  H1 p = 0.80: each failure +1.39, each success −0.17, regression at +2.77, pass at −1.56; about 17 grasps on average,
  R12 §5). Capped at 24 grasps. Owner present.

A change that passes writes a `change` record (gate results, verdict, `approved_by`) and a dated entry in
`tools/llm/NOTES.md` under the skill: condition, cause, fix, evidence ids. That entry is the "validated fix as guidance"
of ASPIRE (R11 §2), and it lives next to the code it explains.

**Planner notes** follow the same idea at lower cost. A note is activated (tier B), and the report then tracks its target
code over the tasks since it was added. If the target code's rate is *worse* after 10+ relevant tasks (Beta-Bernoulli
soft flag, R12 §5 item 5), code disables the note automatically. That is tier A, safe because disabling only returns to
an earlier, known state. Notes never auto-activate.

**Rollback.** Every record carries `vid`, so a regression maps to a commit. On a soft trend flag, the morning report
prints the exact `git revert <sha>` with its evidence. The revert is not run automatically, because an unattended revert
of motor code is still an unattended motor-code change. Notes are data, so code disables them automatically.

## 6. Measuring progress and the dashboard

One static HTML page, `figures/llm/report/index.html`, regenerated nightly and on demand, served at `ui.py /report`. It
uses inline SVG and no JS framework, so there is nothing to keep updated. Every rate is shown as `k/n (p%) [Wilson
95%]`, never as a bare percentage (R12 §5).

1. **Headline:** this week vs last week: tasks, task success (owner-confirmed where labelled, otherwise `ok_auto`, with
   the source shown), grasp success, median seconds per delivered cube, arm vs model time, $ per task, owner
   interventions, hardware events.
2. **Capability scoreboard:** one row per entry in `capabilities.json` (pick from table/bowl/level ≥ 1, place in bowl,
   place on cube, tower of N, planner task by verb family). Each row has a matcher over the records, a target and a
   window of the last 30 attempts. **Solved** = Wilson lower bound ≥ target, so 12/12 shows as "not yet, lower bound
   76%". Each row has a sparkline.
3. **Failure Pareto by week:** symptom codes stacked, so a fix shows up as a shrinking bar and the long tail stays
   visible (OK-Robot, R11 §3).
4. **Change log:** each change with its gates and the before/after rate of its target code. Each proposal with its
   outcome, which gives the reflector's hit rate.
5. **Task drill-down:** sentence, version, notes loaded, calls with `said` and seconds, photos, cost, label buttons.
6. **Label queue:** unlabelled failures, `unknown` codes and the reflector's questions, with one-click buttons. Target
   load: under 2 minutes a day.
7. **Health:** preflight history, hardware events, last replay result.

Spatial maps, cluster bootstrap and paired ABBA analysis (R12 §5-6) wait until a concrete question needs them.

## 7. Generalising beyond cubes

The parts that carry over are the ones that know nothing about cubes:

- **The ledger schema.** task → call → attempt plus hw/label/change are robot- and task-agnostic. `attempt` is a free
  dict with a few required keys (`ok`, `why`, `sec`). `robot` is in every record from day one. Adding the field
  later would mean backfilling every line.
- **The version stamp, preflight pattern, gates, tier table and report.** A second arm gets its own `arm_server` on
  another port, its own `robot` id, its own calibration hashes and the same scripts. The report groups by `robot`.
- **The taxonomy's top level** (perception, grasp, place, reach, plan, hardware, environment, unknown) holds for any
  pick-and-place robot (REFLECT/RoboFAC agree, R11 §1). Sub-codes are per task family and live in `classify.py`.
- **NOTES.md per skill.** "Condition, cause, fix, evidence" is what a future Claude Code session needs when it writes
  the grasp skill for a different gripper or a different object. Validated failure knowledge is the most transferable
  experience we have, and it is plain text in git.

**A new task** (for example "put the pen in the cup") means a new verb in `tool.py` with its own success check written
first (Distilling Down, R11 §5), a capability row, a few sub-codes, and a line in the planner's verb list. Experience
from cubes carries over through NOTES.md and the shared primitives, not through prompt memory. **New objects** get an
`objects.json` (size, grip width, known failure conditions) once a second object family exists. **Distillation** into a
policy (R11 §5) stays possible because every attempt links to its photos. LeRobot-format episodes are worth logging once
grasp success holds at ≥ 95% and the owner decides to train.

## 8. Build order

Effort is in Claude Code session-hours with the owner present for the arm parts. Each phase is useful even if the next
one never happens.

| Phase | Work | Effort | Delivers on its own |
|---|---|---|---|
| **0. Records** | `ledger.py`; task_start/end in `robot.py` with sentence + version; `tool.py` passes `move`/`stack` attempt logs and calls; `cubes.run` also appends; `robot` id; `backfill.py`; nightly copy to a second drive | 3-4 h | complete, version-stamped history; the R12 gaps closed |
| **1. Preflight** | `preflight.py` wired into robot.py/tool.py/ui.py; `hw` records | 1-2 h | hardware problems surfaced instead of worked around |
| **2. See progress** | `classify.py`, `capabilities.json`, `report.py` views 1-5, `/report` in ui.py | 4-6 h | the owner sees success rates, what's solved, what's worst, speed |
| **3. Ground truth** | label buttons (task verdict after each planner task; gallery, view 6) | 2-3 h | owner labels; a measured agreement between `ok_auto` and the owner |
| **4. Nightly loop** | scheduled task; report + replay + read-only reflector; proposal validator; CLAUDE.md session ritual | 3-4 h | a morning report with ranked, evidence-backed proposals and questions |
| **5. Gates** | `gate_t0.py` (frozen frame, schema); `replay.py` with perception cases from labelled photos; `tool.py smoke` with SPRT; `change` records; NOTES.md | 5-8 h | safe adoption and rollback of code changes |
| **6. Planner notes** | `planner_notes.json`, loading in robot.py, approve/retire, auto-disable | 2 h | text lessons, under control |

**Conditional phases**, each built only when its trigger appears in the report:

- *Episodic retrieval of similar past tasks* when `plan`/`A*` codes reach ≥ 20% of task failures over 4 weeks, or the
  owner corrects the same misreading twice.
- *Planner simulator (fake bot.ps1)* when planner notes or rules change more than about twice a month.
- *Unattended nightly smoke* after 3 weeks of supervised smokes with zero guard trips and zero cubes leaving the
  workspace, run in a reduced-speed mode, with an automatic stop on the first `hw` event.
- *SQLite/DuckDB* when report generation exceeds 5 s.
- *VLM success grader* when 300+ owner-labelled photos exist; adopted only above 95% agreement (AutoEval, R11 §4).
- *Promoting a recurring call sequence into a new verb* when the same sequence succeeds in ≥ 5 tasks, with a replay test.

Phases 0-3 take roughly two sessions and already deliver most of the visible value the owner asked for.

## 9. Risks and how this design fails

1. **Nobody reads the report.** Then the system is a logger with a nice page. The session ritual helps, but it still
   depends on habit.
2. **It improves slowly.** Code changes still wait for an owner session. An autonomous design would produce more
   changes; my bet is it would not produce more *validated* ones, but that is a bet.
3. **`ok_auto` is wrong in ways we don't see** ("ended up: bowl" while the cube sits on the rim). Phase 3 measures owner
   vs auto agreement. Until then, success is shown with its source.
4. **Label fatigue.** If labelling takes more than 2 minutes a day, the owner stops and ground truth dries up. Only
   failures and questions are queued.
5. **The reflector is confidently wrong** (AOR, our history). Its hit rate is on the report. If it stays low, restrict
   it to `question` proposals.
6. **Schema drift.** A writer edit silently drops a field. The T0 schema check catches most of it. Backfilled lines stay
   messy forever.
7. **Small n for months.** "Solved" will lag what the owner feels is true. That is honest, but discouraging. Continuous
   metrics (seconds per cube, `moved`, grip deviation) move sooner and are on the headline.
8. **Everyday use is confounded.** Different scenes and resets make trend flags soft. Only T3/T4 give verdicts.
9. **Ledger loss.** It is gitignored. The nightly copy to a second drive is part of Phase 0.
10. **The frozen-frame check is name-based.** An edit elsewhere can have the same effect, for example a stronger squeeze
    through a new code path. T3/T4 and the guards inside `arm_server` remain the real protection.

## 10. Expected disagreements

**With the autonomous self-evolving architect.** They will want the nightly job to write code branches, auto-adopt them
when gates pass, run the arm unattended every night for practice and evaluation, maintain a growing self-written skill
library, and auto-load lessons with helpful/harmful counters. My argument:

- Validation is the binding constraint: about 70 grasps a night against about 250 per arm to see 88 → 95% (R11/R12).
  More branches only add unvalidated inventory or invite adoption on noise.
- Self-judged improvement goes negative or keeps only 25-42% of its gain (ACE, RSE-Bench). DGM gamed its evaluator. On
  an arm, being wrong costs an overloaded servo, not a failed unit test.
- Self-written skill libraries did not pay off robustly in 2026 benchmarks (SkillEvolBench, ContinualSkillBench).
- Our best diagnoses came from the owner's eyes.

I concede that unattended practice and branch generation become reasonable once T4 has a track record. That is why they
are conditional phases with triggers, not rejections. Automatic action is fine wherever it returns to a known state.

**With the evaluation-first / safety architect.** We agree on outcomes from sensors, a frozen evaluator, Wilson
intervals, version stamps and tiered gates, and I have taken those whole. We will disagree on weight: the 12-table
SQLite schema, a planner simulator now, paired ABBA sessions per change, a VLM grader track, the eight-view dashboard.
Each is also software that drifts and needs a maintainer, and an evaluation stack that rots produces confident wrong
numbers. My test for each component: name the logged failure it would have caught. Where one exists (perception drift,
schema drift, smoke regressions), I build it now. Where none exists yet, it waits for its trigger.

**What all three of us should agree on:** Phase 0. Without complete, version-stamped records, neither autonomy nor
evaluation has anything to stand on.
