# 语音前台与全职 Agent 的协作方案对比（调研）

> 作者：aceFelix　日期：2026-11-28　状态：**调研记录（已补市面方案对比），未实施**
>
> 问题：`/talk` 的星期五（实时语音模型）能力有限，能否与“贾维斯”（全职 Agent）协作，
> 把星期五办不了的事交给贾维斯？两个 Agent 要不要“对话”？
>
> 本文只做方案对比与取舍记录，不写代码、不拍板。实施细节见
> [plans/voice/talk-hybrid-tools-delegation.md](../plans/voice/talk-hybrid-tools-delegation.md)。

## 一、问题拆解

“两个 Agent 协作”听起来是一个问题，实际包含五个可以独立决策的维度：

1. **协作形态**：用户能不能听到两个 Agent 对话？是单向委派、有限双向，还是自由聊天？
2. **贾维斯运行时**：一次性子 Agent、常驻队友，还是为语音新写的后台执行器？
3. **上下文传递**：完全隔离、共享完整转写，还是共享同一个会话对象？
4. **权限模型**：语音里没有交互确认入口，高风险操作怎么办？
5. **进程拓扑**：同进程线程、独立子进程，还是独立服务？

把这五个维度混在一起谈，很容易得出“要么全做、要么不做”的结论；分开看才能按阶段落地。

## 二、现有基建盘点（决定“能复用多少”）

| 能力 | 文件 | 现状要点 |
|---|---|---|
| 子 Agent 执行器 | `agent/collaboration/subagent.py` | 一次性：独立 QueryLoop + 受限 ToolRegistry + 独立 messages，跑完返回最终文本；**同步阻塞**；默认 `PermissionMode.YOLO`；只继承内置 50 工具，**不含 MCP/宿主工具** |
| 常驻队友 + 邮箱 | `agent/collaboration/teammate.py`、`mailbox.py` | 异步持久运行；邮箱支持 `permission_request` / `plan_approval_request` / 心跳 / 空闲通知；适合“贾维斯卡住时问星期五” |
| 任务清单 / 团队 | `task_list.py`、`team.py` | 多任务排队与多队友协作；首版可不用 |
| 主循环 | `agent/core/query_loop.py` | `QueryLoop(provider, registry, ...)` + `run(user_text, ctx)`；可作为后台执行器核心 |
| 实时引擎 | `agent/talk/realtime_engine.py` | 单会话、server_vad 控轮、`_discard_audio` 闸门、响应救援；协议上支持 `conversation.item.create(role=system)` 与 `response.create`（已核实文档） |
| 语音前台 | `agent/talk/realtime_talk.py` | 星期五人设、终端/桌面共用；当前直带 2 个工具 |

结论：**不需要从零发明 Agent 通信**。subagent / teammate / mailbox 已经覆盖“派活、授权、汇报”三类消息；
真正要补的是“星期五这一侧的桥”——它不是 QueryLoop Agent，没有邮箱循环。

## 三、维度 1：协作形态

| 方案 | 做法 | 优点 | 缺点 | 适用 |
|---|---|---|---|---|
| **1A 单向委派** | 星期五传任务，只收最终结果并播报 | 最简单；延迟可控；无循环风险 | 贾维斯卡住时无法问用户，只能失败返回 | 首版验证 |
| **1B 有限双向** | 只开放 `permission_request`（授权）与 `question`（澄清），最多 2 轮 | 解决“要确认才能继续”；对话有边界，不会跑飞 | 需要状态机与超时；实现量中等 | 长期主形态 |
| **1C 自由双向文本对话** | 两个 Agent 自由聊天，自主决定问什么 | 理论上最灵活 | 容易客套/重复确认/死循环；token 与延迟不可控；出错无法归因；用户听不到过程 | 不建议 |
| **1D 可听的双 Agent 对话** | 星期五说“我问一下贾维斯”，贾维斯用第二个声音回答 | 演示效果好，有“两个管家”的戏剧感 | 需第二套 TTS/音色与播放仲裁，抢麦克风/AEC；延迟翻倍；用户分不清该听谁 | 不建议作为功能 |

**取舍**：1B 是唯一同时满足“能协作、可控、可调试”的形态；1A 是它的降级版；1C/1D 只适合演示。

## 四、维度 2：贾维斯的运行时形态

| 方案 | 优点 | 缺点 |
|---|---|---|
| **2A SubagentRunner 一次性** | 现成、上下文隔离、代码量最小 | 同步阻塞（语音仍需套后台线程）；默认 YOLO；无 MCP/宿主工具；不支持中途提问 |
| **2B TeammateRunner 常驻 + 邮箱** | 天生支持授权请求/澄清/心跳/空闲通知；可长期跑、多任务 | 需要 leader 侧读邮箱；星期五不是 QueryLoop Agent，要写桥接层；复杂度最高 |
| **2C 自定义 DelegateRunner** | 完全可控：异步、全量工具（含 MCP）、正常权限、结果注入、取消/超时都按语音定制 | 要自己实现任务生命周期与权限桥；代码量中等 |
| **2D 复用文本会话的同一 QueryLoop** | 上下文天然共享，贾维斯“记得”刚才聊的 | 与文本会话抢历史/状态；语音短句污染长任务；并发不可控 |

**取舍**：2C 最适合语音；2A 用于 P0 验证；2B 等需要“常驻/多任务”再升级；2D 不建议。

## 五、维度 3：上下文传递

| 方案 | 优点 | 缺点 |
|---|---|---|
| **3A 隔离 + 任务简报** | 隐私好、token 省、不受语音闲聊干扰 | 贾维斯不知道细节，可能需要 `question` 补问 |
| **3B 共享完整语音转写** | 信息最全 | token 爆炸；闲聊噪声干扰；隐私面大 |
| **3C 共享同一个会话对象** | 实时同步 | 并发写冲突；语音短句污染长任务上下文 |

**取舍**：3A + 有限 `question`；记忆库共享，但**写权限只给贾维斯**，星期五只读。

## 六、维度 4：权限模型

| 方案 | 行为 | 优点 | 缺点 |
|---|---|---|---|
| **4A ask → 直接拒绝并回报** | 语音里没有确认入口，直接说“需要文本模式确认” | 最安全、实现简单 | 很多写操作办不成 |
| **4B 语音二次确认桥** | 贾维斯发 `permission_request` → 星期五问用户 → 用户口头同意 → 回传 allow | 体验完整，真正“协作” | 需防伪造（模型说“用户同意”不算）；需超时/撤回；高风险仍应 deny |
| **4C 沿用 yolo / accept_edits** | 自动放行 | 最省事 | 语音场景无人监督，等于把 Bash/FileWrite 直接开放，不可接受 |

**取舍**：首版 4A，P2 再做 4B；4C 不用于委派。`deny` 级规则即使 4B 也不放行。

## 七、维度 5：进程拓扑

| 方案 | 优点 | 缺点 |
|---|---|---|
| **5A 同进程 + 独立线程/事件循环** | 复用 provider/registry/MCP；实现简单；结果回传直接 | 工具里的 native 崩溃会带走语音进程 |
| **5B 独立子进程 worker** | 隔离性好，长任务/崩溃不影响语音；可单独重启 | 需要 IPC、序列化上下文、生命周期管理；MCP/registry 要重建 |
| **5C 独立本地服务（HTTP/WS）** | 可多客户端、可远程 | 最重，超出当前需求 |

**取舍**：5A 起步；若实测 Bash/浏览器工具拖崩语音进程，再考虑 5B。

## 八、整体组合对比

| 组合 | 形态 | 能力 | 开发量 | 体验 | 适合 |
|---|---|---|---|---|---|
| **S 轻量单向** | 1A + 2A + 3A + 4A + 5A | 派一次性任务，只收结果；不能问、写操作基本被拒 | 小 | 能查/能读/能分析，写不了 | 验证链路 |
| **M 有限协作** | 1B + 2C + 3A + 4B + 5A | 一次性任务 + 授权/澄清桥 + 全量工具/MCP + 播报/取消 | 中 | 最接近“星期五搞不定就给贾维斯” | 正式形态 |
| **L 常驻团队** | 1B + 2B + 3A + 4B + 5A/5B | 贾维斯常驻、多任务、多队友、心跳与任务清单 | 大 | 最强，但首版易过度设计 | 后台持续干活阶段 |
| **X 可听双 Agent** | 1D | 两个声音对话 | 中 | 演示效果好，实际抢麦/延迟/身份混乱 | 不建议 |

**当前倾向**：先 S 验证链路，再演进到 M；L 等“常驻/多任务”成为真实需求再上；X 不做。

## 九、市面方案调研（2026-11-28）

> 调研范围：Agent 间协议、通用多 Agent 框架、实时语音 Agent 框架。
> 结论先行：**没有能直接替换 Jarvis 的现成方案**；值得复用的是“监督者 + 后台子 Agent”
> 的模式与 A2A 的任务模型，而不是整套框架。

### 9.1 协议层：A2A 与 MCP

**A2A（Agent2Agent Protocol）** 是目前最具代表性、已进入 v1.0 稳定版的 Agent 间协作标准（[规范](https://a2a-protocol.org/latest/specification/)、[GitHub](https://github.com/a2aproject/A2A)）：

- 2025-04 由 Google 发布，2025-06 捐入 Linux 基金会，2026-03 发布 **v1.0.0** 稳定版；
- 核心数据模型：`AgentCard`（能力/端点/认证声明）、`Task`（有状态的任务）、
  `Message` / `Part`（一轮消息与内容块）、`Artifact`（任务产出）；
- Task 状态：`submitted / working / completed / failed / canceled / input-required / rejected`；
  其中 `input-required` 正是“执行方需要调用方补充信息”的多轮协商状态；
- 操作：发消息、流式发消息、查任务、列任务、取消任务、订阅任务；
- 绑定：JSON-RPC 2.0、gRPC、HTTP+JSON；长任务支持 SSE 流与 Webhook 推送；
- 安全：Agent Card 声明认证方案（OAuth 2.x / Bearer 等），支持签名 Agent Card；
- 设计原则是“**不透明执行**”：双方只交换声明过的能力与结果，不需要暴露内部提示词、
  记忆与工具实现。

**MCP** 解决的是 Agent 与工具/数据源之间的连接，不是 Agent 与 Agent 之间的任务协作；
官方与社区的共同口径是“MCP inside agents, A2A between agents”。两者是叠加关系，不是替代关系
（[MCP 文档](https://modelcontextprotocol.io/)、[规范仓库](https://github.com/modelcontextprotocol/modelcontextprotocol)）。

**对 Jarvis 的意义**：

- 单进程内（星期五与贾维斯在同一进程）用 A2A 的 HTTP/JSON-RPC 属于过度设计；
- 但 A2A 的 **Task 状态机、`input-required`、`cancel`、Artifact、Agent Card** 可以直接借来做
  内部任务信封，成本很低；
- 如果以后把贾维斯拆成独立进程/本地服务，或要让外部 Agent 调用贾维斯，
  再把它包装成 A2A Server（`/.well-known/agent-card.json` + JSON-RPC）是自然升级路径。

### 9.2 通用多 Agent 框架

| 方案 | 核心机制 | 对 Jarvis 有用的部分 | 不适合的点 |
|---|---|---|---|
| **[OpenAI Agents SDK](https://github.com/openai/openai-agents-python)** | `handoff` 把对话控制权整体交给另一个 Agent（接收方默认看完整历史）；`Agent.as_tool()` 让主管保留控制权、子 Agent 只返回结果 | `as_tool` 语义与“星期五保留会话、贾维斯干活”完全一致；`input_filter` 可裁剪上下文；`on_handoff` 可做审计 | `handoff` 会让贾维斯接管语音会话（不符合前台唯一发声）；handoff 只在单次 run 内生效；服务端托管会话不支持 input filter；guardrails 只作用于链首/终答 |
| **[Microsoft Agent Framework](https://learn.microsoft.com/en-us/agent-framework/overview/)** | Handoff 采用 mesh 拓扑（无中央编排器）；另有 agent-as-tools；Magentic 主管负责规划；支持工具审批（HITL）与 checkpointing | 工具审批、断点续跑、显式工作流，正好对应“语音里要授权”“长任务要恢复” | 体系偏 Azure/企业工作流；handoff 默认接收方拿全量上下文；引入整套框架对桌面单机过重 |
| **[LangGraph / LangChain](https://github.com/langchain-ai/langgraph)** | Handoff 用工具更新 `active_agent` / `current_step` 状态，`Command(goto=...)` 路由；Supervisor/Subagents 模式；持久化状态与 HITL | 状态机、interrupt、checkpoint 可借来做任务恢复与授权暂停；subagent 上下文裁剪经验 | 子图 handoff 的上下文工程很重（传错就畸形历史/上下文膨胀）；`langgraph-supervisor` 官方已不再积极维护，推荐用 subagents 模式；依赖 LangChain 生态 |
| **[CrewAI](https://github.com/crewAIInc/crewAI)** | 角色化 Agent + Task，`sequential` 默认、`hierarchical` 由 manager 分派；delegation 默认关闭 | manager 分派、任务结果校验的思路可参考 | 面向批处理工作流，不是实时语音；层级流程与“随时插话/打断”的语音交互不匹配 |
| **[Google ADK](https://github.com/google/adk-python)** | `sub_agents` + LLM 调用 `transfer_to_agent`；Sequential/Parallel/Loop 工作流 Agent；ADK 2.0 引入图工作流；原生 A2A 扩展 | 层级委派、共享 `session.state`、A2A 对接方式 | 生态偏 Gemini/Google Cloud；`transfer_to_agent` 是控制权转移，不适合语音前台常驻 |
| **[AutoGen](https://github.com/microsoft/autogen) / [AG2](https://github.com/ag2ai/ag2)** | 对话驱动：AssistantAgent + UserProxyAgent + GroupChat，多 Agent 自由群聊 | 最接近“两个 Agent 直接对话”的实验形态，可用于验证对话协议 | AutoGen 已并入 Microsoft Agent Framework、原项目处于维护/归档状态（第三方资料，需以官方仓库为准）；自由群聊没有硬边界，容易循环与跑题，不适合生产语音 |

### 9.3 实时语音 Agent 框架（最贴近本项目）

**LiveKit Agents** 把语音工作流拆成四种模式，官方对比非常清晰（[文档](https://docs.livekit.io/agents/build/workflows/)、[GitHub](https://github.com/livekit/agents)）：

| 模式 | 会话控制 | 上下文 | 时延成本 | 适用 |
|---|---|---|---|---|
| 单 Agent + 工具 | 一个 Agent 全程控制 | 保留完整上下文 | 无 | 简单流程 |
| **Supervisor（主管）** | 主管保留控制，任务临时执行并返回 typed result | 主管保留全量，任务拿裁剪副本 | 极小 | 一个主管协调可复用子操作 |
| **Subagent delegation（子 Agent 委派）** | 主管保留控制，后台模型继续干活，结果稍后到达 | 子 Agent 拿自己的聚焦上下文 | **对话轮次无额外时延** | 深度推理、研究等不能阻塞对话的任务 |
| Agent handoff（交接） | 控制权整体转移，原 Agent 退出 | 显式传 `chat_ctx`、摘要或全新开始 | 每次交接都有开销 | 角色/模型/权限边界切换 |

关键细节：**LiveKit 默认新 Agent 拿到的是全新对话历史**，要延续上下文必须显式传 `chat_ctx`
或摘要——这正好印证了我们“只传任务简报、不倾倒整段语音转写”的取舍。

**Pipecat** 的抽象同样贴近：每个 Agent 拥有自己的 LLM、工具与上下文（`LLMWorker`），
支持 handoff、分布式 Agent / 子 Agent、并行 fan-out、sidecar worker；其官方 PyPI 描述里的
`LLMWithBackend` 示例明确是“**快速语音模型 + 较慢的后台模型跑工具，语音模型继续说话**”（[GitHub](https://github.com/pipecat-ai/pipecat)、[文档](https://docs.pipecat.ai/)）。
这和“星期五前台 + 贾维斯后台”是同一个模式。

**对 Jarvis 的意义**：LiveKit/Pipecat 是模式参考，不是替换对象——它们的价值在语音管线、
WebRTC/电话接入与测试框架；Jarvis 已有 DashScope 实时链路、AEC、打断与工具权限层，
整体换框架的收益不足以抵消迁移成本。

### 9.4 对 Jarvis 的适配度矩阵

| 方案 | 能否直接用 | 匹配点 | 主要障碍 | 建议 |
|---|---|---|---|---|
| A2A v1.0 | 否（协议，不是运行时） | Task/Artifact/input-required/cancel 模型 | 单进程内 HTTP 开销；需要服务化 | **借数据模型**，跨进程时再上协议 |
| MCP | 已有 | 工具/资源接入 | 不解决 Agent 间任务协作 | 继续作为工具层 |
| OpenAI Agents SDK | 否 | `as_tool` = 主管保留控制 | 绑 OpenAI 运行时；handoff 语义不符 | **借 `as_tool` 语义** |
| Microsoft Agent Framework | 否 | HITL 审批、checkpointing、handoff/agent-as-tools 对照 | Azure/企业栈，体量大 | 借审批与恢复模式 |
| LangGraph | 否 | 状态机、interrupt、持久化 | 依赖重；上下文工程复杂 | 借状态机与 HITL 思路 |
| CrewAI | 否 | 角色化分工 | 批处理流程，非实时语音 | 仅参考 |
| Google ADK | 否 | 层级委派、A2A 扩展 | Gemini 生态 | 仅参考 |
| AutoGen / AG2 | 否 | 自由群聊的实验参照 | 维护状态与循环风险 | 仅用于对比实验 |
| LiveKit Agents | 否（除非换语音底座） | Supervisor / subagent delegation / handoff 模式 | 需替换现有音频与 DashScope 链路 | **借模式**：主管 + 后台子 Agent |
| Pipecat | 否（除非换语音底座） | `LLMWithBackend`：语音模型继续说话、后台模型跑工具 | 同上 | **最贴近的参考架构** |

### 9.5 调研结论

1. **没有 drop-in 方案**：Jarvis 的实时引擎、权限层、工具注册表都是定制的；任何框架整套引入
   都会替换核心，而不是“接上星期五”。
2. **正确的模式是 supervisor + subagent delegation**：星期五保留语音会话控制权，贾维斯在后台
   执行，完成后回传；不是 handoff（贾维斯接管会话），也不是 AutoGen 式自由群聊。
3. **协议按阶段选**：单进程内用 A2A 风格的结构化任务信封（Task/状态/Artifact/cancel）；
   跨进程或对外暴露能力时再实现 A2A Server + Agent Card。
4. **权限用 HITL 审批**：微软 Agent Framework 与 A2A 的 `input-required` 都证明“暂停等待人工输入”
   是标准能力；实现上要用一次性授权凭证，模型口头“用户同意”不算。
5. **上下文默认裁剪**：LiveKit 默认新 Agent 拿全新历史、LangGraph 警告子图上下文工程、
   OpenAI handoff 默认全量历史——三者共同说明“默认给简报、需要时再问”更稳。
6. **语音框架只借模式**：LiveKit 的 subagent delegation 与 Pipecat 的 LLMWithBackend 是最贴近的
   参考；不替换现有 DashScope/PyAudio 链路。
7. **允许两级嵌套，但 L2 必须是叶子**：星期五 → 贾维斯 → 子 Agent 不矛盾，前提是贾维斯
   以“主 Agent”形态出现（详见 9.6）；不能把贾维斯实现成 `SubagentRunner`/队友，否则
   递归保护会把它削成叶子。

### 9.6 嵌套委派：星期五 → 贾维斯 → 子 Agent（L0/L1/L2）

补充结论（用户确认：只要不阉割贾维斯的全部功能）：

| 层 | 角色 | 工具范围 | 控制关系 | 备注 |
|---|---|---|---|---|
| **L0** | 星期五（实时语音） | 直带工具 + `delegate_task` | 保留语音会话控制权 | 不感知子 Agent，只收 L1 摘要 |
| **L1** | 贾维斯（后台主 Agent） | 与文本贾维斯同源：默认 + MCP + 宿主 + `Agent/Team/Task` | 保留任务控制权，可并行派生 L2 | 必须是主 Agent 级 QueryLoop |
| **L2** | 子 Agent（explorer/researcher/coder/general） | 默认只继承内置工具，无 MCP/GUI | 叶子，不再派生 | 结果回给 L1 汇总 |

关键实现约束：

- **L1 不能用 `SubagentRunner`**：它只继承内置 50 工具（不含 MCP/GUI），且 `_build_sub_registry`
  会剔除 `Subagent`，等于把贾维斯削成叶子；
- **L1 不能用 `TeammateRunner`**：队友注册表会剔除 `Agent/TeamCreate/TeamDelete`，同样无法
  再派子 Agent；
- **L1 必须是主 Agent 级 DelegateRunner**：注册表与文本贾维斯同源，人设/记忆/workdir/权限
  一致；启动后做“工具集等价”验收（允许差异仅限语音/UI 专属工具）；
- **L2 可并行，但有界**：默认 3~5 个、总时限 120s；L2 为叶子（复用现有递归保护），
  超限先汇总已有结果；
- **取消传播**：用户说退下/ESC → L1 取消 → 级联取消所有 L2；
- **权限不继承 yolo**：L1/L2 都显式传正常权限模式，`ask` 级统一拒绝并回报；
- **结果汇聚**：L2 的完整报告留给 L1；L1 只给星期五一句摘要，不把子 Agent 原始输出
  倒进语音上下文。

这与市场方案对照也一致：OpenAI 的 `Agent.as_tool()`、LiveKit 的 supervisor/subagent delegation
都是“主管保留控制 + 工人返回结果”；A2A 的 Task/`input-required` 可以把 L2 换成远端 Agent。
完整落地设计（进度/授权/上下文/可听形态）见
[plans/voice/talk-friday-jarvis-collaboration.md](../plans/voice/talk-friday-jarvis-collaboration.md)。

### 9.7 后续 POC（低成本验证）

1. **P0 语义验证**：用现有 QueryLoop 跑后台任务，模拟“主管保留控制 + 子 Agent 返回结果”，
   测量委派回执、完成播报与用户打断的时序；不引入任何框架。
2. **P1 协议验证**：在本机起一个最小 A2A Server（只实现 Agent Card + SendMessage + GetTask +
   CancelTask），让星期五通过 localhost 调用，测量一次往返开销；决定是否值得服务化。
3. **P2 框架评估**：只有当“要换语音底座/要接电话/要多客户端”成为真实需求时，再评估
   LiveKit 或 Pipecat；否则只抄模式。

仍待回答的问题：

- “用户口头同意”如何变成一次性、不可伪造的授权凭证（一次性 token / 会话内授权表 / 签名消息）？
- 两个 Agent 共享记忆时，谁写、谁读、冲突如何裁决？
- 长任务跨语音会话结束时，任务应挂起、转后台还是终止？
- 部分完成的结果如何标记、回滚与补偿？LangGraph 的 checkpoint 与 A2A 的 Artifact 可作参照。

### 9.8 项目与文章链接（2026-11-28）

**协议与标准**

| 项目 | 链接 |
|---|---|
| A2A 规范 / 官网 | https://a2a-protocol.org/latest/specification/ |
| A2A GitHub | https://github.com/a2aproject/A2A |
| A2A 发布公告（Google） | https://developers.googleblog.com/en/a2a-a-new-era-of-agent-interoperability/ |
| A2A 捐入 Linux 基金会 | https://www.linuxfoundation.org/press/linux-foundation-launches-the-agent2agent-protocol-project-to-enable-secure-intelligent-communication-between-ai-agents |
| MCP 文档 | https://modelcontextprotocol.io/ |
| MCP 规范仓库 | https://github.com/modelcontextprotocol/modelcontextprotocol |

**通用多 Agent 框架**

| 项目 | 链接 |
|---|---|
| OpenAI Agents SDK（Handoffs 文档） | https://openai.github.io/openai-agents-python/handoffs/ |
| OpenAI Agents SDK GitHub | https://github.com/openai/openai-agents-python |
| OpenAI Agents SDK 发布公告 | https://openai.com/index/new-tools-for-building-agents/ |
| Microsoft Agent Framework（Handoff 文档） | https://learn.microsoft.com/en-us/agent-framework/workflows/orchestrations/handoff |
| Microsoft Agent Framework 文档总览 | https://learn.microsoft.com/en-us/agent-framework/overview/ |
| Microsoft Agent Framework 发布公告 | https://devblogs.microsoft.com/foundry/introducing-microsoft-agent-framework-the-open-source-engine-for-agentic-ai-apps/ |
| LangChain Handoffs 文档 | https://docs.langchain.com/oss/python/langchain/multi-agent/handoffs |
| LangGraph GitHub | https://github.com/langchain-ai/langgraph |
| LangGraph Supervisor 迁移说明（已不再积极维护） | https://docs.langchain.com/oss/python/migrate/langgraph-supervisor |
| CrewAI Hierarchical Process | https://docs.crewai.com/en/learn/hierarchical-process |
| CrewAI GitHub | https://github.com/crewAIInc/crewAI |
| Google ADK Multi-Agent 文档 | https://google.github.io/adk-docs/agents/multi-agents/ |
| Google ADK GitHub | https://github.com/google/adk-python |
| AutoGen GitHub | https://github.com/microsoft/autogen |
| AG2（AutoGen 社区分支） | https://github.com/ag2ai/ag2 |

**实时语音 Agent 框架**

| 项目 | 链接 |
|---|---|
| LiveKit Workflows（四种模式对比） | https://docs.livekit.io/agents/build/workflows/ |
| LiveKit Agents & Handoffs | https://docs.livekit.io/agents/logic/agents-handoffs.md |
| LiveKit Agents GitHub | https://github.com/livekit/agents |
| Pipecat 文档 | https://docs.pipecat.ai/ |
| Pipecat PyPI（LLMWithBackend 描述） | https://pypi.org/project/pipecat-ai/ |
| Pipecat GitHub | https://github.com/pipecat-ai/pipecat |

**延伸阅读（第三方，观点仅供参考）**

| 主题 | 链接 |
|---|---|
| A2A v1.0 变化与路线图 | https://www.testmuai.com/blog/a2a-protocol-v1/ |
| 多 Agent 拓扑：CrewAI / AutoGen / Peer | https://agenticorgchart.com/multi-agent/ |
| 多 Agent 系统 2026：模式与生产 | https://futureagi.com/blog/multi-agent-systems-2025/ |

> 访问日期 2026-11-28。外链内容可能随版本更新；接入前以官方仓库/规范为准。

## 十、与现有文档的关系

- 工具混合与委派实施细节：[plans/voice/talk-hybrid-tools-delegation.md](../plans/voice/talk-hybrid-tools-delegation.md)
- `/talk` 与 `/voice` 分层：[plans/voice/talk-voice-layering.md](../plans/voice/talk-voice-layering.md)
- 实时语音未来形态（待机/唤醒/全时感知）：[roadmap/voice/PLAN-future-realtime-voice-upgrade.md](../roadmap/voice/PLAN-future-realtime-voice-upgrade.md)
- 现有协作实现：`agent/collaboration/{subagent,teammate,mailbox,task_list,team}.py`

## 十一、结论（暂定）

- 想法成立：星期五做前台，贾维斯做后台，用结构化协议协作；
- **不做自由聊天、不做双声音对话**；“对话”只保留授权与澄清两类，且最多 2 轮；
- 先 S 后 M，L 按需；所有阶段都必须满足：单飞、可取消、可审计、权限不可伪造；
- 市面调研后仍维持这个结论：现成框架都解决不了“语音前台保留控制 + 后台全工具执行”，
  但 **OpenAI `as_tool` 语义、LiveKit supervisor/subagent delegation、Pipecat LLMWithBackend、
  A2A Task 模型** 可以直接借；不要整套引入框架。
