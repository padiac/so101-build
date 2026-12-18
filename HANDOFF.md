# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：antigravity（2026-12-18 00:25 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”与阶段 2“精简与提速”已完成；**当前处于阶段 3“稳（连跑验收与持续优化）”**。

## 2. 正在做

已在冻结提交 `5195ee6` 与 `a9709df` 上完成两轮 `robot.py` 一句话全任务实机验证，并通过独立审查 Sub-agent（`Adversarial Code Reviewer` & `Stage 3 Batch Reviewer`）逐条排查根因并修复：
- **`36753b4` / `5195ee6`（卡爪 & 粉色阈值修复）**：
  - 修复 `let_go()`（张开至 `max(28, held + 8)`）、`place()` 二次防卡检测、`arm_server.py:home()` 对 `10 < q[5] < 25.5` 不再关回 `1.0`、`tool.py` / `cubes.py` 全路径统一 `safe_home()`、`vision.py` 中性桌面基准与 `hover_z = z0 + 10.0`。
  - **`5195ee6` 批次实测**：Demo 2（`152 s`，4/4 一次成）、Demo 1（`203 s`，6/6 一次成）、`stack 4`（`509 s`，第 2 次 4 层站立；零卡爪）。
- **`8ab0fad`**：将未使用的旧 LeRobot 训练目录与脚本（116 个文件）归档至 `archive/lerobot/`。
- **`a9709df`（`stack 4` 对中 & `all_in` 开放）**：
  - 修复 `stack.py:grab()` 中 `aligned_tilt` 与 `centered_xy` 互斥导致偏心抓塌的 bug（34° 斜角一次抓正叠稳）；放宽桌面 `pink` 的 `min_sc=0.42`；在 `robot.py` 开放 `all_in` / `all_out`。
  - **`a9709df` 批次实测**：Demo 2（`333 s`，含拆 4 层塔）、Demo 1（`224 s`，`all_in` 一条指令 6/6 进碗）、`stack 4`（`323 s`，每层均一次确认稳立）。
  - 紧接着已修 `tool.py` 中 `pick_easiest(n)` 未计入 `covered` 隐藏方块导致 `stack 4` 只选 2 块的问题，以及 `all_in` / `all_out` 复用 `recent()` 省去重复 `look()`（~12 s）。

## 3. 接下来

1. **继续阶段 3 冻结连跑与提速：** 在当前修复提交上再跑完整 3 任务循环（Demo 2 -> Demo 1 `all_in` -> `stack 4`），观察 `all_in` 是否稳定压到 `<= 150 s` 以及 `stack 4` 是否自动选满 4 块一次成功。
2. **持续独立复盘：** 每轮跑完重建 `figures/ledger/attempts.sqlite`，用独立审查 sub-agent 核查失败与耗时瓶颈。

## 4. 等主人

- 定时任务“so101-independent-review”每 6 小时调用一次 Claude，会消耗额度。已告诉主人：额度紧时可以在桌面应用的“定时任务”里暂停。

## 5. 不要做

- 主人已明确要求继续把**叠四层（`stack 4`）**作为核心目标，不要再以“搁置四层”为由跳过。
- 不要假设“固定光源”或用“夹一下校准”来绕过视觉/对中问题。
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
生成于 2026-12-18 09:56:37（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M tools/llm/preflight.py;  M tools/llm/tool.py
- 最近提交：
  - c37d0ff 12-18 09:26 P15: fix look_wrist y_max=426 clipping huge 70k-px pink cube (420->472) and PowerShell at:x,y comma split
  - f4363bc 12-18 09:17 P5, P15: F25 conditional close_look, F29 pick phase_s breakdown, F31 selective bowl clear, pink-in-bowl threshold; freeze for Stage 3
  - ca7878a 12-18 02:32 P5, P15, P16: fix systemic audit bugs (z<11 straight, _refresh_after_move, wrist_parked, stack drop guard), verify all_out 163s & all_in 174s
  - ff986cd 12-18 02:16 vision.py, cubes.py: separate non-black foreground objects (L>50) from parked arm
  - ba378ae 12-18 02:14 cubes.py: unclipped look_objects at TABLE_Z+0.3, centered obj gap, exclude parked-arm false pink
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [32, 34, 30, 32, 36, 55], "tip_cm": [13.4, -2.7, -0.7]}
- 运行中：
  - none
- 面板：{"now": "持续优化阶段 3：刚修完系统性代码/防碰撞 bug，all_out 6/6 (163s)、all_in 6/6 (174s)；继续连跑与提速（目标 ≤2 分钟）", "next": ["连跑 Demo 2（按顺序拿出）+ Demo 1（all_in）+ stack 4（四层）", "用独立审阅子代理分析耗时与失败点并继续提速", "清理旧训练目录进 archive/"], "needs": ["复盘：决定拍摄用的语言模型额度和后端：00:59 那次句子任务因为 5 小时额度用完直接失败。", "复盘：确认四层是否仍然是必须达到的目标。现在真实是 1/8；如果三层就够，四层可以搁置，把时间都给阶段 3。", "复盘：阶段 3 批量测试期间（每个任务 5 次）请在场复位桌面，并且不要换光源或换线。"]}
- 未答复的复盘意见（0 条，`python tools\llm\review.py open`）：
<!-- state:end -->
