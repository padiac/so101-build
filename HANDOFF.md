# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：antigravity（2026-12-18 00:25 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”已完成；**下一步是阶段 2“精简与提速”**。

## 2. 正在做

已完成阶段 2 全部三项核心任务真机提速与稳定性验证，手臂已停放，四层塔站立在碗里，没有命令在跑：
- **Demo 1（6 块全进碗 `all_in`）**：**6/6，143 秒（2:23）**，中位 ~18.7 秒/块，0–1 次看（达标 ≤ 2.5 分钟，原 5:21）。
- **Demo 2（按 红、黄、蓝、绿、紫、粉 顺序拿出）**：**6/6，147 秒（2:27）**，17–23 秒/块，0–1 次看（原 4:37）。
- **Demo 3（碗里叠四层 `stack 4`）**：**4/4，181 秒（3:01）**，0–2 次看，结尾 `look.jpg` 实景确认 `purple→red→green→blue` 四层站立（原 7:34）。
- 控制台 `ui.py` 已改为浅色风格 + 90% 字体并重启在 `http://127.0.0.1:8770`，`PROBLEMS.md` 已重命名为 `ISSUES.md`。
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
生成于 2026-12-18 02:00:12（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 0；未提交改动：M robot.py;  M ui.py
- 最近提交：
  - 17d2065 12-18 01:46 P5, P16: stack 4 verified 4/4 in 181s (2.5x faster), Stage 2 complete
  - c72b1a2 12-18 01:41 P16: exact 2D (cx, cy) wrist-camera centering in grab() before closing
  - 5311094 12-18 01:36 P16: keep grab & place lean equal (cube level with ground), use travel_lean only for high transit
  - 8ae64d2 12-18 01:35 P5, P15, P16: Demo 1 143s, Demo 2 147s, light UI 90%, stack 4 centering & collapse guards
  - 3e06b34 12-18 00:57 P5, P15: Stage 2 speedup (17-23s/cube, 0-1 looks), no blind close, pink wrist fix, ISSUES.md
- 手臂：{"server": "up", "frozen": false, "event": "", "temp": [34, 36, 34, 34, 37, 39], "tip_cm": [21.5, -4.2, 12.9]}
- 运行中：
  - arm command running: {"pid": 13340, "cmd": "move yellow bowl", "t": 1797588006.2895079}
  - console job: 黄色 → 碗里 (7 s)
- 面板：{"now": "阶段 2 全部达标：all_in 6/6 (143s)、Demo2 6/6 (147s)、stack 4 4/4 (181s)", "next": ["阶段 3：用 robot.py 一句话三任务各连跑 5 次验收", "清理旧训练目录进 archive/"], "needs": []}
- 未答复的复盘意见（0 条，`python tools\llm\review.py open`）：
<!-- state:end -->
