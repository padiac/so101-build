# 12. Research: recording runs, measuring progress, deciding "better" (2026-12-16)

Question: how should this project record every run, track progress over time, and decide whether a change helped,
when real trials are few and noisy? Sources are listed at the end. Items marked **[unverified]** come from search
snippets or memory, not from a page I opened.

## 0. What the real logs contain today (checked 2026-12-16)

`figures/llm/runs.jsonl`: 32 lines (2026-12-15 18:48 to 2026-12-16 12:21), 145 per-cube attempts, 128 ok.

- Run level: `when` (written at the **end** of the run), `cmd` (`"out all"`, `"in all"`, but also `"out ['blue', 'pink']"`),
  `brain` (`"program"`), `total`, `left`, `log`; `stamp` and `wrist` (bool) only in the last 25 lines.
- Attempt level (inside `log`): always `brain`, `color`, `think` (always 0.0), `ok`, `sec`; usually `grip`; often `load`, `alarm`,
  `opened` ([before, after] widths), `wrist` (the **string** `"not found"`, a name clash with the run-level bool),
  `close_look`, `moved`, `clear`; rarely `why`, `slot_taken`, `spot_taken`. Code also writes `level_fixed`, `diagonal` (`tools/llm/cubes.py` `pick()`).
- Failures in the backfill: 10 empty grips (`grip` 0.6-7.3, `load` 2.4-3.2), 3 `"hover refused: ... out of reach"`,
  3 `"ended up: not visible"`, 1 with no `why` (`grip` 15.4, cube still at the source).
- Photos: `runs/{stamp}_{brain}_{direction}.jpg` (before|after side by side). Earlier rows have no stamp, so no photo link.

`figures/llm/brain/*.jsonl` (19 files, stream-json from `claude -p`):

- `system/init`: `session_id`, `model`, `claude_code_version`, `tools`. Session 1215_223942 ran on `claude-sonnet-5-5`.
- `assistant` with `tool_use` (`id`, `input.command` like `.\bot.ps1 move purple table`), then `system/task_started` and
  `system/task_notification` (`tool_use_id`, `duration_ms`, `status`), then `user`/`tool_result` (`is_error`, `content`).
- On failure the content is `"Exit code 1\n"` + stdout lines + the JSON line. `said` sometimes holds a Python repr
  (`{'load': 3.2, ..., 'grip': 0.7}`, `np.float64(...)`), so the parser has to use regexes. A Read of `look.jpg` comes back as a base64 image block.
- `result`: `duration_ms`, `duration_api_ms`, `total_cost_usd`, `num_turns`, `is_error`, `result` (final paragraph), `permission_denials`.
- Gaps:
  1. **The task sentence is not in the transcript.** `robot.py` passes it on the command line and only prints it.
  2. No git commit or rules hash anywhere.
  3. Planner-driven `move` calls do not write per-grasp telemetry to `runs.jsonl` (`tool.py move()` keeps `log` local), so grasp details appear only inside failure `said` strings.
  4. 1216_004323 has no `result` (an aborted session). 1215_222315 is plain text, not JSON.
  5. 1215_225745 shows a skill call moved to the background after the 120 s tool timeout, followed by `"another command is running"`.

Fixing gaps 1 to 3 is the cheapest high-value change: one header line per transcript and one telemetry line per grasp from `tool.py`.

## 1. What practice says

**Agent evals.** Anthropic's agent-eval guide uses the terms *task*, *trial*, *grader*, *transcript* and *outcome*. It
recommends grading the outcome (final environment state) rather than the exact path, and starting with 20-50 tasks taken from real failures.
It separates *capability* evals (start with a low pass rate) from *regression* evals (should sit near 100%; capability tasks "graduate" into them).
It distinguishes pass@k from pass^k: at 75% per trial, pass^3 is about 42%. For a robot the owner relies on, pass^k is the honest number.
Code graders come first, model graders are calibrated against humans, and transcripts must be read so that failures "look fair".
OpenAI's guide says the same: evaluate early and often, build evals from real logs, and check judges against human labels.
Hamel Husain's posts add: start with binary good/bad labels, build a domain-specific viewer, keep looking at the data, and turn every new failure into a test.

**Trace data models.** Langfuse has a *trace* (one request), nested *observations* (span/generation/event),
*sessions* (groups of traces), and *scores* attached to exactly one trace, observation, session or dataset run. Scores can be
numeric, boolean, categorical or text, with `source` = API, EVAL or ANNOTATION. *Datasets* hold *items*
(input, expected output, `sourceTraceId`). *Dataset runs* (experiments) link each item to the trace it produced, so versions can be compared item by item.
LangSmith has the same shape (datasets, experiments, offline vs online evaluation, failing production traces fed back into datasets).
The OpenTelemetry GenAI conventions (still **Development** status) define an `execute_tool` span with `gen_ai.tool.name`,
`gen_ai.tool.call.id`, `error.type` (stable), and opt-in `gen_ai.tool.call.arguments` / `.result`.
They also define an `invoke-agent` span (file seen in the repo listing, contents not read) and a `gen_ai.evaluation.result` event parented to the evaluated span.

Takeaway for us: copy the *shape*, not the product.

| Our object | Equivalent |
|---|---|
| task | trace / `invoke_agent` |
| skill call | `execute_tool` (keep the `tool_use_id`) |
| grasp | child span |
| failure labels and grades | scores with a `source` |
| saved photos with ground truth | dataset items |
| a version run over them | an experiment |

Running Langfuse itself needs a server stack; I recall Postgres plus ClickHouse **[unverified]**. That is too heavy for one desk.

**Robot evaluation.**

- Kress-Gazit et al. (*Robot Learning as an Empirical Science*):
  - Fix success criteria in advance, written by a different person from the evaluator.
  - Control and record initial conditions (overlays, markings).
  - Interleave A/B rollouts in one session, blind where possible.
  - Report n, not only percentages.
  - Describe failure modes by category with frequency and images, noting which subgoal failed.
  - Use a Bayesian Beta-Bernoulli estimate with a uniform prior. Their examples use about 20 runs per policy (2 per initial condition across 10 ICs).
- Vincent et al. (*How generalizable is my BC policy?*): report a lower confidence bound (a tighter randomized Clopper-Pearson).
  Example: 38/50 gives a 95% lower bound of 0.641. Fix the test plan before collecting data, never stop early on a fixed-n test, and use confidence sequences if you need to stop early.
- STEP (*Is your IL policy better than mine?*): a sequential two-policy test with binary outcomes.
  - 0.28 vs 0.80 decided in 8-13 trials.
  - 0.56 vs 0.92 decided in about 19-23.
  - 0.68 vs 0.76 was undecidable at 100; about 500 would be needed.
  - Re-running Barnard's test as data accumulates breaks the error guarantee.
  - Plan 10-60 trials per policy.
- *Beyond Binary Success* (arXiv 2603.13616) extends anytime-valid comparison to partial-credit and continuous metrics. It reports up to 70% fewer trials than batch tests, and finds graded progress separates policies faster than binary success.
- AutoEval (Berkeley): automatic success detection with a fine-tuned PaliGemma classifier (about 1,000 labelled images per scene, deployed only above 95% accuracy), learned resets, and 50 trials per policy per task. Pearson 0.942 against human evaluation, and 3 human interventions in 24 h.
  Lesson: an image success classifier is worth building only after a few hundred human-labelled photos exist. Until then, use rules plus a VLM, checked by the owner.
- Failure taxonomies: AHA (VLM failure reasoning; FailGen perturbs successful demos) and RoboFAC (9,440 failure trajectories, "systematically categorized failure types").
  From search snippets only **[unverified]**: AHA's 7 modes include incomplete grasp, slip, wrong rotation, wrong action order and wrong target object.
  WorldTruth groups 14 modes into approach/localization, contact/grasping, motion/coordination and placement. A VLA benchmarking paper splits task-level from perception/planning/inference failures.
- Log replay (Applied Intuition handbook): *open-loop* replay of recorded sensor data suits perception. *Closed-loop* re-simulation suits planning.
  Fixed incidents join a CI *regression suite*. Unsolved ones go into a *progression suite* that tracks long-term goals. This maps directly onto saved photos (perception) and a symbolic cube simulator (planner).

**Storage and versioning.**

- SQLite has JSON functions (`->>` since 3.38, JSONB since 3.45, `json_each` for arrays).
- DuckDB's `read_json` reads newline-delimited JSON over globs and adds a virtual `filename` column (since 1.3.0). Querying the JSONL directly for ad-hoc analysis is trivial.
- MLflow stamps every run with `mlflow.source.git.commit` and keeps params, metrics, tags and artifacts separate. That is the right idea, and needs no MLflow.

## 2. Storage decision

- **JSONL stays the raw, append-only source of truth.** Writers append one line and never update. Crashes cannot corrupt older data. It is already in place.
- **SQLite (`figures/llm/ledger.db`) is a derived index**, rebuilt by an idempotent `tools/llm/ledger.py ingest`.
  - Ingest keys on `(source_file, line_no)` / `tool_use_id`, so re-running it is safe.
  - Python's standard library covers it, and joins and dashboards are easy.
- **Authored data** (human labels, reflections, change notes) is the one thing a rebuild must not lose. It is written to `figures/llm/labels.jsonl` / `changes.jsonl` first and ingested like everything else.
- **DuckDB** is optional for ad-hoc analysis over the JSONL. I did not verify DuckDB's `sqlite` attach in this pass **[unverified]**.
- **Version stamp at the start of every task**, written into the header line:
  - `git rev-parse HEAD`
  - a dirty flag plus sha256 of `git diff HEAD`. Claude Code often tests uncommitted edits, and a bare commit hash would attribute them to the wrong version.
  - sha256 of the rules text, `cameras.json`, `workspace.npz` and the gripper constants
  - the model name and the `arm_server` start time

  `version_id` = the first 12 characters of a hash over that tuple. For backfill, assign the last commit before the task started, with `version_inferred=1`.

## 3. SQLite schema (backfillable)

```sql
CREATE TABLE versions (            -- one row per distinct code+config+rules+model state
  version_id TEXT PRIMARY KEY, git_commit TEXT, git_dirty INTEGER, diff_sha TEXT,
  rules_sha TEXT, cameras_sha TEXT, workspace_sha TEXT, consts_json TEXT, model TEXT,
  first_seen TEXT, inferred INTEGER DEFAULT 0);

CREATE TABLE changes (             -- what was changed and why; links a hypothesis to evidence
  change_id INTEGER PRIMARY KEY, at TEXT, version_id TEXT REFERENCES versions,
  kind TEXT CHECK(kind IN ('code','calibration','rules','hardware','setup')),
  summary TEXT, files TEXT, target_failure TEXT,   -- failure category it is meant to fix
  hypothesis TEXT, verdict TEXT,                   -- 'better','no_evidence','worse','reverted'
  evidence_json TEXT);

CREATE TABLE tasks (               -- one instruction: a planner session or a direct program run
  task_id TEXT PRIMARY KEY,        -- brain stamp '1215_223942' or runs stamp / 'runs:<line>'
  kind TEXT CHECK(kind IN ('planner','program','test')),
  sentence TEXT,                   -- planner: from new header line (NULL in backfill)
  cmd TEXT,                        -- program: runs.jsonl "cmd", normalised ('out', 'all'|'blue,pink')
  started_at TEXT, ended_at TEXT,  -- runs.jsonl "when" is the END time; start = when - total
  total_s REAL, version_id TEXT REFERENCES versions,
  session_id TEXT, model TEXT, num_turns INTEGER, duration_ms INTEGER, duration_api_ms INTEGER,
  cost_usd REAL, is_error INTEGER, result_text TEXT, left_json TEXT, wrist_ok INTEGER,
  outcome TEXT,                    -- 'success','partial','fail','unknown'
  outcome_source TEXT,             -- 'auto','owner','vlm'
  start_layout_id TEXT,            -- for paired A/B on the same start state
  source_file TEXT, source_line INTEGER);

CREATE TABLE skill_calls (         -- one bot.ps1 / Read call inside a planner session
  call_id TEXT PRIMARY KEY,        -- tool_use id 'toolu_...'
  task_id TEXT REFERENCES tasks, seq INTEGER, tool TEXT,  -- 'PowerShell' | 'Read'
  verb TEXT, args TEXT,            -- 'move','purple table'
  started_at TEXT, duration_ms INTEGER,                   -- from task_started / task_notification
  is_error INTEGER, exit_code INTEGER, ok INTEGER, said TEXT, seconds INTEGER,
  scene_after_json TEXT, stdout_extra TEXT, backgrounded INTEGER DEFAULT 0);

CREATE TABLE attempts (            -- one pick(+place) of one cube; field names as in runs.jsonl
  attempt_id TEXT PRIMARY KEY, task_id TEXT REFERENCES tasks, call_id TEXT REFERENCES skill_calls,
  seq INTEGER, color TEXT, src TEXT, dest TEXT, src_x REAL, src_y REAL, src_level INTEGER,
  close_look INTEGER, wrist TEXT, moved REAL, clear REAL, level_fixed INTEGER, diagonal REAL,
  load REAL, alarm INTEGER, grip REAL, opened_before REAL, opened_after REAL,
  ok INTEGER, why TEXT, sec REAL, extra_json TEXT);       -- slot_taken, spot_taken, off_cm, touch, sprang...

CREATE TABLE failures (            -- symptom (auto) and cause (confirmed) kept apart
  failure_id INTEGER PRIMARY KEY, task_id TEXT, call_id TEXT, attempt_id TEXT,
  stage TEXT,                      -- perceive/approach/grasp/transport/place/release/plan/hardware
  category TEXT, subcategory TEXT, -- see section 4
  level TEXT CHECK(level IN ('symptom','cause')),
  source TEXT,                     -- 'rule:<name>','owner','vlm:<model>','claude_code'
  confidence REAL, evidence TEXT, superseded_by INTEGER);

CREATE TABLE artifacts (
  artifact_id INTEGER PRIMARY KEY, task_id TEXT, attempt_id TEXT,
  kind TEXT,                       -- 'before_after','look','wrist','step','trace','transcript'
  path TEXT UNIQUE, sha256 TEXT, created_at TEXT);

CREATE TABLE offline_cases (       -- regression/progression suite built from saved artifacts
  case_id TEXT PRIMARY KEY, artifact_id INTEGER, kind TEXT,  -- 'perception','reach','planner'
  input_json TEXT, expected_json TEXT,                        -- e.g. labelled cube poses (top_truth.json style)
  suite TEXT CHECK(suite IN ('regression','progression')), from_failure INTEGER, added_at TEXT);
CREATE TABLE offline_results (
  case_id TEXT, version_id TEXT, run_at TEXT, passed INTEGER, metrics_json TEXT,
  PRIMARY KEY (case_id, version_id, run_at));

CREATE TABLE reflections (         -- nightly / per-session written analysis
  reflection_id INTEGER PRIMARY KEY, at TEXT, window_from TEXT, window_to TEXT,
  author TEXT, text TEXT, proposed_change TEXT, change_id INTEGER, status TEXT);

CREATE TABLE hardware_events (at TEXT, kind TEXT, detail TEXT, task_id TEXT);  -- camera drop, 12V, overload, calib missing

CREATE TABLE metric_snapshots (    -- what the dashboard showed, frozen per day/version
  at TEXT, version_id TEXT, metric TEXT, stratum TEXT, k INTEGER, n INTEGER,
  value REAL, lo REAL, hi REAL, PRIMARY KEY (at, metric, stratum));
```

Backfill mapping:

- **`runs.jsonl` to tasks and attempts.** Each line becomes a `tasks(kind='program')` row and each `log[]` item an `attempts` row.
  - The run-level `wrist` bool goes to `tasks.wrist_ok`. The attempt-level `"not found"` goes to `attempts.wrist`.
  - `opened[0..1]` goes to `opened_before/after`. Anything else goes to `extra_json`.
  - Photo: `runs/{stamp}_program_{cmd.split()[0]}.jpg`.
- **`brain/*.jsonl` to tasks, skill_calls and artifacts.**
  - Pair `tool_use.id` with `task_notification.tool_use_id` to get `duration_ms`, and with `tool_result.tool_use_id`.
  - Strip `Exit code N\n` and take the last `{...}` line as the JSON. Earlier lines go to `stdout_extra`.
  - `sentence` stays NULL in the backfill (fixed going forward).
  - Pick-failure `said` strings yield `load`/`grip` by regex.
  - Map `after_HHMMSS.jpg` to the session by nearest time **[heuristic]**.

New writers (small edits): `robot.py` writes a first line `{"type":"task","sentence":..,"model":..,"version":{..}}`.
`tool.py move` appends its `log` dict to `figures/llm/attempts.jsonl` with the session stamp passed through an env var.

## 4. Failure taxonomy for the cube system

Record **symptoms** automatically, and **causes** only when confirmed. Claude Code's first diagnosis was wrong at least twice. "Owner saw red LED" is a cause-level label with `source='owner'`.

| Code | Category / example | Automatic signal (logs) | Needs photo / human / VLM |
|---|---|---|---|
| P1 | Perception: cube missed / not seen | `said` "X not seen"; colour count < 6 with nothing in gripper; `ended up: not visible` | Whether it is hidden under another cube or truly lost: photo |
| P2 | Perception: position off | `moved` > ~0.8 cm on close look; empty grip with `wrist:"not found"` | Offline replay against labelled photos (numbers, no human) |
| P3 | Perception: stack level wrong | `level_fixed` set; "not on top when checked from above" | Photo for the true state |
| P4 | Perception: colour confusion (pink/red/purple) | Colour flips between consecutive scenes at the same xy | Photo |
| G1 | Grasp: empty close | `grip` < HELD_MIN (log: 0.6-7.3), `load` ~2-3 vs 18 when held | No |
| G2 | Grasp: diagonal / edge catch | `diagonal` present; `grip` far above 16-18 | Photo to confirm |
| G3 | Grasp: neighbour disturbed | Other cubes' xy moved > 1 cm between scenes | Photo |
| T1 | Transport: slip / drop | Picked ok but cube at neither source nor destination | Photo / owner |
| L1 | Place: wrong final place | `why: "ended up: X"`; scene dest != requested | No |
| L2 | Place: tower fell / not on top | "fell when placing layer", "tower of N" < requested, `sprang` > 1 | Photo for why |
| L3 | Place: off-centre | `off_cm`, `touch` from stack log | No |
| R1 | Release: cube dragged / stuck on withdrawal | `opened` width too small; cube moved after release | Usually photo / owner |
| M1 | Motion: unreachable target | "hover refused: ... out of reach", "approach out of reach" | No |
| M2 | Motion: guard trip (stall, floor, joint limit, temperature) | `frozen` event text from arm_server | Whether the guard was right: owner |
| M3 | Motion: collision (bowl rim, swept tower) | Stall/load spike mid-move **[signal to add]** | Mostly owner / photo |
| H1 | Hardware: camera dropout | `wrist` false at run level; snap failure | No |
| H2 | Hardware: power / servo loss | Arm frozen, load 0, motor timeouts | Owner confirms |
| H3 | Hardware: overload / alarm | `alarm` != 0, load at limit | Red LED: owner |
| H4 | Hardware: calibration file lost / changed | `cameras_sha` / `workspace_sha` changed or missing in version stamp | No |
| A1 | Planner: misread instruction | None automatic | LLM judge on (sentence, final scene, summary), checked by owner |
| A2 | Planner: wrong order (buried cube first) | "not seen" or "must be on the table first" right after a move | No |
| A3 | Planner: repeated failing command > 2 | Count identical failing `args` | No |
| A4 | Planner/tooling misuse | `backgrounded`, "another command is running", `permission_denials`, > 20 commands | No |
| A5 | Planner: final summary contradicts final scene | Compare claimed placements with the last `scene` (LLM or rule) | Spot-check |
| E1 | Setup: start state outside workspace / owner reset error | Start xy outside `workspace.npz` | Photo |

Rules cover roughly 70% of rows (G1, L1, M1, H1, A2-A4 entirely). Photos are needed for P1/P3/P4, T1, R1, M3 and causes in general.
The cheapest way to label is a **failure gallery** in which the owner clicks a category on each before/after photo. Once there are about 300 labelled photos, try a VLM grader and measure its agreement with those labels first, as AutoEval and Anthropic's guide both do.

## 5. Statistics recipe

**Units.** Report grasp attempts (many) and tasks (few) separately. Attempts in one run share a scene and a session, so they are correlated. Use run-level (cluster) bootstrap for the attempt rate's interval, or at least show both.

**Report a rate.** Show `k/n (p%) [Wilson 95%]` and never a bare percentage. Jeffreys (Beta(k+½, n−k+½)) gives nearly the same answer.

| Data | Wilson 95% interval |
|---|---|
| Backfill 128/145 | 88% [82, 93] |
| 12/12 smoke test | [76, 100] |
| 11/12 | [65, 99] |
| Pink 19/27 | [52, 84] |
| Blue 23/23 | [86, 100] |

"Solved" means a lower bound above a target, not a point estimate (Vincent et al.). With zero failures, you need 14 / 29 / 59 trials to claim at least 80% / 90% / 95% at 95% confidence (rule of three: 3/n).

**What real-arm A/B can and cannot see.** These are my calculations: a fixed-n two-proportion test, α = 0.05 two-sided, 80% power, trials per arm.

| Before → after | Trials per arm |
|---|---|
| 50 → 80% | 39 |
| 80 → 95% | 76 |
| 88 → 95% | 248 |
| 95 → 99% | 285 |

So at the current 88%, unpaired real-arm A/B tests can only confirm large effects. Increase the signal per trial instead:

1. **Pair.** Use fixed start layouts (`start_layout_id`, set by a photo overlay; Kress-Gazit). Run A and B interleaved ABBA in one session, and analyse the discordant pairs (McNemar / sign test).
2. **Use continuous process metrics** that move before the binary outcome does: `moved`, `clear`, `grip` deviation from 16-18, `off_cm`, `sec`, planner `num_turns`. Compare them with a paired t-test or a bootstrap. *Beyond Binary Success* found graded metrics decide faster.
3. **Stratify** by condition (bowl/table, `level`, x > 29, colour) so a change in task mix does not look like a regression. Compare like strata only.
4. **Sequential, not peeking.** Do not re-run a fixed-n test as data arrives (STEP). For "did this change break anything?", run a one-sided SPRT against the known baseline.
   - Setup: H0 p = 0.95 vs H1 p = 0.80, α = 0.05, β = 0.2.
   - Each failure adds +1.39 and each success adds −0.17.
   - Declare a **regression** at +2.77 (two failures before about 8 successes). Declare **pass** at −1.56 (about 9 straight successes).
   - In 20,000 simulations of this recipe:
     - true 95% stops after 17 trials on average, with a 3% false alarm rate.
     - true 80% is flagged 83% of the time, also after about 17 trials.
     - true 88% is indecisive.

   That is the existing 12-grasp smoke test with a principled stop. For comparing two versions properly, use STEP or a SAVI test with N_max fixed in advance.
5. **Soft trend flag** on everyday use (not a controlled test): Beta(1+k, 1+n−k) per version and stratum. Flag "likely worse" when P(p_new < p_old − 0.05) > 0.9 with n ≥ 20. Everyday tasks are confounded by setup, so treat this as a prompt to investigate, not a verdict.

**Cost ladder (cheapest first).** A change must pass each rung before the next one.

| Rung | What runs | Cost | Gate |
|---|---|---|---|
| L0 | Offline replay: perception on saved top/wrist/look photos against labelled poses (`top_truth.json` already exists); reach/IK on logged targets; planner against a fake `bot.ps1` backed by a symbolic cube simulator, 3 trials each (pass^3), about $0.01-0.06 per session | Seconds to minutes, no arm | Any regression-suite case failing blocks. Progression-suite cases are only tracked |
| L1 | Dry arm: motion envelope and guards with no cubes | Minutes | Any guard trip or overload |
| L2 | Real-arm SPRT smoke test (above) | 10-25 grasps | SPRT verdict |
| L3 | Paired ABBA session on fixed layouts, about 30 attempts | Owner present | Only for changes that claim to fix a specific failure category |
| L4 | Nightly ledger trend + reflection | Automatic | Soft flags only |

Every real failure whose cause is confirmed becomes an L0 case where possible (Applied Intuition's regression/progression split). Open-loop photo replay covers perception only. Grasp and place physics still need L2/L3.

## 6. First dashboard views (static HTML generated from SQLite, or a `/dashboard` page in `ui.py`)

1. **Scoreboard.** Success rate per skill and stratum (pick from bowl / table / tower level / x > 29 / colour; place; stack height N; planner task), with Wilson bars. Compare current version vs previous, and mark "solved" when the lower bound is ≥ 90% over the last 30.
2. **Failure Pareto ("what's worst now").** Counts by category for the last 7 days, stacked by week, so a shrinking bar shows a fix working.
3. **Change timeline.** Rolling attempt success (window 30) and median seconds per cube, with vertical markers for each `changes` row. Clicking a marker shows its before/after numbers and verdict.
4. **Task drill-down (trace view).** For one task: the sentence, version, each skill call with duration, `said` and scene diff, the before/after photos, the planner's final paragraph, and cost.
5. **Failure gallery / labelling queue.** Before|after photos filtered by symptom, with one-click category buttons. The clicks write to `labels.jsonl`.
6. **Spatial map.** Attempt start xy on the table and bowl, coloured by outcome, over the `workspace.npz` boundary. Regions like "x > 29" or "pink near the rim" show up at a glance.
7. **Speed and cost.** Seconds per delivered cube, arm time vs model time, $ per task, commands per task, trended over time.
8. **Health and gates.** L0 suite pass/fail per version, the current SPRT state, and hardware events (alarms, load, camera drops, calibration hash changes).

Build 1, 2, 4 and 5 first. They answer "what improved, what's solved, what's worst" and create labels.

## Sources (opened)

- Anthropic, Demystifying evals for AI agents: https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents
- OpenAI, Evaluation best practices: https://developers.openai.com/api/docs/guides/evaluation-best-practices
- Hamel Husain, Your AI product needs evals: https://hamel.dev/blog/posts/evals/
- Langfuse data model: https://langfuse.com/docs/observability/data-model ; scores: https://langfuse.com/docs/evaluation/scores/data-model ; experiments: https://langfuse.com/docs/evaluation/experiments/data-model
- LangSmith evaluation: https://docs.langchain.com/langsmith/evaluation
- OpenTelemetry GenAI semconv repo: https://github.com/open-telemetry/semantic-conventions-genai ; execute_tool: https://raw.githubusercontent.com/open-telemetry/semantic-conventions-genai/main/docs/gen-ai/execute-tool.md ; evaluation event: https://raw.githubusercontent.com/open-telemetry/semantic-conventions-genai/main/docs/gen-ai/evaluation.md
- Kress-Gazit et al., Robot Learning as an Empirical Science: https://arxiv.org/html/2409.09491v1
- Vincent et al., How Generalizable Is My Behavior Cloning Policy?: https://arxiv.org/html/2405.05439v2
- STEP, Is Your Imitation Learning Policy Better than Mine?: https://arxiv.org/html/2503.10966v4
- Beyond Binary Success (anytime-valid, partial credit): https://arxiv.org/abs/2603.13616
- AutoEval: https://arxiv.org/html/2503.24278v2
- AHA (abstract): https://arxiv.org/abs/2410.00371 ; RoboFAC (abstract): https://arxiv.org/abs/2505.12224
- Applied Intuition, log-based test cases: https://appliedintuition.com/blog/log-management-handbook-part-3
- Binomial proportion confidence interval: https://en.wikipedia.org/wiki/Binomial_proportion_confidence_interval
- SQLite JSON: https://sqlite.org/json1.html ; DuckDB JSON loading: https://duckdb.org/docs/2.0/data/json/loading_json.html
- MLflow tracking (system tags): https://mlflow.org/docs/latest/ml/tracking/tracking-api/

Search snippets only, not opened **[unverified]**: WorldTruth (arXiv 2612.11851) and the VLA benchmarking paper (arXiv 2511.11298) taxonomies; AHA's seven mode names; SPRT boundary formula A = (1−β)/α, B = β/(1−α) (standard, also confirmed by my simulation above); Langfuse self-host stack.
