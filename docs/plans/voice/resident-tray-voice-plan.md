# 实施计划：终端本体常驻形态（托盘 + 反应炉粒子 + 终端启动器）

> 日期：2026-12-02 ｜ 作者：aceFelix ｜ 状态：**P0–P3 已实施，P4 测试与文档随交付同步**（实施记录见文末附录 F）
> 调研依据：`docs/research/resident-tray-voice.md`（同级 research 目录）
> 前置约定：jarvis-desktop 暂停更新，本期不依赖、不改动桌面仓。

## 一、目标与验收标准

### 1.1 交付形态

```text
桌面快捷方式
   │ 双击
   ▼
终端选择器（cmd / PowerShell / pwsh / Git Bash / Windows Terminal）
   │ 选中 → 在 [resident] workdir（默认工作目录）打开终端并跑 jarvis REPL
   ▼
终端 REPL ──关闭窗口──▶ 托盘进程不受影响，继续常驻
                          │ 右键菜单
                          ├── Jarvis voice  → 蓝色反应炉粒子 + 半双工语音（voice_loop）
                          ├── Friday talk   → 绿色反应炉粒子 + 全双工语音（realtime_talk）
                          ├── 打开终端…
                          ├── 重载配置
                          └── 退出
```

### 1.2 硬性验收标准

| # | 验收项 | 判据 |
|---|---|---|
| 1 | 终端启动 | 双击快捷方式 → 选择终端 → 在配置的默认工作目录打开并自动运行 `jarvis` |
| 2 | 关窗常驻 | 关闭终端窗口后托盘图标仍在，播报功能正常 |
| 3 | 两模式互斥 | Jarvis voice 与 Friday talk 同时只能激活一个；菜单勾选态实时正确 |
| 4 | 粒子显示 | 屏幕居中 360×360 反应炉，Jarvis 电光蓝 / Friday 荧光绿 |
| 5 | 音波驱动 | 用户说话与 TTS 播报时粒子随 RMS 波动（肉眼可见、无卡顿） |
| 6 | 静默隐藏 | 静默 `idle_hide_seconds`（默认 3s）后窗口完全隐藏，鼠标可正常操作下层软件 |
| 7 | 播报 | 定时提醒/简报/截止日期：托盘气泡 + TTS 朗读；语音会话忙时只气泡不朗读 |
| 8 | 跨进程互斥 | 终端 `/voice` 占用时，托盘语音启动被拒并提示占用者；反之亦然 |
| 9 | 性能 | 静默（窗口隐藏）CPU ≈ 0%；说话动画期间 CPU < 5%（i5-12400 基准） |
| 10 | 可诊断 | 常驻进程所有异常落 `~/.jarvis/logs/resident.log`；单实例防重复启动 |

## 二、架构设计（决策已定，开发不再选型）

### 2.1 进程与线程拓扑

```text
┌─ 终端进程（jarvis REPL，console）──────────┐   ┌─ 常驻进程（pythonw -m agent.resident）────┐
│ RichCLI + QueryLoop                        │   │ Qt 主循环（唯一 UI 线程）                   │
│ /voice → voice_loop（终端内显示，无 UI）    │   │  ├ QSystemTrayIcon（菜单/气泡）            │
│ /talk  → realtime_talk（终端内）            │   │  ├ ReactorWindow（透明粒子，30fps）        │
│ 语音期间持 ~/.jarvis/voice.lock             │   │  └ LevelBridge（RMS 信号）                 │
└────────────────────────────────────────────┘   │ 语音线程（QThread）：voice_loop / talk      │
              ▲  互斥：mic_lock（已有）            │ 播报线程：ProactiveHub（本地队列）          │
              └──────────────────────────────────▶│ 同样持 voice.lock                         │
                                                  └───────────────────────────────────────────┘
```

- **双进程必须**：Windows 关闭控制台 = CTRL_CLOSE_EVENT + 约 5 秒强杀，单进程无法可靠转托盘（详见调研 3.1）。
- **常驻进程无控制台**：用 `pythonw.exe -m agent.resident` 启动；`jarvis --resident` 作为开发期等价入口（有控制台，便于调试）。
- **Qt 独占主线程**：托盘、粒子窗口、菜单都在 Qt 主循环；语音与播报各自后台线程，经 Qt 信号（queued connection）回主线程更新 UI。
- **语音互斥零新增**：`voice_loop` 与 `realtime_talk` 内部已调用 `acquire_voice_lock()`，托盘宿主只负责把失败信息转成托盘气泡 + 菜单状态回滚。

### 2.2 新增模块（全部新建，不改动现有语音链路）

| 文件 | 职责 | 预估行数 |
|---|---|---|
| `agent/resident/__init__.py` | 包标记 + 版本注记 | ~10 |
| `agent/resident/__main__.py` | `pythonw -m agent.resident` 入口，转 `app.main()` | ~30 |
| `agent/resident/app.py` | ResidentApp 装配：单实例 → 日志 → Qt App → 托盘 → 播报 → 语音 → 退出清理 | ~220 |
| `agent/resident/tray.py` | QSystemTrayIcon + 菜单（两语音模式勾选、打开终端、重载配置、退出） | ~200 |
| `agent/resident/voice_host.py` | 语音宿主：Jarvis voice（voice_loop 适配器）/ Friday talk（realtime_talk 适配器），状态 → Qt 信号 | ~260 |
| `agent/resident/window.py` | ReactorWindow：透明/置顶/点击穿透/居中/显隐 | ~180 |
| `agent/resident/particles.py` | 粒子模型与 QPainter 绘制（纯计算与绘制分离，可单测） | ~250 |
| `agent/resident/level.py` | LevelBridge：RMS → 5~8 帧滑动平均 → Qt Signal(float) | ~90 |
| `agent/resident/proactive_host.py` | ProactiveHub 轻量宿主：本地 queue → 托盘气泡 + TTS 朗读（忙时跳过） | ~160 |
| `agent/resident/single_instance.py` | 单实例检测（pid 文件 + TTL，复用 mic_lock 的免 `os.kill` 思路） | ~80 |
| `agent/resident/logging.py` | `~/.jarvis/logs/resident.log` 文件日志 + 轮转 | ~60 |
| `agent/resident/shells.py` | 终端探测（cmd/powershell/pwsh/gitbash/wt），纯函数 | ~120 |
| `agent/resident/launcher.py` | tkinter 终端选择框 + 以 workdir 打开终端并运行 jarvis | ~180 |
| `agent/resident/shortcut.py` | 桌面 .lnk 创建/删除 + 可选开机自启（取回旧 autostart 逻辑改造） | ~180 |

单文件均 < 300 行，满足 900 行上限。

### 2.3 对现有代码的改动（最小化）

| 文件 | 改动 |
|---|---|
| `agent/config/settings.py` | 新增 `[resident]` 字段（见 2.4） |
| `agent/config/config_specs.py` | 新增 resident 配置项（`auto`/`confirm` 分级 + apply_mode） |
| `agent/config/catalog.py` | 补字段说明（否则 `ConfigExplain` 报"未纳管"） |
| `agent/main.py` | 新增 `--resident` / `--launcher` / `--install-shortcut` 三个参数分支（各 3~5 行） |
| `pyproject.toml` | 新增 extras `resident = ["PySide6>=6.5"]`（托盘用 Qt 自带 `QSystemTrayIcon`，不引 pystray） |
| `docs/architecture/08-Daemon模式.md` | 从"退役记录"补一节"终端本体常驻形态（v2.7）" |
| `README.md` / `USER_GUIDE.md` / `CHANGELOG.md` | 新入口、新配置、新依赖说明 |

**不动的**：`voice_loop`、`realtime_talk`、`mic_lock`、`wake_words`、`dsp.rms`、`ProactiveHub` 主体逻辑——全部按现有接口复用。

### 2.4 配置设计（`[resident]` 域）

```toml
[resident]
enabled = false            # 总开关；false 时 --resident 直接退出，零副作用
wake_on_start = false      # 常驻即进入语音待命（显式开启，隐私考虑）
particle_theme = "jarvis"  # jarvis=电光蓝 / friday=荧光绿（菜单切换时同步语音模式）
particle_style = "reactor" # reactor=SVG 反应炉 / particles=现有三层粒子
particle_size = 360        # 反应炉直径（px），上限 480
particle_fps = 30          # 动画帧率，上限 30（性能红线）
idle_hide_seconds = 3      # 静默多久后彻底隐藏窗口
default_terminal = "auto"  # auto/cmd/powershell/pwsh/gitbash/wt
default_workdir = ""       # 空 = 复用现有 workdir 解析（~/.jarvis 配置）
log_max_kb = 512           # resident.log 轮转阈值
```

`apply_mode` 建议：`particle_*` / `idle_hide_seconds` 为 `restart`（Qt 装配期快照）；`default_terminal` / `default_workdir` 为 `live`；`enabled` / `wake_on_start` 为 `restart`。

## 三、分阶段实施

### 阶段 P0：地基（1~2 天）

1. 建 `agent/resident/` 包骨架：`__main__.py`、`app.py`（空 Qt 托盘）、`logging.py`、`single_instance.py`；
2. `[resident]` 配置域接入（settings + config_specs + catalog + example toml）；
3. `pyproject.toml` 新增 extras `resident = ["PySide6>=6.5"]`，并加入 `all`；
4. `agent/main.py` 增加 `--resident` 分支。

**验收**：`pythonw -m agent.resident` 起一个空托盘图标；二次启动被单实例拦下并写日志；`jarvis --resident` 可调试运行。

### 阶段 P1：托盘常驻 + 播报 + 双语音模式（3~4 天）

1. `tray.py`：菜单结构（Jarvis voice / Friday talk / 打开终端 / 重载配置 / 查看日志 / 退出），勾选态与语音状态双向同步，每次状态变化**显式刷新菜单**（旧坑）；
2. `voice_host.py`：
   - Jarvis voice：照 `serve/engine/engine_voice.py` 的宿主模式接 `voice_loop`（`build_default_registry()` + `_build_provider` + QueryLoop + `VoiceSessionEvents` 适配器）；
   - Friday talk：接 `realtime_talk`，事件适配到 Qt 信号；
   - 互斥：`acquire_voice_lock()` 失败 → 托盘气泡提示"被 PID xxxx（终端 /voice 或另一实例）占用"；
3. `proactive_host.py`：构造 `ProactiveHub(settings, local_queue, busy_probe=voice_active)`，消费端 → `tray.showMessage()` + TTS 朗读；
4. 托盘首次常驻气泡："JARVIS 已转入托盘，右键选择语音模式"。

**验收**：关终端后托盘仍在；菜单可切换两模式且互斥；到点提醒气泡 + 朗读；终端 `/voice` 与托盘语音互斥提示正确。

### 阶段 P2：反应炉粒子 UI（3~5 天）

1. `window.py`：`FramelessWindowHint | WindowStaysOnTopHint | Tool` + `WA_TranslucentBackground` + `WindowTransparentForInput`，`QScreen.availableGeometry` 居中，`devicePixelRatio` 缩放；
2. `particles.py`：核心圆 + 三层粒子环 + 呼吸光晕；RMS 映射半径扩散/亮度/旋转速度；双主题色板；
3. `level.py`：语音线程每帧算 `dsp.rms()` → 滑动平均 → `Signal(float)`；
4. 状态联动：`STATE_LISTENING/SPEAKING` → `show()` + 动画；`STATE_STANDBY` 超 `idle_hide_seconds` → `hide()` 停 QTimer；`STATE_EXITED` → 隐藏；
5. 性能自检：`QTimer` 限 30fps；隐藏时**停表**（不空转）。

**验收**：验收项 4/5/6/9 全过；连续对话 30 分钟无 CPU 爬升、无内存增长。

### 阶段 P3：终端启动器 + 快捷方式（2~3 天）

1. `shells.py`：探测顺序 cmd（`%COMSPEC%`）→ powershell → pwsh → Git Bash（注册表 + 常见路径）→ Windows Terminal（`where wt`），返回 (名称, 启动命令, 图标)；
2. `launcher.py`：tkinter 单选对话框（记住上次选择，写回 `default_terminal`）；确认后 `subprocess.Popen(cwd=workdir, creationflags=CREATE_NEW_CONSOLE)`，终端内自动执行 `jarvis`；
3. launcher 启动时先确保托盘进程在跑（单实例检测 → 不在则 `pythonw -m agent.resident` 拉起，静默）；
4. `shortcut.py`：取回旧 `autostart.py` 的 Shell Folders 读路径 + `.lnk` 创建，指向 `pythonw -m agent.resident.launcher`（或 `jarvis --launcher`），图标用现有品牌资源；Win11 写 AppUserModelID 保证任务栏图标正确；
5. `jarvis --install-shortcut` / `--uninstall-shortcut` 收尾。

**验收**：验收项 1/2 全过；中文路径、含空格路径可用；重复双击快捷方式不产生多个常驻进程。

### 阶段 P4：测试与文档（2~3 天）

- 单测（`tests/resident/`）：`test_shells.py`（探测优先级、缺失终端降级）、`test_particles.py`（粒子数量/半径映射/RMS 边界）、`test_level.py`（平滑与钳制）、`test_single_instance.py`（并发抢锁）、`test_resident_config.py`（配置解析与默认值）；
- 手动走查清单：`docs/test/resident-manual-checklist.md`（托盘/粒子/互斥/关窗/中文路径/多屏）；
- 文档：`08-Daemon模式.md` 补新形态、README/USER_GUIDE/CHANGELOG 同步、`configs/settings.example.toml` 补 `[resident]`。

**验收**：`pytest` 全绿；走查清单全过；文档无死链。

## 四、依赖与打包

```toml
resident = [
    "PySide6>=6.5",   # 托盘 + 透明粒子窗口（LGPL，pip 安装）
]
```

- 不引入 pystray：托盘用 `QSystemTrayIcon`，与粒子窗口共用同一 Qt 主循环；
- 不引入 openWakeWord：一期复用现有 `wake_words`（ASR + 拼音）；
- `all` extras 增加 `jarvis-agent[resident]`；
- 打包（PyInstaller/Inno）适配另立计划，本期只保证 pip 安装可用。

## 五、风险与回滚

| 风险 | 缓解 |
|---|---|
| Qt 透明窗口 CPU 高 | 360×360 小窗 + 30fps + 隐藏停表 + 无模糊（调研 3.3 红线） |
| pyaudio 多实例崩溃 | 单进程复用唯一实例；跨进程靠 mic_lock |
| pythonw 异常不可见 | 全部落 resident.log；启动失败写诊断并弹 MessageBox 兜底 |
| 双进程配置不一致 | 托盘菜单"重载配置"；Settings 文件为唯一真源 |
| 杀软误报 | 不 hook 不注入；安装文档注明加白 |

**回滚**：`[resident] enabled=false` 即完全回到现状（新代码是独立包，不装 extras 不触发）；`--resident` 参数保留但不启用。

## 六、不在本期范围

- 离线/省电唤醒词（openWakeWord / sherpa-onnx KWS）——二期；
- 全局热键唤起——归未来桌面端/系统层；
- 粒子窗口拖拽/缩放/多屏分别显示；
- 与 jarvis-desktop 的任何联动；
- 安装包（exe/msi）集成。

## 七、审阅确认点（请先生拍板）

1. **托盘用 Qt 自带（QSystemTrayIcon）还是复活 pystray？** 计划按 Qt 一体推进（少一个依赖、少一套循环）。
2. **`wake_on_start` 默认关**（首次需手动开启语音待命），是否接受？
3. **粒子窗口尺寸 360px、30fps、静默 3 秒隐藏**，是否作为默认值？
4. **Friday talk 走现有 `realtime_talk`（全双工）**，与 Jarvis voice（半双工 `voice_loop`）并存，是否符合预期？
5. 阶段顺序「托盘常驻 → 粒子 → 启动器 → 测试」是否认可？若想先看到粒子效果，可把 P2 提到 P1 前（代价：播报能力后置）。

审阅通过后按 P0→P4 推进，每阶段结束提交一次可验收的增量。

---

## 附录 A：P0 实施细化（2026-12-02，文档先行）

> 本附录是 P0 动工前的设计确认稿。P0 只做「地基」：包骨架 + 配置域 + 单实例 + 日志，**不含托盘菜单业务、不做粒子、不接语音**。

### A.1 两处 900 行上限的拆分决策

`settings.py`（900 行）与 `config_specs.py`（859 行）都已贴线，新配置域不能直接往里堆：

| 文件 | 拆分方式 | 结果 |
|---|---|---|
| `settings.py` | 新增 `agent/config/settings_resident.py`：`ResidentFields` dataclass 基类承载 9 个 `[resident]` 字段，`Settings` 改为继承；同时把已有的 5 行括号 import 压缩为 1 行 | 897 行 |
| `config_specs.py` | 新增 `agent/config/config_specs_resident.py`：`RESIDENT_SPECS` 元组；沿用 `config_specs_llm.py` 已验证的「模块末尾延迟导入」模式，`CONFIG_SPECS = _BASE_SPECS + LLM_SPECS + RESIDENT_SPECS` | 约 815 行 |

两处都只是「按职责拆出新文件」，不改动既有字段、默认值与校验语义；`with_overrides` 用 `Settings(**{**self.__dict__, **data})` 构造，dataclass 继承完全兼容。

### A.2 配置字段（P0 落地 9 项）

| 协议键 | TOML | Settings 字段 | kind | tier | apply_mode | 默认 |
|---|---|---|---|---|---|---|
| `resident_enabled` | `[resident] enabled` | `resident_enabled` | bool | confirm | restart | false |
| `resident_wake_on_start` | `[resident] wake_on_start` | `resident_wake_on_start` | bool | confirm | restart | false |
| `particle_theme` | `[resident] particle_theme` | `resident_particle_theme` | enum(jarvis/friday) | auto | restart | jarvis |
| `particle_style` | `[resident] particle_style` | `resident_particle_style` | enum(reactor/particles) | auto | restart | reactor |
| `particle_size` | `[resident] particle_size` | `resident_particle_size` | int | auto | restart | 360 |
| `particle_fps` | `[resident] particle_fps` | `resident_particle_fps` | int | auto | restart | 30 |
| `idle_hide_seconds` | `[resident] idle_hide_seconds` | `resident_idle_hide_seconds` | float | auto | live | 3.0 |
| `default_terminal` | `[resident] default_terminal` | `resident_default_terminal` | enum(auto/cmd/powershell/pwsh/gitbash/wt) | auto | live | auto |
| `default_workdir` | `[resident] default_workdir` | `resident_default_workdir` | str | auto | live | "" |
| `log_max_kb` | `[resident] log_max_kb` | `resident_log_max_kb` | int | auto | live | 512 |

分级理由：`enabled` / `wake_on_start` 涉及「常驻与麦克风」，归 confirm；`particle_*` 纯表达层归 auto；`particle_*` 是 Qt 装配期快照故 restart，其余 live（`idle_hide_seconds` 每帧现读）。

### A.3 `--resident` 参数位置调整

> **2026-12-02 已接入**：`main.py` 拆分后（argparse → `agent/cli_args.py`，
> 入口路由 → `agent/cli_dispatch.py`），现提供 `jarvis --resident`、
> `--launcher`、`--install-shortcut`、`--uninstall-shortcut`；模块入口
> （`python -m agent.resident`）仍保留。以下为拆分前的历史说明：

`agent/main.py` 已 901 行（超上限），P0 不再往里加分支。P0 入口为：

```powershell
python -m agent.resident        # 开发期（有控制台，日志同时可见）
pythonw -m agent.resident       # 生产形态（无控制台）
```

`jarvis --resident` 快捷参数移到 P1，届时先按 `code-structure` 规则对 `main.py` 做一次拆分（把 argparse 与入口分发抽成独立模块）再接入。

### A.4 P0 文件清单

| 文件 | 职责 |
|---|---|
| `agent/config/settings_resident.py` | `ResidentFields` dataclass 基类（9 字段） |
| `agent/config/config_specs_resident.py` | `RESIDENT_SPECS`（9 项真源表） |
| `agent/resident/__init__.py` | 包说明 |
| `agent/resident/__main__.py` | `python -m agent.resident` 入口 |
| `agent/resident/app.py` | ResidentApp：单实例 → 日志 → Qt 托盘骨架 → 退出清理 |
| `agent/resident/logging.py` | `~/.jarvis/logs/resident.log`（轮转阈值读 `[resident] log_max_kb`） |
| `agent/resident/single_instance.py` | 单实例守卫（pid + 时间戳 + TTL，免 `os.kill`） |
| `tests/resident/test_single_instance.py` | 抢锁/过期接管/重复释放 |
| `tests/resident/test_resident_config.py` | TOML → 字段映射、默认值、ConfigSpec 一致性 |

对既有文件的改动：`settings.py`（import 压缩 + 继承）、`config_specs.py`（末尾合并）、`settings_domains.py`（+1 个域映射）、`catalog.py`（SECTION_DOCS +1 行）、`configs/settings.example.toml`（+`[resident]` 段）、`pyproject.toml`（+extras `resident` 与 `all`）。

### A.5 P0 验收（用户自测步骤）

```powershell
# 1. 装依赖（仅新增 PySide6）
.\.venv\Scripts\pip.exe install "PySide6>=6.5"

# 2. 启动空托盘（有控制台，便于看日志）
.\.venv\Scripts\python.exe -m agent.resident
# 预期：底部托盘出现 JARVIS 图标，右键菜单含「Jarvis voice / Friday talk（P1 接入）」
#       与「退出」；退出后托盘图标消失

# 3. 单实例：第二个进程应被拦下并写日志
.\.venv\Scripts\python.exe -m agent.resident
# 预期：提示「已有实例在运行」后立即退出

# 4. 日志与配置
Get-Content $env:USERPROFILE\.jarvis\logs\resident.log -Tail 20
.\.venv\Scripts\python.exe -m pytest tests/resident -q
```

验收通过后再进入 P1（托盘菜单业务 + 播报 + 双语音模式）。

---

## 附录 B：P1 实施细化（2026-12-02，文档先行）

> P1 目标：托盘菜单能真正开启/关闭两种语音模式，主动播报在常驻进程内工作。**不做粒子（P2）、不做终端启动器（P3）。**

### B.1 组成与线程模型

| 模块 | 职责 | 线程 |
|---|---|---|
| `tray.py`（新增） | QSystemTrayIcon + 菜单；两项语音模式勾选态、状态文字、打开日志、退出 | Qt 主线程 |
| `voice_host.py`（新增） | 语音宿主：Jarvis voice（`voice_loop`）/ Friday talk（`RealtimeTalk`）；单飞互斥、启动/停止、状态回调 | 每种模式一个后台线程（自带 asyncio 循环） |
| `proactive_host.py`（新增） | `ProactiveHub` + 本地 `queue.Queue` → 托盘气泡；TTS 朗读由 hub 自己起线程，`busy_probe` 传入语音活动态 | 调度线程（hub 内部） |
| `session.py`（新增） | 半双工所需的 Agent 栈：provider / registry / orchestrator / QueryLoop / ToolContext | 启动时一次装配 |
| `ui.py`（新增） | `ResidentUI`：工具与语音引擎需要的 ui 鸭子类型（写日志、无法交互时如实回退） | 随调用方 |
| `app.py`（改造） | 装配顺序：单实例 → 日志 → Qt → 托盘 → 播报 → 语音宿主 → 退出清理 | 主线程 |

### B.2 状态机（进程内单飞）

```text
idle ──点 Jarvis voice──▶ jarvis（voice_loop：聆听/思考/播报/待机）
  ▲                          │
  │◀──点同一项/另一项────────┘（先停旧，再起新）
friday（RealtimeTalk：全双工）
```

- 互斥两层：进程内 `VoiceHost` 单飞（切模式先 `stop()` 旧模式）；跨进程由 `voice_loop` / `RealtimeTalk` 内部的 `mic_lock` 拒掉，`on_error` 转托盘气泡。
- 状态来源：Jarvis voice 走 `VoiceSessionEvents.on_state`（六态）；Friday talk 走 ui 协议 `on_status`。两者统一映射为托盘 tooltip 文案与菜单项后缀（如「Jarvis voice（聆听中）」）。
- 停止方式：菜单点同一项 → `stop_event.set()` + `stt._request_stop()`（打断阻塞录音）；Friday → `rt.stop()`。托盘退出时同样先停语音再退进程。

### B.3 会话能力边界（P1）

- 半双工贾维斯：`build_default_registry()` 全量内置工具 + ToolSearch；**不接 MCP / harness**（它们在 P4 补齐，托盘日志会明说）。
- Friday talk：沿用 `RealtimeTalk` 默认（4 个内置工具）；委派联动默认关，开启需 `[realtime_talk] delegate_enabled=true` 且宿主提供 provider/registry（已在装配中传入）。
- `ResidentUI`：`info/warn/error` 写 resident.log；`ask_user` 无法弹窗时返回空串并告警（AskUser 类工具在无交互宿主下如实失败，不假装成功）。

### B.4 播报

`ProactiveHub(settings, local_queue, busy_probe=voice_active)`：
- 事件 → 托盘 `showMessage`（kind 决定标题前缀）；
- TTS 朗读由 hub 的 `_spawn_tts` 负责，`busy_probe` 返回 True（语音会话进行中）时自动跳过，不抢麦；
- 调度/感知/任务脊柱的启停全部沿用 hub 现成生命周期，退出时 `hub.stop()`。

### B.5 新增文件与改动

| 文件 | 预估行数 |
|---|---|
| `agent/resident/tray.py` | ~260 |
| `agent/resident/voice_host.py` | ~280 |
| `agent/resident/proactive_host.py` | ~120 |
| `agent/resident/session.py` | ~110 |
| `agent/resident/ui.py` | ~90 |
| `tests/resident/test_voice_host.py` | ~90（状态机与互斥的纯逻辑，不碰音频） |
| `tests/resident/test_ui.py` | ~40 |

### B.6 P1 验收（用户自测）

```powershell
# 前置：P0 已开启 [resident] enabled = true，且已配好语音 Key（dashscope）
cd e:\2.MyProjects\MyAgentChat\J.A.R.V.I.S\jarvis
.\.venv\Scripts\python.exe -m agent.resident
```

1. 右键托盘 → **Jarvis voice** → 听到开场提示，说「贾维斯」唤醒、正常对话，说「退下」进待机；再点菜单同一项 → 停止。
2. 右键托盘 → **Friday talk** → 直接说话即可对话（全双工）；再点菜单 → 停止。
3. 两项互斥：Jarvis voice 运行中点 Friday talk → 应先停旧再起新，不出现双开麦。
4. 终端另开一个 `jarvis` 跑 `/voice`，再点托盘 Jarvis voice → 应提示「语音锁被 PID xxx 占用」并回到 idle。
5. 播报：把某个提醒设到 1 分钟后（或直接调用 `ProactiveHost` 注入测试事件），到点应弹托盘气泡并朗读；语音会话进行中只弹气泡不朗读。
6. 退出：右键 → 退出，进程干净结束（resident.log 有退出记录，锁文件已删）。

验收通过后再进入 P2（反应炉粒子 UI）。

---

## 附录 C：P2 实施细化（2026-12-02，文档先行）

> P2 目标：屏幕居中浮现反应炉粒子；说话时随音波波动，静默自动隐藏且完全不挡鼠标。

### C.1 组件与数据流

| 组件 | 职责 |
|---|---|
| `agent/audio/level_hub.py`（新增） | 进程级电平总线：`feed(level)` / `latest()`；提供 `rms16(bytes)`（复用 `dsp.rms`） |
| `agent/voice/tts.py`（改） | `_PlaybackCallback.on_data` 写扬声器前 `level_hub.feed(...)`（播报电平） |
| `agent/voice/stt/qwen.py`（改） | 录音帧 `stream.read` 后 `level_hub.feed(...)`（聆听电平） |
| `agent/resident/ui.py`（改） | Friday 的 `on_volume` 转给 `level_hub.feed`（实时引擎已算好 RMS） |
| `agent/resident/particles.py`（新增） | 粒子纯模型：三层环 + 核心，`step(dt, level)` 只算不画（可单测） |
| `agent/resident/window.py`（新增） | 透明置顶点击穿透窗口，30fps 定时器，状态→显隐，`paintEvent` 画粒子 |
| `agent/resident/app.py`（改） | 创建 `ReactorWindow`；`bridge.state` 经 QueuedConnection 驱状态 |

数据流：`TTS/STT/Friday → level_hub.feed → ReactorWindow._tick 读 latest() → 粒子 step/paint`。

### C.2 状态 → 表现映射

| 语音状态 | 窗口 | 粒子 |
|---|---|---|
| listening / dialog | show | 呼吸节奏 + 麦克风电平驱动波纹 |
| thinking | show | 内环收缩、转速提升（不依赖电平） |
| speaking / connecting | show | 播报电平驱动半径/亮度 |
| standby | 静默 `idle_hide_seconds`（默认 3s）后 hide | 淡出 |
| idle / exited / 已停止 | hide | 停表 |

主题色：jarvis 电光蓝 `#4FC3F7`；friday 荧光绿 `#69F0AE`（随当前语音模式）。

### C.3 性能红线（逐条对应本仓已有事故）

- 窗口固定 `resident_particle_size`（默认 360，上限 480），**不做全屏**；
- 帧率 `resident_particle_fps`（默认 30，上限 30）；
- `hide()` 时**停表**（不空转），`show()` 才启动；
- 不用模糊/阴影特效，只用 QPainter 画圆点与径向渐变；
- 点击穿透 `WindowTransparentForInput`，不抢焦点 `WA_ShowWithoutActivating`。

### C.4 验收（用户自测）

1. 托盘点 **Jarvis voice** → 屏幕中央出现蓝色反应炉；说话时粒子随声音波动；
2. 说「退下」进入待机 → 约 3 秒后窗口消失；
3. 待机时喊「贾维斯」→ 窗口重新出现且粒子恢复；
4. 粒子显示时**鼠标可正常点到下层软件**（点击穿透）；
5. 点 **Friday talk** → 同样效果但为荧光绿色；
6. 静默时任务管理器 CPU ≈ 0%；说话时 < 5%（i5 基准）；
7. 退出托盘 → 窗口一并关闭，无残留进程。

验收通过后再进入 P3（终端启动器 + 桌面快捷方式）。

---

## 附录 D：Friday talk 待机唤醒（2026-12-02，文档先行）

> 需求：Friday talk 说「退下」后不退出，而是断开实时连接进待机；喊「星期五」后重连继续对话。终端 `/talk` 与托盘共用同一实现，先终端实测再托盘验收。

### D.1 状态机

```text
连接中 ──连接成功──▶ 对话（全双工）
   ▲                    │ 说「退下」→ end_conversation（宽限 8s 等告别语）
   │                    ▼
   └────喊「星期五」── 待机（断开实时连接，本地 STT 短录音匹配唤醒词）
                        │ ESC / 托盘停止
                        ▼
                      退出
```

### D.2 实现要点

| 项 | 方案 |
|---|---|
| 会话循环 | `RealtimeTalk.run()` 拆为 `_run_once()`（原有单次会话）+ 外层循环；`_run_once` 返回 `standby` / `exit` / `error` |
| 退下识别 | 复用现有 `end_conversation` 工具与 8s 告别宽限；在 `_request_graceful_stop` 里置 `self._ended_by_tool=True`，循环据此判断“进待机”还是“退出” |
| 待机听唤醒 | `create_stt(api_key, model)` + `stt.listen(max_seconds=6, hotwords="星期五")`，用 `wake_words.matches_wake` 匹配（字面 + 拼音，要求整句 ≤12 字） |
| 唤醒词 | 常量 `("星期五", "friday")`；与贾维斯的「贾维斯」区分（不误唤醒另一个） |
| 麦克风/锁 | 语音锁从 `_run_once` 上提到 `run()` 外层：待机期间仍持锁，避免终端 `/voice` 或另一实例抢麦 |
| 停止 | 待机期间 `RealtimeTalk.stop()` 置 `_stop_requested`；终端 ESC 每轮检查（`keyboard.is_pressed`） |
| 重连 | 唤醒后重建 PyAudio/连接/工具（新会话）；**上下文不保留**（实时会话记忆在服务端） |

### D.3 延迟构成（诚实口径）

用户说完「星期五」→ 服务端 VAD 判停（~1.5s）→ ASR 返回文本（~0.3s）→ 重连握手 + session.update（~0.5~1s）→ 可对话。
**合计约 2~3 秒**；比持续连接多这一下，与贾维斯待机唤醒同一量级（后者无需重连）。

### D.4 终端实测步骤（优先）

```powershell
cd e:\2.MyProjects\MyAgentChat\J.A.R.V.I.S\jarvis
.\\.venv\\Scripts\\python.exe -m jarvis   # 或已安装的 jarvis
# 进入后：
/talk
```

1. 正常对话一轮 → 说「退下」→ 应听到告别，然后终端提示「待机中，喊「星期五」唤醒」；
2. 直接说「星期五」→ 约 2~3 秒后应提示「已唤醒，重新连接…」并回到对话；
3. 待机时按 **ESC** → 彻底退出（不回对话）；
4. 重复待机/唤醒两轮，确认每次都稳定。

### D.5 托盘验收

右键 → Friday talk → 对话 → 说「退下」（气泡/日志显示待机）→ 喊「星期五」→ 重连成功；待机时不占实时计费，粒子窗在待机 3s 后隐藏，唤醒后重新出现。

---

## 附录 E：P3 实施细化（2026-12-02，文档先行）

> 目标：桌面快捷方式 → 选择终端（cmd / PowerShell / pwsh / Git Bash / Windows Terminal）→ 在默认工作目录打开并运行 `jarvis` REPL；启动前确保托盘进程在跑。

### E.1 组件

| 文件 | 职责 |
|---|---|
| `agent/resident/shells.py`（新增） | 终端探测与启动命令构造（纯函数，可单测） |
| `agent/resident/launcher.py`（新增） | tkinter 选择对话框 → 启动终端并运行 jarvis；启动前确保托盘进程 |
| `agent/resident/shortcut.py`（新增） | 桌面 `JARVIS.lnk` 创建/删除/状态；图标用 PIL 生成到 `~/.jarvis/jarvis.ico` |
| `tests/resident/test_shells.py` | 探测优先级、命令构造（cmd/powershell/pwsh/gitbash/wt、带空格路径） |
| `tests/resident/test_shortcut_paths.py` | 桌面/启动夹路径与 lnk 路径计算（不实际创建） |

入口（不改 `main.py`，它已超 900 行）：

```powershell
python -m agent.resident.shortcut install     # 创建桌面快捷方式
python -m agent.resident.shortcut uninstall   # 删除
python -m agent.resident.shortcut status      # 查看状态
pythonw -m agent.resident.launcher            # 快捷方式指向这里
```

### E.2 终端探测与启动命令

| 终端 | 探测 | 启动命令（workdir = 默认工作目录） |
|---|---|---|
| cmd | `%COMSPEC%` | `cmd.exe /k "cd /d \"<dir>\" && <jarvis>"` |
| Windows PowerShell | `where powershell` | `powershell.exe -NoExit -Command "Set-Location -LiteralPath '<dir>'; <jarvis>"` |
| PowerShell 7 | `where pwsh` | 同上（pwsh.exe） |
| Git Bash | `git-bash.exe` / `Program Files\Git\bin\bash.exe` | `git-bash.exe -c "cd '<dir>' && <jarvis>; exec bash"` |
| Windows Terminal | `where wt` | `wt.exe -d <dir> cmd.exe /k <jarvis>` |

`<jarvis>` 解析：优先 `shutil.which("jarvis")`，否则当前解释器 `"<python.exe>" -m agent.main`（源码环境可用）。

### E.3 快捷方式与托盘联动

- `.lnk` 目标：`pythonw.exe -m agent.resident.launcher`（无控制台）；图标：`~/.jarvis/jarvis.ico`（PIL 画电光蓝反应炉，与托盘图标同一套色）；
- 双击快捷方式：先检查单实例锁（`~/.jarvis/resident.lock` 未过期）→ 不在则 `pythonw -m agent.resident` 静默拉起 → 弹终端选择 → 启动终端；
- 终端关闭不影响托盘（双进程架构）；重复双击不会起第二个托盘。

### E.4 验收

1. 双击桌面 JARVIS 图标 → 弹出终端选择框（列出本机已安装的终端，默认选中 `[resident] default_terminal`）；
2. 任选一个 → 在默认工作目录打开终端并自动运行 `jarvis` REPL；托盘图标同时出现；
3. 关闭终端 → 托盘仍在，播报正常；
4. 再次双击快捷方式 → 不产生第二个托盘进程；
5. 中文/含空格路径的 workdir 能正确启动。

---

## 附录 F：实施记录与偏差（2026-12-02）

> 各阶段按附录 A~E 落地；本附录只记录「与计划不一致的地方」与「验证口径」，不重复实现细节。
> 完整形态说明已入架构文档：[`docs/architecture/08-Daemon模式.md`](../../architecture/08-Daemon模式.md) §2.1。

### F.1 交付对照

| 阶段 | 交付 | 备注 |
|---|---|---|
| P0 | `agent/resident/` 包骨架、`[resident]` 9 项、extras `resident`、`--resident` | `cli_dispatch.py` 转调，不进 REPL 装配 |
| P1 | 托盘菜单 + 双语音单飞 + 主动播报 + 气泡 + `ResidentUI` | 单飞互斥在 `VoiceHost`，跨进程靠 `mic_lock` |
| P2 | `level_hub` + `particles` + `window` + 状态联动 + 隐藏停表 | 计划里的 `level.py` 改为进程级总线 `audio/level_hub.py` |
| P3 | `shells` / `launcher` / `shortcut` + 四个 CLI 参数 | 快捷方式指向 `pythonw -m agent.resident.launcher` |
| P4 | `tests/resident/` 11 个文件、走查清单、架构/README/CHANGELOG | 走查清单：[`docs/test/resident-testing.md`](../../test/resident-testing.md) |

### F.2 与计划不一致的地方

1. **电平数据源从「一条信号」改成「四源总线」**：计划只算了 Jarvis 播报/聆听；实际还差
   星期五的 `on_volume` 与 `response.audio.delta`（后者不补的话，星期五说话时粒子不动——
   2026-12-02 实机暴露并修复）。
2. **气泡不用 `QSystemTrayIcon.showMessage`**：系统通知贴不住托盘图标，也做不出「图标是
   发送者」的聊天感；改为自绘 `TrayBubble`（几何拆到 `bubble_geometry.py`，供无 Qt 的 CI
   单测）。
3. **菜单暂未实现「打开终端 / 重载配置」**：终端入口改走桌面快捷方式（`launcher.py`）；
   配置改动需重启托盘。
4. **MCP 不是 P4 才接**：`mcp_host.py` 在 P2/P3 期间就补上了常驻循环 + 跨循环代理，
   否则托盘工具面比终端少一套，与「不阙割能力」目标不符。
5. **半双工会话仍不落盘**：`voice_loop` 的 `ctx.messages` 只在内存，重启即新会话；
   需要落盘时再对齐 `main.py` 的会话命名/标题逻辑。
6. **粒子视觉二次调参**（用户实机反馈后）：粒子 110 → 160、视觉增益 2.5 → 3.5、
   外扩峰值 0.22 → 0.285、核心脉动 0.07 → 0.135，并新增声波环。

### F.3 验证口径

```bash
python -m pytest tests/resident tests/talk -q    # 264 passed（2026-12-02）
```

实机判据不在单测里，走 `docs/test/resident-testing.md` 的 R-01~R-39（重点 R-21/R-22：
待机隐藏后 CPU≈0、连续对话 10 分钟 CPU<5% 且无内存增长）。

