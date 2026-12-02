# 终端本体常驻形态调研：托盘 + 粒子语音 + 终端启动器

> 调研日期：2026-12-02 ｜ 作者：aceFelix ｜ 状态：待审阅
> 关联需求：桌面端（jarvis-desktop）暂停更新，重心回到终端本体；重启「常驻托盘 + 语音唤醒 + 反应炉粒子 UI」形态。
> 关联计划：`docs/plans/voice/resident-tray-voice-plan.md`

## 一、需求还原

用户要的完整体验：

1. 桌面快捷方式 → 点击后选择终端（cmd / PowerShell / Git Bash 等已安装项）→ 在配置的默认工作目录打开并启动 `jarvis` REPL；
2. 关闭终端窗口后，JARVIS 不死，缩到底部托盘继续常驻；
3. 常驻期间桌面端该有的播报（简报/提醒/截止日期 + TTS 朗读）照常工作；
4. 托盘右键菜单：**Jarvis voice** / **Friday talk**；
5. 选 Jarvis voice → 屏幕中央出现淡电光蓝的反应炉粒子 UI，说话时粒子随音波波动；不说话时**完全透明隐藏**，不挡桌面操作；
6. 选 Friday talk → 同上，荧光绿；
7. 终端里的 `/voice`（命令行内显示，无独立 UI）与托盘语音**互斥**，同一时刻只能有一个。

## 二、现状盘点（代码实测）

需求七成的地基已经在仓库里，不是从零开始。

| 能力 | 现状 | 位置 |
|---|---|---|
| 半双工语音闭环 | 已完成：STT→LLM→TTS 流式闭环，六态状态机（DIALOG/LISTENING/THINKING/SPEAKING/STANDBY/EXITED），静默 10s 自动待机、开口打断（barge-in）、TTS 文本清洗 | `agent/voice/voice_loop.py`（893 行） |
| 待机唤醒 | 已完成：唤醒词字面 + 拼音模糊匹配，待机短句门禁（整句 ≤12 字、唤醒词须在前 8 字），ASR 热词偏置 | `agent/voice/wake_words.py`（240 行） |
| 语音词表配置 | 已完成：`[voice] wake_words / exit_words / interrupt_words` 可配，留空回退内置 | `agent/config/settings.py` |
| 跨进程语音互斥 | 已完成：`~/.jarvis/voice.lock`，PID+时间戳，心跳 30s / TTL 60s，不依赖 `os.kill` | `agent/audio/mic_lock.py`（104 行） |
| 音频电平 | 已完成：归一化 RMS（0.0~1.0），两条语音链路共用 | `agent/audio/dsp.py` |
| 事件协议多宿主 | 已完成：`VoiceSessionEvents` 回调协议，REPL 与 serve 两个适配器已验证同一循环可换宿主 | `agent/voice/voice_events.py`、`repl_adapter.py` |
| 主动播报 | 已完成：Scheduler + ProactiveEngine + DeadlineTracker + 感知总线，TTS 朗读带串行锁与忙时跳过 | `agent/serve/hub.py::ProactiveHub` |
| 终端提醒宿主 | 已完成：`CliReminderHost` 在 REPL 进程内跑 Scheduler（仅进程存活期间有效） | `agent/core/daemon/cli_reminder.py` |
| 全双工（星期五） | 已完成：`/talk` 实时引擎 + 委派联动 + 权限桥 | `agent/talk/realtime_talk.py` 等 |
| 旧托盘实现 | **已删除，可从 git 历史取回**：pystray 托盘，右键菜单已有「语音对话/实时聊天/文本对话/退出」四态互斥 | `git show 59f746a^:agent/daemon/tray.py` |
| 旧自启/快捷方式 | **已删除，可取回**：Shell Folders 注册表读路径、Startup 目录、桌面 .lnk 创建 | `git show 56b4d06^:agent/daemon/autostart.py` |
| 依赖分组 | `voice` extras（dashscope/pyaudio/aec/numpy/pypinyin）与 `daemon` extras（pywin32/keyboard/pillow/psutil）均在；pystray 已从 extras 移除 | `pyproject.toml` |

**关键结论**：语音能力本身（唤醒、待机、打断、互斥、播报）**零缺口**；缺的是三件"壳"——托盘宿主、粒子窗口、终端启动器。

## 三、关键技术点调研

### 3.1 进程架构：单进程还是双进程（最关键决策）

用户描述「关闭命令窗口后常驻托盘」，但 Windows 上**关闭控制台窗口 = 向进程发 CTRL_CLOSE_EVENT，系统给约 5 秒后强杀**，进程无法可靠地在此窗口内把 Qt/Tk 事件循环拉起来转托盘。单进程"关窗转常驻"不可行。

| 方案 | 机制 | 可靠性 | 结论 |
|---|---|---|---|
| A 单进程关窗转托盘 | 捕获 CTRL_CLOSE_EVENT 后接管 | 低：5 秒生存窗口，Qt 初始化都可能来不及 | 否决 |
| B 双进程 | 常驻进程（pythonw 无控制台）独立跑托盘+粒子+语音；终端进程只跑 REPL | 高：两者生命周期完全解耦 | **推荐** |
| C 终端进程 detach 出守护子进程 | 关窗前 spawn pythonw 子进程 | 中：仍有 5 秒窗口，且状态交接复杂 | 备选 |

方案 B 下，用户视角"关闭终端后还在托盘"成立：托盘进程本来就独立运行，终端只是它的一个可选入口。语音互斥由已有的 `mic_lock` 兜住——这是仓库里已有的成熟机制，不需要新造。

### 3.2 系统托盘

| 方案 | 成熟度 | 与粒子窗口共存 | 备注 |
|---|---|---|---|
| **pystray** | 高（跨平台，Windows 走原生 win32） | 可与 Qt 共存；`run_detached()` 线程运行 | JARVIS 旧托盘用的就是它，代码可直接取回改造；已知坑：菜单状态变化必须显式刷新（旧记忆：`update_menu()`） |
| **QSystemTrayIcon** | 高（Qt 官方组件） | 与粒子窗口同一事件循环，天然统一 | 若粒子窗口确定用 Qt，托盘可一并交给 Qt，少一个依赖、少一套事件循环 |
| 原生 Win32 Shell_NotifyIcon | 高 | 需手写 | 工作量大于收益 |

**建议**：粒子窗口确定用 Qt 后，托盘用 `QSystemTrayIcon` 一体实现（一个 Qt 主循环同时管托盘、菜单、粒子窗口）；旧 pystray 代码作为菜单结构与状态机的参考。

### 3.3 透明置顶粒子窗口（反应炉 UI）

需求关键词：全屏居中、透明、点击穿透、不说话时完全隐藏、粒子随音波波动。市面案例成熟（Qt 桌宠、悬浮字幕、桌面宠物大量使用同一套组合），核心 API 组合固定：

```text
FramelessWindowHint | WindowStaysOnTopHint | Tool   # 无边框/置顶/不占任务栏
WA_TranslucentBackground                            # 背景逐像素透明
WindowTransparentForInput（或 Win32 WS_EX_TRANSPARENT|WS_EX_LAYERED）  # 点击穿透
```

| 方案 | 逐像素透明 | 点击穿透 | 动画性能 | 体积 | 结论 |
|---|---|---|---|---|---|
| tkinter | 否（仅色键 `-transparentcolor`，边缘锯齿） | 需 hack | 差（无 GPU 加速） | 标准库 | 粒子效果不达标，否决 |
| **Qt（PySide6）** | 是 | 官方属性 / Win32 扩展样式 | 好（Raster 后端小面积足够） | ~100MB | **推荐** |
| pywebview | 有限 | 需 hack | 中 | 中 | 该技术栈在本仓已有退役记录，不再引入 |
| Electron | 是 | 是 | 好 | ~200MB | 桌面端暂停更新，双端维护成本高，否决 |
| 纯 Win32 分层窗口 | 是 | 是 | 需自绘 | 零依赖 | 工作量大，否决 |

**性能红线（已有实机教训）**：透明窗口在 Windows 走软件合成，大面积极高帧率动画 + 模糊效果会把 CPU 打满（本仓曾有同类事故）。粒子窗口必须遵守：

- 窗口尺寸控制在 ~360×360（反应炉本体），**不做全屏**；
- 限帧 30fps，静默时**彻底 `hide()`**（不是透明，是不绘制）；
- 不用 backdrop-filter 类模糊，粒子用 `QPainter` 画圆点+加法混合即可；
- 只有 SPEAKING / LISTENING 状态才运行动画。

### 3.4 音波驱动的数据来源

`agent/audio/dsp.py::rms()` 已提供 0.0~1.0 归一化音量，两条语音链路都在用：

- Jarvis voice（`voice_loop`）：STT 录音帧与 TTS 播放回调处都能取到 PCM 帧，算 RMS → 通过线程安全队列推给 Qt 窗口；
- Friday talk（`realtime_talk`）：`realtime_audio.py` 的 `should_attenuate` 已在用同一 RMS。

窗口侧做 5~8 帧的滑动平均（防抖），映射到粒子半径/亮度/扩散速度。**这一块是纯加法，无新依赖。**

### 3.5 唤醒词

| 路线 | 中文 | 新依赖 | 常驻成本 | 误报控制 | 结论 |
|---|---|---|---|---|---|
| **现有 ASR + 拼音匹配**（wake_words） | 好 | 零 | 待机需常开 STT（网络 + 麦克风常开） | 已做短句门禁 + 拼音 + ASR 热词 | **一期复用** |
| openWakeWord（ONNX，~200KB） | 英文为主 | onnxruntime + 模型 | 低（本地 80ms 帧推理） | 阈值 + 连续帧 | 二期备选（中文模型需自训） |
| sherpa-onnx KWS（中文 zipformer） | 好 | sherpa-onnx + 模型 | 低 | 阈值 | 二期备选（体积较大） |

**建议**：一期直接复用现有唤醒词能力（代码零改动），把"离线/省电的关键词检测"列为二期优化项。待机常开麦克风的隐私与耗电成本要在配置里显式开关并写清楚。

### 3.6 终端启动器

| 子问题 | 成熟做法 |
|---|---|
| 探测已安装终端 | `%COMSPEC%`（cmd）、`where powershell` / `pwsh`、`C:\Program Files\Git\bin\bash.exe` 常见路径探测、`where wt`（Windows Terminal） |
| 选择界面 | tkinter 小对话框（标准库，零新依赖；本仓已有 Tk 驾驶舱先例）或 PowerShell 菜单 |
| 以指定目录启动 | `subprocess.Popen(..., cwd=workdir, creationflags=CREATE_NEW_CONSOLE)`；Windows Terminal 用 `wt.exe -d <dir> <shell>` |
| 桌面快捷方式 | 旧 `autostart.py` 已有 Shell Folders 注册表 + `.lnk` 创建逻辑，可直接取回复用；Win11 下建议同时写 AppUserModelID 保证图标正确 |

### 3.7 播报链路

`serve/hub.py::ProactiveHub` 已经把 Scheduler / ProactiveEngine / DeadlineTracker / 感知总线装配好了，且有 `proactive_tts_enabled` 的 TTS 朗读（串行锁 + 忙时跳过）。**它唯一绑死 serve 的地方是构造参数 `event_queue`**——托盘进程传一个本地 `queue.Queue`，消费端接托盘气泡通知 + TTS 即可复用，无需重写调度层。

## 四、难度评估

| 模块 | 难度 | 预估工作量 | 主要风险 |
|---|---|---|---|
| 双进程架构 + `--resident` 入口 | 中 | 2~3 天 | pythonw 无控制台，日志必须落文件 |
| Qt 托盘 + 菜单（两模式互斥） | 低 | 1~2 天 | 菜单状态刷新（旧坑） |
| 粒子窗口（透明/穿透/双主题） | 中 | 3~5 天 | 软件合成 CPU、DPI 多屏适配 |
| 音波驱动 | 低 | 1 天 | 多线程推帧的节流 |
| 播报移植（ProactiveHub 去 serve 化） | 中 | 2~3 天 | 事件队列语义、TTS 与语音会话抢麦 |
| 终端启动器 + 快捷方式 | 低 | 1~2 天 | 各 shell 路径差异、中文路径 |
| 唤醒词（复用） | 低 | 0.5 天 | 常驻麦克风隐私提示 |
| 互斥与状态同步 | 低 | 1 天 | 已有 mic_lock，需加友好提示 |
| 测试与文档 | 中 | 2~3 天 | 托盘/粒子需人工走查清单 |

**总计约 12~18 个工作日**（单人），其中粒子 UI 是唯一需要"调效果"的模块。

## 五、风险清单

| # | 风险 | 影响 | 缓解 |
|---|---|---|---|
| 1 | 透明窗口 CPU 占用过高 | 风扇狂转、用户体验崩 | 小窗口 + 30fps + 静默 hide + 不用模糊（见 3.3 红线） |
| 2 | pyaudio 多实例并发崩溃（Windows 已知） | 语音链路 segfault | 单进程内复用唯一实例；双进程由 mic_lock 保证不同时占用 |
| 3 | 托盘菜单状态不同步 | 菜单显示"关闭"实际在播 | 状态变化后显式刷新菜单（旧坑记录） |
| 4 | pythonw 无控制台，异常不可见 | 排障困难 | 所有异常落 `~/.jarvis/logs/resident.log`，启动失败写诊断 |
| 5 | 双进程配置不一致 | 托盘读到旧配置 | 以 `~/.jarvis/settings.toml` 为唯一真源；托盘菜单提供"重载配置" |
| 6 | 常驻麦克风引发隐私顾虑/耗电 | 用户不信任 | `[resident] wake_on_start` 默认关或首次显式确认；托盘图标显示麦克风占用态 |
| 7 | 唤醒误报 | 半夜自言自语 | 已有短句门禁；可配安静时段不唤醒（复用 W1 静默时段） |
| 8 | 杀软对常驻 pythonw 敏感 | 误报/拦截 | 不 hook、不注入；安装说明注明加白名单 |
| 9 | 关闭终端后用户以为 JARVIS 已退出 | 重复启动 | 托盘首次常驻气泡提示"已转入托盘"；重复启动检测单实例 |
| 10 | 多显示器/缩放 DPI | 粒子偏位 | 用 `QScreen.availableGeometry` 居中，按 `devicePixelRatio` 缩放 |

## 六、成熟参考

- **Qt 透明悬浮窗**：社区大量桌宠/悬浮字幕案例使用同一套 `WA_TranslucentBackground + FramelessWindowHint + Tool + WindowStaysOnTopHint + 点击穿透` 组合，属成熟路径（调研样本：CSDN 桌宠/悬浮字幕/透明叠加窗口系列文章，2025-2026）。
- **pystray**：跨平台托盘事实标准，Windows 原生 win32 后端，支持动态菜单与 `run_detached()`；本仓旧实现已验证可用。
- **openWakeWord / sherpa-onnx KWS**：开源唤醒词两条主流路线（前者英文生态最好、模型 ~200KB；后者中文 zipformer 成熟），作为二期离线唤醒备选。
- **Windows Terminal CLI**：`wt.exe -d <dir>` 支持指定启动目录与 profile，适合作为可选终端宿主。

## 七、结论

1. **技术路线可行，且大部分能力仓库已有**：语音闭环、唤醒词、互斥锁、RMS、播报中枢全部现成，本次主要是"加壳"。
2. **架构必须双进程**：托盘常驻进程（pythonw）+ 终端 REPL 进程，靠 `mic_lock` 互斥；"关闭终端后常驻"是双进程的自然结果，不是单进程续命。
3. **UI 选型 Qt（PySide6）**：唯一能同时满足逐像素透明、点击穿透、流畅粒子、不占任务栏的方案；tkinter/pywebview/Electron 均不达标或有历史包袱。
4. **粒子性能有明确红线**：小窗口、30fps、静默隐藏、禁用模糊——这是本仓已有事故的直接教训。
5. **最大不确定性在"效果调优"而非"能不能做"**：反应炉粒子的视觉手感需要 2~3 轮实机调参。
6. 建议按「托盘常驻 → 粒子 UI → 终端启动器 → 唤醒/互斥打磨」四阶段推进，先让"关窗不死 + 能播报"跑通，再上视觉。

详细实施方案见 `docs/plans/voice/resident-tray-voice-plan.md`。
