# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：antigravity（2026-12-18 00:25 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”已完成；**下一步是阶段 2“精简与提速”**。

## 2. 正在做

已完成阶段 2 搬运提速（Demo 1 `all_in` **6/6、143 秒**，中位 **~18.7 秒/块**，`0–1` 次看；Demo 2 按顺序拿出 **6/6、147 秒**）、`stack 3` **3/3 一次成（213 秒）**、控制台 `ui.py` 改为浅色风格 + 90% 字体并重启、清理 `stack.py`/`cubes.py` 死代码，以及修复 `stack 4` 的 5 处问题（待夹爪电机从 `44 °C` 降至 `< 40 °C` 后实测 `stack 4`）。手臂已停放，没有命令在跑。
- 已完成的三段 demo 与公开播放列表 `SO-101 × Claude: Robot Arm Control Without Training`（顺序 1、2、3）：
  1. `https://youtu.be/6bsGU5G-VnQ`（Put All the Cubes in the Bowl）
  2. `https://youtu.be/ZC3wrjq8czQ`（Take the Cubes Out in Colour Order）
  3. `https://youtu.be/KLBxVvSpIFY`（Stack a Four-Cube Tower）
- `PersonWeb` 博客（`e:\Repo\PersonWeb\PersonWeb`，提交 `cd8e100`）已嵌入 16:9 YouTube `<iframe>` 并推送。
- 本轮新增修复（`stack.py` / `tool.py` / `arm_server.py` / `cubes.py` / `vision.py`）：
  - `arm_server.py` 放宽 `ik_fast`（`k=5, d<=4.0`）并精简兜底搜索，消除了边缘 53 秒卡顿；
  - `cubes.py` 仅对塔上/重抓触发 `close_look`，修复 `look_wrist` 边缘裁剪（`y_max<=420`、`y_min` 大轮廓豁免、`err<22`、`levels` 向下兼容）；
  - `stack.py` 第 4 层用 `put_lean>=30°` + `travel=z+4.2`、`touch<-0.25` 拒放、`grab()` 按 `0_before_close` 的 `cy` 居中微调、抓起后顺带 `look_top("bowl")` 检查塌塔；
  - `tool.py` 修复未移动底座时 `own_puts` 误记 `TOWER_HOME` 的 bug、仅清理阻挡塔位的方块、结尾 `look()` 实景核验。

## 3. 接下来

1. **等夹爪电机降温至 `< 40 °C` 后，实测 `tool.py stack 4`**（验证居中微调、底座实测坐标、防塌塔中止与 `put_lean>=30°`）。
   完成标准：`tool.py stack 4` 返回 `ok: true, layers: 4` 且结尾 `look()` 确认四层塔站立。
2. **用 `robot.py` 一句话连跑三任务验收**（Claude CLI 额度在 `01:20` 重置后可测）。
   完成标准：`ISSUES.md` 任务表全部达标，更新并推送。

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
生成于 2026-12-18 01:35:08（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M HANDOFF.md;  M ISSUES.md;  M tools/llm/arm_server.py;  M tools/llm/cubes.py;  M tools/llm/stack.py;  M tools/llm/tool.py;  M ui.py
- 最近提交：
  - 3e06b34 12-18 00:57 P5, P15: Stage 2 speedup (17-23s/cube, 0-1 looks), no blind close, pink wrist fix, ISSUES.md
  - aad9a5e 12-18 00:36 handoff: update PersonWeb commit hash (added YouTube thumbnails)
  - 47f43c6 12-18 00:34 handoff: YouTube playlist & PersonWeb blog posts done
  - 1d7bff9 12-18 00:23 handoff: YouTube renaming 1 of 3 done, playlist not yet created
  - 50301da 12-18 00:00 Handoff protocol between agents: living HANDOFF.md with fixed sections, generated machine state, and a check
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [34, 40, 38, 33, 36, 44], "tip_cm": [13.4, -2.5, -0.8]}
- 运行中：
  - none
- 面板：{"now": "阶段 2 提速与防盲夹改造完成并已实测（单块 18–24s，0–1 次看）；6 块全部在碗里；已重命名为 ISSUES.md", "next": ["用 robot.py 一句话实测三任务（六块进碗 ≤2.5m、按顺序拿出、碗里三层）", "清理 stack.build / take_down 等死代码与旧目录"], "needs": []}
- 未答复的复盘意见（0 条，`python tools\llm\review.py open`）：
<!-- state:end -->
