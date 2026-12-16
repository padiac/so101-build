# 31. Round 2 critique from the autonomous architect (2026-12-16)

Reviewed: `20-design-minimal.md` (MIN), `22-design-evaluation.md` (EVAL), against my own `21-design-autonomous.md` (AUTO).

## 1. Serious flaws

### MIN

1. **Validation is limited by the owner's hours, not the arm's.** MIN P3 says "validation throughput limits improvement"
   and then routes every T3 and T4 through the owner ("owner sets the scene", "Owner present", §5). The roughly 70 grasps
   a night that P3 counts are never used. Scenario: the owner travels for a week while Claude Code made edits on
   Friday. No smoke test runs, so a regression in `cubes.py` is found the following Saturday, in front of the owner.
2. **No automatic return to the last good version, which breaks its own rule.** §10 says automatic action is fine
   "wherever it returns to a known state", but §5 prints `git revert <sha>` and waits. Going back to the last version
   that passed the gates *is* going back to a known state. Between the soft flag and the owner reading it, every
   daytime task runs on the version the report itself suspects.
3. **Planner notes are disabled on confounded data.** §5 disables a note when its target code gets worse over 10 or
   more tasks, using the soft Beta flag. §9 item 8 admits that everyday use is confounded. Without randomised loading,
   one bad lighting week can kill a good note, and a bad note survives a lucky week. Ten relevant tasks also take weeks
   to collect at today's planner volume.
4. **The trigger for unattended smoke tests almost never fires, and it tests the wrong thing.** §8 asks for "3 weeks of
   supervised smokes" and then a "reduced-speed mode". Three weeks of owner-present smokes is about 20 sessions nobody
   will sit through. Running at reduced speed also measures a different motion profile from the one used daily, so a
   pass would not certify the production version.

### EVAL

1. **Earned autonomy can never be earned.** §5 requires 7 of the last 10 verdicts to be "better". §9 risk 1 predicts
   "no evidence" will be the most common verdict at 88%. Both are true, so no class ever gets autonomy. The rule mixes
   up proposal quality with statistical power. A harmless, plausible change that cannot be *proven* better counts
   against the improver.
2. **Lesson trials take months.** §5 loads `trial` lessons on a randomised half of tasks and needs n ≥ 10 per arm in the
   target stratum. Take a lesson like "look before moving the top cube after `stack`". It applies perhaps twice a week,
   so 20 eligible tasks take about 10 weeks. Meanwhile half of the relevant tasks run knowingly without it. Randomising
   is the right idea; the stopping rule needs a fallback.
3. **Discriminating predictions pile up untested.** §4 requires two competing causes and a prediction that tells them
   apart, which I like. Testing the predictions needs arm trials, though. Night practice is capped at 40 grasps,
   reserved for main or cards (§5), and its verdicts stay "provisional" until the judge is validated. Diagnoses will
   arrive faster than they can be scored, so the diagnoser's accuracy, which gates autonomy, stays at small n for months.
4. **The failure-injecting simulator is an unvalidated model inside the judge.** §5 L0 has `sim_cubes.py` inject
   failures "at the measured per-stratum rates". Those rates drift with every adopted change. A planner case can then
   pass or fail because the simulator's rate table is stale, and that table sits in the protected judge directory that
   only the owner maintains.
5. **Upfront weight.** EVAL plans 11 protected judge modules plus SQLite plus change cards before the first nightly
   report (Phases 0-4, about 8 days). The minimal architect's test applies here too: several of these modules cannot
   yet name a logged failure they would have caught.

## 2. What each does better, and what I now adopt

From **MIN**:
- P7: every part degrades to today's behaviour, and ledger writes are best-effort, so telemetry never stops the arm.
- The `question` proposal kind. It is the cheapest proposal and turns the owner's eyes into labels.
- A cap of 3 proposals a night and 5 open, matched to validation throughput.
- Component triggers: name the logged failure a component would have caught.
- A `robot` field in every record from day one, and a nightly copy of the ledger to a second drive.
- A T0 schema check, and `NOTES.md` per skill, kept next to the code.
- No SQLite until the report is slow.

From **EVAL**:
- Pre-registered change cards with competing causes and a discriminating prediction.
- The reflector writes its diagnosis before it sees the owner's labels, so the agreement rate stays honest.
- `judge_sha` on every gate result, and results from an unapproved judge are ignored. This is stronger than my file
  hash check.
- Randomised loading of trial lessons.
- Refusals count as failures (a Goodhart guard).
- The "known weak conditions" block, built from metrics and not from LLM text.
- A new task family's predicate joins the judge only after it agrees with 20 owner labels.
- An owner-reset event button, 1 fps video at night, and claimed-versus-measured checks (A5).

## 3. What I concede from my own design

- **Class C (code adopted by the robot with a veto) is out of the plan.** At our failure rates it would rarely have the
  evidence. Code is always merged by the owner. It can return later only if the owner explicitly decides so.
- **The night budget starts at 40 grasps, not 80,** and grows only after a clean track record.
- **My lesson-promotion rule** (3 supporting tasks across 2 days) was confounded self-judgement. I replace it with
  randomised loading (§4 below).
- **Hypothesis lessons no longer go into every prompt** at level 1. They load only in the trial arm.
- **Self-created T3 scenes are too tidy to trust first.** The first T3 of each card uses a scene the owner sets.
  Robot-made setups are used for repeats, only after they have reproduced the failure at least once.
- **Distillation is deferred.** I keep logging LeRobot episodes and drop the weekly training job.
- **The build order was too big up front** (about 3 weeks). I adopt MIN-style triggers for retrieval, the simulator,
  SQLite, the VLM grader and macros.
- **"Learning velocity" goes off the main board.** It stays only as a churn warning.

What I keep: **night practice used as a canary.** It is the only regression net for Claude Code's own daytime edits
that does not cost the owner's time. Both other designs allow it, but behind a gate that is either unreachable (MIN) or
uses up the capacity (EVAL).

## 4. Revised recommendation: the merged architecture

- **Records.** Append-only JSONL in the MIN record kinds (`task_start`, `call`, `attempt`, `task_end`, `hw`, `label`,
  `change`). Every record carries `robot` and `vid` (version hash), and tasks also carry `judge_sha`. Writes are
  best-effort, and the ledger is copied to a second drive every night. One-time backfill.
- **Judge (protected).** Ledger writer, `classify.py`, outcome predicates, `sprt.py`, gates, report, sealed perception
  cases, under `tools/judge/`. Protected by a PreToolUse hook and by `judge_sha` pinning. Only the owner changes it.
- **Preflight** before any motion. Hardware findings become alerts and never become lessons.
- **Owner signal.** A one-tap verdict after each planner task. A label queue capped at 10 taps a day: failures, the
  reflector's questions, and 5 random auto-judged successes for the audit.
- **Report.** One static page: headline, capability board (solved = Wilson lower bound ≥ target), failure chart by
  week, change timeline, drill-down, label queue, and a trust panel (judge and diagnoser accuracy, interventions).
- **Nightly job, no arm.** Ingest, classify, metrics, the L0 replay of the perception regression suite. Then the
  reflector, blind to labels, writes at most 3 proposals as change cards. Allowed kinds: `question`, `lesson`, `param`
  or `code`.
- **Night canary, arm, owner-armed.** At most 40 grasps of `out all` / `in all` on HEAD at full speed, with an SPRT,
  1 fps video and stop-on-first-anomaly. On a regression verdict the system **pins** `robot.py` and `tool.py` to the
  last version that passed (a git worktree of the `last-good` tag). It does not rewrite main. The owner gets an
  alert. Verdicts stay provisional until the judge agrees with the owner on ≥ 95% of 50 or more labels.
- **Spare night capacity** goes to repeat trials of open cards: robot-made T3 repeats, and ABBA trials of in-range
  parameters on fixed layouts.
- **Lessons.** At most 15, applied as deltas by a script with a 25% loss cap. A `trial` lesson loads on a randomised
  half of eligible tasks. After 8 weeks without a decision, it goes to the owner as a one-tap call, marked "unproven".
- **Adoption rights.**
  - Lessons and in-range parameters: owner tap at first.
  - They may become automatic when *non-inferiority* holds: the judge is validated, the change passed its T3 and an
    SPRT, and the last 10 adoptions in that class had 0 "worse" verdicts and 0 owner reversals.
  - "Better" is credited only when proven.
  - Code, guarded constants and the judge are always the owner's.
- **Experience that transfers.** `NOTES.md` per skill (condition, cause, fix, evidence), lessons with scope tags,
  predicates per task family, `objects.json` once a second object family exists, and LeRobot episodes.
- **Conditional components:** episode retrieval, the planner simulator, SQLite, the VLM grader and macros, each built
  when its trigger fires.

**First three build steps**
1. **Records and preflight** (about 1 day). Build `ledger.py`. Add a header carrying sentence, `vid` and `robot`. Log
   planner `move` telemetry through an environment variable, add the `hw` record and the backup, backfill the old
   logs, and wire in `preflight.py`.
2. **Judge and report** (about 2 days). `classify.py`, outcome predicates for the existing verbs, the one-tap verdict,
   and the report views listed above, all in a protected `tools/judge/`.
3. **Gate T0 and `tool.py smoke` with SPRT** (about 1 day). Run supervised in daytime sessions first. Once 5 clean
   supervised smokes exist, the same command becomes the owner-armed night canary with the pin-to-last-good response.

## 5. Questions only the owner can decide

1. **Unattended arm use at night.**
   - (a) never;
   - (b) owner arms it per night, canary on HEAD only;
   - (c) canary plus repeat trials for candidate changes.

   *Recommendation:* (b) after 5 clean supervised smokes; (c) once the judge passes its 95% validation. The risk is
   servo wear and an unwatched fault. The gain is catching regressions without spending owner time.
2. **What happens when a regression is detected.**
   - (a) alert only (MIN);
   - (b) automatic `git revert` (EVAL);
   - (c) pin the run path to the last good version and alert, leaving main untouched.

   *Recommendation:* (c). It returns to a version that already passed the gates without writing any code, and the
   owner decides what happens to main.
3. **The owner's daily labelling budget.**
   - (a) none;
   - (b) about 2-3 minutes, up to 10 taps;
   - (c) about 10 minutes.

   *Recommendation:* (b). Every automatic right in every design depends on measured agreement between judge and
   owner. With no labels, all three designs reduce to MIN's.
