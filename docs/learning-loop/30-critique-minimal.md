# 30. Round 2 critique from the minimal and robust stance (2026-12-16)

Sources: `21-design-autonomous.md` (D21), `22-design-evaluation.md` (D22), and my own `20-design-minimal.md` (D20).

## 1. Most serious flaws

### D21 (autonomous)

1. **Most of the ratchet is built long before it can be used.**
   - Level 2 needs ≥ 95% detector agreement on ≥ 50 labels. D21 §9 itself says 48/50 has a lower bound near 87%, so
     the bar is a point estimate on a sample too small to support it.
   - Level 4 needs ≥ 20 *confirmed causes*. Owner-confirmed causes arrive at a few per week at best.
   - Phases 4-6 (about 8 days plus 2 supervised weeks, §8) are therefore built months before their gates can open. Code
     that sits unused rots while skills change underneath it.
2. **Automatic lesson promotion counts noise as support.** Class B (§5) promotes a lesson after "≥ 3 supporting tasks
   across ≥ 2 days and no harmful". At an 88% base rate, three successes in a row happen 68% of the time with or without
   the lesson. `lessons_usage` records co-occurrence, not cause. Nearly every lesson will be promoted.
3. **Hardware wear buys evidence that still cannot decide anything.**
   - 70-80 grasps a night is about 2,000 a month on hobby servos (§9), several times today's use, and the gripper has
     already overloaded once.
   - One candidate per night with a 5-trial T3 and an SPRT that cannot separate 88% from 95% (R12 §5) mostly yields "no
     evidence".
   - The "one step at a time" parameter ABBA trials (§4, Phase 5) are the worst case: the effects are small, so they are
     undecidable, and the result is churn.
4. **Self-made T3 setups are confounded with the skill under test** (§4 stage 3c). "Place blue 1 cm from red" uses
   `place`, and `checks.py` then verifies the setup with the same perception. D21 §9 admits that self-made conditions
   are tidier than natural ones. A change can pass T3 while the natural failure persists, and it then gets adopted.
5. **Moving parameters out of the code (Phase 5) splits the truth.** Moving skill constants and even the order of recovery
   steps into `params.json` means every daytime edit has to touch two places. Risk classes are self-assigned, and the
   "ordering as configuration" idea makes skill behaviour harder for Claude Code to read.

### D22 (evaluation-first)

1. **Randomised lesson trials are too slow, and still noisy** (§5). A `trial` lesson loads on half of the eligible tasks
   and needs n ≥ 10 per arm *in its target stratum*. At a handful of planner tasks a week per stratum, that takes months.
   Meanwhile the robot deliberately repeats a mistake the system believes it has fixed, in front of the owner. And with
   n = 10, P(better) > 0.9 still fires on results like 9/10 vs 7/10.
2. **Ceremony lands on the scarcest resource: owner sessions.** Every daytime code edit first needs a diagnosis with two
   competing causes, a discriminating prediction and a pre-registered card (§4). In practice Claude Code will write
   cards after the fact to unblock work. Pro-forma cards are worse than none, because they make the diagnoser's
   "measured accuracy" a fiction.
3. **`sim_cubes.py` is a second implementation of `tool.py`** (§5 L0). It must model levels, hidden cubes, "must be on the
   table first", spread, and per-stratum failure injection, and it must be updated with every skill change. When it
   drifts, the planner suite reports wrong results. That buys protection against planner failures, which do not
   appear among the 17 logged failures.
4. **The frozen judge is too wide, so unlocking becomes routine.** `tools/judge/` includes `record.py`, `report.py` and
   `metrics.py`, "changed only by the owner" (§2). The owner does not write code; Claude Code does. Every new attempt
   field for a new skill, and every report layout fix, needs `judge unlock`. After a week it is a reflex click, and the
   protection is gone. (D20 tier D has the same flaw; see §3.)
5. **Automatic code reverts are unattended code changes** (§5 Rollback). A `git revert` triggered by a canary during the
   next daytime session can conflict with newer commits, or quietly undo a fix that a later commit depends on.

## 2. What the others do better, which I now adopt

From D21:
- **A goal predicate stated before acting** (§3), for example `{"red":"bowl","blue":"on:green"}`, checked by code at the
  end of the task and shown to the owner. It gives a real task-level outcome and makes misreadings (A1) visible. D20 only
  had the last call's `ok`.
- **A random audit of auto-judged successes** (§5). This measures false successes, the dangerous direction. D20 queued
  only failures, so its judge was never checked where it matters most.
- **Explicit `autonomy.json`.** Each mechanism records whether it is on or off, the measurement that justifies it, and an
  automatic drop of one level on any incident. That is a cleaner form of D20's "conditional phases".
- The **"nothing ran last night" alarm**, the **churn warning** (adoptions up, success flat), and **owner interventions
  per 10 tasks** as the autonomy metric.
- The **night abort list** (§5: grasp cap, cooldown, temperature, first guard trip, cube outside the map, load trend), if
  night arm use is ever turned on.

From D22:
- **Gate results stamped with a judge hash and ignored if it does not match** (§2). This is far more robust than D20's
  name-based diff check.
- **A diagnosis written before the owner label is seen, with one falsifiable prediction** (§4), in a light form: one line,
  "what result would show this is wrong". This gives the reflector a real hit rate.
- **The change record opened *before* testing**, holding the test plan and pass rule, with the verdict computed by code.
  Verdicts include an honest "adopted on owner judgement, unproven".
- **One success predicate per task family**, with outcomes for a new family recorded as `unknown` until it has been
  checked against 20 owner labels (§7).
- **Owner stop/reset as ledger events**, **refusals counted as failures**, and **a calibration hash that changes without a
  change record becomes an H4 event**.

## 3. What I concede from D20

1. **My tier D was too wide.** I froze `classify.py`, `report.py` and the ledger writer, which is exactly the D22 flaw
   above. The kernel should be only the outcome predicates, the symptom rules, the gate/SPRT verdict code and the
   `arm_server` guards. Writers and the report change freely, protected by a schema check.
2. **Free-form proposals could not be scored.** Without a prediction written in advance, "the reflector's hit rate" in
   D20 §6 was not measurable.
3. **I dismissed the night canary too strongly.** D21 §10 is right that daytime edits can regress silently between
   sessions. A small canary armed by the owner each night (12-24 grasps, SPRT) is cheap insurance, and its trigger
   should be 5 clean supervised smokes, not 3 weeks.
4. **`ok_auto` was too weak** as the task outcome; the goal predicate replaces it.

I keep: JSONL as the only store, with SQLite only as an optional derived cache; no planner simulator, `params.json` or
randomised lesson trials until their triggers trip; no automatic code adoption and no automatic code reverts.

## 4. Revised recommendation: the merged architecture

- **Records.** `figures/llm/ledger/YYYY-MM.jsonl`, append-only, copied nightly to a second drive. Each record carries
  `robot`, `vid` (git, dirty diff, rules/notes/calibration hashes, model) and `judge_sha`.
  - Kinds: `task_start` (sentence, goal predicate), `call`, `attempt` (from `tool.py`), `task_end`, `event`
    (hardware, guard trip, stop, reset), `label`, `change`.
- **Preflight** before any motion: cameras, servos, temperature, calibration hashes, not frozen. Refuses and explains.
- **Judge kernel (narrow, hash-pinned).** Outcome predicates per task family, symptom rules, gate and SPRT verdict code,
  and the `arm_server` guards. Changing it needs a commit naming the owner's approval. Gate results are valid only with
  the pinned hash.
- **Report** from JSONL at `/report`:
  - headline with a "nothing ran" alarm
  - capability board (Wilson lower bound; solved / improving / open / regressed)
  - failure Pareto
  - change timeline with proven or unproven verdicts
  - task drill-down
  - label queue: failures, the reflector's questions, and 5 random auto-successes a day
  - trust panel: judge false-success rate, reflector hit rate, interventions per 10 tasks
- **Nightly (arm off by default).** Ingest, classify, metrics, perception replay, then a read-only reflector. It writes
  at most 3 proposals, each with symptom, two candidate causes, one falsifiable prediction and the smallest change, all
  before it sees owner labels.
- **Change records** opened before testing: hypothesis, pass rule, gates T0 → T1 (perception replay) → T3 (≥ 2 prior
  failures, ≥ 4/5) → T4 SPRT smoke. The verdict is computed by code. Merges and reverts are done by Claude Code with
  the owner's yes.
- **Knowledge.**
  - per-skill `NOTES.md` of validated fixes (condition, cause, fix, evidence)
  - ≤ 12 owner-approved planner notes, with before/after rates of their target code and automatic disabling on harm
- **`autonomy.json`.**
  - Night canary: owner-armed, ≤ 24 grasps, D21's abort list. Unlocked after 5 clean supervised smokes.
  - Automatic lesson promotion and parameter adoption within ranges: unlocked when the false-success upper bound is
    ≤ 5% on ≥ 100 audits.
  - Automatic code adoption: not planned.
  - Any incident drops a level.
- **Deferred, with triggers:** episode retrieval (planning ≥ 20% of failures), planner simulator (rules change > 2× a
  month), `params.json`, VLM grader (≥ 300 labels), LeRobot episodes (grasp ≥ 95% and a decision to train), SQLite
  (report takes > 5 s to build).

**First 3 build steps**

1. **Records and preflight (about 1 day):** `ledger.py`; the header in `robot.py` with sentence, goal predicate, `vid` and
   `robot`; attempt telemetry from `tool.py`; event records; backfill; nightly copy.
2. **Judge v1 and report (about 2 days):** predicates for move/stack/out/in, symptom rules, hash pinning, capability
   board, Pareto, drill-down, one-tap verdict and the audit queue.
3. **Nightly loop and change protocol (about 1.5 days):** scheduled job, perception replay from `top_truth.json`,
   read-only reflector with structured proposals, the change-record template, and the session-start ritual in the
   project's CLAUDE.md.

## 5. Questions only the owner can decide

1. **Unattended arm use at night.**
   - Options: (a) never; (b) an owner-armed canary of 12-24 grasps that checks for regressions; (c) armed practice of 40-80
     grasps, including validating candidates.
   - The price: (c) adds about 2,000 grasps a month of servo wear.
   - **Recommend (b)** after 5 clean supervised smokes. Revisit (c) only once the judge's false-success rate is
     measured.
2. **Who adopts changes.**
   - Options: (a) the owner says yes to every merge; (b) parameters inside ranges the owner declared and planner notes
     can auto-adopt once trust is earned, while code still needs a yes; (c) code auto-adopts with a morning veto.
   - **Recommend (a) now and (b) as the target.** (c) is unlikely to earn its trust bar at our failure rates (D21 §10
     concedes this).
3. **Daily labelling budget.**
   - Options: (a) about 0 minutes; (b) 2-3 minutes (one-tap task verdicts plus 5 audits); (c) 10 minutes or more.
   - Under (a) no autonomy ever unlocks, and the system is reporting only. Under (b), 100 audits take about 20 days.
   - **Recommend (b).** It is the cheapest input that makes every other mechanism trustworthy.
