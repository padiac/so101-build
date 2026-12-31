# SO-101：一句话指挥机械臂

主人用平常的话下一句指令（“把方块都放进碗里”），大模型安排步骤，SO-101 机械臂自己做完。不训练策略：
大模型只负责看和决定，现成的技能负责夹和放。目标是**整件任务又快又稳**，能直接拍成演示。

场景：一台 SO-101 从臂、一个头顶相机、一个腕部相机、一只黑碗、六个 3.9 cm 的方块（红黄绿蓝紫粉）。
三个演示任务：六块全放进碗；按颜色顺序拿出来；在碗里叠四层。

## 先读什么（AI 接手也按这个顺序）

1. [CLAUDE.md](CLAUDE.md)：工作规矩，最重要的是主人对手臂动作的**七条硬规矩**。对所有 AI 都有效。
2. [HANDOFF.md](HANDOFF.md)：现在停在哪、接下来做什么、什么不能做。**它写着“等主人”时就等，不要自己动手臂。**
3. [ISSUES.md](ISSUES.md) 开头的路线图和任务表：哪些稳、哪些不稳，附数据。下面是每个问题的来龙去脉，用到再查。
4. [AGENTS.md](AGENTS.md) 和 [交接协议](docs/handoff-protocol.md)：几个 AI 轮流接手时怎么交接。

要做什么新任务看 [NEXT.md](NEXT.md)。其余的是历史，不用先读：[docs/assembly-log.md](docs/assembly-log.md)（2026 年 8 月起的装配和踩坑日志）。

## 仓库里有两套方法

| | 现在用的：大模型指挥 | 以前的：示范学习 |
|---|---|---|
| 做法 | 说一句话，大模型安排步骤，调用写好的技能 | 人带着主臂录示范，训练模型，模型自己动 |
| 代码 | `devices/`（硬件）、`tools/llm/`（其余） | [imitation/](imitation/README.md) |
| 入口 | `控制台.cmd`（`ui.py`）、`robot.py`、`bot.ps1` | `imitation\robot.ps1` |
| 状态 | 主线 | 停着，能用；以后要学叠衣服这类软东西时再拿出来 |

两套互不引用。共用的只有根目录这几个和 `tools/bringup/`：`lerobot_patch.py`（给 LeRobot 打的补丁）、`cams.py`（认相机）、
`health.py`（舵机体检）、`scan_motors.py`（扫电机）。LeRobot 是 `requirements.txt` 装进来的包，源码不在这里，也没有改过。

| 其他文件夹 | 放什么 |
|---|---|
| `tools/bringup/`、`tools/kinematics/` | 装机和查电机的小工具；手臂的几何计算 |
| `hardware/`、`optional/`、`urdf/` | 小车和打印件、电机校准备份；相机支架等可选件；手臂模型 |
| `docs/` | 设计、独立评审、调研、装配日志 |
| `survey/` | 9 月做的 LeRobot 生态调查 |
| `datasets/`、`policies/`、`figures/`、`logs/` | 数据、模型、照片、日志。**只在本机，不进 git** |

**保持干净的规矩：** 新东西取代了旧东西，当天就把旧的挪走或删掉；根目录只放现在用的入口和两套共用的文件。

## 一句话怎么变成动作

```
控制台.cmd → ui.py（网页 :8770）─┐
                                 ├→ robot.py "一句话"     先体检，再让 claude -p 安排步骤
命令行 ──────────────────────────┘        ↓ 只能调用
                                   bot.ps1 → tools/llm/tool.py    技能：look、move、grab、stack、all_in、all_out、spread、home
                                             ↓
                  （小车手臂）step.py 看一眼走一小步（AI 自己决定） · fit.py 从照片算块和坑差多少 · eyes.py 看桌上有什么、从哪儿夹，点哪儿拿、点哪儿放 · hand.py 手：夹、放、归位，只有一份 · cart_arm_skills.py 任务 · shapes.py 认形状盒
                  （原来桌面）cubes.py 夹和放 · stack.py 叠塔 · vision.py 认方块 · camgeom.py + cameras.json 像素换算成厘米
                                             ↓ HTTP :8765
                                   tools/llm/arm_server.py        唯一碰电机的程序：逆运动学、限位、限速、过热和堵转保护
```

| 想做什么 | 命令（在仓库根目录的 PowerShell 里） |
|---|---|
| 打开控制台（会顺带启动手臂服务） | 双击 `控制台.cmd` |
| 动手臂之前体检 | `.\.venv-win\Scripts\python.exe tools\llm\preflight.py` |
| 说一句话 | `.\.venv-win\Scripts\python.exe robot.py 把红色的放进碗里` |
| 单个技能 | `.\bot.ps1 look`、`.\bot.ps1 move red bowl`、`.\bot.ps1 all_in`、`.\bot.ps1 stack 4` |
| 归位 | `.\bot.ps1 home` |

坐标单位是厘米，以手臂底座为原点，x 朝前，y 朝左。碗心约在 (25.5, 7.8)。

## 分几层，加新东西改哪里

| 层 | 在哪 | 管什么 | 什么时候改 |
|---|---|---|---|
| 配置 | `robots/desk.json`、`robots/cart_arms.json`（小车：两条手臂、头、轮子） | 这台机器人有几条手臂、哪块板、电机编号、相机、轮子尺寸 | 换板子、量出实际尺寸 |
| 硬件 | `devices/` | 怎么跟电机和相机说话。`devices/xlerobot/` 是 XLeRobot 的原文件，不改；我们的不同写在 `cart.py` | 加一种新硬件 |
| 控制 | `tools/llm/arm_server.py`（手臂）、`cart_motion.py`（头和轮子） | 限速、限位、堵转、过热、急停。只有它碰电机 | 加保护 |
| 技能 | `tools/llm/tool.py`（方块）、`cart_skills.py`（小车） | 大模型能用的每个动作 | 教它做新事 |
| 安排步骤 | `robot.py` | 把一句话交给大模型 | 很少 |

一条手臂、小车、示范学习都在同一个分支里：区别只在配置，不要用分支区分。

**没有机器人也能试：** 加 `--fake`，电机和画面都是模拟的，不记进账本。

```powershell
.\.venv-win\Scripts\python.exe ui.py --robot=cart --fake
```

自动测试（约 1 分钟）：`.\.venv-win\Scripts\python.exe tests\test_cart.py`。改了 `devices/` 或 `arm_server.py` 就跑一遍。

## 会弄坏东西的几件事

- **主臂电源 5 V，从臂 12 V，插头一模一样。** 主臂插上 12 V，六个舵机当场烧毁。
- **不要重新标定电机。** 零点会变，相机换算和所有旧数据都作废。校准值按下一节恢复。
- 手臂举在空中时不要关掉或重启 `arm_server.py`，会掉下来。先 `home`。
- 电机到 45 °C 就停，凉到 40 °C 以下再动。
- 同一时间只能有一条命令在动手臂。

## 换一台新电脑

以下是在 Windows 11、Python 3.13 上用的配置。AI 可以照着做，遇到不同自己调整；带 ★ 的要人来做或确认。

1. **装环境。** `py -3.13 -m venv .venv-win`，再 `.\.venv-win\Scripts\python.exe -m pip install -r requirements.txt`。
   不训练就不需要显卡版 torch。`robot.py` 还需要装好 `claude` 命令行，★ 并由主人登录。
2. ★ **接线。** 从臂 12 V 电源、从臂 USB（要用数据线）、两个相机。平时不需要主臂。
3. **找串口。** 从臂驱动板的序列号是 `5B3E090575`（`python -m serial.tools.list_ports -v` 能看到）。
   程序按序列号找板子；换了板子就改 [robots/desk.json](robots/desk.json) 里的 `serial`。
4. **恢复电机校准。** 运行 `tools\bringup\restore_calibration.py`，它只读舵机里存的值，写到 LeRobot 的校准目录。
   备份在 [hardware/calibration](hardware/calibration)。如果报告 `DIFFERS`，先停下来查，不要用 `--force`。
5. ★ **认相机。** `cams.py list` 把每个编号的画面拼在 `logs/cams_contact_sheet.jpg` 里，用眼睛看哪个是头顶、哪个是腕部，再
   `cams.py set --top N --wrist M`。这会生成 `camera_map.json` 和 `camera_refs/`（都不进 git）。
   编号以这个文件为准，文档里出现的具体编号不要信。笔记本自带的摄像头可能让自动识别认不出，这时以 `set` 的结果为准。
6. **确认相机没被挪过。** `tools/llm/cameras.json` 记的是两个相机相对手臂的位置，只要手臂、桌子和相机架没动过就能直接用。
   检查办法：方块摆到几个位置，`.\bot.ps1 look` 报的坐标和尺子量的对比。差到 1 cm 左右，先看头顶相机是不是被碰歪了，
   再考虑重新标定（`tools/llm/calib_top.py`、`fit_top.py`、`fit_wrist.py`）。
7. **第一次动。** 体检通过、桌上没有杂物，先 `.\bot.ps1 look`，再 `.\bot.ps1 move red bowl`，★ 主人在旁边看着。

**git 里没有的：** 照片、录像、抓取记录（`figures/`）、日志、数据集和训练好的模型，因为里面有房间画面。没有它们手臂照样能用，
只是历史从零开始记；文档里引用的照片路径和 run 编号在新电脑上打不开。要保留历史，就把旧电脑的 `figures/ledger/`
（或 `D:\so101-backup\ledger`）拷过来。
