# 开发者指南

> [← 返回 README](../../README.md) · [总体架构](../architecture/01-总体架构.md) · [发布流程](#自动发布流程)

---

## 目录结构

```
agent/
├── main.py            # 入口（REPL / --serve / --doctor 分发）
├── bootstrap.py       # 装配工厂（provider / checker / recovery / context 构建）
├── doctor.py          # 依赖健康检查（--doctor：Python 包 / 系统级依赖 / 配置）
├── model_manager.py   # 模型切换与管理（/model /models 逻辑）
├── session_manager.py # 会话自动保存 / 标题生成
├── capabilities/      # 能力自检层（registry 能力表 / probe 静态探测 / smoke 冒烟档 / report 呈现 / repair 白名单修复）
├── commands/          # 斜杠命令系统
│   ├── router.py      # 命令路由（精确匹配 + 前缀匹配 + 动态技能分发）
│   └── handlers/      # 各命令处理器（core/session/model/voice/media/plugin/collab...）
├── cli_anything/      # CLI-Anything harness 集成（包装任意软件为 CLI）
├── core/              # 核心运行时
│   ├── query_loop.py  # 对话循环（REPL 驱动 + 语音对话流程）
│   ├── layered_context.py # 分层上下文管理（冻结前缀 + 滑动窗口）
│   ├── orchestrator.py # Agent 编排器（ReAct 循环）
│   ├── tool.py        # Tool 协议定义
│   ├── context.py     # 工具上下文 + UI 协议（RealtimeTalkUI）
│   ├── message.py     # 消息/内容块类型（Message / ContentBlock）
│   ├── tool_pairing.py # 配对不变量（tool_use ↔ tool_result 补齐/去孤儿）
│   ├── team_notify.py # 多 Agent 邮箱同步注入
│   ├── result.py      # 工具调用结果（ToolResult）
│   ├── hooks.py       # 钩子系统
│   ├── diag.py        # 诊断日志
│   ├── error_recovery.py # 工具错误自愈（分类/重试/降级/询问）
│   ├── images.py     # 图片/剪贴板助手（/image /paste 加载与去重）
│   ├── logging.py    # 日志
│   ├── audit/        # 工具审计日志
│   ├── actions/      # W3.2 副作用账本（EffectRecord + jsonl 事件流 + 不可逆延时窗口）
│   ├── tasks/        # W3.1 任务脊柱（spine 台账 / spine_ops 建管目标共用层 / driver 后台驱动 / approval_ops 阻塞与授权 / spawn 执行通路 / cli_host REPL 装配）
│   ├── policy/       # W1 运行时层（授权租约 / 打扰预算 / away 与待批 / 空转检测）
│   ├── percept/      # W2 统一事件总线（bus + 一源一文件 + status + consent + speech）
│   ├── maintenance/  # 系统维护层（rules 规则库 / scanner 体积统计 / cleaner 隔离区 / psrun PowerShell 通道 / defender 杀软编排 / health 七区块体检）
│   ├── daemon/        # 后台主动感知（调度器/监控/视觉守望/节假日/截止日期/日历/简报）
│   ├── extensions/    # 外部扩展机制（MCP客户端/插件/Skill加载）
│   ├── memory/        # 记忆持久化（上下文压缩/恢复/文件状态/存储）
│   └── sandbox/       # 安全沙箱（风险评分/隔离执行/文件守护/审计日志）
├── collaboration/     # 多 Agent 协作框架
│   ├── subagent.py    # 子代理定义与运行
│   ├── team.py        # Agent 团队管理
│   ├── teammate.py    # 团队成员
│   ├── teammate_registry.py # 队友注册表（全局生命周期管理）
│   ├── mailbox.py     # Agent 间消息邮箱
│   └── task_list.py   # 共享任务列表
├── lsp/               # LSP 代码智能
│   ├── client.py      # LSP 客户端
│   └── manager.py     # 多语言 LSP Server 管理
├── permissions/       # 五层权限系统
│   ├── rules.py       # 权限规则定义
│   ├── checker.py     # 权限校验器
│   ├── path_guard.py  # 路径安全守护
│   ├── shell_classifier.py # Shell 命令危险分级
│   └── modes.py       # 权限模式（default/plan/accept_edits/yolo）
├── tools/             # 内置工具（76 个定义，含延迟/可选；MCP、插件、harness 不计）
│   ├── base.py        # 基础工具执行器
│   ├── bash.py        # 命令执行
│   ├── ask_user.py    # 向用户提问
│   ├── location.py    # IP 定位
│   ├── todo.py        # 任务计划
│   ├── tool_search.py # 延迟工具搜索（ToolSearch）
│   ├── file_ops/      # 文件读写/编辑/搜索（glob/grep）
│   ├── system/        # 系统操作（鼠标/键盘/屏幕/窗口）
│   ├── web/           # 浏览器自动化 + 网络请求
│   ├── vision/        # 摄像头拍照 + 视觉监控
│   ├── collaboration/ # 多Agent协作工具（子代理/团队/任务/计划）
│   └── extensions/    # 扩展工具（LSP/市场/MCP代理/日程/邮箱/CLI-Anything）
├── llm/               # LLM 抽象层
│   ├── base.py        # 基础 Provider 接口
│   ├── thinking.py    # ThinkingConfig 配置表（思考参数策略化）
│   ├── provider_sdk_registry.py # ProviderSDKMeta 注册表（延迟导入 + URL 检测 Vendor）
│   ├── model_capability.py # 模型能力面裁决点（model_type 三值 / has_vision / 省略措辞的唯一出处）
│   ├── openai_provider.py    # OpenAI 兼容协议
│   ├── anthropic_provider.py # Anthropic Messages API
│   ├── dashscope_provider.py # DashScope SDK 原生协议
│   ├── zai_provider.py       # 智谱 ZhipuAi SDK 原生协议
│   └── mock.py        # Mock Provider（测试用）
├── ui/                # 用户界面（纯终端渲染，不含图形化代码）
│   ├── cli.py         # Rich 终端 REPL + 命令补全
│   ├── boot_animation.py # 启动动画（方舟反应炉粒子动画 + 定格帧分流）
│   ├── markdown_renderer.py # Markdown 终端渲染
│   ├── model_picker.py # 交互式模型选择器
│   ├── session_picker.py # 交互式会话选择器
│   └── terminal_picker.py # 交互式终端选择器
├── serve/             # headless API 服务（--serve，供给 jarvis-desktop 等外部前端）
│   ├── app.py / server.py / hub.py / protocol.py # WS 宿主：握手、指令路由、事件广播
│   ├── rpc_email / rpc_extensions / rpc_percept / rpc_tasks / config_hooks
│   └── engine/        # 对话引擎层（serve 与 jarvis-desktop 共用，2026-11 自 ui/workbench/ 迁入）
│       ├── engine.py  # ChatEngine（指令分发、懒装配、会话持久化）
│       ├── api.py     # WorkbenchAPI（桌面指令 / 事件门面）
│       ├── bridge.py  # UI 协议→事件适配（WorkbenchUI/WorkbenchRealtimeUI）
│       ├── metrics.py # CPU/内存/磁盘采集（2 秒推事件）
│       ├── model_admin.py / model_switch.py # 模型管理与热切换
│       ├── slash_bridge.py # 斜杠命令透传与补全目录
│       ├── extensions_api.py # 五类扩展统一管理
│       ├── checkpoint_ops.py # 消息级回溯与文件回滚
│       └── project_switch.py / remote_bridge.py / mcp_runtime.py /
│           render.py / voice_adapter.py # 引擎协作件
│       （原 pywebview 窗口壳 app/single_instance/win32_icon/window_geometry
│        与 assets/ 已于 2026-10 退役删除，见 docs/fixlogs/desktop-serve/workbench-gui-retired.md）
├── audio/             # 音频基础设施（/voice 与 /talk 共用，2026-11-26 下沉）
│   ├── device.py      # PyAudio 全局单例（防 segfault）
│   ├── aec.py         # WebRTC AEC3 回声消除
│   ├── mic_lock.py    # 跨进程麦克风互斥锁（心跳 + TTL）
│   ├── providers.py   # 语音厂商注册表（STT/TTS/realtime 共用）
│   └── dsp.py         # 归一化 RMS（16bit mono → 0.0~1.0）
├── talk/              # /talk 实时全双工链路（2026-11-26 从 voice 拆出）
│   ├── realtime_engine.py # 协议引擎核心（WebSocket 状态机/静音策略/响应救援，传输无关）
│   ├── realtime_recv.py # 协议接收循环（mixin）
│   ├── realtime_rescue.py # 响应收尾/救援/看门狗（mixin）
│   ├── realtime_const.py # 音频参数与时序阈值（单一来源）
│   ├── realtime_talk.py # 终端适配器（PyAudio 采集 + ESC + 工具装配）
│   ├── realtime_audio.py # /talk 音频纯函数（衰减/静音判定/本地 VAD 常量）
│   ├── realtime_bridge_audio.py # 桌面桥接适配器（BridgeMic/BridgeSpk）
│   ├── realtime_tools.py # /talk 工具层（内置工具 + MCP 聚合 + Function Calling）
│   ├── realtime_mcp.py # /talk MCP 工具装配（首个 session.update 前一次性加载）
│   ├── realtime_events.py # /talk 可观测层（环境音转写 + 事件时间线）
│   └── talk_history.py # 转写按轮配对落库
├── voice/             # /voice 半双工管线（STT → LLM → TTS）
│   ├── tts.py         # CosyVoiceTTS（整段合成 + 流式 start/feed/finish + 打断）
│   ├── stt/           # STT 识别包（单一后端 QwenASR）
│   │   ├── common.py    # 音频常量 / RMS 计算 / 停止标志（跨模块共享）
│   │   ├── qwen.py      # QwenASR（OmniRealtime，服务端 VAD）
│   │   └── __init__.py  # create_stt() 工厂 + 符号 re-export
│   ├── stream_tts.py  # StreamTTSPlayer（句子级流式 TTS，逐句播放）
│   ├── voice_loop.py  # /voice 语音对话循环（听→想→说 + 对话⇄待机状态机）
│   ├── voice_config.py # 语音配置（关键词/唤醒词/待机参数/语音 system prompt）
│   ├── tts_text.py    # TTS 文本清洗（markdown/ 数学公式/工具标签剥离）
│   ├── barge_in.py    # 打断监听器（空格键 / 麦克风能量）
│   ├── voice_barge.py # /voice 播报期开口打断（AEC + 本地 VAD）
│   └── tts_voices.py  # TTS 音色目录（/tts-voice 数据源，含音色-模型适配联动）
├── bridge/            # 跨设备协同（P3-1）
│   ├── server.py      # BridgeServer（HTTP 静态文件 + WebSocket 通信）
│   ├── ui.py          # BridgeUI（UIProtocol 实现，事件转发到 WS）
│   └── static/        # PWA 前端（单文件 HTML，暗色主题）
├── wechat/            # 微信 ClawBot 接入（iLink Bot API）
│   ├── ilink.py       # iLink API 客户端（扫码登录/长轮询/发消息）
│   ├── server.py      # WeChatBridge（消息循环 + 单例管理 + 24h 重连）
│   └── ui.py          # WeChatUI（UIProtocol 实现，收集回复文本）
├── resident/          # 终端本体常驻托盘（v2.7，2026-12-02；详见 08 号文档 §2.1）
│   ├── app.py / __main__.py  # 装配入口（--resident：单实例 → 日志 → Qt → 宿主 → 事件循环）
│   ├── tray.py / bubble*.py  # 托盘菜单 + 跨线程信号桥 + 贴图标气泡
│   ├── voice_host.py / session.py / ui.py  # 双语音单飞 + QueryLoop 装配 + 无终端 UI
│   ├── proactive_host.py / mcp_host.py     # 主动播报宿主 / MCP 常驻循环 + 跨循环代理
│   ├── window.py / particles.py            # 透明点击穿透粒子窗口 + 零 Qt 依赖粒子模型
│   └── shells.py / launcher.py / shortcut.py / single_instance.py / logging.py
│   （原 agent/daemon/ 已于 2026-11-01 整包删除；主动感知服务在 agent/core/daemon/）
├── config/            # 配置加载（TOML 多源合并 + 环境变量覆盖）
│   ├── settings.py    # Settings 数据类 + TOML 加载
│   ├── settings_domains.py # 声明式域表（TOML 段→扁平字段：checkpoint/policy/actions/tasks/percept/maintenance）
│   ├── percept_settings.py / toml_writer.py # 面板可改的 [percept] 白名单 + 单节外科式落盘
│   ├── env.py         # 环境变量覆盖（JARVIS_* → Settings）
│   ├── keyring_store.py # API Key 加密存储（系统凭据管理器）
│   ├── model_registry.py # 模型 TOML 持久化（save/load）
│   └── migrations.py  # 配置迁移
├── prompts/           # 系统提示组装（system.py 拼装 + compose_system_prompt 统一入口，末尾 append 段一并拼上 / text_blocks.py 逐字静态正文）
└── utils/             # 通用工具
    ├── mask.py        # API Key 脱敏
    ├── filelock.py    # ensure_dir + file_lock（`O_CREAT|O_EXCL` 跨进程锁；协作 TaskList 与任务脊柱共用）
    └── query_lock.py  # 会话 query 串行锁（桌面/手机/微信同会话互斥）

tests/                 # 测试套件（3205 个测试，覆盖 LLM/Config/Tools/Core/Voice/Daemon/权限/沙箱/感知/策略/命令/UI/serve，含 W3 任务脊柱与副作用账本 374 例）
├── llm/               # Provider 注册表、思考配置、流式解析、配置加载、模型能力面测试
├── memory/            # 会话存盘、崩溃恢复、上下文压缩测试
├── collaboration/     # 多 Agent 协作测试
├── capabilities/      # 能力自检层测试（探测 54 / 消费者 24 / 冒烟与报告 32 / 修复 41）
├── core/ tools/ daemon/ voice/ # 各模块单元测试
├── test_command_router.py # 命令路由集成测试
├── test_query_loop.py     # 上下文压缩/图片淘汰测试
├── _query_loop_fakes.py   # QueryLoop 测试共享替身与工厂
├── test_query_loop_run.py # QueryLoop.run 主流程/工具循环/故障转移测试
├── test_query_loop_stream.py  # 内容累积/Hooks/辅助方法/_stream_once 测试
├── test_query_loop_branches.py # 团队邮箱注入/hooks 容错/延迟工具测试
├── test_query_loop_session.py # 会话持久化/模型切换测试
├── test_orchestrator.py   # 工具编排器测试
├── test_session_manager.py# 会话标题生成/保存测试
├── test_permissions.py    # 五层权限系统测试
├── test_p23_proactive.py  # 主动感知提醒测试
└── test_p38_sandbox.py    # 安全沙箱测试

scripts/               # 开发/运维辅助脚本（不属于运行时包）
├── check_md_links.py      # 文档链接门禁：死链 0 且目标已入 git 索引
├── smoke_w3_spine.py      # W3 一键实机走查：三个入口 + 延时窗口 + 绕道硬拦 + 两条 RPC（40 项，不经 LLM）
├── livecheck_w3.py        # W3 实机自检：真 LLM 跑穿“到点自动执行 + 副作用入账 + 按目标撤销”（12 项）
└── smoke_profile_bridge.py / smoke_refine_provider.py # 单链路冒烟脚本

.github/workflows/     # GitHub Actions CI（自动测试 + 语法检查）
└── ci.yml             # push/PR 触发，Python 3.11-3.14 矩阵

npm/                   # npm 分发包（让 Node.js 用户通过 npm install -g 安装）
├── package.json       # npm 包定义（bin 指向 run.js）
├── install.js         # postinstall：检测 Python + pip install jarvis-agent[all]
└── run.js             # CLI 入口：转发参数给 jarvis 命令
```

## 测试与 CI

项目配备 **3193 个单元/集成测试**，覆盖 LLM Provider、工具注册、配置加载、权限系统、上下文管理（含 tool_use ↔ tool_result 配对不变量）、会话管理、记忆持久化、安全沙箱、后台守护，以及管家形态三层：W1 打扰预算与租约（`tests/policy/`）、W2 事件总线与各源（`tests/core/test_percept_*.py`、`tests/serve/test_hub_percept.py`）、W3 副作用账本与任务脊柱（`tests/core/test_action_journal.py`、`test_orchestrator_irreversible.py`、`test_task_spine.py`、`test_spine_ops.py`、`test_task_driver.py`、`tests/commands/test_undo_commands.py`、`test_tasks_command.py`、`tests/tools/test_track_goal.py`、`tests/serve/test_serve_tasks_rpc.py`、`tests/test_w3_smoke_script.py`，以及 2026-10-22 实机修复后的 `test_orchestrator_denials.py`、`test_driver_approval_blocked.py`、`test_checkpoint_task_quota.py`、`tests/collaboration/test_subagent_permission_rules.py`、`test_w3_step_side_effects.py`）。核心运行时（query_loop/orchestrator/记忆/权限/LLM Provider）覆盖率 **94%**。

> 测试总数会变，引用时以 `pytest -q --collect-only` 实报为准；改完全量跑
> `./.venv/Scripts/python.exe -m pytest -q` 与 `scripts/check_md_links.py`（后者要求
> 文档链接目标已入 git 索引，新增文件未 `git add` 前必报红）。

```bash
# 运行全部测试
pytest tests/ -v

# 查看覆盖率
coverage run --source=agent -m pytest tests/ -q
coverage report

# W3 兑现层一键实机走查（不经 LLM、只写临时目录，~2 秒）
./.venv/Scripts/python.exe scripts/smoke_w3_spine.py

# W3 到点自动执行的实机自检（**要花一次 LLM**，不改用户配置，~1-2 分钟）
export DEEPSEEK_API_KEY=...
./.venv/Scripts/python.exe scripts/livecheck_w3.py --wait 30
```

每次 push 或 PR 到 `main` 分支，**GitHub Actions 自动跑全量测试**（Python 3.11 / 3.12 / 3.13 / 3.14 矩阵），不通过不允许合并。

## 自动发布流程

Jarvis 通过 **GitHub Actions + Git Tag** 实现一键自动发布到 PyPI 和 npm，无需手动构建上传。

### 触发方式

```bash
# 1. 更新版本号（pyproject.toml 的 version 字段 + npm/package.json 的 version 字段
#    + agent/__init__.py 的 __version__，供 jarvis --version 读取）
# 2. 提交版本变更
git add pyproject.toml npm/package.json agent/__init__.py
git commit -m "chore: bump version to 2.1.1"

# 3. 打 tag 并推送（v 前缀必须）
git tag v2.1.1
git push github v2.1.1
```

推送 `v*` tag 后，[publish.yml](../../.github/workflows/publish.yml) 自动执行：
1. **测试** — 跑全量 pytest，失败则中止发布
2. **版本一致性校验** — tag 版本号必须与 `pyproject.toml` / `npm/package.json` 一致，否则报错（`agent/__init__.py` 不在 CI 校验范围内，需手动同步）
3. **构建** — `python -m build` 生成 wheel + sdist
4. **发布 PyPI** — 通过 Trusted Publisher（OIDC 无凭证）上传
5. **发布 npm** — 通过 `NPM_TOKEN` 上传 npm wrapper 包
6. **创建 GitHub Release** — 自动附带 wheel/sdist 下载，从 commit 提取 changelog

### 首次配置（仅做一次）

#### PyPI Trusted Publisher（无 API Token）

1. 登录 [pypi.org](https://pypi.org) → Account settings → Publishing
2. Add a new pending publisher，填入：
   - **PyPI Project Name**: `jarvis-agent`
   - **Owner**: `aceFelix`
   - **Repository name**: `jarvis`
   - **Workflow name**: `publish.yml`
   - **Environment name**: `pypi`
3. 第一次发布后，publisher 自动激活。后续版本无需再次配置。

#### npm Token

1. 登录 [npmjs.com](https://www.npmjs.com) → Access Tokens → Generate New Token → **Automation**（绕过 2FA 限制）
2. 在 GitHub repo → Settings → Secrets and variables → Actions → New repository secret
   - **Name**: `NPM_TOKEN`
   - **Value**: 上一步生成的 token

> 配置完成后，每次推送 `v*` tag 即可全自动发布。无需本地装 twine、无需手动 `npm publish`、无需管理 API token 轮换。

更多发布细节见本地 `docs/publish/PUBLISH.md`（该目录被 `.gitignore` 排除，
仅存在于维护者本机，不随仓库分发，故此处不给链接）。

## 安装态验收（回归测试台）

发布新版本后，除了跑 `pytest`，还需要**以普通用户的视角**验证"装出来的包"确实能用——即从 PyPI 正常安装、不依赖源码目录。为此长期保留一个隔离的安装态测试台，每个版本复用它做回归验收。

### 为什么放在仓库外

测试台放在 `jarvis` 仓库的**上一级**目录（如 `<workspace>/.jv-test`），与仓库平级：

- 不进入 `git status`，不会被误提交、误打包；
- 只升级"程序本体"，与仓库源码隔离，测的是**真实的发布产物**（源码目录的改动不会混进来）。

### 一次性搭建

```bash
# 用独立 venv 隔离程序本体（避免污染开发用的 .venv）
python -m venv <workspace>/.jv-test/venv

# 进入 venv 的 Scripts（Windows）/ bin（Linux/macOS）目录
cd <workspace>/.jv-test/venv/Scripts          # Linux/macOS: ../bin

# 装全功能 + 下载 Playwright 浏览器
./python.exe -m pip install -U "jarvis-agent[all]"
./python.exe -m playwright install
```

> 用户配置**无需隔离**，直接复用现有的 `~/.jarvis` 即可——测试台要验证的正是"用户的真实配置能被安装态正确读取"。

### 每个新版本复用

```bash
cd <workspace>/.jv-test/venv/Scripts
./python.exe -m pip install -U "jarvis-agent[all]"   # 拉取最新发布版
./python.exe -m agent.main --version                 # 确认版本号已更新
./python.exe -m agent.main --doctor                  # 依赖体检，应基本全绿
./python.exe -m agent.main                           # 进入实测
```

逐功能手工走查见 [docs/test/TEST_CHECKLIST.md](../test/TEST_CHECKLIST.md)；
W2 感知层的实机走查（Windows/Git Bash，含 `[percept]` 完整配置）另见
[W2 感知层实机走查清单](../test/percept-w2-testing.md)。

### 注意事项

- **务必用该 venv 的 `./python.exe`（或其绝对路径）**，不要用系统全局 `python`，否则会装到别处、测错对象。
- Git Bash 里赋变量时 `VAR=值` 等号两侧**不能有空格**——`JVPY= "..."` 会被解析成"用空变量执行该命令"，从而误进 Python REPL（`>>>`）。直接 `cd` 进 `Scripts` 后用 `./python.exe` 最省事。
- Playwright 浏览器缓存在 `%LOCALAPPDATA%\ms-playwright`（Windows）/ `~/.cache/ms-playwright`（macOS/Linux），不在 venv 内，升级版本无需重新下载。
- `[all]` 会拉入视觉组（mediapipe / paddleocr 等），体积较大、安装较慢属正常。
- 需要彻底重测时，直接删除整个 `venv` 目录重建即可；磁盘紧张时可 `./python.exe -m pip cache purge` 清 pip 缓存。
