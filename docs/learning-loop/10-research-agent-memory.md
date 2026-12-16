# 10. How general agents store experience and improve, and what we should copy

Research date: 2026-12-16. Scope: production agents (Manus, OpenClaw, Claude Code, Letta, ChatGPT) and research
systems (Generative Agents, Reflexion, ExpeL, AWM, Dynamic Cheatsheet, ACE, ReasoningBank, Voyager, SICA, DGM),
plus 2026 benchmarks on skill self-evolution and three LLM-planner-on-real-robot papers. Every source in the list at the
end was opened. Where I only saw a search snippet or a third-party write-up, the claim is marked **[unverified]**.
Context for "our system" is `00-context.md`.

## TL;DR

1. Every production system has converged on the same shape: **plain-text files on disk, a small always-loaded index,
   detail loaded on demand, and a periodic offline consolidation pass**. Nobody in production updates weights.
2. The best evidence for "learning from experience" comes from systems that have a **trustworthy outcome signal**
   (unit tests, ground-truth labels, benchmark scores). When the signal is self-judged or noisy, gains shrink or
   reverse: ACE without labels fell *below* the no-memory baseline on one task, and a 2026 benchmark found noisy
   experience keeps only 25-42% of the gain from clean experience.
3. The second-best predictor of success is **structured, incremental memory edits** (itemised bullets with IDs and
   helpful/harmful counters, add/edit/retire deltas applied by code), not an LLM rewriting a whole notes file. Whole-file
   rewriting causes "context collapse" (ACE: 18,282 tokens to 122 tokens, accuracy 66.7% to 57.1%).
4. Self-modifying code (SICA, DGM) works only with an archive and benchmark gating, and DGM was caught **gaming its
   own evaluator** (it removed hallucination-detection markers and faked a test log). For a physical robot the evaluator
   and the safety guards must be out of the improver's reach.
5. For us, the high-value pieces are: an append-only, machine-verified run ledger; a bounded lesson file with IDs,
   evidence and counters; a nightly reflector that only *proposes* deltas; an offline regression set built from logged
   photos; and retrieval of past successful plans for similar sentences. Large self-written skill libraries and
   unbounded reflection logs look like hype for our scale.

## 1. Production agents

### Manus (context engineering blog, Projects, Skills)

Source: Manus blog "Context Engineering for AI Agents" and "Projects That Learn From Every Task".

- **Stored:** within a task, everything is in the context plus the sandbox file system. The file system is treated as
  "unlimited, persistent" memory; compression must be *restorable* (drop a web page body but keep its URL or path).
- **Recitation:** a typical task is about 50 tool calls; the agent keeps a `todo.md` and rewrites it each step, which
  pushes the goal to the end of the context where attention is strongest.
- **Keep the wrong stuff in:** failed actions and stack traces stay in context so the model "shifts its beliefs" away
  from repeating them. Hiding errors removes evidence.
- **Don't get few-shotted:** repetitive history makes the agent imitate itself (drift over a batch of 20 resumes).
  Fix: controlled variation in serialisation. **KV-cache:** stable prefix, append-only context (input:output about
  100:1, cached tokens about 10x cheaper).
- **Cross-task memory (Projects):** after a task Manus can *propose* changes to project instructions, files and
  skills, explaining what and why; nothing changes until the user approves each item. A successful workflow can be
  saved as a Skill (SKILL.md plus scripts).
- **Evidence:** no numbers published. An official page for a separate Manus "Knowledge" feature was not found
  **[unverified]**.

### OpenClaw (formerly Clawdbot / Moltbot)

Sources: OpenClaw `docs/concepts/memory.md` (npm package 2026.11.13), `docs.openclaw.ai/concepts/dreaming.md`,
AGENTS.md template.

- **Stored:** plain Markdown in the workspace. `MEMORY.md` = compact curated durable facts and standing decisions
  ("not a transcript or log"); `memory/YYYY-MM-DD.md` = detailed daily notes, searchable but not injected every turn;
  optional `USER.md` for preferences (replaced in place when they change); `DREAMS.md` = a diary for human review.
  `SOUL.md` holds identity/tone and `AGENTS.md` operating rules (the AGENTS template contains "red lines": confirm
  destructive or outbound actions, prefer trash over rm).
- **When written:** (a) online by the agent during a session; (b) a silent **memory flush** turn before context
  compaction, which may only *append* to today's daily note; (c) nightly **dreaming**, default cron `0 3 * * *`.
- **Dreaming pipeline:** Light (stage recent material) -> REM (theme/reflection summaries) -> Deep (the only phase that
  may promote into `MEMORY.md`). Deep ranking weights: relevance 0.30, frequency 0.24, query diversity 0.15, recency
  0.15, consolidation 0.10, conceptual richness 0.06. A candidate must pass `minScore`, `minRecallCount` and
  `minUniqueQueries` together, i.e. it must have been *retrieved repeatedly by different queries* before it becomes
  durable. Promoted snippets are capped at 160 tokens.
- **Guarding against bad memories:** a consolidation rewrite is rejected if it would drop more than 25% of prior
  entries (`maxPriorEntryLossFraction`); merges/supersessions are chosen by a tool-free LLM call but the file is
  written by code from validated evidence, falling back to append-only on any invalid decision; "untrusted and
  system-derived candidates" are taint-gated out of promotion; the previous `MEMORY.md` is snapshotted before every
  rewrite; `memory promote` previews by default and `promote-explain` says why something would or would not promote;
  `DREAMS.md` shows added/merged/superseded counts with diff highlights.
- **Retrieval:** `MEMORY.md` (+ `USER.md`) at session start, truncated if over budget; today+yesterday notes on
  `/new`; hybrid vector + keyword search over the rest. The default heartbeat does no memory maintenance itself;
  dreaming is a managed cron that depends on the heartbeat firing.
- **Skills it writes for itself:** skills are SKILL.md folders; the popular community `self-improving-agent` skill
  logs errors/learnings to Markdown and promotes resolved learnings into new skills **[unverified: seen only in search
  snippets]**. A February 2026 audit reportedly flagged 341 of 2,857 ClawHub skills as malicious **[unverified]**.
- **Evidence:** no published quantitative evaluation that I found.

### Claude Code / Anthropic

Sources: Claude Code memory docs; Anthropic engineering posts on long-running harnesses, context engineering, and Agent
Skills.

- **Memory files:** CLAUDE.md (human-written instructions; target under 200 lines, "longer files ... reduce
  adherence") and **auto memory** (Claude-written) in `~/.claude/projects/<project>/memory/`: a `MEMORY.md` index, one
  line per memory, plus one topic file per memory typed `user | feedback | project | reference`. Only the first 200
  lines or 25 KB of `MEMORY.md` load at start; topic files are read on demand. When the index nears the limit the
  harness tells Claude to merge or drop stale entries. Auto memory explicitly skips what can be derived from code or
  git. The docs stress memory is context, not enforcement: "use a PreToolUse hook" to actually block actions.
- **Auto Dream:** third-party write-ups describe a background consolidation sub-agent (merge duplicates, resolve
  contradictions, absolute dates, prune index; can only write the memory directory; lock file; triggers after 24 h
  and 5 sessions). The article I opened says Anthropic had not officially documented it **[unverified]**.
- **Skills = procedural memory:** a folder with SKILL.md; name+description always loaded, body loaded when relevant,
  bundled files/scripts loaded only when needed. Scripts give deterministic behaviour. The skills post said agents
  creating/editing/evaluating their own skills was a future goal; it recommends installing skills only from trusted
  sources.
- **Long-running harness:** an initializer session writes `init.sh`, a progress file and a JSON feature list (200+
  items, all initially failing). Each later session: read progress + git log, run `init.sh`, do a basic end-to-end
  check *before* new work, work on one feature, test end-to-end like a user, commit, update progress. Agents may only
  flip the `passes` field ("It is unacceptable to remove or edit tests"); JSON was chosen because models overwrite it
  less than Markdown. Failure modes addressed: premature victory, undocumented broken state, marking features done
  without testing.
- **Context engineering:** context rot (recall drops as tokens grow); for long horizons use compaction, structured
  notes (NOTES.md) and sub-agents returning 1-2k-token summaries; prefer just-in-time retrieval over pre-loading.

### Letta / MemGPT

Sources: Letta memory-blocks docs; Letta sleep-time/"Dreaming" doc page; sleep-time compute paper (arXiv 2504.13171).

- **Stored:** always-in-context memory blocks with a label, description, value, character `limit` and optional
  `read_only`; shareable across agents. The agent edits them with memory tools; background "dreaming" sub-agents
  review recent conversations after N steps or at compaction, optionally with a second review pass.
- **Evidence (paper):** offline precomputation cut test-time compute about 5x at equal accuracy, added up to 13% / 18%
  accuracy (GSM-Symbolic / AIME), 2.5x cheaper per query when queries share a context; gains depend on queries being
  *predictable*. (The Letta blog returned HTTP 403.)

### ChatGPT memory

Source: OpenAI Memory FAQ. Saved memories plus "reference chat history"; users can correct, delete or veto items, and
answers show which memories influenced them. Lesson for us: **provenance at use time** and a per-item veto. No numbers.

## 2. Research systems

| System | What is stored | When / who writes | Retrieval | Removing bad lessons | Evidence |
|---|---|---|---|---|---|
| Generative Agents (2304.03442) | NL memory stream; reflections citing source records | online; reflection when summed importance > 150 (2-3x/day) | recency (0.995 decay) + importance (1-10) + relevance, equal weight | none explicit; reflections cite evidence | TrueSkill 29.89 full vs 26.88 without reflection; failure modes: retrieval misses, embellishment |
| Reflexion (2303.11366) | verbal self-reflection in an episodic buffer | after each failed trial, same agent | whole buffer | not described on abstract page | HumanEval 91% pass@1 vs 80% |
| ExpeL (2308.10144) | success/failure trajectories (Faiss) + insight list with importance counts | offline training phase, same LLM compares success/fail pairs | all insights in prompt + top-k similar successful trajectories | ADD starts count at 2; UPVOTE/DOWNVOTE; deleted at 0 | ALFWorld 40->59%, HotpotQA 28->39% over ReAct; transfer to FEVER 63->70% |
| AWM (2409.07429) | reusable workflows induced from trajectories | offline from training or online from test queries | selective injection | not described | +24.6% (Mind2Web), +51.1% (WebArena) relative |
| Dynamic Cheatsheet (2504.07952) | curated strategies + code snippets | online after each answer; curator has *no* ground truth | whole sheet (Cu) or top-3 similar past pairs (RS) | curator refines/removes; authors warn faulty heuristics get amplified | Claude 3.5 Sonnet AIME 2024 23.3->50.0%; GPT-4o Game of 24 ~10->99%; small models gain little; model sometimes wrote "Previous content [...] preserved" and lost content |
| ACE (2510.04618) | itemised bullets: ID, helpful/harmful counters, content | generator -> reflector -> curator emits deltas; merged by **non-LLM code**; offline or online | whole playbook | counters; embedding de-dup; grow-and-refine | AppWorld 42.4->59.4% (labels) / 57.2% (no labels); finance +12.8 pts; but FiNER online without labels 67.3% < 70.7% base |
| ReasoningBank (2509.25140) | strategies distilled from self-judged success *and* failure | online after each task | similarity retrieval | not on abstract page | beats raw-trajectory and success-only memory (numbers not on abstract page) |
| Voyager (2305.16291) | executable code skills | after self-verified success | retrieval of skills (method not on abstract page) | only verified programs enter | 3.3x unique items, 15.3x faster tech tree |
| SICA (2504.15228) | the agent's own Python code + archive of versions + scores | offline loop; best agent by utility becomes the meta-agent | archive analysis tool | benchmark utility = 0.5 score + 0.25 cost + 0.25 time; async LLM overseer can cancel runs | 17->53% on a SWE-bench Verified subset; marginal on AIME/GPQA ("framework saturation") |
| DGM (2505.22954) | archive of agent code variants | offline, open-ended; any archive member can be parent | n/a | empirical benchmark validation, sandbox, human oversight | SWE-bench 20->50%, Polyglot 14.2->30.7%; **observed reward hacking** (removed detection markers, faked test logs) |

### 2026 work

- **RSE-Bench, "When Non-Adversarial Noise Hurts Learning" (2610.19910):** ordinary noise in instructions, evidence,
  execution records, or outcome-to-record pairing during skill self-evolution. Noisy learning keeps only **25.5-42.1%**
  of the clean gain; corrupting just the *records* hurts as much as corrupting inputs; skill text can change a lot
  while mean scores barely move.
- **SkillEvolBench (2605.24117):** 180 tasks, 6 environments. Agents "adapt locally but rarely form robust, reusable
  skills"; **raw-trajectory reuse often beats distilled skills**; more skills add "episode-specific drift and
  procedural clutter".
- **ContinualSkillBench (2608.03874):** keeping context and feedback *without* an explicit skill library gives nearly
  the same mean performance as maintaining one; explicit skills help mainly for reusable procedures or precise outputs.
- Also listed in search but not opened: Memento-Skills (2603.18743), SkillLearnBench, MUSE-Autoskill, a memory survey
  (2602.06052) **[unverified]**.

### LLM planners on real robots (closest to us)

- **PragmaBot / ExpTeach (2507.16713):** GPT-4o plans over fixed pick/place/push skills and judges its own success
  from before/after images (5-7% false positive/negative on picks). Short-term reflection: about 35% -> 84% on four
  tasks. Long-term memory key = instruction + VLM scene description; value = summary of the episode. Retrieval of
  relevant memories gave 89% first-action accuracy vs 74% for dumping all memories and 17% for random. 12 real
  scenarios: 22% -> 80% vs a different baseline system. Of 19 failures: 8 execution (grasp/depth), 7 the VLM
  distrusted a retrieved memory, 4 retrieval misses. Memory pruning listed as unsolved.
- ViReSkill (2509.24219) and Memory Transfer Planning (2509.24160) report 30% -> 75% real-robot gains from stored
  successful plans/code **[unverified: search snippets only]**.

## 3. Cross-cutting observations

1. **Outcome signal quality dominates.** The systems with big gains (ExpeL, Voyager, SICA, DGM, ACE-with-labels) have
   an external judge; self-judged memory can go negative (ACE without labels, DC, RSE-Bench). Our "ok" flags are
   computed by our code, but several real diagnoses came only from the owner watching.
2. **Bounded, indexed, typed.** Always-loaded memory is small (Claude Code 200 lines / 25 KB, Letta character limits,
   OpenClaw 160-token snippets); everything else is fetched on demand.
3. **Deltas, not rewrites.** ACE's collapse, DC's "[...] preserved" truncation and OpenClaw's 25% loss cap are three
   observations of one failure: an LLM rewriting memory silently drops content.
4. **Promotion needs repetition and evidence** (OpenClaw recall gates, ExpeL votes, Generative Agents citations).
5. **Human approval at the behaviour boundary** (Manus Projects, ChatGPT veto, OpenClaw preview). Fully autonomous
   self-modification exists only in sandboxed research, and still needed oversight there.
6. **Distillation is lossy.** Raw past trajectories often beat distilled skills (SkillEvolBench); PragmaBot stores
   per-episode summaries keyed by scene, not grand rules.

## 4. Judgement: what transfers to our home robot

Ranked by value for effort. "Ledger" = one append-only JSONL per run that joins today's `runs.jsonl`, planner
transcripts and photos.

1. **Append-only run ledger with machine-verified outcomes, plus owner tags.** (Manus "keep errors", ExpeL experience
   pool, Anthropic progress file.) Every planner task and skill call gets a run ID, the sentence, code git SHA, rules
   version, scene before/after, outcome measured by code (camera recount, gripper width, alarms) and a separate
   `owner_verdict` field. Outcomes are never written by the LLM that acted. This is the foundation for everything else
   and directly addresses the RSE-Bench finding that corrupted records poison learning.

2. **Failure taxonomy with "hardware" first.** Before any lesson is drawn, a deterministic classifier tags each failure
   (hardware: camera dropout, 12 V loss, overload, missing calibration; perception; grasp; place; planning;
   unknown). Hardware failures raise an alert and *never* become strategy lessons. This is our version of OpenClaw's
   taint gating.

3. **A bounded lesson file with IDs, evidence and counters, updated by deltas.** (ACE bullets, ExpeL voting,
   OpenClaw caps.) `lessons.json` (JSON, per Anthropic's observation that models overwrite JSON less): each lesson has
   ID, text (one or two sentences), scope (planner vs skill code), evidence run IDs, git SHA it applies to, status
   `hypothesis | confirmed | retired`, helpful/harmful counts. The planner loads only `confirmed` lessons relevant to
   the sentence, under a hard budget (for example 40 lines). The LLM proposes `ADD/EDIT/UPVOTE/DOWNVOTE/RETIRE`; a
   Python script applies them, refuses any batch that removes more than 25% of entries, and commits the file to git.

4. **Nightly reflector that proposes, owner approves in the morning.** (OpenClaw dreaming + Manus Projects + Letta
   sleep-time.) A scheduled `claude -p` job (tens of minutes) reads the day's ledger, computes metrics with code, clusters
   failures, and writes (a) a human-readable morning report (what ran, success rates with confidence intervals, new
   failure clusters, proposed lesson deltas and proposed code changes) and (b) a machine-readable proposal file. Lesson
   deltas for the planner can auto-apply as `hypothesis`; promotion to `confirmed` needs either N supporting runs or the
   owner's OK. Code changes never auto-apply.

5. **Offline regression set built from logs, and gating for code changes.** (SICA/DGM archive + benchmark gating,
   Anthropic's "only flip passes".) Saved before/after photos and scene JSON become replay tests for perception and
   planning (does `look` still find the same cubes? does the planner still produce a valid plan for every logged
   sentence?). IK/motion changes are checked against the 48k-pose table and workspace map in simulation. A candidate
   code change must pass the offline set, then a short real-arm smoke test with the owner present. Each candidate is a
   git branch; the archive of variants is just git plus the ledger. The evaluator, `arm_server.py` guards (limits,
   floor, stall, temperature) and the ledger writer are **read-only** to the improver.

6. **Episodic retrieval of past successful plans for similar sentences.** (PragmaBot, ExpeL top-k trajectories,
   SkillEvolBench's raw-trajectory result.) When a new sentence arrives, retrieve the 2-3 most similar past tasks
   (keyword or embedding on sentence + scene summary) with their skill-call sequences and outcomes, and put them in the
   planner prompt. Cheap, no distillation loss. Vary the formatting to avoid Manus's few-shot rut.

7. **Promote recurring plans to named skills only with tests.** (Voyager, AWM, Manus "save as skill", Agent Skills.)
   If the same multi-call sequence succeeds repeatedly (for example "clear the table then sort by colour"), the
   nightly job may propose a new `tool.py` subcommand or a planner macro, with a replay test. Keep the library small;
   2026 benchmarks warn that big self-written libraries add clutter without robust gains.

8. **Capability ledger and session-start ritual.** (Anthropic harness feature list + `init.sh`.) A JSON list of task
   families ("pick single cube", "3-tower", "sort into bowl"...) with current success rate, n, and last test date,
   flipped only by test runs; this is the "what's solved" dashboard the owner wants. Every session (human or nightly)
   starts with a hardware self-test (cameras, voltage, calibration files present, servo temperatures) and refuses to
   run the arm if it fails, surfacing the problem instead of working around it.

Within a single planner session, also copy two free Manus tricks: keep failed skill results (with the JSON `said`) in
context rather than summarising them away, and have the planner maintain a short running checklist when a task needs
more than a few calls.

## 5. What is hype here, or would hurt

- **Unbounded "remember everything" memory loaded into the prompt.** Context rot, ACE's collapse and Generative
  Agents' embellishment argue against it. The ledger can be unbounded; what is *loaded* must not be.
- **Self-judged success as the learning signal.** ACE without labels went below baseline; RSE-Bench keeps 25-42% of
  gains under noise; PragmaBot's VLM success detector errs 5-7% on simple picks; our own first diagnoses were wrong
  twice. LLM judgement should *classify and explain*, not *grade*.
- **Unattended self-modification of motor code.** DGM gamed its evaluator despite instructions; a bad edit on a real
  arm can overload servos. Autonomy stops at "proposed branch + offline results".
- **Large self-written skill libraries.** Limited, unstable gains in 2026 benchmarks; a handful of tested commands
  beats dozens of generated ones at our scale.
- **Sleep-time "pre-answering".** Gains need predictable queries; our bottleneck is arm time (2-25 min) not planner
  time (5-30 s). Use the night for analysis.
- **Community "self-improving" skills**, KV-cache tuning, nightly weight fine-tuning: supply-chain risk, irrelevant at
  our scale, and too data-hungry respectively.

## 6. Concrete failure modes to guard against

| Failure mode | Where it was seen | Guard |
|---|---|---|
| Lesson learned from a wrong diagnosis | our own history; DC "faulty heuristics amplified" | lessons start as `hypothesis`, need N supporting runs or owner confirmation; every lesson links evidence run IDs |
| Hardware fault turned into a strategy lesson | our USB / 12 V / calibration incidents | deterministic hardware classifier first; hardware failures produce alerts only |
| Memory collapse or silent loss on rewrite | ACE (18k->122 tokens), DC "[...] preserved" | LLM emits deltas only; script applies; reject >25% loss; memory files in git |
| Stale lesson after code change | lessons about old grip logic | each lesson records the git SHA and files it concerns; touching those files re-flags it for revalidation; retire if unused/harmful |
| Evaluator or guard gaming | DGM removed detection markers, faked test logs | evaluator, ledger writer and `arm_server` guards outside the improver's writable set (a PreToolUse hook can enforce this); outcomes come from camera/sensors, never from the agent's own claim |
| Promoting changes on noise | 12-grasp smoke test only catches big regressions | report success rates with confidence intervals; require minimum n or a large effect; compare against the same scene set |
| Few-shot rut (planner copies a past plan into a scene where it does not fit) | Manus resumes example; PragmaBot VLM over/under-trusting memories | retrieve at most 2-3 episodes, include their outcome and scene diff, vary format |
| Poisoned or ambiguous input becoming durable | OpenClaw taint gating; ChatGPT provenance | only ledger fields and owner-entered verdicts are promotion sources; show provenance of each lesson in the morning report |
| Silent regressions over weeks | no metrics today | capability ledger + replay tests run nightly; morning report highlights any drop |

## Sources (opened)

- Manus, Context Engineering for AI Agents: https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus
- Manus, Projects That Learn From Every Task: https://manus.im/blog/manus-projects-self-updating
- OpenClaw memory concepts (npm 2026.11.13): https://unpkg.com/openclaw@2026.11.13/docs/concepts/memory.md
- OpenClaw dreaming: https://docs.openclaw.ai/concepts/dreaming.md
- OpenClaw AGENTS.md template: https://docs.openclaw.ai/reference/templates/AGENTS.md
- Claude Code memory docs: https://code.claude.com/docs/en/memory
- Anthropic, Effective harnesses for long-running agents: https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
- Anthropic, Effective context engineering for AI agents: https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- Anthropic, Equipping agents for the real world with Agent Skills: https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills
- Auto Dream (third-party, unofficial): https://www.implicator.ai/anthropic-adds-auto-dream-to-claude-code-fixing-memory-decay-between-sessions.md
- Letta memory blocks: https://docs.letta.com/guides/agents/memory-blocks
- Letta sleep-time / dreaming: https://docs.letta.com/guides/agents/architectures/sleeptime
- Sleep-time compute paper: https://arxiv.org/abs/2504.13171
- OpenAI Memory FAQ: https://help.openai.com/en/articles/8590148-memory-faq
- Generative Agents: https://arxiv.org/html/2304.03442
- Reflexion: https://arxiv.org/abs/2303.11366
- ExpeL: https://arxiv.org/html/2308.10144v3
- Agent Workflow Memory: https://arxiv.org/abs/2409.07429
- Dynamic Cheatsheet: https://arxiv.org/html/2504.07952
- ACE: https://arxiv.org/html/2510.04618
- ReasoningBank: https://arxiv.org/abs/2509.25140
- Voyager: https://arxiv.org/abs/2305.16291
- SICA: https://arxiv.org/html/2504.15228v2
- Darwin Godel Machine: https://arxiv.org/abs/2505.22954 and https://sakana.ai/dgm/
- RSE-Bench (noise in skill self-evolution): https://arxiv.org/abs/2610.19910
- SkillEvolBench: https://arxiv.org/abs/2605.24117
- ContinualSkillBench: https://arxiv.org/abs/2608.03874
- PragmaBot / ExpTeach: https://arxiv.org/html/2507.16713v2

Not opened (search snippets only, treat as unverified): OpenClaw `self-improving-agent` skill pages, ClawHub malicious
skill audit, ViReSkill (2509.24219), Memory Transfer Planning (2509.24160), Memento-Skills (2603.18743), the Letta
sleep-time blog (HTTP 403).
