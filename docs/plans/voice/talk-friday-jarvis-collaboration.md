# 星期五 × 贾维斯联动协作方案（计划草案）

> 状态：**待审核，未实施**（2026-11-29）
> 作者：aceFelix　审阅：用户
> 关联：[talk-hybrid-tools-delegation.md](talk-hybrid-tools-delegation.md)、
> [talk-voice-layering.md](talk-voice-layering.md)、
> [research/voice-agent-collaboration-options.md](../../research/voice-agent-collaboration-options.md)

## 1. 目标与边界

目标：星期五负责语音前台（听、说、确认），贾维斯负责后台执行；复杂任务可由贾维斯再派生
多个子 Agent 并行完成，但**不阉割贾维斯的任何工具能力**。

已确定的方向：

| 维度 | 选择 | 说明 |
|---|---|---|
| 协作形态 | **1B 有限双向** | 只开放授权与澄清两类双向消息；不做自由聊天 |
| 贾维斯运行时 | **2C 自定义 DelegateRunner** | L1 主 Agent 级 QueryLoop，全量注册表 |
| 上下文传递 | **共享同步（待定档位）** | 推荐“快照 + 高层事件”；见第 5 节 |
| 权限模型 | **4B 语音二次确认桥** | 一次性 token + TTL；高风险仍 deny |
| 进程拓扑 | **5A 同进程 + 独立线程/事件循环** | 不阻塞音频收发；复用 provider/registry |

非目标（本阶段不做）：

- 不做两个 Agent 自由聊天（GroupChat 式）；
- 不做可听自由对话（两个声音你一句我一句）；
- 不整套引入 A2A/LiveKit/Pipecat；只借模式；
- 不替换现有 DashScope/PyAudio 语音链路；
- 不改变 `/talk` 默认 `builtin` 工具面（委派开关默认关闭）。

## 2. 层级与职责

```text
L0 星期五（实时语音，唯一对外发声者）
  ├─ 直带工具（≤5 schema，只读/低风险）
  └─ delegate_task（1 schema）
       ▼
L1 贾维斯（后台主 Agent，DelegateRunner）
  ├─ 全量 ToolRegistry：默认 + MCP + 宿主 + Agent/Team/Task
  ├─ Agent 工具 → L2 子 Agent（并行、叶子、3~5 个上限）
  ├─ 共享事件流（读/写自己的流）
  └─ 权限请求 → 星期五 → 用户 → 一次性 token → 继续/拒绝
       ▼
  结果摘要 → 星期五播报；完整结果落任务日志
```

硬约束：

- L1 不能是 `SubagentRunner`（只继承内置工具、剔除 Subagent）或 `TeammateRunner`
  （剔除 Agent/TeamCreate/TeamDelete）；必须是主 Agent 级 DelegateRunner；
- L2 是叶子，禁止再派生；需要 MCP/GUI 的步骤由 L1 自己做；
- 语音层单飞：同一时刻只有一个 L1 任务；L1 内部可并行 L2；
- 取消传播：退下/ESC → L1 abort → 级联取消所有 L2。

## 3. 可听形态（待拍板）

| 档位 | 做法 | 优点 | 缺点 | 建议 |
|---|---|---|---|---|
| **A 单音色转述** | 贾维斯只出文字，星期五用自己的声音播报摘要 | 最稳；无第二套 TTS；无播放仲裁；用户听到一个声音 | 听不到“贾维斯本人的语气” | **首版默认** |
| **B 双音色播报** | 贾维斯结果走第二音色 TTS，星期五报幕/仲裁 | 两个管家更有辨识度；TTS 本身不难（/voice 已有能力） | 播放队列仲裁、AEC 把 Jarvis TTS 当用户声、打断语义、身份混淆 | P2 可选 |
| **C 可听自由对话** | 两个 Agent 真的你一句我一句 | 演示效果好 | 无边界、易循环、延迟/成本不可控 | **不做** |

> 关键区分：可听与否不改变协作协议；1B 的“双向”只指授权/澄清，不指闲聊。
> 若选 B，必须定义：谁有播放权、能否互相打断、AEC 如何处理第二音色。

## 4. 协作消息协议（结构化，不自由聊天）

| 消息 | 方向 | 关键字段 |
|---|---|---|
| `task` | 星期五 → 贾维斯 | `task_id`、目标、上下文快照 ID、workdir、工具范围、截止时间、输出格式 |
| `progress` | 贾维斯 → 星期五 | `task_id`、阶段、是否等待、预计剩余时间 |
| `permission_request` | 贾维斯 → 星期五 | `request_id`、动作摘要、风险等级、作用范围、TTL |
| `permission_response` | 星期五 → 贾维斯 | `request_id`、`allow/deny`、一次性 token、用户原话摘要 |
| `question` | 贾维斯 → 星期五 | `question_id`、问题、候选项；最多 2 轮 |
| `answer` | 星期五 → 贾维斯 | `question_id`、用户回答 |
| `artifact` | 贾维斯 → 星期五 | `task_id`、摘要、完整结果日志路径、状态 |
| `cancel` | 星期五 → 贾维斯 | `task_id`、原因（退下/ESC/超时） |

约束：消息 append-only、带 `seq`；同一 `task_id` 只允许一个 L1；不开放自由文本闲聊。

## 5. 上下文共享：冲突与同步档位

### 5.1 冲突矩阵

| 冲突 | 具体表现 | 解决 |
|---|---|---|
| 消息追加竞态 | 两边同时写同一 history，顺序/ID 乱 | 共享事件流 append-only；每条 `seq`；不原地改 |
| 上下文膨胀 | 星期五语音短句撑爆贾维斯长任务上下文 | 各自视图过滤；L1 只拿任务快照 + 相关事件 |
| 工具副作用冲突 | 两边同时改同一文件/跑同一命令 | 语音层单飞；L1 独占写；星期五直带工具只读 |
| 记忆双写 | 两边都写画像/会话记忆，互相覆盖 | **贾维斯单写，星期五只读** |
| 取消半状态 | 用户退下时一边已写、一边未写 | 任务状态机 + `cancel` 事件 + `partial` 标记 |
| 授权状态不一致 | 一边以为已批准，另一边没收到 | `request_id` + 一次性 token + TTL；状态机唯一 |

### 5.2 同步档位（待拍板）

| 档位 | 共享内容 | 优点 | 缺点 |
|---|---|---|---|
| **S1 任务快照** | 开始时一份最近对话摘要 + 任务目标，之后不实时同步 | 最简单、最省 token | 贾维斯看不到后续变化，需 `question` 补问 |
| **S2 快照 + 高层事件（推荐）** | 再加 `progress/permission_request/artifact` 事件流 | 关键状态实时；原始对话不互相污染 | 需要事件存储与订阅 |
| **S3 全量实时共享** | 两边共写完整 messages | “完全同步” | 竞态、token 膨胀、语音噪声污染、难回滚 |

### 5.3 事件存储（S2 设计）

```text
SessionEventStore（append-only）
  seq | ts | task_id | source | type | payload | visibility
  source: user / friday / jarvis / subagent / system
  type:   transcript / task / progress / permission / artifact / cancel
  visibility: voice（周五可见） / worker（贾维斯可见） / all
```

- 星期五写：用户转写、前台播报、确认结果；
- 贾维斯写：任务状态、进度、权限请求、artifact；
- 读取时按 `visibility` + `task_id` 过滤，各自组装上下文；
- 不共享逐 token 文本；L1 的 messages 仍是自己的，快照只是引用事件 ID；
- 记忆库：贾维斯写、星期五读。

## 6. 权限二次确认桥（4B）

```text
L1 工具 check_permissions → ASK
  └─ 发 permission_request(request_id, 动作摘要, 风险, 范围, TTL)
       └─ 星期五用一句口语问用户（必须复述动作）
            ├─ 用户明确同意 → 生成一次性 token（绑定 request_id/task_id/动作哈希/TTL）
            │    └─ permission_response(allow, token) → L1 校验后执行
            ├─ 用户拒绝/超时 → deny → L1 如实回报，不执行
            └─ 高风险（deny 级）→ 即使口头同意也不放行
```

- token 一次性、短 TTL（默认 60s）、绑定动作哈希；模型说“用户已同意”不作为凭证；
- 用户同意也要复述动作范围（“允许我修改 `voice_barge.py` 吗？”），避免模糊授权；
- 所有请求/响应写审计日志；超时默认拒绝；
- `deny` 级规则不因语音确认而放开。

## 7. 生命周期与状态机

```text
submitted → working → completed
                 ├→ waiting_input（question，最多 2 轮）
                 ├→ waiting_auth（permission_request，TTL 60s）
                 ├→ failed
                 └→ canceled（退下/ESC/超时）
```

- 同一会话只允许一个 L1 任务；重复委派返回 `busy`；
- L1 超时默认 120s；L2 上限 3~5 个；超出预算先汇总已有结果；
- `cancel` 从 L0 级联到 L1、L2；已产生的 artifact 标记 `partial`；
- 会话结束不保留后台任务；日志落 `~/.jarvis/logs/talk-delegate/<task_id>.log`。

## 8. 配置（拟）

```toml
[realtime_talk]
delegate_enabled = false          # 首版默认关闭，验证后开
collaboration_mode = "limited"    # limited | audible_dual
audible_mode = "single_voice"     # single_voice | dual_voice
context_sync = "snapshot+events"  # snapshot | snapshot+events | full
permission_bridge = true
permission_ttl_s = 60
max_l2_agents = 3
delegate_timeout_s = 120
```

字段落到 `Settings` 时按现有 `[realtime_talk]` 域映射同步：`settings_domains.py`、`catalog.py`、
两份 `settings.example.toml`、`config-docs/voice-setup.md`。

## 9. 测试计划

| 层 | 用例 |
|---|---|
| 协议 | task/progress/permission/artifact/cancel 序列化与 seq 单调；重复 task_id 拒绝 |
| 上下文 | 快照引用可解析；S2 事件按 visibility 过滤；S3 不做 |
| 权限 | ask→语音确认→token 校验→执行；拒绝/超时/动作哈希不匹配→deny；高风险仍 deny |
| 嵌套 | L1 并行 2 个 L2 并汇总；L2 调 Agent 被拒；取消级联；L2 上限 |
| 可听 | A 单音色播报；B 双音色播放仲裁、AEC 不把 TTS 当用户声（P2） |
| 回归 | `delegate_enabled=false` 时行为与当前 builtin 完全一致（全量 pytest） |

## 10. 实施阶段

1. **P0 协议验证**：`conversation.item.create(system)` + `response.create` 时序；事件存储最小实现；
2. **P1 联动闭环（单音色）**：DelegateRunner（L1 主 Agent、全量 registry）+ `delegate_task` +
   S2 事件流 + 权限桥 + 结果播报；终端验证；
3. **P2 双音色/进度播报（可选）**：第二音色 TTS、播放仲裁、AEC 处理；
4. **P3 跨进程（可选）**：A2A Server/Agent Card，L2 可换远端 Agent；
5. 文档与 AOCI 每阶段同步。

## 11. 风险与待拍板

| # | 问题 | 当前倾向 |
|---|---|---|
| R1 | 双音色播放仲裁与 AEC | P2 再做；首版单音色 |
| R2 | S2 事件流实现成本 | 先做最小 `seq + task_id + type`，不引入消息队列 |
| R3 | 权限 token 伪造 | 服务端生成、动作哈希绑定、一次性、TTL |
| R4 | 嵌套成本 | L2 上限 3~5；总时限 120s；超限汇总 |
| R5 | 记忆双写 | 贾维斯单写，星期五只读 |
| R6 | 长任务跨会话结束 | 默认取消并标记 partial；不后台静默跑 |

**待你拍板：**

- **Q1 可听档位**：A 单音色（推荐首版）还是 B 双音色？
- **Q2 同步档位**：S2 快照 + 高层事件（推荐）还是 S3 全量实时共享？
- **Q3 L2 预算**：默认 3~5 个、总时限 120s 是否合适？首版是否只读类型？
- **Q4 任务结束策略**：用户退下时，L1/L2 立即取消，还是允许“后台继续、下次播报”？
- **Q5 记忆写权**：确认“贾维斯单写、星期五只读”？
