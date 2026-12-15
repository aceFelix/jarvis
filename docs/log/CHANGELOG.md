# 更新日志

本项目遵循[语义化版本](https://semver.org/lang/zh-CN/)。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/)。

> 本日志已按版本系列分册：主文件只保留 **[Unreleased]** 与**当前 2.9.x / 2.8.x / 2.7.x 系列**；
> 某系列封版后整体移入 `changelog/`，主文件只留索引。

## 历史版本索引

| 系列 | 收录版本 | 位置 |
|---|---|---|
| 2.9.x | 2.9.10 — 2.9.26 | 本文文件 |
| 2.8.x | 2.8.0 — 2.8.9 | 本文文件 |
| 2.7.x | 2.7.0 — 2.7.9 | 本文文件 |
| 2.6.x | 2.6.0 — 2.6.28 | 本文文件 |
| 2.5.x | 2.5.0 – 2.5.4 | [changelog/v2.5.md](changelog/v2.5.md) |
| 2.4.x | 2.4.0 | [changelog/v2.4.md](changelog/v2.4.md) |
| 2.3.x | 2.3.0 – 2.3.5 | [changelog/v2.3.md](changelog/v2.3.md) |
| 2.2.x | 2.2.5 | [changelog/v2.2.md](changelog/v2.2.md) |

更早的版本记录见 GitHub Releases。

## [Unreleased]

## [2.9.26] — 2026-12-15

### 修复（语音错误反馈）

- STT 识别错误不再被吞成「没听清」：兼容 DashScope 无 `type` 的网关错误
  （`Access denied, ...`），连接/录音异常如实上报，并给出中文原因与原始信息；
- 账号/鉴权/额度类永久错误会退出语音模式并提示，不再每 3 秒反复开关麦克风；
- 新增 `agent/voice/voice_errors.py` 与回归测试，复盘见
  `docs/fixlogs/voice/voice-stt-error-feedback-fix.md`。

## [2.9.25] — 2026-12-14

### 新增（通用定时执行）

- `ScheduledJob` 统一提醒与定时邮件：动作白名单（remind/send_email）、
  `ScheduleJob` / `UpdateSchedule` 工具、改期/暂停/恢复/立即执行；
- 新增 `run_tool` 定时只读工具：WebSearch/FileRead/Grep 等白名单、创建/执行
  两次校验、无 UI 的权限 ASK fail-closed；Hub 与 CLI 共用 `ScheduledJobWorker`；
- 新增 `run_agent`：到点只写 TaskSpine 目标，由任务脊柱后台推进（需 tasks_enabled）；
- 新增 `/schedule` 命令：查看/暂停/恢复/改期/立即执行/取消定时任务与查看工具完整结果；
- `run_tool` 长结果落盘 `~/.jarvis/scheduled_results/<id>.txt`；定时邮件固定 `skip`；
- 调度器跨进程领取 + 原子落盘 + 执行中断恢复；定时邮件固定 `skip`，
  重复邮件支持 daily/weekly；
- CLI 与桌面按 action 分派，未知动作记录失败并提示；
- 方案与验收标准见 `docs/plans/butler/scheduled-jobs.md`。

## [2.9.24] — 2026-12-13

### 新增（终端主题 / Neon Reactor）

- 新增 `/theme`：查看、切换、预览终端主题；写入 `[ui] theme` 并支持 `/undo`；
- 新增 `neon` 主题：复用 `assets/jarvis-reactor-header.svg` 的九层环、dash、卫星与倒三角核心，电光青主色 + 品红稀有强调；
- 终端按 Braille 分辨率降级为可读的多环层级，包含 A 环长品红弧、内刻度与填充三角；
- 启动动画拆为 `boot_canvas` / `boot_reactor` / `boot_animation`，托盘与终端共用 `agent/reactor_spec.py`；
- 默认 `jarvis` 主题视觉保持不变，启动动画下次启动生效。

## [2.9.23] — 2026-12-13

### 发布验证（桌面启动器更新链路）

- 运行时代码与 `2.9.22` 一致；
- 用于验证从桌面 `JARVIS` Launcher 打开的终端执行 `/update` 与 `jarvis --update` 的完整下载、退出、安装、重启托盘链路。

## [2.9.22] — 2026-12-13

### 修复（常驻托盘热键冲突）

- 托盘重启热键从 `Ctrl+Alt+J` 改为 `Ctrl+Shift+J`，避开 IDE/工具占用；
- 安装器与 `enable_resident.py` 刷新的 `JARVIS Tray` 快捷方式同步使用新热键。

## [2.9.21] — 2026-12-13

### 修复（发布完整性）

- 恢复 `2.9.20` 发布提交误删的反应炉语音波动测试；运行时代码不变；
- `2.9.20` 的 GitCode 标签不再作为最终版本，以 `2.9.21` 为准。

## [2.9.20] — 2026-12-13

### 优化（反应炉光晕与语音波动）

- 反应炉辉光改为五层径向渐变，核心白心与高光更强；
- `listening` / `speaking` 新增从核心外抛的语音粒子和声波环；
- 说话阈值更低、机械环外扩更大，语音波动更容易看见；
- 语音粒子上限 150、声波环上限 20，保持透明窗口性能红线。

## [2.9.19] — 2026-12-12

### 新增（常驻托盘反应炉渲染）

- 新增 `reactor` 反应炉风格，参考 `assets/jarvis-reactor-header.svg` 的中心视觉；
- `reactor` 支持分段机械环、刻度、三角核心、卫星点与语音电平驱动的转速/亮度/缩放；
- 保留 `particles` 粒子风格，可通过 `[resident] particle_style` 切换；
- 默认使用 `reactor`，绘制异常自动回退到 `particles`。

## [2.9.18] — 2026-12-12

### 修复（安装器 userprofile 常量与 VPN 提示）

- 安装后托盘恢复阶段改用 `{%USERPROFILE}`，修复 `Unknown constant "userprofile"` 运行时错误；
- 安装文档与中英文 README 增加 VPN/代理可能拖慢 PyPI 下载的提示。

## [2.9.17] — 2026-12-12

### 修复（bootstrap PowerShell 语法）

- 修复数组元素之间夹注释导致 Windows PowerShell 5.1 解析失败的问题；
- bootstrap 不再启动即退出，安装器可以正常收到进度状态。

## [2.9.16] — 2026-12-12

### 修复（安装器缺失目录卡死）

- 依赖页启动前创建 `{app}` 目录；
- `uv.exe` / `bootstrap.ps1` / `enable_resident.py` / `components.json` 复制失败时明确报错退出；
- 不再让安装器永久停在“正在启动…”且没有任何日志。

## [2.9.15] — 2026-12-12

### 修复（升级失败保护与全新安装恢复）

- 安装失败/取消时若已有 `install.json`，不再清理现有安装目录，避免旧升级失败删除 runtime；
- Python 归档下载增加 `ghproxy.net` 代理源与两轮重试，避免镜像 404/GitHub 502 直接失败；
- 保持可见安装进度，不要求勾选组件或点击“下一步”。

## [2.9.14] — 2026-12-12

### 修复（升级目标版本与静默进度）

- 升级链路复用已解析的目标版本，不再二次查询后回退到旧安装器；
- `jarvis --update` 使用 `/SILENT`，无需勾选组件或点击“下一步”，保留安装进度窗口；
- 保留错误提示，不使用 `SUPPRESSMSGBOXES` 与 `CREATE_NO_WINDOW`。

## [2.9.13] — 2026-12-12

### 修复（托盘图标、doctor 与升级重启）

- `jarvis --doctor` 已安装依赖的安装命令列显示 `无需安装`；
- 常驻托盘改用与桌面快捷方式共用的反应炉图标，并在启动时刷新旧缓存；
- 主动播报记录 TTS 跳过、开始、失败、异常与完成统计；
- 升级安装器先停旧 runtime，安装完成后按原状态重新拉起托盘，确保 `jarvis --update` 后新图标生效。

## [2.9.12] — 2026-12-12

### 修复（桌面图标尺寸）

- 图标内容由 `0.80c` 映射改为 `1.0c`，圆形直径等于 48px 槽位边长，与相邻图标齐平；
- 回查确认真正原因是 Explorer 的 `iconcache_*.db` 未失效：同路径替换同名 ico 不会重解包，
  `ie4uinit -show` 也不足以刷新，需换文件名 + 删缓存 + 重启 explorer；
- 复盘见 `docs/fixlogs/ui/desktop-icon-size-cache-fix.md`。

## [2.9.11] — 2026-12-12

### 变更（视觉：横幅与图标重制为海报反应炉风格）

- 反应炉横幅 `assets/jarvis-reactor-header.svg` 重制：分段机械环三层反向旋转、
  高亮弧扫过、刻度轨道与倒三角核心，全部为 SMIL 动画；
- 安装器、文档与 Electron 壳图标改为横幅环系的等比静态映射：
  三环段型直接取自 SVG 的 `stroke-dasharray`，逐度一致；
- 品红弧段位于左半边，深蓝底收缩至 A 环外缘，图标占满边界不再留深色外环；
- 配色相对 SVG 提亮一档：SVG 有辉光滤镜叠加，PIL 侧半透明原值会偏暗；
- `agent/resident/shortcut.py` 运行时图标同步同款构图与配色。

## [2.9.10] — 2026-12-11

### 修复（doctor 覆盖与图标资源）

- `jarvis --doctor` 移除退役的 `webview` / `realtime_ui` / Edge WebView2 检查；
- 补齐核心运行时、LLM SDK、resident、视觉后端与平台专属依赖检查；
- 增加当前厂商/协议/模型、用户身份、MCP 配置与常驻开关摘要；
- 更新反应炉图标与桌面快捷方式图标生成逻辑；
- 按用户要求移除旧截图，后续版本补回新截图。

## [2.8.9] — 2026-12-10

### 修复（重新发布 2.8.8 内容）

- 2.8.8 的 PyPI 发布阶段失败，本版重试同一组修复；
- 升级时显示可见安装器窗口，依赖页显示下载进度。

## [2.8.8] — 2026-12-10

### 修复（2.8.7 发布契约）

- 修正安装器升级测试对 `/SILENT` 的旧断言，恢复 CI 发布门禁。

## [2.8.7] — 2026-12-10

### 修复（升级进度可见性）

- `/update` 和 `jarvis --update` 不再用 `/SILENT`/`CREATE_NO_WINDOW` 隐藏安装器；
- 退出后会打开可见安装器向导，依赖页显示下载进度；
- 静默模式 `CurPageChanged` 直接跳过 bootstrap，避免安装器误中止。

## [2.8.6] — 2026-12-10

### 修复（静默升级托盘热键）

- `enable_resident.py` 在启用常驻托盘时主动创建/刷新开始菜单 `JARVIS Tray`；
- 不再依赖 Inno `[Icons]` 在静默升级下的开始菜单选项；
- 修复升级后 `Ctrl+Alt+J` 因缺少快捷方式而无反应的问题。

## [2.8.5] — 2026-12-10

### 新增（托盘重启热键）

- 安装器在开始菜单创建 `JARVIS Tray` 快捷方式，热键 `Ctrl+Alt+J`；
- 热键由 Windows Shell 注册，托盘退出后可按热键重新拉起常驻进程；
- 托盘已在运行时按热键不会重复启动（单实例守卫）。

## [2.8.4] — 2026-12-10

### 修复（身份称呼提示）

- 首启第三问只显示“如 先生”，不再拼接姓名或自动生成建议称呼；
- 称呼留空时统一使用“您”，姓名仅用于身份展示。

## [2.8.3] — 2026-12-10

### 新增（外部升级命令）

- 新增 `jarvis --update`：在 REPL 外检查、下载并启动升级，不进入对话；
- 与 `/update` 共用版本检查、sha256 校验和安装器 / pip / uv 升级逻辑；
- 安装器渠道会在退出后自动安装，pip/uv 渠道提示重启生效。

## [2.8.2] — 2026-12-10

### 新增（桌面默认工作区命令）

- 新增 `/workdir`：查看当前、启动与桌面默认工作区；
- `/workdir <路径>` 创建目录并持久化到 `[resident] default_workdir`，下次快捷方式启动生效；
- `/workdir default` 使用 `~/.jarvis/workspace`，`/workdir reset` 清除默认；
- 当前会话 workdir 不变；`jarvis --workdir` 仍是一次性最高优先级覆盖。

## [2.8.1] — 2026-12-10

### 修复（身份引导中文界面）

- 首次启动的性别提示与错误信息只显示中文选项；
- 英文别名（male/female/man/woman 等）继续兼容输入，但不在中文 CLI 展示。

## [2.8.0] — 2026-12-10

### 新增（用户身份首启与动态称呼）

- 首次交互式启动新增姓名 / 性别 / 称呼三问，存 `~/.jarvis/user.json`；
- 新增 `/me` 查看与修改命令，支持 set / clear / reset / undo / init；
- system prompt 增加动态「用户身份」段，静态提示词与运行时播报/语音移除写死的
  `aceFelix` / `艾斯` / `先生`；未设置时统一用“您”；
- 性别提供男 / 女 / 其他 / 不想说 / 跳过，并接受 male / female / man / woman /
  other / undisclosed / prefer not to say 等英文输入；不提供“非二元”选项；
- resident / serve 不阻塞提问，只做一次性提示；
- 新增存储、首启、prompt、命令与运行时称呼测试。

## [2.7.9] — 2026-12-09

### 改进（安装器依赖安装可观测性）

- `uv pip install` 增加 `--verbose`，把解析/下载信息写入 `uv.log`；
- bootstrap 在装包阶段每 3 秒写入 `[progress] cache ... MB | venv ... MB` 心跳，
  大 wheel 下载时安装页不再长时间像卡死；
- Inno 日志框改为逐行读取 `uv.log` 最近 40 行，而不是只塞一段尾文本，
  pip / playwright 的下载信息可滚动查看。

## [2.7.8] — 2026-12-09

### 新增（常驻托盘开机自启）

- 新增 `agent/resident/autostart.py`：写当前用户 `HKCU\...\Run`，登录 Windows 后直接拉起
  `pythonw -m agent.resident`，不依赖桌面快捷方式；
- 新增 `jarvis --install-autostart` / `--uninstall-autostart` / `--autostart-status`；
- 托盘菜单新增「开机自启」勾选项，开启/关闭立即生效并弹气泡确认；
- 新增安装/状态/卸载与字段兼容单测。

## [2.7.7] — 2026-12-09

### 修复（/mcp 的 server 名被 Rich 吞掉）

- `/mcp` 输出 `[server]` 会被 Rich 当成 markup，导致部分 server 名不显示；
- 改为 `server ✓/✗` 纯文本前缀，配置中的所有 server 名都能完整看到。

## [2.7.6] — 2026-12-09

### 修复（MCP SDK Tool 字段改名）

- 新版 mcp SDK 的 `Tool` 使用 `input_schema`（别名为 `inputSchema`），旧代码直接读
  `tool.inputSchema` 导致所有 server 在列工具时报 `AttributeError`；
- 新增兼容读取：优先 `input_schema`，回退 `inputSchema`，缺失时用空 object schema；
- 增加两种字段拼写与缺失字段的单测；`/mcp` 现在能正常列出 server 与工具。

## [2.7.5] — 2026-12-09

### 修复（思考波一闪而过 + MCP 启动风暴）

- 思考态增加最短展示时间（1.2 秒），LLM 很快返回时横向电磁波仍清晰可见；
- 常驻日志记录 `voice_state thinking`，可核对状态是否到达粒子窗口；
- MCP `connect_all` 限制为最多 2 个 server 并发，stdio 冷启动超时 15s → 60s；
- `/mcp` 显示每个失败 server 的真实原因（已脱敏），不再只显示「未连接」。

## [2.7.4] — 2026-12-09

### 改进（思考态横向电磁波）

- 常驻反应炉在 `thinking` 状态不再只加快同心环转速，改为三条错相位的横向电磁波；
- 现有粒子沿波峰/波谷分布并随相位横向传播，中心核保留，用户可直观看出贾维斯正在思考；
- 聆听/播报仍使用原有同心粒子环与声波环，其他状态显隐口径不变；
- 新增电磁波路径、边界与相位推进单测。

## [2.7.3] — 2026-12-09

### 改进（能力自检表格收紧）

- 表格改为「能力 / 状态 / 缺什么·证据 / 修复」四列，移除占宽的标识列；
- 证据与标题启用定宽省略，长路径和完整修复命令留在下方详情，不再撑爆表格；
- 表格渲染宽度固定为 100 列，窄终端不再把边框折成碎片。

## [2.7.2] — 2026-12-09

### 改进（能力自检表格化）

- `/health caps` 默认先渲染 13 项能力总览表（状态 / 能力 / 标识 / 关键证据 / 修复），
  下方继续保留完整详情与可复制修复命令；
- `--json`、`--markdown`、单项详情与 `--deep` 口径不变；
- 新增表格渲染测试，长路径与补法不会被表格截断。

## [2.7.1] — 2026-12-09

### 改进（uv 缓存跟随安装目录）

- 安装器默认把 `uv-cache` 放到 `{app}\uv-cache`，不再默认占用 `%LOCALAPPDATA%\Jarvis\uv-cache`；
- 安装目录不可写时自动回退旧缓存目录，`install.json` 记录实际 `cache_dir`；
- 卸载器已有 `{app}\uv-cache` 与旧目录两条清理路径，升级后两条都覆盖；
- 新增安装器契约测试，锁定缓存目录与卸载清理。

## [2.7.0] — 2026-12-09

### 重构（模型域命名统一：Vendor / Provider SDK，2026-12-08）

- **Vendor = 厂商**（dashscope / deepseek / minimax / zhipu …），**Provider SDK = 接入协议**
  （openai / anthropic / dashscope_sdk / zai_sdk / mock …）。同一厂商可以有多个 Provider SDK
  （例：MiniMax 既支持 OpenAI 兼容，也支持 Anthropic 兼容）。
- 配置字段改名：`provider` → `vendor`、`api_format` / `provider_type` → `provider_sdk`；
  `Settings.default_provider` / `default_api_format` → `default_vendor` / `default_provider_sdk`。
  **旧字段不再兼容**，`~/.jarvis/models.toml` 与 `settings.toml` 需手工改名。
- 注册表改名：`agent/llm/provider_registry.py` → `provider_sdk_registry.py`，
  `ProviderMeta` → `ProviderSDKMeta`、`PROVIDER_REGISTRY` → `PROVIDER_SDK_REGISTRY`。
- CLI：`--provider` → `--provider-sdk`；WS/引擎状态字段 `provider` → `vendor`（桌面壳需同步）。
- Provider 实例：`name` 恒为 SDK 名，新增 `vendor` 属性存厂商（banner / `/cost` 显示厂商）。
- 补契约测试 `tests/llm/test_provider_registry.py::TestInitKeysContract`：校验每个
  `init_keys` 都是 Provider 构造函数参数名（2026-12-08 启动 `TypeError` 事故的直接防线）。
- 修复改名波及的两处运行时缺陷：故障转移 `_try_failover` 仍按旧参数构造 `Settings`
  （`TypeError` 被 `except` 吞掉 → 转移静默失效）；会话元信息 `load_session` 与
  `save_session` 字段不对称（重启后模型名丢失）。
- 文档同步：README 中英 / USER_GUIDE / config-docs / architecture 03·06·07·09·12 / guide/commands；
  配置模板 `configs/*.example.toml` 与 `configs/models.toml` 同步改名。
- 测试：`TestInitKeysContract` 等 3 例参数化；全量 **5710 passed / 3 skipped**。

### 修复（MiniMax OpenAI 兼容路径思考参数未下发 / 启动横幅仍写 provider，2026-12-08）

- **启动横幅文案**：`provider minimax` → `vendor minimax`（`vendor` 才是厂商；
  值本来就取 `provider.vendor`，只有标签是旧的）。
- **MiniMax OpenAI 兼容思考控制**：`THINKING_CONFIGS` 缺 `minimax` 一项，
  OpenAI SDK 路径下 `thinking` / `reasoning_effort` 一个都不发——`/think off`
  显示已关闭但实际仍强制思考（官方默认 `max`），低/中/高档位也全部无效。
  补 `minimax` 配置（`adaptive` / `disabled` + `reasoning_effort`
  low/medium/high），并新增 `OpenAIProvider.can_disable_thinking()`；
  M4 / M3.1 / M2.x 关不掉时改为 `adaptive` + 最低档 `low`，不再发 `disabled` 打 400。
- 判据收敛：`thinking.minimax_thinking_forced_on(model)` 由两个 Provider 共用，
  避免 Anthropic / OpenAI 两条路径各自维护一份型号判断而漂移。
- 测试：新增 `TestMinimaxThinking` 6 例与 `OpenAIProvider` 参数注入 3 例；
  全量 **5719 passed / 3 skipped**。

### 修复（Kimi K3 思考参数不符官方口径，2026-12-08）

- **不再给 K3 发 `thinking`**：官方文档明确 `kimi-k3` / `kimi-k3.1-pro` 不支持
  `thinking`（始终推理、Preserved Thinking 始终开启），只能顶层 `reasoning_effort`
  （low/high/max，默认 max）。此前统一按老 K2.x 口径发 `{"type":"enabled"}`，
  `off` 还会发 `{"type":"disabled"}`——虽被服务端忽略，但属于违规参数。
- 新增型号分流 `thinking_config_for(vendor, model)`：`kimi-k3*` 走
  `MOONSHOT_K3_CONFIG`（`field=""`，仅强度），K2.x 及更早仍用表内 `moonshot`。
  `apply_thinking` 在无开关字段时只写 `reasoning_effort`，不创建 `extra_body`。
- `/think off` 对 K3 不再假装关闭：`can_disable_thinking()` 判 False，降为最低档
  `low` 并提示「始终推理」。
- **Preserved Thinking**：moonshot / minimax 的历史 assistant 消息现在会把
  `ThinkingContent` 作为 `reasoning_content` 原样回传（官方要求多轮/工具调用必须带回；
  其余厂商仍过滤该字段，避免严格端点拒收）。
- `/think` 能力判定改用**当前运行模型**（`ctx.model`）而非 `settings.model`：
  此前 `/model` 切换后配置默认模型不变，`/think off` 会拿旧模型判能力，
  对 K3 误回执「❌ 关」（实际仍强制推理）。
- 测试：新增 K3 配置/参数/历史回传 6 例、`/think` 运行模型判定 2 例；
  全量 **5727 passed / 3 skipped**。

### 变更（模型表单字段改名为 Provider SDK，2026-12-08）

- `/models` 添加 / 改自定义 / 改内置三处表单的「接口类型」字段更名为
  **「Provider SDK」**，选项按厂商官方 SDK 命名：`OpenAI SDK` / `Anthropic SDK` /
  `DashScope SDK` / `ZhipuAI SDK`（值仍是 `openai` / `anthropic` / `dashscope` / `zai`）。
- 三处重复的选项列表收敛为 `_PROVIDER_SDK_OPTIONS` 一份，避免以后改一处漏两处。
- 文档同步：`docs/guide/commands.md` 的添加模型表格。

### 修复（MiniMax：端点推断不分协议 / 厂商显示成协议 / 思考开关失效，2026-12-08）

- **base_url 按协议推断**：`vendors.default_base_url(vendor, provider_sdk)` 先查厂商的
  `base_urls`（新增字段），查不到再退回 `default_base_url`。MiniMax 两个协议端点不同：
  OpenAI 兼容 `https://api.minimaxi.com/v1`、Anthropic 兼容
  `https://api.minimax.cn/anthropic`（官方文档查证 2026-12-08）。
  根因（真机）：厂商表每家只存一个 `default_base_url`，`openai` 与 `anthropic`
  共用它，选 Anthropic + 留空就被推断成 OpenAI 兼容地址 → `404 page not found`。
  MiniMax 的 OpenAI 兼容默认值同时从旧的 `api.minimax.chat/v1` 更新为文档值。
- **厂商显示而不是协议**：`AnthropicProvider` 新增 `vendor` 入参（由
  `provider_sdk_registry` 的 `init_keys` 下发 `settings.vendor`），展示名优先用真实厂商；
  行为分支（思考参数）仍按 URL 推断的后端走，不改变既有行为。
  根因：`_derive_name` 只认 `deepseek` / `anthropic.com`，其余一律兜底
  `anthropic_compatible`，banner 于是显示 `provider anthropic_compatible`。
- **MiniMax 思考参数**：开启发 `thinking={"type": "adaptive"}`（MiniMax 不认
  `enabled`），档位走 `output_config.effort`；关闭时对 **M4 / M3.1 / M2.x**
  （思考始终开启，传 `disabled` 会 400）改为降到最低档 `low`，`/think off` 明确提示
  「当前模型不支持关闭思考」而不是回执「已关」。只有 M3 真正发 `disabled`。
  新增 `AnthropicProvider.can_disable_thinking(model)` 供命令层判断。
- 测试：`tests/config/test_vendors.py::TestPerProtocolBaseUrl`、
  `tests/llm/test_anthropic_provider.py::{TestVendorAwareName,TestMiniMaxThinking}`
  先红后绿；`test_model_manager_extra.py` 的 MiniMax 断言更新为文档值。
  全量 5697 passed / 3 skipped。

### 修复（模型配置补完 / 端点不一致时不生效，2026-12-08）

- 启动期自检：当前模型**没有自定义配置、且与默认端点不是同一家厂商**时明确告警
  （原来静默沿用默认端点，第一句就 404 model_not_found，报错文案还只说「模型不存在」）。
  新增 `agent/llm/builtin_models.py::unconfigured_model_warning`：纯静态比对
  「模型名前缀推断的厂商」与「默认端点 host 所属厂商」，**不发网络请求**；自建网关、
  SDK 自管端点、厂商推不出来三种情况一律不告警。`main.py` 在 banner 后提示。
- `/models` 补完配置后当场生效：添加的模型若正是**当前运行**那个，保存后 force 重建
  provider；在列表里选中当前模型但其配置端点与运行中快照不一致时同样 force 重建
  （原来只提示「已经是当前模型」，下一句仍打旧端点）。
- 测试：`tests/llm/test_builtin_models.py` 新增 `TestUnconfiguredModelWarning`（5 例）、
  `tests/test_command_router.py` 新增 2 例；`tests/commands/test_models_edit_applies.py`
  的 fixture 补齐顶层四元组（原来与真实启动状态不符，会被新判据判成「端点不一致」）。

### 修复（内置 → 自定义切换后端点错，2026-12-08）

- `/model`、`/models` 连续切换时端点不再错：判断「要不要重建 provider」的比较基准改为
  **运行中 provider 实际所用的配置快照**（provider 上记 `_endpoint_snapshot`），
  不再默认拿启动时的 settings。
- 根因（真机）：启动是自定义 `deepseek-flash` → `/model qwen3.6-flash`（内置，provider
  变百炼）→ `/model deepseek-flash`。`_switch_model` 算出的 `used_settings` 被丢弃，
  REPL 也不传 `baseline`，基准停在启动那份 deepseek 配置上，四条差异判据全为假 →
  复用百炼 provider → `404 model_not_found`。桌面壳一直存着 `engine._provider_settings`
  所以不受影响，REPL 两条路径都踩中。
- 改动：`model_manager._build_switched_provider` 基准优先级改为
  `显式 baseline > provider 快照 > settings`；复用分支返回的快照改为基准本身
  （原来返回入参 settings，会把没在跑的端点记成运行中）；`_switch_model` 与桌面壳
  `model_switch` 都在 provider 上记录快照。
- 测试：`tests/llm/test_model_manager_extra.py` 新增两条红→绿用例（内置→自定义必须
  重建、切换后必须留下快照），并修正「复用时返回基准」的口径。全量 5679 passed / 3 skipped。
- 顺带按 900 行上限拆分：`agent/ui/model_list.py` 承接内置清单的终端渲染。

### 功能（内置模型清单改为运行时拉取，2026-12-08）

- 内置模型不再来自 `models.toml` 的 `[llm.models]` 静态表，改为**运行时从阿里云百炼
  拉取最新前 10 个 Qwen 对话模型**（按 `created` 降序；排除语音 / 实时 / 全模态 /
  日期快照 / 专用模型与第三方托管模型）。静态表与 `Settings.models` 字段、
  对应 ConfigSpec、示例文件里的 `[llm.models]` 段一并删除（用户明确许可删代码）；
  旧配置留着这张表不报错，只是不再生效。
- Key 默认读环境变量 `DASHSCOPE_API_KEY`（显式 `dashscope_api_key` > keyring > 环境
  变量），协议 / 端点 / 模型类型全部走默认，其余都不用自己配；没 Key 或拉取失败时
  内置分组为空并提示去配 Key，不读任何配置文件兜底。
- 新增 `agent/llm/builtin_models.py`（过滤口径纯函数 + 进程内缓存 + `builtin_endpoint`
  端点真源），改造 7 处消费点（`/models`、`/model <prefix>`、`_list_models`、
  `_build_switched_provider`、`_edit_builtin_model`、斜杠补全、桌面壳 `model_admin`、
  首启 `onboarding`）。
- 视觉能力不再有「发货清单一律多模态」的例外：新增
  `model_capability.infer_model_type_from_id`（`vl`/`omni`/`vision` → `multimodal`，
  其余 `text`），删除 `BUILTIN_MODEL_TYPE`。
- 测试：新增 `tests/llm/test_builtin_models.py`；单测一律替身掉内置清单，绝不发真实
  网络请求。全量 5676 passed / 3 skipped。

### 功能（外层模型选择器 Tab 跳分组，2026-12-08）

- `/models` 的「选择模型」界面支持 **Tab 跳到下一个分组**、**Shift+Tab 回上一个分组**
  （循环），例如从阿里云模型分组直接跳到「+ 添加其他模型」；选中项所在行保证滚动可见。
- 新增 `tests/ui/test_terminal_picker_grouped_keys.py`（纯函数边界 + 管道输入真按键驱动）。

### 修复（表单列表首项按 ↑ 跳到末项，无法回上一字段，2026-12-08）

- `form_input` 的 select/catalog 字段：列表**第一项按 ↑ 改为回到上一个字段**，
  不再取模循环跳到列表最下面；`↓` 保持循环（末项按 ↓ 回第一项）。
- 根因：`up` 无条件 `(index - 1) % len(options)`，`/models` 的「模型名」列表展开时
  按 ↑ 想回 API Key / 模型厂商却跳到末项「手动输入模型名…」，永远出不去（用户实测）。
- 标题按键提示补上 `Shift+Tab`（回上一字段的入口原先就存在，但界面没写）。
- 新增 `tests/ui/test_terminal_picker_form_keys.py`：纯函数边界用例 + 管道输入真按键
  驱动（先红后绿）。

### 修复（/models 模型名下拉只剩老模型，2026-12-08）

- `/models` 添加/编辑自定义模型的「模型名」下拉不再只剩老模型：拉取时改为按厂商
  `created` 降序（`newest_first=True`），选项上限从 5 放宽到 20。
- 根因：厂商返回顺序不保证新→旧。阶跃星辰实测 `GET /v1/models` 按 `created` **升序**
  返回 39 个模型（最老在前），旧实现不排序 + `[:5]` 截断，下拉里只剩
  `step-1o-turbo-vision` / `step-audio-2` 等老音频模型，最新的 `step-5` 排在第 39 位
  被截掉。修复后 `step-5` 排第一。
- `/init` 首启的在线目录同样改为 `created` 降序（它不截断，但原先老模型排在最前）。
- 新增回归用例：`tests/llm/test_model_manager_extra.py`（真实 StepFun 顺序 fixture）、
  `tests/config/test_onboarding.py`。

### 功能（/models 厂商重命名与新增 6 家厂商，2026-12-08）

- `/models` 添加/编辑模型的厂商列表统一为「厂商（模型系列）」命名，并新增 6 家
  OpenAI 兼容厂商：腾讯云TokenHub（Hy）、阶跃星辰StepFun（Step）、火山方舟（Doubao）、
  百度千帆（ERNIE）、华为云MaaS（openPangu）、xAI（Grok）；SiliconFlow 保留。
- 厂商 key（写入配置的值）一律未改，已配置模型的分组不受影响；
  新增厂商的 `default_base_url` 取自各厂商官方文档（查证日期 2026-12-08），
  未确认到稳定模型 id 的厂商 `default_model` 留空，由用户手填。
- 模型名前缀推断新增显式映射（hy / step / doubao / ernie / openpangu / grok），
  环境变量兜底新增 `TOKENHUB_API_KEY` / `STEPFUN_API_KEY` / `ARK_API_KEY` /
  `QIANFAN_API_KEY` / `MAAS_API_KEY` / `XAI_API_KEY`。
- 同步更新 README（中英）、USER_GUIDE、npm/README、`config-docs/providers.md`。

### 文档（2026-12-06）

- 新增 `docs/guide/uninstall.md`：覆盖安装器 / pip / uv / npm / 源码五种安装方式的卸载、
  残留清理（runtime、PATH、环境变量、注册表）、用户数据与 keyring 凭据说明；
  中英文 README 与安装指南均已入口。

## [2.6.28] — 2026-12-07

### 改进（/update 可视化与自动退出）

- `/update` 发现新版本后先弹选择「立即升级 / 稍后再说」；
- 下载安装包时输出百分比（按 25% 档位打印）；
- 下载并校验完成后**自动退出 jarvis**（不再需要手动 `/exit`），安装器等待进程
  退出后安装；提示会说明安装很快、以 `jarvis --version` 为准；
- 新增 `cached_latest()`（启动时可用缓存提示，本次仅提供能力与测试）。

## [2.6.27] — 2026-12-06

### 修复（智谱模型列表偏旧）

- 智谱 `/models` 同样不按版本返回；新增 glm 版本排序（`glm-5.4 > 5.3 > 5 > 4.7 …`，
  同版本非 air 优先），避免最新模型被挤出前 5；
- 新增排序单测。

## [2.6.26] — 2026-12-06

### 修复（/update 下载成功但不升级）

- 根因：旧实现用后台 PowerShell 等 jarvis 退出后再启动安装器，该后台进程
  可能不存活，安装器从未运行（只有 exe、无安装日志）；
- 改为**立即启动安装器**并传 `/WAITPID=<pid>`，由安装器自己的 `InitializeSetup`
  等待旧进程退出（最多 15 分钟），GUI 进程不依赖父进程存活；
- `/SILENT` 在等待结束后会显示安装进度窗口；升级提示补充验证方法与
  `jarvis-upgrade-spawn.log` 排查路径；
- 契约/单测新增 `/WAITPID` 断言。

## [2.6.25] — 2026-12-06

### 修复（模型目录：智谱/Kimi 拉不到、DashScope 列表偏旧）

- 环境变量映射对齐实际用法：智谱支持 `ZAI_API_KEY`，Kimi 支持 `KIMI_API_KEY`，
  小米支持 `MIMO_API_KEY`（保留旧名兼容）；
- DashScope 模型目录按 qwen 版本号 + 档位（max > plus > flash）排序，过滤
  embedding/tts/asr/rerank/image 等非对话模型，同版本日期快照让位于别名；
- 默认 DashScope 模型更新：保留 `qwen3.7-plus`，新增 `qwen4-max` / `qwen3.8-max` /
  `qwen3.8-flash` / `qwen3.7-max` / `qwen3.7-flash`，移除 3.6/3.5 系列；
- 新增排序/环境变量单测。

## [2.6.24] — 2026-12-06

### 变更（/models 表单内即时选择模型）

- `form_input` 新增 `catalog` 字段：焦点进入时调用 loader 拉取动态选项，并在字段
  下方直接展开（↑↓ 选择，末项「手动输入模型名…」）；失败自动退化为文本输入；
- `/models` 添加表单的「模型名」改用 catalog：厂商/Key 填好后移到模型名即可选，
  不再等整表提交后再弹窗；vendor/key 变化会自动重拉；
- 更新 USER_GUIDE 与单测。

## [2.6.23] — 2026-12-06

### 变更（/models 添加改为“先拉取再选择”两步式）

- 去掉“模型名留空才拉取”的隐式交互：表单不再要求模型名，提交后**必定**先拉取
  该厂商最新 5 个模型弹选择器（含「手动输入」），选中哪个才加哪个；
- 拉取失败说明原因并转手输；Key 优先级仍为 表单 > keyring > 厂商环境变量；
- 更新 USER_GUIDE 与单测。

## [2.6.22] — 2026-12-06

### 修复（/update 国内网络不可用）

- 版本检查：PyPI 不可达时自动回退 **GitCode Releases**（取最高 tag，不依赖列表顺序）；
- 安装器下载顺序改为 **GitCode → GitHub → ghproxy/gh-proxy/ghfast**，仍强制 sha256；
- 提示文案与失败引导改为 PyPI / GitCode 双通道；新增对应单测。

## [2.6.21] — 2026-12-06

### 新增（/models 自动拉取厂商最新模型）

- 添加自定义模型时「模型名」可留空：jarvis 用表单 Key / keyring / 厂商环境变量
  向厂商查询，按 `created` 取**最新 5 个**让用户选；失败回退手输并说明原因；
- `model_catalog.fetch_with_reason` 新增 `limit` / `newest_first`（缺 created 保持原序）；
- 新增 `tests/llm/test_model_catalog_newest.py`；USER_GUIDE 补“懒人模式”说明。

## [2.6.20] — 2026-12-06

### 修复（安装器：浏览器内核页不显示）

- 根因：内核页与依赖页同挂 `wpSelectTasks`，后创建的依赖页被插到内核页前面；
- 依赖页 AfterID 改为 `KernelPage.ID`，顺序固定为任务页 → 内核页 → 依赖页；
- 浏览器任务文案更新为“下一步可选 Edge/Chrome，免下载或 ~120MB”；
- 契约测试新增页面顺序断言；复盘见 `docs/fixlogs/installer/installer-kernel-page-order-fix.md`。

## [2.6.19] — 2026-12-06

### 新增（浏览器内核可选：Edge / Chrome / Chromium / Firefox）

- 安装器新增「浏览器内核」页（仅勾选浏览器自动化时显示）：自动 / 系统 Edge /
  系统 Chrome / 下载无头 Chromium（约 120MB）/ 下载 Playwright Firefox（约 90MB）；
- 自动模式：优先复用系统 Edge → Chrome（免下载），都没有才下载内核；
- Chromium 改为 `--only-shell`（不再下 190MB 完整包），硬超时 600s，仍失败则跳过；
- 安装器把 `browser_kernel` / `browser_channel` 写入 install.json；
  `agent/tools/web/browser.py` 按渠道启动 Edge/Chrome（channel）或 Firefox，失败回退 Chromium。

## [2.6.18] — 2026-12-06

### 修复（安装器：桌面图标仍显示旧图标）

- 根因：快捷方式图标路径未变，Windows 按“路径+索引”缓存位图，文件换了仍显示旧图；
- 修复：安装完成（ssPostInstall）调用 `SHChangeNotify(SHCNE_ASSOCCHANGED)`
  + `ie4uinit.exe -show` 刷新图标缓存；
- 契约测试新增断言；复盘：`docs/fixlogs/installer/installer-icon-cache-refresh-fix.md`。

## [2.6.17] — 2026-12-06

### 变更（安装器图标统一为 docs/assets/jarvis.ico）

- `packaging/installer/jarvis.ico` 替换为仓库品牌图标（`docs/assets/jarvis.ico`，88,720 B）；
  安装器 exe、开始菜单/桌面快捷方式、卸载器图标均使用该图标。

## [2.6.16] — 2026-12-06

### 修复（安装器：卸载后运行时残留）

- 卸载开始先 `KillRuntimeProcesses()`：强杀可执行路径在 `*\Jarvis\runtime\*` 下的
  进程（托盘/启动器），释放 venv 文件锁；
- 卸载完成后由 `SchedulePurge` 延迟 5s 强制清理（robocopy 空目录 /MIR + rmdir），
  覆盖 `{app}\runtime`、`{app}`、旧版 LOCALAPPDATA runtime/uv-cache；
  可处理长路径与 Inno 单遍删除失败的残留；
- 契约测试新增卸载清理断言。

## [2.6.15] — 2026-12-06

### 修复（安装器：Chromium 卡死无降级 + 日志框过小）

- `Invoke-NativeTimed`：每次尝试硬超时（`WaitForExit(ms)`，到时 taskkill 进程树）；
  Chromium 官方 CDN / npmmirror 各 180s，仍失败则跳过并继续安装；
  `PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT` 30s 辅助；
- 依赖页日志 Memo 高度改为 `SurfaceHeight - Top - 8`，填满下方空白；
- 契约测试新增硬超时/自适应高度断言。

## [2.6.14] — 2026-12-05

### 修复（安装器：勾选托盘后没有常驻托盘）

- 根因：安装器只装了 `resident` extra 与启动器快捷方式，但 `~/.jarvis/settings.toml` 的
  `[resident] enabled` 默认 false，启动器按设计不会拉托盘；
- 新增 `packaging/installer/enable_resident.py`：只改 `[resident] enabled` 一项、幂等；
  `bootstrap.ps1` 在 extras 含 `resident` 时调用，失败仅告警；
- 桌面图标任务说明补充：Windows 自动排列会把新图标放入首个空位（无法追加到末尾）；
- 测试：`tests/test_enable_resident.py` 4 例 + 安装器契约断言。

## [2.6.13] — 2026-12-05

### 修复（安装器取消卡顿：同步删除改为后台清理）

- `DeinitializeSetup` 不再同步 `DelTree`（UI 线程被卡住，venv 小文件多时尤其慢）；
  改为 `ScheduleCleanup`：延迟 4s 后由后台 cmd `rmdir`，且发现 `install.json`
  （安装已完成）就不删，避免竞态；
- `taskkill /T /F` 改 `ewNoWait`，取消动作不再等进程树退出；
- 契约测试新增“取消必须异步清理、不得同步 DelTree”。

## [2.6.12] — 2026-12-05

### 修复（安装器：去掉国内镜像选项 + Chromium 卡死）

- 移除“国内镜像”勾选任务；pip 默认走 PyPI，失败才自动切清华源（预选镜像反而更差）；
- Chromium 下载：官方 CDN 连接超时 60s，失败自动改用 `cdn.npmmirror.com` 镜像；
  仍失败则**跳过 Chromium 继续安装**，并在 `install.json` 记录 `playwright_error`，
  装完可用 `/health caps browser.selfcheck --repair` 补回；
- 依赖页日志改为同时监测 `uv.log` 大小变化，playwright 下载进度可实时滚动（之前只盯
  `bootstrap.log`，长时间下载看起来像卡死）；
- 契约测试新增：无 mirror 任务、npmmirror 回退存在。

### CI（2026-12-05）

- 新增 `upload-gitcode.yml`：把 GitHub Release 的安装器资产同步到 GitCode Release
  （`GITCODE_TOKEN` 未配置时自动跳过）；`publish.yml` 发布后调用它，也可手动指定 tag 回填。

## [2.6.11] — 2026-12-05

### 新增（/update 国内镜像回退 + 下载文档）

- 安装器渠道 `/update` 在官方 GitHub 直连失败后，自动依次尝试
  `ghproxy.net` / `gh-proxy.com` / `ghfast.top` 三个加速镜像，仍然强制 sha256 校验，
  升级提示标注“官方直连/镜像来源”；
- README / README.zh-CN / USER_GUIDE / 安装指南补充“国内网络下载”说明：
  GitHub Release 直连不稳时给下载地址加镜像前缀；GitCode 仅镜像 git 仓库，不含安装包资产。
- 测试：`test_run_installer_upgrade_falls_back_to_mirror`。

## [2.6.10] — 2026-12-05

### 修复（安装器依赖页体验：无日志/可后退/回退后卡死）

- 依赖页新增只读滚动日志（`TNewMemo`）：实时显示 `bootstrap.log` 阶段与
  `uv.log` 尾部（pip / playwright 下载进度），不再是大片空白；
- 安装期间同时禁用“上一步”（之前只禁 Next），避免退回目录页；
  完成后可回退改组件，再进入依赖页会重跑；
- `ValidateDir` 识别上次中止/失败留下的 `bootstrap.log` / `install.status` / `uv.exe`，
  允许原目录重试；`bootstrap.ps1` 只要已有 venv 就复用（重试不再重建）；
- 契约测试新增日志控件、Back 锁定、重试目录放行断言。

## [2.6.9] — 2026-12-05

### 修复（安装器目标目录页仍崩：{app} 在离开目录页前不可用）

- 2.6.8 把 `IsUpgrade` 放到 `CurPageChanged(wpSelectDir)`，目录页一显示就报
  `Runtime error (at 73:100)`——`{app}` 要等用户离开目录页后才完成初始化。
- 最终方案：`IsUpgrade` 统一移到 `WriteBootstrapArgs()` 里计算——只在真正需要生成
  bootstrap 参数时（自定义依赖页 / `/SILENT` 的 `PrepareToInstall`）才读 `install.json`。
- 契约测试同步：禁止 `InitializeWizard` 与 `CurPageChanged` 内出现
  `ExpandConstant('{app}')`。

## [2.6.8] — 2026-12-05

### 修复（安装器首屏后崩溃：{app} 在 wpSelectDir 前不可用）

- 2.6.7 把 `IsUpgrade` 移到 `InitializeWizard()` 仍报同一错误（35:61）；官方资料确认
  `{app}` 要等选择目录页之后才初始化。
- 最终修复：`IsUpgrade` 改在 `CurPageChanged(wpSelectDir)` 计算；`/SILENT` 路径在
  `PrepareToInstall()` 开头计算；`DeinitializeSetup` 对 `{app}` 展开加 `try/except`。
- 新增 `tests/test_installer_iss_contract.py`：静态禁止在 `InitializeSetup` /
  `InitializeWizard` 中使用 `{app}`，防止同类回归。

## [2.6.7] — 2026-12-05

### 修复（安装器双击即崩：{app} 常量过早展开）

- 2.6.6 Release 安装器双击弹 `Runtime error (at 35:61): An attempt was made to
  expand the "app" constant before it was initialized`。
- 根因：为支持原地升级，在 `InitializeSetup()` 里用 `{app}` 读 `install.json`；
  该常量在向导初始化后才可用。
- 修复：删除 `InitializeSetup`，`IsUpgrade` 改到 `InitializeWizard()` 开头计算。
- 复盘：`docs/fixlogs/installer/installer-initialize-setup-app-constant-fix.md`。

### 文档（2026-12-04）

- README.zh-CN：交付漏项补齐——快速开始新增“Windows 安装器（无需 Python）”下载入口，
  平台矩阵新增终端安装器行。

## [2.6.6] — 2026-12-04

从 2.6.5 起新增 **Windows 安装器**（下载即装、自带独立 Python、中英双语、组件自选）与
安装器渠道 `/update` 静默升级；以下为实机验收与逐轮修复记录。

### 新增（Windows 安装器：下载即装，2026-12-04）

- 新增 `packaging/installer/`：`components.json`（组件真源 + uv 0.13.12 固定版本与 sha256）、
  `fetch_uv.ps1`（下载+校验+解包）、`bootstrap.ps1`（私有 Python → venv →
  `jarvis-agent[extras]==版本` → 可选 chromium → `install.json` → 版本自检）、
  `jarvis-setup.iss.in`（Inno 模板）、`jarvis.ico`。
- 新增 `packaging/build_installer.ps1`：版本一致性校验 → 拉取 uv → 渲染 .iss
  （UTF-8 BOM，中文任务描述来自 components.json）→ ISCC 编译 → 产物 + `.sha256`。
- 安装器形态：per-user（免 UAC）、**安装目录可自选**（受保护路径/非空目录/超长路径拒绝）、
  Python 必装、九类能力全列默认不勾、PATH 仅加 `<app>\venv\Scripts`、卸载清理
  `PLAYWRIGHT_BROWSERS_PATH`/`JARVIS_INSTALL_DIR` 并询问是否删 `~/.jarvis`。
- 验证：本机 ISCC 6.7.4 编译通过，产物 `Jarvis-Setup-2.6.5.exe`（12.7MB，
  sha256 `a52a16dba3594cdb4fb9a486fb50b12391d180ac530dc865b1118c936b2abfde`）；
  安装/卸载自动验收因本地沙箱拒绝子进程启动未完成，移交真机双击验收（P1 前置）。
- 文档：`docs/research/windows-installer.md`、
  `docs/plans/distribution/windows-installer-plan.md`（含 P0 附录与踩坑记录）。

### 修复（安装器依赖安装无进度、不可取消，2026-12-03）

- 现象：向导停在 “Preparing to Install”，无进度条且 Cancel 不可用（首次下载依赖需 3~10 分钟）。
- 根因：bootstrap 被放在 `PrepareToInstall()` 里同步执行，而 Inno 该阶段固定显示无进度的准备页并禁用取消。
- 修复：改为**独立依赖页**（自定义页 + `TNewProgressBar`）；bootstrap 新增
  `-StatusPath`/`-PidPath` 按阶段写百分比，安装器用 Win32 `SetTimer` 轮询刷新；
  取消时 `taskkill /PID <pid> /T /F` 杀掉进程树；取消/失败时删除本次安装目录；
  失败弹窗带 `%TEMP%\JarvisSetup.log` 路径。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,679,713 B，sha256 `edfb29f6…651f34`）。
- 复盘：`docs/fixlogs/installer/installer-progress-cancel-fix.md`。

### 修复（安装器依赖安装失败不可诊断 + Python 下载兜底，2026-12-03）

- 现象：实机在 10% 处报 `uv python install failed after 3 attempts`，旧版未保留 uv 输出，无法定位原因。
- 诊断：`Invoke-Native` 改为 `cmd /d /s /c "... >> uv.log 2>&1"` 捕获 uv/playwright
  全部输出；失败时把 `bootstrap.log`/`uv.log` 复制到
  `%LOCALAPPDATA%\Jarvis\setup-logs\`（退出不删），弹窗直接给出该目录。
- 网络：`uv python install` 官方源失败一次后自动改用南大镜像
  （`UV_PYTHON_INSTALL_MIRROR`）重试；勾“国内镜像”时清华 PyPI + 南大 Python 源直接生效；
  新增 `UV_HTTP_TIMEOUT=120`、`UV_PYTHON_INSTALL_REGISTRY=0`。
- 杀软：uv.exe/bootstrap.ps1 先复制到安装目录再执行，不再从 `%TEMP%` 运行未签名 exe。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,680,205 B，sha256 `cf725893…d7341`）。

### 修复（安装器在 subst/挂载卷上 os error 448，2026-12-03）

- 现象：选 D 盘安装时 `uv python install` 报
  `Failed to create Python minor version link directory ... os error 448（不受信任的装入点）`；
  镜像下载本身已成功。
- 根因：uv 需在安装目录为 Python 建 junction，而 subst/卷挂载点路径被 Windows 拒绝。
- 修复：bootstrap 先用 `mklink /J` 探测；不支持时运行时（python/venv/ms-playwright）
  回退到 `%LOCALAPPDATA%\Jarvis\runtime`（程序本体仍在自选目录），uv 缓存固定到
  `%LOCALAPPDATA%\Jarvis\uv-cache`；写 `runtime.path`，安装器改用 `{code:GetRuntimeDir}`
  动态生成 PATH/快捷方式/`PLAYWRIGHT_BROWSERS_PATH`，卸载两处目录一并清理。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,680,903 B，sha256 `45ec9fca…456fdc`）。

### 修复（安装器运行时改为无条件落系统盘，2026-12-03）

- 复测：`mklink /J` 预探测通过但 uv 建链仍报 448，证明 subst/挂载卷上“能建 junction”与
  “uv 能建链”不等价，探测方案不可靠。
- 修复：托管运行时（python/venv/ms-playwright）改为**无条件**放
  `%LOCALAPPDATA%\Jarvis\runtime`；程序文件仍在用户自选目录；uv 缓存固定在
  `%LOCALAPPDATA%\Jarvis\uv-cache`；PATH/快捷方式/环境变量由 `runtime.path` 驱动，卸载两处清理。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,680,922 B，sha256 `6c013233…6720fa`）。

### 修复（安装器改优先复用已有 Python，绕开 os error 448，2026-12-03）

- 复测：运行时改到 `%LOCALAPPDATA%` 后托管安装仍报 448，证明不是盘符/卷问题，而是该机路径含 Windows 不信任的重解析点。
- 安装形式改为：优先探测已装的 Python 3.11–3.13（`py -0p` / PATH），直接
  `uv venv --python <exe>`，不触发 `uv python install` 的建链；找不到才回退托管下载。
- `install.json` 新增 `python_source`（system / managed）；venv 隔离，不改系统 Python 与本地 jarvis。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,681,603 B，sha256 `e61627ed…6a2c`）。

### 新增（安装器：托管 Python 直接解压 + 模拟无 Python 开关，2026-12-03）

- 新增勾选项“强制使用内置 Python（不复用系统 Python）”（`-ManagedPython`），
  用于真实模拟无 Python 用户；`install.json.python_source` 新增 `archive` 值。
- 托管 Python 失败时不再死磕 uv：直接下载 python-build-standalone stripped tarball
  （南大镜像优先、GitHub 回退；pin `3.13.18+20261201`）并用 `tar.exe` 解压，
  再用解压的 `python.exe` 建 venv（uv venv 失败退 `python -m venv`），全程无 junction，避开 os error 448。
- 下载源实测：NJU `HTTP 200`（22,395,253 B）、GitHub `HTTP 200`。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,682,535 B，sha256 `96cc190b…37cbee`）。

### 修复（安装器开始菜单图标缺失：中文用户名被 ASCII 写坏，2026-12-03）

- 现象：安装完成但开始菜单/桌面无 JARVIS 图标，PATH 无 jarvis。
- 根因：bootstrap 用 ASCII 写 `runtime.path`，中文用户名被写成 `C:\Users\??\...`；
  安装器据此建图标与 PATH，目标无效。
- 修复：安装器改用固定常量 `{localappdata}\Jarvis\runtime`（[Icons]/[Registry]/PATH/卸载同源），
  删除 `GetRuntimeDir`；`runtime.path` 改 UTF-8 仅作记录；卸载额外清理含
  `\jarvis\runtime\venv\scripts` 的 PATH 段与含 `\jarvis\runtime` 的环境变量（兼容旧坏条目）。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,682,522 B，sha256 `680bfb77…20ad`）。

### 新增（安装器：运行时可选与程序同盘，2026-12-03）

- 新增勾选项“将 Python 运行时放在安装目录（与程序同盘）”与 `bootstrap.ps1 -RuntimeDir`；
  默认仍用 `%LOCALAPPDATA%\Jarvis\runtime`，勾选后运行时在 `<安装目录>\runtime`。
- 实际运行时路径记入 `HKCU\Software\Jarvis\RuntimeDir`，图标/PATH/环境变量与卸载均以此为准；
  卸载同时清理两处 runtime；映射盘无法建 venv 时文案提示取消勾选或换盘。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,682,868 B，sha256 `ba015867…33cc5`）。

### 修复（安装器 PATH 未写入 + 运行时选项收敛，2026-12-03）

- 现象：E 盘安装成功但 `jarvis` 命令不可用；`HKCU\Environment\Path` 无 Jarvis 段。
- 根因：`CurStepChanged` 里加 PATH 的路径写死为旧 C 盘常量；且代码直写 HKCU 不触发环境广播。
- 修复：PATH 改用 `[Registry]` 条目 `ValueData: "{code:PathWithJarvis}"`，配合
  `ChangesEnvironment=yes` 由 Inno 写入并广播；删 `AddToUserPath` 代码路径。
- 简化：去掉“运行时放安装目录”勾选，运行时固定 `<安装目录>\runtime`（`bootstrap.ps1`
  默认同步）；卸载仍读 `HKCU\Software\Jarvis\RuntimeDir` 精确清理。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,682,757 B，sha256 `40eef793…afd97`）。

### 变更（安装器：内置独立 Python 成为默认，2026-12-03）

- 删除“强制使用内置 Python”勾选项及其测试向措辞；安装器**始终**使用 jarvis 内置独立 Python：
  先 `uv python install`，失败自动下载 python-build-standalone tarball 解压，不探测/复用系统 Python。
- 任务页说明改为 “JARVIS always installs its own independent Python 3.13 … never reuses or touches
  the system Python.”；运行时固定 `<安装目录>\runtime`，PATH 由 `[Registry]` 写入并广播。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,682,162 B，sha256 `aaedff6c…6730f`）。
- 补修：首次重编仍显示该选项，因为 `components.json` 的 `switches` 未删（`[Tasks]` 由它生成）；
  已从源头删除并重编，最终产物 `Jarvis-Setup-2.6.5.exe`（12,682,054 B，sha256 `0dc779ea…6a1fc`）。

### 新增（安装器双语：English / 简体中文，2026-12-03）

- `ShowLanguageDialog=yes` 启动选语言；`[Languages]` en/zh，语言文件入库
  (`packaging/installer/languages/`，中文为 issrc is-6_7_4 官方翻译并补 BOM)；
- 组件名双语（`components.json` 新增 `name_en`，构建器生成 zh/en 两份 `[Tasks]`），体积用 `~680MB`；
- `Txt()`/`LocalizeStatus()` 本地化自定义页、进度文字、错误弹窗与卸载询问。
- 重新编译：`Jarvis-Setup-2.6.5.exe`（12,686,757 B，sha256 `4e11f0ac…e80cb`）。

### 新增（安装器渠道 `/update` 升级，2026-12-03）

- `detect_installer()` 新增 `installer` 渠道（优先识别）：通过 `JARVIS_INSTALL_DIR` 或
  `sys.executable` 向上查找 `install.json`（installer=jarvis-setup）；
- `run_installer_upgrade()`：从 GitHub Releases 下载 `Jarvis-Setup-<ver>.exe`，比对同名
  `.sha256`，再由后台 PowerShell `Wait-Process` 等 jarvis 退出后静默安装（`/SILENT /DIR /LOG`）；
- 安装器支持原地升级：`ValidateDir` 允许已有 `install.json`、`PrepareToInstall` 兼容 `/SILENT`
  （无向导页时同步跑 bootstrap）、`bootstrap.ps1 -Upgrade` 复用现有 runtime、从旧
  `install.json` 恢复 extras/browser/mirror、跳过已存在的 Chromium；
- 单元测试 `tests/core/test_update_installer_channel.py`（8 例）。

### 新增（CI 发布安装器，2026-12-03）

- `publish.yml` 新增 `build-installer` job（windows-latest + choco Inno Setup）：tag 构建
  `Jarvis-Setup-<ver>.exe` + `.sha256`，可选 signtool 签名（配 `WINDOWS_CERT_PFX_BASE64` /
  `WINDOWS_CERT_PASSWORD` 即自动启用），产物随 Release 发布。

### 文档（2026-12-03）

- README / USER_GUIDE / docs/guide/installation.md 增加 Windows 安装器章节（安装、组件、
  日志、卸载、`/update` 安装器渠道）。

## [2.6.5] — 2026-12-03

### 新增（终端本体常驻形态 P0：托盘骨架，2026-12-02）

- 新增 `[resident]` 配置域（9 项）：总开关、语音待命、粒子主题/尺寸/帧率、
  静默隐藏秒数、默认终端与启动目录、日志上限；**默认全关**，不装 extras、
  不开开关时进程行为与现状完全一致。
- 新增 `agent/resident/` 包：单实例守卫（pid + 心跳 TTL，不用 `os.kill` 探活）、
  `~/.jarvis/logs/resident.log` 文件日志与轮转、Qt 托盘骨架（P0 初落地时为占位菜单，
  语音与粒子在同版 P1/P2 阶段接入）。
- 新增 extras `resident`（`PySide6>=6.5`，托盘与透明粒子窗口共用同一 Qt
  主循环），并并入 `all`。
- 入口：`python -m agent.resident`（开发期）/ `pythonw -m agent.resident`
  （生产形态，无控制台）；`jarvis --resident` 随同版 `main.py` 拆分
  （`cli_args` + `cli_dispatch`）一并接入，不再是“仅模块入口”。
- 配置层拆分：`agent/config/settings_resident.py`（`ResidentFields` dataclass
  基类）与 `agent/config/config_specs_resident.py`（9 项真源）——原文件已到
  900 行上限，沿用 `config_specs_llm.py` 的延迟导入先例。
- 文档：调研 `docs/research/resident-tray-voice.md`、计划
  `docs/plans/voice/resident-tray-voice-plan.md`。
- 测试：`tests/resident/` 13 例（单实例、配置一致性、TOML 映射）；
  `tests/config` 555 例回归通过。

### 新增（终端本体常驻形态 P1：双语音模式 + 主动播报，2026-12-02）

- 托盘菜单接入两种语音模式（**单飞互斥**）：Jarvis voice（半双工
  `voice_loop`）与 Friday talk（全双工 `RealtimeTalk`）；勾选态与真实状态
  双向同步，聆听/思考/播报/待机等状态显示在托盘 tooltip。
- 主动播报接入常驻进程：复用 `ProactiveHub`（Scheduler / 感知 / 任务脊柱），
  `proactive_notify` 事件转托盘气泡；语音会话进行中 `busy_probe` 为真，
  hub 只弹气泡不朗读，不抢麦。
- 新增 `agent/resident/`：`tray`（菜单 + 跨线程信号桥）、`voice_host`
  （启停状态机，会话装配在后台线程）、`proactive_host`（本地队列消费）、
  `session`（QueryLoop/ToolContext 装配）、`ui`（无终端 UI 鸭子类型，
  `ask_user` 无法弹窗时如实返回空串）。
- 跨进程互斥复用现有 `mic_lock`：被终端 `/voice` 或另一实例占用时，
  托盘提示占用 PID 并回 idle。
- **修复**：托盘语音会话补挂提醒/截止日期工具（`registry_hook`，与 serve
  同口径）。此前未挂时，用户在托盘里说「提醒我喝水」会被模型绕道 Bash 建
  VBS（Windows SAPI 机械女音），而不是走 Scheduler + CosyVoice；现与
  `ProactiveHub` 共享同一 Scheduler/DeadlineTracker，到期播报走贾维斯音色。
- 托盘提醒/提示改为**自定义聊天气泡**（`agent/resident/bubble.py`）：贴在
  托盘图标正上方、小尾巴指向图标、电光蓝描边、6 秒自动淡出、点击关闭；
  替掉系统通知横幅（位置与样式不可控）。
- **修复（2026-12-02 实机三条）**：① 气泡淡入动画结束也会触发
  `finished → hide`，导致第二条消息一闪即隐——淡入/淡出拆成两个独立动画；
  ② 语音「退下」仍在待机（mode 非 idle），旧 `busy_probe` 把待机当忙，
  提醒永远不朗读——新增 `VoiceHost.is_busy()`（待机/空闲不算忙）；
  ③ 气泡与菜单状态在语音/播报线程直接操作 QWidget——`ResidentTray` 改
  继承 QObject + `@Slot`，信号连接改 `QueuedConnection` 排队回主线程。
- 测试：`tests/resident/` 23 例（新增语音宿主状态机、ResidentUI 与会话钩子用例）。

### 新增（终端本体常驻形态 P2：反应炉粒子 UI，2026-12-02）

- 语音进行时屏幕中央浮现反应炉粒子：三层粒子环 + 中心核，随麦克风/播报
  电平波动；Jarvis 电光蓝 / Friday 荧光绿。
- 新增 `agent/audio/level_hub.py`：汇总三路 RMS（TTS 播放块 / STT 录音帧 /
  Friday 的 `on_volume`），粒子每帧读 `latest()`；超过 0.5s 无新数据自动回落。
- 新增 `agent/resident/particles.py`（纯模型，可单测）与 `window.py`：
  `WindowTransparentForInput` 点击穿透、不抢焦点、不占任务栏；待机
  `idle_hide_seconds` 后隐藏并**停表**（隐藏即零 CPU，帧率上限 30）。
- 2026-12-02 波动调优（用户实机反馈“波动不明显”）：真实 RMS 常见只有
  0.05~0.2，旧映射几乎看不出变化——新增视觉增益 ×2.5、外扩峰值提到 0.22、
  核心脉动近一倍、转速随音量加快，并新增从核心向外扩散的**声波环**
  （安静/思考态不出现）。调参入口：`window._LEVEL_GAIN` 与
  `particles._LAYERS`。
- 2026-12-02 二次调优：粒子 110 → 160、视觉增益 2.5 → 3.5、外扩峰值
  0.22 → 0.285、核心脉动 0.07→0.135、波纹描边更亮。
- **修复**：`ResidentUI` 补齐实时引擎的转写回调（`on_user_transcript` /
  `on_ai_transcript` / `on_ai_transcript_delta`）——此前缺 `on_user_transcript`，
  Friday talk 首轮对话即报 `'ResidentUI' object has no attribute ...` 并退出。
- 测试：`tests/resident/` 39 例（新增粒子模型与电平总线用例）。

### 新增（Friday talk 待机唤醒，2026-12-02）

- 说「退下」不再退出 `/talk`：`end_conversation` 结束实时会话后进入**待机**
  （断开实时连接、不占实时计费），本地 QwenASR 短录音循环匹配唤醒词
  「星期五 / friday」（字面 + 拼音，与贾维斯的唤醒词区分）。
- **分层修正（2026-12-02）**：待机监听实现从 talk 层下沉到
  `agent/voice/standby_wake.py`，由宿主（终端 `voice_commands` / 托盘
  `voice_host`）以 `wake_waiter` 注入——恢复「talk 不依赖 voice」的分层
  守卫（tests/test_audio_layering_guard.py），职责也更合理。
- 喊「星期五」后自动重连新会话（约 2~3 秒：一轮 ASR 判停 + 握手）；
  **重连是新会话**，待机前的实时上下文不保留（在服务端）。
- 语音锁上提到 `run()` 外层：待机期间仍占用麦克风，防终端 `/voice`
  或另一实例抢麦；终端 ESC / 托盘菜单 `stop()` 均可打断待机循环。
- 测试：`tests/talk/test_realtime_standby.py` 5 例（唤醒词匹配、听到即返回、
  停止可打断、退下/退出分流）。
- **修复**：星期五播报时粒子不波动——实时链路的 `on_volume` 只送麦克风
  电平（AI 说话时还被回声抑制压低），扬声器帧从未喂电平。现在
  `response.audio.delta` 分片写入前喂 `level_hub`（与贾维斯 TTS 同口径），
  且 AI 说话期间不再用麦克风电平覆盖播放电平。

### 新增（终端本体常驻形态 P3：终端启动器 + 桌面快捷方式，2026-12-02）

- 新增 `agent/resident/shells.py`：探测 cmd / PowerShell / pwsh / Git Bash /
  Windows Terminal，并构造「在指定工作目录跑 jarvis」的启动命令（含空格/中文路径）。
- 新增 `agent/resident/launcher.py`：tkinter 选择框 → 先确保托盘进程在跑
  （`single_instance.is_running`）→ 在默认工作目录打开终端并运行 `jarvis`。
- 新增 `agent/resident/shortcut.py`：桌面 `JARVIS.lnk` 创建/删除/状态
  （PowerShell WScript.Shell，图标由 PIL 生成到 `~/.jarvis/jarvis.ico`）。
  入口：`python -m agent.resident.shortcut install|uninstall|status`。
- 测试：`tests/resident/` 58 例（终端探测/命令构造/快捷方式路径/单实例只读检查）。
- **修复（2026-12-02 实机）**：① cmd 窗口报「文件名、目录名或卷标语法不正确」
  且不启动 jarvis——`Popen(list)` 会走 CRT 引号转义，cmd.exe 不认；改为传原始
  命令行字符串，并用 `cwd=` 代替 `cd /d`；powershell 改用 `& 'path'`。
  ② Git Bash 漏检测——新增从 `where git` 推导安装根（本机在 D 盘也能找到）。
  ③ jarvis 解析优先当前解释器同目录（保证快捷方式跑的是这份代码）。

### 优化（托盘 UI 对齐驾驶舱风格，2026-12-02）

- 终端选择框重做为深色 HUD（配色取自 `hud_theme.THEME_TASK` 任务驾驶舱：
  深渊黑 + 电光青）：无边框可拖动、卡片式单选、选中项电青描边、
  自绘启动/取消按钮（悬停变色）。窗口尺寸按内容自适应收缩
  （实测 400×253，消除了列表下方的空白）。
- 托盘右键菜单应用深色 QSS（深渊黑底 / 电青描边 / 选中深青块），
  顶部新增状态行（● 贾维斯 · 聆听中 / ● JARVIS · 待命）。

### 新增（常驻能力补齐：MCP 接线 + wake_on_start，2026-12-02）

- **MCP 接入常驻进程**（`agent/resident/mcp_host.py`）：专用事件循环线程 +
  `MCPProxy` 跨循环代理（同循环直调、异循环 `run_coroutine_threadsafe` 投递）。
  解决“每次语音新开循环/Friday 委派独立循环”导致的 MCP client 绑定冲突；
  会话装配改用 `register_dynamic_tools`，顺带补上 CLI-Anything harness 与
  LoadSkill——托盘工具面与终端同源，不再阙割。
- **`[resident] wake_on_start` 接线**：为 true 时托盘启动 1.5 秒后自动进入
  Jarvis voice 待命（此前字段存在但无代码读取）；麦克风被占/缺 key 由
  `on_error` 气泡如实提示并回 idle。
- 测试：`tests/resident/` 65 例（新增 MCP 跨循环代理/生命周期用例）。

### 新增（jarvis CLI 接入常驻入口，2026-12-02）

- `main.py` 按职责拆分：argparse 契约 → `agent/cli_args.py`（113 行）；入口路由
  → `agent/cli_dispatch.py`（181 行）；581 行 REPL 主流程留在 `agent/main.py`
  （900 → 694 行）。`agent.main:main` / `parse_args` 保留再导出（console_scripts
  与既有测试不受影响）。
- 新增 CLI 参数：`--resident`（= `python -m agent.resident`）、`--launcher`
  （终端选择器）、`--install-shortcut` / `--uninstall-shortcut`。
- 验证：`jarvis --version` / `--help`（4 个新参数可见）/ `--install-shortcut`
  重建快捷方式；`tests/serve/engine + tests/commands` 349 passed；全量回归通过。

### 文档（常驻形态 P4：架构与入口文档同步，2026-12-02）

- `docs/architecture/08-Daemon模式.md`：更正「本仓库不再提供任何本地 GUI」的旧口径，
  新增 §2.1 常驻托盘形态（入口 / 9 项配置 / 三路线程拓扑 / 模块职责 / 状态→表现 /
  电平总线四源 / 性能红线 / 能力边界）；§七「托盘遥控」取舍行改为
  「2026-08 移除 → 2026-12 新形态回归」，写明新旧形态不是同一件事。
- `06-语音系统.md` 补电平总线 `level_hub`（四源与回落口径）；`01-总体架构.md` 目录树用
  `agent/resident/` 替换已删除的 `agent/daemon/` 并补 `audio/level_hub.py`；
  `07-UI层.md` 反应炉一节「现役实现只有一处」更正为两处；`00-索引.md` 同步 06/08 描述与阅读路径。
- `README.md` 增常驻托盘能力行、Quick Start 安装与启停步骤、平台支持行；
  `docs/guide/{desktop,development}.md` 补 v2.7 回归说明与目录树；
  `configs/settings.example.toml` 的 `[resident]` 入口注释改为已接线（不再写「P1 接入」）。
- 计划文末新增附录 F：实施记录与偏差（`level.py` → `level_hub`、自绘气泡、
  菜单未含「打开终端 / 重载配置」、MCP 提前接线、半双工会话仍不落盘、粒子二次调参、验证口径）。
- 验证：`pytest tests/resident tests/talk -q` 264 passed。

### 配置（settings.example.toml 两份模板对齐，2026-12-03）

- 根 `configs/settings.example.toml` 与包内 `agent/configs/settings.example.toml`
  长期分叉：根侧多 `[resident]` / `[percept]` / 语音委派键且 workdir 口径更新（2026-11-29）；
  包侧多 checkpoint / crawl / visualization / repair / update 与 ui 追踪键；
  `stt.silence_seconds` 一边 1.5 一边 2。
- 合并为同一份内容（219 个键）：以包内模板为基线（它既是 wheel 打包件，也是
  `load_settings` 在「零项目配置」时的项目层），补入根侧缺失的节与注释；
  根侧删除已废弃的 `[memory].auto_resume_session`（映射表早已不认，写它只会误导）。
- `stt.silence_seconds` 统一为 **1.5**（与 `Settings` 默认、docs/architecture/06 与
  config-docs 口径一致）。运行时默认值因此**只有这一处**变化；新增的 percept / resident /
  delegate / reminder_channels 键均等于 dataclass 默认值，属纯文档化。
- 新增 `tests/config/test_settings_template_sync.py`（两份逐字一致 + 关键节 + VAD 口径 +
  默认关守卫），与 `models.example.toml` 已有的同类守卫对齐，防止再次改一处漏一处。

### 修复（任务脊柱：审批阻塞自动重跑 + 启动静默续跑，2026-12-03）

- 现象：双击桌面图标开 REPL，未输入就刷出 14 次 `▶ Bash`。根因是 2026-12-02 遗留的
  「喝水」目标第二步（口语播报）被权限拦下后 `block_reason=approval`，驱动器按
  `APPROVAL_HOLD_S` 每小时自动重跑一次；每次重跑子代理都会探仓库找发声办法，再撞上
  Bash 语音绕道硬拦，如此往复（台账 `attempts=6`）。
- 修复：`TaskDriver._evaluate` 直接跳过 approval 阻塞步——批准前重试必然再被拒，
  重试只会烧 token；`/tasks approve` 仍是唯一放行通路，`APPROVAL_HOLD_S` 只用于台账
  显示「下次复查」。
- 启动可见：`CliSpineHost.start()` 非 verbose 也打印「哪些目标会在后台继续」，
  等授权的目标点名给出 `/tasks approve` / `/tasks cancel`。
- 提示词硬化：步骤提示词禁止用 Bash 调系统语音 / 脚本宿主，出声只用 ScheduleReminder；
  工具被拒就如实收尾，不绕道重试。
- 文档：`docs/fixlogs/w1-w3/task-spine-approval-auto-retry-fix.md`、架构 18 同步；
  `[tasks]` 模板注释补充（两份模板保持逐字一致）。
- 测试：新增 5 例回归；tasks 相关 138 passed。

## [2.6.4] — 2026-11-30

### 新增（/talk 委派联动 P1：星期五 → 贾维斯 → 子 Agent，2026-11-29）

- `[realtime_talk] delegate_enabled` 默认 **false**：开启后只多注册一个 `delegate_task`，
  由后台贾维斯（L1 主 Agent 级 QueryLoop，全量注册表 + `Agent` 工具）执行；
  关闭时工具面仍是两个内置工具，行为与当前完全一致。
- 结果注入用 user 消息承载“摘要 + 播报指令”后触发 `response.create`；
  P0 实测只发 system item 会被服务端拒绝（`no user message`）。
- L2 子 Agent 通过现有 `Agent` 工具并行派生，叶子、默认上限 3 个；结果由 L1 汇总，
  星期五单音色播报摘要（完整结果写任务日志）。
- 新增协作驾驶舱（可选）：委派开启且可视化开启时，首次委派弹出独立荧光橙 HUD，
  展示协作链、时间线、工具、权限、结果、指标、语音状态与原始事件流；窗口只读。
  默认贴屏幕左侧；旧版右半屏位置自动迁回左侧。
  代码：`agent/ui/cockpit_collab.py`、`hud_theme.THEME_COLLAB`。
- 修复外放回声被 ASR 当用户输入：AI 说完 6s 内的短句/高重合转写按回声拦截，
  不进入用户轮次、不喂权限桥、不触发模型回答；真实短指令白名单保留。
- 新增内置 `open_url`（系统默认浏览器）：打开网站直接由星期五完成，不再委派；
  避免 `firefox.exe` 不在 PATH 时 `start` 仍返回 0 的假成功。
- 委派打开网站/应用后不再用 Get-Process/sleep 轮询窗口标题：启动命令成功即汇总，
  避免浏览器已打开但结果晚 20 秒级。
- 修复委派 L1 调用 MCP 工具挂起：MCP session 绑定主事件循环，后台线程直接调用会等到
  `realtime_delegate_timeout_s`（120s）；`MCPClient.call_tool` 现桥回 owner loop。
- 移除 `/talk` 的 `tools_mode="all"` 与 MCP 全量装配：星期五固定 builtin（时间/目录/结束），
  复杂任务统一走 `delegate_task`；`realtime_tools_mode` 仅保留旧配置兼容，运行时不再生效。
- 工作目录优先级调整（2026-11-29）：`--workdir` > 安全启动目录 > 配置 `workdir`（兜底）
  > `~/.jarvis/workspace`；从 D 盘项目启动就用 D 盘，系统目录才回退默认工作区。
  文本模式环境段与 `/talk` 均注入只读启动目录，工具仍以 `workdir` 为会话根。
- `/talk` 人设注入工作区与“用户本次启动目录”：启动目录只用于回答“当前目录”，
  工具仍以 `workdir` 为唯一工作区；L1 贾维斯的系统提示同步带上两者。
- 修复 `/talk` 委派自我轮询：`delegate_task` 不再把 `task_id` 返回给实时模型，
  并拒绝“获取任务ID/执行结果”类伪任务；`busy` 明确要求等待自动播报。
- 新增内置 `list_directory`（只读，限制在工作区/启动目录内）：查当前目录直接由
  星期五完成，不再委派；“当前目录有什么”不再触发后台搜索。
- 权限 ASK 走语音二次确认桥：`permission_request` → 星期五问用户 → 一次性 token（TTL 60s）
  → 继续/拒绝；高风险仍按 deny 规则拒绝。
- S2 共享事件流：`task/progress/permission/artifact/cancel` append-only；退下/ESC 级联取消。
- 新增 `agent/talk/collab_store.py`、`agent/talk/delegate.py` 与 5 组测试；纯开关关闭时
  全量回归不改变现有行为。

## [2.6.3] — 2026-11-27

### 修复（npm 安装器被 PATH 中的坏 Python shim 带偏，2026-11-27）

- 实机复现：`npm install -g @acefelix/jarvis` 已成功找到 Python 3.13.14，但检测到 uv 后执行裸
  `uv pip install`，uv 重新扫描 PATH 并选中坏掉的 Chocolatey `python3.14.exe`
  （指向不存在的 `C:\python314\python.exe`），导致 postinstall 失败。
- `npm/install.js` 新增 `resolvePythonExecutable()`：把 `findPython()` 已校验的解释器解析为
  `sys.executable` 绝对路径；uv 安装改为 `uv pip install --python "<绝对路径>"`，不再让 uv
  自行挑选解释器。pip 回退路径原本使用 `python -m pip`，保持不动。
- 新增 `npm/install.test.js` 3 例，锁住「查询 sys.executable / 失败回退 / 带空格路径加引号」；
  `npm pack --dry-run` 确认测试文件不进入发布包。
- 复盘见 [npm-uv-python-selection-fix.md](../fixlogs/ci-release/npm-uv-python-selection-fix.md)。

### 优化（/talk 星期五体验：标签、自然退出、避免误挂断，2026-11-26）

- 终端转写标签 `🤖 贾维斯:` → `🤖 星期五:`，与人设对齐（此前身份看起来自相矛盾）。
- 退出自然化：用户说“退下吧 / 不聊了 / 去忙吧 / 再见 / 拜拜 / 没事了”即视为结束意图，
  直接调用 `end_conversation` 并顺口告别，**不再要求用户换一种说法，也不复述规则**；
  只有“停一下 / 等一下 / 暂停”才继续听；回答完一个问题不构成结束理由。
- 意图门拒绝只返回 `{"result": "continue"}` 中性标记（旧实现返回规则句，会被模型原样念出）；
  退出词表补入“去忙 / 先这样 / 晚安 / 走吧 / 结束吧 / 退出 / 关闭语音”。
- 新增回归：自然退下说法放行、报时后自发调工具被拦、拒绝不念规则、终端标签为星期五。
  复盘见 [talk-friday-naturalness-fix.md](../fixlogs/voice/talk-friday-naturalness-fix.md)。

### 修复（/voice 聊完一轮后进程静默退出，2026-11-26）

- `VoiceBargeWatcher.stop()` 原实现在主线程先 `close()` 输入流再 join 监听线程；
  Windows PortAudio 在 read/close 并发时访问违例（0xC0000005），进程无 traceback
  静默退回 shell（实机第 4 轮必现）。
- 改为 stop 只置停止标志 + join（2s），流由监听线程在 `finally` 自行关闭；
  `barge_in` 旧监听器同步修正。新增回归用例锁定「close 必须发生在监听线程内」。
- 复盘见 [voice-barge-stop-close-race-fix.md](../fixlogs/voice/voice-barge-stop-close-race-fix.md)。

### 变更（/talk 与 /voice 分层，2026-11-26）

- `/talk` 的 11 个模块（`realtime_*` + `talk_history.py`）迁入同级 `agent/talk/`，
  对应测试归位 `tests/talk/`；宿主 `engine_talk` / `voice_commands` 的 import 同步。
- 两条链路共用的 PyAudio 单例、AEC、麦克风互斥、厂商注册表下沉到 `agent/audio/`；
  归一化 RMS 统一到 `audio/dsp.py`，消除 `voice_barge` 借用 talk 模块的反向依赖。
- 删除生产零引用的 `client_vad.py` 与其专属测试（14 例）；`stt/common.py` 的 int RMS
  契约不同，保持不动。包内相对导入与对外 API 不变，只搬不改行为。
- 分层图、依赖硬约束与文件映射见
  [talk-voice-layering.md](../plans/voice/talk-voice-layering.md)。

### 变更（/talk 人设改为星期五，2026-11-26）

- `/talk` 实时语音的默认人设由「贾维斯」改为**星期五（Friday）**——贾维斯之外的
  第二位智能管家，被问身份时自称星期五；`builtin` 与 `all` 两种工具模式的身份段
  逐字一致（切工具面不换人格），终端与桌面/serve 路径共用 `default_instructions()`。
- 人设仍硬编码在 `agent/talk/realtime_talk.py`，**无配置项可改**；`/voice` 与文本模式
  的人设/画像注入（`agent/prompts/system.py`）不受影响，`/voice` 唤醒词默认仍是贾维斯。
- 新增 `tests/talk/test_talk_persona.py`（9 例）：身份段一致、回退生效、显式 instructions
  优先、退出意图门与「先告别再退出」话术不丢。

## [2.6.2] — 2026-11-26

这一版把语音交互补齐成「能被打断、会好好告别」：语音厂商解耦为注册表、`/talk` 默认
全双工并实现真打断（停流再启 + 音频闸门）、`/voice` 开口即停（AEC + 本地 VAD），
说「退下」时先播一句告别再退出；同时修掉无 pyaudio 环境下打断看守静默失效的缺陷。

### 变更（语音厂商解耦阶段一，2026-11-24）

- 新增 `agent/audio/providers.py` 厂商注册表与 `[voice] vendor`（默认 `dashscope`）：
  `/talk` 的端点/音色/模型、`/voice` 的识别后端改为查表；DashScope 取值原样搬运，
  行为不变；未知厂商与 `verified=false` 条目 fail-closed，不静默回落。
- `/listen` 改用统一 `voice_key` 解析（原先直接用主 LLM key，换成非 DashScope 模型时会拿错 key）。
- 同轮同步配置问答口径：262 项可问，72 项可代改（29 直接改 / 43 先确认）。

### 变更（实时语音默认全双工，2026-11-24）

- `/talk` 默认改为全双工：AI 说话期间麦克风照常上传（经 AEC 处理），开口即打断；
  外放回声大导致 AI 被自己打断时，把 `[realtime_talk] half_duplex = true` 切回半双工轮替。
- `realtime_half_duplex` 进配置真源表：可 `/config set realtime_half_duplex true|false`。

### 修复（实时语音插话被回声保护吞掉，2026-11-24）

- 有 AEC 时不再用 RMS 门槛过滤 `speech_started`：按官方文档一律停播/切轮；仅 AEC
  不可用时保留回声保护（旧实现会在 AEC 已消回声时仍把轻声插话当回声忽略）。
- 连续 `turn_detected` 取消的提示做 20 秒节流：首条展开事件链，其余只给一行短提示
  （事件链仍完整落盘 `diag.log`）。

### 变更（实时语音真打断：停流再启，2026-11-25）

- 终端 `/talk` 正常播放恢复直写（与改造前一致，保证连续）；`audio.delta` 按 40ms
  分片写、每片前检查打断代数，打断后剩余分片直接丢弃。
- 打断时 `_TerminalSpeaker.abort()` 只做 `stop_stream/start_stream`，**绝不 close**——
  实机 `close()+open()` 与录音线程并发直接 Segmentation fault（PortAudio 非线程安全）。
- 本地 VAD 前置：门槛 0.08、首帧出声满 500ms、连续 2 帧才触发；AEC 不可用或半双工
  时不启用；AEC 参考信号回到 recv 入队时喂。
- `/talk` 启动增加 `voice_state` 麦克风互斥：两个 `/talk`、或 `/talk` 与 `/voice`
  不能同时开麦（实机双引擎互相打断的根因）。
- 修复打断仍失效与误退出：本地 VAD 门槛 0.08 → 0.04（0.08 收不到“停一下”），
  `local vad sample` 改为不论高低每 2s 采样；`end_conversation` 增加退出意图门
  （最近一轮转写必须含退下/结束/再见等，否则拒绝执行），说“停一下”不再退出语音。
- 修复“叫他停还是把整段说完”：打断时置 `_discard_audio` 闸门，同一轮后续到达的
  音频帧一律不播（这些帧携带新代数，单靠 gen 检查拦不住），直到下一轮
  `response.created` 才解闸。
- 退出体验：说“退下/再见”等结束语时，Jarvis 先播一句告别再退出；工具调用轮
  不算告别，`_end_response` 等下一条非工具回复播完才结束会话（宽限 8s）。
- /voice 语音打断默认开：新增 voice_barge.VoiceBargeWatcher（AEC+本地 VAD、
  单实例 PyAudio、不 terminate），播报/推理中开口即停；TTS 播放 PCM 作 AEC 参考；
  移除死代码 _VoiceBargeInDetector，旧 _BargeInWatcher 改单实例不 terminate；
  interrupt_words 关键词打断由开口打断取代（字段保留兼容）。
- **回退**：首版「有界播放队列 + 独立 writer」实机导致断续/混乱（`underrun #1/#20/#100`、
  双引擎 `local vad level=0.500`），已删除 `agent/voice/realtime_playback.py` 及对应单测。
  设计与教训见 `docs/plans/voice/realtime-barge-in.md`。

### 修复（无 pyaudio 环境打断看守静默失效，2026-11-25）

- `VoiceBargeWatcher._run()` 为取 `paInt16` 而 `import pyaudio`，在未安装 pyaudio 的 CI
  runner 上抛 ImportError 被外层 except 吞掉，看守从不启动、语音打断静默失效（本地装了
  pyaudio 所以不复现）；改为模块级 `_PA_INT16 = getattr(pyaudio, "paInt16", 8)`。
- 新增 `tests/voice/test_voice_barge.py::test_runs_without_pyaudio_module`：把
  `sys.modules["pyaudio"]` 置 None 后 reload，断言常量兜底为 8 且看守仍能触发，锁死这类
  「本地绿、CI 红」问题。
- 配置口径：`[voice] barge_in` 代码默认改为 `true`，但用户/项目 `settings.toml` 里显式
  写 `barge_in = false` 仍会覆盖默认（实测「打断不生效」的真正原因），需手动改为 `true`。

## [2.6.1] — 2026-11-20

这一版集中修“目录不对就无法使用”的一类问题：从系统目录/只读目录启动不再崩溃或卡死，
并引入默认工作区；同时补齐 cmd 下的终端降级、人设卡失败的可观测性，以及 npm 发布
鉴权配置。

### 修复（系统目录启动崩溃与首轮卡死，2026-11-20）

- **检查点**：workdir 命中系统目录/盘根时禁用文件回滚并首屏提示；`git` 子进程改用
  Popen + 进程树终止，超时真正生效；超时后本会话停用；REPL 改为后台建卡，不再阻塞
  发送（`--workdir` 与普通项目目录不受影响）。
- **会话记忆**：workdir 不可写时回退到 `~/.jarvis/memory/projects/<名-哈希>`，启动
  不再 traceback；两处都不可用才按“无记忆”处理。
- **默认工作区**：显式指定 > 安全 cwd > `~/.jarvis/workspace`（自动创建）；修复
  `workdir` 漏在 TOML 白名单外导致配置写了不生效。
- 复盘：`docs/fixlogs/checkpoint-systemdir-block-fix.md`、
  `docs/fixlogs/default-workspace-fallback-fix.md`、
  `docs/fixlogs/workdir-unwritable-session-memory-crash-fix.md`。

### 修复（终端展示与可观测性，2026-11-20）

- 命令输出复用 REPL 的 120 列封顶 Console（修掉 `_global_console` 幽灵引用）；
- legacy 控制台（cmd）改用 ASCII 表格/面板边框与 `[!]/[x]/[?]/[提醒]` 标记；
- 人设卡失败分支带具体原因，失败后 10 分钟退避，不再每次退出重复告警；
- `jarvis --init` 生成全注释的 `settings.toml` 骨架并打印配置指引。
- 复盘：`docs/fixlogs/terminal-ui-cmd-render-and-mintty-resize-fix.md`、
  `docs/fixlogs/profile-persona-build-silent-failure-fix.md`、
  `docs/fixlogs/init-settings-toml-absent-fix.md`。

### 修复（npm 发布鉴权配置，2026-11-19）

- 2.6.0 的 npm 发布 404 根因是 `NPM_TOKEN` 失效（registry 上包与 scope 均正常，
  2.5.4 仍在）；补发走 Actions 的 **Re-run failed jobs** 即可，tag 固化的是旧 workflow。
- 删除 `publish-npm` 步骤里冗余的 `~/.npmrc` 写入：认证由 setup-node(`registry-url`)
  生成的 `NPM_CONFIG_USERCONFIG` 临时文件负责，写默认路径既不生效又误导排查。
- `npm/package.json` 的 `repository.url` 补 `git+` 前缀，消除 `npm pkg fix` 警告。

### 修复（CI 跨平台断言，2026-11-20）

- Windows 路径判定用例在 Linux CI 上跳过；盘根判定同时覆盖 POSIX `/`；
- 会话记忆回退语义同步既有用例（两处都不可写才返回 None）。

## [2.6.0] — 2026-11-19

这一版把画像记忆从“能记事实”推进到“一直懂我”：提炼触发收敛为每 7 条 + 终态、
衰减改为只降权不删除、补上事件轨与按需检索，并新增常驻人设卡；同时修掉清空画像
时旧人设卡与事件轨残留的缺陷。驾驶舱的「耗时」也拆成模型与工具两段。

### 修复（/memory clear 未清人设卡与事件轨，2026-11-19）

- 代码核对发现：`/memory clear yes` 只清 `profile.json`；旧 `persona.json` 仍被注入，
  `/memory events` 仍能看到“已清空”的旧行程。更糟的是空库会让 `build_persona` 返回 None、
  `startup_check_async` 对空库直接返回，旧卡**永久残留**且无法用 rebuild 覆盖。
- 新增 `profile_persona.discard()`：删除卡片与 pending，并刷新注入缓存；重建线程正在跑时
  拒绝删除并如实提示（删了也会被 worker 写回）。
- 新增 `profile_events.clear_events()`：整轨清空并返回删除条数；与 append 共用进程锁与
  跨进程文件锁，文件不存在 / IO 失败静默返回 0。
- `/memory clear yes` 一并调用两者，输出“已丢弃常驻人设卡 / 已清空事件轨（N 条）”。
- 测试：discard 3 例、clear_events 3 例、命令级 clear 断言扩展；全量 5383 passed。
- 复盘见 `docs/fixlogs/session-memory/profile-clear-orphan-persona-fix.md`。

### 新增（P6：常驻人设卡 + 全量分页 + 跨记忆边界，2026-11-18）

- **常驻人设卡**：新增 `agent/core/memory/profile_persona.py`，把全量条目蒸馏成
  600–800 tokens 的“他是谁”（固定 7 节）；`persona.json` + `persona_state.json`；
  每条 bullet 必须带 `sources` 接地，查不到来源即丢弃；超限按 current_focus→…→identity 裁剪。
- **只在退出重建**：正常退出（REPL / 桌面 `_shutdown`）在提炼后重建，最多等 15 秒；
  异常退出靠 `pending` + 下次启动补偿；新建/切会话不重建，会话内靠 L1 最近 5 条变化；
  `/memory persona [rebuild]` 查看或手动重建；首次无卡且有条目时启动首建一次。
- **注入**：有卡时注入人设卡 + L1 最近变化，无卡回退 P1c 核心注入；KG 画像存在时不重复注入；
  提示词声明“画像为自动观察，冲突时以长期记忆为准”。
- **全量浏览**：`RecallProfile` 新增 `mode="list"`（按类别+权重分页，20/页、最多 50，
  含休眠标记与分类统计），回答“你了解我多少”时可翻完全库。
- **跨记忆边界（P6a）**：`MemoryUpdate` 收紧为“仅用户显式要求记住时使用”；
  提炼 prompt 遇“记住/以后都”不再记成画像；写入前与 MEMORY.md 条目比对
  （≥0.85 跳过并计 `memory_md_skip`，0.6–0.85 计 `conflict` 但照写）；
  **画像永不改写 MEMORY.md**；仲裁顺序 MEMORY.md > KG 画像 > 本地画像/人设卡 > 会话记忆。
- 配置：`profile_persona_enabled=true`、`profile_persona_token_limit=800`；两份模板同步；
  `Settings` 261 字段。
- 测试：人设卡 16 例、golden 4 例、list 7 例、跨记忆 6 例；全量 5383 passed。
- 文档：`research/always-on-profile-memory.md`、`plans/profile-memory/profile-memory-p6-persona-impl.md`、
  09 架构、concepts、commands、README、plans 索引。

### 变更（驾驶舱耗时拆成模型/工具，2026-11-18）

- **HUD 与终端的「耗时」拆成两段**：原先只写「耗时 ELAPSED 7.6s」，而执行序列里两条
  命令是 467ms + 151ms，用户拿两者对比会以为统计在造假——实际是两个口径：总耗时含
  等模型往返与逐字生成，分步明细只有工具本身。
- `run_end` 新增 `tool_ms`：工具占用的墙钟**区间并集**（并行工具不重复计），与
  `duration_ms` 同口径可直接相减；HUD 完成带显示 `7.6s（模型 7.0s · 工具 0.6s）`，
  终端完成行同源。旧 trace 文件没有该字段时保持原句，不伪造 `模型 0ms`。
- 测试：区间并集 4 组（串行/重叠/包含/乱序零长）、`run_end` 必带 `tool_ms`、空闲
  不计入工具段、拆分与 clamp、终端渲染 3 例。复盘见
  [cockpit-elapsed-breakdown-fix.md](../fixlogs/ui/cockpit-elapsed-breakdown-fix.md)。

### 变更（提炼触发精简：去掉空闲触发，改为“每 7 条 + 终态”，2026-11-17）

- **空闲触发整体下线**（`profile_idle.py` 删除、`profile_refine_idle_minutes` 配置移除）：
  它只增加一条计时器路径与一个配置键，而退出/切会话已经覆盖主要尾巴。
- **默认每 7 条新消息提炼一次**（`profile_refine_min_delta` 6 → **7**）。
- **成功不再按时间节流**：水位 + 条数已限住频率；`profile_refine_interval` 仅用于**失败退避**，
  避免 provider 报错时每轮重试。
- **退出真正收干**：REPL 退出与桌面引擎 `_shutdown` 均把终态提炼等待最多 **15 秒**
  （daemon 线程否则会被进程退出直接带走）；切会话/新建仍只触发不等待。
- 异常退出（崩溃/强杀）无法在进程内触发，但水位不推进，尾巴保留并在下次同会话提炼时补上。
- `Settings` 字段实测 **259 → 258**（删除 idle 键；以 `dataclasses.fields` 实测为准——
  此前条目里的 205/207/209/211 为记账漂移，本次一并纠正口径）；两份 `settings.example.toml` 同步；
  台账去掉 `idle_sessions`。
- 测试：删除空闲触发 10 例；新增“成功不节流 / 失败退避”2 例；台账/ golden 用例同步改口径。

### 修复（提炼把推断当事实，2026-11-17）

- 实机发现“关注贵阳天气，可能与出差或探亲有关”被当成画像事实入库：抽取 prompt 规则写着
  “从行为推断取低”（等于允许写推断），且“一次性事件不记”与 P2c 的 episodic 互相矛盾。
- 抽取 prompt：改为“不要从行为反推性格或意图”+“禁止推测/替用户补因果”；
  “不是什么”列表改为允许**带明确期限的未来安排**（与 episodic 对齐）。
- 裁决 prompt：content 只写用户明确陈述部分（例：“下周五可能去贵阳出差” → 只写“下周五有出差安排”）。
- 解析硬闸：非 `episodic` 的 add/update 含“可能/也许/或许/大概/恐怕/应该是/不确定/猜测”
  直接拒收并计入 `rejected` 遥测。
- 测试：`TestSpeculationGate` 4 例；复盘见 `docs/fixlogs/session-memory/profile-refine-speculation-fix.md`。

### 修复（update 漏写类别把身份降级成 other，2026-11-15）

- 实机验证发现：裁决 prompt 的 `update` 示例没有 `category`，模型不写 → 解析默认 `other` →
  落盘直接建 `other/stateful` 新条目，`identity/permanent` 被降级成 `other/stateful`。
- `update` 缺省类别改为**继承目标旧条目**（`Decision.category=""`），lifecycle 同样继承
  （permanent 不被降级）；prompt 示例补 `category` 并写明继承规则。
- episodic 收紧：必须给 `expire_days`（否则回退为按类别派生）；“近期/最近”这类模糊说法不算临时事项。
- 测试：`TestUpdateCategoryInheritance` 6 例；复盘见 `docs/fixlogs/session-memory/profile-update-category-downgrade-fix.md`。

### 新增（P4 首批：检索 golden 集，2026-11-15）

- 新增 `tests/memory/test_profile_recall_golden.py`：15 组「提问 → 期望条目」，
  别名 + bigram 两级召回要求 **top-3 命中 ≥12**（实测 15/15）。
- 另断言关掉别名后“命中数不增加且不报错”，防止后续调参把降级路径弄崩。
- 定位：后续调半衰期 / 别名权重 / 注入预算的回归安全网，改召回参数先跑这批。

### 新增（画像按需检索 RecallProfile 工具，2026-11-15）

- 新增 `agent/tools/memory/recall_profile.py`：`RecallProfile(query, category?, top_k?)` 只读工具，
  `deferred=True` 经 ToolSearch 按需发现（不占每轮工具 schema）。
- 检索走纯本地 `recall_similar`（bigram + 别名 + 同类别），**不引向量、不发网络**；
  休眠条目也会被检索到（用户主动问起就该捕回来）。
- 提示词只在存在未注入条目（`dormant_count() > 0`）时补一句“可调用 RecallProfile”，小库不推销工具。
- 配置：`profile_recall_tool_top_k`（默认 8，夹 1–20）；`Settings` 210 → **211**，两份模板同步。
- 测试：新增 `tests/tools/test_recall_profile.py`（13 例）+ 提示词条件出现 1 例。

### 新增（事件轨：临时事项独立留痕，2026-11-15）

- 新增 `agent/core/memory/profile_events.py`：`~/.jarvis/memory/events.jsonl` append-only 事件轨，
  提供 append / load / recent / prune；坏行跳过、IO 失败静默（旁路绝不打断主流程）。
- 提炼裁决段新增可选契约：`"lifecycle": "episodic"` + `"expire_days"`（1–365，从今天算）；
  非 episodic 的候选会被**强制清空**这两个字段。
- episodic 事实入库时算好 `expire_at`（到期由 `expire_episodic` 出清），同时追写事件轨；
  其他类型不写事件（事件轨只服务临时事项）。
- 事件轨默认**不注入** system prompt；新增 `/memory events [n]` 查看最近未过期事件（默认 5、最多 50）。
- 每日维护按 `profile_event_retention_days`（默认 90，0 = 只删到期项）清理“到期或过老”记录。
- `Settings` 209 → **210**；两份 `settings.example.toml` 同步。
- 测试：新增 `tests/core/test_profile_events.py`（16 例）+ 裁决解析/落盘 4 例 + 命令 2 例。

### 变更（画像衰减改为降权：不删条目，只调权重，2026-11-15）

- **不再按半衰期删条目**：`decay()` 拆为 `expire_episodic()`（只出清显式到期的 episodic）
  与 `audit_freshness()`（只统计休眠数，**不改数据**）；confidence 不再被时间反复乘。
- **派生权重**：`weight = confidence × 0.5^(距最近确认天数/30)`（读时计算，不落盘）；
  低于 `DORMANT_WEIGHT_FLOOR=0.10` → 休眠：不注入、不占预算，但**留在库里**；
  再被提及（noop/合并）刷新 `last_referenced_at` → 权重自动回到 confidence（复活）。
- **注入**只用 `active_entries()`；**召回**不排除休眠条目（仍是 update 的合法目标），权重作同分排序；
  **超容量淘汰**改为按权重最低先淘汰（唯一“容量兜底才删”）。
- `/memory` 改为按权重排序并展示「权重 0.32 | 休眠」，头部提示休眠条数；休眠条目仍可见。
- 删除路径收敛为三条：episodic 显式到期、超 200 条容量淘汰、用户/模型显式 `delete`。
- 测试：TestFreshnessWeight 6 例（权重/休眠/注入跳过/容量淘汰/不删除）+ 生命周期用例改口径。
- 半衰期 30 天与休眠阈值 0.10 仍为经验值，待 P4 评测集校准（本轮不动数值）。

### 修复（画像衰减依据是死字段，2026-11-15）

- 核对发现 `last_referenced_at` / `ref_count` **从未被写入**：`decay()` 声称“被引用/被再次提及就续命”，
  实际只看 `updated_at`，stateful 事实约 90 天必被删。
- 新增 `ProfileStore.touch_reference()`：提炼裁决为 `noop`（新消息里又说到同一事实）时调用，
  刷新 `last_referenced_at` 并 `ref_count+1`；`merge_or_add` 命中重复也算一次再确认（+1）。
- `/memory` 列表在 `ref_count>0` 时展示“提及 N 次”，续命依据对用户可见。
- 测试：`TestReferenceWiring` 4 例 + `TestNoopRenewal` 2 例 + 列表展示 1 例。
- 复盘见 `docs/fixlogs/session-memory/profile-decay-reference-wiring-fix.md`；半衰期 30 天/0.15 仍为经验值，待评测集校准。

### 新增（画像软删除：update 不再抹掉旧值，2026-11-15）

- `ProfileEntry` 新增 `invalidated_at` / `superseded_by`；`update` 落盘改为
  “建新条目 + 旧条目打失效标记并用 `superseded_by` 指向新条目”，历史可追。
- 失效条目**不再注入、不召回、不参与去重/衰减/展示**；`entries()` 默认只返有效条目
  （`include_invalidated=True` 取历史），`get()` 同理；`len(store)` 只算有效条目。
- `merge_or_add` 跳过失效条目（不把旧值“复活”）；`dedup_all` 只归并有效条目并保留历史；
  `prune_over_limit` 先淘汰失效条目；`decay` 跳过失效条目。
- `delete`（模型明确要求删）仍物理删除；`/memory` 末尾提示“另有 N 条已被新事实取代”。
- 测试：新增 `TestSoftDelete`（8 例）+ `TestSoftDeleteOnUpdate`（3 例）+ 命令 1 例。

### 新增（画像生命周期分层：permanent 不再被半衰期磨，2026-11-15）

- `ProfileEntry` 新增 `lifecycle`（permanent / stateful / episodic）与 `expire_at`；
  `profile.json` version 2 → **3**（老库缺字段读取时按类别派生，不写盘迁移）。
- **类别派生**（确定性）：identity / relationship / aspiration → permanent；
  其余（偏好/作息/工作习惯/心思/工具/在做的事）→ stateful；episodic 留给带到期时间的事实。
- **decay 分流**：permanent 不动；episodic 到期直接出清（未设 expire_at 则按 stateful 走）；
  其余仍 30 天半衰期，<0.15 清除；manual 条目继续完全豁免。
- **合并防护**：merge_or_add / dedup_all 取更稳的 lifecycle（permanent 不被 stateful 降级），
  `expire_at` 取大；新增 `decay(now=)` 注入点供测试。
- 测试：新增 `TestLifecycle`（9 例：派生/兼容读/三类 decay/合并与归并）。

### 新增（画像提炼遥测：`/memory` 看得见上轮做了什么，2026-11-15）

- 台账 `RefineState` 新增 `last_report`：抽取 / 新增 / 更新 / 删除 / 合并 / 跳过（noop）/ 拒绝
  七项计数，随 `advance()` **同一次锁+写**落盘（不多一次 IO）；白名单 + 非零值过滤，
  脏值静默丢弃，不影响水位读写。
- 提炼 worker 成功后写入该计数；失败轮次只记 `last_error`，不污染上轮遥测。
- `/memory` 头部新增一行「上次提炼 mm-dd HH:mm：新增 2 / 跳过 3 / 拒绝 1」；
  库为空时也展示，能看出“上轮全被硬闸拦了”这类情况。
- 测试：台账 4 例（白名单/保留旧值/脏值）+ golden 2 例（写入与失败不写）+ 命令 2 例。

### 新增（画像注入侧：主题优先 + 两轮填充 + 预算口径，2026-11-15）

- **渲染拆出** `agent/core/memory/profile_inject.py`：`ProfileStore.render_for_prompt` 只负责取快照，
  排序与预算裁剪进新模块（局部导入避免与存储层成环）。
- **主题优先**：`profile_inject_prefer_topics` 命中的类别置顶（空列表＝保持旧排序），
  无论用户问什么，注入的不再永远是“高置信那批”。
- **两轮填充**：主题命中 → 短条目（长度 ≤ 中位数）→ 长条目，逐条试装、放不下就跳过；
  一条 40 字事实不再挤掉 4–5 条短事实。
- **预算口径可切换**：`profile_inject_token_budget_mode` = `pseudo`（默认，`len/4` 兼容现状）/
  `weighted`（中英分权真 token，中文不再低估六成）。**默认不变**；切 weighted 需同步下调
  `profile_inject_token_limit`，具体值待评测集实测定，不凭估算改。
- **空白条目**：内容全空白的条目不再渲染（原先会输出一行空横杠白占预算）。
- **配置**：新增 2 键；`Settings` 字段 207 → **209**；两份 `settings.example.toml` 同步。
- **测试**：新增 `tests/core/test_profile_inject.py`（23 例）；画像相关合计 **154 例通过**。

### 新增（画像提炼两段式 + 四操作裁决 + 别名，2026-11-15）

- **两段式**：① 抽取（第 1 次 LLM，只读增量对话，**不带旧画像**）→ ② 逐条召回（纯本地 top-K）
  → ③ 裁决（第 2 次 LLM，候选 + 各自近邻）→ ④ 落盘。候选与裁决不再互相污染。
- **四操作**：`add` / `update` / `delete` / `noop`。`noop` 是“不记”的正式出口，
  承接“看着像重复但不值得改”的全部情况——只给 add/update 时，重复是协议逼出来的。
- **硬闸**：空内容、>40 字、非法 op 直接拒绝并计 `rejected`；类别白名单；置信度 clamp 0.3~0.95。
- **别名**：`add`/`update` 生成 2–5 个（每个 2–6 字），合并取并集≤ 8；`profile.json`
  version 1 → **2**（旧文件缺字段按 `[]` 读，不迁移不备份）。
- **召回打分**：`ProfileStore.recall_similar` = bigram 相似度 + 别名命中 0.30 + 同类别 0.15。
- **配置**：`profile_recall_top_k`（默认 5）、`profile_aliases_enabled`（默认 true）；
  `Settings` 字段 205 → **207**。
- **成本**：每次提炼从 1 次 LLM 变 2 次（裁决段多带候选与近邻，别名 +~50 token）；
  由于 P0 已干掉整窗重喂，总成本仍低于改造前。
- **测试**：新增 `tests/core/test_profile_resolve.py`（19 例）；画像相关共 **800 passed**。
- 注入侧改造当时未做（`profile_inject_prefer_topics` 未进配置表，避免死配置），
  已在下一刀 P1c 补齐（见上一条）。

### 新增（画像提炼改为水位增量，不再重喂整窗，2026-11-14）

- 新增 `agent/core/memory/profile_ledger.py`：按会话记录 `refined_until`（已提炼到第几条），
  提炼只喂 `messages[refined_until:]` 的增量。根治“每 600 秒把最近 40 条重喂一遍、
  同一事实被反复发现”的重复源头。
- 节流依据从“最近一次成功”改为“最近一次尝试”（`last_attempt_ts`）：provider 持续报错时
  不会每轮重试（每次 `_auto_save` 都起线程）。
- 新增终态触发：退出 / 切换会话时 `final=True` 无视节流，把最后一段增量收干。
- 新增空闲触发：60 分钟无新消息（且仍有 ≥`profile_refine_min_delta` 条增量）时补提炼一次。
  用**每会话一次性 Timer**而非宿主 Scheduler——后者会把内部任务持久化进 `schedule.json`
  并出现在 `/schedule` 列表里。
- 新增配置：`profile_refine_min_delta`（默认 6）、`profile_refine_on_exit`（默认 true）、
  `profile_refine_idle_minutes`（默认 60）；`Settings` 字段 202 → **205**
  （记忆提炼参数不进真源表，与现有 `profile_*` 一致）。
- **画像边界校正（2026-11-15）**：提炼 prompt 改为"只记关于本人"的正面清单 + 排除清单
  （助手工作流、命令/端口/路径、技术实现细节、环境状态、一次性事件），类别新增
  `personality`（性格）/ `aspiration`（愿望抱负）/ `mindset`（心思）；判断口径固定为
  "这条 5 年后还成立吗？描述的是人还是事/系统？"；细碎事实归长期记忆 `MEMORY.md`。
- 台账健壮性：50 会话 LRU；损坏当空表；`/rewind`、`/compact` 导致消息变少时自动下调水位；
  读-改-写全程持跨进程锁，拿不到锁只更新内存（不阻提炼）——Windows 下读写与 `os.replace`
  撞车时加短重试，不再把水位误读成 0。
- **修复（2026-11-15 实机测试）**：短尾巴（1–5 条增量）原先被两处门槛同时挡住——
  主路径 `delta < min_delta` 提前返回且不排空闲，空闲判定也用 `min_delta`。现改为：
  增量不足时也排空闲兜底，空闲门槛降到 **delta ≥ 1**（已按小时限流）；
  `/memory refine` 改走 force 增量路径（不再整窗重喂、来源不再是 `manual-refine`）。
  另修测试 worker 晚于 fixture 写回真实台账的问题，并清理已写入的 `s1` 脏数据。
  复盘见 `docs/fixlogs/session-memory/profile-refine-tail-lost-fix.md`。
- 测试：新增 `tests/core/test_profile_ledger.py`（15 例）、
  `tests/core/test_profile_refine_golden.py`（12 例）与 `tests/core/test_profile_idle.py`（10 例）；
  画像相关合计 **88 例通过**。

### 文档（更新日志分册化，2026-11-14）

- `docs/log/CHANGELOG.md` 1420 行 → **604 行**：主文件只留 `[Unreleased]` 与当前 **2.5.x**，
  历史按 minor 系列分册：`changelog/v2.4.md`（167 行）/ `v2.3.md`（666 行）/ `v2.2.md`（13 行），
  单文件均低于 900 行门禁；主文件顶部新增「历史版本索引」。
- 册子内原日志的相对链接统一补一级（`../fixlogs/...` → `../../fixlogs/...`），
  头部回指主文件的链接保持 `../CHANGELOG.md`；markdown 链接门 0 死链。
- 切分由一次性脚本完成并自检：**14 个版本段逐行一致**（按 `## [x]` 分段对比）+ 版本段总数守恒；
  脚本用后即删，已发布内容一字未改。

### 修复（CI 环境：Linux / Python 3.14，2026-11-14）

- **5 条用例在 ubuntu CI 变红，本地 Windows 全绿**，均为测试环境假设，不涉及运行时改动：
  - `tests/tools/test_screenshot_image_ref.py` 4 条：用例的假 pyautogui 里真的 `from PIL import Image`，
    而 `pillow` 只声明在 `[gui]` / `[camera]`，CI 只装 `.[dev]` → `No module named 'PIL'` 被工具侧的
    `except ImportError` 兜成“pyautogui 未安装”。修法：`[dev]` 补 `pillow>=10.0.0`
    （刻意不装 `[gui]`：无头 Linux 的 pyautogui 还要 X11/scrot，不值得为测试引入完整 GUI 栈）。
  - `tests/permissions/test_yolo_scope.py::test_explicit_empty_hard_deny_disables_only_that_list` 1 条：
    目标取 `Path.home()/.ssh/id_rsa`，而保护根默认是 `c:\\`；POSIX 上 home 不在 C 盘，于是从 ASK 落成 ALLOW。
    修法：保护根显式传当前用户 home，让“两条清单互不顶替”这条不变量平台无关；默认 C 盘根由
    `test_guard_roots_default_is_c_drive` 单独钉住，覆盖不丢。
  - 复盘：新增 `docs/fixlogs/ci-release/ci-linux-screenshot-and-yolo-fix.md`。

### 新增（图片驾驶舱 P0：终端终于能看见图，2026-11-11）

- **背景**：终端此前只有图片**入站**通道——`ScreenShot` / `CameraShot` / `BrowserScreenshot`
  把图编码成 base64 送给模型，人却看不见。模型说「我看了截图，按钮在右下角」时，用户无法
  核对它看的是不是同一张图；`operation-visibility` 计划里「失败截图未做」也卡在同一处。
- **数据面**：新增 `ImageRef`（`agent/core/images.py`）——只带路径与元信息、**不含字节**，
  与 provider 契约的 `ImageContent` 彻底分工：前者给人看（原图 + 屏幕适配），后者给模型看
  （≤1280 / JPEG85），两条尺寸链不混用。工具把引用放进 `ToolResult.trace_meta["image"]`
  （`tool_after` 的 payload 压根不含 images），`trace` 派生 `image_show` 事件时**用 `ImageRef`
  白名单重建**：直接 `**image` 展开会把上游误塞的 base64 一路落进 JSONL 与事件流。
- **展示面**：新增 `agent/ui/cockpit_image.py`（`ImageWindow` + `ImageManager`）与
  `agent/ui/image_cache.py`（缩放尺寸/缓存键/存活判定/布局纯函数）。480×600 独立窗，
  **默认屏幕左上角、整面可拖、位置记 `ui_state.json` 的 `image` 段**；大图按窗宽适配，
  缩略条点击与滚轮切换，元信息显示来源/尺寸/格式/体积/时间/路径；文件被清理时显示
  「图已过期」并保留元信息。
- **生命周期**：与抓取舱同构——有图才弹、结束保留、✕ 只隐藏、下轮自动重现、主 HUD 隐藏时
  同步隐藏、终端前台时让位置顶（`TerminalAwareTopmost` 新增 `peers`）。
- **落点**：`CameraShot` 复用 `~/.jarvis/cam`；`BrowserScreenshot` **新增落盘**
  `~/.jarvis/media/browser_*.png`（此前只在内存里编码，没有路径就没法展示）；
  `ScreenShot` 落点不变（系统临时目录）。
- **配置**：`[visualization]` 新增 `image_window`（auto/off）、`image_max`（1–24，默认 12）、
  `image_thumb_px`（48–160，默认 88），四处同步（settings / settings_domains / catalog / 模板）。
- **`ui_state.json` 改分段读-改-写**：原先 `save_position` 整文件覆盖、只写 `cockpit` 段；
  新增 `image` 段后两个窗口会互相冲掉对方位置。写入统一走 `_write_section`。
- **文案边界**：窗口标题写明「不改变模型的图片回执」，`image_receipt` 的「附上不等于看见」
  一字未改；工具回执里禁止出现「已为你显示 / 已确认」。
- **重构**：`cockpit_window.py` 已顶到 900 行门禁，先把 `_draw_feed` / `_draw_fetches` 与
  `_section` 的坐标收进 `cockpit_detail.py`（`draw_feed` / `draw_fetches` / `draw_section`），
  900 → 894 后再接线。
- **测试**：新增 `tests/ui/test_cockpit_image.py`（纯逻辑）、`tests/ui/test_image_state.py`
  （状态与生命周期，假窗口注入）、`tests/core/test_trace_images.py`（派生、脏值、无 base64）；
  `tests/ui/test_cli_cockpit.py` 的「全 off」用例同步补上图片驾驶舱，并新增「只开图片驾驶舱仍建根窗口」。
  全量 **4970 passed / 2 skipped**。
- **本地预览**：`python -m agent.ui.image_demo` 生成三张不同尺寸的测试图并只弹图片驾驶舱，
  不跑真实对话、不需要模型与 pyautogui，用来快速看形态（`agent/ui/image_demo.py`）。

### 修复（图片驾驶舱把三个截图工具打挂，2026-11-11）

- **现象**：真实会话里 `ScreenShot` 连试三次全挂，报
  `TypeError: ToolResult.ok() got an unexpected keyword argument 'trace_meta'`；
  同一路径的 `CameraShot` / `BrowserScreenshot` 一起挂（`Crawl` / `WebExtract` 不受影响，
  它们用 `ToolResult(data=..., trace_meta=...)` 直接构造）。
- **根因**：`ToolResult` 这个 dataclass **早就有** `trace_meta` 字段，但 `ok()` 工厂方法
  从来没透传它。图片驾驶舱那三处写成 `ToolResult.ok(..., trace_meta=...)`，于是每次调用都在
  构造结果时抛 `TypeError`——典型的「加字段忘了改 classmethod」。
- **修法**：`ok()` 增加 `trace_meta` 参数并透传（`error()` 不收该参数，守卫明确禁止绕过）。
- **为什么测试没拦住**：全仓此前**没有任何用例真的跑过 `call()`**（需要 pyautogui / 摄像头 /
  浏览器），图片驾驶舱的测试都停在 `trace_meta` dict 的派生逻辑上。已补两道门禁：
  - `tests/core/test_tool_result_contract.py`：AST 扫 `agent/` 下所有 `ToolResult.ok/error(...)`
    调用，把 keyword 名与签名（唯一真源）逐个比对，命中即报**文件:行号**。反向变异验证过：
    把 `trace_meta` 从签名里去掉，守卫立刻抓到 `screen.py:205` / `camera.py:213` /
    `browser.py:328` 三处；
  - `tests/tools/test_screenshot_image_ref.py`：假 pyautogui 真跑 `ScreenShotTool.call()`，
    断言 `trace_meta["image"]` 完整、尺寸取**原图**（不是回传模型的缩放值）、不含 base64、
    回执仍带「附上不等于看见」。

### 修复（多模态模型看不到工具截图，2026-11-12）

- **现象**：`deepseek-flash` 官方已是**多模态**（[Vision 文档](https://api-docs.deepseek.com/guides/vision)：
  能读截图里的文字），但 jarvis 截图后模型反复回报「我拿不到画面内容」，还写了十几秒
  内心戏。图片驾驶舱里人类看得见，模型看不见——两边各自以为对方知道。
- **根因两层**：
  1. `_messages_to_openai` 里 `role="tool"` 的 content **只能是字符串**，图片塞不进去。
     代码只在末尾拼一句 `[附带 N 张图片]`，注释写着「后续如需视觉 tool_result 再追加
     独立 user 消息」——**从未实现**，图等于被丢掉；
  2. DeepSeek 明文规定**图片只允许出现在 user 消息**（出现在 system / assistant 里
     直接 400），所以正确姿势就是另起一条 user 消息，这正是上面那步没做完的事。
- **修法**：新增 `_tool_images_message()`，把工具结果里的图（取最近 `_MAX_TOOL_IMAGES=4`
  张，远低于单请求 48MiB 上限）转成一条 `user` 消息带 `image_url`（base64 data URL，
  与用户直接贴图同构）；tool 消息末尾改写成「见下一条消息」。
- **文案配套**：`image_receipt()` 增加 `visible` 参数，判据由工具经 `vision_hint(ctx)`
  取到（唯一真源仍是 `model_capability`）：已知有视觉就直说「你可以看到这张图」，
  已知无视觉就直说「你只拿到路径，不要描述画面内容」，只有未确认时才保留旧的条件式
  提醒。模型不再拿「附上: 是」误判自己看得见。
- **实测**：造一张含 `JARVIS VISION CHECK / CODE 7391-ALPHA` 的图，走
  `_messages_to_openai` → 真发 `deepseek-flash`，返回 **`7391-ALPHA`**（思考里逐行读出
  了图上三行文字）。全量 **5007 passed / 2 skipped**。
- **顺带记录**：`max_tokens` 太小 + 思考模式会让视觉任务返回空 `content`
  （首次验证 `max_tokens=60` 全被 `reasoning_tokens` 吃掉）；依赖看图的任务要给够
  输出预算。

### 重构（三舱视觉：三色纪律 + 共享材质，2026-11-12）

- **依据**：`posters/jarvis-cyberpunk-design-philosophy.md`（Neon Doctrine）。先生指定三舱
  主色：任务驾驶舱电光青 `#00d4ff`、爬虫驾驶舱品红电流 `#ff2d78`、图片驾驶舱荧光绿 `#39ff88`。
- **`hud_theme` 重写为色板模型**：`HudTheme` + `THEME_TASK/CRAWL/IMAGE` 三个实例；
  **任务舱是全局默认**，旧常量名（`CYAN`/`GRID`…）继续指向它，因此工具卡、代理卡、
  详情浮层三个子组件零改动即换新色。
- **材质三舱共用一份**：`draw_background`（深渊黑 + 4px 扫描线 + 28px 网格 + 固定种子
  96 粒噪点 + 左右侧刻度）与 `draw_frame`（外框 + 四角 HUD 括号），替掉三个舱各自手写
  的网格/角标；`glow_text` 统一「先辉光后亮字」，支持 `fill` 覆盖让成/败数字也能发光。
- **语义色跨舱统一**：成 `#33f0c0` / 败 `#ff4d6a` / 警告 `#ffb347`，只有主色随舱变；
  品红舱的失败色刻意偏橙红，避免与主色糊成一片导致成/败不可辨。
- **改名**：「图片窗口」→「图片驾驶舱」，类 `ImageWindow` → `ImageCockpit`，标题
  `IMAGE COCKPIT // 图片驾驶舱`；爬虫舱标题补全为 `CRAWL COCKPIT // 爬虫驾驶舱`。
  配置键 `image_window` 与文件名 `image-window.md` 刻意保留（改名会破坏既有配置与链接）。
- **新增预览**：`python -m agent.ui.hud_preview` 一次弹三舱对比配色（不跑模型、不需要 key）。
- 行数：`cockpit_window` 894 → 884、`cockpit_crawl` 857 → 838（删掉重复的网格/角标实现），
  `hud_theme` 89 → 约 340。全量 **5007 passed / 2 skipped**。

### 修复（三舱可读性：文字看不清、线条不清晰，2026-11-12）

- **现象**：先生实测后反馈「文字看不太清，线条不够清晰」。
- **原因两条，都在我自己上一版里**：
  1. 为了「暗部必须保留材质」，我把 `dim` 压到 45–55% 白度，又铺了 **4px 间距的扫描线**
     ——小字压在横纹上必然糊；噪点 96 粒进一步压字。
  2. 结构线（外框、分区线、面板边、✕ 圆圈）用的是 `accent_dim`（如 `#0b4d66`），
     太暗，读者分辨不出区块边界。
- **修法**：
  - `HudTheme` 新增 **`rule`**（结构线色，介于主色与辉光之间：TASK `#1b9fc4`、
    CRAWL `#c2195c`、IMAGE `#1fbf6b`）；`draw_frame` 外框、三舱的汇总格/面板边/
    分区延长线/✕ 圆圈共 10 处全部改用它；
  - 文字提亮：`text` 提到 ~93% 白度、`dim` 提到 ~65%（三舱各自带主色色相）；
  - 纹理退后：扫描线间距 4px → **6px**、噪点 96 → **64** 粒、`grid` 各降一档
    ——单舱绘制项 344 → **262**。
- **刻意不动字号**：试过整体 +1，但各舱文本是按字符数 `clip()` 的（`clip(56)`、
  `clip(62)`…），字号一涨就会顶出面板，需同步重算所有截断宽度。本轮先靠对比度解决；
  若仍嫌小，下一轮统一调字号并一并重算 clip。

### 修复（三舱可读性 II：文字与结构线再提一档 + 爬虫舱收窄，2026-11-12）

- **第一轮修完仍看不清**。先生三张实测截图指出两处根因（与字号无关）：
  1. **分区标题用了 `accent_dim`**（如品红 `#6d1035`）——「抽取 // EXTRACT」
     「拓扑 // TOPOLOGY」几乎不可见。改为 `rule`，与结构线同级可见。
  2. **`dim` 作为信息色太暗**：耗时列、数据流、路径、说明全用它，在深渊黑上
     「背景与字体分不清」。三舱 `dim` 统一提到约 80% 白度
     （TASK `#bcd9e6` / CRAWL `#e0b9c7` / IMAGE `#c2e8d6`）。
- **结构线再亮一档**：`rule` 提到接近主色（TASK `#46cdef` / CRAWL `#ff5c9a` /
  IMAGE `#59ffab`）；任务舱的 ✕ 圆圈与两条分隔线、图片舱 footer 线一并改用它。
- **爬虫驾驶舱收窄**：`CRAWL_W` 560 → **500**；两处长行截断同步收紧
  （统计行 84 → 70、拓扑统计 88 → 72），否则会顶出面板。
- `HUD v1` 角标从 `CYAN_DIM` 改 `DIM`。
- 字号仍未动：各舱按字符数 `clip()`，需统一重算；本轮纯靠亮度层次解决。

### 修复（任务驾驶舱只剩背景和标题，2026-11-12）

- **现象**：先生截图显示任务驾驶舱只剩背景网格与标题，正文全无。
- **根因**：上一轮把 `CYAN_DIM` 换成 `RULE` 时**漏了 import**，`_draw_header` 画完
  标题后抛 `NameError`，被 `_pump` 的 `except` 记进 diag 吞掉——于是只画到标题为止。
- **为什么三道检查全绿**：`py_compile` 只查语法（`NameError` 是运行时）；`tests/ui`
  257 条用假窗口替换 `CockpitWindow`，从未执行 `_Hud.draw()`；人工冒烟只验「不崩」，
  异常被吞后进程照样活着。
- **修法**：补 import；新增 `tests/ui/test_hud_render_guard.py` 两道闸——
  ① ruff `F821` 扫 `agent/`（漏 import 即红，CI 有效）；② 真 Tk 渲染守卫（有显示
  环境才跑），断言 `draw()` 后 canvas item > 200 且文字 ≥ 10 段，"只剩背景"立刻红。
- 真机复核：任务驾驶舱 **309 items / 31 段文字**；全量 **5009 passed / 2 skipped**。

### 修复（熔断的 MCP 工具被反复调用，2026-11-12）

- **现象**：`tyc-mcp` 熔断后，模型在一次任务里**连调 4 次** `search_companies`，
  每次都拿到「已熔断 (3 次失败，156s 后重试)」，白费 4 步与近半分钟。
- **根因三条，都不是模型"记不住"**：
  1. 熔断状态只出现在**调用之后**的结果里；工具列表里那个工具看起来完全正常——
     模型在"选工具"那一刻没有任何依据；
  2. 错误文案只陈述事实，没有「别再试」的指令；
  3. `{e}` 直接插值 `KeyError`，文案还带一对引号，像底层异常而不是明确裁决。
- **修法**：
  - `MCPToolWrapper.description` 改为**动态 property**：熔断期间追加
    「`[不可用]` 该 server 已熔断（连续失败 N 次），约 R 秒后自动恢复……」；
    未熔断时逐字节返回原描述（不破请求前缀缓存）；冷却到期或未达阈值都不谎报。
    文案刻意用 GBK 可编码字符（emoji `⛔` 会让 `/tools` 一类打印在 cp936 控制台上
    直接抛 `UnicodeEncodeError`）；
  - `call()` 的未连接/熔断错误标 **`retryable=False`**（自愈层不再重试），文案写明
    「不要再调用本工具：熔断解除前每次调用都会立即失败。请改用其他来源，或直接向
    用户说明该数据暂不可得。」；顺带修掉 KeyError 的引号。
  - `MCPClient` 新增 `breaker_remaining()`（失败次数 + 剩余秒数），作为唯一状态源。
- 测试：`tests/tools/test_mcp_tool_breaker.py` 7 条（描述三态、过期不谎报、
  错误不可重试、无引号）。全量 **5016 passed / 2 skipped**。
