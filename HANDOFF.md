# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：claude-code（2026-12-18 21:13 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”与阶段 2“精简与提速”已完成；**当前处于阶段 3“稳（连跑验收与持续优化）”**。

## 2. 正在做

没有在做的任务，手臂停着。2026-12-18 深夜主人说“感觉你在瞎弄”，并选择**退回 Antigravity 最后那版**：`tools/llm` 已整个恢复到 `efec91e`。
- 撤下的是 `68f2399`、`5acd30a`、`62b814f`、`02ab687`（从空碗叠四层 7 次成 1 次，夹取变差，还加了小动作）。
- 退回后还没上机跑过。`efec91e` 叠四层只跑过 4 次，0 成（同一下午几个版本合计约 30 次成 1 次）；“全放进碗”12 次成 11 次。
- 没试过的“上方拍一张、一次下到底”在分支 `p18-one-descent`（已推到 GitHub），主人没选它。
- 一起撤下的还有 `arm_server.py` 重启时不卸力的保护：**手臂举着时不要重启服务，会掉下来。** 主人这台电脑上正在运行的服务进程还是撤下前启动的。
- 2026-12-18 深夜按主人要求，把仓库整理成换电脑、换 AI 也能看懂：README 重写（含“换一台新电脑”），加了 `requirements.txt`，旧 README 挪到 `docs/assembly-log.md`。只改了文档，没改控制代码。新电脑的步骤还没有在另一台电脑上真正走过一遍。

## 3. 接下来

1. 等主人在 `NEXT.md` 的提案表里选（E1–E4）。没说之前不动手臂、不改叠塔代码。主人说的话用 `review.py decide E? "..."` 记进去。
   也在等主人回答：要不要删掉“看不全就到处找方块”的动作（`cubes.scan`，开头和叠完都会触发）。
   （在新电脑上接手：可以先做 README“换一台新电脑”里不动手臂的几步。第 7 节记的是主人原来那台电脑当时的状态。）

## 4. 等主人

- 选 `NEXT.md` 里的提案；回答上面“到处找方块”要不要删。
- 2026-12-19 起换了复盘办法：每天一次评估（只有它能关意见），每周两次探路（带回一个有实际用处的提案）。
  两个定时任务都在主人原来那台电脑上，应用开着才会跑；手臂接在别的电脑上时，那边的抓取记录这里看不到。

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
生成于 2026-12-18 23:57:15（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 1；未提交改动：无
- 最近提交：
  - 9397efa 12-18 23:57 Iteration: a daily judge that alone closes findings, a scout that looks outside twice a week, proposals the owner picks in NEXT.md
  - 402bc61 12-18 22:29 handoff: repository readied for another PC or agent
  - 1dd176a 12-18 22:29 docs: a README that says what this is, how it works and how to set up a new PC; requirements.txt; old README becomes docs/assembly-log.md
  - c04ee62 12-18 22:20 P18: record the return to efec91e (the code itself went back in 96a539e)
  - 96a539e 12-18 22:20 handoff: back on efec91e, arm idle, waiting for the owner
- 手臂：{"server": "up", "frozen": true, "event": "bus lost: Failed to sync read 'Present_Temperature' on ids=[1, 2, 3, 4, 5, 6] after 4 tries. [TxRxResult] Port is in use!", "temp": [32, 35, 33, 32, 35, 36], "tip_cm": [13.4, -2.5, -0.8]}
- 运行中：
  - none
- 面板：{"now": "停着：叠塔代码已退回 Antigravity 最后那版", "next": ["等主人定下一步"], "needs": ["复盘：对 E1 回“做”，同时说清楚：E1 跑完之前，叠四层不再改代码。现在的 efec91e 叠四层只跑过 4 次、0 成，再调下去还是今晚这个结果", "复盘：定下叠四层接下来走哪条路，或者先放一放：一是 E4，每放一层让大模型看一眼再决定；二是 P2 侧着放；三是暂时只追三层（12-17 三层 20 次成 18 次）。这三条都不是调参数，只有您能定"]}
- 没关掉的评估意见（2 条，`python tools\llm\review.py open`）：
  - F49 [open] 没有冻结的验收：每次运行之间都在改代码，成功率说不清
  - F50 [open] 腕部相机没认出方块时，抓取失败率是 42%
<!-- state:end -->
