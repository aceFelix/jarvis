# REPL 命令参考

> [← 返回 README](../../README.md) · [安装指南](installation.md) · [语音系统](voice.md) · [核心机制](concepts.md)

启动后输入 `/` 弹出命令列表，Tab 键自动补全。

---

## 对话控制

| 命令 | 说明 |
|---|---|
| `/help` `/h` | 查看所有命令帮助 |
| `/exit` `/quit` `/q` | 退出贾维斯 |
| `/reset` `/clear` | 清空对话历史，重新开始 |
| `/compact` | 手动压缩上下文（摘要旧消息节省 Token） |
| `/cost` | 显示本会话 token 用量与估算成本（含 system prompt 统计、缓存命中率） |
| `/context` | 查看上下文窗口使用情况（按角色分组统计，含 system prompt token；窗口口径取用户配置的 `context_window`（如 200000），统计头显示「窗口」，仅未配置回退默认值时才标注「假设窗口」） |
| `/rewind [n]` | 回退最近 n 条消息（默认 1 条）；若该轮涉及文件修改，列出改动清单确认后连带回滚工作区（shadow git 检查点），加 `--chat-only` 跳过询问仅回退对话 |
| `/undo` | 撤销上一步已执行的副作用（W3.2 账本）：先展示影响面，问过用户才落手。**本地文件写按文件恢复**（只还原这次碰过的几个文件，同轮其它改动不受影响）；引用检查点的条目才整轮回滚 |
| `/undo <id 前缀>` | 撤销指定记录（撤不动的照实说撤不动 + 原因，不假装成功） |
| `/undo list` | 最近副作用记录与各自可否撤销（**撤不动的也列出来并给原因**，不给一份“看着全可撤销”的表） |
| `/undo cancel [id]` | 撤回还在延时窗口里、尚未执行的不可逆动作（默认撤最近一项；缺省窗口 30s，`[actions] undo_window_s`） |
| `/undo --task <id>` | 按任务脊柱目标批量补偿，逐项报“撤了 / 撤不动 + 原因” |
| `/diff [path]` | 显示工作目录的 git diff（可指定路径） |

## 模型管理

| 命令 | 说明 |
|---|---|
| `/model <前缀>` | 前缀匹配切换模型（支持模糊输入，多匹配时弹选择器） |
| `/models` | 交互式模型管理（↑↓选择、Enter切换、空格编辑配置，按厂商分组）；**改当前模型的配置保存后立即生效**，无需重启 |
| `/think` | 开关/调节深度思考（`/think on\|off\|low\|medium\|high`，支持模糊前缀与 1/2/3 速记；桌面输入区同提供四档选择器） |

## 权限控制

| 命令 | 说明 |
|---|---|
| `/mode <模式>` | 切换权限模式（default / plan / accept_edits / yolo，无参时弹选择器） |
| `/tools` | 列出所有可用工具 |
| `/away` / `/back` | 无人值守开关：away 期间需确认的操作与沙箱中风险自动放行均入待批清单并拦下，/back 回来给简报（W1 运行时层） |
| `/pending` | 查看无人值守期间积压的待批请求（不清空） |
| `/lease <tools> [路径] [分钟]` | 签发授权租约：期内命中该工具/路径的确认请求直接放行，到期自动回到逐次确认（缺省 120 分钟） |
| `/lease list` / `/lease revoke <id>` | 查看 / 撤销租约（撤销即回逐次确认） |

## 会话管理

| 命令 | 说明 |
|---|---|
| `/save [名称]` | 保存当前会话 |
| `/load <前缀>` | 前缀匹配加载已保存会话 |
| `/loads` | 列出并交互选择已保存会话（每项显示创建/更新时间） |
| `/sessions` `/ls-sessions` | 列出所有已保存会话（名称、消息数、创建时间、更新时间、工作目录） |

## 记忆与知识

| 命令 | 说明 |
|---|---|
| `/memory` | 画像记忆管理（查看/add/del/clear/dedup/refine/persona/sync/events；`clear yes` 连人设卡与事件轨一起清空，`dedup yes` 归并重复记忆，`persona` 看常驻人设卡、`persona rebuild` 立即重建，`events [n]` 看临时事项事件轨，`file` 看长期记忆文件） |
| `/skills` | 列出已加载的技能包 |

## 语音功能

| 命令 | 说明 |
|---|---|
| `/voice` | 进入语音对话模式（连续 STT→LLM→TTS 循环） |
| `/talk` | 进入实时双工语音对话（终端默认全双工、可插话打断；外放不稳可切半双工；桌面壳为说话即打断的真全双工） |
| `/tts-voice [前缀]` | 切换/添加 TTS 音色（仅 DashScope；音色带适配模型，不兼容自动联动 tts_model） |
| `/say <文本>` | TTS 朗读指定文字 |
| `/listen` `/mic` | 录音并识别为文字 |

详见 [语音系统](voice.md)。

## 图片输入

| 命令 | 说明 |
|---|---|
| `/image <路径>` `/img <路径>` | 添加本地图片到待发送列表 |
| `/paste` `/p` `/clipboard` | 添加剪贴板图片到待发送列表（同 Ctrl+V） |

> 图片在下次发送消息时附带。支持格式：PNG / JPG / WEBP / BMP。自动缩放到最长边 1280px。
> 终端输入框按 **Ctrl+V** 即可粘贴剪贴板图片；剪贴板**不再自动检测**（残留图片会被误带进普通提问）。

## 多 Agent 与插件

| 命令 | 说明 |
|---|---|
| `/agents` | 查看多 Agent 团队状态与成员 |
| `/tasks` | 两节：① 协作内共享任务（`TaskList`，一次查询内）；② 跨会话任务脊柱（W3.1：目标、进度、卡在哪一步、等什么条件、最迟什么时候，台账 `~/.jarvis/goals/`）；末行报后台驱动线程状态 |
| `/tasks help` | 列出 `/tasks` 全部子命令用法 |
| `/tasks add <目标>[;步骤2 …] [--wait <条件>] [--deadline <小时>]` | 新建一个跨会话目标（W3.1）。步骤用分号分隔；`--wait` 支持 `time:+90s`、`time:2026-10-22T09:00`、`file:<路径>`、`gone:<路径>`、`event:<source>/<kind>`；`--deadline` 单位小时（仅对 file/event 生效）。建完直接回显第二节，并告知驱动线程在不在跑 |
| `/tasks show <id>` | 展开一个目标：逐步状态、等待条件、上次失败原因、产生的副作用 id（可用于 `/undo --task`） |
| `/tasks approve <id>` | 批准一个卡在**需要授权**的步骤：按本步实际被拒的工具 + 目标目录 + 30 分钟签一条限定范围的租约，再把该步退回待执行（**立刻重试**）。与桌面右栏「批准并重试」是同一条后端 |
| `/tasks pause <id>` / `/tasks resume <id>` | 暂停 / 恢复推进（已定局的目标不能改活） |
| `/tasks cancel <id>` | 取消目标（台账保留，便于事后复盘） |
| `/tasks advance <id>` | 跳过等待条件，下一次驱动复查就推进（实机测试用，不必真等 90 秒） |
| `/tasks delete <id>` | 从台账硬删（本期无软删归档） |
| `/plan` | 切换规划模式（进入/退出只读规划） |
| `/plugin` `/plugins` | 列出已安装插件（Plugin 系统） |
| `/plugin search [关键词]` | 搜索 Plugin 系统市场 |
| `/plugin install <名称>` | 安装 Plugin 系统的插件 |
| `/plugin uninstall <名称>` | 卸载 Plugin 系统的插件 |
| `/plugin info <名称>` | 查看 Plugin 插件详情 |
| `/plugin update` | 检查 Plugin 插件更新 |
| `/plugin enable <名称>` | 启用被禁用的 Plugin 插件 |
| `/plugin disable <名称>` | 禁用 Plugin 插件，不卸载 |
| `/plugin create <名称>` | 创建 Plugin 插件脚手架 |
| `/plugin validate <路径>` | 校验 plugin.json 合法性 |
| `/cli_anything` `/harnesses` | 列出已安装 CLI-Anything harness |
| `/cli_anything market` | 列出市场可用 harness |
| `/cli_anything install <id>` | 安装指定 harness |
| `/cli_anything uninstall <id>` | 卸载指定 harness |
| `/cli_anything enable <id>` | 启用被禁用的 harness |
| `/cli_anything disable <id>` | 禁用 harness，不卸载 |
| `/cli_anything create <id>` | 创建 harness 脚手架 |
| `/cli_anything validate <路径>` | 校验 SKILL.md 合法性 |

## MCP 工具

| 命令 | 说明 |
|---|---|
| `/mcp` | 查看 MCP server 连接状态与工具列表 |

## 系统与诊断

| 命令 | 说明 |
|---|---|
| `/init` | 交互式首次配置引导（选厂商→输 Key→测连接→保存）；LLM 用别家时还会问语音的阿里云 Key（可跳过）。`/init full` 完整引导 |
| `/init voice` | 只配或**更换**语音（阿里云百炼）Key；先展示当前用的是哪把 Key、从哪来（脱敏），回车即保留现状 |
| `/me` | 查看姓名、性别与称呼；`/me init` 重跑三问 |
| `/me set name\|gender\|address <值>` | 修改姓名 / 性别 / 贾维斯对您的称呼 |
| `/me clear <字段>` · `/me reset [yes]` · `/me undo` | 清空单项 / 重置全部 / 恢复上一份 |
| `/workdir` | 查看当前会话、本次启动与桌面默认工作区 |
| `/workdir <路径>` | 创建目录并设为桌面快捷方式默认工作区（下次启动生效） |
| `/workdir default` · `/workdir reset` | 使用推荐的 `~/.jarvis/workspace` / 清除默认 |
| `/doctor` | 查看自愈统计与系统诊断 |
| `/update` | 检查并升级 jarvis 到最新版本（pip / uv 自动识别，重启生效）；外部终端可直接 `jarvis --update` |
| `/config [show]` | 查看当前生效的完整配置（LLM/语音/权限/MCP/自定义模型等） |
| `/server [目录]` | 一键启动前端开发服务器 |
| `/server stop [--pid N\|--port N]` | 关闭由 Jarvis 启动的开发服务器（不传参数则关闭最近启动的一个） |
| `/connect-phone` `/phone` | 跨设备协同（手机扫码连接当前会话） |
| `/connect-wechat` `/wechat` | 微信扫码连接 JARVIS（通过 ClawBot 在微信中对话） |
| `/disconnect-wechat` | 断开微信 ClawBot 连接 |
| `/verbose` | 开关详细输出（token 统计、缓存命中等） |

## 系统维护

清理磁盘 / 查杀病毒 / 性能诊断。机制详见 [19-系统维护层](../architecture/19-系统维护层.md)，
开关见 [配置指南·系统维护层](../../config-docs/configuration.md)。

| 命令 | 说明 |
|---|---|
| `/disk` | 磁盘占用与可回收清单（低于 `report_min_mb` 的项不列）；**纯只读，不需要开 `[maintenance].enabled`** |
| `/disk --all` | 含低于阈值的小项 |
| `/disk --top [目录]` | 附带目录体积排行——回答“空间到底被谁占了” |
| `/disk --deep` | 附带命令型规则说明（WinSxS / 卷影 / 休眠 / 磁盘清理），**只给命令不代执行**——这四条不可还原，隔离区救不了它们 |
| `/disk <id> [id...]` | 只查这些规则 |
| `/clean <id> [id...]` | **预览**（不动任何文件） |
| `/clean --yes <id> [...]` | 执行：移入隔离区（`~/.jarvis/quarantine/<批次>/`），可还原 |
| `/clean --batches` | 列出隔离区批次 |
| `/clean --restore <batch_id>` | 从隔离区还原（目标已存在同名文件则跳过，**不覆盖**） |
| `/clean --auto` | 立即跑一次无人值守清理（只动 `auto_ok=true` 的零感知规则） |
| `/clean --auto-status` | 看每条规则为何在/不在自动清理名单里 |
| `/health` | 完整体检：资源 / 磁盘 / 安全 / 进程 / 启动项 / 电源 / 温度七区块 |
| `/health --markdown` | 同上，Markdown 输出 |
| `/health --save [路径]` | 存成 `.md` 报告 |
| `/health security` | 只看杀软与实时防护（含第三方接管判定） |
| `/health threats` | 威胁检测记录与处置状态 |
| `/health scan [quick\|full\|custom <路径>]` | 后台启动 Defender 扫描（全盘需 `allow_full_scan = true`） |
| `/health status [job_id]` | 查扫描进度（异步，不阻塞对话） |
| `/health caps` | 能力自查（静态档：包 / 二进制 / **浏览器内核** / 凭据 / 平台，共 13 项）；默认先给表格总览，再附详情与可复制修复命令 |
| `/health caps --deep` | 加跑冒烟档：**真起一次** headless 浏览器、真截一帧屏拿实测证据（十几秒到一两分钟，跑前会预告） |
| `/health caps <能力名>` | 单项详情：每条前置条件的实测依据与补法（如 `browser.selfcheck`） |
| `/health caps --json` · `--markdown` | 机器可读 / Markdown 输出（桌面端与审计脚本用） |
| `/health caps --repair <能力名>` [`--yes`] | 按白名单动手修复（必须**指名能力**，不给“全表修复”）；**修完必须复测才算成**，一次失败只试一条路。超询问线时默认先回一句确认请求，加 `--yes` 预先授权；**但 `--yes` 越不过 `/away` 的升回待批** |
| `/health caps --history` | 最近的修复记录（直读副作用账本里的 `Repair:` 条目，不另立台账） |
| `/repair`（= `/repair status`） | 看自我修复闸门状态与最近几条修复 |
| `/repair on` · `/repair off` | 代执行总闸（落盘 + 立即生效；关掉仍给可复制命令） |
| `/repair disable <动作>` · `enable <动作>` | 只关/开某一类动作：`fetch-browser` / `fetch-model` / `pip-extras` / `config-fix`（写错会被指出来） |

> ⚠️ **撤销入口是 `/clean --restore <batch_id>`，不是 `/undo`**。隔离区批次不走 W3 副作用账本。

> 💡 **温度 / SMART / 卷影 / DISM 需管理员**：非管理员跑时这几块会如实标注
> “需要以管理员身份运行才能读取”，不会显示 0 或假装有数据。

> 🩺 **能力缺失的工具在调用前就被拦住**（不是执行后报错重试）：回执会写清缺哪一条、
> 实测依据、可复制的补法，并附一句「本次调用没有执行，禁止当成已验证」。`--deep` 的
> 结论会写回同一份缓存，所以“目录在、但内核真的起不来”也能反过来拦住工具。
> 探测本身出错（`probe_failed`）**不算缺件**：不拦调用、也不给安装命令。
> 详见 [能力自检与自我修复](../architecture/20-能力自检与自我修复.md)。

> ⚖️ **`/repair` 与 `/health caps --repair` 是同一个闸门**（六道门按序：总闸 → 单动作开关 →
> 是否可代执行 → 体积硬上限 → `/away` 升回待批 → 超 200MB 先问，**yolo 也问**）。预计超 30s
> 自动转后台任务。**修复记录不进 `/undo`**——四个动作写的全在工作区外（`%LOCALAPPDATA%` /
> `~/.jarvis` / venv），检查点快照不到，所以只记手工退法。

> 已加载的 Skill 也可直接作为斜杠命令调用：`/<skill-name> [参数]`（动态技能分发）。

---

## 模型管理详解

### 内置模型

开箱即用，接入阿里云百炼 DashScope。**清单由运行时拉取**（2026-12-08 起）：
打开 `/models` 时向阿里云要当前账号可用的模型，按 `created` 降序取**最新前 10 个
Qwen 对话模型**（排除语音 / 实时 / 全模态 / 日期快照 / 专用模型），所以不会像旧的
静态表那样滞后。

- Key：默认读环境变量 `DASHSCOPE_API_KEY`；也可以在 `~/.jarvis/models.toml` 顶层写
  `dashscope_api_key`，或在 `/models` 里给某个模型单独配。
- 其余（协议 / 端点 / 模型类型）全部走默认，不用自己配。
- 没配 Key 或拉取失败：内置分组为空，并提示去配 Key；自定义模型不受影响。
- 视觉能力按模型 id 判定（带 `vl` / `omni` / `vision` 才是多模态），拿不准按纯文本处理。

> 旧配置里的 `[llm.models]` 静态表已不再读取（留着不报错，只是不生效）。

### 添加自定义模型

通过 `/models` 命令交互式添加自定义模型，表单字段为 **Provider SDK**（接入协议），支持四种：

| Provider SDK | 适用模型 | 说明 |
|---|---|---|
| **OpenAI SDK** | DeepSeek / GPT-4o / 各类兼容服务 | 标准 OpenAI API 格式 |
| **Anthropic SDK** | Claude 系列 | Anthropic Messages API 格式 |
| **DashScope SDK** | qwen 系列原生协议 | 支持 MultiModalConversation 和 Generation 双端点 |
| **ZhipuAI SDK** | GLM 系列原生协议 | 绕过 OpenAI 兼容层，获得更稳定的响应 |

配置会自动保存到 `~/.jarvis/models.toml` 的 `[llm.custom_models]` 中（密钥跟随模型配置同文件，并同步写入系统 keyring），重启后保持。

> **改了运行中模型的配置无需重启**：在 `/models` 列表里选中该模型 → 按【空格】→
> 「修改配置」→ 保存，提示「配置已更新」后**下一句话就用新端点**
> （会按现配置重建 provider，对话历史不受影响）。

### 自定义模型配置示例

写入 `~/.jarvis/models.toml`：

```toml
[llm.custom_models."deepseek-v4"]
provider_sdk = "openai"
base_url = "https://api.deepseek.com/v1"
api_key = "sk-your-deepseek-key"
model_type = "text"              # "text" 纯文本 / "multimodal" 多模态；没写按无视觉处理

[llm.custom_models."glm-4.7-flash"]
vendor = "zhipu"
provider_sdk = "zai"
api_key = "sk-your-zhipu-key"
model_type = "text"              # GLM-4.7-flash 为纯文本模型
```

> 模型配置文件分层合并与常见坑见 [config-docs/configuration.md](../../config-docs/configuration.md)，各厂商接入见 [config-docs/providers.md](../../config-docs/providers.md)。

## 深度思考模式

启用后，模型在每次回复前先输出 `reasoning_content`（思考过程），形成完整的 **Think → Act → Observe** ReAct 循环。

- **视觉效果**：思考内容在终端显示为暗色面板「💭 思考过程」
- **运行中开关与强度**：`/think on` / `/think off` / `/think low|medium|high`（无需重启），参数支持
  模糊前缀（`/think l` = low、`/think h` = high）与数字速记（`1/2/3` = low/medium/high），
  输入 `/think ` 后 Tab 可补全档位；桌面输入区「思考」选择器提供 **关闭 / 低 / 中 / 高** 四档统一强度
- **配置项**：
  ```toml
  enable_thinking = true
  thinking_budget = 800    # 思考过程 Token 上限（无强度档位时的回退值）
  thinking_effort = "high" # 统一强度档位：off/on/low/medium/high（后端按厂商翻译）
  ```
  环境变量 `JARVIS_THINKING_EFFORT` 可覆盖档位。
- **厂商适配**：采用 `ThinkingConfig` 配置表驱动，把统一档位翻译成各厂商原生参数：
  - Qwen / DashScope：`enable_thinking` + `thinking_budget`（extra_body/top_level），档位经 `budget_map` 映射 低=512 / 中=2000 / 高=8000
  - DeepSeek / Kimi(Moonshot)：`thinking.type` + `reasoning_effort`，档位映射 低=`low` / 中=`high` / 高=`max`（文档无 medium，就近取档）
  - 智谱 GLM：`thinking.type` + `reasoning_effort`，档位映射原生 低/中/高
  - MiniMax：`thinking.type` 只认 `adaptive` / `disabled`，档位走 `output_config.effort`
    （Anthropic 兼容）或 `reasoning_effort`（OpenAI 兼容）；M4 / M3.1 / M2.x 强制思考，
    `/think off` 会降为最低档并提示，只有 M3 能真正关闭
  - Kimi K3 / K3.1 Pro：不支持 `thinking`，只能顶层 `reasoning_effort`（low/high/max，
    省略默认 max）；始终推理，`/think off` 只降档；历史 `reasoning_content` 自动回传
  - 小米 MiMo：`thinking.type` 仅开/关（无强度档位）
  - OpenAI / Google / SiliconFlow 等无干净思考控制的厂商自动跳过（桌面选择器对其置灰）
- **桌面壳联动**：输入区「工作模式」「思考」两个选择器经 `mode.set` / `think.set` 指令走引擎队列串行落地，**下一条消息生效**（与终端 `/mode`、`/think` 同口径）
- **语音模式**：自动关闭思考（降低首字延迟）
