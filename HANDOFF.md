# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：claude-code（2026-12-18 21:13 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”与阶段 2“精简与提速”已完成；**当前处于阶段 3“稳（连跑验收与持续优化）”**。

## 2. 正在做

没有在做的任务，手臂停着。2026-12-18 深夜主人说“感觉你在瞎弄”，并选择**退回 Antigravity 最后那版**：`tools/llm` 已整个恢复到 `efec91e`。
- 撤下的是 `68f2399`、`5acd30a`、`62b814f`、`02ab687`（从空碗叠四层 7 次成 1 次，夹取变差，还加了小动作）。
- 退回后还没上机跑过。`efec91e` 叠四层也不稳：当天 13:34–20:09 约 30 次成 1 次；“全放进碗”12 次成 11 次。
- 没试过的“上方拍一张、一次下到底”在分支 `p18-one-descent`（已推到 GitHub），主人没选它。
- 一起撤下的还有 `arm_server.py` 重启时不卸力的保护：**手臂举着时不要重启服务，会掉下来。** 主人这台电脑上正在运行的服务进程还是撤下前启动的。
- 2026-12-18 深夜按主人要求，把仓库整理成换电脑、换 AI 也能看懂：README 重写（含“换一台新电脑”），加了 `requirements.txt`，旧 README 挪到 `docs/assembly-log.md`。只改了文档，没改控制代码。新电脑的步骤还没有在另一台电脑上真正走过一遍。

## 3. 接下来

1. 等主人说下一步做什么。没说之前不动手臂、不改叠塔代码。
   （在新电脑上接手：可以先做 README“换一台新电脑”里不动手臂的几步。第 7 节记的是主人原来那台电脑当时的状态。）

## 4. 等主人

- 定时任务“so101-independent-review”每 6 小时调用一次 Claude，会消耗额度。已告诉主人：额度紧时可以在桌面应用的“定时任务”里暂停。

## 5. 不要做

- **不要加小动作。** 失败了先找原因，不要在流程里再加一步去补。
- 退回后的代码里又有固定往外送 1 cm（`PUT_OUT`）和 1.5 mm 一步的“摸到了”判据，后者在空气里第 2 步就报摸到（已实测）。这是已知问题，主人没发话前不要自己去改。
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
生成于 2026-12-18 22:20:47（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M HANDOFF.md;  M ISSUES.md; M  tools/llm/arm_server.py; M  tools/llm/cubes.py; R  archive/llm/put_cycle.py -> tools/llm/put_cycle.py; M  tools/llm/stack.py; M  tools/llm/tool.py; M  tools/llm/vision.py
- 最近提交：
  - bcf8a08 12-18 22:12 handoff: P18 not steady yet; remove the added small moves next
  - 02ab687 12-18 22:05 P18: turn the jaws above a skewed cube, not around it; a miss never ends the run; take the arm's weight off before opening
  - 62b814f 12-18 21:52 P18: grab the cube by its middle and lower it to the true height; first clean four-high from an empty bowl (163 s)
  - 5acd30a 12-18 21:30 P18: the layer comes from counting hidden cubes, never from a close-up fit; keep a standing tower's levels on refresh; cleaner outlines over the bowl
  - 68f2399 12-18 21:23 P18, P21: measure how far out the cube sits in the fingers instead of a fixed 1 cm shift; judge a fall by size, not colour
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [33, 38, 35, 32, 35, 38], "tip_cm": [13.4, -2.5, -0.8]}
- 运行中：
  - none
- 面板：{"now": "停着：叠塔代码已退回 Antigravity 最后那版", "next": ["等主人定下一步"], "needs": []}
- 未答复的复盘意见（0 条，`python tools\llm\review.py open`）：
<!-- state:end -->
