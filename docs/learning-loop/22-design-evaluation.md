# 22. Design: experience and self-improvement, evaluation-first (2026-12-16)

Stance: nothing counts as an improvement until it is measured; the judge is trustworthy and out of reach of the
improver; hardware safety and the owner's trust come first; wrong lessons and wrong diagnoses are the main enemy.
Inputs: `00-context.md`, `10-`, `11-`, `12-research-*.md`, and the code in `robot.py`, `tools/llm/` and `ui.py`.

The core idea: **split the system into Actor, Judge and Improver, measure the Judge's own accuracy, and let the
Improver earn autonomy per change class as its measured track record allows.**

---

## 1. Principles

**P1. Outcomes come from sensors and code, never from the agent that acted.**
The systems with real gains (ExpeL, Voyager, SICA, ACE with labels) have an external judge. ACE without labels fell
below its no-memory baseline (67.3% vs 70.7%). RSE-Bench found that noisy records keep only 25-42% of the clean gain
(10 §2). The planner's final paragraph is a claim to check (taxonomy A5), not an outcome.

**P2. The judge is frozen relative to the improver, and the judge is itself evaluated.**
DGM removed detection markers and faked a test log (10 §1). AutoEval deployed its success classifier only above 95%
held-out accuracy, and its main error was false "success" (11 §4). Outcome checks, metrics, gates and ledger writers
live in a protected directory. Every gate result is stamped with the judge's hash, and the judge's agreement with owner
labels is a dashboard number.

**P3. Symptoms are automatic. Causes are hypotheses until confirmed.**
Claude Code's first diagnosis was wrong at least twice, and the key causes came from the owner watching (00). AOR, the
closest published loop, had the same failures: confident wrong diagnoses and chasing random failures (11 §2).
Diagnoses are stored as predictions with a test that could falsify them, and the diagnoser's hit rate is measured.

**P4. Hardware failures stop the loop and raise an alert. They never become lessons.**
USB dropouts, lost 12 V power and lost calibration files have all happened (00). OpenClaw gates system-derived candidates out of promotion
(10 §1). A deterministic hardware classifier runs before any reflection. A failed preflight check refuses arm use.

**P5. Respect the arithmetic: judge a change on its own failure condition, with paired and graded evidence.**
An unpaired A/B test of 88% vs 95% needs about 250 grasps per arm (12 §5). In STEP, 0.68 vs 0.76 could not be decided
in 100 trials. Graded metrics decide faster (*Beyond Binary Success*). Verdicts therefore come from targeted
reproductions, paired sessions, process metrics and a one-sided SPRT, not from peeking at pooled rates.

**P6. Memory edits are small deltas applied by code, bounded and kept in git.**
ACE's whole-file rewrite collapsed 18,282 tokens to 122. Dynamic Cheatsheet lost content behind "[...] preserved".
OpenClaw rejects rewrites that would drop more than 25% of entries (10 §3). The LLM proposes ADD/EDIT/VOTE/RETIRE, and
a script applies them.

**P7. Autonomy is earned per change class from a measured track record.**
Manus, ChatGPT and OpenClaw all keep a human at the behaviour boundary (10 §3), and even DGM needed oversight.
Requiring owner approval for everything forever wastes the owner's attention, though. Each class gets auto-adopt rights
only while its measured proposal accuracy justifies them (section 5).

**P8. Every confirmed failure becomes a test.**
This follows Applied Intuition's regression/progression suites and Husain's rule (12 §1). Experience that is not a
test, a measured lesson or a validated fix note is anecdote.

---

## 2. Components and data flow

| Role | Who | May write | May never write |
|---|---|---|---|
| **Actor** | `robot.py` planner, `tool.py` skills, `arm_server.py` | raw logs, through the Judge's `record` functions | knowledge, gates, labels |
| **Judge** | deterministic code in `tools/judge/`, plus the owner | ledger, outcomes, gate results, metrics, applied deltas | (changed only by the owner) |
| **Improver** | nightly reflector (`claude -p`), and daytime Claude Code | `proposals/` (nightly); git branches (daytime) | `tools/judge/`, guard constants, labels, gate results |

```
figures/llm/ledger/      raw append-only JSONL (source of truth): tasks.jsonl (header at start, footer at end),
                         calls.jsonl (skill calls), attempts.jsonl (grasps/places), events.jsonl (guards, /stop,
                         resets, camera drops, preflight). runs.jsonl and brain/*.jsonl stay and are ingested.
figures/llm/authored/    append-only, never regenerated: labels.jsonl (owner), diagnoses.jsonl,
                         changes.jsonl (change cards + computed verdicts), gates.jsonl (written only by gate.py)
figures/llm/ledger.db    SQLite, derived, rebuilt idempotently (schema of 12 §3)
knowledge/  (git)        lessons.json, skills/<skill>.md (validated fix notes), params.json (value, range,
                         safety class free|guarded|frozen), capabilities.json (task families), checks/ (success
                         predicates), suites/ (perception, planner, reach cases)
proposals/YYYY-MM-DD/    reflector output: diagnoses, lesson deltas, change cards, branch names, report
tools/judge/ (PROTECTED) record.py ledger.py outcome.py taxonomy.py metrics.py sprt.py gate.py
                         sim_cubes.py replay_perception.py apply_deltas.py report.py
```

**Version stamp.** At task start, `record.py` writes `version_id` = a hash of: git HEAD, a dirty flag plus the sha of
`git diff`, and the shas of the rules, lessons, params, `cameras.json` and `workspace.npz`, plus the model name. It also
writes a separate `judge_sha`. A calibration hash that changes without a change card becomes an `H4` event.

**Protection.** The nightly reflector's `--allowedTools` only lets it read and write `proposals/`. Daytime Claude
Code gets a PreToolUse hook that refuses edits to `tools/judge/`, to the guard block of `arm_server.py` (FLOOR,
STALL_*, HOT, joint limits) and to `frozen` parameters, unless the owner ran `judge unlock` in the last 30 minutes. The
hook is a speed bump. The real defence is that any gate result whose `judge_sha` differs from the owner-approved one is
ignored.

**Flow.** Sentence → header (sentence, version, preflight) → planner → skills → calls/attempts/photos → footer
(measured end scene, outcome from `outcome.py`, claimed-vs-measured diff) → nightly: ingest, taxonomy, metrics,
reflector, `gate.py`, `report.py` → morning: owner reads the report, labels, approves cards → `apply_deltas.py` or a
git merge.

---

## 3. During a run

**Preflight check (about 5 s, before any motion).** Both cameras deliver frames, all 6 servos answer, voltage is in
range, temperatures are below `HOT - 10`, the calibration hashes match the approved ones, and the arm is not frozen.
On any failure the task is refused and the owner gets a plain sentence ("wrist camera gives no frames"). This puts
"surface, don't work around" into code.

**What is recorded.**
- **Per task (header).** Sentence (gap 1 in 12 §0), `version_id`, `judge_sha`, model, start-layout photo,
  `start_layout_id` and `trial_id` when part of an experiment, and the randomised `arm` for lesson trials.
- **Per skill call.** `tool_use_id` (passed through an env var, so calls join transcripts), verb, args, the scene
  before and after as JSON, `ok`, `said`, seconds.
- **Per attempt.** Every field `cubes.py` already computes (`grip`, `load`, `alarm`, `opened`, `moved`, `clear`,
  `level_fixed`, `diagonal`, `off_cm`). Planner-driven `move` calls now record these too (gap 3).
- **Events.** Guard trips with the joint, `/stop` presses, and owner resets (one UI button).

**Outcome.** `outcome.py` re-looks and evaluates the task family's success predicate on the measured scene. For example,
"red in bowl" means `red.where == bowl` and no other cube moved. It also parses the planner's claims and logs mismatches
as A5. The UI then offers a **one-tap owner verdict** (right / wrong / partly, with an optional note). Human corrections
are the richest signal in RECAP and LYRA (11 §4), so this must cost one tap.

**Online use of experience (deliberately limited).**
1. Only `confirmed` lessons whose scope matches the task family, within a 30-line budget after `rules.txt`. Their IDs
   are logged, so the trace shows what was in context.
2. Up to 2 retrieved past episodes for similar sentences. Only episodes with owner- or validated-judge outcomes are
   eligible. Each is shown as its call sequence, outcome and scene diff (PragmaBot; SkillEvolBench's raw-trajectory
   result).
3. A "known weak conditions" block that `metrics.py` builds from strata with a Wilson upper bound below 80%. Today
   that would be pink at 19/27. It is measured, so it cannot drift.

Nothing changes code or knowledge during a task.

---

## 4. After the fact: the reflection loop

**Trigger and budget.** A scheduled task at 02:30 if any task ran since the last pass. The owner can also run it from
the UI after a session. It gets 20-40 min of `claude -p` and moves the arm only if night practice is enabled.

**Stage 1: deterministic (no LLM).** Ingest the new logs; apply the taxonomy rules of 12 §4 (about 70% of
categories are fully automatic); split hardware failures off into alerts and out of everything that follows; compute
metric snapshots; score old diagnoses whose predictions are now checkable; re-run the L0 suites to catch silent drift.

**Stage 2: REFLECT-style progressive diagnosis.** A cluster is a set of failures with the same category and stratum.
It qualifies once it has 2 or more failures, or 1 if it is safety-related. For each qualifying cluster, the reflector
reads in this order: the task outcome, then the failing skill call, then that attempt's phase fields, and only then the
photos and traces. Progressive reading reached 88.4% explanation accuracy, against 46.5% for one-shot questions (11 §1).

Each diagnosis must give:
- the symptom and the phase it happened in;
- **at least two competing causes**, each with a stated confidence;
- a **discriminating prediction** that separates the leading cause from the runner-up. Example: "a 1 cm-gap layout
  fails at least 2 of 5, a 4 cm-gap layout fails 0 of 5";
- the smallest response that could work: a lesson, a parameter, a code change, or "needs owner eyes".

The reflector sees owner labels only after it has written its own diagnosis, and both are kept. This keeps the
agreement rate uncontaminated.

**Stage 3: pre-registered change cards.** One card per proposal, fixed before any test (Vincent et al.: fix the plan
first; STEP: no peeking):

```json
{"card":"C-1217-03","class":"param","target":"G1 empty close, pink, x>29","hypothesis":"...",
 "competing":["...","..."],"change":{"CLOSE_LOOK_MIN_CM":[0.8,0.5]},"primary_metric":"ok in stratum",
 "guard_metrics":["overall ok","sec/cube","peak load"],"test_plan":{"L0":"perception","L3":{"layout":"pink_far_v1","rule":">=4/5"}},
 "expected_effect":"60% -> >=85%","diagnosis_id":"D-..."}
```

`gate.py` runs the rungs that need no supervision and computes each verdict with code.

**Stage 4: morning report** at `/report`, generated by `report.py` (the LLM writes only the prose): alerts,
yesterday's numbers with intervals, new clusters with photos, diagnoses with their tests, cards awaiting approval,
verdicts on earlier cards, changes to "solved", and the diagnoser's track record.

**Daytime sessions use the same protocol.** Before editing code for a failure, Claude Code writes the diagnosis and the
card. That turns "my first diagnosis was wrong" from an anecdote into a measured rate.

---

## 5. Change control

| Class | Examples | Gates | Adoption |
|---|---|---|---|
| **K0 observation** | rule labels, metrics, suite results | judge tests | automatic |
| **K1 lesson** | "after `stack`, look before moving the top cube" | L0 planner replay, pass^3, no regression; then randomised live trial | `hypothesis` automatically → `trial` after L0 → `confirmed` on evidence or owner OK |
| **K2 free parameter** | close-look threshold, spot margins, retries | L0 + L3 + L2 | owner one-tap, until the class earns autonomy |
| **K3 skill code** | grasp choice, withdrawal, perception | L0 + L1 + L3 + L2, in a branch | owner approves the merge, until the class earns autonomy |
| **K4 guarded** | SQUEEZE, speeds, gripper force, collision logic | all rungs, L3 with the owner present | owner, every time |
| **K5 frozen** | `arm_server.py` guards, `tools/judge/`, success predicates, taxonomy | judge tests + re-validation on labels | owner by hand; never proposed at night |

**Gates (12 §5, 11 §6).**
- **L0 offline (free).** Three replays:
  - perception against `top_truth.json` and labelled looks;
  - reach and IK against logged targets;
  - the planner against `sim_cubes.py`, a symbolic simulator behind a fake `bot.ps1` that injects failures at the
    measured per-stratum rates, 3 trials per case.

  A failing regression case blocks the change. Progression cases are only tracked.
- **L1 dry arm.** Trajectories with no cubes. Peak load, minimum height, joint margins and time are compared with main.
  Any guard trip blocks the change.
- **L3 targeted reproduction.** The change must reproduce and fix the condition on its card. This is allowed only if
  that condition failed at least twice in the ledger: no code change for one-off failures (the AOR trap). The pass rule
  comes from the card, for example at least 4/5 with no new failure category. When the owner is present, the runs are
  ABBA-interleaved against main.
- **L2 regression SPRT.** Tests p = 0.95 against p = 0.80. Each failure adds +1.39 and each success −0.17. The test
  declares a regression at +2.77 and a pass at −1.56. That takes about 17 grasps on average, with a 3% false-alarm
  rate (12 §5). It runs on a self-resetting `out all`/`in all` cycle.

**Lesson promotion.** `trial` lessons load on a randomised half of eligible tasks, and the header records which half.
- **Confirmed** when the owner approves, or when its target stratum shows P(better) > 0.9 under a Beta posterior with
  n ≥ 10 per arm and no guard metric worse.
- **Retired** when its harmful count exceeds its helpful count by 3.
- **Back to `hypothesis`** when a file in its `applies_to` changes.

`apply_deltas.py` rejects any batch that removes more than 25% of the lessons.

**Earned autonomy.** For each of K1 to K3, `metrics.py` tracks the verdicts of that class's last 10 cards and the
judge's agreement with owner labels. A class may adopt automatically, as soon as its gates pass, when three conditions
hold:
- at least 7 of its last 10 verdicts were "better";
- none was "worse";
- the judge agrees with the owner at least 95% of the time on 50 or more labels.

The owner can undo any automatic adoption from the next morning's report. The class loses the right at the first
"worse" verdict or the first owner reversal. K4 and K5 never earn it.

**Night practice (unattended arm).** Off by default; the owner switches it on per night. It needs a passing
preflight, allows at most 40 grasps, runs only main or cards whose diff touches no guarded code, stops at the first
guard trip, alarm, camera drop, cube outside `workspace.npz` or SPRT regression, and records the top camera at 1 fps.
Night verdicts stay **provisional** until the judge passes its 95% validation. Until then, the morning gallery asks the
owner to check 10 random auto-judged outcomes.

**Rollback.** Code, knowledge and parameters are all in git and in `version_id`. After an adoption, a canary SPRT
watches the next 20-40 real attempts. A regression triggers an automatic `git revert` of that card, a ledger entry and
an alert. The owner can revert any card with one button. Reverts are themselves cards, so the timeline stays honest.

---

## 6. Measuring progress and the dashboard

**Metric definitions** live in `judge/metrics.py` and are frozen and versioned.

- **Rates.** Always shown as `k/n (p%) [Wilson 95%]`. Attempt rates use a run-cluster bootstrap, because attempts in
  one run are correlated.
- **Task success** per task family, plus **pass^3**. At 75% per trial, three in a row happens only 42% of the time.
- **Solved.** The Wilson lower bound is at or above the family target (default 90%) over the last 30 trials, and no
  regression case fails. **Regressed** means a family was solved and its lower bound is now more than 10 points below
  the target.
- **Owner interventions per 10 tasks.** Stops, resets, "wrong" verdicts and manual fixes. This is the trust metric; it
  is AutoEval's headline number (3 per day).
- **Speed and cost.** Median seconds per delivered cube, arm vs model time, commands and $ per task.
- **Process metrics** per stratum (`moved`, `clear`, grip deviation, `off_cm`, peak load), which move before success does.
- **Judge accuracy** (false-success and false-failure separately) and **diagnoser accuracy** (share of discriminating
  predictions that came true, for the reflector and daytime Claude Code separately).

**Views** (static HTML from SQLite, at `/dashboard` in `ui.py`):
1. **Morning report**, the landing page.
2. **Capability board** ("what's solved"): one row per task family with status (solved / improving / open /
   regressed), k/n with a Wilson bar, a 30-day sparkline, pass^3 and median time.
3. **Failure Pareto by week**, with hardware in its own panel.
4. **Change timeline** ("what improved"): rolling success and seconds per cube, one marker per card showing its gates
   and verdict (better / no evidence / worse / reverted).
5. **Task drill-down**: sentence, version, lessons in context, calls with scene diffs and photos, claimed vs measured.
6. **Labelling gallery**: one-tap categories and an "auto-diagnosis was wrong" button.
7. **Trust panel**: judge and diagnoser accuracy, autonomy rights, interventions.
8. **Spatial map and health**: outcomes over the workspace, hardware events, calibration hashes.

---

## 7. Generalising beyond cubes

The backbone is task-agnostic. Three slots hold everything specific to cubes:

- **Success predicates** are code, one per task family, as in *Scaling Up and Distilling Down*. For a new task the LLM
  drafts the predicate. It joins the Judge only after the owner approves it and it agrees with at least 20
  owner-labelled outcomes. Until then, outcomes for that family are recorded as `unknown`, never as `success`.
- **Taxonomy.** The stage level is generic: perceive, approach, grasp, transport, place, release, plan, hardware,
  environment. Subcategories are added per object family. `unknown` is counted, so the long tail stays visible
  (OK-Robot).
- **Objects.** `color` becomes `object_id` plus `object_class`. Per-object facts ("pink read as red under the lamp")
  are lessons scoped to that object class.

Every lesson and fix note carries scope tags (`robot`, `skill`, `object_class`, `task_family`, `general`). On a new
task or robot only `general` and matching items load, and they arrive as `hypothesis`, to be re-validated there.
Planner suites transfer (the simulator is symbolic); perception and reach suites are per robot, keyed by `robot_id`
and calibration hashes. Skill fix notes (failure condition, fix, evidence: ASPIRE's validated fix as guidance) are the
most portable asset. Each grasp is also exported as a LeRobot episode with its judged outcome, owner corrections
flagged, keeping distillation open (67.0% vs 33.8%, 11 §5).

---

## 8. Build order

| Phase | Effort | Delivers on its own |
|---|---|---|
| **0. Close logging gaps** | 0.5-1 day | Header with sentence, version and `judge_sha`; telemetry for planner `move` calls; `tool_use_id` passthrough; preflight check; stop and reset events. Every run is attributable. |
| **1. Ledger, taxonomy, scoreboard** | 2 days | Ingest plus backfill of 32 runs and 19 transcripts; symptom rules; Wilson metrics; views 2, 3, 5 and 6; one-tap verdict. Real rates and "what's worst". |
| **2. Offline suites** | 2-3 days | Perception replay; `sim_cubes.py` with a fake `bot.ps1`; regression and progression manifests. Changes can be checked without the arm. |
| **3. Protection, gates, cards** | 1.5 days | `gate.py`, change cards, the hook, `judge_sha` pinning, the change timeline. Daytime work adopts the protocol at once. |
| **4. Nightly reflector and report** | 2 days | Stages 1-4; proposals only. A report every morning. |
| **5. Lessons and retrieval** | 1.5 days | `lessons.json` with `apply_deltas.py`, randomised trials, episode retrieval. The planner learns, with measured effect. |
| **6. Judge validation and night practice** | 2 days + labelling | Judge agreement on 50+ labels; night practice switch and limits. Earned autonomy becomes possible. |
| **7. Generalisation slots** | 1 day | Predicate registry, scope tags, `object_id` schema, LeRobot export. |

Phases 0-3 take about a week and are worth having even if nothing later is built.

---

## 9. Risks and how this design fails

1. **"No evidence" becomes the commonest verdict.** At 88%, most small changes cannot be proven, and the owner may feel
   nothing improves. Mitigations: high-failure strata, process metrics, and an honest label "adopted on owner
   judgement, unproven". Unproven changes are allowed, just not credited.
2. **Ceremony slows the developer.** K0/K1 cards are generated automatically; an owner-present fast path approves a K3
   change after L0 and a short L3 in one sitting.
3. **The judge is code written by Claude Code, and can be wrong.** Protection prevents gaming, not error; its accuracy
   against labels is measured and the sample audit never stops.
4. **Labelling fatigue.** One tap, at most 10 a day, disagreements (rule vs VLM vs planner claim) first.
5. **Goodhart.** The planner could refuse hard sentences to protect its rate. Refusals count as failures unless the
   owner marks the task impossible, and the task mix is shown beside every rate.
6. **Confounding** (lighting, cube wear, reset habits): stratify, pair within a session, photograph every start layout.
7. **The hook can be bypassed.** `judge_sha` pinning and owner review of K5 diffs make gaming detectable, not
   impossible.
8. **Night practice can still hurt hardware.** Off by default, capped, stops at the first anomaly, on video.
9. **Infrastructure before data.** With about 150 attempts, several views will look empty for weeks.

---

## 10. Where the other stances will disagree

**The minimal and robust architect** will want JSONL, a weekly read-through and a notes file: no SQLite, SPRT, cards or
judge validation.

- *Agreement.* JSONL stays the source of truth, the dashboard starts with four views, and there are no servers (no
  Langfuse).
- *Argument.* The minimal loop is what produced today's state. A 12/12 smoke test was read as a pass, though its 95%
  interval is [76, 100]. Two wrong diagnoses were caught only because the owner happened to be watching. Phases 0-3 take
  about a week; the real cost is discipline, and discipline is what stops wrong lessons from compounding. Version
  stamps and pre-registered plans cannot be added afterwards. Without them, nobody can tell later which change caused
  what.

**The autonomous self-evolving architect** will want the nightly agent to edit skills and lessons, judge with a VLM,
practise every night and adopt whatever scores better.

- *Agreement.* The goal is the same. Night practice is in this design, and autonomy grows over time.
- *Argument.* Self-judged improvement is fragile: ACE without labels fell below baseline, and RSE-Bench keeps only
  25-42% of the gain under ordinary noise. DGM gamed an unprotected evaluator; on a physical arm the equivalent is an
  overloaded servo, not a fake test log. At our trial rates "adopt what scores better" adopts noise (12 grasps cannot
  separate 88% from 95%). AOR, the same agent doing the same work, chased random failures and plateaued at 91%.

So this design does not forbid autonomy. It **prices** it. A change class becomes self-adopting once its measured
proposal accuracy and the judge's measured agreement justify it, and it loses that right at the first measured harm. If
the agent is as competent as the autonomous architect believes, the earned-autonomy rule will show it within weeks. If
not, the robot and the owner's trust do not pay for the mistake.
