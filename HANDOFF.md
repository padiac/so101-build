# 交接（HANDOFF）

按 `docs/handoff-protocol.md` 维护。接手先跑 `python tools\handoff.py start <名字>`；交出前 `python tools\handoff.py check` 必须通过。
第 1-6 节由代理写（替换，不追加）；第 7 节由脚本生成，勿手改。

当前接手者：claude-code（2026-12-18 21:13 接手）

## 1. 目标与阶段

一句话完成整件任务，又快又稳（主人拍成 demo）。路线图（`ISSUES.md` 顶部）：阶段 1“做成”与阶段 2“精简与提速”已完成；**当前处于阶段 3“稳（连跑验收与持续优化）”**。

## 2. 正在做

2026-12-22 手臂接回主人这台电脑，换了六个没有问号的 3.9 cm 方块（红、棕、黄、绿、蓝、肉）。主人说“你自己弄，不要来烦我”，可以自己动手臂、改代码。
- 做完：新颜色和尺寸（`ec298b7`）；顶上相机重新校准（P6）；先拿容易的；拨一下（P9，还没证明有用）；三种假成功（P21）。
- E1 验收（代码冻结在 `d2724a7`）**暂停**：主人 12-22 说“先暂停歇一会儿”，没说继续就不要动。已完成的三次都是 6/6，拍照核实过：
  all_in 240 秒、all_out 204 秒、all_in 210 秒；第 2 轮 all_out 被暂停打断，不算，要补。

2026-12-24 第二条从臂装好了（六个 C018，12 V）。
- 编号 1–6 已写；标定存为 LeRobot id `my_follower_2`，电机里也写了。原来那条仍是 `my_follower`，没动。
- 每个关节通电动了约 10 度再回来，都正常。
- 手臂服务**已关**（为了让主人拔原来那条的电机线、给头部电机编号）。原来那条接回 COM8 后再开；服务启动时会核对电机零点，不对就退出。
  看电机的 `Homing_Offset` 能分清是哪条（底座：旧 -1437，新 -779）。
- 原来那条的夹爪现在能合到底（P22，`grip pos=-6`）。主人想试叠衣服，建议从一块小毛巾开始，还没开工。
- 主臂（白，COM9）电机里的校准和 8 月的文件对不上，谁写的不清楚；用之前要重新校。
- 手臂举着时不要重启手臂服务，会掉下来。

2026-12-24 下午，装小车（XLeRobot 0.4 两轮版，拼法见 `hardware/xlerobot/README.md`）。
- **底座哪边是前：中间托架伸出来的那一头**（图：`hardware/xlerobot/arm_base_front.png`）。12-24 说反过，12-26 已告诉主人更正。
- 到货（主人 12-25 说）：轮子、手腕相机、控制板最早 12-27（周日）；电机长线 12-31。
- 头和轮子的电机（C018）12-24 **都编好号了**，读回确认过：头 7 = 左右转、头 8 = 点头；轮 7 = 左、轮 8 = 右（和头不在同一块板上）。还没装、没转过。
- 脖子顶上装 7 号电机的座太紧，被撑裂了：重打 `plates/14_neck_top_motor_holder_wide.3mf`（槽加宽，孔没动）；主人 12-24 说新打的没问题。
- 脖子（10 盘）第一次宽端两个角塌了，要重打：`plates/10_neck_v2_supports.3mf`（画了支撑、加了裙边）。12-25 打完：一边仍翘边，孔完好，能装，就用它，不再重打。
- 深度相机 Orbbec Gemini 336 到了，USB 3 直插能用：Python 包 `pyorbbecsdk2`，深度 1280×800、彩色 1920×1080 都出图。精度没实测。
  头部相机座是 13 盘，还没实物装过；相机背后 M3 孔最多拧进 3 mm，用 M3×6。
- 插上它以后电脑多出两个相机。**开手臂服务前先看画面核对 `--top` / `--wrist` 的编号**，原来是 2 和 1。
- 延长线：推荐主人买 90 cm 的 5264 三针成品线（全车用 3 根）。到货后先比线序再插。
- **小车的程序 12-27 写好了，只在模拟电机上测过**（分层说明见 `README.md`）：`arm_server.py --robot cart` 管两条手臂、头、轮子，
  硬件类直接用 XLeRobot 的（`devices/xlerobot/`，不改）。技能：看、转头、开、转弯、夹爪、归位；**还不会用手臂拿东西**，要先量头部相机相对手臂的位置。
  上真机前按顺序：(1) 两块板的序列号填进 `robots/cart.json`；(2) 头扶正、设零点；(3) **轮子悬空**试方向，前进反了改 `base.sign`，
  左右反了说明两个轮子编号装反；(4) 头的正负方向，反了改 `head.sign`；(5) 地上开 1 m、转 360 度，量实际值，改轮半径和轮距。
  XLeRobot 和 RoboCrew 两家代码对左轮要不要反转说法相反，所以 (3) 不能省。程序死了轮子不会自己停：电源开关要够得着。
- 一条手臂那边也改了 `arm_server.py`（硬件部分挪到 `devices/`，动作代码没动；按序列号找板子）。模拟测试通过，**接回真手臂后先 `look`、`home` 再干别的**；
  E1 之前的三次是旧代码上跑的，恢复时要写明。
- **夹任意东西的动作 `grab` 12-27 写好（P23）**，模拟和离线测试过，真机没试。手臂和相机接回来后：先 `look`、`home`，再说“把笔放进碗里”。
- 小车上用什么电脑还没定。5 个 USB：两个手腕相机、深度相机、两块控制板。
- **12-28 晚：树莓派 5 接上了小车**（`ssh pi`，Debian 12，4 GB，约 9 GB 空闲）。认到：原来那条手臂的板子（`5B3E090575`，电机 1–6 全在，12.4–12.6 V）、两个手腕相机、深度相机（USB 3）。只试了夹爪：树莓派发指令，张开再合上，正常；整条手臂没动过。7、8 号还不在这条线上，第二块板没接。
  相机按 USB 口认，别按编号：`…xhci-hcd.0-usb-0:2` = 这条手臂的手腕相机；`…xhci-hcd.1-usb-0:2` = 另一条的。
  麦轮小车的程序开机自启（`raspberrycar.service`），占着 `/dev/video0`（这条手臂的手腕相机）、手臂的串口和 8000 端口。**12-29 主人同意，已关掉自启**；要用时 `sudo systemctl start raspberrycar`。
- **12-29：老臂第二节的电机齿轮磨松了**（手尖晃两三毫米，新臂没有），先接着用，要换就买 C018。主人拆装过这一节的圆盘，零位偏了 7.9 度，
  已改回（只改第二节，其他各节和老标定差 1 度左右；底座行程比以前大、两头不对称，没改）。工具 `tools/bringup/sweep_calibration.py`。改完还没上力动过；`cart_arm.json` 里的桌面标定是拆之前做的，先慢慢核对再抓。
- **12-29：新臂（`my_follower_2`，板子 `5C94083009`）也查了一遍**：手腕自转零位偏 95 度、底座偏 4.7 度，已改；第二节、肘、手腕上下两头各留 5.3 度余量。
  它还没录过数据，也还没用新零位上力动过。手腕自转有打印的限位，两条臂都约能转 336 度，零度在正中间。两条臂现在共用一个 12 V 电源，一次只能用一条。旧标定在 `hardware/calibration/before_2026-12-29/`。
  树莓派上已装好本仓库（`~/so101/repo`）和舵机库（`~/so101/venv`）。启动手臂服务：`cd ~/so101/repo; ../venv/bin/python tools/llm/arm_server.py --robot cart_arm`；
  电脑上开隧道 `ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 pi`，控制台 `python ui.py --robot=cart_arm`（三个相机的小图、停止、“把方块拿出来”和“把方块放进碗里”两个按钮；说一句话还没接）。
- **12-29：新臂用新零位上力，拿出、放回各成 2 次**（见 ISSUES 的 P24）。启动：`arm_server.py --robot cart_arm_2`；命令同样是 `tool.py take_out`、`put_in`。控制台还没加 `cart_arm_2`。
  头部相机换了 USB 口，`cart_arm.json` 已跟着改。老臂（第二节改过零位以后）同一天也试了：拿出、放回各成 2 次，桌面和相机参数没重新量。
- **老臂的 `take_out`、`put_in` 现在先看头部相机**（没对上或看不到就照旧用手腕看）。头转过以后要重新配对：`head_to_arm` 的四个数，做法见 ISSUES 的 P24。
- **老臂能叠方块：`tool.py stack`**（把桌上的都叠起来，已有的塔接着叠）。12-29 叠成三层，但中途改了 3 次；下一步：散开三块，一次叠成，看底面放平以后（`level()`，还没上真机）还偏不偏那 1 cm。
- 两条臂现在都有电（12-29 晚），但程序一次只开一条：`--robot cart_arm` 或 `cart_arm_2`。控制台 `ui.py --robot=cart_arm` 多了深度图（两秒一张）、“叠起来”和“放进坑里”两个按钮。
- **形状盒 `tool.py shapes` 写好了，还没上真机**：等 owner 打完（黑盖子平放在手臂前，三个白块散在旁边）。改了程序先跑 `tools/llm/shapes_test.py run 1`。
- 树莓派上不装奥比中光的包也能读深度：`v4l2-ctl -d /dev/v4l/by-path/<头部相机>:1.0-video-index0 --set-fmt-video=width=1280,height=800,pixelformat="Z16 " --stream-mmap ...`，单位毫米。
  相机 USB 口一重插就会变（12-29 又变了一次）：两个 `cart_arm*.json` 里的 `cameras` 要跟着改；张一下夹爪，哪个画面变了就是哪条臂的。
- **12-28 晚：小车上的手臂抓起一个方块放进框里，成了 1 次**（第 3 次才成；前两次见 ISSUES 的 P24）。用的是临时脚本。
  后来换成黄色浅碗，写成正式动作 `bot take_out`、`bot put_in`（`tools/llm/cart_arm_skills.py`，在树莓派上跑，约 33 秒）：各成 1 次。
  改了这两个文件或 `table.py`、`cart_arm.json`，要 scp 到树莓派的 `~/so101/repo`。
  Wi-Fi 丢包约 15 %，所以整套动作要在树莓派上跑，电脑只发一句命令。

## 3. 接下来

0. 新控制板到了：给第二条手臂装板子和手腕相机；程序要能分清两条手臂（现在只认 COM8 一条）。
1. E1 跑完，结果写进 `NEXT.md` 和 `ISSUES.md`，修最常见的那种失败。
2. P9：点名拿最挤的那块，做 10 次。
3. 叠塔：新方块更大，从三层开始。

## 4. 等主人

- 新控制板还没到。两条从臂只能轮流用一块板；要测方块，先把原来那条接回去，再说“继续”。
- 打印和采购的事见 `hardware/xlerobot/`。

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
生成于 2026-12-27 02:10:07（`python tools\handoff.py state`，勿手改）

- git：分支 master；未推送提交 1；未提交改动：M ISSUES.md
- 最近提交：
  - 036af78 12-27 02:10 P23: grab anything the model can point at (two ends and a width), old obj1 path removed
  - 6161789 12-27 01:04 Layers: devices/, robots/*.json; the cart (two arms, head, wheels) in the same arm server, tested on simulated motors
  - 7af122c 12-27 00:51 Split the repo into its two methods: imitation/ (record, train, run a policy) and tools/llm (language model)
  - a5f579a 12-26 13:06 xlerobot: point the arm label at the turntable
  - f3a9c84 12-26 13:05 xlerobot: correct which side of the arm base is the front, with a picture
- 手臂：{"server": "down (URLError)"}
- 运行中：
  - none
- 面板：{"now": "装小车：电机座打好了；下一步把头 7、头 8 转到中间，再装圆盘", "next": ["头在桌上装好、试转（不用等货）", "12-27 轮子、手腕相机、控制板到：桌上试轮子、第二条手臂装相机", "12-31 长线到：全部装上小车走线"], "needs": ["复盘：定一下 E1 什么时候跑：现在把原来那条 SO-101（my_follower）接回去，在当前 HEAD 上打标签，连跑 10 次（约 45–50 分钟）；或者明说 E1 让位给 XLeRobot，那 F49、F50、F51、F52 全部先挂起，不再每天复盘。", "复盘：对 E5（电池分拣站）回一句做或不做。它依据弱，还要接线、打印，又依赖 E2 那种取物能力。我的建议是等 E1 有结果再说，眼下先不做。"]}
- 没关掉的评估意见（4 条，`python tools\llm\review.py open`）：
  - F49 [open] 没有冻结的验收：每次运行之间都在改代码，成功率说不清
  - F50 [open] 腕部相机没认出方块时，抓取失败率是 42%
  - F51 [open] 冻结代码下每块 30–38 秒，放的时间和抓的一样长，demo 1 比 12-18 慢了约 1.5 倍
  - F52 [open] E1 的冻结被 `fc3e7f1` 打破，剩下的 7 次没法和前 3 次合起来算
<!-- state:end -->
