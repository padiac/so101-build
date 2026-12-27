# 示范学习（以前的那套方法）

人带着主臂录示范 → 在 WSL 里训练 → 模型自己控制从臂。2026 年 8 月到 11 月用的是这套，现在停着；
主线是大模型指挥（见 [根目录的说明](../README.md)）。以后要学叠衣服这类软东西时，从这里接着用。

**所有命令都在仓库根目录跑**，入口只有一个：

| 想做什么 | 命令 |
|---|---|
| 看板子连上没有 | `.\imitation\robot.ps1 ports` |
| 用主臂带着从臂动 | `.\imitation\robot.ps1 teleop` |
| 录示范（一直循环，一条接一条） | `.\imitation\robot.ps1 record -Name 数据集名 -Task "英文指令"` |
| 一条条看录像，标出坏的（不用接手臂） | `.\imitation\robot.ps1 review -Name 数据集名` |
| 训练（在 WSL 里跑） | `imitation/training/train_*.sh`，进度用 `.\imitation\robot.ps1 progress` |
| 让训练好的模型动手臂 | `.\imitation\robot.ps1 eval -Policy policies\模型名` |
| 有哪些模型 | `.\.venv-win\Scripts\python.exe imitation\tools\policy\list_models.py` |

| 文件 | 是什么 |
|---|---|
| [MODELS.md](MODELS.md) | 每份数据、每个模型的记录和结论，先看开头的总清单 |
| `record_win.py`、`teleop_win.py`、`rollout_win.py` | 录、带动、跑模型。都是先打补丁再调用 LeRobot 自己的命令 |
| `panel.py`、`say.py`、`live_task.py` | 旧控制台、打字或语音下指令、模型跑着时换指令。**不再维护** |
| `home.py` | 让从臂回到训练数据的起始姿势 |
| `training/` | 训练、裁剪数据、检查长任务 |
| `tools/` | 查数据、分析模型的脚本，见 [tools/README.md](tools/README.md) |
| `deprecated/` | 早就不用的，路径没有更新，跑不了，只留作参考 |

**重新启用前要知道：** 数据和模型不在 git 里，只在原来那台电脑上。主臂的把手 12 月换成了夹爪，
换回来以后要重新校准主臂。主臂 5 V、从臂 12 V，插反会烧电机。
手臂服务 `tools/llm/arm_server.py` 开着时会占住从臂的串口，两套不能同时用。
