# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：claude-code（2026-12-18 21:13 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”与阶段 2“精简与提速”已完成；**当前处于阶段 3“稳（连跑验收与持续优化）”**。

## 2. 正在做

叠四层（P18），**还没做稳**。2026-12-18 晚从空碗完整叠：`62b814f` 前后 5 次成 1 次（163 秒），`02ab687` 2 次成 0 次，都停在第二层没夹住。
- **主人当场指出两点，都属实**：夹得比以前偏；我又加了小动作，违反 `CLAUDE.md` 的动作规矩。
- 该删的小动作（都在 `tools/llm/stack.py`）：`grab()` 里合拢前在方块旁边反复对正的循环、大角度时抬起再转；`feel_down()` 一步步往下探；`put()` 里松手前抬起、挪正、再放下（`held_off` / `shifted`）。
- 代码停在 `02ab687`，可以运行，但夹取比 `efec91e` 差。

## 3. 接下来

1. **删掉上面那些小动作。** 夹：下去的路上拍一张（约 z+7），按它直接对准、一次下到底、合拢、抬起。放：一次下到模型高度、松手、抬起。完成标准：每块只有一次下降，没有中途停和挪。
2. **用同一份代码连跑 5 次空碗叠四层。** 成 3 次以上继续；不到 3 次就停下来，把别的做法（先用三层、换放法）摆给主人选。
3. 另外两个任务（全放进碗、按颜色拿出来）各连跑 5 次，记进 `ISSUES.md` 的任务表。

## 4. 等主人

- 定时任务“so101-independent-review”每 6 小时调用一次 Claude，会消耗额度。已告诉主人：额度紧时可以在桌面应用的“定时任务”里暂停。

## 5. 不要做

- **不要加小动作。** 失败了先找原因，不要在流程里再加一步去补。
- 不要恢复固定往外送 1 cm（`PUT_OUT`），也不要恢复 1.5 mm 一步的“摸到了”判据：它在空气里第 2 步就报摸到（已实测）。
- 不要成了一次就写“已修”。
- 方块夹偏 0.4–0.5 cm 时松手会弹飞；凑近看的拟合不能用来改层数；贴着碗的方块夹不了。细节见 `ISSUES.md` P18。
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
生成于 2026-12-18 22:12:56（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M HANDOFF.md
- 最近提交：
  - 02ab687 12-18 22:05 P18: turn the jaws above a skewed cube, not around it; a miss never ends the run; take the arm's weight off before opening
  - 62b814f 12-18 21:52 P18: grab the cube by its middle and lower it to the true height; first clean four-high from an empty bowl (163 s)
  - 5acd30a 12-18 21:30 P18: the layer comes from counting hidden cubes, never from a close-up fit; keep a standing tower's levels on refresh; cleaner outlines over the bowl
  - 68f2399 12-18 21:23 P18, P21: measure how far out the cube sits in the fingers instead of a fixed 1 cm shift; judge a fall by size, not colour
  - efec91e 12-18 20:05 Update HANDOFF.md with P17-P21, next_job.py, and 226e320/a546fac verified runs
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [33, 41, 38, 32, 35, 42], "tip_cm": [13.4, -2.5, -0.7]}
- 运行中：
  - none
- 面板：{"now": "暂停：叠四层还没稳；下一步删掉多余的小动作", "next": ["夹和放都改成一次到位", "同一份代码连跑 5 次叠四层"], "needs": []}
- 未答复的复盘意见（0 条，`python tools\llm\review.py open`）：
<!-- state:end -->
