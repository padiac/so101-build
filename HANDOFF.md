# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：antigravity（2026-12-18 00:25 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”已完成；**下一步是阶段 2“精简与提速”**。

## 2. 正在做

已完成全部 24 条复盘意见答复、`PROBLEMS.md` 重命名为 `ISSUES.md`（GitHub Issues 风格），以及阶段 2 提速与防盲夹核心代码改造并实测；手臂已停放，6 块方块均在碗里，没有命令在跑。
- 已完成的三段 demo 与公开播放列表 `SO-101 × Claude: Robot Arm Control Without Training`（顺序 1、2、3）：
  1. 「把桌上所有方块都放进碗里」6/6，5:21：`SO-101 + Claude: Put All the Cubes in the Bowl | One Sentence, No Training`（`https://youtu.be/6bsGU5G-VnQ`）
  2. 「按 红、黄、蓝、绿、紫、粉 的顺序，把方块一块一块从碗里拿到桌上」6/6 一次成，4:37：`SO-101 + Claude: Take the Cubes Out in Colour Order | One Sentence, No Training`（`https://youtu.be/ZC3wrjq8czQ`）
  3. 「在碗里随便叠四个方块」一条 `stack 4`，四层（下到上红、绿、蓝、紫），7:34：`SO-101 + Claude: Stack a Four-Cube Tower | One Sentence, No Training`（`https://youtu.be/KLBxVvSpIFY`），照片 `figures/llm/demo3_tower4_1217_retake.jpg`（figures 不进 git）。
- `PersonWeb` 博客（`e:\Repo\PersonWeb\PersonWeb`，最新提交 `cd8e100`）已在三篇机器人文章里嵌入 16:9 可直接播放的 YouTube `<iframe>` 并推送。
- 阶段 2 核心改造与真机实测（`P5`、`P15`）：
  - `arm_server.py` 停放时跳过 `home()`；`tool.py` 去掉 `staging`、每步间的 `ready`/`home`/全盘重看，改为放置后局部刷新无遮挡半区（`_refresh_after_move`，并保留 `covered`）且单条指令在 `SO101_RUN` 内不归位；`stack.py` 去掉轻夹校准 `centre()` 与放后悬停复核并加入 `tilt>8°` 对齐；`cubes.py` 禁止 `close=True` 且腕部未找到时盲夹，并修复 `look_wrist`（`y<=420`、`levels` 向下兼容、`err<22`）及 `vision.py` 粉色背景取第 25 百分位；`attempts.py` 新增 `looks` 与 `phase_s` 列。
  - 真机 `all_in` 实测：单块 `total_s` 降至 **17.3–22.8 s**（`looks`: 0–1），`pink` 单测一次进碗。

## 3. 接下来

1. **用 `robot.py` 一句话重跑三任务，补全阶段 2 整件验收数据。**
   - 「把桌上所有方块都放进碗里」（目标 ≤ 2.5 分钟）；
   - 「按 红、黄、蓝、绿、紫、粉 的顺序，把方块一块一块从碗里拿到桌上」；
   - 「在碗里叠三个方块」（验证去掉轻夹 + `tilt>8°` 对齐后的三层成功率）。
   完成标准：`figures/ledger/attempts.sqlite` 与 `ISSUES.md` 任务表更新达标。
2. **清理仓库死代码与旧目录。** 删掉 `stack.py` 中未用的旧 `build()` / `take_down()` / `parked_view()`、`cubes.py` 中旧 `run()`、死脚本，旧训练目录移进 `archive/`；重启一次 `ui.py` 使 `Issues（ISSUES.md）` 与新按钮生效。
   完成标准：一件事只剩一条代码路径，文档和代码一致。

## 4. 等主人

- 定时任务“so101-independent-review”每 6 小时调用一次 Claude，会消耗额度。已告诉主人：额度紧时可以在桌面应用的“定时任务”里暂停。

## 5. 不要做

- 不要再追四层的成功率（P13 已搁置，理由见 `ISSUES.md`）。四层以后要换做法（侧放，或把底座垫高），不要调参数。
- 不要给抓放流程加任何没有数据证明值得的步骤。
- 不要让测试和演示走两条不同的代码路径。叠塔只用 `tool.py stack`，`tower_trials.py` 也调它。
- 不要在复盘意见没回答完之前开新工作。

## 6. 本次决定与主人新规矩

- 主人对手臂动作的七条硬规矩已写进 `CLAUDE.md`，例如「At most two looks per cube」→ `CLAUDE.md`、「Hide latency」→ `CLAUDE.md`。
- 「An independent reviewer judges the work, not you」→ `CLAUDE.md`，实现在 `tools/llm/review.py` 和 `tools/llm/reviewer.md`。
- 「Test what you demo: one code path per job」→ `CLAUDE.md`。
- 路线图写了时间目标：「缺了“时间”这一列」→ `ISSUES.md`。
- 交接协议：「The repository is the only shared memory」→ `docs/handoff-protocol.md`。
- 回复主人用中文；“提交”就是 commit 加 push；怀疑硬件坏了，先看被丢弃的画面和日志，确认是硬件再请主人修。这几条写在 `AGENTS.md`。
- 2026-12-18 主人明确否决“固定光源”方向（驳回 `F4`/`F23`），且明确去掉“轻夹”校准（`CLAUDE.md` 第二条）；并将问题清单重命名为 GitHub Issues 风格的 `ISSUES.md`。

## 7. 机器状态

<!-- state:begin (tools/handoff.py) -->
生成于 2026-12-18 00:57:06（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M AGENTS.md;  M CLAUDE.md;  M HANDOFF.md; RM PROBLEMS.md -> ISSUES.md;  M NEXT.md;  M tools/llm/arm_server.py;  M tools/llm/attempts.py;  M tools/llm/board.py;  M tools/llm/clip.py;  M tools/llm/cubes.py;  M tools/llm/reflect.py;  M tools/llm/retention.py;  M tools/llm/review.py;  M tools/llm/reviewer.md;  M tools/llm/stack.py;  M tools/llm/tool.py;  M tools/llm/vision.py;  M ui.py
- 最近提交：
  - aad9a5e 12-18 00:36 handoff: update PersonWeb commit hash (added YouTube thumbnails)
  - 47f43c6 12-18 00:34 handoff: YouTube playlist & PersonWeb blog posts done
  - 1d7bff9 12-18 00:23 handoff: YouTube renaming 1 of 3 done, playlist not yet created
  - 50301da 12-18 00:00 Handoff protocol between agents: living HANDOFF.md with fixed sections, generated machine state, and a check
  - becfd29 12-17 23:58 Handoff for the next agent; AGENTS.md points to the rules
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [34, 37, 35, 34, 36, 38], "tip_cm": [13.4, -2.5, -0.8]}
- 运行中：
  - none
- 面板：{"now": "阶段 2 提速与防盲夹改造完成并已实测（单块 18–24s，0–1 次看）；6 块全部在碗里；已重命名为 ISSUES.md", "next": ["用 robot.py 一句话实测三任务（六块进碗 ≤2.5m、按顺序拿出、碗里三层）", "清理 stack.build / take_down 等死代码与旧目录"], "needs": []}
- 未答复的复盘意见（0 条，`python tools\llm\review.py open`）：
<!-- state:end -->
