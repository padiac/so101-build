# 11. Survey: how the community grades tabletop manipulation, and a capability ladder for this arm (2026-12-16)

Question: is there an agreed way to say "what level is this robot at, what is missing, what comes next"? If so, how
does it map onto one SO-101, a top and a wrist camera, a bowl and six 3.3 cm cubes, driven either by LeRobot policies
or by Claude writing and calling Python skills?

Short answer: **there is no single agreed ladder.** Benchmarks grade on two separate things:

1. **What the task demands** (skill content): pick-place, place-on, multi-step, reasoning, contact-rich, and so on.
2. **How far the test is from what the system was built or trained on** (generalisation axes): position, distractors,
   lighting, camera, new objects, new wording, new task combinations.

The useful construction is a ladder for (1) and a checklist for (2), with each rung counted as passed only if it holds
up along the axes. That is what sections 2 and 3 do.

Marks used below: **[real]** = measured on physical robots; **[sim]** = simulation only; **[unverified]** = taken from a
search snippet or secondary summary, not from a page I read. Partial-credit scores are labelled as such.

---

## 1. The main taxonomies and what they grade on

### 1a. Benchmarks and datasets

| Source | Type | What it grades | Levels / categories |
|---|---|---|---|
| [LIBERO](https://libero-project.github.io) | sim, 130 tasks | Knowledge type to transfer | Spatial (same objects, new layouts), Object (new objects), Goal (same scene, new goal), Long (LIBERO-10, multi-step). Saturated: top VLAs report 95%+ ([LeRobot π0.5 repro 97.5% avg](https://huggingface.co/docs/lerobot/libero)) |
| [LIBERO-PRO](https://arxiv.org/abs/2510.03827) / [LIBERO-Plus](https://arxiv.org/abs/2510.13626) | sim | Robustness of the above | PRO: objects, initial positions, instructions, environment. Plus: layout, camera, robot initial state, language, light, background, sensor noise |
| [CALVIN](https://github.com/mees/calvin) | sim, 34 tasks | Long-horizon language chains | Chains of 5 instructions, scored by average successful chain length (0-5); train on scenes A-C, test on D |
| [VIMA-Bench](https://arxiv.org/abs/2210.03094) | sim, 17 task templates | Distance from training | L1 placement (same prompts, new positions), L2 combinatorial (known objects and textures in new pairings), L3 novel objects, L4 novel tasks. Task families: simple manipulation, visual goal reaching, novel concept grounding, one-shot video imitation, visual constraint satisfaction, visual reasoning |
| [RLBench](https://arxiv.org/abs/1909.12271) | sim, 100 tasks | Task breadth | Per-task variations (colour, count, position); PerAct's 18-task subset is the usual benchmark |
| [The Colosseum](https://arxiv.org/abs/2402.08191) | sim + small real check | Perturbation robustness on 20 RLBench tasks | 14 factors: manipulated-object colour/texture/size, receiver-object colour/texture/size, light colour, table colour, table texture, distractors, background texture, camera pose, object friction, object mass |
| [ManiSkill3](https://arxiv.org/abs/2410.00425) | sim | Breadth of domains | Table-top, mobile, dexterous, humanoid/bimanual, drawing, digital twins, quadruped |
| [Ravens / Transporter Nets](https://github.com/google-research/ravens) | sim, 10 tasks | Spatial precision and sequencing | block-insertion, place-red-in-green, towers-of-hanoi, align-box-corner, stack-block-pyramid, palletizing-boxes, assembling-kits, packing-boxes, manipulating-rope, sweeping-piles |
| [Code as Policies](https://ar5iv.labs.arxiv.org/html/2209.07753) | sim blocks-and-bowls, plus real demos | LLM-written policies | Long-Horizon vs Spatial-Geometric families, each under Seen/Unseen Attributes and Seen/Unseen Instructions |
| [VoxPoser](https://arxiv.org/html/2307.05973) | sim + 5 real tasks | LLM+VLM zero-shot | Object Interactions vs Spatial Composition; same seen/unseen splits; real tasks run static and with disturbances |
| [CaP-X / CaP-Bench](https://arxiv.org/html/2603.22435) | sim (187 tasks) + real Franka | Coding agents | 8 tiers: S1 high-level primitives with ground-truth state, S2 same with real perception, S3/S4 low-level primitives with/without examples, M1-M4 multi-turn with text, image, or image-diff feedback |
| [BridgeData V2](https://arxiv.org/html/2308.12952v3) | real, WidowX | Skill list + generalisation | 13 skills: pick-place, push, wipe, sweep, stack, fold cloth, drawers, doors, box flaps, knobs, switches, zippers, levers. Eval: seen tasks; unseen objects / unseen environment / both; cross-institution |
| [Open X-Embodiment](https://arxiv.org/abs/2310.08864) | real, 22 robots | Breadth | 527 skills, 160,266 tasks (no graded levels) |
| [DROID](https://arxiv.org/abs/2403.12945) | real, Franka | Scene diversity | 564 scenes, 52 buildings, 86 "tasks" = unique verbs; scene types classified by GPT-4V |
| [AgiBot World](https://arxiv.org/abs/2503.06669) | real, humanoid | Breadth | 217 tasks, 87 atomic skills (e.g. tie, open jar, peel, sweep), five deployment scenarios |
| [RoboMIND](https://arxiv.org/html/2412.13877v3) | real, 4 embodiments | Skill type + failure modes | 6 types: articulated, coordination (dual-arm), basic (grasp/lift/place), multi-object interaction, precision (pour, insert), scene understanding. 9 failure categories (inaccurate positioning, cannot close gripper, cannot approach, early release, drop, cannot release, cannot return home, collision recovery, excessive speed) |
| [Galaxea Open-World](https://arxiv.org/html/2509.00576v1) | real, mobile bimanual | Breadth | 150 task categories, 50 scenes, 58 skills [unverified skill count] |
| [BEHAVIOR-1K](https://behavior.stanford.edu) | sim, household | Long-horizon activities | 1,000 activities; 2025 challenge used 50 tasks with partial credit (fraction of goal predicates met) |
| [GM-100](https://arxiv.org/html/2601.11421) | real, 2 bimanual platforms | Long-tail physical common sense | 100 tasks chosen from human-object-interaction primitives; metrics: success rate, partial success rate (subtasks), action prediction error |
| [ATOM-Bench](https://arxiv.org/abs/2606.16826) | real, single + dual arm | Atoms vs composition | 30 atomic tasks split into motor atoms and instruction atoms; 24 held-out compositions; Atomic Score and Compositional Failure Share |
| [RoboArena](https://arxiv.org/html/2506.18123v2) | real, DROID Franka | Ranking, not levels | Evaluator-chosen tasks, double-blind pairwise; tasks tagged by type (pick-place, open-close, tool use) and scene (lighting, clutter) |
| [RoboColosseum](https://arxiv.org/html/2611.02497) | real, incl. **SO-101** | Ranking + fixed fine-tune suite | Open Track (pairwise, evaluator-chosen tasks) and Fine-tune Track (20 tasks, 100 demos each). Categories: Pick/Place, Stack/Arrange, Open/Close, Reorient, Deformable, Tool/Interaction. Progress score + success |

### 1b. Generalisation-axis taxonomies (no task list, just "how far from training")

| Source | Axes |
|---|---|
| [STAR-Gen](https://arxiv.org/html/2503.01238v1) (Gao et al. 2025, RA-L 2026) | 22 axes in 7 groups. Visual: image augmentation, scene, task-object appearance, viewpoint. Semantic: object properties, rephrase, multi-object reference, human affordances, internet knowledge. Behavioural: hidden object/scene physics. Mixed: object pose, interacting scene (clutter, height), morphed objects, embodiment, motion adverbs, spatial relations that change behaviour, noun swap, new verbs, new object |
| [OpenVLA eval](https://arxiv.org/abs/2406.09246) | Visual (background, distractors, colours), Motion (positions, orientations), Physical (sizes, shapes), Semantic (new targets, instructions, internet concepts), Language grounding (pick the named object among several) |
| [Gemini Robotics](https://arxiv.org/html/2503.20020v1) | Visual (background, lighting, distractors, textures), Instruction (paraphrase, typos, other languages, specificity), Action (new initial conditions, new object instances); 1.5 adds Task generalisation |
| [Xie et al. "Decomposing the Generalization Gap"](https://arxiv.org/html/2307.03659v1) | 11 factors; real-robot ordering easiest to hardest: background, lighting, distractors, table texture, **camera pose** |
| [Colosseum](https://arxiv.org/abs/2402.08191) | 14 factors (above); distractor count, target colour and lighting hurt most |

### 1c. "Levels" proposals (whole-robot scales, not manipulation-specific)

| Source | Levels |
|---|---|
| [Wang and Sun 2025, "Toward Embodied AGI"](https://arxiv.org/html/2505.14235v1) | L1 single task; L2 compositional (decompose instructions over a skill library); L3 conditional general-purpose; L4 highly general (unseen tasks); L5 all-purpose. Puts the field between L1 and L2 |
| [LoEI, "Levels of Embodied Intelligence"](https://arxiv.org/abs/2612.05701) (Dec 2026, 57 authors) | L0 programmed; L1 learned specialist; L2 frozen generalist; L3 retains experience (turns a recurring failure into a lasting repair); L4 chooses what to learn next; L5 improves its own learning procedure. Audit of 24 systems: none had public evidence for L3 ([summary](https://hyper.ai/en/papers/2612.05701)) |
| [Beer, Fisk, Rogers 2014, LORA](https://doi.org/10.5898/JHRI.3.2.Beer) | 10 levels of autonomy in human-robot interaction, from teleoperation to full autonomy, split by who senses, plans and acts |

Nothing I found defines an accepted L1-L5 scale for tabletop manipulation specifically. VIMA's four levels and the
CaP/VoxPoser seen/unseen splits are the closest "graded" designs, and both happen to use blocks and bowls.

---

## 2. Merged ladder for this arm

Design rules:

- Rungs measure **what the task demands**. Generalisation axes (2b) are applied on top of each rung.
- A rung counts as **passed** when: 20 trials on the base condition reach at least 18/20, and every axis the rung
  lists reaches at least 14/20. With 20 trials the 95% interval is roughly plus or minus 15 points, and the earlier
  SO-101 retest result (40/120 placements flipped on the same checkpoint, see `reference-so101-demo-scaling-paper`)
  says gaps under about 25 points are noise. So compare rungs, not single percentage points.
- Score **both success and the system's own verdict**. A rung where the robot reports success wrongly is not passed
  (this is the RoboMIND/Anthropic-agent-eval point: an outcome you cannot trust is worse than a failure).
- Record time per trial. RoboColosseum caps SO-101 tasks at 25-30 s; that cap suits VLAs, not a planner that spends
  20-26 s per cube, so log time and compare progress scores without the cap.
- Rungs 5 and 6 are **parallel branches** (reasoning vs dexterity), not strictly ordered.

| Rung | Name | Community anchor | Concrete test with cubes and bowl (plus at most one cheap prop) |
|---|---|---|---|
| **L0** | See and reach | infrastructure; RoboMIND "inaccurate positioning" is the top failure | (a) `look` finds all 6 cubes, 20 random layouts. (b) Touch the centre of a cube at 9 grid points; measure error with the wrist camera; pass if 90% within 1 cm |
| **L1** | Single pick-place, one known object | VIMA L1, SmolVLA "pick-place", BridgeV2 seen tasks, LIBERO-Object | Red cube into the bowl, from 5 marked start spots x 4 = 20 trials. Bowl fixed |
| **L2** | Pick the named object among several, anywhere | OpenVLA "language grounding", STAR-Gen S-PROP, ATOM instruction atoms, 2606.08881 "selective colour sorting" | 6 cubes scattered randomly (new layout each trial), bowl moved each trial; 20 random "put COLOUR in bowl / on table" commands. Pass also requires the right cube, not any cube |
| **L3** | Precise relational placement | CaP Spatial-Geometric, Ravens precise placing, SmolVLA "stacking" (2 cubes), CaP-X "cube stack" | (a) Place-on: A on B, 20 trials over a 3x3 grid of B positions; success = A rests on B after 5 s, and the system's own verdict matches. (b) "Put the green cube 5 cm left of the bowl" with a ruler check, tolerance 1 cm. (c) Three cubes in a straight line, touching |
| **L4** | Multi-step composition with state tracking and recovery | CALVIN chains, LIBERO-Long, CaP Long-Horizon, RoboColosseum `stack_cubes`, GM-100 partial success, ATOM compositions | (a) **RoboColosseum `stack_cubes` replica**: red bottom, blue middle, white top, one black distractor; progress score 0 / 0.5 / 1 per placed layer. (b) Sort all 6: warm colours in the bowl, cool colours in a row on the table. (c) Chain of 5 random one-step instructions, scored CALVIN-style by average successful chain length |
| **L5** | Unseen instructions and reasoning | CaP Unseen-Attributes/Unseen-Instructions, VIMA L4, STAR-Gen semantic axes, ATOM "counting and logical filtering" | A fixed battery of 20 sentences never used in development: counting ("put three cubes in the bowl"), negation ("everything except red"), ordering ("rainbow order left to right"), relations ("the cube nearest the bowl"), world knowledge ("the colour of the sky"), visual goal ("make it look like this photo", VIMA visual goal reaching), occlusion reasoning (cube under another) |
| **L6** | Beyond pick-place: contact, new geometry, disturbance | RoboMIND precision, BridgeV2 push/sweep, RoboColosseum Reorient and Tool/Interaction, VoxPoser "with disturbances", STAR-Gen new object | (a) Push a cube along the table to a mark without grasping. (b) Reorient: turn a cube so a sticker faces up. (c) One cheap prop, e.g. a paper cup: put a cube in the cup, or knock the cup upright. (d) Disturbance: a person moves the target cube or the bowl mid-task |
| **L7** | Improves itself over time | LoEI L3 ("retained experience"); [12-research-evaluation](../learning-loop/12-research-evaluation.md) capability vs regression evals | Pick one recurring failure (e.g. P3 place-on). Let the system run unattended N trials with self-reset, write a retained fix (skill change or memory note), then test on **held-out** layouts against a matched control that does not get the fix. Pass if the held-out gain beats the noise band |

### 2b. Generalisation axes and their home tests

Run each at the highest rung currently passed (usually L1 or L2). 10 trials per axis is enough to see a collapse;
20 to claim a pass.

| Axis | Literature names | Home test (cubes + bowl, at most one cheap prop) | Prior on difficulty |
|---|---|---|---|
| Position and orientation | VIMA L1, STAR-Gen VB-POSE, OpenVLA Motion, LIBERO-PRO initial position | Starts at the edge of reach, cubes rotated 45 degrees, bowl moved | LIBERO-PRO: OpenVLA and π0 fall to 0% when only initial positions change [sim] |
| Distractors and clutter | Colosseum Distractor, STAR-Gen VB-ISC | Add 5 unrelated small items (pens, coins, a lid) between cubes | Colosseum: among the three most harmful factors |
| Lighting | Colosseum Light_Color, Xie lighting | Desk lamp on/off, warm coloured bulb, daylight vs night | Easy for learned policies in Xie (83% kept) [real]; but a colour-threshold detector may be the weak point here |
| Table / background | Colosseum Table_Color/Texture, Background | Printed tablecloth or wrapping paper under the workspace | Table texture is mid-hard in Xie (53% kept) [real] |
| Camera viewpoint | LIBERO-Plus camera, Xie camera pose, STAR-Gen V-VIEW | Shift the top camera 3-5 cm or tilt 5-10 degrees, run without recalibration; then with a quick recalibration | **Hardest axis** in Xie (46% kept) [real] and LIBERO-Plus [sim]. For a geometry pipeline this tests calibration sensitivity |
| Robot initial state | LIBERO-Plus robot init | Start from a random joint pose instead of home | LIBERO-Plus: among the most sensitive [sim] |
| Object appearance | VIMA L3, Colosseum MO_Color/Size, STAR-Gen V-OBJ | A cube of a 7th colour; a smaller or bigger cube (e.g. LEGO Duplo); a different bowl | Colosseum real: target colour change cost 82.6% of success [real, small] |
| New geometry | STAR-Gen VSB-NOBJ, OpenVLA Physical | A ping-pong ball, a short cylinder (marker cap), a paper cup | The "not cubes" item in NEXT.md |
| Hidden physics | STAR-Gen B-HOBJ, Colosseum mass/friction | Tape a coin inside a cube (heavier), wrap one in tape (slippery) | No force sensing here, so expect grip-detection errors |
| Language paraphrase | STAR-Gen S-LANG, Gemini instruction axis | 10 paraphrases, a Chinese version, typos | LLM path should be near ceiling; LIBERO-Plus finds VLAs largely ignore language [sim] |
| Relational / referring language | STAR-Gen S-MO, SB-SMO | "the cube left of the blue one", "the one nearest the bowl" | Semantic axes weakest for all VLAs in STAR-Gen [real] |
| Novel combinations | VIMA L2, ATOM compositions | Hold out some colour x destination pairs from development, then test them | ATOM: atomic skill does not reliably carry over to compositions [real] |
| Horizon length | CALVIN, LIBERO-Long | Same task at 2, 4, 6 cubes; plot success vs number of steps | With 88% per grasp, all 6 in a row succeed about 46% of the time, so long tasks need recovery, not just accuracy |
| Disturbance | VoxPoser disturbances | Move the target or the bowl while the arm is moving | VoxPoser real: 88% static to 70% disturbed; LLM+primitives baseline 24% to 0% [real] |

---

## 3. What systems reach on real robots in 2025-2026, per rung

Numbers are success rates unless marked "progress" or "partial credit". Trial counts and demo counts are given where
known, because they matter more than the model names.

| Rung | Results | Read |
|---|---|---|
| L1 single pick-place | SmolVLA on SO-100 pick-place 75%, ACT 70%, π0 100% (50 demos, partial credit 0.5 grasp + 0.5 place) [real] ([SmolVLA](https://arxiv.org/html/2506.01844v1)). SO-101 Pick-Place-Lego: SmolVLA 90% in-distribution, 50% new positions; ACT 70% / 40% [real]. SO-101 "pen transfer": π0.5 95%, ACT 75%, SmolVLA 70% (100 demos, 20 trials) [real] ([2606.08881](https://arxiv.org/html/2606.08881)). SO-101 ball into basket, ACT 37/40 at 100 demos [real] (arXiv 2610.37170, from project memory). Gemini Robotics in-distribution: above 80% on half of 20 tasks [real] | Fine-tuned single-object pick-place on cheap arms is solved to 70-100% with 50-100 demos. **Position generalisation is the drop** (90 to 50) |
| L2 select by name | SO-101 "put the pink block in the plate, remove the others": ACT 0%, SmolVLA 5%, Wall-X 0%, π0.5 10% (100 demos, 20 trials) [real] ([2606.08881](https://arxiv.org/html/2606.08881)). SmolVLA "sorting" red/blue into fixed boxes 70%, π0 45%, ACT 25% (partial credit) [real]. STAR-Gen: semantic generalisation weak for every model; in compositional tests OpenVLA 6/10, π0 re-impl 1/10 on semantic pairs [real] ([STAR-Gen](https://arxiv.org/html/2503.01238v1)). LIBERO-Plus: models largely ignore the language instruction [sim] | **The clearest wall for learned policies on low-cost arms.** The same thing this project saw: SmolVLA could put a cube in the bowl but not pick by colour (MODELS.md). A planner with a colour detector skips this wall |
| L3 place-on / precise | 2-cube stack on SO-100: SmolVLA 90%, ACT 50%, π0 40% (partial credit) [real]. CaP-X on Franka, 25 trials: human-written code "cube stack" 84%, base Qwen2.5-Coder-7B 12%, after RL 76% [real] ([CaP-X](https://arxiv.org/html/2603.22435)). Block-on-block on AgiBot G2: STVLA 100% vs π0.5 about 42% [real, unverified] ([STVLA](https://arxiv.org/pdf/2611.16589)). CaP Spatial-Geometric: 89% seen, 73% unseen attributes, 62% unseen instructions [sim, privileged perception] | Hand-written code on a good arm lands around 84%. That is the most honest reference for this project's skill-library path |
| L4 multi-step | **SO-101 `stack_cubes` (3-cube tower, 30 s, 100 demos, 25 trials): π0.5 84% success / 90 progress, GR00T N1.7 68% / 81, MolmoAct2 52% / 69, G0.5 16% / 42, LingBot-VLA v2 0% / 20** [real] ([RoboColosseum](https://arxiv.org/html/2611.02497)). SO-101 "all snacks into the box": π0.5 55%, Wall-X 30%, ACT 10%, SmolVLA 10% [real]. GM-100 on Dobot Xtrainer, 10 tasks: π0.5 24.9% success / 53.9% partial, π0 4.4% / 32.1%, DP 1.6% / 7.0% [real] ([GM-100](https://arxiv.org/html/2601.11421)). Gemini Robotics long-horizon dexterous tasks after 2-5k episodes: 79% average [real]. CALVIN ABC to D average chain length about 4.0 of 5 [sim]. LIBERO-Long 92-96% [sim, saturated]. BEHAVIOR Challenge 2025 winner: 12.4% success, 0.26 Q-score on 50 household tasks [sim] ([write-up](https://robot-learning-collective.github.io/winning-behavior-1k-challenge)) | Fixed, practised multi-step tasks reach 70-85% with 100 demos and a strong pretrained VLA. Broad long-horizon suites are still at 10-25% |
| L5 reasoning / unseen instructions | CaP: Long-Horizon 97% seen to 80% unseen instructions [sim]. VoxPoser real, 5 tasks zero-shot: 88% static [real, 10 trials each]. RoboColosseum Open Track (evaluator-chosen open-world tasks): frontier agents beat VLAs on progress by 5.3 points over 901 pairs; Claude Opus 5.5 +12.1 points and top on SO-101; but **no system exceeded 13% full success in any category** [real]. ATOM-Bench: counting and logical filtering are where policies fail [real]. Gemini Robotics 1.5 progress: instruction generalisation 0.76, task generalisation 0.70 [real, from DeepMind's model page, unverified] | LLM-driven systems lead here. Full success on open-ended tasks stays low because execution (L3/L6) fails, not because the plan is wrong |
| L6 contact / new objects / disturbances | RoboColosseum SO-101: upright_bottle 96% (GR00T), remove_screwdriver 84% (π0.5), cube_drawer 72% (GR00T) after 100 demos [real]. VoxPoser with disturbances 70% (from 88%); LLM+primitives baseline 0% [real]. Colosseum: target colour change cost 82.6% of success [real, small]. RoboColosseum G1 humanoid: no policy completed any of 5 tasks [real] | Learned policies handle single practised contact tasks; reacting to disturbances needs closed-loop perception, which code-only planners lack unless built in |
| L7 self-improvement | LoEI audit: 0 of 24 systems had public evidence of sustained autonomous improvement with matched controls [review] ([LoEI](https://arxiv.org/abs/2612.05701)). CaP-X shows multi-turn execution feedback and visual differencing raise coding-agent success [sim + real] | Open frontier. Even a small, well-controlled home demonstration would be ahead of what is publicly documented |

---

## 4. Where this setup stands, and what to try next

### 4a. Placement (from NEXT.md, PROBLEMS.md, MODELS.md, the run ledger)

| Rung | LLM + skills path | LeRobot policy path |
|---|---|---|
| L0 see and reach | Passed in practice (look finds cubes; misses outside workspace) | n/a |
| L1 single pick-place | **Passed**: about 88% per grasp (149/169 in the ledger), 20-26 s per cube | **Passed, roughly**: one cube into the bowl, empty the bowl (ACT, SmolVLA) |
| L2 select by name anywhere | **Passed on base condition** (colour moves reliable, 12/12 in the latest session); not yet tested along axes | **Not passed**: no colour selection. Matches the literature wall (0-10% on SO-101 in 2606.08881) |
| L3 place-on / precise | **Not passed**: `move X on:Y` 1/2; verdict unreliable (P3); tower aim drifts 2.4 cm at layer 3 (P1) | Not attempted |
| L4 multi-step | **Partial**: decomposes one-sentence tasks, recovers some failures, reports honestly; but one-sentence 3-tower failed twice, programmatic 5-layer tower unstable | Not attempted |
| L5 reasoning | **Partial, untested as a battery**: inferred an occluded cube under a stack; 4 categories of one-sentence tasks succeeded | Not applicable without language grounding |
| L6 contact / new objects | Push-apart (`spread`) works; nothing else tested | Not attempted |
| L7 self-improvement | Not started (learning-loop design docs exist) | n/a |

**Summary: solid L2 on the base condition, stuck at the L3 gate, with L4 and L5 abilities already present but
capped by L3.** In Wang-Sun terms that is the L1-L2 boundary the review assigns to the whole field; in LoEI terms it is
L0-L1 (programmed skills plus an LLM planner, no retained learning).

The bottleneck shape matches the literature: CaP-X's human-written code stacks at 84% on a Franka, and the LLM path here
is a code-and-skill system on a much less precise arm, with a top camera whose height error grows with tower height.

### 4b. The three most informative rungs to attempt next

1. **L3 place-on, 20 trials, success and verdict scored separately.** This is the gate: every L4 task (towers, "put X
   on Y") and much of L5 passes through it. External anchors exist at the same granularity (SmolVLA 2-cube stack 90%
   partial credit on SO-100; human code 84% on Franka). It also measures the thing most likely to make results
   untrustworthy: whether the system knows it succeeded. Use the 3x3 grid of base-cube positions so the result says
   where it fails, not just how often. Cost: one session, no props.

2. **The RoboColosseum `stack_cubes` replica on L4 (red, blue, white tower plus a black distractor, progress 0/0.5/1,
   25 trials, time logged).** This is the only published result on **the same arm** for a multi-step cube task:
   π0.5 84%, GR00T N1.7 68%, weaker VLAs 0-52%, all after 100 demos. Running the LLM path on the same protocol gives a
   direct "where are we vs. fine-tuned VLAs" number. Optionally record 100 teleop demos of the same task and fine-tune
   SmolVLA or ACT locally to get a learned-policy point on the same scale (π0.5 and GR00T fine-tuning are likely beyond
   a 10 GB RTX 3080; check before planning). Do this after rung 1 improves, or run it now as a baseline.

3. **A Colosseum-lite axis sweep at L2 (10 trials each: lamp/colour light, tablecloth, 5 distractors, top camera
   nudged 3-5 cm, a 7th-colour or Duplo cube, a random start pose).** "Reliable" today is measured on one lighting and
   one table. The literature says camera pose and target appearance are where systems collapse, and a colour-threshold
   plus fixed-calibration pipeline is plausibly most exposed to exactly those. It takes about two hours, needs a
   tablecloth and a lamp at most, and tells you whether L2 is really passed before building L3-L4 on it.

A cheap fourth, if a session has no arm time: **the L5 sentence battery** (20 held-out sentences covering counting,
negation, ordering, relations, world knowledge, photo goal). Most of it runs through the existing planner and would
show whether reasoning is a strength worth leaning on while L3 is fixed.

---

## Sources

Benchmarks and datasets: [LIBERO](https://libero-project.github.io), [LeRobot LIBERO docs](https://huggingface.co/docs/lerobot/libero),
[LIBERO-PRO](https://arxiv.org/html/2510.03827v1), [LIBERO-Plus](https://arxiv.org/abs/2510.13626),
[CALVIN](https://github.com/mees/calvin), [VIMA](https://arxiv.org/abs/2210.03094), [RLBench](https://arxiv.org/abs/1909.12271),
[The Colosseum](https://arxiv.org/html/2402.08191v2), [ManiSkill3](https://arxiv.org/abs/2410.00425),
[Ravens](https://github.com/google-research/ravens), [Transporter Networks](https://arxiv.org/abs/2010.14406),
[Code as Policies](https://ar5iv.labs.arxiv.org/html/2209.07753), [VoxPoser](https://arxiv.org/html/2307.05973),
[CaP-X](https://arxiv.org/html/2603.22435), [BridgeData V2](https://arxiv.org/html/2308.12952v3),
[Open X-Embodiment](https://arxiv.org/abs/2310.08864), [DROID](https://arxiv.org/abs/2403.12945),
[AgiBot World](https://arxiv.org/abs/2503.06669), [RoboMIND](https://arxiv.org/html/2412.13877v3),
[Galaxea Open-World / G0](https://arxiv.org/html/2509.00576v1), [BEHAVIOR Challenge](https://behavior.stanford.edu/challenge),
[BEHAVIOR 2025 winner write-up](https://robot-learning-collective.github.io/winning-behavior-1k-challenge),
[GM-100](https://arxiv.org/html/2601.11421), [ATOM-Bench](https://arxiv.org/abs/2606.16826),
[RoboArena](https://arxiv.org/html/2506.18123v2), [RoboColosseum](https://arxiv.org/html/2611.02497).

Generalisation and policies: [STAR-Gen](https://arxiv.org/html/2503.01238v1) ([site](https://stargen-taxonomy.github.io)),
[OpenVLA](https://arxiv.org/abs/2406.09246), [Gemini Robotics](https://arxiv.org/html/2503.20020v1),
[Gemini Robotics 1.5 page](https://deepmind.google/models/gemini-robotics/gemini-robotics/),
[π0.5 paper](https://arxiv.org/abs/2504.16054) and [blog](https://www.pi.website/blog/pi05),
[Xie et al. generalisation gap](https://arxiv.org/html/2307.03659v1), [SmolVLA](https://arxiv.org/html/2506.01844v1),
[SO-101 VLA benchmark 2606.08881](https://arxiv.org/html/2606.08881), [STVLA](https://arxiv.org/pdf/2611.16589).

Levels: [Toward Embodied AGI](https://arxiv.org/html/2505.14235v1), [LoEI](https://arxiv.org/abs/2612.05701),
[Beer, Fisk, Rogers 2014](https://doi.org/10.5898/JHRI.3.2.Beer).

Not verified against the primary text: the π0.5 blog's 94% OOD figure (subtask-averaged, mock homes, not used above),
Gemini Robotics 1.5 progress scores (DeepMind page via search snippet), STVLA numbers, Galaxea skill count,
CALVIN state of the art (aggregators). π0.5's real-home numbers exist only in figures and are not quoted.
