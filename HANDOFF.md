# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：claude-code（2026-12-17 23:30 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`PROBLEMS.md` 顶部）：阶段 1“做成”已完成；**下一步是阶段 2“精简与提速”**。

## 2. 正在做

YouTube 改名做到一半（主人已同意对照表）：5:18 那段（6bsGU5G-VnQ，放进碗里）已改名并保存；4:23（ZC3wrjq8czQ，按颜色拿出）和 7:34（KLBxVvSpIFY，叠四层）还没改；公开播放列表还没建。手臂已停放，没有命令在跑。
- 三段 demo（都是控制台里一句话，`robot.py` 规划）：
  1. 「把桌上所有方块都放进碗里」6/6，5:21；
  2. 「按 红、黄、蓝、绿、紫、粉 的顺序，把方块一块一块从碗里拿到桌上」6/6 一次成，4:37；
  3. 「在碗里随便叠四个方块」一条 `stack 4`，四层（下到上红、绿、蓝、紫），7:34。照片 `figures/llm/demo3_tower4_1217_retake.jpg`（figures 不进 git）。
- 内置浏览器（Claude 桌面应用）已登录主人的 YouTube Studio（频道 Xingfu Du）。

## 3. 接下来

1. **YouTube 改名并建播放列表。** 按上传先后，最早是叠塔、第二是放进碗里、第三是拿出来，要看缩略图核对。标题如下：
   - SO-101 + Claude: Put All the Cubes in the Bowl | One Sentence, No Training
   - SO-101 + Claude: Take the Cubes Out in Colour Order | One Sentence, No Training
   - SO-101 + Claude: Stack a Four-Cube Tower | One Sentence, No Training

   新建**公开**播放列表“SO-101 × Claude: Robot Arm Control Without Training”，顺序 1、2、3。保存前把对照表给主人看，等他说“好”。
   完成标准：三个视频标题对、在列表里；链接记进本节。
2. **博客。** 仓库 `E:\Repo\personweb\PersonWeb`，按它自己的 CLAUDE.md/AGENTS.md。在 `notes/robotics-so101-llm-control-without-training-zh.md` 和英文版 `notes/robotics-so101-llm-control-without-training.md` 各加一节“2026-12-17 阶段性结果：三段 demo”，写明每句话、用时、YouTube 链接，以及老实写出哪里不好、学到了什么（见第 6 节）。
   完成标准：两个文件都改好，那个仓库已提交并推送。
3. **阶段 2：精简与提速。** 目标：每块 ≤ 20 秒、每块看 ≤ 2 次、demo 1 ≤ 2.5 分钟、成功率不降。按 `CLAUDE.md` 里主人的七条规矩做，具体代码位置见 `docs/review/2026-12-17-reviews.md`（监工那节）：
   - 每块放完不再整体重看、不回停放位，也不跑 `parked_view`；
   - `arm_server` 的 home 在已经停好时别再动；
   - 删掉轻夹校准 `stack.centre`：287 次测出的修正几乎是常数，约 0.98 cm；
   - 删掉“先搬到好夹区再夹”；
   - 删掉放完后的“在不在上面”确认；
   - 腕部相机只在下去的路上看；
   - `cubes.pick` 没找到方块不许合拢；
   - 每块“看”的次数记进账本，超过 2 次算错。

   完成标准：三句话重跑，`figures/ledger/attempts.sqlite` 里前后对比的用时和成功率达标。
4. **回答复盘意见。** 运行 `python tools\llm\review.py open`，逐条 `answer`（接受就对应到问题编号，不接受写理由）。
   完成标准：没有 open 的意见。
5. **清理仓库。** 按 `docs/review/2026-12-17-reviews.md` 的仓库审查那节：删掉 `stack.build` 和 `take_down`，删掉控制台按钮走的第二条取放路径 `cubes.py run`，删死脚本，旧的训练相关目录移进 `archive/`。
   完成标准：一件事只剩一条代码路径，文档和代码一致。

## 4. 等主人

- 视频还在上传（23:25 主人说还没传完）。传完要主人确认标题对照表。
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
生成于 2026-12-18 00:23:37（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M HANDOFF.md
- 最近提交：
  - 50301da 12-18 00:00 Handoff protocol between agents: living HANDOFF.md with fixed sections, generated machine state, and a check
  - becfd29 12-17 23:58 Handoff for the next agent; AGENTS.md points to the rules
  - bf8cfe7 12-17 23:49 Roadmap at the top of PROBLEMS.md with time targets; the reviewer checks it and the motion rules
  - 98b7b6e 12-17 23:47 Rules: hide latency (look and plan while moving); no wrist-camera trips just to look
  - e3bf2f6 12-17 23:47 Rules: the owner's hard limits on arm motion (two looks per cube, no grab-and-put-back, no staging, no back-and-forth, no steadiness checks)
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [34, 34, 32, 34, 36, 36], "tip_cm": [13.5, -2.6, -0.7]}
- 运行中：
  - none
- 面板：{"now": "今天的三段 demo 都拍成了；等上传 YouTube 后改名、建播放列表、写博客", "next": ["YouTube 改名 + 公开播放列表", "博客加一节：三段 demo", "阶段 2：按七条规矩精简提速（见 HANDOFF.md）"], "needs": ["复盘：定演示和测试用的固定光源（关台灯，或者固定一盏灯、拉上窗帘），之后的对比都在这种光下做", "复盘：定先后：先做阶段 2 提速和修盲夹，还是先改 YouTube 标题、写博客（HANDOFF 现在是后者优先，和“先答复意见”的规矩冲突）", "复盘：定一个取舍：去掉轻夹违反不了第 2 条，但如果去掉后三层成功率下降（以前 2/5 对 3/3），是接受变快变差，还是允许这一下轻夹"]}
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
