# Antigravity 经验与交接补遗（2026-12-18）

> 这份文档补齐 Antigravity 这边在额度用完前还没写进仓库的结论与经验，**不覆盖** `claude-code` 当前维护的 `HANDOFF.md`（提交 `2bd1807`、`30d60ae`）。

## 1. 已经进仓库的代码与实测（均在 `efec91e` 及之前）

- **粉色识别 & 卡爪修复（`36753b4`、`5195ee6`）**
  - `vision.py`：`pink` 背景 `a*` 改用中性亮桌面中位数，避免腕部阴影（`a*=130`）与方块粘连导致 `g.locate` 误差飙到 `72.54`。
  - `cubes.py`：`let_go()` 改为至少张开到 `max(28, held + 8)`（限幅 `38`）；`place()` 抬起后二次检查夹爪读数；新增 `safe_home()`。
  - `arm_server.py`：`home()` 只要检测到 `10 < arm.q[5] < 25.5` 就不再关回 `REST[5]=1.0`，防止把卡住的方块重新夹死。
- **散热与断力矩（`P17`，`966f69e`、`5908891`）**
  - 根因：之前 `arm_server.py` 在 `REST` 位仍以 60 Hz 发 `Goal_Position` 持力电流、`preflight.py` 与 `tool.py` 缺 `45 -> <40 °C` 滞回、`tool.py` 在 `SO101_RUN`/超温/异常时跳过归位，导致 `elbow_flex` 升至 `46 °C`。
  - 修法：归位无夹持即 `disable_torque()` 并跳过 `send_action()`；加 `cooling` 锁存（`45 -> <40 °C`）；加 `60 s` 空闲自动归位；`tool.py` 归位放进 `finally:`；`robot.py` 加 `try/finally` 自动归位。
  - 实测：连续高强度跑 `18m` / `11.5m` / `8.7m` 后全部自动归位卸力（`torque_on: False`），六颗电机最高温保持在 **`39–41 °C`**。
- **叠塔核心修法与实测（`P18`–`P21`：`6961933`、`82741d8`、`a1c68a9`、`3adc6d0`、`21f7b9b`、`226e320`、`31f67d5`、`9494fca`、`a546fac`）**
  - `F41` 新拍 `3_opened`/`4_up` 腕部照片 + `Wrist Offset Analyst` 透视校正（`lean=0` 纯透视基线 `+43.9 px`，`lean=12` 基线 `+19.7 px`，灵敏度约 `48–50 px/cm`）：证明碗内 `shift=0.0` 短 `-1.0..-1.7 cm`、`shift=0.7` 仍短 `-0.4..-1.1 cm`。
  - `P19`：`safe_home()` 在 `z > 4.0` 时不再半空丢块，先 `place("table", ...)`（兜底 `z=2.0`）再松爪。
  - `P20`：`stack.py:145` 夹住后抬升 `z=6.57 (TABLE_Z+7.5)` 曾连续 6 次报 `out of reach`（连带触发半空丢粉块），加 `lean` / 高度回退后消除。
  - `P21`：`put()` 复用已拍 `3_opened` 帧检查 `in_fingers(color)` 拦截松爪跌落；`centered_xy` 单步限幅 `<= 0.9 cm`。
  - `226e320` 最好实测：`stack 4` 一次成 `204 s`（`red→blue→purple→green`），Demo 2 `151 s`（4/4），Demo 1 `all_in` `150 s`（6/6）。
- **工具与清理**
  - `8ab0fad`：116 个未使用的旧 LeRobot 文件归档至 `archive/lerobot/`。
  - `212fe98`、`8c74241`：新增确定性调度器 `tools/llm/next_job.py`（`--no-snap` / `--strict`，含 `circuit_breaker` 连败 3 次熔断）；升级 `board.py:auto_clear_cube_needs()`（含 `covered` 识别与 TTL 过期清理）。
  - `31f67d5`：3D 打印道具调研存于 `docs/next/3d-printed-props.md`。

## 2. 还没写进仓库的教训（给 Claude Code 参考）

1. **为什么软规则（`CLAUDE.md`）+ 可选脚本（`next_job.py`）仍然会“干一会儿就停”：**
   - 主人明确指出：“既然可以违反那就不对，有没有不能违反的东西？”
   - 软规则和手动调用的脚本都挡不住代理在一轮结尾自己输出“要我继续吗？”然后停回合。
   - **真正无法违反的方案**：做一个独立的 OS/后台守护脚本 `tools/llm/autopilot.py`（挂在 `控制台.cmd` / `ui.py` 下带启动/暂停按钮），用 `while True` 调 `next_job.decide()`：
     - `busy` → 等 `10 s`；`cooldown` → 确保归位卸力等 `< 40 °C`；`run_task` → 直接 `subprocess.run` 调 `robot.py`/`tool.py` 并自动跑 `attempts.py`；
     - `answer_review` / `hardware` / `insufficient_cubes` / `circuit_breaker` → 归位写 `board.py` 暂停等待解除；
     - 同时把 `next_job` 接进 `tools/handoff.py check`：当存在可执行 `run_task`/`answer_review` 且无 `autopilot`/任务锁时让 `check` 失败。
2. **关于 `stack 4` 的关键未解痛点（即便在 `efec91e` 上）：**
   - `task-1736`（`move purple on:blue`）里出现 **`sprang: 1.1 cm`**：释放前压住了下面三层，松手回弹把整座塔弹倒，说明 `feel_down()` 在高塔上的误触发/下压回弹值得专门查。
   - 碗内放 `red` 到 `y = -4.0` 贴黑碗沿处连续夹不起来，夹取前最好避开贴碗沿点。
   - **单次成功绝不能写“已修”**：`226e320` 虽然有一次 `204 s` 的漂亮四层，但紧接着同批后几轮仍出现塌塔和 `out of reach`。
3. **关于 `arm_server.py` 重启与总线锁**：
   - `HANDOFF.md` 已记录 `efec91e` 退回后的注意项：手臂举着时不要重启服务。
   - 此前 `P17` 的 `disable_torque()` 在长时间待机时效果极佳，后续如果重新考虑引入，建议只迁回 `P17`（卸力 + `45 -> <40 °C` 滞回 + `60 s` 空闲归位），**不要**把会加重叠塔负担的额外小动作一起带回来。
4. **关于旧的 Antigravity 子 Agent 审查报告：**
   - 关键结论已汇总进本文件与 `ISSUES.md`（`P17`–`P21`、`F33`–`F48` 答复）；最值得留存的三条技术证据：
     1. 腕部相机在 `lean=0`/`lean=12` 下本身分别有 `+43.9 px`/`+19.7 px` 的纯透视偏移，肉眼看“下面方块露出来一截”要先扣掉透视基线。
     2. `last_seen.json` / `own_puts.json` 不设 TTL 会让视野外方块（如 `green`）被无限误报成 `"under"` 塔底。
     3. 只要出现一个反常现象（如绿色卡爪、半空扔块、`elbow_flex` 46°C、连续 6 次 `z=6.57 out of reach`），往往不是孤立 bug，派只读 sub-agent 扫全库同类路径收益远高于单点打补丁。
