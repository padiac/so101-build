# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：antigravity（2026-12-18 00:25 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`PROBLEMS.md` 顶部）：阶段 1“做成”已完成；**下一步是阶段 2“精简与提速”**。

## 2. 正在做

YouTube 三段 demo 改名、公开播放列表以及 `PersonWeb` 中英文博客更新均已完成并推送；准备开始回答 24 条复盘意见（`F1`–`F24`），之后进入阶段 2 精简与提速。手臂已停放，没有命令在跑。
- 已完成的三段 demo 与公开播放列表 `SO-101 × Claude: Robot Arm Control Without Training`（顺序 1、2、3）：
  1. 「把桌上所有方块都放进碗里」6/6，5:21：`SO-101 + Claude: Put All the Cubes in the Bowl | One Sentence, No Training`（`https://youtu.be/6bsGU5G-VnQ`）
  2. 「按 红、黄、蓝、绿、紫、粉 的顺序，把方块一块一块从碗里拿到桌上」6/6 一次成，4:37：`SO-101 + Claude: Take the Cubes Out in Colour Order | One Sentence, No Training`（`https://youtu.be/ZC3wrjq8czQ`）
  3. 「在碗里随便叠四个方块」一条 `stack 4`，四层（下到上红、绿、蓝、紫），7:34：`SO-101 + Claude: Stack a Four-Cube Tower | One Sentence, No Training`（`https://youtu.be/KLBxVvSpIFY`），照片 `figures/llm/demo3_tower4_1217_retake.jpg`（figures 不进 git）。
- `PersonWeb` 博客（`e:\Repo\PersonWeb\PersonWeb`，提交 `f481713`）已在 `notes/robotics-so101-llm-control-without-training-zh.md` 与 `notes/robotics-so101-llm-control-without-training.md` 各加入“2026-12-17 阶段性结果：三段 demo”一节并推送。

## 3. 接下来

1. **回答复盘意见。** 运行 `python tools\llm\review.py open`，逐条 `answer`（`F4`/`F23` 按主人明确决定驳回：不存在所谓固定光源问题；其余接受就对应到问题编号，不接受写理由）。
   完成标准：没有 open 的意见。
2. **阶段 2：精简与提速。** 目标：每块 ≤ 20 秒、每块看 ≤ 2 次、demo 1 ≤ 2.5 分钟、成功率不降。按 `CLAUDE.md` 里主人的七条规矩做，具体代码位置见 `docs/review/2026-12-17-reviews.md`（监工那节）：
   - 每块放完不再整体重看、不回停放位，也不跑 `parked_view`；
   - `arm_server` 的 home 在已经停好时别再动；
   - 删掉轻夹校准 `stack.centre`：287 次测出的修正几乎是常数，约 0.98 cm；
   - 删掉“先搬到好夹区再夹”；
   - 删掉放完后的“在不在上面”确认；
   - 腕部相机只在下去的路上看；
   - `cubes.pick` 没找到方块不许合拢；
   - 每块“看”的次数记进账本，超过 2 次算错。

   完成标准：三句话重跑，`figures/ledger/attempts.sqlite` 里前后对比的用时和成功率达标。
3. **清理仓库。** 按 `docs/review/2026-12-17-reviews.md` 的仓库审查那节：删掉 `stack.build` 和 `take_down`，删掉控制台按钮走的第二条取放路径 `cubes.py run`，删死脚本，旧的训练相关目录移进 `archive/`。
   完成标准：一件事只剩一条代码路径，文档和代码一致。

## 4. 等主人

- 去掉轻夹校准后的三层成功率取舍（见面板 `needs`：如果去掉后三层成功率下降，是接受变快变差，还是允许这一下轻夹）。
- 定时任务“so101-independent-review”每 6 小时调用一次 Claude，会消耗额度。已告诉主人：额度紧时可以在桌面应用的“定时任务”里暂停。

## 5. 不要做

- 不要再追四层的成功率（P13 已搁置，理由见 `PROBLEMS.md`）。四层以后要换做法（侧放，或把底座垫高），不要调参数。
- 不要给抓放流程加任何没有数据证明值得的步骤。
- 不要让测试和演示走两条不同的代码路径。叠塔只用 `tool.py stack`，`tower_trials.py` 也调它。
- 不要在复盘意见没回答完之前开新工作。

## 6. 本次决定与主人新规矩

- 主人对手臂动作的七条硬规矩已写进 `CLAUDE.md`，例如「At most two looks per cube」→ `CLAUDE.md`、「Hide latency」→ `CLAUDE.md`。
- 「An independent reviewer judges the work, not you」→ `CLAUDE.md`，实现在 `tools/llm/review.py` 和 `tools/llm/reviewer.md`。
- 「Test what you demo: one code path per job」→ `CLAUDE.md`。
- 路线图写了时间目标：「缺了“时间”这一列」→ `PROBLEMS.md`。
- 交接协议：「The repository is the only shared memory」→ `docs/handoff-protocol.md`。
- 回复主人用中文；“提交”就是 commit 加 push；怀疑硬件坏了，先看被丢弃的画面和日志，确认是硬件再请主人修。这几条写在 `AGENTS.md`。

## 7. 机器状态

<!-- state:begin (tools/handoff.py) -->
生成于 2026-12-18 00:34:47（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M HANDOFF.md
- 最近提交：
  - 1d7bff9 12-18 00:23 handoff: YouTube renaming 1 of 3 done, playlist not yet created
  - 50301da 12-18 00:00 Handoff protocol between agents: living HANDOFF.md with fixed sections, generated machine state, and a check
  - becfd29 12-17 23:58 Handoff for the next agent; AGENTS.md points to the rules
  - bf8cfe7 12-17 23:49 Roadmap at the top of PROBLEMS.md with time targets; the reviewer checks it and the motion rules
  - 98b7b6e 12-17 23:47 Rules: hide latency (look and plan while moving); no wrist-camera trips just to look
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [34, 34, 32, 34, 36, 36], "tip_cm": [13.5, -2.6, -0.7]}
- 运行中：
  - none
- 面板：{"now": "已完成 YouTube 三段 demo 改名与公开播放列表，以及 PersonWeb 中英文博客更新并推送；准备答复复盘意见后进入阶段 2 提速", "next": ["答复 24 条复盘意见（review.py open）", "阶段 2：按七条规矩精简提速（见 HANDOFF.md）", "清理重复代码路径"], "needs": ["复盘：定一个取舍：去掉轻夹违反不了第 2 条，但如果去掉后三层成功率下降（以前 2/5 对 3/3），是接受变快变差，还是允许这一下轻夹"]}
- 未答复的复盘意见（24 条，`python tools\llm\review.py open`）：
  - F1 [大] 四层叠塔吃掉了一整天，主线目标却没往前走
  - F2 [大] NEW：普通夹取时腕部没找到方块，照样合上去，四次里一次夹空
  - F3 [大] 演示要走的路径还没被测过；另外两个任务没有整件任务的数据
  - F4 [中] NEW：灯光变化反复把视觉弄坏（台灯、阳光）
  - F5 [中] 合拢前方块相对手指歪 8–15°，失败率翻倍，记下了还没修
  - F6 [中] 速度：每块 41 秒、每次叠放 96 秒，P5 从 12-16 起没动过
  - F7 [小] PROBLEMS 和代码卫生：P13 写成了流水账，状态过期，“待测”没人判
  - F8 [小] 从碗里取块的两个格子偏高，影响“按颜色顺序拿出”
  - F9 [大] 腕部没找到方块时照样盲夹，而且不重试。根子在拆塔时从塔顶取块（F2、F8 是同一件事）
  - F10 [大] 上一轮 8 条意见一条都没回，四层还在吃真机时间
  - F11 [大] 三个任务都还没有经过演示路径的整件成功率
  - F12 [中] 晚上台灯下叠放失败率翻倍，“放上了却判没放上”还在出现
  - F13 [中] 合拢前方块相对手指歪 8-15°，这时照样合拢
  - F14 [中] 速度：move 中位数 40 s，move on 96 s，P5 从 12-16 起没动过
  - F15 [小] PROBLEMS 和代码卫生没动：P13 成了流水账，“待测”没人判，第二条叠塔路径还在
  - F16 [小] red 和 code-version 簇只是小样本的旧事
  - F17 [大] 阶段 2（精简与提速）还没开工，而且现在量不出来：账本里没有分步用时，也没有“看了几次”
  - F18 [大] 代码里每块远超“两次看”：叠一块约 6 次看，外加轻夹；普通 move 每块回一次 ready、整体重看一次，再回 home
  - F19 [大] 腕部没找到方块照样合拢，F2/F9 指出后代码没改，这一簇还是最大的夹取失败来源
  - F20 [大] 16 条复盘意见全部 open，HANDOFF 和 PROBLEMS 互相矛盾
<!-- state:end -->
