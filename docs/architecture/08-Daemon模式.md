# 08 - 桌面入口与主动感知（原 Daemon 常驻模式）

> ⚠️ **架构变更记录（2026-08）**：原「无窗口 daemon + 托盘遥控」常驻模式已下线——
> `daemon.py`（守护进程）、`tray.py`（pystray 托盘）、`terminal_spawner.py`（文本终端派生）、
> `sessions.py`、`realtime.py`、`notifications.py`、`daemon/voice_state.py` 均已删除，
> `--daemon` / `--with-tray` / `--detached` 启动参数一并移除。
> 当时由新一代**三栏 GUI 工作台**取代（2026-08 一期落地，见 `docs/plans/visualization/workbench-gui.md`）。
>
> ❌ **退役（2026-10-14）**：三栏 pywebview 工作台已整体退役——`jarvis --gui` / `--talk`
> 下线，窗口壳（`agent/ui/workbench/{app,single_instance,win32_icon,window_geometry}.py` +
> `assets/`）与 `agent/daemon/autostart.py` 均已删除（开机自启的本质就是开机拉起
> `jarvis --gui`）。图形化桌面唯一入口为 **jarvis-desktop**（自带开机自启）；
> 对话引擎层**没有退役**，它已从 `agent/ui/workbench/` 迁到 `agent/serve/engine/`
> 并改用中性名（2026-11），仍是 serve 与桌面壳共用的后端。判断依据与影响面见
> [`docs/fixlogs/desktop-serve/workbench-gui-retired.md`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/docs/fixlogs/desktop-serve/workbench-gui-retired.md)。
>
> ✅ **接线更新（2026-09）**：主动感知三件套（Scheduler / ProactiveEngine / DeadlineTracker）已由 serve 宿主 [`ProactiveHub`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/serve/hub.py) 重新装配，经 jarvis-desktop 桌面壳播报每日简报 / 提醒 / 截止日期（`monitor` / `calendar_source` / `vision_watcher` 已在 2026-10 由 W2 感知总线收编，`holidays` 仍休眠）。详见 [`docs/plans/desktop/proactive-desktop.md`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/docs/plans/desktop/proactive-desktop.md)。
>
> ✅ **终端接线（2026-10-14）**：新增 [`core/daemon/cli_reminder.py`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/daemon/cli_reminder.py) 的 `CliReminderHost`，`main.py` 装配 REPL（含 `/voice` 语音）时启动 Scheduler 后台线程并挂载 schedule 四件套，到期经 `RichCLI.notify_reminder()` 在终端上屏 `⏰` 提醒。只接**对话内定时提醒**，不接简报/截止日期/TTS，详见 [`docs/fixlogs/agent-runtime/agent-loop-stall-fix.md`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/docs/fixlogs/agent-runtime/agent-loop-stall-fix.md)。
>
> ✅ **常驻形态回归（2026-12-02，v2.7）**：本仓库重新提供本地 GUI，但不是三栏工作台，而是**终端本体常驻托盘**（[`agent/resident/`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/resident/)）：托盘图标 + 两项语音模式 + 屏幕居中的半透明反应炉粒子层 + 终端启动器与桌面快捷方式。它与 jarvis-desktop **并行且互不依赖**——托盘进程自己持有 QueryLoop 与语音会话，不启 `--serve`、不连 WebSocket。完整形态见本文 §2.1。
>
> ✅ **图标与播报可观测性（2026-12-12）**：托盘与桌面快捷方式共用 `~/.jarvis/jarvis.ico`，常驻启动会强制刷新旧缓存；主动播报记录 TTS 的跳过原因、开始、失败与完成统计，避免异常静默。升级安装器会按 `resident.lock` 停掉旧 runtime，并在安装完成后按原状态重新拉起托盘。

## 一、现存核心文件

| 文件 | 职责 | 状态 |
|---|---|---|
| [audio/mic_lock.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/audio/mic_lock.py) | 跨进程语音互斥锁（心跳+TTL） | ✅ 在用（2026-11-26 下沉到 agent/audio，两条语音链路共用） |
| [core/daemon/scheduler.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/daemon/scheduler.py) | 任务调度器 | ✅ 在用（2026-09 serve 宿主 ProactiveHub 装配；2026-10 终端 CliReminderHost 装配） |
| [core/daemon/cli_reminder.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/daemon/cli_reminder.py) | 终端提醒宿主（启 Scheduler + 挂 schedule 工具 + 到期回调） | ✅ 在用（2026-10-14，`main.py` REPL/语音装配；2026-10-31 起顺手挂自动清理） |
| [core/daemon/auto_clean_schedule.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/daemon/auto_clean_schedule.py) | 无人值守自动清理的调度宿主（每日 04:30 + 启动机会清理） | ✅ 在用（2026-10-31；挂 Scheduler 而非 ProactiveEngine，因为后者只有桌面路径有） |
| [core/daemon/proactive.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/daemon/proactive.py) | 主动引擎（简报/期限/日历提醒） | ✅ 在用（同上；简报/截止日期/日历均已接——2026-10-31 起日历源由 `proactive_wiring.py` 按 `[calendar]` 真装配）|
| [core/daemon/deadline.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/daemon/deadline.py) | 截止日期追踪（分级提醒） | ✅ 在用（同上） |
| [core/daemon/calendar_source.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/daemon/calendar_source.py) | 日历源解析 | ✅ 在用（2026-10-26 由 W2 感知源 `percept/source_calendar.py` 接入总线，默认关） |
| [core/daemon/monitor.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/daemon/monitor.py) | 系统资源监控（阈值判定 + 报警状态机） | ✅ 在用（同日由 `percept/source_system.py` 接入总线，走 `check_now()`，默认关） |
| [core/system_sampler.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/system_sampler.py) | **系统资源采样（CPU/内存/磁盘的唯一 psutil 调用点）** | ✅ 在用（2026-10-31 交付：右栏与阈值告警共享同一份快照） |
| [core/daemon/vision_watcher.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/daemon/vision_watcher.py) | 视觉守望者 | ✅ 在用（2026-10 由 W2 感知源 `percept/source_vision.py` 接入总线，默认关） |
| [core/daemon/holidays.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/daemon/holidays.py) | 节假日识别 | 💤 休眠 |

> 💤 休眠 = 代码完整保留且测试覆盖，但启动接线随 `daemon.py` 移除，尚无生产装配点。
> ✅ 在用（主动感知三件套）= 2026-09 由 serve 宿主 `ProactiveHub` 重新装配，到期经 `proactive_notify` 事件推给 jarvis-desktop 桌面壳播报，并行用本机 CosyVoice 做待机 TTS 朗读（二期，`proactive_tts_enabled`，忙时跳过）；**仅 `--serve` / 桌面壳运行期间生效**（终端侧 2026-10 另接 `CliReminderHost`，仅文本上屏不播 TTS）。
> 注：右栏 CPU/内存/磁盘三件套由 [`engine/metrics.py`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/serve/engine/metrics.py) 包装、经 serve 事件供桌面壳右栏。**2026-10-31 起采样本身已收口**：`metrics.py` 与 `monitor.py` 都不再自己调 psutil，统一读 [`core/system_sampler.py`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/system_sampler.py) 的进程级共享采样器（默认 1 秒节流）。此前两套实现不只是代码重复——`psutil.cpu_percent(interval=None)` 返的是「距上次调用」的平均值，右栏 2 秒窗口会被 monitor 的 1 秒阻塞采样截断，两边数字互相干扰；现在采样与判定彻底分层：采样器出 `SystemSnapshot`，`monitor.py` 只留报警状态机（持续时长/600s 冷却/恢复通知）。休眠的 `monitor.py`（阈值告警/趋势预测）、`calendar_source.py`（日历源）已于 2026-10-26 由感知总线收编（面板上 `system_enabled` / `calendar_enabled`，默认关），`holidays.py` 待二期接线；`vision_watcher.py` 已于 2026-10（阶段 9 W2 第 4 步）由感知源 `agent/core/percept/source_vision.py` 接入统一事件总线。

## 二、桌面入口（两种形态：jarvis-desktop / 终端本体常驻托盘）

本仓库**不提供三栏 GUI 工作台**，但 v2.7 起重新提供一个轻量本地 GUI：常驻托盘形态。
两种桌面入口并列存在，互不依赖：

| 形态 | 定位 | 进程模型 | 何时用 |
|---|---|---|---|
| **jarvis-desktop**（独立仓库，Electron） | 三栏图形工作台 | 主进程拉起并监管 `jarvis --serve` 子进程，凭就绪 JSON 里的 `port` + `token` 建 WebSocket；渲染左（模式 / 会话 / 模型 / 音色 + 项目区）/ 中（对话气泡流）/ 右（任务 / 用量 / 系统状态 / 运行健康）；自带开机自启与系统通知 | 想要完整图形界面 |
| **终端本体常驻托盘**（本仓库，v2.7，2026-12-02） | 托盘图标 + 语音 + 反应炉粒子 | 单进程：Qt 主线程管托盘 / 气泡 / 透明粒子窗口，语音各自开后台线程；**不启 `--serve`、不连 WebSocket**，会话就在本进程 | 不想开 Electron，只想「随叫随到」 |

```bash
jarvis                    # 终端 REPL
jarvis --serve            # headless 后端（供 jarvis-desktop 等外部前端接入）
jarvis --resident         # 终端本体常驻托盘（等价 python -m agent.resident）
jarvis --launcher         # 快捷方式启动器：选终端 → 拉起托盘 → 开终端跑 jarvis
jarvis --install-shortcut # 写桌面 JARVIS.lnk（--uninstall-shortcut 删除）
```

> 已退役形态（仅供理解历史演进）：2026-08 一期起由 pywebview 三栏工作台承担桌面入口
> （透明窗口最大化、单实例端口 47812 聚焦、左栏切 /talk 实时双工），2026-10 窗口壳整体删除。
> 常驻托盘**不是它的复活**：旧形态是「托盘遥控一个窗口」，新形态托盘自己就是宿主。


终端 REPL 文本对话（`jarvis`）与 `/voice`、`/talk` 均独立于桌面入口：REPL `/talk`
自 2026-09 起为**纯终端全双工**（不再弹独立窗口），桌面侧全双工由 jarvis-desktop
的音频桥承担。

### 2.1 常驻托盘形态（`agent/resident/`，v2.7，2026-12-02）

> 设计稿与各阶段实施稿：[`docs/plans/voice/resident-tray-voice-plan.md`](../plans/voice/resident-tray-voice-plan.md)（附录 A~E）
> 手工走查：[`docs/test/resident-testing.md`](../test/resident-testing.md)（R-01~R-39）

**入口**

```bash
python  -m agent.resident     # 开发期：有控制台，日志双写
pythonw -m agent.resident     # 生产形态：无控制台，日志只落 ~/.jarvis/logs/resident.log
```

`jarvis --resident` / `--launcher` / `--install-shortcut` / `--uninstall-shortcut` 在
[`cli_dispatch.py`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/cli_dispatch.py)
里直接转调对应模块，**不进 REPL 装配**。

**配置域 `[resident]`（10 项，默认全关）**

| 字段 | 默认 | 说明 |
|---|---|---|
| `enabled` | `false` | 总开关；关时进程直接退出，零副作用（不建锁、不建日志、不起 Qt） |
| `wake_on_start` | `false` | 常驻即进 Jarvis voice 待命（1.5s 后自动开麦，麦克风被占时如实报错） |
| `particle_theme` | `jarvis` | 粒子主题：`jarvis` 电光蓝 / `friday` 荧光绿（随语音模式自动切） |
| `particle_style` | `reactor` | 粒子风格：`reactor` SVG 反应炉 / `particles` 三层粒子 |
| `particle_size` | `360` | 反应炉直径 px，窗口 120~480 之间钳制 |
| `particle_fps` | `30` | 帧率上限 30，10~30 之间钳制 |
| `idle_hide_seconds` | `3.0` | 待机多少秒后隐藏并**停表** |
| `default_terminal` | `auto` | 启动器终端：`auto` 按 cmd→powershell→pwsh→gitbash→wt 探测 |
| `default_workdir` | `""` | 启动器工作目录，空表示复用现有 workdir 解析 |
| `log_max_kb` | `512` | `resident.log` 轮转阈值（超出保留一份 `.1`） |

桌面默认工作区可在 REPL 里用 `/workdir <路径>` 设置：命令会创建目录、校验安全性并写入
`[resident] default_workdir`，下次从快捷方式启动生效；当前会话的 workdir 不变。
`jarvis --workdir <路径>` 仍是一次性最高优先级覆盖。

**进程与线程拓扑**

| 角色 | 承载 | 关键约束 |
|---|---|---|
| Qt 主线程 | 托盘 + 气泡 + 粒子窗口 | 所有 QWidget 操作只在主线程；跨线程状态经 `TrayBridge` 的 `QueuedConnection` 回主线程（2026-12-02 实机事故：直连会在发射线程同步执行，跨线程操作 QWidget 静默不显示） |
| 语音线程 | 每种模式一个后台 daemon 线程，线程内 `asyncio.run` 自带事件循环 | Jarvis voice = 半双工 `voice_loop`；Friday talk = 全双工 `RealtimeTalk`；**进程内单飞**，切换先停旧再起新 |
| 播报线程 | `ProactiveHost` 复用 `serve/hub.py::ProactiveHub`（自带 Scheduler/感知/任务脊柱/TTS 串行锁） | 会话进行中 `busy_probe` 为真，hub 只弹气泡不朗读，不抢麦 |
| MCP 常驻循环 | `MCPHost` 专用事件循环 + `MCPProxy` | 语音每次新开循环、L1 委派又在自己循环里，跨循环直调会报 `attached to a different loop`；故连接只做一次、调用统一投递 |
| 单实例守卫 | `single_instance.py` → `~/.jarvis/resident.lock` | 锁内容 `PID,时间戳`，30s 心跳、60s TTL；不用 `os.kill(pid,0)` 探活（Windows 对已死进程同样可能成功） |
| 跨进程互斥 | 复用 `audio/mic_lock.py` | 与 REPL `/voice`、桌面壳语音三向互斥；被占时气泡提示占用 PID 并回 idle |

**模块职责**

| 文件 | 职责 |
|---|---|
| `app.py` | 装配入口：单实例 → 日志 → Qt → 信号桥 → MCP 宿主 → 播报宿主 → 语音宿主 → 托盘 → 粒子窗口 → 事件循环；退出幂等收尾 |
| `tray.py` | 托盘菜单（状态行 + Jarvis voice / Friday talk 勾选 + 打开日志 + 退出）与 `TrayBridge` 跨线程信号；勾选态以宿主回抛状态为准，启动失败要弹回去 |
| `bubble.py` / `bubble_geometry.py` | 贴托盘图标上方的聊天气泡（自绘，不用系统通知）：淡入 → 6 秒淡出、同时只留一条、不抢焦点；几何算法拆成零 Qt 依赖模块以便 CI 单测 |
| `voice_host.py` | 两种语音模式的启停与状态机（不做音频）；构造 `voice_loop` / `RealtimeTalk` 所需会话栈，转写只落日志 |
| `session.py` | QueryLoop / ToolContext 装配，口径对齐 `serve/engine/engine_session.py`；经 `registry_hook` 挂提醒与截止日期工具（与 serve 同口径） |
| `ui.py` | `ResidentUI`：无终端宿主的鸭子类型 UI；文本落日志，`ask_user` 无弹窗时**返回空串并告警** |
| `proactive_host.py` | 主动播报接入常驻进程：本地队列消费 `proactive_notify` → 托盘气泡 |
| `mcp_host.py` | MCP 常驻宿主：专用循环 + 跨循环代理，保证托盘工具面不比终端少 |
| `window.py` | 反应炉粒子窗口：透明置顶、点击穿透、状态显隐、隐藏停表、逐帧绘制；按 `particle_style` 选择 `reactor` / `particles` |
| `particles.py` | 粒子纯模型（三层环 + 核心 + 声波环 + 思考态横向电磁波），**不依赖 Qt**，可 CI 单测 |
| `reactor.py` | 反应炉纯模型：SVG 环层参数、dash 弧段、相位、电平响应与主题；**不依赖 Qt**，可 CI 单测 |
| `reactor_paint.py` | 反应炉 QPainter 绘制层：分段弧、刻度、三角核心、卫星点与径向辉光；不推进状态、不读音频 |
| `shells.py` / `launcher.py` | 终端探测（纯函数）与启动器：tkinter 选择框 → 确保托盘在跑 → 在默认目录开终端执行 `jarvis` |
| `shortcut.py` | 桌面 `.lnk` 安装/卸载/状态（`python -m agent.resident.shortcut install\|uninstall\|status`），指向 `pythonw -m agent.resident.launcher` |
| `autostart.py` | Windows 开机自启（HKCU Run）：登录后直接拉起 `pythonw -m agent.resident`，不依赖快捷方式；可安装/卸载/查状态 |

**状态 → 表现**

| 语音状态 | 托盘 | 粒子窗口 |
|---|---|---|
| `listening` / `speaking` / `dialog` / `connecting` /「启动中」 | 聆听中 / 播报中 / 对话中 / 连接中 | 居中显示；`reactor` 机械环随电平加速/外扩，`particles` 播放三层同心粒子环（主题色随模式） |
| `thinking` | 思考中 | `particles`：三条横向电磁波；`reactor`：机械环加速、关闭音频外扩、三角核心快速脉动 |
| `standby` | 待机（喊「贾维斯」/「星期五」唤醒） | 记下时间点，超 `idle_hide_seconds` 隐藏并停表 |
| `idle` / `exited` /「已停止」/「已结束」 | 待命 / 已结束 | 立即隐藏 |

**反应炉风格（`[resident] particle_style = "reactor"`，默认）**

`reactor` 参考 [`assets/jarvis-reactor-header.svg`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/assets/jarvis-reactor-header.svg) 的中心反应堆，但不使用 SVG 的背景、网格、标题或 SMIL 动画。运行时由 `reactor.py` 提供纯模型，`reactor_paint.py` 用 QPainter 绘制：

- 外刻度环、分段机械环、高亮弧、品红点缀弧按 SVG `stroke-dasharray` 转为 360° 弧段；
- 各层独立旋转，语音电平驱动转速、半径外扩、亮度和三角核心缩放；
- `listening` / `speaking` 追加从核心外抛的语音粒子和声波环，说话阈值更低、密度更高；
- `thinking` 关闭音频外扩但提高转速与核心脉动，避免和聆听/播报混淆；
- 辉光改为五层径向渐变 + 白心核心闪光，仍不使用模糊滤镜；窗口隐藏时仍停止 QTimer；
- 语音粒子上限 150、声波环上限 20，绘制异常时回退到 `particles` 并写 `resident.log`。

**电平总线（[`audio/level_hub.py`](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/audio/level_hub.py)）**

粒子要随「谁在说话」波动，而电平天然散落在四条链路，因此统一喂进进程内总线（详见 [06 号文档 第八节](06-语音系统.md)）：

| 喂入口 | 覆盖场景 |
|---|---|
| `voice/tts.py` `_PlaybackCallback.on_data` | 贾维斯播报 PCM 块 |
| `voice/stt/qwen.py` 录音帧 | 贾维斯聆听 |
| `talk/realtime_recv.py` 的 `response.audio.delta` 分片 | 星期五播报（2026-12-02 修复：此前只喂麦克风，AI 说话时被 AEC 压低，粒子不动） |
| `resident/ui.py` 的 `on_energy` | 实时引擎自算音量 |

读取端是窗口每帧 `latest()`：单 float 赋值不加锁（GIL 原子），**超过 0.5s 无新数据即返回 0**，所以停止说话后自然回落。

**性能红线**（逐条对应本仓透明窗口事故）

- 固定小窗（120~480，默认 360），不做全屏；
- 帧率 10~30（默认 30），**隐藏即 `QTimer.stop()`**——不空转、隐藏时 CPU≈0；
- 只用 QPainter 画椭圆 + 径向渐变 + 描边，思考态另画 3 条 72 点折线与沿波粒子，**不用模糊/阴影**；
- 气泡窗口 320px 宽，只有 150/300ms 透明度动画，不跑逐帧；
- 粒子模型与 Qt 解耦 → 无 PySide6 的 CI 也能单测；
- `WindowTransparentForInput` + `WA_ShowWithoutActivating` + `Tool`：鼠标完全穿透、不抢焦点、不占任务栏、不进 Alt+Tab。

**能力边界（如实）**

- **半双工会话不落盘**：`voice_loop` 的 `ctx.messages` 只在内存，重启即新会话；
- **MCP 首次会话最多等 5 秒**：`MCPHost.wait_proxy(5.0)` 超时则本轮无 MCP 工具，托盘启动不被拖慢；
- **无转写面板**：用户与助手的文本只落 `~/.jarvis/logs/resident.log`；
- **无确认弹窗**：工具需要确认时 `ResidentUI.ask_user` 返回空串并告警——确认式安全体系里，**假装用户同意比报错更危险**；
- **菜单暂不含「打开终端 / 重载配置」**：终端入口走桌面快捷方式（launcher），配置改动后重启托盘生效。

## 三、跨进程语音互斥锁

防止 REPL `/voice` 与 serve 侧语音会话（桌面壳发起的半双工 /voice 或全双工 /talk）同时抢占麦克风：

- 锁文件：`~/.jarvis/voice.lock`，内容 `PID,时间戳`
- 持锁进程后台线程每 30 秒心跳续约；时间戳超过 60 秒视为持锁进程崩溃，锁可被抢占
- 不依赖 `os.kill(pid, 0)` 检活：Windows 上该调用对已死进程同样成功，不可靠

## 四、全局热键（已下线，2026-11-01）

热键原为「召唤 pywebview 三栏工作台窗口」而设，窗口壳 2026-10 退役后一直没有装配点。
2026-11-01 整体删除，而不是继续挂着「待接线」：

| 删除项 | 规模 |
|---|---|
| `agent/daemon/hotkey.py`（keyboard / pynput 跨平台） | 137 行 |
| `agent/daemon/hotkey_native.py`（Windows RegisterHotKey） | 270 行 |
| `agent/daemon/platform_utils.py`（只为它服务的平台探测） | 47 行 |
| `tests/daemon/test_hotkey.py` | 72 行 |
| `Settings.daemon_hotkey` / `_native` / `_debounce_ms` 与 `[daemon] hotkey*` 三个键 | 6 处 |

整个 `agent/daemon/` 包随之消失（它只有这四个文件）。

**为什么删而不是留着等接线**：现在的宿主是 jarvis-desktop（Electron），它自带
`globalShortcut`——注册系统级快捷键是原生能力、一行代码；而 Python 侧那套要自己开只
消息窗口、跑后台线程、再按平台分三条后端（RegisterHotKey / pynput / keyboard），
属于**架构错配**。真要做桌面热键，应该做在 Electron 主进程里。

旧配置里写了 `[daemon] hotkey = "..."` 不会报错：加载器对未知键是静默忽略的。

### 托盘重新启动热键（2026-12）

安装器会在开始菜单创建 **JARVIS Tray** 快捷方式，目标为
`pythonw.exe -m agent.resident`，并设置 Windows 快捷方式热键 **Ctrl+Shift+J**。

- 它由 Windows Shell 注册，不依赖任何 Python 常驻热键进程；
- 安装完成后 `enable_resident.py` 会主动创建/刷新该快捷方式，静默升级也会维护；
- 托盘退出后按 `Ctrl+Shift+J` 会重新拉起常驻进程；
- 托盘已在运行时按热键，单实例守卫会让新进程直接退出，不会重复开托盘；
- 这不是语音唤醒：常驻进程不在时语音链路也不存在。

这是**快捷方式热键**，与已删除的 `[daemon] hotkey*` Python 实现是两套东西。

## 五、开机自启（常驻托盘，2026-12 回归）

常驻托盘提供 Windows 当前用户级自启：写
`HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 的 `JarvisResident` 值，
指向 `"<pythonw.exe>" -m agent.resident`。不生成桌面快捷方式、不需要管理员权限，
登录后直接拉起托盘。

```bash
jarvis --install-autostart     # 开启
jarvis --autostart-status      # 查看状态与命令
jarvis --uninstall-autostart   # 关闭
```

托盘右键菜单也有「开机自启」勾选项；开启/关闭立即写注册表并弹气泡确认。

### 旧 daemon 自启（已删除）

开机自启原由 `agent/daemon/autostart.py` 维护（`python -m agent.daemon.autostart
install / uninstall / status`），本质是让系统开机静默拉起 `jarvis --gui` 三栏窗口；
随窗口壳退役，该模块及其 CLI 已于 2026-10 整体删除，本仓库不再提供跨平台自启注册能力。

| 平台 | 旧实现（已删除） | 现状 |
|---|---|---|
| Windows | Startup 文件夹 `.lnk` → 静默 VBS → `pyw -m agent.main --gui` | ❌ 不再提供 |
| macOS | LaunchAgent plist（`launchctl load`） | ❌ 不再提供 |
| Linux | 从未支持（提示手动 systemd） | ❌ 不再提供 |

需要开机启动请使用上方的 `jarvis --install-autostart`（常驻托盘），不再通过旧 daemon
或 jarvis-desktop 设置。存量用户的手动清理指引
（`--gui` / `--talk` 已于 2026-11-01 删除，不再由命令行代为打印）：

```powershell
# Windows：删 Startup 快捷方式与自启辅助文件
Remove-Item "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\JARVIS.lnk"
Remove-Item "$env:USERPROFILE\.jarvis\start_workbench.vbs", "$env:USERPROFILE\.jarvis\jarvis_window.ico"
```

```bash
# macOS：删 LaunchAgents 下 JARVIS 的 plist
rm ~/Library/LaunchAgents/*JARVIS*.plist
```

> 更早之前的桌面快捷方式（`desktop` / `desktop-uninstall` / `desktop-status` 子命令）
> 已于 2026-09 下线：桌面入口由 jarvis-desktop（Electron 桌面应用）接管，旧桌面图标
> 与桌面应用功能冲突，子命令与跨平台 .command/.desktop 生成逻辑一并移除。
>
> VBS 脚本名曾用过 `start_daemon.vbs` → `start_jarvis_window.vbs` → `start_workbench.vbs`
> 三段更名：复用检查按文件名命中旧脚本会跳过重新生成，故每次换启动目标都靠改名强制刷新。

## 六、主动感知服务清单（三件套已接线；休眠件已由感知总线收编）

| 服务 | 能力 | 配置节 | 状态 |
|---|---|---|---|
| Scheduler | 定时/周期/一次性任务，与日程工具联动 | — | ✅ serve 宿主 ProactiveHub + 终端 CliReminderHost 装配 |
| ProactiveEngine | 每日简报、截止日期分级提醒、日历提醒 | `[daemon] briefing_*` + `[calendar]` | ✅ 简报/截止/日历均已装配（2026-10-31：日历源改由 `proactive_wiring.py` 真传入，简报里从此有“今日日程”）|
| DeadlineTracker | 截止日期条目管理（`~/.jarvis/deadlines.json`） | `[deadline]` | ✅ serve 宿主 ProactiveHub 装配 |
| CalendarSource | Outlook（win32com）/ ICS 日历解析 | `[calendar]` + `[percept] calendar_enabled` | ✅ 在用（2026-10-26：W2 感知源接入总线，默认关） |
| Monitor | CPU/内存/磁盘阈值告警、磁盘趋势预测、久坐提醒 | `[monitor]` + `[percept] system_enabled` | ✅ 在用（同日：W2 感知源接入总线，用 `check_now()`，默认关）。2026-10-31：久坐提醒（`work_break_interval`）以前写了方法却不在 `_do_check()` 里，现已挂上；异常进程检测则整体下线，由 `/health` 的进程 Top N 接管 |
| VisionWatcher | mediapipe 本地手势/人脸监控 | `[percept] vision_*` | ✅ 在用（2026-10：W2 感知源接入总线，`vision_enabled` 默认关） |
| Holidays | 节假日/工作日识别 | — | 💤 休眠 |

## 七、设计取舍（下线复盘）

| 决策 | 结论 | 理由 |
|---|---|---|
| 托盘遥控 | ❌ 2026-08 移除 → ✅ 2026-12 新形态回归 | 旧形态是「托盘遥控一个 pywebview 工作台窗口」，窗口壳退役后自然失效；2026-12-02 的 `agent/resident/` 是托盘**自己就是宿主**（自带语音与 QueryLoop，不依赖任何窗口外壳），且托盘与粒子窗口共用同一个 Qt 主循环，不引入 pystray |
| 无窗口后台分离 | ❌ 移除 | 单窗口进程模型更简单：最小化到任务栏即可，无需 DETACHED_PROCESS |
| 文本终端派生 | ❌ 移除 | 文本对话已进入工作台中栏，不再弹独立终端 |
| 全局热键 | ❌ 删除 | 服务对象（GUI 窗口）已退役；新宿主 Electron 自带 `globalShortcut`，Python 侧实现属架构错配，2026-11-01 随 `agent/daemon/` 整包删除 |
| 主动感知全家桶 | ✅ 部分复活 | 调度/简报/截止三件套 2026-09 由 serve 宿主 `ProactiveHub` 装配、经 jarvis-desktop 桌面壳播报（`proactive_notify` 事件 + 系统通知），二期补齐待机 TTS 朗读通道（老 daemon 三通道中的「待机语音」复活，忙时跳过）；监控/日历/视觉/节假日仍休眠待二期 |
| 语音互斥锁 | ✅ 迁移 | 麦克风独占需求与形态无关，迁入 `agent/voice/` |
