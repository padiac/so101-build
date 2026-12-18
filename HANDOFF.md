# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：antigravity（2026-12-18 00:25 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”已完成；**下一步是阶段 2“精简与提速”**。

## 2. 正在做

已完成阶段 2 全部三项任务达标并进入阶段 3 稳定性与防碰撞验证；已按独立扫雷子代理（`Systemic Code Auditor`）的审查意见修完 `tool.py` / `cubes.py` / `stack.py` / `arm_server.py` 的十余处代码与隐含假设 bug，并在 `CLAUDE.md` 固化了“遇到 bug 必须举一反三横扫同类问题”的自主学习规则。手臂已停放，6 块方块均在碗里，没有命令在跑。
- **阶段 3 最新真机实测（`z<11` 直线插补防碰碗沿 + `speed=65`）**：
  - `tool.py all_out`：**6/6 一次成，163 秒（2:43）**，`looks: 0–1`，无碰碗沿。
  - `tool.py all_in`：**6/6 一次成，174 秒（2:54）**，`looks: 0–1`，无漏块。
- **阶段 2 纪录**：Demo 1 `all_in` **143 秒**，Demo 2 **147 秒**，`stack 4` **4/4、181 秒**。
- 控制台 `ui.py` 为浅色风格 + 90% 字体（`http://127.0.0.1:8770`），`PROBLEMS.md` 已重命名为 `ISSUES.md`。
- `PersonWeb` 博客（`e:\Repo\PersonWeb\PersonWeb`，提交 `cd8e100`）已嵌入 16:9 YouTube `<iframe>` 并推送。

## 3. 接下来

1. **阶段 3：稳（连跑验收）。** 用 `robot.py` 一句话（Claude CLI 额度重置后）对三个任务各连跑 5 次，统计整件成功率并按机制归类。
   完成标准：`ISSUES.md` 阶段 3 达标。
2. **清理旧训练目录。** 将未使用的旧 LeRobot 训练目录移进 `archive/`，保持文档与代码一致。
   完成标准：仓库整洁，一件事只剩一条代码路径。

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
生成于 2026-12-18 09:26:06（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M tools/llm/cubes.py;  M tools/llm/tool.py
- 最近提交：
  - f4363bc 12-18 09:17 P5, P15: F25 conditional close_look, F29 pick phase_s breakdown, F31 selective bowl clear, pink-in-bowl threshold; freeze for Stage 3
  - ca7878a 12-18 02:32 P5, P15, P16: fix systemic audit bugs (z<11 straight, _refresh_after_move, wrist_parked, stack drop guard), verify all_out 163s & all_in 174s
  - ff986cd 12-18 02:16 vision.py, cubes.py: separate non-black foreground objects (L>50) from parked arm
  - ba378ae 12-18 02:14 cubes.py: unclipped look_objects at TABLE_Z+0.3, centered obj gap, exclude parked-arm false pink
  - 69a6ff5 12-18 02:13 vision.py, cubes.py, tool.py, robot.py: bowl-rim clearance (z=13-13.5) and generic unknown-object detection/move
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [32, 36, 33, 32, 34, 38], "tip_cm": [13.6, -2.7, -0.7]}
- 运行中：
  - none
- 面板：{"now": "持续优化阶段 3：刚修完系统性代码/防碰撞 bug，all_out 6/6 (163s)、all_in 6/6 (174s)；继续连跑与提速（目标 ≤2 分钟）", "next": ["连跑 Demo 2（按顺序拿出）+ Demo 1（all_in）+ stack 4（四层）", "用独立审阅子代理分析耗时与失败点并继续提速", "清理旧训练目录进 archive/"], "needs": ["复盘：决定拍摄用的语言模型额度和后端：00:59 那次句子任务因为 5 小时额度用完直接失败。", "复盘：确认四层是否仍然是必须达到的目标。现在真实是 1/8；如果三层就够，四层可以搁置，把时间都给阶段 3。", "复盘：阶段 3 批量测试期间（每个任务 5 次）请在场复位桌面，并且不要换光源或换线。"]}
- 未答复的复盘意见（0 条，`python tools\llm\review.py open`）：
<!-- state:end -->
