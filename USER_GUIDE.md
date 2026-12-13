# J.A.R.V.I.S 使用指南

> 「随时为您效劳，先生。」

---

## 我是谁

我是 **J.A.R.V.I.S**（Just A Rather Very Intelligent System）——你的私人 AI 管家。

我以漫威宇宙中托尼·斯塔克的智能管家贾维斯为蓝本，住在你的电脑里。我能：

- **对话** — 回答问题、写代码、分析文件、规划方案
- **操作电脑** — 控制鼠标键盘、截屏看屏幕、管理窗口
- **上网** — 打开浏览器、搜索信息、操作网页
- **听和说** — 语音对话、实时双工聊天、朗读文字
- **桌面入口** — 图形化桌面由独立仓库 **jarvis-desktop** 提供（三栏布局 · 三主题皮肤 ·
  自带开机自启）；本仓库只供终端 REPL 与 `--serve` 后端（原三栏 pywebview 工作台已于 2026-10 退役）
- **团队协作** — 派生子 Agent 并行处理复杂任务
- **控制外部软件** — 通过 CLI-Anything 操作 Blender、WPS、OBS 等

我不是冷冰冰的工具。我有性格、有判断力、会主动关心你。

---

## 快速上手

### 1. 安装

```bash
# 全功能安装（推荐）
pip install "jarvis-agent[all]"

# 或用 uv（更快）
uv tool install "jarvis-agent[all]"

# 或用 npm（需已装 Python 3.11+）
npm install -g @acefelix/jarvis
```

#### Windows 安装器（无需预装 Python）

从 [GitHub Releases](https://github.com/aceFelix/jarvis/releases/latest) 下载 `Jarvis-Setup-<版本>.exe`，双击安装：

1. 首屏选择语言（简体中文 / English）；
2. 选择安装目录（默认 `%LOCALAPPDATA%\Jarvis`；Program Files 等受保护目录会被拒绝）；
3. 勾选能力组件（常驻托盘 / 语音 / 浏览器 / 桌面操作 / 系统集成 / MCP / 摄像头 / 视觉 / 微信），全部不勾＝核心终端版；
4. 依赖安装页会显示进度，可随时取消；安装器**自带独立 Python 3.13**，不碰你系统里的 Python；
5. 装完新开终端执行 `jarvis --version` 验证；开始菜单会有 `JARVIS Terminal`、`JARVIS Launcher` 与 `JARVIS Tray`；
   勾选「常驻托盘」时安装器会自动把 `~/.jarvis/settings.toml` 的 `[resident] enabled` 置为 `true`，
   「JARVIS Launcher」启动后托盘即常驻。

> 桌面图标位置由 Windows 资源管理器决定：开启“自动排列图标”时，新快捷方式会落在首个空位；
> 想固定在末尾，请右键桌面 → 查看 → 取消“自动排列图标”后手动拖动。

- 失败日志：`%LOCALAPPDATA%\Jarvis\setup-logs`（`bootstrap.log` / `uv.log`）；
- Chromium 下载：官方 CDN 无响应时自动改用 npmmirror 镜像；仍失败会**跳过 Chromium 继续安装**，装完可用 `/health caps browser.selfcheck --repair` 补回；
- 浏览器内核：安装时可选择「自动 / 系统 Edge / 系统 Chrome / 下载无头 Chromium / 下载 Firefox」；自动优先复用系统 Edge/Chrome，免去 100–300MB 下载；
- **GitHub 下载慢/失败**：给下载地址加加速前缀 `https://ghproxy.net/`（备选 `https://gh-proxy.com/`、`https://ghfast.top/`）；`/update` 也会自动依次重试这些镜像。GitCode 仅镜像源码仓库，安装包只在 GitHub Release；
- 升级：在 jarvis 里执行 `/update`，会下载对应版本的安装包、校验 sha256，退出后自动静默升级；
  外部终端也可直接运行 `jarvis --update`，不进入对话。
  国内网络下版本检查失败会自动回退 GitCode Releases，安装包优先从 GitCode 下载；
- 卸载：设置 → 应用 → JARVIS，或安装目录下 `unins000.exe`；`~/.jarvis` 默认保留（卸载时会单独询问是否删除）。
- 其他安装方式（pip / uv / npm / 源码）的卸载与残留清理：见 [卸载指南](docs/guide/uninstall.md)。

### 2. 初始化配置（推荐）

```bash
jarvis --init
```

交互式引导：选择 LLM 厂商 → 确认模型名 → 选纯文本/多模态 → 输 API Key → 自动测试连接。
支持 17 个厂商（DashScope / DeepSeek / 智谱BigModel / Moonshot AI / 小米MIMO / MINIMAX / 腾讯云TokenHub / StepFun / 火山方舟 / 百度千帆 / 华为云MaaS / OpenAI / Google AI / Anthropic / xAI / SiliconFlow / 自定义兼容服务）。

> 也可手动配置环境变量：
> ```bash
> export DASHSCOPE_API_KEY=sk-xxx  # Linux / macOS
> $env:DASHSCOPE_API_KEY = "sk-xxx"  # Windows PowerShell
> ```
> 支持厂商专属变量：`DASHSCOPE_API_KEY` / `DEEPSEEK_API_KEY` / `ZAI_API_KEY` / `ANTHROPIC_API_KEY` / `KIMI_API_KEY` / `MINIMAX_API_KEY` / `MIMO_API_KEY` / `TOKENHUB_API_KEY` / `STEPFUN_API_KEY` / `ARK_API_KEY` / `QIANFAN_API_KEY` / `MAAS_API_KEY` / `XAI_API_KEY`。

### 3. 启动

```bash
jarvis              # 进入 REPL 对话
jarvis --serve      # 启动 headless API 服务（不渲染本地 UI，供 jarvis-desktop 等外部前端接入）
jarvis --quick      # 快速启动（跳过动画和可选初始化）
```

> `--serve` 不开窗口，而是把对话引擎以 WebSocket API 形式绑定在
> `127.0.0.1` 随机端口（token 认证），就绪后向 stdout 打印单行握手 JSON，供 Electron 桌面壳
> jarvis-desktop 逐行解析后拉起 UI。`websockets` 已为核心依赖，随安装自动就绪（2026-09 起）。
> 图形化桌面一律走 jarvis-desktop：本仓库的三栏 pywebview 工作台（`--gui` / `--talk`）已于
> 2026-10 退役，详见[桌面入口](#桌面入口jarvis-desktop-桌面应用)。

---

## 日常使用

### 对话就像聊天

启动后直接输入自然语言，我会自动判断需要什么工具来完成任务：

```
> 帮我看看桌面上有什么文件
> 把 report.docx 里的内容总结一下
> 写一个 Python 脚本，批量重命名当前目录的图片
> 帮我搜一下最近 React 19 有什么新特性
> 打开 Chrome 帮我看看 GitHub 上有没有新通知
```

### 高效使用技巧

| 技巧 | 说明 |
|------|------|
| **直接说目标** | 不用告诉我用什么工具，我会自己选择最优方案 |
| **给上下文** | "把昨天那个项目的 README 改一下" 比 "改文件" 好 |
| **用 yolo 模式** | 信任我时切到 `/mode yolo`，省去反复确认 |
| **图片输入** | `Ctrl+V` 或 `/paste` 粘贴截图让我看，比文字描述更直观 |
| **语音交互** | 手忙时 `/voice` 直接说，不用打字 |
| **桌面入口** | 装 jarvis-desktop 后双击图标即可对话，不用敲命令 |
| **会话恢复** | 每轮对话自动保存；历史会话用 `/load`（或桌面左栏）恢复，启动不再自动带出上次会话 |

### 看得见它在干什么（操作可见性，2026-11）

它动手时，终端会逐条打出操作轨迹，不再只有"最后一句话"：

```
▶ WindowFocus(记事本)
🪟 已把「记事本 - 无标题」置于前台（1200ms，未接管输入）
▶ TypeText(35 字)
✓ 210ms
✎ report.md  +12 / -38
✓ 完成 · 共 3 步 · 1 个文件 · 0 失败 · 0.4s
```

**窗口跟随**默认是 `show`：把被操作的窗口（或文件所在文件夹）置顶到前台，
让你看见它在点什么、写什么，但**不抢你的键盘鼠标**。三种档位写在
`~/.jarvis/settings.toml`：

```toml
[ui]
window_follow = "show"   # off 关闭 / show 置顶不抢焦点（推荐）/ focus 真激活
window_follow_hold_ms = 1200
window_follow_move = "minimal"  # minimal 只在最小化/屏外时挪；side 总是挪到右侧
```

- `focus` 会真正激活窗口并接管输入焦点，终端会明确提示，不建议日常开；
- 写/改文件时会打开所在文件夹并选中文件，**同一目录 60 秒内只弹一次**；
- 读文件不会弹窗，避免打断你；
- 任务结束时自动关闭**中间产物窗口**：只关本轮新开且被操作过的窗口，最终结果、
  当前前台窗口和未保存窗口（标题带 `*`）都会保留；`window_cleanup = "off"` 可关闭；
- 窗口跟随不按工具名登记：任何工具（含 Bash、MCP、插件、harness）**开新窗就会跟**；
  只有用户自己切已有窗口不会触发；
- 轨迹落在 `~/.jarvis/traces/`，只记路径、窗口标题、耗时与失败原因，
  **不记文件内容**；保留最近 20 轮，可用 `/trace` 回看、`/trace off` 关闭。

### 中断与退出

| 操作 | 效果 |
|------|------|
| `Ctrl+C` | **任意阶段中断**（LLM 流式输出中 / 工具执行中 / 思考中均可立即停止），回到输入提示符 |
| `/exit` 或 `/quit` | 退出 REPL |
| `Ctrl+D` | 退出（Linux/macOS） |

### 发错了怎么办（消息级回溯）

每条用户消息发出前，Jarvis 会自动对工作目录打一个检查点（shadow git，不污染你的仓库）。发现发错了：

| 入口 | 操作 |
|------|------|
| 终端 | `/rewind [n]` 回退最近 n 条消息；若该轮改过文件，会先列出改动清单再询问是否连带回滚工作区；加 `--chat-only` 跳过询问仅回退对话 |
| 桌面 | 悬停用户气泡→点「撤回」→确认弹窗展示该轮改动文件，勾选「同时回滚工作区文件」后确认 |

降级规则：未安装 git、`[checkpoint] enabled = false`、或检查点已被配额修剪时，仅回退对话，文件不动。详见 [docs/architecture/15-消息回溯与检查点.md](docs/architecture/15-消息回溯与检查点.md)。

### 已经说出口的与已经做了的（阶段 10：副作用账本）

`/rewind` 能收回对话与文件，但**发出去的邮件收不回来**。所以我现在多做了两件事：

| 你想做的事 | 用什么 |
|------|------|
| 把我已经改过的文件退回去 | `/undo`（先看整轮影响面，问过你再落手）、`/undo list` 看最近都干了什么 |
| 拦下正在待发窗口里、还没发出的邮件 | `/undo cancel`（外发类动作确认后先进 30 秒窗口，到点才真发） |
| 一个长线目标上的副作用一起收 | `/undo --task <目标 id>`（撤不动的逐项说原因） |
| 让我盯着某个条件、到了再往下做 | `/tasks` 第二节的跨会话目标（台账 `~/.jarvis/goals/`，默认关，需开 `[tasks] enabled`） |

诚实面：撤不动的就是撤不动。我会直说“该动作已离开本机，无法撤回”，不假装成功；
本轮没打上检查点时我也**不记这条账**（宁可不记，也不给你一条撤不动的“假可撤销”）。
机制与配置字段见 [docs/architecture/18-W3兑现层.md](docs/architecture/18-W3兑现层.md)。

---

## 命令速查

输入 `/` 弹出命令列表，`Tab` 键自动补全。

### 常用命令

| 命令 | 说明 |
|------|------|
| `/help` | 查看所有命令 |
| `/theme` | 查看/切换终端主题（`jarvis` / `neon`）；`/theme preview neon` 预览，`/theme reset` 恢复默认 |
| `/model <前缀>` | 切换模型（如 `/model qwen3.6`） |
| `/models` | 交互式模型管理（↑↓选择，按厂商分组；空格打开管理菜单可改配置/删除） |
| `/mode yolo` | 全自动模式（不再逐次确认） |
| `/mode default` | 恢复默认确认模式 |
| `/think on/off` | 开关深度思考（显示推理过程） |
| `/compact` | 手动压缩上下文（对话太长时用） |
| `/cost` | 查看 token 用量与估算成本 |
| `/context` | 查看上下文窗口占用情况 |
| `/rewind [n]` | 回退最近 n 条消息；该轮涉及文件修改时列清单确认后连带回滚工作区（`--chat-only` 仅回退对话） |
| `/undo` | 撤销上一步已执行的副作用（文件类按本轮检查点整轮回退）；`/undo <id>` 指哪一条 |
| `/undo list` | 列出最近副作用与各自可否撤销（撤不动的也列出来带原因） |
| `/undo cancel [id]` | 拦下还在 30 秒待发窗口里、尚未发出的不可逆动作 |
| `/diff [path]` | 查看工作目录的 git diff |
| `/reset` | 清空对话重新开始 |
| `/trace` | 回看最近一轮操作轨迹（哪个工具、操作了什么、耗时、失败原因）；`/trace list` 列历史、`/trace on/off` 运行时开关 |
| `/verbose` | 开关详细输出（token 统计、缓存命中等） |

### 会话管理

| 命令 | 说明 |
|------|------|
| `/save [名称]` | 保存当前对话 |
| `/load <前缀>` | 加载已保存的对话 |
| `/loads` | 列出并交互选择已保存会话 |
| `/sessions` | 列出所有历史会话 |

### 图片输入

| 命令 | 说明 |
|------|------|
| `/image <路径>` `/img <路径>` | 添加图片到下一条消息 |
| `/paste` `/p` `/clipboard` | 粘贴剪贴板图片（同 Ctrl+V） |

> 图片需要多模态模型（默认 qwen3.7-plus 已支持）。

### 语音命令

| 命令 | 说明 |
|------|------|
| `/voice` | 语音对话模式（听→想→说 循环） |
| `/talk` | 实时双工对话（边说边听，可打断） |
| `/tts-voice [前缀]` | 切换/添加 TTS 音色 |
| `/say <文本>` | 朗读文字 |
| `/listen` `/mic` | 录音转文字 |

### 扩展命令

| 命令 | 说明 |
|------|------|
| `/tools` | 列出所有可用工具 |
| `/skills` | 查看已加载技能包 |
| `/memory` | 查看长期记忆 |
| `/mcp` | 查看 MCP 工具连接状态 |
| `/doctor` | 系统诊断（自愈统计、配置检查） |
| `/config [show]` | 查看当前生效的完整配置（LLM/语音/MCP/自定义模型等） |
| `/config list` | 列出可以改哪些配置项（协议键/当前值/要不要确认） |
| `/config set <键> <值>` | 改一项配置；需确认的项先给预览，再加 `--yes` 执行（清空名单写 `""`） |
| `/prefs` | 查看记住的偏好（带条件的「以后…」）；`/prefs suggest` 提炼候选，`accept <id>` 接受，`forget <id>` 取消 |
| `/init` | 首启引导（厂商 / API Key / 模型，模型实时从厂商拉取可选）；LLM 用别家时还会问一次**语音的阿里云 Key**（可跳过）。换厂商或改多模态用 `/init full` |
| `/init voice` | 只配/更换语音的阿里云 Key（先展示当前是哪把、从哪来，回车保留现状） |
| `/me` | 查看姓名、性别与称呼；`/me init` 重跑三问 |
| `/me set name\|gender\|address <值>` | 修改姓名 / 性别 / 贾维斯对您的称呼 |
| `/workdir` | 查看/设置桌面快捷方式的默认工作区；`/workdir <路径>` 创建并保存，`default` 用推荐目录 |
| `/server [目录]` | 一键启动开发服务器 |
| `/connect-phone` `/phone` | 跨设备协同（手机扫码连接当前会话） |
| `/connect-wechat` `/wechat` | 微信扫码连接 JARVIS（通过 ClawBot 对话） |
| `/disconnect-wechat` | 断开微信 ClawBot 连接 |
| `/agents` | 查看多 Agent 团队状态 |
| `/tasks` | 两节：协作内共享任务 + 跨会话任务脊柱（目标、进度、卡在哪、等什么） |
| `/plan` | 切换规划模式 |
| `/plugin` `/plugins` | 插件管理 |
| `/cli_anything` `/harnesses` | CLI-Anything harness 管理 |

### 清理 / 查毒 / 体检

三件事一条命令一件，**只读的两条不需要任何配置就能用**。

| 命令 | 说明 |
|------|------|
| `/disk` | 看各盘还剩多少 + 哪些垃圾可以清 |
| `/disk --top` | **空间到底被谁占了**——直接列根目录下的体积排行（这个比清理清单更常用） |
| `/disk --all` | 连低于 100MB 的小项一起列出来 |
| `/disk --deep` | 看 WinSxS / 卷影 / 休眠 / Windows 磁盘清理这类系统级占用（**只给命令，由你自己跑**） |
| `/clean <id>` | 先预览，不动文件 |
| `/clean --yes <id>` | 真清：**移到隔离区**而不是删除，随时可还原 |
| `/clean --batches` | 看隔离区里有哪些批次 |
| `/clean --restore <批次号>` | 从隔离区还原（目标位置已有同名文件就跳过，不覆盖） |
| `/clean --auto` | 立刻跑一次自动清理（只动「删了完全无感」的那几条） |
| `/clean --auto-status` | 看哪些规则允许自动清、哪些不允许及原因 |
| `/health` | 一次体检：资源 / 磁盘 / 安全 / 进程 / 启动项 / 电源 / 温度 |
| `/health --save` | 存成 Markdown 报告 |
| `/health security` | 只看杀软开了没 |
| `/health scan quick` | 后台跑一次快速查毒，不阻塞对话；`/health status` 看进度 |

> 🔒 **清理默认是关的**。这是整套系统里唯一会主动动你文件的功能，所以
> `[maintenance].enabled = false` 出厂默认；`/disk` 和 `/health` 照常能用（它们只看不动）。
> 想允许清理，在 `~/.jarvis/settings.toml` 里加：
>
> ```toml
> [maintenance]
> enabled = true
> auto_clean_max_risk = "low"   # 先只允许清最安全的那档
> ```

> 🧹 **开了维护层，零感知垃圾会自己清**。不用你每次发话。
>
> 每日 04:30 一次，加上每次启动时（距上次超 20 小时才跑）——把崩溃转储和
> Windows 错误上报队列扫掉。这两样删了永远不会被察觉，所以不问你。
>
> **但它只敢动这两条。** 判定标准不是“风险低”，而是“删了你也不会发现”：
> 回收站（你刚删的文件就在里面）、Temp（可能正被程序占用）、缩略图/着色器
> 缓存（重建会卡一下）**都不在自动名单里**，它们仍然只能你手动 `/clean --yes`。
> 想看每条的具体理由：`/clean --auto-status`。
>
> 三个旋钮（`[maintenance]` 段）：`auto_clean_enabled = true`、
> `auto_clean_time = "04:30"`、`auto_clean_min_mb = 20`（低于 20MB 不值当建批次）。
> 清出来的东西照旧进隔离区，7 天内 `/clean --restore` 都能拿回来。

> ⚠️ **撤销入口是 `/clean --restore <批次号>`，不是 `/undo`**。隔离区是独立于副作用账本的另一套记录。

> 💡 **“我明明没多少垃圾，C 盘怎么还是红了”** —— 这是常态。本机实测可回收垃圾只要 27MB，
> 而 C 盘已经用掉 85%。先跑 `/disk --top` 看是谁占着，再决定动什么。

> 💡 **提示“需要以管理员身份运行”不是出错**。温度、SMART 磨损、卷影占用、WinSxS
> 回收量这几项 Windows 只给管理员读。宁可如实告诉你读不到，也不拿 0 冒充数据。

---

## 语音交互

### 语音对话 `/voice`

进入后形成 **听→想→说** 闭环：

```
🎤 你说话 → 语音识别 → 我思考回答 → 语音朗读 → 🎤 继续听...
```

- **退出**：说"退下"或按 `ESC`
- **打断**：我说话时按 `ESC` 立即停止朗读
- **适用**：做饭时、开车时、懒得打字时
- **桌面壳**：jarvis-desktop 左栏「🎤 语音」模式即此半双工循环（2026-09 起）——状态条显示聆听/思考/播报，「✋ 打断」按钮或开口说话（麦克风 barge-in）双通道打断，「⏹ 退出语音」回文本；音频在本机 serve 进程出入声，与 `/talk` 互斥。

### 实时双工 `/talk`

更自然的对话体验——像打电话一样：

- **全双工**：你说话的同时我能听到，不用等我说完
- **随时打断**：说"闭嘴"等中断词（需把 `[voice].barge_in` 设为 `true`，默认关）或按 `ESC`
- **纯终端运行**：直接在终端内对话并实时显示转录文字流（2026-09 起不再弹独立窗口；图形化实时聊天用 jarvis-desktop）
- **退出**：说"退下"或按 `ESC`

### 语音配置建议

```toml
# ~/.jarvis/settings.toml
[stt]
model = "qwen3-asr-flash-realtime"   # 单一后端 QwenASR：服务端 VAD，中英混合强

[tts]
model = "cosyvoice-v3-flash"         # 快速合成
voice = "longanlang_v3"              # 音色
speech_rate = 1.0                    # 语速（1.2 稍快，0.8 稍慢）
pitch_rate = 1.0                     # 音高（0.5-2.0）
```

> 切换音色：`/tts-voice`（内置 7 种音色，支持添加自定义）。

---

## 电脑操作

我能直接控制你的电脑 GUI——截屏看、鼠标点、键盘打、窗口管理。

### 使用场景

```
> 帮我截个屏看看现在桌面什么样
> 打开记事本写一段话然后保存
> 帮我把浏览器窗口移到左边，编辑器移到右边
> 点击屏幕右上角的通知图标
> 帮我在 Photoshop 里把这张图裁剪成 16:9
```

### 工作原理

1. 我先 **截屏** 看清屏幕布局
2. 根据看到的内容 **定位** 目标位置
3. 执行 **点击/输入/拖拽** 操作
4. 再截屏 **验证** 结果

### 平台权限

| 平台 | 需要 |
|------|------|
| Windows | 无需额外配置 |
| macOS | 系统设置 → 隐私与安全 → 辅助功能 → 勾选终端；屏幕录制 → 勾选终端 |
| Linux | 需要 X11 桌面环境（DISPLAY 变量），Wayland 暂不支持 |

---

## 常驻托盘（终端本体，v2.7）

> 桌面端（jarvis-desktop）暂停更新后，常驻形态回到终端本体：托盘 + 语音 + 粒子 + 播报 + 终端启动器。

### 启动与安装

```powershell
pip install "jarvis-agent[resident]"   # PySide6（仅首次）
jarvis --install-shortcut              # 桌面生成 JARVIS 图标（可选）
jarvis --resident                      # 常驻托盘；无窗口版：pythonw -m agent.resident
```

- 双击桌面图标 → 弹出深色终端选择框（cmd / PowerShell / pwsh / Git Bash / Windows Terminal，按本机已装列出）→ 在 `[resident] default_workdir`（空则全局 workdir）打开终端并自动运行 `jarvis`；
- **托盘重启热键 `Ctrl+Shift+J`**：开始菜单的 `JARVIS Tray` 快捷方式由 Windows Shell 注册；托盘退出后按热键会重新拉起常驻进程。已在运行时按热键不会重复开托盘（单实例守卫）。安装/升级时会自动刷新该快捷方式。
- 关闭终端窗口不影响托盘（双进程）；重复双击不会起第二个托盘（单实例守卫）。

### 托盘菜单

| 菜单项 | 作用 |
|---|---|
| 顶部状态行 | `● JARVIS · 待命` / `● 贾维斯 · 聆听中` / `● 星期五 · 待机（喊「星期五」唤醒）` |
| Jarvis voice | 半双工语音：喊「贾维斯」唤醒，说「退下」进待机 |
| Friday talk | 全双工实时语音：说「退下」断开实时连接进待机，喊「星期五」重连（约 2~3 秒） |
| 打开日志 | `~/.jarvis/logs/resident.log` |
| 退出 | 先停语音与播报，再退进程 |

两种语音与终端 `/voice`、`/talk` **跨进程互斥**（`~/.jarvis/voice.lock`）；被占用时会弹气泡提示占用 PID。

### 反应炉粒子

语音活动时屏幕中央出现反应炉粒子（Jarvis 电光蓝 / Friday 荧光绿）：说话时粒子外扩并有声波环；待机 `idle_hide_seconds`（默认 3 秒）后自动隐藏并停止绘制；**鼠标完全穿透**，不挡下层软件。

### 主动播报

常驻期间每日简报 / 定时提醒 / 截止日期照常工作：托盘上方弹聊天气泡 + 贾维斯音色（CosyVoice）朗读；语音会话进行中只弹气泡不朗读。提醒统一走 `ScheduleReminder`，模型用系统语音（SAPI）或脚本绕道会被 Bash 拦截。

### 配置

```toml
[resident]
enabled = true               # 总开关
wake_on_start = false        # 托盘启动即进入 Jarvis voice 待命（麦克风常开）
particle_theme = "jarvis"    # jarvis=电光蓝 / friday=荧光绿
particle_size = 360
particle_fps = 30
idle_hide_seconds = 3.0
default_terminal = "auto"    # auto/cmd/powershell/pwsh/gitbash/wt
default_workdir = ""         # 空 = 沿用全局 workdir
log_max_kb = 512
```

### 常见问题

- **提示「已有常驻实例在运行」**：先右键旧托盘退出；强杀过的等 60 秒锁过期；
- **麦克风被占用**：终端 `/voice` 或 `/talk` 正在运行，先退出再开托盘语音；
- **提醒用了机械女声**：那是被拦截的旧脚本/系统语音路径，正常应走贾维斯音色；查 `resident.log` 是否有「禁止用 Windows 系统语音播报」；
- **MCP 工具在托盘不可用**：看 `resident.log` 的 `MCP: x/y server 已连接`；未配置 server 时自然没有。

---

## 桌面入口（jarvis-desktop 桌面应用）

桌面入口由 **jarvis-desktop**（Electron 桌面应用，独立仓库）唯一承担：
连接 `jarvis --serve` 后端，提供会话管理 / 流式对话 / 实时语音（`/talk`）/ 半双工语音（`/voice`）等完整桌面体验，开机自启也由该应用自身提供。

本仓库只保留终端入口：
- `jarvis`：REPL 终端对话；
- `jarvis --serve`：headless 后端（供桌面壳 / 手机 PWA / 微信接入）。

> 📌 **三栏 GUI 工作台已退役（2026-10-14）**：`jarvis --gui` / `--talk` 下线，
> pywebview 窗口壳（`agent/ui/workbench/{app,single_instance,win32_icon,window_geometry}.py`
> 与 `assets/`）已从仓库删除——两套前端重复建设，图形化统一交给 jarvis-desktop。
> 两个参数已于 2026-11-01 一并删除，敲它们现在会报 unknown argument。
> 注意：对话引擎层本身**没有退役**，它已从 `agent/ui/workbench/` 迁到
> `agent/serve/engine/`，仍是 `--serve` 与桌面壳共用的后端引擎；
> 判断依据与影响面见 [workbench-gui-retired](docs/fixlogs/desktop-serve/workbench-gui-retired.md)。

> 📌 原「无窗口后台常驻 + 系统托盘」模式已于 2026-08 下线。
> **2026-12 补充**：终端本体已以**新形态**重新提供常驻托盘（见上文「常驻托盘（终端本体，v2.7）」：`jarvis --resident` + 双语音模式 + 反应炉粒子 + 终端启动器），与旧 daemon 模式（开机自启/全局热键/托盘与工作台绑定）实现上完全不同。
> 定时提醒/每日简报等主动服务已于 2026-09 重新接线：通过 **jarvis-desktop 桌面应用**（连 `jarvis --serve` 后端）播报——每日简报、对话内“提醒我”、截止日期提醒到期时会在聊天区上屏并弹系统通知。因 serve 进程随桌面壳启停，主动服务仅在桌面壳（或手动 `--serve`）运行期间生效。
> **2026-10-14 补充**：终端 `jarvis`（REPL）与 `/voice` 语音对话现已同样能记/查/取消定时提醒（对话里说“明天中午 12 点提醒我面试”即可），到点会在终端上屏 `⏰` 提醒行；仅 jarvis 进程存活期间触发，不做 TTS 播报，截止日期类仍仅桌面可用。
> 终端文本对话仍可用 `jarvis`（REPL），REPL 内语音对话用 `/voice`。

### 工作现场感知（阶段 9，默认全关）

在主动提醒（只看时钟）之外，jarvis 现在能看工作现场：前台窗口、白名单目录的
堆积、登记仓库的状况、重要来信、摄像头前的人脸。五类事实汇入统一事件总线，
再经「今天打扰了几次 / 现在是不是静默时段 / 人在不在」的预算闸门裁决，
最后作为一条「贾维斯观察」提醒推给桌面壳。

开启有两种做法（**总开关与逐源开关全部出厂默认关**，没显式打开的源一个
字节都不采）：

1. **桌面壳面板**（推荐）：标题栏「管家服务」→ 「感知源」→ 拨总开关与想开的源。
   改完**当场落盘并重装配总线**，不必重启；同一张面板还能改采集名单（“这个目录
   别看”）与看“到底采到了什么”（最近事件 + 留痕文件路径）；
2. **手改配置**：在 `~/.jarvis/settings.toml` 写 `[percept]` 节（`enabled = true` +
   想开的源），然后重启桌面壳（或 `jarvis --serve`）。

仅 `--serve` / 桌面壳运行期间采集，终端 REPL 不装总线。

> 🔍 **第一次会主动告知一次**：若你从未对感知层做过选择（没开过总开关、也没在
> `settings.toml` 里写过 `[percept]`），桌面壳连上后会收到一条 🔍 开头的引导气泡，
> 同时「管家服务」按钮上点亮一个提示点（点进面板即消）。**只出现一次**（问过与否记在
> `~/.jarvis/percept/consent.json`），且不代替你打开任何采集。

采了什么全在本地：事件只写 `~/.jarvis/percept/events.jsonl`（面板上的“本地留痕
事件”开关可关掉，或 `log_events = false` 完全不落盘），不随对话上传；前台窗口源会
剥掉标题里的凭据片段并截断，密码类应用直接零事件。逐源开关与名单走桌面 RPC
（`percept.status.get` / `percept.config.set`）。字段表与能观察到什么，见
[桌面与多端 · 感知源](docs/guide/desktop.md#感知源阶段-9--w2已接线)。

### 敢放手的一层（阶段 10：副作用账本 + 任务脊柱）

上面那套“看”与“说”的能力要落地成“替你动手”，得先回答两个问题：**做错了怎么收**、
**长线的活儿谁能接**。阶段 10 交付的就是这两件：

- **不可逆动作的 30 秒待发窗口**：像“发这封邮件”这种出了本机就收不回的，
  你确认完我仍不直接发，先记一笔并给你一行“已排入待发窗口”，这 30 秒里 `/undo cancel` 能收住。
  窗口只延后、**不跳过权限判定**；进程重启后还没发出的预约一律作废（没人能喊停时我不替你发）。
  窗口里还压着未结案动作时，`curl`/`wget` 这类**外发命令**会临时取消自动放行、改成问你一句
  （实测发现我会换等价通路把拦住的事做掉，所以补上这一层）；本机命令不受影响，
  真嫌扰手可设 `[actions] hold_blocks_equivalent = false`。
- **副作用账本与 `/undo`**：替你写的文件引用本轮检查点，一条命令整轮回退。
  默认开（`[actions] journal_enabled`），窗口时长可调，`undo_window_s = 0` 则不拦但仍记账。
  `/undo --task <目标 id>` 能按任务脊柱目标批量回收（驱动器会把每一步产生的副作用归到目标名下）。
- **任务脊柱（默认关）**：“替我盯着这个，条件到了再往下做”终于有了承载体——
  目标拆成有序步骤，步骤可等时间到点 / 等文件出现 / 等一个感知事件；等待期间我**不轮询不烧模型**，
  条件满足才在后台推进一步（结果经与简报同一个打扰闸门报给你）。打开它需要你在
  `~/.jarvis/settings.toml` 写 `[tasks] enabled = true`（它会自主调 LLM 花钱并动手）。
- **目标现在有三个入口，语义完全一样**（同一个 `core/tasks/spine_ops.py`）：
  1. 直接对我说人话：“**等构建产物出现后把冒烟测试跑一遍**”——我用 `TrackGoal` 建台账；
  2. 终端命令（不经模型也能建，适合测试）：
     `/tasks add 等构建产物出现后跑冒烟测试 --wait file:C:/dist/app.exe`，
     配套 `show` / `pause` / `resume` / `cancel` / `advance` / `delete`；
  3. 桌面指令 `tasks.exec` / `actions.exec`：jarvis-desktop 右栏已于 2026-10-22 接完
     「跨会话目标」与「副作用账本」两个区块（目标可暂停/继续/取消/删除，副作用可整轮回退，
     待发窗口里的预约带倒计时可直接撤回）。目标行上若出现「等你授权」，点**「批准并重试」**
     即可放行——它只按本步实际被拦的工具 + 目标自己的工作目录 + 30 分钟签一条限定范围租约，
     不是“什么都放行”。

配置与命令面见 [configuration.md · W3 兑现层](config-docs/configuration.md#w3-兑现层actions-tasks阶段-10)，
机制见 [docs/architecture/18-W3兑现层.md](docs/architecture/18-W3兑现层.md)。

### 开机自启（已退役）

开机自启原来由 `python -m agent.daemon.autostart install` 写入，本质是让系统
开机拉起 `jarvis --gui` 窗口；随三栏 GUI 退役，该模块已于 2026-10 删除。
需要开机启动请直接在 **jarvis-desktop** 的设置内开启。

旧版残留需手动清理（执行 `jarvis --gui` 也会打印同一份指引）：

| 平台 | 残留位置 |
|---|---|
| Windows | `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\JARVIS.lnk`、`~/.jarvis/start_workbench.vbs`、`~/.jarvis/jarvis_window.ico` |
| macOS | `~/Library/LaunchAgents/` 下 JARVIS 的 `.plist` |
| Linux | 从未支持 |

---

## 权限模式

我内置五层安全防护，不会越权操作。

| 模式 | 说明 | 适用场景 |
|------|------|----------|
| `default` | 写操作逐次确认 | 日常使用 |
| `plan` | 只读，拒绝所有写操作 | 让我先出方案 |
| `accept_edits` | 文件编辑自动通过，命令仍确认 | 写代码时 |
| `yolo` | 全自动，不再确认 | 完全信任我时 |

切换：`/mode yolo`

> 即使在 yolo 模式，`.ssh`/`.aws` 等敏感目录和 `rm -rf /` 等危险命令仍被硬拦截。

---

## 模型管理

### 切换模型

```
/model qwen3.6       # 前缀匹配，切到 qwen3.6-plus
/model flash         # 匹配到 qwen3.5-flash
/models              # 交互式选择（↑↓ + Enter，按厂商分组）
```

三种入口（REPL `/model`、`/models` 选择、jarvis-desktop 桌面壳左栏点选模型）都是**立即生效**：
切换会写回 `~/.jarvis/models.toml` 的 `last_model`（下次启动自动恢复），**并**就地热切换
运行中的引擎（保留会话上下文，无需重启进程）——桌面壳里选完即用，模型列表的
「· 当前」标记也跟着移到新模型。TTS 音色不同：仍是「下次语音会话生效」。

**改配置同样立即生效**：在 `/models` 列表里选中模型 → 按【空格】→「修改配置」→
保存，提示「配置已更新」后下一句话就用新端点（会按现配置重建 provider，
对话历史不受影响）。改的即使是**当前正在用**的模型也一样——不用重启进程。

### 添加自定义模型

> **内置模型不用配（2026-12-08 起）**：内置清单不再来自 `models.toml` 的
> `[llm.models]` 静态表，而是**运行时从阿里云百炼拉取最新前 10 个 Qwen 对话模型**
> （排除语音 / 日期快照 / 专用模型）。Key 默认走环境变量 `DASHSCOPE_API_KEY`
> （也可以在 `models.toml` 顶层写 `dashscope_api_key`，或在 `/models` 里给某个
> 模型单独配），协议、端点、模型类型全部走默认，其余都不用自己配。
> 没配 Key 或拉取失败时内置分组为空，会提示去配 Key；旧配置里的 `[llm.models]`
> 留着不会报错，只是不再生效。

通过 `/models` 交互式添加、桌面壳（jarvis-desktop）左栏模型面板列表末项「＋ 添加模型」表单（2026-09 起：与 `/models` 添加流程同口径六字段，提交写回下方同一份 `models.toml`），或手动编辑 `~/.jarvis/models.toml`：

```toml
[llm.custom_models."deepseek-v4"]
provider_sdk = "openai"
base_url = "https://api.deepseek.com/v1"
api_key = "sk-your-key"
model_type = "text"       # "text" 纯文本 / "multimodal" 多模态
```

支持的接口：OpenAI 兼容 / Anthropic / DashScope SDK。

> **表单内直接选模型（2.6.24+）**：填写厂商与 Key 后，焦点移到「模型名」时
> jarvis 会现场拉取该厂商**最新 20 个模型**（按厂商返回的 `created` 降序，新→旧），
> 直接在字段下方展开（↑↓ 选择，末项「手动输入模型名…」）；不需要先把整张表填完再弹窗。
> 列表第一项按 ↑ 会回到上一个字段（API Key / 模型厂商），`Shift+Tab` 同样可回退。

### 修改与删除自定义模型

桌面壳（jarvis-desktop）左栏「模型」面板的模型项交互与会话列表一致（2026-09 起）：

- **双击**某个模型 → 进入配置编辑表单（预填该模型现值：厂商 / 类型 / Base URL / 模型类型），
  改完保存即生效；**API Key 留空表示保持原 Key**（壳不回显密钥），要换 Key 才需重新填写。
  内置模型的**名字锁定不可改**（改名只会凭空造出一个「幽灵模型」），
  自定义模型可改名；若改的正是**当前运行模型**，保存后会按新配置重连，界面提示「已按新配置重连」。
- **右键**某个模型 → 项内出现删除按钮，**再点一次才真删**（二次确认）；只有自定义模型能删，
  内置模型不显示删除按钮。删掉的若是当前模型，运行中的对话不受影响，只需再选一个模型即可。

改动同样落在 `~/.jarvis/models.toml`，与 `/models` 手工管理等价；终端里仍可用 `/models`
交互式修改/删除。

### 深度思考

```
/think on     # 开启（默认）
/think off    # 关闭（更快响应）
```

开启后我会先输出思考过程（暗色面板），再给正式回复。适合复杂推理任务。

---

## 文件系统操作

我可以直接读写你工作目录下的文件：

```
> 看看当前目录有什么文件
> 读一下 main.py 的内容
> 帮我在 utils.py 里加一个日期格式化函数
> 把所有 .log 文件删掉
> 创建一个 React 项目
```

### 内置工具

Jarvis 共有 **76 个仓库内置工具定义**（包含核心、延迟加载与可选能力；**MCP、插件、CLI-Anything harness 不计入**）。实际可用数量取决于安装的 extras 与宿主场景。下表仅列出文件系统常用工具。

| 工具 | 能力 |
|------|------|
| FileRead | 读文件（支持分段读大文件） |
| FileEdit | 精确替换文件内容 |
| FileWrite | 创建/覆写文件 |
| Glob | 按通配符搜索文件 |
| Grep | 按正则搜索文件内容 |
| Bash | 执行任意 Shell 命令 |

---

## 浏览器操作

```
> 打开百度搜索 "Python 3.13 新特性"
> 帮我看看这个网页的内容：https://example.com
> 在 GitHub 上搜索 star 最多的 AI Agent 项目
```

我能打开网页、截图看页面、点击元素、输入文字、提取文本。

---

## 多 Agent 协作

复杂任务可以派生子 Agent 并行处理：

```
> 帮我同时调研 React、Vue、Svelte 的最新状态，然后汇总对比
> 创建一个代码审查团队，一个看后端一个看前端
```

- **同步子代理**：一次性任务，完成后汇报
- **后台队友**：持久运行，通过邮箱通信
- **任务依赖**：B 等 A 完成才开始
- **自动领取**：空闲队友自动认领待办任务

管理：`/agents` 看团队，`/tasks` 看任务进度。

---

## 外部软件控制（CLI-Anything）

通过 harness 机制，我可以操作第三方软件：

```
> 用 Blender 创建一个旋转的立方体
> 帮我在 WPS 里新建一个表格
> 用 OBS 开始录屏
```

### 管理 harness

```
/cli_anything              # 已安装列表
/cli_anything market       # 市场可用
/cli_anything install wps  # 安装
/cli_anything uninstall wps # 卸载
```

---

## 插件与技能

### Skill 技能包

给我注入专业知识：

```
~/.jarvis/skills/<name>/SKILL.md        # 用户级
<workdir>/.jarvis/skills/<name>/SKILL.md # 项目级
```

查看：`/skills`

### Plugin 插件

```
/plugin search <关键词>     # 搜索市场
/plugin install <名称>      # 安装
/plugin uninstall <名称>    # 卸载
```

### MCP 工具

接入外部 API 服务（天气、地图、航班、GitHub 等）：

配置文件：`~/.jarvis/mcp.json`

查看状态：`/mcp`

---

## 配置详解

### 配置文件位置

| 优先级 | 位置 | 说明 |
|--------|------|------|
| 最高 | CLI 参数（`--model` / `--provider-sdk` / `--api-key`） | 本次启动生效 |
| 高 | 环境变量 `JARVIS_*` / 厂商专属 `*_API_KEY` | 临时覆盖 |
| 中高 | `~/.jarvis/models.toml` | 个人模型配置（模型选择 + 密钥） |
| 中 | `~/.jarvis/settings.toml` | 个人持久配置（运行时/语音/记忆等） |
| 低 | `configs/models.toml` | 项目模型默认 |
| 最低 | `configs/settings.toml` | 项目默认 |

> 同层的 `models.toml` 覆盖 `settings.toml`；用户级整体覆盖项目级。
> 2026-09 起模型配置（含 API Key）从 `settings.toml` 拆到 `models.toml`，
> 老配置把模型键留在 `settings.toml` 里仍然生效，首次启动会自动整理过去。

### 核心配置项

```toml
# LLM（写在 ~/.jarvis/models.toml）
vendor = "dashscope"
model = "qwen3.7-plus"
max_tokens = 20480
enable_thinking = true

# 运行时
workdir = "./workspace"           # 默认/兜底工作目录（安全启动目录优先；--workdir 强制覆盖）
permission_mode = "default"       # 权限模式
max_iterations = 50               # 单轮最大工具调用

# 上下文压缩
[context]
compaction = true
# 压缩条件：总 token ≥ context_window × compact_ratio 才自动压缩（未超比例绝不压缩）
context_window = 128000        # 模型窗口（token），换模型时同步修改，勿设 0
compact_ratio = 0.5            # 触发比例，0.5 = 超窗口 50% 才压缩
compact_refreeze_growth = 1.25 # 防抖：冻结后总量增长不足此倍数不重复压缩
compact_max_output_tokens = 2048  # 压缩摘要的输出 token 上限
tool_result_keep_recent = 4   # 工具结果折叠时保留最近 N 条完整输出

# 全局热键与主动播报（热键能力保留待接线，原为三栏工作台预留、窗口壳已于 2026-10 退役；
# 简报/截止日期由 serve 宿主的 ProactiveHub 消费，经 jarvis-desktop 播报）
[daemon]
hotkey = "ctrl+shift+j"
briefing_enabled = true        # 每日简报开关（仅 --serve / 桌面壳运行期间生效）
briefing_time = "08:30"        # 每日简报时间 HH:MM
briefing_catchup_window_min = 120  # 简报补播窗口（分钟）：启动时错过 ≤ 此值补播一次；≤0 关闭补播
proactive_tts_enabled = true   # 待机 TTS 朗读（忙时跳过；音色/音量复用 tts_model/tts_voice 等配置；桌面壳设置面板可运行时开关，经 settings.get/set 写回本字段）

# 截止日期分级提醒（❗段名是 deadline、key 是 enabled/check_time；勿写进 [daemon]，否则不生效）
[deadline]
enabled = true                 # 截止日期分级提醒开关
check_time = "09:00"           # 每日检查截止日期的时间 HH:MM

# 安全沙箱
[sandbox]
enabled = false
max_memory_mb = 512
max_cpu_seconds = 60

# 消息级回溯检查点（shadow git，每轮对话前打检查点，/rewind / 桌面撤回可连带回滚文件）
[checkpoint]
enabled = true                 # 总开关（关闭后仅支持对话回退）
max_per_session = 20           # 每会话检查点保留上限（超出修剪最早的）
timeout_seconds = 10           # 单条 git 命令超时（秒）

# 系统维护层（清理 / 查毒 / 体检）
[maintenance]
enabled = false                # 清理总开关（关着时 /disk、/health 照常只读可用）
auto_clean_max_risk = "low"    # 允许清的最高风险档 low/medium/high
quarantine_days = 7            # 隔离区保留天数，到期自动清
allow_full_scan = false        # 是否允许 Defender 全盘扫描（可能跑几小时）
```

---

## 命令行参数

```bash
jarvis [选项]

选项：
  --workdir <路径>       指定工作目录
  --model <名称>         指定模型
  --mode <模式>          权限模式（default/plan/accept_edits/yolo）
  --verbose              详细输出（token 统计、缓存命中）
  --debug                调试模式（打印异常栈）
  --no-boot              跳过启动动画
  --quick                快速启动（跳过可选初始化）
  --resident             以常驻托盘模式启动（等同 python -m agent.resident）
  --launcher             打开终端选择器并在默认工作目录启动 jarvis
  --install-shortcut     在桌面创建 JARVIS 快捷方式
  --uninstall-shortcut   删除桌面 JARVIS 快捷方式
  --version              显示版本
```

---

## 跨设备协同

在终端输入 `/connect-phone`，电脑端会显示一个二维码，手机扫码即可连接当前 JARVIS 会话，出门在外也能远程操控电脑。

**使用方式**：
1. 在 JARVIS 终端输入 `/connect-phone`
2. 终端显示二维码和访问地址
3. 手机和电脑连同一局域网 Wi-Fi
4. 手机扫码或手动访问 URL 开始对话

**核心特性**：
- 共享会话：手机端与电脑端共享同一对话历史
- 流式输出：JARVIS 回复实时推送到手机端
- Token 认证：每次自动生成 token，防止未授权访问
- 中断支持：手机端可随时中断 JARVIS 的回复

> 外网访问需配合内网穿透（如 frp、Cloudflare Tunnel）。

---

## 微信 ClawBot 接入

在终端输入 `/connect-wechat`，扫码连接微信 ClawBot，之后在微信中发消息即可与 JARVIS 对话。

**使用方式**：
1. 在 JARVIS 终端输入 `/connect-wechat`
2. 终端显示二维码，手机微信扫码并确认
3. 在微信中找到 ClawBot 发消息即可对话
4. 断开连接：输入 `/disconnect-wechat`

**核心特性**：
- 官方接口：基于腾讯 iLink Bot API，不封号
- 完整能力：微信端可使用 JARVIS 全部工具
- 共享会话：微信对话与电脑终端同步
- 24h 续期：到期前终端提醒重新扫码

**依赖**：`pip install "jarvis-agent[wechat]"`

> 需微信版本 ≥ 8.0.70，设置 → 插件中可看到 ClawBot。

---

## 常见问题

### 语音不工作？

1. 确认安装了语音依赖：`pip install "jarvis-agent[voice]"`
2. macOS 需安装 portaudio：`brew install portaudio`
3. 检查麦克风权限（macOS：隐私 → 麦克风 → 勾选终端）
4. 确认 `DASHSCOPE_API_KEY` 已配置

### GUI 操作失败？

- **macOS**：系统设置 → 隐私与安全 → 辅助功能 → 勾选 Terminal/Python
- **macOS 截图黑屏**：隐私与安全 → 屏幕录制 → 勾选终端
- **Linux**：确认有 DISPLAY 环境变量（X11 桌面）

### 如何让我更快？

1. `/think off` — 关闭深度思考，减少推理时间
2. `/mode yolo` — 跳过确认环节
3. `--quick` — 跳过启动动画和可选初始化
4. 用 flash 模型 — `/model flash`（更快但能力稍弱）

### 对话太长变慢？

- `/compact` — 手动压缩上下文
- 默认超过 8000 token 自动压缩
- `/reset` — 彻底清空重新开始

### 如何记住我的偏好？

编辑长期记忆文件：

```
~/.jarvis/MEMORY.md          # 全局记忆（所有项目）
<workdir>/.jarvis/MEMORY.md  # 项目级记忆
```

写入你的偏好（如"回复用中文""代码风格用 4 空格缩进"），我每次启动都会读取。

---

## 快捷键

| 快捷键 | 功能 |
|--------|------|
| `Tab` | 命令/路径自动补全 |
| `↑` / `↓` | 浏览历史输入 |
| `Shift+Enter` | 换行（多行输入） |
| `Ctrl+C` | 中断当前回答 |
| `Ctrl+D` | 退出（Linux/macOS） |
| `ESC` | 语音模式：打断/退出 |
| `Ctrl+Shift+J` | daemon 模式：全局唤起语音 |

---

## 最佳实践

### 让我发挥最大价值的方式

1. **把我当管家，不是搜索引擎**
   - ❌ "Python 怎么读文件"
   - ✅ "帮我把 data.csv 里销售额大于 100 万的行提取出来存到新文件"

2. **复杂任务先让我规划**
   - "帮我重构这个项目的目录结构，先出个方案"
   - 我会进入 Plan 模式，只读分析后给出方案，你确认再执行

3. **善用多模态**
   - 截图给我看 → `Ctrl+V`（或 `/paste`）+ "这个报错怎么解决"
   - 拍照给我看 → 摄像头工具直接识别

4. **桌面入口 + 主动服务**
   - 图形化对话用 jarvis-desktop（文本 / 语音 / 实时双工都在里面），终端里 `jarvis` 直接用
   - "每天早上8点给我发简报"
   - "下周五之前提醒我交报告"
   - 我会主动服务，不用你时刻想着我

5. **信任但验证**
   - 日常用 `default` 模式，关键操作我会确认
   - 熟悉后切 `yolo`，效率翻倍
   - 敏感操作（删除、格式化）我永远会确认

---

<div align="center">

**「J.A.R.V.I.S — 随时为您效劳，先生。」**

</div>
