# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：claude-code（2026-12-18 21:13 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”与阶段 2“精简与提速”已完成；**当前处于阶段 3“稳（连跑验收与持续优化）”**。

## 2. 正在做

已完成阶段 3 核心缺陷系统性排查与修复（全部通过独立子 Agent 审计与实机验证），机械臂空闲时自动归位卸力（`torque_on: False`），`board.py` 与 `next_job.py` 已实现自动清理与确定性调度：
- **`P17`（`5908891`）散热与卸力**：归位到 `REST` 无夹持自动 `disable_torque()`，新增 `45 -> <40 °C` `cooling` 锁存与 `60 s` 空闲自动归位，`tool.py`/`robot.py` 退出必归位。实测连续运行 `18m` 后最高温仅 `39–41 °C`。
- **`P18`（`6961933` → `82741d8` → `a1c68a9` → `3adc6d0` → `21f7b9b` → `226e320`）叠塔偏移与视差**：`F41` 新拍 `3_opened`/`4_up` 配合 `Wrist Offset Analyst` 透视校正证实碗内每层短 `1.0–1.7 cm`，恢复碗内 `PUT_OUT = 1.0 cm`、先竖直抬升再撤回、检查 `z+0.9`/`tip_for` 可达性并放宽抬高层视差容限。**`226e320` 一次叠成 4 层（`204 s`，`red→blue→purple→green`），Demo 2 `151 s`（4/4），Demo 1 `all_in` `150 s`（6/6）**。
- **`P19`（`31f67d5`）**：`safe_home()` 在 `z > 4.0` 时不再半空丢块，改为先放回桌面再松手。
- **`P20`（`9494fca`）**：修复 `stack.py:145` 夹住后抬升 `z=6.57` 报 `out of reach`（连续 6 次崩溃），加倾角/高度回退后已彻底消除。
- **`P21`（`a546fac`）**：`put()` 复用 `3_opened` 帧检查 `in_fingers(color)` 防止跌落仍污染 `own_puts`，`centered_xy` 限幅 `<= 0.9 cm`。
- **流程与工具（`47c07d3`、`212fe98`、`8c74241`）**：新增机械调度器 `tools/llm/next_job.py`（`--no-snap` / `--strict`）；升级 `board.py:auto_clear_cube_needs()`；`review.py` 失败非零退出并上报警；`docs/next/3d-printed-props.md` 已存入 OpenSCAD 道具调研。

## 3. 接下来

1. **按 `next_job.py` 持续冻结验证 `a546fac`**：`stack 4` → `Demo 2` → `Demo 1`（`all_in`），记录 `n/k` 与中位耗时进 `ISSUES.md`；每次触发 `circuit_breaker` 必派独立审查 sub-agent。
2. **排查 `sprang` 过大（`1.1 cm`）与 `F42`（`move on` 支持 `src=bowl` 直接从碗内叠塔）**：消除叠塔前清碗耗时。
3. **继续推进 `NEXT.md`**：井字棋 3×3 凹槽底板 OpenSCAD 建模（`docs/next/3d-printed-props.md`）。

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
生成于 2026-12-18 21:13:08（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M HANDOFF.md
- 最近提交：
  - efec91e 12-18 20:05 Update HANDOFF.md with P17-P21, next_job.py, and 226e320/a546fac verified runs
  - a546fac 12-18 19:57 P21: check 3_opened wrist frame on release and clamp centered_xy to 0.9cm
  - 9494fca 12-18 19:49 P20: add fallback lean/height on post-grip lift at z=6.57 in stack.grab
  - e0570f9 12-18 19:29 P18: mark fixed after 226e320 first-try 4-layer tower (204s)
  - 226e320 12-18 19:25 P18: use tip_for in common_lean and widen elevated bowl parallax tolerance in collapse check
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [32, 33, 31, 31, 34, 34], "tip_cm": [28.1, 6.1, 10.5]}
- 运行中：
  - arm command running: {"pid": 28620, "cmd": "move blue table", "t": 1797657173.641949}
  - process: \.venv-win\Scripts\python.exe" -u robot.py "take all cubes out of the bowl in colour order (red, yellow, green, blue, purple, pink) and place them on the table"
  - process: \.venv-win\Scripts\python.exe" -u robot.py "take all cubes out of the bowl in colour order (red, yellow, green, blue, purple, pink) and place them on the table"
- 面板：{"now": "226e320 一次叠成 4 层（204 s，red→blue→purple→green），继续冻结连跑 Demo 2", "next": ["连跑 Demo 2（按顺序拿出）+ Demo 1（all_in）+ stack 4（四层）", "用独立审阅子代理分析耗时与失败点并继续提速", "清理旧训练目录进 archive/"], "needs": []}
- 未答复的复盘意见（0 条，`python tools\llm\review.py open`）：
<!-- state:end -->
