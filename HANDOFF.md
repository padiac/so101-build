# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：claude-code（2026-12-18 21:13 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”与阶段 2“精简与提速”已完成；**当前处于阶段 3“稳（连跑验收与持续优化）”**。

## 2. 正在做

2026-12-22 手臂接回主人这台电脑，换了六个没有问号的 3.9 cm 方块（红、棕、黄、绿、蓝、肉）。主人说“你自己弄，不要来烦我”，可以自己动手臂、改代码。
- 做完：新颜色和尺寸（`ec298b7`）；顶上相机重新校准（P6）；先拿容易的；拨一下（P9，还没证明有用）；三种假成功（P21）。
- 正在做：E1 验收。代码冻结，`all_in`、`all_out` 各连跑 5 次，中途不改。
- 手臂举着时不要重启手臂服务，会掉下来。

## 3. 接下来

1. E1 跑完，结果写进 `NEXT.md` 和 `ISSUES.md`，修最常见的那种失败。
2. P9：点名拿最挤的那块，做 10 次。
3. 叠塔：新方块更大，从三层开始。

## 4. 等主人

- 没有。打印和采购的事见 `hardware/xlerobot/`。

## 5. 不要做

- **不要加小动作。** 失败了先找原因，不要在流程里再加一步去补。
- 退回后的代码里又有固定往外送 1 cm（`PUT_OUT`）和 1.5 mm 一步的“摸到了”判据，后者在空气里第 2 步就报摸到（已实测）。这是已知问题，主人没发话前不要自己去改。
- 不要成了一次就写“已修”。
- 方块夹偏 0.4–0.5 cm 时松手会弹飞；凑近看的拟合不能用来改层数；贴着碗的方块夹不了。细节见 `ISSUES.md` P18。
- 主人已明确要求继续把**叠四层（`stack 4`）**作为核心目标，不要再以“搁置四层”为由跳过。
- 不要假设“固定光源”或用“夹一下校准”来绕过视觉/对中问题。
- 不要让软规则或可选脚本独自维持连续运行：需要机械强制不停时，应把 `next_job.decide()` 放进独立守护进程（如 `autopilot.py`），并接入 `handoff.py check`；单次成功绝不能写“已修”。
- 遇到异常（如卡爪、半空丢块、过热、连续 `out of reach`），先判断是否系统性问题并派只读 sub-agent 扫全库，不要只补单点。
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
- Antigravity 期间的关键实测经验（已并入 `efec91e` 及 git 历史，供排查参考）：
  - `P17`（`5908891`）在归位无夹持时 `disable_torque()` + `45→<40 °C` 滞回 + `60 s` 空闲归位，连续跑 `18m` 电机最高仅 `39–41 °C`。
  - 腕部相机在 `lean=0`/`lean=12` 下自带 `+43.9 px`/`+19.7 px` 纯透视偏移（约 `48–50 px/cm`），判断“下面方块露出”须先扣透视基线。
  - 高塔松爪曾出现 `sprang: 1.1 cm` 下压回弹弹倒整塔；贴碗沿（`y = -4.0`）方块难夹；`last_seen.json`/`own_puts.json` 须设 TTL 防误报 `"under"`。
  - 3D 打印道具调研见 `docs/next/3d-printed-props.md`。

## 7. 机器状态

<!-- state:begin (tools/handoff.py) -->
生成于 2026-12-22 19:31:32（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M HANDOFF.md;  M ISSUES.md;  M tools/llm/attempts.py;  M tools/llm/calib_top.py;  M tools/llm/cameras.json;  M tools/llm/cubes.py;  M tools/llm/stack.py;  M tools/llm/tool.py;  M tools/llm/vision.py
- 最近提交：
  - ec298b7 12-22 18:31 New 3.9 cm cubes: six new colours, sizes from cameras.json, one palette file
  - c7037f1 12-22 09:15 scout: nothing worth proposing
  - 2692194 12-22 08:12 review: daily judge 2026-12-22
  - f38075f 12-21 08:12 review: daily judge 2026-12-21
  - e3b4937 12-20 22:45 handoff: merge Antigravity lessons into HANDOFF.md and remove separate supplement
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [32, 38, 35, 31, 33, 40], "tip_cm": [13.4, -2.6, -0.7]}
- 运行中：
  - none
- 面板：{"now": "整轮测试：全部放进碗，再全部拿出来", "next": ["用照片测六个都认对", "全放进碗、全拿出来各跑几次"], "needs": ["复盘：对 E1 回一个“做”。F49、F50 都卡在它上面：用 efec91e 不改代码，all_in、all_out 各连跑 5 次，大约 30–45 分钟手臂时间。跑完就知道哪一项能随时拍，F50 那 50 次“wrist not found”失败也能拿到冻结版本下的新照片。", "复盘：定一下叠四层下一步走哪条，还是先放着：分支 p18-one-descent（上方拍一张、一次下到底）一次都没上机。另一条是 P2 的侧放，人遥操作已经叠成过 6 层。如果 E1 之后不打算碰叠四层，就明说“搁置”，免得 agent 又回去调偏移。"]}
- 没关掉的评估意见（2 条，`python tools\llm\review.py open`）：
  - F49 [open] 没有冻结的验收：每次运行之间都在改代码，成功率说不清
  - F50 [open] 腕部相机没认出方块时，抓取失败率是 42%
<!-- state:end -->
