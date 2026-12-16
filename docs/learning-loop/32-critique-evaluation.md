# 32. Critique and revision from the evaluation-first stance (2026-12-16)

Reviewed: `20-design-minimal.md` (M) and `21-design-autonomous.md` (A), against my `22-design-evaluation.md` (E).
All three share the core: sensor-based outcomes, a frozen frame, hardware never becoming lessons, Wilson intervals.

## 1. Most serious flaws

### Minimal (20)

1. **The dangerous error is never measured.** Only failures and questions reach the label queue (M §6 view 6,
   §9.4). An auto "success" that is really a cube on the bowl rim is never shown to the owner. So the false-success
   rate stays invisible, and that is AutoEval's main error type (R11 §4). The headline success rate ("owner-confirmed
   where labelled, otherwise `ok_auto`", M §6.1) is therefore biased toward `ok_auto` exactly where `ok_auto` is wrong.
2. **A new classifier silently rewrites the evidence for old decisions.** P1 says a better classifier "relabels all of
   history for free". Editing `classify.py` recomputes the Pareto chart and the before/after rates behind every past
   `change` record (§6.4). A fix adopted because G1 dropped from 8 to 2 can lose that evidence overnight, with no
   record that the yardstick moved. Verdicts need a classifier-version stamp and must be frozen when they are decided.
3. **Silent regressions from daytime edits.** There is no scheduled real-arm measurement. T4 runs only with the owner
   present and only for tier-C changes (§5), and the trend flag is confounded (§9.8). Suppose an uncommitted perception
   tweak drops bowl picks from 90% to 80%. Nobody notices until someone happens to run a smoke test. This is the
   "silent regressions over weeks" row in R10 §6.
4. **Planner notes go live with one click and no gate, and are then judged on confounded data.** A note is
   auto-disabled only if *its own target code* gets worse over 10+ everyday tasks. Example: "always `spread` before
   picking from the bowl" cuts G3 failures but adds about 40 s and nudges towers. Neither side effect is the note's
   target code, so the note survives.
5. **The frozen-frame check passes on a commit string that Claude Code writes itself** (`owner-approved:`, §5). A
   casual "go ahead" in chat becomes a SQUEEZE change that passes T0. That accident, an agent over-reading loose
   approval, is exactly the one the check should stop.

### Autonomous (21)

1. **The actor writes its own success criterion.** The planner states a goal predicate, and `checks.py` grades against
   that predicate (A §3). Misread "put pink on blue red" as `{"pink":"on:red"}`, execute it well, and the run is
   graded a success. An A1 misreading becomes a recorded win, and during unattended practice nobody reads the
   predicate. Kress-Gazit (R12 §1) says criteria must come from someone other than the party being evaluated.
2. **Self-made T3 setups are not the condition under test** (§4.3). The robot sets up "blue 1 cm from red" with the
   same `place` skill and checks it with the top camera. Close-look corrections of 0.7-0.8 cm (R12 §4, P2) show that the
   camera's error is about as large as the gap. Many "1 cm" setups will really be about 1.6 cm, so the fix scores 4/5
   on easier cases while the natural failure remains.
3. **In-range parameter steps add up to drift.** Class B adopts one step at a time after an SPRT pass (§5). That SPRT
   (0.95 vs 0.80) cannot see a drop from 92% to 89%. Ten such steps in a month add up to a real loss, each one
   individually "validated". Nothing caps the total distance from the owner's baseline.
4. **Promotion and revert rules respond to noise.**
   - A lesson is confirmed after "≥ 3 supporting tasks" (3/3 has a Wilson lower bound of 44%), and "supporting" is
     decided by the reflector's own votes.
   - The nightly canary ("> 2 SE below on rolling 50, per stratum") checks again and again across strata. That kind of
     repeated peeking breaks the error rate (STEP, R12 §1), so false reverts will make the ratchet flap.
   - The 95% detector bar on 50 labels has a lower bound of about 87%, which A itself admits.
5. **Hardware and owner cost are understated.**
   - 80 grasps a night is about 2,000 a month on hobby servos that have already overloaded once.
   - There is no collision signal yet (R12 §4 M3), so a swept tower at 2 a.m. does not stop the run.
   - Level 3 needs "10 supervised practice nights", which contradicts "almost no owner effort".

## 2. What they do better, and what I now adopt

**From M:**
- JSONL only, until building the report takes more than 5 s. I drop my upfront SQLite schema.
- A **`question` proposal kind** ("at 14:03, did pink fall off the rim?"). It is the cheapest use of the owner's eyes,
  which is where our good diagnoses came from.
- A proposal budget: 3 per night, 5 open at most, 14-day expiry.
- **Trigger-gated components.** Build a part only when it can name a logged failure it would have caught. The planner
  simulator and episode retrieval wait, because logged failures are in grasp, reach and visibility, not planning.
- Best-effort telemetry that never stops the arm; a ledger-schema check at T0; a nightly backup; a `robot` id in every
  record from day one.
- **No unattended revert of motor code.** An automatic revert is itself an unattended code change. Data (notes,
  parameters) may auto-revert. A failing code version is instead blocked from arm runs, and the revert command is
  printed for the owner.

**From A:**
- **Sealed offline cases** the improver cannot read, to catch overfitting.
- `params.json` as the only tunable surface, with risk classes.
- A **load-trend wear alarm**, and lamp brightness as a stratum.
- A churn warning (high learning velocity with a flat success curve).
- A skill contract with `check()` and `setup()`, and a ratchet level per new skill.
- The planner's goal predicate, kept as a *claim* to compare against, never as the grade.

## 3. What I concede

- **Too heavy for one owner.** Per-lesson change cards, randomised lesson trials (at a few tasks a day, n ≥ 10 per arm
  per stratum takes months, so nothing is ever confirmed), eight views, and the timed `judge unlock`.
- **"Earned autonomy at 7/10 better verdicts" never fires.** With an 88% base rate, most honest verdicts are "no
  evidence". The autonomy worth having is narrower: in-range parameter steps under a drift cap, plus canary measurement.
- **Discriminating predictions usually need the owner to set up a scene.** They stay as a required field, because they
  cost nothing to write. They are scored only when evidence arrives naturally or through a `question`.
- **Automatic `git revert` of code** (E §5) is withdrawn.

## 4. Revised recommendation: merged architecture

- **Ledger:** one append-only JSONL with kinds `task_start`, `call`, `attempt`, `task_end`, `hw`, `label` and `change`.
  Every record carries `robot`, `vid` (git, diff, rules, notes, params, calibration, model) and `judge_vid` (checks,
  classify, metrics, replay). Writes are best-effort. Schema-checked at T0 and backed up nightly.
- **Judge:**
  - Contents: the `arm_server` guards, `ledger.py`, `checks.py`, `classify.py`, `metrics.py`, `replay.py` and the
    sealed cases.
  - Protection: hash-pinned, plus a PreToolUse hook. A gate result carrying an unapproved `judge_vid` is void.
  - Changes come only from the owner, in chat, never through markers Claude Code writes.
- **Outcomes:**
  - Program runs: the goal comes from the command.
  - Planner tasks: the planner's predicate plus a separate tool-free parse of the sentence. If they disagree, the
    outcome is `unknown` and goes to the owner.
  - The owner gives a one-tap verdict after each planner task.
- **Labels:** about 2 minutes a day. The queue holds failures, `unknown`s, reflector questions, and **3 random
  auto-successes**, so the false-success rate gets measured.
- **Metrics:** k/n with Wilson intervals. "Solved" means the lower bound is at least the target. Owner interventions are
  counted per 10 tasks. Verdicts are frozen with their `judge_vid`.
- **Experience:**
  - Skill code, plus a `NOTES.md` per skill: condition, cause, fix, evidence.
  - `params.json` with risk classes A/B/D and a drift cap.
  - At most 12 planner notes with IDs and counters, edited only by code-applied deltas.
  - Raw episodes, with a LeRobot export.
- **Nightly:**
  - Deterministic first: ingest, classify, metrics, replay (including sealed cases).
  - Then a read-only reflector writes at most 3 proposals (`question`, `note`, `param` or `code`). Each names two
    competing causes and cites evidence ids.
  - A one-page report with 5 views: headline, capability board, Pareto, change log with the reflector's hit rate, and
    the label queue.
- **Change control:**
  - Notes: one owner click. Disabled automatically on a harm flag.
  - Risk-B parameters: one step per night, auto-adopted only once canaries run unattended, with a morning veto, the
    drift cap and automatic revert.
  - Code: owner approval plus T0, T1, T3 and the SPRT. A regression blocks the version; the owner reverts.
  - Risk-D items: owner only.
- **Night arm use:**
  - Armed by the owner each night.
  - A canary only: one `out all` + `in all` on main, at most 24 grasps under the SPRT, at reduced speed. It stops on any
    `hw` event or load alarm.
  - Allowed only after 2 weeks of supervised smokes with no incidents.

**First 3 build steps:**
1. **Records and preflight (one session).** `ledger.py` with `robot`, `vid` and `judge_vid`; the sentence header;
   `tool.py move/stack` telemetry linked through an env-var task id; backfill; backup; a preflight that refuses to run
   on camera, bus, temperature or calibration-hash faults.
2. **See and label (one session).** Versioned `classify.py` and `metrics.py`; a report with the 5 views; the one-tap
   verdict; a label queue that includes the random successes; `capabilities.json`.
3. **Freeze the judge and gate changes (1-2 sessions).** Hash pins and the hook; `replay.py` on `top_truth.json` and
   labelled looks, with a sealed 20% split; `tool.py smoke` with the SPRT; frozen `change` records and `NOTES.md`; then
   the read-only nightly reflector with its proposal cap.

## 5. Questions only the owner can decide

1. **May the arm move while nobody is watching?**
   - (a) Never.
   - (b) Canary only: at most 24 grasps on the adopted version, armed per night, after 2 clean supervised weeks.
   - (c) Full practice with candidate trials, about 80 grasps a night.

   **Recommend (b).** It catches silent regressions, which (a) cannot, at about a quarter of the wear of (c). Revisit
   (c) after a month of clean canaries.
2. **What may change without your click?**
   - (a) Nothing.
   - (b) Risk-B parameters, one step per night within your ranges and a total drift cap, with a veto and automatic
     revert.
   - (c) Also bounded code diffs, with a veto.

   **Recommend (b).** Parameters are data, so a rollback is exact. Code autonomy has no measurable track record at our
   failure rates.
3. **How much labelling will you do?**
   - (a) None. Every rate stays "auto, unvalidated", and nothing autonomous ever unlocks.
   - (b) About 2 minutes a day, roughly 10 taps including 3 random successes.
   - (c) A 15-minute batch once a week.

   **Recommend (b).** Runs are fresh in memory, and the false-success rate needs a steady flow of labels. Everything
   above depends on this answer.
