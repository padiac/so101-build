# 10 · Survey: what people do with low-cost arms, and what to aim for next

Date: 2026-12-16. Written by a research sub-agent for `NEXT.md` ("候选目标").
Question from the owner: *"I can place cubes, so could I learn chess, or something else?"*

Setup assumed throughout: one SO-101 (Feetech STS3215, stock parallel gripper, reach about 30 cm), top-down webcam + wrist webcam,
RTX 3080 10 GB, a black bowl and six 3.3 cm coloured cubes. Two control routes: LeRobot policies (ACT, SmolVLA) from teleop demos,
and Claude writing Python skills (look / cube to bowl or table / cube on cube / stack) and planning with them.
Today: about 90%+ per grasp, 20-26 s per cube, stacking unreliable (5 high best), no force sensing.

**How to read the evidence.** Most community material is a video, a dataset, or a hackathon write-up with **no success rate**.
I say "no numbers" whenever that is the case. Numbers from papers are marked *paper*, numbers from blogs *self-reported*,
and *real* vs *sim* is stated.

Tags for general skills a task exercises:
**[P]** precise placement · **[N]** perception of new objects · **[M]** multi-step planning · **[D]** deformables ·
**[T]** tool use · **[H]** interaction with a person · **[F]** contact / force.

---

## 0. Short answer

1. **Chess: yes, but not as a first step, and not with real chess pieces first.** The people who did real chess on SO-100 needed
   a redesigned gripper, a custom-trained piece detector and either hundreds of demos or a deliberately overfit opening
   (Raju, Chojins), and none published a success rate. Our blockers are concrete: a full board barely fits in 30 cm reach,
   rounded pieces slip in the stock gripper, and a top-down camera cannot tell a bishop from a pawn.
   The cheap route is **mini-chess (5x5 Gardner or 6x6 Los Alamos) played with stickered cubes on a paper board**, with the
   engine tracking piece identity so the camera only has to see "occupied / which colour". That reuses the cube skill we already have.
2. **The best immediate target is a board game against a person using the six cubes we own**: Three Men's Morris
   (tic-tac-toe where each side has 3 pieces and then moves them) uses exactly 6 cubes. It exercises grid-precise placement,
   reading the human's move, and turn-taking, and it is the natural stepping stone to mini-chess.
3. **Our architecture is the one that currently wins on SO-101.** The only controlled comparison I found
   (SO-101 Bench, 2026) has an LLM writing code over perception + IK + a learned grasp tool beating every VLA on real hardware
   (64% vs 53% best VLA). Its failures look like ours: placement precision and slowness. So "grow the skill library and
   precision" is a better bet than "switch to end-to-end VLA".
4. **The community's task distribution is lopsided**: pick/place of cubes dominates; then cups, stacking, pens, insertion,
   chess, Lego, folding, sorting, tic-tac-toe. Pouring, Hanoi, drawing, handover and tidy-up are rare, which is
   where a home setup could do something less common.

---

## 1. What the community actually records (Hugging Face datasets)

Method: Hugging Face API, datasets tagged `so100`, `so101`, `so-100`, `so-101`, top 1000 by downloads for each tag
(the API caps at 1000), deduplicated to **2,098 datasets**. Counted keywords in dataset names. Names are noisy
(many are `test`, `eval`), so treat counts as relative, not absolute.

| Keyword family in dataset name | Count (of 2,098) |
|---|---|
| test / eval / debug | 438 |
| pick / place / grab / grasp | 349 |
| cube / block | 239 |
| cup / mug | 72 |
| box | 56 |
| stack | 54 |
| insert / peg / plug / cable | 42 |
| pen / marker (as a token) | 40 |
| chess | 35 |
| bowl | 34 |
| lego | 31 |
| fold / cloth / towel / shirt | 28 |
| wipe / sweep / clean | 28 |
| sort | 24 |
| tic-tac-toe | 23 |
| drawer | 17 |
| handover / hand | 13 |
| button / press | 11 |
| screw | 11 |
| pour / scoop | 7 |
| hanoi | 6 |
| tidy / cleanup | 3 |
| draw / paint / write | 2 |

Examples worth opening:
chess [Chojins/chess_game_001_blue_stereo](https://huggingface.co/Chojins) (577 episodes) and [Cornito/so101_chess17](https://huggingface.co/datasets/Cornito/so101_chess17) (190 episodes, task string "Play chess");
tic-tac-toe [DanqingZ/tic_tac_toe_grid_8](https://huggingface.co/datasets/DanqingZ/tic_tac_toe_grid_8) (one dataset per grid cell, task "Grasp the cube and put it to grid 8.");
Hanoi [kaiserbuffle/hanoiv6](https://huggingface.co/datasets/kaiserbuffle/hanoiv6) (22 episodes, task "Hanoi tower.");
drawers [lirislab/close_top_drawer_teabox](https://huggingface.co/datasets/lirislab/close_top_drawer_teabox);
buttons [armnet/busybox_push_green_button](https://huggingface.co/datasets/armnet/busybox_push_green_button);
plugs [CarolinePascal/plug_socket_single](https://huggingface.co/datasets/CarolinePascal/plug_socket_single);
pouring [ammiellewb/so101_liquid_pouring](https://huggingface.co/datasets/ammiellewb/so101_liquid_pouring), [fhliang/so101_pour_coffee](https://huggingface.co/datasets/fhliang/so101_pour_coffee);
towel [Odog16/so100_tea_towel_folding_v1](https://huggingface.co/datasets/Odog16/so100_tea_towel_folding_v1);
handover [MoAIBo/so101_tb4_handover_teleop1k_hil_merged_20261026](https://huggingface.co/datasets/MoAIBo/so101_tb4_handover_teleop1k_hil_merged_20261026);
sweeping [lirislab/sweep_tissue_cube](https://huggingface.co/datasets/lirislab/sweep_tissue_cube).
Datasets carry no success rates; they only show that someone tried the task.

### LeRobot Worldwide Hackathon (June 2025), 190 datasets from ~100 teams

Source: [LeRobot-worldwide-hackathon org](https://huggingface.co/LeRobot-worldwide-hackathon) dataset list, and the
[winners Space](https://huggingface.co/spaces/LeRobot-worldwide-hackathon/all-winners) (ranks come from video file names
in `maringetxway/all-winners`; tasks below are inferred from dataset names, not from write-ups, unless linked).

Grouped by task family (dataset name in brackets):

- **Games / play**: tic-tac-toe (`85-TicTacToe`, `327-flowrl-tictactoe`), rock-paper-scissors (`154-JOSEADORES`, 125 episodes), shell game / cups and ball (`196-ShellGame`, `203-checkerboard-shellgame`), air hockey (`134-npaka-studio`, rank 29), casino dealer cards and dice (`325-casino-dealer`), piano (`376-RobotLancers-Piano`), golf / mini-golf, Squid-Game "red light green light" (`201-SeeNGrip`, rank 8).
- **Insertion / assembly**: battery insertion and opening an alligator clip (`141-Electrify`, **rank 4**), peg-in-hole, cube and arc into shaped holes (`292-AlorsCent`), screw in bolt and shape sorter (`315-vectioneer`), carton press-fit, PCB manipulation, lock insertion (`267-CheckLock`).
- **Food / kitchen**: sandwich assembly (`22-leChef`, **rank 1**), fries, sushi, strawberries, garlic, candy from drawer, coffee scooping, barista, bimanual water pouring (`46-3580`, real and sim), pouring liquid (`91-AM-PM`).
- **Cleaning**: sponge wipe (`83-Cracked-Team`, rank 28), clean workspace, clean table after meal, paper to trash, biowaste, recycling.
- **Sorting**: colourful blocks, balls, thermal sorting (`353-TheTuTuLove`, rank 12), medical supplies, boxes on a conveyor, "odd one out".
- **Drawing**: "Draw a square" (`338-Robrandt`, 50 episodes), draw smiley (`370-drawn-to-caffeine`), mark table, `162-Les_traboules-record_draw_lerobot`.
- **Interaction**: shake hand (`12-PataRos`), give and take (`TEAM_54-TEAM_ACE`, rank 20), hand to candy, EMG-sensor control (`7-LeCyborg`, rank 13).
- **Deformables**: shirt folding (`250-ez_2_ai`, **rank 2**), `laundrymasters-fold`.
- **Lego / building**: Lego pixel art, "Place the cube on the grid" (`160-LegoBot`, bimanual SO-100, 52 episodes, rank 22), Lego picking, stacking.
- **RL**: HIL-SERL push (`291-jpizarrom`, rank 10).

Reading: nearly every team trained ACT / SmolVLA / GR00T from 5-200 teleop demos in one weekend. Winning entries are
multi-step but in a **fixed scene** (leChef: 200 episodes, one ACT model, plus a 7th axis rail). Almost none used an LLM to plan.

---

## 2. LLM / VLM-driven tabletop manipulation (the route we are on)

| Who | Arm | How | Tasks shown | Numbers |
|---|---|---|---|---|
| [SO-101 Bench](https://arxiv.org/abs/2610.36420) (paper, 2026) | SO-101 | Frozen LLM writes Python over open-vocab segmentation (SAM3), 3D localisation, IK; grasp handed to a fine-tuned VLA (Galaxea 0.5) as a tool; agent monitors and recovers | Put in bin, next to, between, push/move to | **Real: agent 64%, Galaxea alone 53%, GR00T N1.7 24%, π0.5 18%, MolmoAct2 16%** (45 layouts). Sim 83%. Ablation: direct tool calls 35%, code harness 67%, + VLA grasp tool 85%. Real failures: 6/16 missed placement criteria, 5/16 knocked over the light bin. Median real rollout **197 s** vs 38-59 s for VLAs |
| [IliaLarchenko/robot_MCP](https://github.com/IliaLarchenko/robot_MCP) | SO-100/101 | MCP server, LLM sees camera images and moves the arm | Video only | No numbers. Author: "Claude is the best and GPT is not so good, Gemini is in between"; warns image-heavy MCP loops get expensive |
| [Google DeepMind robotics plugin for Antigravity](https://github.com/google-deepmind/robotics-antigravity-plugin) ([Seeed guide](https://wiki.seeedstudio.com/so_arm101_google_deepmind_plugin_control/)) | SO-101, YAM, Franka | Agent writes controller code, tests in MuJoCo, runs on real arm | SO-101 picks a blue marker / a banana; "pick-and-place from scratch in about 20 min, no data collection" (claim) | No numbers, GIFs and videos only |
| [google-gemini/robotics-pointing-sample](https://github.com/google-gemini/robotics-pointing-sample) | SO-101 | Gemini returns a pixel; ChArUco homography maps it to the table plane; MuJoCo IK | Point at a named object | Pointing only, no grasp, no accuracy figures (repo archived) |
| [Astra paints the Golden Gate](https://robotics.growbotics.ai/projects/hardware/so-101-open-robot-arm/builds/cdngdev-astra-paints-golden-gate-bridge) | SO-101 | General LLM agent, brush taped in gripper, plans ~1 min of strokes, self-corrects calibration between attempts | Painting | Timelapse only; quality "visibly improved across attempts" |
| [MIT CSAIL note: pen pickup](https://people.csail.mit.edu/frankzydou/blog/so101-pen-pickup/index.html) | SO-101 | LLM agent from one prompt, reused motor/kinematics code | Pick up a pen in a backward-reaching pose | Single successful run, 22 min end to end |
| [Anthropic: Claude plays robotics](https://www.anthropic.com/research/claude-plays-robotics) (2026) | Sim Franka (LIBERO), Go2, G1 | Direct end-effector control, a "cursor" query tool, or supervising a VLA | Kitchen pick-place | Direct control 0-5.5% on LIBERO-40; cursor tool raised one model 6% to 32%; supervising a VLA helped only on novel tasks. Lesson: **LLMs need good tools/primitives; raw pixel-to-motion control is weak** |
| [Microsoft "ChatGPT for robotics" on myCobot 280](https://www.cnx-software.com/2023/04/17/using-chatgpt-to-program-mycobot-280-robotic-arm/) (2023) | myCobot 280 | LLM writes code over grab/release/move_to API | Reproduce the Microsoft logo with 4 coloured blocks | No numbers ("trial and error"); vision not described |
| [TidyBot](https://arxiv.org/abs/2305.05658) (paper, 2023) | Mobile manipulator | LLM summarises user's tidying preferences into rules, CLIP classifies objects | Put away household objects | **Real: 85.0% of objects correctly put away** |
| [Blox-Net](https://arxiv.org/abs/2409.17126) (paper, 2024) | UR5-class arm | VLM designs a block structure from a text prompt, physics sim checks it, robot builds | "Build a giraffe" etc. from blocks | Real: 99.2% block placements, 5/6 designs fully built; but only 63.5% of designs recognisable as the prompt |
| [RoboGPT](https://arxiv.org/abs/2304.11018) (paper, 2023) | Franka | GPT-4 plans the sequence; motions computed from it | Tower of Hanoi (4 disks on robot) and construction assembly | Planning-focused; the robot part is scripted |
| [Seeed: OpenClaw on Jetson Thor](https://wiki.seeedstudio.com/ai_robotics_control_soarm_by_openclaw_on_jetson_thor/) | SO-101 | Local Qwen via Ollama calls a "soarm-control" skill | Move to a target position | No numbers |
| [Le X-O](https://aadarshram.github.io/2025-07-29-Le-X-O) (hackathon) | SO-101 | LLM picks the tic-tac-toe cell, ACT conditioned on "place at grid cell N" places the coin | Tic-tac-toe vs human | 90 demos (10 per cell). "Somewhat working", no rate; attention maps suggest the policy barely used vision |
| [Raju chess robot](https://alexboniske-portfolio.pages.dev/projects/raju) (hackathon) | SO-100 | Stockfish picks moves, custom YOLO reads the board, ACT moves pieces; red/blue circles overlaid on the image tell ACT which piece and where | Chess vs human | "Mostly working by morning"; no rate. Redesigned cupped, rubber-covered fingers because pieces slipped; ACT overfit to early openings |

**What this means for us.** The SO-101 Bench result is the most relevant single data point on the web: on real SO-101 the
"LLM writes code over perception + IK, with a reliable grasp primitive" design beat end-to-end VLAs, and its losses were
placement precision, knocking things over, and time (197 s median). We already have that design with a better time per
object (20-26 s per cube). What separates us from the people doing chess, drawing or tidy-up is **not planning**; it is
(a) primitives for objects other than cubes, (b) placement precision on a grid, and (c) perception of things other than coloured cubes.

---

## 3. Task families: who did what, and how hard it is for this setup

Difficulty scale for this exact setup: **easy** (current skills + free props), **moderate** (one new skill or a cheap prop),
**hard** (new hardware or a new kind of perception), **poor fit** (needs force sensing or dynamics we do not have).

### 3.1 Chess

- **Who**: [Raju](https://alexboniske-portfolio.pages.dev/projects/raju) (SO-100, ACT + YOLO + Stockfish, hackathon winner, no rate);
  [Chojins](https://huggingface.co/Chojins) (SO-100, >1,100 teleop chess episodes across red/blue/white datasets, ACT and π0 checkpoints, no published rate);
  [Cornito/so101_chess*](https://huggingface.co/datasets/Cornito/so101_chess17) (SO-101, 190 episodes, no rate);
  [gbchill/smolvla_chess_pickup](https://huggingface.co/gbchill/smolvla_chess_pickup) (SmolVLA, piece pickup only);
  [CCSF hackathon team](https://worldwidestudios.substack.com/p/ccsf-robotics-hack-recap-1-day-build) started with chess, scoped down to tic-tac-toe, ended with "a field guide to calibration failures".
  Reference systems: [OpenChessRobot](https://www.frontiersin.org/journals/robotics-and-ai/articles/10.3389/frobt.2025.1436674/full) (paper, real Franka, 48 cm board, ArUco markers, occupancy + piece CNNs, custom fingers, **7.3 s per robot move**, grasp tests 100% "accurate or remedied" but 0% for a pawn shifted to the far edge of its square);
  [SenseRobot](https://www.senserobotchess.com/pages/technology) (commercial, dedicated mechanism and three-finger gripper; "millimetre positioning, >99.9% recognition" is a vendor claim).
- **Method used**: everyone splits it: chess engine for moves, a vision model for board state, and either a trained policy (hobby) or scripted IK (research/commercial) for motion.
- **What is missing here**:
  - *Reach*: if the base sits about 3-5 cm from the near edge of the board, the far corners of an 8x8 board with 3 cm squares are about 29.5-31 cm away; with 3.3 cm squares about 33-34 cm. A full board is at or past the 30 cm limit. A 5x5 or 6x6 board fits comfortably. (Measure against our real workspace; these are geometry estimates.)
  - *Gripper*: rounded Staunton pieces slip in a flat parallel gripper (Raju had to redesign; OpenChessRobot uses custom fingers that grip under the head).
  - *Perception*: top-down, piece types look alike. Workaround used by research systems: start from the known initial position, detect only which squares changed occupancy, and let move legality decide what moved. Then the camera only needs occupancy and colour, which we already have.
  - *Precision*: squares of 3-4 cm leave about ±5 mm of slack with a 3.3 cm cube; our cube-on-table placement error has to be measured against that.
- **Difficulty**: real chess **hard**; mini-chess with stickered cubes **moderate** (see ranking B1).
- Note: [Fairy-Stockfish](https://github.com/fairy-stockfish/Fairy-Stockfish) plays many small variants (including 5x5 Gardner and 6x6 Los Alamos minichess), so the engine side is solved.

### 3.2 Other board games (tic-tac-toe, Connect-4, Go / Gomoku, Chinese chess)

- **Tic-tac-toe**: [Le X-O](https://aadarshram.github.io/2025-07-29-Le-X-O) (LLM + ACT, "somewhat working"); [cagataydev/smolvla-tictactoe](https://huggingface.co/cagataydev/smolvla-tictactoe) (SmolVLA, 195 episodes, evaluation "in progress", no rate); [Seeed embodied-AI hackathon team](https://hackster.io/team-bubble-bot/tic-your-tic-tac-toe-playing-robot-with-embodied-ai-02f91e) (two SO-100, 50 demos, ACT tried to learn the rules too); [HIRO-OSU](https://hiro-osu.github.io/projects/so101-arm.html) (SO-101 + GR00T + local VLM, in progress); [AWS RoboTic-Tac-Toe](https://aws.amazon.com/blogs/machine-learning/bringing-tic-tac-toe-to-life-with-aws-ai-services) (LLM game logic, not LeRobot). None reports a win/placement rate.
  **For us: easy.** A paper grid plus the existing look / place skills. The only new pieces are cell-centred placement and detecting the human's move.
- **Connect-4**: [Elephant Robotics, myCobot 280](https://www.hackster.io/Elephant-Robotics-Official/ai-robotic-arm-plays-connect4-with-dqn-neural-network-9a82b5) (DQN for moves, scripted trajectories, tutorial, no rate). **For us: moderate-hard**: dropping a thin disc into a slot needs millimetre-level alignment, and the wrist camera must see the slot.
- **Go / Gomoku**: [iGoBot](https://make.co/contestants/igobot-a-go-game-playing-robot) found mechanical grippers fail on smooth stones and switched to pneumatics; a [Gomoku robot](https://devpost.com/software/gomokubot) and a [Hexbot Gomoku build](https://www.instructables.com/Build-a-Smart-Gomoku-Playing-Robot) use a suction cup and mini pump. **For us: hard** (needs a suction end effector); also 19x19 is far beyond our reach and precision, 9x9 or Gomoku on a small grid could fit.
- **Chinese chess (xiangqi)**: only DIY single-purpose builds ([example](https://community.robotshop.com/robots/show/diy-robot-arm-to-play-chinese-chess-game-with-computer-vision)) and SenseRobot (commercial). Flat disc pieces with printed characters: grasp is easier than Staunton chess for a parallel gripper only if pieces are thick enough; reading characters top-down is a real OCR task. Board 9x10 is larger than 8x8, so reach is a problem. **Hard.**
- **Interaction games** seen at the hackathon: rock-paper-scissors (125 demos), shell game, Squid-Game light game, air hockey, piano. Also [myCobot rock-paper-scissors](https://www.digikey.com/en/maker/projects/human-vs-robot-rock-paper-scissors-with-mycobot-280-m5stack/0a0a45eeea7144e38cb7cca9ca6c2437). No numbers anywhere.

### 3.3 Tower of Hanoi and rule-bound puzzles

- **Who**: [kaiserbuffle/hanoi*](https://huggingface.co/datasets/kaiserbuffle/hanoiv6) (SO-101, 6 dataset versions, 22 episodes in v6, no write-up, no rate); [RoboGPT](https://arxiv.org/abs/2304.11018) (Franka, GPT-4 plans, scripted motion); a [Tufts benchmark](https://arxiv.org/abs/2602.19260) (sim only).
- **Method**: planning is trivial for an LLM (2^n − 1 moves); the robot part is repeated precise stacking.
- **For us: easy-moderate** if played with cubes whose *colour* encodes size (3 cubes = 7 moves, 4 cubes = 15) on three marked spots. Exercises exactly our weak skill (cube-on-cube) under a hard rule: any wrong placement breaks the puzzle, so it is a strict test of P1-P3. A real wooden ring Hanoi toy (~US$10) turns it into a peg-insertion task.

### 3.4 Sorting (colour, shape, category)

- **Who**: SmolVLA paper ([arXiv 2506.01844](https://arxiv.org/abs/2506.01844), *real SO-100*, 50 demos per task): **sorting SmolVLA 70%, π0 45%, ACT 25%**; pick-place 75 / 100 / 70; stacking 90 / 40 / 50. SO-101 Lego pick-place: SmolVLA 90% in-distribution, 50% out-of-distribution; ACT 70% / 40%.
  [CCSF hackathon](https://worldwidestudios.substack.com/p/ccsf-robotics-hack-recap-1-day-build) colour sorter (classic CV + YAML colours, worked; policy attempt failed for lack of data).
  Shape sorting into holes: hackathon `292-AlorsCent`, `315-vectioneer`. [Project-IRA](https://huggingface.co/Project-IRA) Lego colour sort (π0.5 "works really well", qualitative).
- **For us: already done** for colour. New value only if the categories need **new perception** (shape, size, material, "things that are fruit") or **insertion** (shape-sorter box).

### 3.5 Stacking, building from a picture, Lego, pixel art

- **Who**: stacking is everywhere (54 datasets; SmolVLA 90% real on its stacking task; [Eindhoven hackathon](https://kamathrobotics.com/lerobot-worldwide-hackathon) team failed to train SmolVLA stacking and wished they had used ACT); CCSF "robot with feelings" that is happier the higher it stacks (not wired up).
  Build-from-picture: [Blox-Net](https://arxiv.org/abs/2409.17126) (see table above); Microsoft's myCobot **logo from 4 blocks**; hackathon **Lego pixel art** (`160-LegoBot`, bimanual SO-100, "Place the cube on the grid", rank 22, no rate).
- **For us**: tall towers are our open problem (P1-P3). **2D layouts from a picture are easy-moderate** and avoid the stacking problem; small 3D builds (bridges, steps, pyramids of 3-6 cubes) are moderate and reuse the stacking fix. More cubes (~US$10 for a bag of 30-50 wooden cubes) allow pixel art.

### 3.6 Drawing, writing, painting

- **Who**: [Astra painting](https://robotics.growbotics.ai/projects/hardware/so-101-open-robot-arm/builds/cdngdev-astra-paints-golden-gate-bridge) (LLM agent, taped brush, timelapse only); [Devpost: Claude turns a request into pen strokes using Quick, Draw! doodles, timing compensates joint slack](https://devpost.com/software/robtop) (hackathon, no numbers); [MARC marker-actuated controller](https://devpost.com/software/marc-marker-actuated-robotic-controller) (SO-ARM101, custom planar IK, joint streaming; no numbers); hackathon "Draw a square" (50 demos), "draw smiley". Elephant [myCobot Pro 600 drawing](https://www.hackster.io/Elephant-Robotics-Official/robot-can-be-painter-mycobot-pro-600-drawing-9f56fa) (larger arm, scripted).
- **What is missing**: a way to hold a marker rigidly and perpendicular, and **compliance in Z** because we cannot sense force: a spring- or rubber-band-loaded pen holder, or a soft brush, makes a few mm of height error harmless. Table-plane height must be calibrated (we already localise cubes on the table plane).
- **For us: moderate**, cheap prop. Exercises tool use, smooth Cartesian trajectories, and closed-loop visual checking (compare the drawing to the target with the top camera).

### 3.7 Pouring and scooping

- **Who**: [AI Bartender](https://www.elchinaslanli.com/projects/how-we-won-the-lerobot-hackathon-2025-meet-the-ai-bartender) (Bilbao hackathon winner: SO-101, ACT, 50 + 30 pours, **coloured sand instead of liquid**, Gemini for conversation; "worked like a miracle", no rate); bimanual water pouring real + sim (`46-3580`); coffee scooping (`370-drawn-to-caffeine`); datasets [so101_pour_coffee](https://huggingface.co/datasets/fhliang/so101_pour_coffee), [plant_pour_data](https://huggingface.co/datasets/sucrammal/plant_pour_data). No success rates.
- **For us: moderate.** Needs a cup with a shape the gripper can hold (plastic cup or a 3D-printed handle), dry material (rice, beads, sand), and a kitchen scale to *measure* success objectively (grams poured vs spilled). Payload is fine (SO-101 about 500 g spec at best pose; a half-full plastic cup is ~100 g). Exercises new-object grasp, wrist-roll control, and a measurable continuous outcome.

### 3.8 Cloth folding (deformables)

- **Who**: Pranav Saroha [bimanual shirt folder](https://robotics.growbotics.ai/projects/hardware/so-101-open-robot-arm/builds/pranav-saroha-hackathon-winning-shirt-folder) (2nd worldwide, SO-100 x2, 4 cameras, **~70% at the hackathon, later 85%**, self-reported);
  LeHome Challenge, ICRA 2026 (bimanual SO-101, 4 garment types): [Larchenko](https://huggingface.co/papers/2606.27163) **79.6% sim**, 1st of 62 online, 2nd in the real final (jury partial credit); another team scored 40% officially;
  Hugging Face / OpenArm [t-shirt folding](https://lerobot-robot-folding.hf.space/) (not SO-101; 90% on 20 rollouts **after ~1,900 engineering hours and 5,000 H100 hours**; data quality was the biggest lever);
  single-arm SO-101 towel folding with ACT, ~267 demos, **40-60%** (personal write-up at tabithako.github.io/projects/policy-training, anecdotal; seen only as a search snippet, the page returned 404 when fetched).
- **What is missing**: a second arm (most successful folding is bimanual), thin fingertips to pinch cloth off a flat table, and perception of cloth corners. Single-arm napkin folding (one fold, corner to corner) is the realistic ceiling.
- **For us: hard.** Good long-term "deformables" target, poor next step.

### 3.9 Wiping and sweeping

- **Who**: [Spice Terminator](https://darthgera123.github.io/blogs/hackathon/robot) (London, "Most Novel Solution": SO-101, 75 demos, GR00T N1.5 and SmolVLA; pick a wet sponge, wipe sauce off a plate, put sponge back; worked after adjustments, demo-day failures: wrong object, stuck on plate; no rate); hackathon sponge wipe (rank 28); [lirislab/sweep_tissue_cube](https://huggingface.co/datasets/lirislab/sweep_tissue_cube).
- **For us: moderate.** Sponge (~US$2) and a washable marker scribble or rice crumbs. Success can be scored from the top camera (fraction of the area still dirty). Exercises tool use and coverage planning; the sponge's softness substitutes for force control.

### 3.10 Tidy-up and picking from clutter

- **Who**: [TidyBot](https://arxiv.org/abs/2305.05658) (85% real, mobile manipulator); [Project-IRA desk cleanup](https://huggingface.co/Project-IRA) (SO-101, π0.5 "works really well", SmolVLA desk-only "does not work", qualitative); [ozyphus blog](https://ozyphus.github.io/yerobot.html) (SO-101 "clean up the desk": π0.5 produced incoherent motion, ACT on 8 demos nearly grasped once; also notes STS3215 tracking speed limit ~3° per tick at 10 Hz); hackathon "clean up table after meal", "collect anything not legos", "odd one out"; [SO-101 Bench](https://arxiv.org/abs/2610.36420) bin task (agent's failures there: knocking over the light bin).
- **What is missing**: perception of **arbitrary objects** (open-vocabulary detection/segmentation: Gemini Robotics-ER pointing, SAM-family, Grounding-DINO-family) and a grasp primitive that picks a grasp per object shape (we only have "cube from above").
- **For us: moderate (software only).** Household objects are free props. The most general-purpose upgrade on this list.

### 3.11 Handing objects to a person, and other human interaction

- **Who**: hackathon "shake hand" (`12-PataRos`), "give and take" (rank 20), [TommyZihao/lerobot_zihao_dataset_shake_hands](https://huggingface.co/datasets/TommyZihao/lerobot_zihao_dataset_shake_hands) (used for LingBot-VLA post-training per our earlier survey); [MoAIBo](https://huggingface.co/MoAIBo) robot-to-robot handover with 1k teleop + human-in-the-loop data; [adoodevv/say-and-grasp-handovers](https://huggingface.co/datasets/adoodevv/say-and-grasp-handovers); CCSF "follow-cam" where **Claude + live vision tracked a person, no training** (judges' pick). Research handover systems use UR5/Franka ([ContactHandover](https://arxiv.org/abs/2404.01402)). No SO-101 handover success rates found.
- **What is missing**: hand detection (e.g., MediaPipe on the top camera), a slow and safe approach policy, and **a release trigger**: commercial handover robots release when the person pulls; we would need gripper load from the servo (the STS3215 reports present load/current) or a visual "hand closed on object" check.
- **For us: moderate.** No prop needed. Grows a genuinely new ability [H] and introduces safety rules.

### 3.12 Drawers, buttons, insertion, cables

- **Who**: [ArmnetBench v0.1](https://huggingface.co/datasets/armnet/armnetbench_v01_lerobot_so101) (single-arm SO-101; 8 tasks: block stack, cable clip/unclip, eye drops to basket/shelf, ring onto peg, tool insert/remove; 7 policies incl. ACT, Diffusion, SmolVLA, π0, π0.5, GR00T N1.7, MolmoAct 2; 2,499 rollouts of which 915 labelled success; **per-task rates not on the card**); busybox buttons ([AutoRLBench](https://huggingface.co/AutoRLBench)); drawer datasets (lirislab teabox, CoRL2026-CSI, `112-EDIE-candy_from_drawer`); Electrify battery insertion (rank 4); [VLA failure analysis on SO-101](https://arxiv.org/abs/2606.08881) (π0.5, SmolVLA, Wall-X, ACT; "execution instability is the dominant failure source").
- **For us**: a small plastic drawer organiser (~US$10-15) is **moderate** (pull a handle sideways, put a cube in, push shut: articulated object, multi-step). Pegs, plugs and cables are **hard** (millimetre tolerance, contact sensing helps a lot).

### 3.13 Jenga and other force-dominated tasks

- **Who**: [MIT 2019](https://news.mit.edu/2019/robot-jenga-0130) (ABB industrial arm, force-sensing wrist); [Politecnico di Torino 2023](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9866192/) (low-cost e.DO arm + depth camera + a cheap 1-D force sensor that checks whether a block is loose; **up to 14 consecutive extractions**).
- **For us: poor fit.** Without force sensing, Jenga is mostly luck. Not recommended until a contact-sensing capability exists, and even then a towel or napkin is a better use of the effort.

### 3.14 Dynamic tasks (conveyor, catching, balancing)

- **Who**: [ping-pong ball balancing](https://robotics.growbotics.ai/projects/hardware/so-101-open-robot-arm/builds) (RL in MuJoCo, 97.5% sim, works on the real arm, no real rate); waste sorting on a moving conveyor (London 2nd place, GR00T N1.5, 124 episodes, no rate); air hockey; "catching moth" (rank 9).
- **For us: poor fit.** Our loop (look, think, move) is 20+ s per action, and STS3215 tracking speed is limited. Skip.

---

## 4. Ranked candidate next tasks for this setup

Ranked by "general ability gained per unit of effort", given what we already do well (cube perception, cube pick/place, LLM planning).
"Done when" is a suggested acceptance test in the spirit of `NEXT.md`.

### Tier A: reachable with current props and skills

| Rank | Task | Skills | Why / what is new | Done when |
|---|---|---|---|---|
| **1** | **Three Men's Morris (or tic-tac-toe) against a person** on a 3x3 grid drawn on paper, 4-5 cm cells. Robot has 3 cubes, human has 3 cubes; after placing all 3, players move a piece (Three Men's Morris), so 6 cubes suffice. Plain tic-tac-toe needs up to 9 pieces: the human can use coins | [P] [H] [M] | Cell-centred placement (target ±5 mm), reading the human's move from a before/after `look`, turn-taking (wait until the hand has left the frame), and rules owned by the LLM or a tiny solver. It is the stepping stone to mini-chess; others (Le X-O, SmolVLA tictactoe, CCSF) got only "somewhat working" with trained policies | 10 full games against a person with no misplaced piece, no misread board, and the robot never loses at tic-tac-toe |
| **2** | **Copy a layout**: (a) reproduce an arrangement shown in a photo or a hand sketch; (b) the human builds a pattern on the left half of the table, the robot mirrors it on the right half | [P] [M] [H] [N] (reading a goal image) | Goal comes from an image rather than words; requires matching relative geometry (spacing, alignment, angle), not just "near". Same family as Microsoft's logo demo and Blox-Net, but 2D, which sidesteps our stacking problem | 10 random layouts of 4-6 cubes reproduced with every cube within 1 cm of the target relative position |
| **3** | **Tower of Hanoi with cubes**: colour encodes size, three marked spots, 3 cubes (7 moves) then 4 cubes (15 moves) | [M] [P] | Long horizon (15 steps) where one bad stack breaks the run; forces the stacking fix (P1-P3) and honest success checking after every step | 4-cube Hanoi solved 5 times in a row without human help |
| 4 | **Rule-based arrangements from one sentence**: "rainbow order in a line", "a traffic light", "warm colours in the bowl, cool ones in a square" | [M] | Little new skill; a cheap regression test that the planner handles abstract goals. Do it as part of 1-3, not as a project | Passes a fixed list of 20 sentences |

### Tier B: needs a cheap prop

| Rank | Task | Skills | Prop (approx. cost) | What is new | Done when |
|---|---|---|---|---|---|
| **5** | **Mini-chess with stickered cubes** (5x5 Gardner, then 6x6 Los Alamos) on a printed paper board with 4 cm squares, engine = Fairy-Stockfish. This is the answer to "could I learn chess?" | [P] [M] [H] | 20-30 small wooden cubes (~US$10 per bag) + stickers or a marker; printed board (free) | Piece identity tracked by game state (known start, occupancy + colour from camera, legality check), captures (remove to a side area), 20-40 robot moves per game. All motion reuses the cube skill | 3 complete games against a person, zero illegal or misplaced moves, game time under 30 min |
| **6** | **Drawing / writing with a marker**: LLM turns a request into strokes (as in the Quick, Draw! hackathon project), top camera checks the result and corrects | [T] [P] | Markers + paper (~US$5); a spring or rubber-band compliant pen holder (DIY) | First tool held in the gripper; smooth Cartesian paths; Z compliance replaces force sensing; visual self-check | Draws 5 named shapes and writes a 3-letter word recognisably (judged by the owner) on 4 of 5 tries |
| 7 | **Pixel art / build from a picture** on a grid (5x5 to 8x8) with many small cubes, from an image the owner picks | [P] [M] | Same cube bag as rank 5 | 25-60 placements in one run; grid precision; error detection and repair mid-run | A 5x5 two-colour picture built with no cell wrong, three times |
| 8 | **Pour dry material** (rice or beads) from one cup into another or into the bowl, to a target weight | [N] [T] [P] | Two plastic cups (~US$3), rice, kitchen scale (~US$10) | Non-cube grasp (cup side), wrist roll, a continuous objective measured in grams; the AI Bartender pour was "like a miracle" with ACT but has no numbers | 10 pours within ±10 g of target with under 2 g spilled |
| 9 | **Wipe or sweep**: sponge away a washable-marker scribble on a whiteboard sheet, or sweep rice into a pile | [T] [D-lite] | Sponge, small whiteboard sheet or brush (~US$5) | Coverage planning; success measured from the top camera as % area cleaned | 95% of the marked area clean in 5 of 5 trials |
| 10 | **Drawer task**: open a small drawer, put a named cube in, close it; later "get the red cube out of the drawer" | [N] [M] | Small plastic drawer organiser (~US$10-15) | First articulated object; partial occlusion (object inside drawer, wrist camera needed) | 10 of 10 open-put-close cycles |
| 11 | **Ring-stacking Hanoi toy or a shape-sorter box** | [P] [N] | Wooden Hanoi or shape-sorter toy (~US$10) | Peg/hole insertion with a few mm clearance; wrist-roll alignment of shapes | 3-ring Hanoi solved 5 times; 5 shapes sorted 5 times |

### Tier C: needs a new capability

| Rank | Task | Skills | Capability needed | Notes |
|---|---|---|---|---|
| **12** | **Open-vocabulary tidy-up**: "put the things that are not cubes into the bowl", with pens, erasers, bottle caps, a toy, fruit | [N] [M] | Software only: open-vocabulary detection / segmentation (e.g., Gemini Robotics-ER pointing, SAM-family), plus per-object grasp selection (top grasp, side grasp, pinch for thin things) | Most general upgrade on the list; props are free household items. Rank it right after 1-3 if you prefer capability over games. SO-101 Bench shows this design works on SO-101 but loses points to placement and knocking things over |
| **13** | **Contact sensing from servo load/current** ("poor man's force"): detect touching the table, a cube underneath, or a person pulling an object | [F] | Software only: read STS3215 present load / current, calibrate thresholds per pose | Enabling capability rather than a task: helps stacking (P1-P3), drawing, wiping and handover. Worth a short study before ranks 3, 6 and 14 |
| **14** | **Hand a cube to a person / take one from their hand** | [H] [F] | Hand detection on the top camera (e.g., MediaPipe), slow approach, release-on-pull (needs rank 13 or a visual check), safety limits | No SO-101 numbers found anywhere; a real gap in the community |
| 15 | **Real chess with real pieces** on a small board | [P] [N] [H] | Custom cupped / TPU fingers (Raju's fix), reach check for the board, per-piece grasp height, Staunton vs flat pieces | Do only after rank 5 works; the game logic and state tracking carry over unchanged |
| 16 | **Fold a napkin once** (corner to corner, single arm) | [D] | Cloth corner perception; thin fingertips to pinch cloth off the table | Single-arm SO-101 towel folding reported 40-60% (anecdotal); successful shirt folding is bimanual |
| 17 | **Gomoku on a small grid** | [P] [H] | Suction cup + mini pump end effector (~US$15-30) | Stones are hard to grip with fingers (iGoBot, Gomoku robots switched to suction) |

**Not recommended now**: Jenga (needs real force sensing; the low-cost published system used a dedicated force sensor and still stopped at 14 extractions);
Connect-4 (mm-precise slot drops with thin discs; little general skill beyond precision);
dynamic tasks (catching, conveyor, air hockey), because our loop and servo speed are too slow.

### Suggested order

1. **Rank 1 (Three Men's Morris)** next: it uses only what is on the table, and it forces two general things we lack (grid-precise placement, reading a person's action).
2. Then **rank 5 (mini-chess with cubes)**: the owner's chess wish, built on rank 1's board reading and placement, plus game-state tracking.
3. In parallel or after: **rank 12 (open-vocabulary tidy-up)** to break out of "only coloured cubes", and **rank 13 (contact sensing)** because it also attacks the open stacking problem.

### Props to decide on (for the owner)

| Prop | Approx. cost | Unlocks ranks |
|---|---|---|
| Bag of 30-50 small wooden cubes + stickers | ~US$10-15 | 5, 7 |
| Markers, paper, rubber bands for a compliant holder | ~US$5 | 6 |
| Two plastic cups, rice, kitchen scale | ~US$13 | 8 |
| Sponge, small whiteboard sheet, small brush | ~US$5 | 9 |
| Small plastic drawer organiser | ~US$10-15 | 10 |
| Wooden ring Hanoi or shape-sorter toy | ~US$10 | 11 |
| Travel / magnetic chess set (small board) + TPU or rubber finger covers | ~US$15-25 | 15 |
| Suction cup + mini vacuum pump kit | ~US$15-30 | 17 |

---

## 5. Caveats

- Almost every hobby result above is a video, a dataset or a hackathon write-up **without a success rate**. The only controlled
  SO-101 numbers I found are the SmolVLA paper (real SO-100/101, 50 demos per task), SO-101 Bench (real SO-101, 45 layouts),
  the LeHome challenge (bimanual SO-101 folding), and ArmnetBench (rollout labels only, no per-task table).
- Several sources (Astra painting, the pen pickup, SO-101 Bench's "GPT-6.1 Sol") name models I cannot independently verify; I report what the pages say.
- Devpost and Hackster pages blocked automated fetching (HTTP 403); claims from them come from search-result snippets and are marked as such where used.
- The dataset keyword counts are from names only, from the top 1000 per tag by downloads; they show what people *try*, not what *works*.
- Reach figures for chess boards are geometry estimates from the stated 30 cm reach; measure the real workspace before buying a board.

## 6. Sources (main)

- LeRobot hackathon: [winners Space](https://huggingface.co/spaces/LeRobot-worldwide-hackathon/all-winners), [dataset org](https://huggingface.co/LeRobot-worldwide-hackathon), [community builds](https://robotics.growbotics.ai/projects/hardware/so-101-open-robot-arm/builds), [CCSF recap](https://worldwidestudios.substack.com/p/ccsf-robotics-hack-recap-1-day-build), [Eindhoven recap](https://kamathrobotics.com/lerobot-worldwide-hackathon), [AI Bartender](https://www.elchinaslanli.com/projects/how-we-won-the-lerobot-hackathon-2025-meet-the-ai-bartender), [Spice Terminator](https://darthgera123.github.io/blogs/hackathon/robot), [Waste segregation](https://om-kulkarni.github.io/projects/waste-segregation-hackathon), [Le X-O](https://aadarshram.github.io/2025-07-29-Le-X-O), [Raju chess](https://alexboniske-portfolio.pages.dev/projects/raju)
- Papers: [SmolVLA 2506.01844](https://arxiv.org/abs/2506.01844), [SO-101 Bench 2610.36420](https://arxiv.org/abs/2610.36420), [VLA failures on SO-101 2606.08881](https://arxiv.org/abs/2606.08881), [LeHome 2nd/1st place report 2606.27163](https://huggingface.co/papers/2606.27163), [TidyBot 2305.05658](https://arxiv.org/abs/2305.05658), [Blox-Net 2409.17126](https://arxiv.org/abs/2409.17126), [RoboGPT 2304.11018](https://arxiv.org/abs/2304.11018), [OpenChessRobot (Frontiers 2025)](https://www.frontiersin.org/journals/robotics-and-ai/articles/10.3389/frobt.2025.1436674/full), [Low-cost Jenga (Sensors 2023)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9866192/), [Anthropic: Claude plays robotics](https://www.anthropic.com/research/claude-plays-robotics)
- LLM control stacks: [robot_MCP](https://github.com/IliaLarchenko/robot_MCP), [DeepMind Antigravity plugin](https://github.com/google-deepmind/robotics-antigravity-plugin), [Gemini pointing sample](https://github.com/google-gemini/robotics-pointing-sample), [Seeed OpenClaw guide](https://wiki.seeedstudio.com/ai_robotics_control_soarm_by_openclaw_on_jetson_thor/), [ChatGPT + myCobot](https://www.cnx-software.com/2023/04/17/using-chatgpt-to-program-mycobot-280-robotic-arm/)
- Benchmarks / data: [ArmnetBench v0.1](https://huggingface.co/datasets/armnet/armnetbench_v01_lerobot_so101), [Project-IRA](https://huggingface.co/Project-IRA), [OpenArm folding blog](https://lerobot-robot-folding.hf.space/), [ozyphus SO-101 desk cleanup](https://ozyphus.github.io/yerobot.html)
- Board games: [Chojins](https://huggingface.co/Chojins), [Elephant Connect-4](https://www.hackster.io/Elephant-Robotics-Official/ai-robotic-arm-plays-connect4-with-dqn-neural-network-9a82b5), [iGoBot](https://make.co/contestants/igobot-a-go-game-playing-robot), [SenseRobot](https://www.senserobotchess.com/pages/technology), [Fairy-Stockfish](https://github.com/fairy-stockfish/Fairy-Stockfish)
