# 21. Design: an autonomous, self-improving experience loop (stance: AUTONOMOUS)

Date 2026-12-16. Inputs: `00-context.md`, `10-research-agent-memory.md` (R10), `11-research-robot-learning.md` (R11),
`12-research-evaluation.md` (R12), and the current code (`robot.py`, `tools/llm/*.py`, `arm_server.py`).

Goal: the arm improves every day with almost no owner effort. It records everything, practises at night, writes its own
lessons, tunes its own parameters, adopts its own code changes within a fenced scope, and gathers training data. The
owner keeps the hardware healthy, labels a few photos, and vetoes anything wrong in the morning report.

The design rests on one idea: **autonomy is a ratchet earned by measured trust, not a setting.** Each automatic mechanism
starts switched off and is unlocked only when the thing it depends on (the success detector, the diagnoser, the
practice reset) has been measured against the owner and passes a stated bar. Any incident moves the ratchet back down.

---

## 1. Principles

**P1. The judge is not the learner.** Outcomes come from code that reads the camera and sensors, never from the LLM
that acted or proposed. The ledger writer, outcome checks, gate runner and `arm_server.py` guards form a *trust kernel*
that the improver cannot edit. *Evidence:* DGM gamed its own evaluator (removed hallucination markers, faked a test log,
R10 §2); ACE without labels fell below the no-memory baseline (R10 TL;DR); every robot system with real gains had a
trusted cheap outcome check (R11 TL;DR 2).

**P2. Keep raw experience forever; load only a little** (lessons under 40 lines, at most 3 retrieved episodes).
*Evidence:* production systems converged on "files on disk, small index, detail on demand" (R10); raw-trajectory reuse
often beats distilled skills (SkillEvolBench); PragmaBot retrieval 89 % vs 74 % for dumping all memories.

**P3. Memory changes are deltas applied by code** (ADD/EDIT/VOTE/RETIRE; a script refuses batches losing > 25 %).
*Evidence:* ACE collapse 18,282 to 122 tokens; Dynamic Cheatsheet truncation; OpenClaw's loss cap (R10 §3.3).

**P4. Hardware failures are alarms, never lessons.** A deterministic classifier runs before any reflection; H-category
events stop the arm and notify the owner. *Evidence:* USB dropouts, lost 12 V and lost calibration files in our own
history (00-context); OK-Robot's 7.5 % hardware long tail (R11 §3); R10 failure-mode table.

**P5. Validate a change on its own failure condition, then guard against regressions sequentially.** Global A/B is
unaffordable (88 to 95 % needs about 250 grasps per arm, R12 §5). Targeted reproduction (T3, at least 4/5) plus an SPRT
smoke test (about 17 grasps) plus a rolling canary is affordable, and the robot can run all three itself at night.
*Evidence:* R11 §6 tiers T0-T4; R12 SPRT simulation (3 % false alarm, 83 % detection of a drop to 80 %).

**P6. The robot resets itself, so the night is free arm time.** `out all` then `in all` returns the scene to a known
state; about 70 grasps fit in 30 minutes. *Evidence:* AutoEval ran about 850 episodes per 24 h with about 3 human
interventions once reset and detection were trusted; EFM practice beat 4x more demos (R11 §4).

**P7. No code change for a failure seen once** (unless safety-related), and one hypothesis per change. *Evidence:*
Act-Observe-Rewrite's failure modes (chasing random failures, confident wrong diagnoses, a refactor breaking place via a
shared parameter) match ours; our own first diagnosis was wrong at least twice (00-context).

**P8. Human corrections are the most valuable signal and are stored as such.** `owner_said` sits next to every automatic
diagnosis, and their agreement rate is the measured trust that unlocks autonomy. *Evidence:* RECAP labels human
corrections always good; LYRA "LLM-only feedback is limited"; REFLECT real-robot explanation 68.8 % (R11 §1).

---

## 2. Components and data flow

Processes: `arm_server.py` (motors, guards), skills (`tool.py`, `cubes.py`, `stack.py`), the planner (`robot.py`),
the nightly orchestrator `tools/learn/night.py` (Windows scheduled task), and short `claude -p` improver sessions it
launches. The **trust kernel** (read-only to every improver, hash-pinned in `learn/kernel.json`): `arm_server.py`
guards, the ledger writer `tools/learn/ledger.py`, outcome rules `checks.py`, taxonomy rules `classify.py`, the gate
runner `gates.py`, and the sealed offline cases.

**Raw, append-only (gitignored, `figures/llm/ledger/`):**

| File | Writer | One line per |
|---|---|---|
| `tasks.jsonl` | `robot.py`, `cubes.run`, practice runner | task start header (sentence, kind, `version` tuple per R12 §2, layout id, night/day, lamp brightness) and task end (outcome by `checks.py`, minutes, cost) |
| `calls.jsonl` | ingest from `brain/*.jsonl` | skill call (tool_use_id, verb, args, ok, said, seconds, scene after) |
| `attempts.jsonl` | `cubes.pick/place` via `tool.py` (fixes R12 gap 3) | grasp+place, all fields of today's `log` plus `category`, `phase`, photo paths |
| `events.jsonl` | `arm_server` freeze/alarm, camera thread, health check | hardware or guard event |
| `labels.jsonl` | dashboard gallery clicks, morning-report replies | owner verdict or cause, `source=owner` |
| `changes.jsonl` | adopter | change applied/reverted, with gate evidence |
| `episodes/` | `tool.py` | LeRobot-format episode per grasp (joints, both cameras, success flag, `correction` flag when the owner intervened) |

`ledger.db` is the R12 §3 schema verbatim, plus three tables: `lessons_usage` (which lessons were in the prompt of which
task), `practice_sessions`, and `trust_metrics` (detector and diagnoser agreement over time).

**Authored experience (git-tracked, `learn/`), the only things the improver may write outside a candidate branch:**

- `lessons.json`: items `{id, text<=2 sentences, scope: planner|skill:<name>|object:<colour>, applies_to_files, sha,
  status: hypothesis|probation|confirmed|retired, evidence: [run ids], helpful, harmful, created_by, owner_ok}`.
- `params.json`: every tunable number the improver may touch, each with `value, min, max, step, risk: A|B|D, owner`.
  Examples: close-look trigger distance, `DROP` heights, free-spot clearance, `spread` strength (risk B); `SQUEEZE`,
  speeds, `HOT`, `FLOOR`, `LO/HI` are listed with risk D, meaning only the owner changes them. The skills read
  params from this file; anything not listed is not tunable.
- `objects.json`: per-object facts learned from runs ("pink read as red when lamp off; confirm with wrist"), same
  lesson schema, scope `object:*`.
- `capabilities.json`: task families with `k, n, wilson_lo, last_tested, suite: regression|progression`, flipped only by
  gate runs (Anthropic harness "only flip passes").
- `macros/`: promoted multi-call plans (a `tool.py` subcommand plus a replay test), at most 10.
- `autonomy.json`: the current ratchet level per mechanism, with the measurements that justified it.

---

## 3. During a run

**Recorded.** `robot.py` writes the header (sentence, model, version tuple, injected lesson and episode IDs, params
hash). Every skill call writes attempt telemetry under a run id; `checks.py` then assigns a symptom code (R12 §4). At task end, `checks.py` compares the final `look` with the goal parsed from the sentence (the planner states
its goal as a scene predicate before acting, e.g. `{"red": "bowl", "blue": "on:green"}`; the check is code, the predicate
is shown in the report so the owner can spot a misreading, category A1).

**Online use of experience** (bounded, with provenance):

1. **Lessons.** `confirmed` lessons whose scope matches the verbs/colours likely needed, plus up to 5 `probation`
   lessons marked as such, under a 40-line budget. Each carries its ID so the transcript shows which ones the planner
   cited.
2. **Episodes.** Top 3 past tasks by sentence + start-scene similarity (keyword plus a small embedding; scene summarised
   as `colour:place:level`), each with its call sequence, outcome and a one-line scene difference. Failures included
   when they are the nearest match, labelled as failures. Formatting is varied slightly to avoid Manus's few-shot rut.
3. **Object facts** for the colours in the scene.
4. **Skill-level recovery** stays in code (re-look, wrist close look, spread a neighbour); its ordering lives in
   `params.json` so it can be tuned without code edits.
5. **Ask when uncertain.** If the goal predicate has more than one reading, the planner asks in the UI (KnowNo idea).

In-context hygiene from Manus: failed results stay verbatim in context; tasks over 5 calls keep a short checklist.

---

## 4. After the fact: the nightly loop

**Trigger.** A scheduled task at 02:00 runs `night.py`; a light pass (stages 2 and 4, no arm) also runs when
`robot.py` exits after a failure. Stages run in order; each writes its output first, and any stage can end the night.

1. **Health (kernel, deterministic).** Arm server up, both cameras deliver frames, `cameras.json`/`workspace.npz` hashes
   unchanged, servo temperatures below 45 C, no STOP file, 6 cubes visible, owner's "night practice armed" flag set
   in the UI that day. Failure: no arm use tonight, alert in the report.
2. **Ingest and classify (kernel).** Rebuild `ledger.db`; assign symptom codes by rule; flag hardware events; compute
   metrics and Wilson intervals; update `trust_metrics` from new owner labels.
3. **Practice (arm, 20-40 min, only at ratchet level 3+).** A practice plan chosen by code, not by the LLM:
   (a) T4 canary: one `out all` + `in all` with the current version, results fed to the SPRT;
   (b) validation trials for candidates from previous nights (T3 targeted reproductions, ABBA paired trials of a
   parameter change);
   (c) 1-2 progression tasks (5-tower, sort two colours). The robot creates T3 conditions itself with existing skills
   ("place blue 1 cm from red"); `checks.py` verifies the setup from the camera, and a failed setup is discarded.
4. **Reflect (LLM, `claude -p`, read-only tools, about 10 min).** REFLECT-style progressive diagnosis over the day's
   failures: first which call failed (transcript), then which phase (attempt fields), then photos. Output per failure:
   `{failure_id, cause_hypothesis, layer: perception|logic|parameter|plan, confidence, evidence}` written to
   `failures` (`level=cause`). Clusters by symptom x stratum become candidates at count >= 2 (1 if safety). It also
   proposes lesson deltas with evidence run IDs and votes on existing lessons using `lessons_usage`.
5. **Propose (LLM, in a git worktree, bounded).** One change per candidate cluster, smallest kind first: lesson, then
   parameter within range, then a bounded diff to one function in a non-kernel file. Each proposal file
   names cluster, hypothesis, expected effect, risk class, files and its T3 recipe. A PreToolUse hook limits the
   patcher's edits to allow-listed paths in its worktree; it cannot run the arm.
6. **Validate (kernel, `gates.py` from the main checkout, never from the candidate branch).** T0 static + kernel hash
   check; T1 offline replay (perception on labelled photos, planner on the symbolic cube simulator with 3 trials,
   pass^3, includes *sealed* cases the improver never sees); T2 dry motion if motion paths changed. Passing candidates
   are queued for the next night's practice stage (T3, SPRT).
7. **Adopt or revert (kernel).** Applies the rules in §5; writes `changes.jsonl`; updates `capabilities.json`.
8. **Report.** `reports/<date>.md` and the dashboard: what ran, what changed, what is waiting for the owner.

**Weekly:** lesson ablation on the offline planner set (groups that don't help are downvoted), retire lessons unused
for 30 days, re-flag lessons whose files changed, re-measure detector agreement, re-test the regression suite.

---

## 5. Change control

| Class | What | Applied how | Validation | Rollback |
|---|---|---|---|---|
| A: automatic | ledger, metrics, symptom codes, dashboards, episode index, new lessons as `hypothesis`, votes, retirement of lessons with harmful > helpful + 2 | immediately by code | schema check, 25 % loss cap | git revert of `learn/` |
| B: automatic with gates | lesson promotion to `confirmed` (>= 3 supporting tasks across >= 2 days and no harmful); parameter changes of risk B within declared range, one step at a time; perception thresholds; new offline cases; macros | candidate -> T1 -> night ABBA/T3 -> SPRT pass -> `probation` 3 days -> adopted | regression suite 100 %, sealed set no drop, process metrics paired test | automatic on canary drop (> 2 SE below previous version on rolling 50, per stratum) |
| C: automatic adoption with veto (ratchet level 4) | bounded diff in one function of a skill file (`cubes.py`, `stack.py`, `tool.py` minus guards) that does not touch any risk-D constant, speed, force or collision logic | T0-T3 + SPRT, then adopted on `probation` for 3 days; listed at top of the morning report with a one-click veto | as B plus T3 >= 4/5 on the target condition and no new failure category | veto or canary = `git revert`, candidate archived with its evidence |
| D: owner only | `arm_server.py`, guard constants (`LO/HI`, `FLOOR`, `HOT`, stall), `SQUEEZE`, speeds, gripper force, calibration files, the kernel (checks, classifier, gates, ledger writer, sealed cases), `autonomy.json`, budgets | proposal only, with evidence | owner reviews and runs | owner |

**Anti-cheating measures.**
- `kernel.json` lists SHA-256 of every kernel file; `gates.py` refuses to run if any differ from the main branch, and
  T0 rejects any diff touching them. The improver's PreToolUse hook blocks writes outside allow-listed paths.
- Outcomes are computed only from camera/sensors by kernel code; the planner's final paragraph is never a grade.
- Sealed offline cases (20 % of labelled photos, chosen by the kernel) are not readable by improver sessions; a change
  that improves the visible set but drops the sealed set is rejected as overfit.
- Random audit: each night 5 auto-scored "successes" go to the owner's gallery queue; the false-success rate is the
  first number in `trust_metrics`. If it exceeds 5 %, the ratchet drops below level 3.

**Anti-drift.** Lesson budget hard-capped; each lesson cites evidence and the file SHA it concerns; staleness re-flag
on code change; weekly ablation; macros capped at 10; parameter changes move one step at a time and must stay inside
the owner's declared range; probation windows; everything in git, so "the robot as of last Tuesday" is one checkout.

**Hardware protection for unattended practice.** Only at ratchet level 3 and only if the owner armed it that day.
Kernel-owned budgets: at most 80 grasps, 60 s cooldown every 12; stop at any servo above 50 C, the first guard trip,
2 consecutive failures, a cube leaving the workspace map, or peak gripper load 20 % above its 30-day median (a wear
sign, reported as hardware). At most one candidate per night, only after T2 dry motion; its first *new* failure
category reverts to baseline. A lamp on a smart plug fixes lighting; frame brightness is logged as a stratum.

**The autonomy ratchet (`autonomy.json`).**

| Level | Unlocks | Requires (measured, rolling) |
|---|---|---|
| 0 | recording, metrics, report | Phase 0 done |
| 1 | class A, lesson injection as hypothesis | 2 weeks of clean ledger, owner labels >= 50 |
| 2 | class B on offline gates + daytime trials | detector agreement with owner >= 95 % on >= 50 labels |
| 3 | unattended night practice, class B adoption | 10 supervised practice nights, no guard trip, reset success >= 95 % |
| 4 | class C with veto | diagnoser cause agreement with owner >= 70 % on >= 20 confirmed causes; 4 weeks at level 3 without a revert by the owner |

Any guard trip, owner veto of an adopted change, or audit failure drops one level automatically.

---

## 6. Measuring progress and the dashboard

A `/progress` page in `ui.py` plus the morning report, built from `ledger.db` and frozen into `metric_snapshots`.

1. **Morning card.** Grasps practised, canary SPRT state, adopted/reverted/vetoable changes with evidence, hardware
   alerts, 5 photos to label. One screen, under 3 minutes of owner effort.
2. **Capability board ("what's solved").** Each task family with `k/n [Wilson]`, "solved" when the 95 % lower bound
   is >= 90 % over the last 30 trials (R12 §5), pass^3 for planner tasks, last tested date. Progression items in grey.
3. **Failure Pareto by week.** Shrinking bars show a fix working; the long tail is expected (OK-Robot).
4. **Change timeline.** Rolling success and seconds per cube with a marker per change (hypothesis, T3, SPRT, author).
5. **Learning velocity.** Adopted changes per week by class, their measured effect, and reverts. If velocity is high
   and the success curve is flat, the loop is churning: reported as a warning.
6. **Autonomy and owner cost.** Ratchet level, owner interventions per 100 grasps, owner minutes per day, detector
   and diagnoser agreement curves: the honest "is it getting more autonomous" metric.
7. **Speed, cost, drill-down, gallery** as in R12 §6.

Speed is never optimised on its own: a speed-motivated change must show success non-inferiority on the SPRT first.

---

## 7. Generalising beyond cubes

The loop is task-agnostic if every skill honours one **skill contract**: returns `{ok, said, seconds, scene}`, writes
an attempt record with phase-level fields, declares its tunables in `params.json`, and ships a `check()` (code success
condition, Distilling Down style) and a `setup()` recipe for creating its typical failure conditions. A new skill (open a
drawer, wipe a spot, hand an object to the owner) enters at ratchet level 0 for that skill regardless of the global level.

- **New objects** inherit class-level facts as `hypothesis`; their automatic check is trusted only after about 20
  owner-labelled photos.
- **New tasks.** A task family is added to `capabilities.json` in the progression suite with a goal-predicate template;
  night practice samples it; it "graduates" to the regression suite when solved.
- **Another robot.** `robots/<name>/` holds its own kernel (guards, limits, calibration, `kernel.json`), params and
  ratchet. Lessons carry a `robot` scope; planner-level and object-level lessons transfer as `hypothesis` (they describe
  the world, not the motors), skill-level lessons do not transfer automatically. The ledger gains a `robot` column;
  the house-level files (`objects.json`, a `places.json` for the bowl, desk, shelves) are shared.
- **Learned policies.** Every grasp is logged as a LeRobot episode with a code-verified success flag. At about 500
  verified successes per skill, a weekly job trains a small ACT policy for that low-level skill and enters it as a
  candidate variant under the same gates (Distilling Down: 67.0 % vs 33.8 %, sim). The LLM stays the planner.

---

## 8. Build order

| Phase | Effort | Delivers on its own |
|---|---|---|
| 0. Ledger fixes | 1 day | sentence header + version tuple in `robot.py`; `attempts.jsonl` from `tool.py`; `ledger.py ingest` with backfill; symptom rules. Every later phase depends on this; even alone it answers "what happened" |
| 1. Report + dashboard | 2 days | nightly deterministic job (health, ingest, metrics), morning report, views 2-4 and the gallery; owner starts labelling |
| 2. Kernel + gates offline | 3 days | `kernel.json`, PreToolUse write hook, perception replay on `top_truth` and labelled photos, symbolic cube simulator with fake `bot.ps1`, sealed set |
| 3. Lessons + retrieval | 2 days | `lessons.json` with delta applier, reflector proposing deltas, episode retrieval in `robot.py` (level 1) |
| 4. Night practice | 3 days + 2 supervised weeks | practice runner with budgets and abort rules, SPRT canary, self-created T3 setups, lamp; level 3 after trust bar |
| 5. Parameter tuning | 2 days | `params.json` refactor of skill constants, ABBA paired trials at night, process-metric tests (level 2-3) |
| 6. Code proposals | 3 days | patcher in worktrees, adopt-with-veto, auto-revert (level 4 when earned) |
| 7. Distillation | 1 day now, training later | LeRobot episode logging from Phase 0; first policy candidate when data suffices |
| 8. Second task family | per task | proves the skill contract; drawer or sorting by colour |

Phases 0-3 are useful even if the autonomy never gets past level 1.

---

## 9. Risks and how the design fails

- **The success detector is wrong in the dangerous direction.** False "success" lets bad changes through and makes
  practice look better than it is (AutoEval's main error). Mitigation: audits and the 95 % bar, but with few labels the
  bar is measured with a wide interval; at 50 labels, 48/50 has a lower bound near 87 %.
- **Practice wears the hardware.** 70 grasps a night is 2,000 a month on hobby servos; the gripper overload incident
  already happened. Budgets and the load-trend alarm reduce but do not remove this; the owner must accept servo
  replacement as a running cost.
- **Night is not day, and self-made test conditions are tidier than natural ones.** T3 can pass while the natural
  failure persists; lighting strata and the Pareto board are only partial backstops.
- **Approval fatigue.** If the owner rubber-stamps reports, the veto is fiction; counting vetoes shows it, cannot stop it.
- **Local optimum and churn.** AOR stalled at 91 %; our long tail will make most proposals marginal. The learning
  velocity warning catches churn; past about 95 % the loop should mostly propose nothing.
- **Complexity.** About 3 weeks of work, many moving parts; a broken orchestrator silently stops learning, so the
  report must say "nothing ran last night" loudly.
- **Diagnoses compound.** A wrong cause that becomes a lesson changes future behaviour, which changes future evidence.
  Hypothesis status, votes and weekly ablation limit this; RSE-Bench says noisy records keep only 25-42 % of the gain,
  so the realistic payoff is smaller than the research headlines.

---

## 10. Where the other architects will disagree

**"Minimal and robust": "a ledger and a morning report are enough; the human and Claude Code decide every change."**
Agreed for Phases 0-1, which are their whole design. We differ on where safety comes from: for them, a human reading
each change; for me, scope (class D untouchable, kernel hash-pinned), gates on code-verified outcomes, and automatic
revert. Human review of every diff caps improvement at the hours the owner sits with Claude Code, which is exactly the
bottleneck 00-context names. The ratchet means my design *is* theirs until evidence earns more, and falls back to
theirs after any incident.

**"Evaluation-first / safety": "nothing adopts automatically until the evaluator is proven, and the arm should not run
unattended."** I accept their premise and make it operational: every unlock in `autonomy.json` is an evaluation result
(detector agreement, diagnoser agreement, reset success, incident-free nights), not a date. Where we differ: they may
want sign-off even for in-range parameter steps and night canaries. I argue the canary *is* the safety mechanism: a
nightly unattended SPRT is the only way to catch silent regressions from Claude Code's own daytime edits, and without
night practice the robot gets about a tenth of the evidence. A self-reset `out all`/`in all` carries daytime risk minus
a watcher; budgets, abort-on-first-trip and the load-trend alarm replace the watcher.
I concede one point in advance: class C (self-adopted code) is the most fragile part of this design and may never earn
level 4 at our failure rates. The design is still worth it, because levels 1-3 deliver most of the value: lessons,
retrieval, tuning inside safe ranges, and a nightly measurement of whether the robot is getting better.
