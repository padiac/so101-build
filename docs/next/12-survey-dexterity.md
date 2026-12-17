# 12. Survey: dexterity beyond picking. Pushing, nudging, toppling, move order, and LLM-made primitives (2026-12-16)

Question: when a cube cannot be gripped because its neighbours block the fingers, the program has one fallback, a
random stir. The owner asks for more dexterity: nudge with one finger, push with the gripper as a spatula, slide,
rotate or topple cubes, choose an order that frees space (like Sokoban), try another way when one fails, and use
one object as a tool on another. What is established, what is recent, and what fits this arm?

Short answer:

1. **Every move the owner listed has a named technique with 20-40 years of mechanics behind it.** Examples:
   push-grasping, singulation, stable pushing, squeeze-to-orient, toppling, pivoting, and extrinsic dexterity.
   With a 3.3 cm cube on a table the mechanics boil down to a handful of rules (section 1a). Most need no learning.
2. **Pushing helps grasping, but not by much when the program already picks the freest cube first.** In
   Mechanical Search (300 real trials) a "largest-first" heuristic plus pushing was within a few points of every
   other policy. In VPG, pushing roughly doubled completion only in the deliberately hard, tightly packed scenes.
   So the payoff here is the stuck cases, not the average case.
3. **Choosing the move order is cheap at six cubes.** Optimal rearrangement is NP-hard and Sokoban is
   PSPACE-complete, but with free table space as a buffer almost every case here is "monotone" (each cube moves
   at most once). A greedy rule with a 1-2 step lookahead covers it. Deeper search is worth it only when the goal
   fixes positions (a stack order, a spot already taken), or after greedy has failed twice on the same cube.
4. **LLMs can invent tool use and new primitive combinations, but only when given a numeric "calculator".**
   RoboTool: 0.87 success in sim, falling to 0.25 without its calculator module and to 0.07 as code-only. Recent
   agents (ASPIRE, RESET) add skills by writing code, checking it against a fixed success test, and keeping only
   what passed. That is the pattern to copy.
5. **I found no published SO-100/101 numbers for pushing, nudging or toppling.** The closest real low-cost
   result is a $200 4-DoF arm: "corrective sweeps" made 98/98 badly angled pens graspable within four sweeps.

Marks: **[real]** = measured on a physical robot, numbers read from the paper or project page. **[sim]** =
simulation only. **[abstract]** = number taken from the abstract; result section not read. **[claim]** = abstract
states it without numbers. **[unverified]** = from a search snippet, page not read.

---

## 1. Non-prehensile manipulation for a two-finger gripper

### 1a. Mechanics: what a push does to a cube

| Work | What it gives | Evidence |
|---|---|---|
| [Mason 1986, "Mechanics and planning of manipulator pushing operations"](https://doi.org/10.1177/027836498600500303), IJRR 5(3) | Which way a pushed object turns: the "voting theorem". A push whose line passes to one side of the centre of friction turns the object that way | theory |
| [Goyal, Ruina, Papadopoulos 1991, "Planar sliding with dry friction, Part 1: limit surface"](https://doi.org/10.1016/0043-1648(91)90104-3), Wear 143 | The limit surface: the set of forces and torques at which a sliding object starts to move. Usually approximated as an ellipsoid | theory |
| [Lynch & Mason 1996, "Stable pushing"](https://www.ri.cmu.edu/?p=14270), IJRR 15(6) ([DOI](https://doi.org/10.1177/027836499601500602)) | With a **line contact** (a flat pusher on a flat face) there is a cone of push directions in which the object stays stuck to the pusher and does not rotate. A planner for stable pushing paths among obstacles | theory + real demos |
| [Yu et al. 2016, "More than a million ways to be pushed"](https://arxiv.org/abs/1604.04038) ([dataset](https://web.mit.edu/mcube/push-dataset/)) | Real data on pushing across materials, shapes, speeds. Tests the quasi-static and ellipsoid assumptions; friction varies with surface and is not uniform | [real], dataset |
| [Akella & Mason 1998, "Posing polygonal objects in the plane by pushing"](https://www.ri.cmu.edu/publications/posing-polygonal-objects-in-the-plane-by-pushing), IJRR 17(1) | Straight pushes normal to a flat fence can bring any polygon from any start pose to any goal pose (start pose known) | theory + real |
| [Goldberg 1993, "Orienting polygonal parts without sensors"](https://goldberg.berkeley.edu/Orienting-Polygonal-Parts-without-Sensors-Algorithmica-1993.pdf), Algorithmica 10 | Closing a parallel jaw on a part ("squeeze") turns it to a stable orientation. A short squeeze sequence orients any polygon with no sensing | theory + real |

What follows for a 3.3 cm cube on this table (my derivations from the above, not measured yet):

- **Point push through the centre** (one fingertip aimed at the centre of a face): the cube translates. Aim off
  centre and it also turns, towards the side the push line misses. The turn speeds up as the offset grows.
- **Line push** (a flat pusher held flat against a face): the cube's face aligns with the pusher and then the
  pair moves together. This is how to "square" a cube without grasping it.
- **Squeeze**: closing the jaws on a cube that is turned 10-30 degrees rotates it until a face is flat on each jaw.
  `stack.py: centre()` already does this to measure position ("the fixed finger is where the arm says it is").
- **Topple versus slide.** A horizontal push at height h on a cube of side a tips it before it slides only if
  h > a / (2 mu), where mu is the cube-table friction coefficient. With a = 3.3 cm and a typical mu of 0.3-0.5,
  that height is 3.3-5.5 cm, at or above the cube's top. **So pushing alone slides a cube on this table; it will
  not topple it.** Toppling needs either a stop at the bottom front edge, or a high-friction patch (mu of about
  0.8-1.0 puts the threshold at 1.7-2.1 cm, well below the top).
- **Speed**: all of this assumes quasi-static motion (slow enough that inertia does not matter). Pushes at a
  centimetre or two per second are in that regime. Fast pushes make cubes coast and are not predictable.

### 1b. Pushing to make a grasp possible (push-grasp, singulation)

| Work | Idea | Evidence |
|---|---|---|
| [Dogar & Srinivasa 2010, "Push-grasping with dexterous hands"](https://ri.cmu.edu/publications/push-grasping-with-dexterous-hands-mechanics-and-a-method) ([pdf](https://personalrobotics.cs.washington.edu/publications//dogar2010pushgrasp.pdf)), IROS | **Push-grasp**: open the hand, push forward so the object funnels between the fingers, then close. Copes with pose error and clutter because the push takes up the error | sim + real (HERB) |
| [Dogar & Srinivasa 2011, "A framework for push-grasping in clutter"](https://www.ri.cmu.edu/publications/a-framework-for-push-grasping-in-clutter), RSS | Library of push actions built on the same mechanics; plans which objects to push out of the way first | sim + real |
| [Zeng et al. 2018, VPG, "Learning synergies between pushing and grasping"](https://arxiv.org/abs/1803.09956) ([html](https://ar5iv.labs.arxiv.org/html/1803.09956)), IROS | Learns where to push and where to grasp from one top-down height map. Push = 10 cm straight line with the closed two-finger gripper, 16 directions | Sim, challenging scenes: completion 82.7% vs 40.6% grasp-only. **[real]** UR5 + RG2, 7 hard test cases: completion 71.4% vs 42.9%, grasp success 83.3% vs 43.5%. About 5.5 h of real training |
| [Danielczuk et al. 2018, "Linear push policies to increase grasp access"](https://mjd3.github.io/publications/2018-linear-push) ([pdf](https://goldberg.berkeley.edu/pubs/CASE2018-mike-linear-push-policies-final.pdf)), CASE | Two analytic push rules: push towards free space, and push to break up a cluster. Score each push by best grasp quality before vs after | [abstract] about 2x the gain of a quasi-random push. On a real YuMi the best rule raised grasp quality by 24% |
| [Dong et al. 2019, planar singulation by linear pushing](https://goldberg.berkeley.edu/pubs/2019-CASE-zisu-singulating.pdf), CASE | Extends the above to separating objects on a plane | [unverified] |
| [Eitel, Hauff, Burgard 2017, "Learning to singulate objects using a push proposal network"](https://arxiv.org/abs/1707.08101), ISRR | Learned push proposals to separate unknown objects | real (PR2) |
| [Danielczuk et al. 2019, "Mechanical Search"](https://ar5iv.arxiv.org/html/1903.01588), ICRA | Retrieve a hidden target from a heap with grasp and push actions. 5 policies, 15,000 sim and 300 real trials | **[real]** success: Random 92%, Largest-First 94%, Largest-First + push 96%, Preempted-Random + push 98%. Mean actions: Largest-First 4.85 (fewest), human 3.06. Real success not significantly different between policies |
| [Zhong & Lee 2026, "Grasp-oriented non-prehensile manipulation via a graspability field"](https://arxiv.org/abs/2606.30474), ECCV | Pushes until a learned "how graspable is this pose" score passes a threshold, then grasps. That score is also the stop condition | sim + real [claim] |
| [GAPG 2026](https://arxiv.org/pdf/2603.21195) | Geometry-aware push-grasp for a named target in clutter | [unverified] real: 95% task success on 15 objects vs 65% baseline, 5 trials per scene |

Lessons for this arm:

- The **graspability score is the push objective**. Do not push towards "the cube looks separate". Push so that
  the existing `grasp_options` clearance goes above a threshold, then stop (Danielczuk 2018, Zhong 2026).
- A **simple order heuristic already captures most of the gain**. This program's "freest cube first" plays the
  role of Mechanical Search's Largest-First. Pushes matter for the remaining stuck cases.
- **Push-grasping maps directly onto this gripper.** The open gap is 5.1 cm and the cube is 3.3 cm, so a forward
  sweep with the jaws open funnels the cube between the fingers.

### 1c. Toppling, pivoting, and extrinsic dexterity (using the table, a wall, gravity)

| Work | Idea | Evidence |
|---|---|---|
| Lynch 1999, "Toppling manipulation", ICRA ([pdf, unverified link](https://people.wallawalla.edu/~ralph.stirling/classes/engr480/docs/Assembly/orientingparts4.pdf)) | Toppling as a primitive: knock a part over with a push. Gives the friction and contact-height conditions | theory + real 2-joint robot [unverified] |
| Aiyama, Inaba, Inoue 1993, "Pivoting: a new method of graspless manipulation", IROS | Tilt an object about one of its edges, which stays on the floor, with finger contacts above | theory + real |
| [Hou, Jia, Mason 2018, "Fast planning for 3D any-pose-reorienting using pivoting"](https://www.ri.cmu.edu/publications/fast-planning-3d-pose-reorienting-using-pivoting), ICRA ([journal version](https://arxiv.org/abs/1912.02752)) | **Two-finger pinch gripper** reorients an object on a table by pivoting it about the finger axis while its edge stays on the table. Fewer contact changes than pick-and-place, and works where the gripper workspace is tight | real |
| [Chavan-Dafle et al. 2014, "Extrinsic dexterity"](https://dspace.mit.edu/handle/1721.1/109430), ICRA | Regrasp with a simple gripper using gravity, pushing against the table, or dynamic moves. 12 scripted open-loop regrasp actions | **[real]** over 1,200 trials on 3 objects |
| [Chavan-Dafle & Rodriguez 2015, "Prehensile pushing"](https://dspace.mit.edu/bitstream/1721.1/98114/1/ncd-iros15-final.pdf), IROS | Push the held object against a fixed feature to slide it within the grasp | real |
| [Eppner et al. 2015, "Exploitation of environmental constraints in human and robotic grasping"](https://depositonce.tu-berlin.de//handle/11303/6844), IJRR 34(7) | Humans slide objects along the table and against walls before grasping, more so when uncertain. Robots grasp more reliably when they do the same | real, human study |
| [Sun et al. 2020, "Learning pregrasp manipulation of objects from ungraspable poses"](https://arxiv.org/abs/2002.06344), ICRA | Learned: push a flat box against a support or wall, pivot it up, then grasp the edge | sim-trained, transferred to real [claim] |
| [Zhou & Held 2022, "Learning to grasp the ungraspable with emergent extrinsic dexterity"](https://arxiv.org/abs/2211.01500), CoRL | A simple parallel gripper learns, unprompted, to push a box against a wall so it rotates up, then grasps the exposed side | sim-trained, real transfer |
| [Hang, Morgan, Dollar 2019, "Pre-grasp sliding of thin objects"](https://www.eng.yale.edu/grablab/pubs/Hang_RAL2019.pdf), RA-L | Slide a thin object to the table edge, then grasp the overhang | real |
| [Bimbo et al. 2019, "Exploiting hand compliance and environmental constraints for edge grasps"](https://pmc.ncbi.nlm.nih.gov/articles/PMC7805883), Frontiers | Drag objects to the table edge with a soft hand, then grasp | [real] 320 trials, 16 objects |
| [Zhou et al. 2023, HACMan](https://arxiv.org/abs/2305.03942), CoRL | RL chooses a contact point on the object's point cloud and a motion after contact; pushes, tilts and flips to a 6D goal pose | [sim] 89% on unseen objects. **[real]** 50% zero-shot on the hardest setting |

What applies here:

- The **bowl's sloped wall is a fixture**, in Eppner's sense. Pushing a cube against it with a flat pusher squares
  its face to the wall's tangent. Whether a cube left on the wall stays there or slides back to the centre is
  one test away (primitive 7 below). Either answer is useful.
- "Slide to the edge and grasp the overhang" is for thin objects. It is **not needed for cubes**, which have
  graspable sides. The same idea does apply to the bowl, though: drag a cube up the slope to where neighbours
  cannot crowd it.
- Pivoting with a pinch grasp (Hou, Jia, Mason) is the textbook way for a two-finger gripper to change a cube's
  top face without letting go. It needs the jaw axis to be parallel to the wrist-flex axis. `stack.py` already
  sets this up ("jaw direction square to the arm").

---

## 2. Rearrangement and retrieval: which object to move first

| Work | Result | Evidence |
|---|---|---|
| [Stilman & Kuffner, NAMO](https://ri.cmu.edu/project/navigation-among-movable-obstacles); [Stilman et al. 2007, manipulation among movable obstacles](https://www.ri.cmu.edu/pub_files/pub4/stilman_michael_2007_1/stilman_michael_2007_1.pdf) | Defines **monotone** problems, in which each obstacle moves once. Searches backwards from the goal action so that only obstacles in the way get moved | sim + real (humanoid arm) |
| [Krontiris & Bekris 2015, "Dealing with difficult instances of object rearrangement"](https://people.cs.rutgers.edu/~kb572/pubs/Krontiris_Bekris_rearrangement_RSS2015.pdf), RSS | **Non-monotone** problems need temporary "buffer" placements. Better primitives plus buffer search solve them with fewer grasps | [sim] Baxter model |
| [Han, Stiffler, Krontiris, Bekris, Yu 2018, TORO](https://arxiv.org/abs/1711.07369), IJRR 37 | Cost-optimal tabletop rearrangement with overhand grasps is NP-hard (reduction from TSP). Fast methods are near-optimal for tens of objects in under a second | theory + [sim] |
| [Gao, Feng, Yu 2021](https://arxiv.org/abs/2105.06357); [2023 journal version](https://arxiv.org/abs/2304.01764) | Minimising the **number of running buffers** is NP-hard, and the count can grow without bound as objects are added. Exact methods still handle more than 100 objects | sim + real in-place rearrangement |
| [Nam et al. 2019, target retrieval in clutter and occlusion](https://arxiv.org/abs/1907.03956); [2020 follow-up](https://arxiv.org/abs/2003.11420); [Cheong et al. 2020, "Where to relocate?"](https://arxiv.org/abs/2003.10863) | Objective is the number of objects relocated, since each pick-place costs the most time. Where to put the removed objects is decided in polynomial time | sim + real |
| [Lee et al. 2019, efficient obstacle rearrangement](https://arxiv.org/abs/1902.06907) | Real-time choice of which obstacle to remove | sim + real [claim] |
| [Song, Haustein et al. 2020, multi-object rearrangement with MCTS](https://arxiv.org/abs/1912.07024), IROS | Monte Carlo tree search over pushes in a physics simulator, with a task heuristic. Sorts up to 40 objects | [sim] mainly |
| [Mechanical Search 2019](https://ar5iv.arxiv.org/html/1903.01588) (above) | Simple ordering heuristics are close to each other and to more complex ones in success. The human needed about 1.6x fewer actions | [real] |
| Culberson 1997, "Sokoban is PSPACE-complete" | Pushing boxes on a grid with no pulling is PSPACE-complete in general | theory |
| [ThinkGrasp 2024](https://arxiv.org/abs/2407.11298), CoRL | GPT-4o reasons about which obstructing objects to remove to uncover a target part | sim + real [claim] |

Take-aways for six cubes:

- **The hardness results do not bite at this size.** They concern optimal cost with tens to hundreds of objects. With
  six cubes and a table of free space, a cube that blocks another can almost always be picked and parked once
  ("monotone with one buffer").
- **What makes this arm's problems non-monotone is the goal, not the clutter.** "Red under blue" or "green into the
  spot where yellow is" forces a cube to move twice. Search pays there.
- **Prediction error, not compute, limits lookahead.** Each push moves cubes by an extra 0.5-1 cm that cannot be
  predicted. A two-step lookahead with re-planning after every action (model-predictive style) is enough.
  Three steps or more is planning on noise.
- **Sokoban's lesson is about dead ends.** Never push a cube into a place from which it cannot be pushed or
  picked again: against the bowl wall with the gap on the wrong side, into a corner of other cubes, or over
  the table edge. A cheap "no dead end" check (after the action, the cube still has at least one free grasp
  direction or one free push direction) avoids most of the trouble.

---

## 3. LLM/VLM-driven creative manipulation

| Work | What the LLM does | Evidence |
|---|---|---|
| [Code as Policies 2022](https://ar5iv.labs.arxiv.org/html/2209.07753) | Writes Python that composes perception and motion primitives, including new helper functions on the fly. Blocks-and-bowls domain | sim + real demos |
| [VoxPoser 2023](https://arxiv.org/html/2307.05973) | Writes code that builds 3D value maps ("go here, avoid there"); a motion planner follows them. Zero-shot | sim + 5 real tasks |
| [RoboTool 2023, "Creative robot tool use with LLMs"](https://arxiv.org/abs/2310.13065) ([html](https://ar5iv.labs.arxiv.org/html/2310.13065)) | Analyzer, Planner, **Calculator** (computes skill parameters), Coder. Uses a hammer as a hook to pull a carton, pushes a can onto paper and pulls the paper, assembles a stick to press a button. Its `move_to_position` skill gives pushing implicitly | **[real]** Kinova Gen3 + Go1, 10 runs per task, average 0.77. **[sim]** ablation: full 0.87; without Analyzer 0.42; without Calculator 0.25; Planner-Coder 0.20; Coder-only 0.07 |
| [MacGyver 2024](https://arxiv.org/abs/2311.09682), NAACL | 1,600+ text problems that need repurposing an object. LLMs try more problems than humans do, but often propose physically impossible actions. Step-wise reflection helps | text only |
| [Gizzi et al. 2022, creative problem solving in AI agents](https://arxiv.org/abs/2204.10358), JAIR | Survey and framework: problem formulation, knowledge representation, knowledge manipulation, evaluation | survey |
| [Lee et al. 2024-26, non-prehensile tool-object manipulation with LLM planning](https://arxiv.org/abs/2412.06931) | LLM turns a sentence into a sequence of motion functions; a separate controller does the tool pushing | real [claim] |
| [AdaptPNP 2025](https://arxiv.org/abs/2511.11052), ICRA 2026 | VLM planner chooses between grasping and non-prehensile skills (push, poke, slide), checked in a digital twin | sim + real [claim] |
| [Voyager 2023](https://arxiv.org/abs/2305.16291) | The original self-growing skill library: write a skill, run it, check it, store it only if it passed | Minecraft, not robots |
| [LRLL 2024](https://arxiv.org/abs/2406.18746) | Lifelong LLM agent grows its skill library and proposes its own practice tasks | [sim], transfer claimed |
| [ViReSkill 2025](https://arxiv.org/abs/2509.24219) | Stores solved tasks as skills and replays them without LLM calls. A VLM diagnoses failures | [claim] |
| [ASPIRE 2026](https://arxiv.org/abs/2607.00272) | Coding agent writes and repairs code-as-policy programs from execution traces. Keeps only **validated** repairs in a skill library. Also run on physical robots | [abstract] mostly sim: 99% on 80 LIBERO-Pro tasks with Claude Opus 5.5; 31% vs 4% on unseen long-horizon tasks |
| [RESET 2026](https://arxiv.org/abs/2611.31894) | From one real demonstration, builds a checked world and a **frozen success test**. Evolves skill code against it, then runs the frozen code on real robots with no LLM at run time | [abstract] **[real]** 80% of 280 trials on 4 robots; [sim] 97% vs 27% for zero-shot code |
| [CaP-X 2026](https://arxiv.org/html/2603.22435) (see doc 11) | Benchmark tiers for coding agents, from high-level primitives down to low-level ones with image feedback | sim + real Franka |

Lessons:

- **Give the LLM a calculator, not just a vocabulary.** RoboTool's ablation is the clearest evidence: the same
  planner falls from 0.87 to 0.25 when it has to guess numbers itself. Here the calculator is the geometry
  in `cubes.py`: given a proposed push, it predicts the new finger clearance. Claude should call it before
  committing to a move.
- **Creativity in the papers is mostly recombination.** It means using an existing motion (move, push) with an
  unusual object or contact point. For this arm that means a held cube used as a pusher, the bowl wall used as a
  fence, and the open jaws used as a funnel. None needs a new motor skill; each is new code built on `tip` and
  `grip`.
- **New skills must come with a frozen success test and a trial count.** ASPIRE, RESET and Voyager all keep a
  skill only after it has passed a check it cannot itself edit. CLAUDE.md here already asks for this ("record
  every fix tried ... works / no evidence / worse"). Applying it to new primitives means a test harness, not
  just a code review.
- **Text-only creativity proposes impossible actions** (MacGyver). Any LLM-proposed primitive must pass the
  safety envelope and a dry run before it touches a cube (section 6).

---

## 4. Low-cost arms doing pushing, nudging or reorienting

| Work | Arm | What | Numbers |
|---|---|---|---|
| [Rangarajan & Bianchini 2026, "Vision-guided reorientation and colour sorting of writing utensils"](https://arxiv.org/abs/2608.15968) | Waveshare RoArm-M2-S, about $200, 4-DoF, no wrist roll, overhead camera | "Corrective sweeps" turn pens that lie at a bad angle until they can be grasped | **[real]** 196 trials. All 98 pens starting more than 45 degrees off became graspable within 4 sweeps; 176/196 (89.8%) ended in the right bin; 19 of the 20 failures were slipped or missed grasps |
| [ARMADA 2025](https://arxiv.org/abs/2502.16908) | Low-cost 6-DoF bimanual arm (motors still about $2,000 a set) | Sim-trained RL pushes, topples and strikes a 9 cm cube over a 2.5 cm bump | **[real]** 9/10 and 7/10 in two scenarios; failures blamed on friction mismatch |
| [ManiSkill3 SO100 sim-to-real](https://maniskill.readthedocs.io/en/latest/user_guide/tutorials/sim2real/index.html) | SO-100 | Cube picking from simulated images; no pushing task | tutorial; ManiSkill3 paper reports 91.6% real cube picking on a different setup |
| [SO-101 Bench 2026](https://arxiv.org/html/2610.36420v1) | SO-101 digital twin | Language spatial tasks; LLM writes code, a learned policy grasps | [sim] 83.2%; no pushing |
| RoboColosseum (doc 11) | includes SO-101 | Has a "Reorient" task category | no pushing numbers found |
| [`lerobot/xarm_push_medium`](https://huggingface.co/lerobot/datasets) | xArm | Push dataset | sim (from the TD-MPC xArm environment), not a real low-cost arm [unverified] |

There is a gap: I found **no paper, dataset card or blog post with measured SO-100/101 success numbers for
pushing, nudging, squaring or toppling**. Community SO-100 datasets on the Hub are almost all pick-and-place. A
10-trial table for each primitive below would, as far as I can tell, be the first such numbers.

---

## 5. Facts about this setup that shape the primitives

From the code (`tools/llm/cubes.py`, `stack.py`) and `PROBLEMS.md`:

- Open jaw gap 5.1 cm, cube 3.3 cm: 0.9 cm to spare on each side when centred. `grasp_options` models each finger
  as about 2.0 cm wide and 1.3-1.4 cm deep. To pick, a cube needs a free slot of that size beside two opposite
  faces.
- `tip_for()` puts the commanded point at the **fixed finger**. Its position is known from the arm to a
  millimetre or two. The moving jaw swings, so its tip position depends on the opening. **The fixed finger is the
  natural "index finger".**
- Gripper load is readable (`/effort`). Overload alarm at 25% load; `SQUEEZE = 3` gives about 18%. **The arm
  joints' load is not read today.** Pushing into something that does not move will show up there first.
- The existing stir already pushes: closed gripper at `BOWL_Z + 1.4` cm, speed 30 (`SLOW` = 32, `FAST` = 75).
- The arm sags. `stack.py` learned that rising and then crossing over a cube sweeps it off. Retreat along faces,
  not over them.
- The top camera is accurate at table height only (P1). On the table it is good enough to check pushes. In the
  bowl or on stacks, check with the wrist camera.
- Bowl centre (25.5, 7.8) cm, rim reach 11.5 cm. The stir ring is at radius 6.5-7.5 cm.
- The ledger already logs `clear` (finger clearance in cm) for every grasp. So far: 34 logged grasps, 32 succeeded,
  and **none was attempted at negative clearance**. Clear 1.0-1.5: 6/7; clear 1.5 and over: 18/18; clear under 0.6:
  8/8. The data cannot yet say where grasps start to fail. A provisional threshold is suggested below.

---

## 6. Eight new primitives

Common rules for all eight:

- **Safety envelope.** No push may end with a cube centre within 4 cm of the table edge or beyond 27 cm reach.
  Push length per call at most 4 cm. Speed at most `SLOW` (32); start at 15-20. At most 2 contact attempts per
  call.
- **Stop on resistance.** Add an arm-joint load read (shoulder lift, elbow flex: `Present_Load` like the gripper's)
  to `arm_server.py`. Abort a push when it exceeds the free-air value by a margin measured once. This catches
  pushing into the bowl wall, a stuck cube or the table.
- **Every call logs** to the ledger: primitive, parameters, predicted result, measured result (top or wrist camera),
  neighbour displacement, peak load, and seconds. Every check below uses the same before/after `look`.
- **"Neighbours undisturbed"** means every other cube moved less than 0.5 cm and all six cubes are still seen.

### P-1 `nudge COLOUR dx dy`: one-finger push

- **Purpose:** move a cube 1-4 cm to open a gap, pull it away from the bowl wall, or line it up.
- **How:** use the fixed finger. Open the moving jaw fully so its tip rises and swings away; check this once by
  photographing it. Hover 6 cm above a point 1.5 cm behind the face opposite the motion, on the line through the
  cube centre. Descend to `TABLE_Z + 1.1` cm, about one third of the cube's height. Move in a straight line for
  |d| + 1.5 cm at speed 15-20, then rise vertically. For a pull (negative d towards the base), reach over and
  behind the cube at 6 cm, descend behind it, then draw back.
- **Check:** displacement within 0.7 cm of (dx, dy), yaw change under 10 degrees, neighbours undisturbed.
- **Risks:** the finger slips along the face and turns the cube; the finger lands on a neighbour (check the 2 cm
  disc at the descent point is free); chain-pushing a neighbour; the table edge.
- **10-trial test:** one cube on the table at 10 random spots; nudge 2 cm in a random allowed direction. Pass:
  8/10 within 0.7 cm and 10 degrees. Then repeat with a neighbour 1 cm beside the path. Pass: 8/10 with the
  neighbour undisturbed.

### P-2 `square COLOUR yaw`: rotate by pushing

- **Purpose:** turn a cube so a free gap lines up with a jaw direction, without picking it.
- **How:** two ways, tried in this order.
  1. **Corner push (point contact):** push the fixed finger against a face 1.0-1.2 cm off its centre, along the face
     normal, at `TABLE_Z + 1.1` cm, for 1-2 cm at speed 15. The off-centre push turns the cube towards the side
     the push line misses (Mason's voting theorem). Each push turns it 10-30 degrees; repeat at most 3 times and
     look after each.
  2. **Flat push (line contact):** close the gripper and turn the wrist so the flat outer face of the fixed jaw is
     parallel to the target yaw. Push 1.5 cm into the cube. Stable pushing aligns the face to the pusher. Measure
     the face width of the jaw first; it needs at least about 1.5 cm of flat contact.
- **Check:** yaw within 7 degrees of target; translation under 2 cm; neighbours undisturbed.
- **Risks:** the cube slides instead of turning on a slippery spot; over-rotation; the jaw hits a neighbour.
- **10-trial test:** a free cube at random yaw 15-40 degrees, target 0. Pass: 8/10 within 7 degrees in 3 pushes or
  fewer.

### P-3 `clear COLOUR`: push the blocking neighbour away (targeted singulation)

- **Purpose:** the direct replacement for `spread` when one cube is stuck.
- **How:** for the target T, take its best jaw direction and find the neighbour B whose footprint limits the
  clearance. Generate candidate pushes of B: 8 directions times {1.5, 2.5, 3.5} cm. For each, translate B's
  footprint rigidly; reject it if the swept path touches a third cube, leaves the safe area, or leaves B with
  no grasp or push direction (dead end). Predict T's new `grasp_options` clearance. Execute the best with
  P-1 on B. If B itself has clearance of at least the threshold, picking and parking B (move neighbour first) is
  also a candidate; the decision rule in section 7 picks between them.
- **Check:** T's measured clearance after the push is at least the threshold, and T then picks first time.
- **Risks:** B moves T as well (they touch); B shoots further than predicted.
- **10-trial test:** five arrangements, each run twice: two cubes face to face; T and B touching at 45 degrees;
  an L of three; T between two cubes in a row; a 2x2 block. Pass: 8/10 picks succeed on the first grasp after one
  or two clears. Compare against `spread` on the same 10 setups (attempts and seconds to get T out).

### P-4 `push_grasp COLOUR`: sweep with open jaws, then close (Dogar & Srinivasa)

- **Purpose:** grasp a cube whose position is uncertain, or which has free space on one side only, so that a
  normal top-down descent would land a finger on it.
- **How:** set the jaw axis across the sweep direction, jaws open (5.1 cm). Descend 4 cm before the cube, in free
  space, to `TABLE_Z + 1.2` cm. Sweep towards and past the cube centre by 1 cm at speed 15-20; the cube funnels
  between the fingers. Close with `grip soft`. The current held-check (`HELD_MIN`) decides success.
- **Check:** gripper reading in the held range; top camera shows the cube gone from the table.
- **Risks:** the cube is pushed ahead by a finger tip (offset too large, more than about 0.9 cm); the sweep path
  hits other cubes. The path needs a 7 cm wide free lane.
- **10-trial test:** a free cube with a deliberate position error of 0.5-1.2 cm added to the camera estimate.
  Pass: 9/10 held, against the normal pick on the same errors.

### P-5 `sweep COLOURS dir`: gripper as a spatula (move a row, gather, clear a lane)

- **Purpose:** move two or three touching cubes together without picking. Uses: clearing a lane for P-4,
  gathering cubes into a group for a tower, pushing a row back from the table edge.
- **How:** close the gripper; turn the wrist so the jaws' width faces the motion. Start 2 cm before the row's back
  face, at `TABLE_Z + 1.1` cm, and push slowly (speed 15) in a straight line for at most 4 cm. A row pushed by its
  middle stays together. A row pushed near one end swings.
- **Check:** each cube moved within 1 cm of the commanded displacement; no cube rotated more than 15 degrees;
  nothing beyond the row moved.
- **Risks:** the row buckles and a cube pops out sideways; servo load (three cubes have roughly three times the
  friction; still small); the lowest edge of the jaw scrapes the table.
- **10-trial test:** a row of two, then three, cubes; sweep 3 cm. Pass: 8/10 with the row intact and within 1 cm.

### P-6 `topple COLOUR dir`: change the top face

- **Purpose:** show a different face (colour on a side face, a mark, or to stand a cube flat that lies tilted on
  another). It also opens new shapes for tasks.
- **Non-prehensile version (needs a prop):** pushing alone slides the cube (section 1a). It needs one of:
  - a **stop**: a fixed strip 5-8 mm tall, taped to the table at a known place;
  - a **non-slip patch** (shelf liner, mu of about 0.8 or more) in a "topple zone".

  Then: nudge the cube against the stop (P-1); put the fixed finger on the far face at 2.8-3.0 cm height (just
  below the top edge); push at speed 10-15 for 2.5 cm. Past 45 degrees the cube falls by itself. Rise
  vertically.
- **Prehensile version (no prop, to try second):** pick with the jaw axis square to the arm (`stack.py` posture),
  so wrist flex rotates the cube about the jaw axis. Hold 1 cm above the table and tilt 45 degrees. Lower until the
  lower edge touches (`feel_down`), then keep tilting to 90 degrees while lowering, pivoting about the edge as in
  Hou, Jia, Mason. Release and retreat sideways along the faces. **First check whether the wrist housing clears
  the table with the fingers near horizontal and 1.65 cm up.** If not, finish the last part by pushing (above).
- **Check:** the top camera sees a different face colour or mark, if the faces differ. Otherwise check with the
  wrist camera from above. Cube still on the table; no others disturbed.
- **Risks:** the cube slides over a low stop; the finger slips over the top edge; the cube falls onto a neighbour.
  The prehensile version may hit the table with the wrist.
- **10-trial test:** one free cube, topple 10 times in a row in the same direction. Pass: 8/10 change faces, with
  the cube ending within 2 cm of the predicted place. For this test, mark one face with tape so it can be seen.

### P-7 `wall COLOUR`: use the bowl wall as a fence or a parking ring

- **First, one test that decides how to use the wall:** put a cube on the sloped wall at radius 6, 7 and 8 cm,
  three times each. Does it stay, or slide back to the centre?
  - **If it stays:** the wall is a **parking ring** (a Sokoban buffer inside the bowl). Push a blocking neighbour
    up the wall (P-1 aimed radially outward, finger at `BOWL_Z + 1.4` cm, stop when load rises or after 3 cm).
    That frees the centre for the target.
  - **If it slides back:** the wall is a **funnel and a fence**. Push the target radially out against the wall
    with a flat push (P-2 method 2). The wall squares its outer face to the tangent; release and it slides back
    squared. Or drag the target up and over the rim onto the table, finger behind it at mid-height.
- **Check:** wrist camera from 7 cm above (the top camera is less accurate above table height); measured
  clearance of the target.
- **Risks:** the cube rides over the rim and drops outside, unpredictably; load climbs as the push goes up the
  slope; other cubes slide down into the gap just made.
- **10-trial test:** with 4 cubes in the bowl and the target touching two of them, use the wall move, then pick.
  Pass: 8/10 picked first time, compared with `spread` on the same setups.

### P-8 `push_with HELD TARGET dx dy`: use one cube as a tool on another

- **Purpose:** the owner's "use an object as a tool". A held cube is a flat 3.3 cm pusher. Its line contact
  squares the target while moving it (stable pushing), and it fits where an open gripper does not. A held cube can
  also be placed as a temporary **stop** for P-6.
- **How:** pick the tool cube (any free one). Hold it 1 mm above the table so its bottom face does not drag:
  `TABLE_Z + 1.65` cm at the cube centre, in the existing hold. Put its face flat against the target's face and push
  slowly (speed 15) up to 3 cm. Then place the tool cube back, or somewhere useful.
- **Check:** target moved as commanded (0.7 cm) and its yaw now matches the tool's (within 7 degrees); tool still
  held (gripper reading); neighbours undisturbed.
- **Risks:** the tool cube turns in the grip if the push is off-centre (the load rises and the gripper reading
  changes); the tool drags on the table and scuffs.
- **10-trial test:** target at random yaw 10-30 degrees; push it 2 cm with a held cube. Pass: 8/10 within
  0.7 cm and 7 degrees, and the tool never dropped.

Suggested build order: P-1 and P-3 first, since they replace random stirring with a targeted push and are the
smallest change. Then P-4 (a robustness gain on every pick), then P-2. P-7 needs one test. P-6 needs a prop or
a wrist-clearance check. P-5 and P-8 last.

---

## 7. How the planner should choose: pick, nudge first, move a neighbour first, or stir

### 7a. The cheap rule (greedy, re-plan after every action)

Inputs from `look` and the geometry in `cubes.py`:

- c(X): best `grasp_options` clearance of cube X, in cm.
- `C_OK`: clearance treated as "pickable". **Start at 0.3 cm.** The ledger has 8/8 successes below 0.6 cm and no
  attempts below 0, so this is a guess. Log `clear` for every attempt, including deliberate ones at -0.2 to
  0.3 cm, until 20 or more attempts per bin say where success drops below 85%.
- p(a), t(a): success rate and seconds for each primitive, from the ledger. Priors until there are 10 trials:
  pick-place 0.9 and 25 s; nudge 0.8 and 12 s; square 0.7 and 15 s; push-grasp 0.8 and 15 s; stir 0.5 (meaning
  "made T pickable") and 30 s.

Rule, for the cube T the task needs next (or any wanted cube when order is free):

1. **Pick** if any wanted cube has c of at least `C_OK`. Take the one with the highest c, as now.
2. Otherwise list candidate actions and **predict** c(T) after each, by moving footprints rigidly:
   - **move neighbour first**: pick a blocking neighbour B with c(B) of at least `C_OK` and park it at the nearest free
     buffer spot (table, at least 5 cm from everything);
   - **nudge T**: 8 directions times {1.5, 2.5} cm, only where the finger has room to descend behind T;
   - **clear B**: P-3 candidates;
   - **square T**: if T's yaw is what blocks (a gap exists but is diagonal to T's faces);
   - **push-grasp T**: if there is a 7 cm lane on one side.

   Drop any action whose predicted path touches a third cube, leaves the safe area, or leaves a dead end.
3. Score each action by p(a) / t(a), counting only those with predicted c(T) of at least `C_OK`. Run the best one.
   `look`, then go back to step 1.
4. **If no single action reaches `C_OK`**, try all pairs of actions (two-step lookahead). With 6 cubes that is
   at most a few thousand predictions, well under a second. Score pairs by p1 p2 / (t1 + t2). Run only the first
   action, then re-plan.
5. **Stir only if** steps 2-4 find nothing, or the same T has had 2 targeted actions that did not raise its
   measured clearance. At most 2 stirs; then stop and report "stuck" with the picture, so Claude or the owner can
   think of something else.

Two corrections to the rule:

- **In the bowl**, nudged cubes may slide back down. Until the P-7 test has been run, give "move neighbour
  first" (out to the table) a bonus there, and nudges a penalty.
- **A predicted gain that was not measured lowers p(a).** This is how the rule learns which primitive works where.
  It is a Beta-count update per (primitive, place = table or bowl), stored from the ledger.

### 7b. When search is worth it

- **The goal fixes positions or order:** "stack red on blue", "put green where yellow is", "sort into two rows".
  These can be non-monotone (Krontiris & Bekris). Run a small breadth-first or A* search over abstract actions
  (pick-place to buffer or goal, plus nudge). Cost = sum of t(a)/p(a). Use the same footprint prediction. Six
  cubes, depth 4-6: still sub-second if dominated states are pruned.
- **Greedy failed twice on the same cube.** That is the signal that the local view is missing something.
- **Not worth it:** deeper lookahead for pushes. Each push adds 0.5-1 cm of unpredictable error, so plans past 2
  pushes are planning on noise. Physics-sim search (Song et al. MCTS) would also need a calibrated simulator of
  this table and bowl, which is a project of its own.

### 7c. Where Claude fits

- Add `bot options COLOUR` to `tool.py`. It prints the ranked list from 7a: action, parameters, predicted
  clearance, p, t, and why rejected actions were rejected. This is RoboTool's "Calculator". Claude chooses from
  it, or proposes something not on the list, but must state the predicted check before running it.
- Add each primitive as its own `bot` command (`bot nudge red 2 0`, `bot clear red`, `bot square red 0`, and so on),
  so the sentence-level planner can compose them like any other skill.
- Keep `spread`, but as the last resort the rule reaches, not the first fallback.

---

## 8. Letting the agent add primitives itself

A loop modelled on Voyager, ASPIRE and RESET, kept within this repo's rules:

1. **Write** the new primitive only from existing calls (`move`, `cmd grip`, `feel_down`, `look`). No new
   low-level motor code, no changes to limits.
2. **Declare** its success test in code before running: which camera, which measurement, which tolerance. Store
   it beside the skill; the agent may not edit it after the first trial.
3. **Dry-run** the motion 5 cm above the table with no cube, to check reachability and the envelope.
4. **Run 10 trials** on a fixed setup (as in section 6). Log every trial to the ledger with `kind: "primitive_trial"`.
5. **Register** the skill in `tool.py` only at 8/10 or better. Record the result in `PROBLEMS.md` or the skill's
   docstring: works / no evidence / worse.
6. **Demote** a registered skill whose last 10 uses fall below 6/10. It goes back to the trial stage.

This is the "L3: turns a recurring failure into a lasting repair" rung from doc 11 (LoEI levels), applied to motor
skills.

---

## 9. Props the owner might add (for the owner to decide)

| Prop | For | Cost |
|---|---|---|
| A 5-8 mm tall stop strip (wood or 3D-printed L-bar), taped at a known place | P-6 topple without a grasp; also a fence for squaring (Akella & Mason) | minutes |
| A palm-sized non-slip mat patch (shelf liner) | P-6 topple by pushing; a second friction value to test | cheap |
| Tape marks on one face of each cube | Seeing whether a topple changed the top face | free |
| A thin flat stick (ice-lolly stick) | A held tool longer than the fingers: reach between cubes in the bowl, sweep wider | free |

---

## 10. What I did not verify

- Lynch's 1999 toppling paper: the PDF link is from a search result and its contents were not read.
- GAPG, Dong 2019, the Danielczuk 2018 numbers and `lerobot/xarm_push_medium` being simulated are from search
  snippets or abstracts only.
- ASPIRE, RESET, AdaptPNP and ThinkGrasp numbers are from abstracts; I did not read their result sections.
- The physics rules in section 1a are standard quasi-static results applied to a 3.3 cm cube with an assumed
  friction coefficient of 0.3-0.5. Measure the real coefficient once: tilt the table board until a cube slides;
  mu = tan(angle).
- Gripper geometry used above (moving jaw rising when fully open, flat width of the fixed jaw, wrist housing
  clearance with the fingers horizontal) must be measured on the arm before P-1, P-2 and P-6.
