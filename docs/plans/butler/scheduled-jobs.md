# 通用定时执行层（ScheduledJob）升级方案

> 状态：**已验收并合并（2026-12-14，随 2.9.25 发布）** — P0/P1/P2-a（run_tool）／P2-b（run_agent、/schedule、结果落盘）已完成；notify/时区与 jarvis-desktop 面板暂缓（§19/§20）　作者：aceFelix
>
> 上位方案：[管家形态升级计划](../../roadmap/butler/PLAN-butler-autonomy-upgrade.md)；
> 相关实现：`agent/core/daemon/scheduler.py`、`agent/core/daemon/job_actions.py`、
> `agent/core/tasks/spine.py`、`agent/tools/extensions/schedule_tool.py`、
> `agent/serve/hub.py`、`agent/core/daemon/cli_reminder.py`。

## 1. 结论

**“最小闭环”不是最终形态，也不只影响邮件。**

- **P0 最小闭环**：`ScheduledJob` 统一承载 `remind` 与 `send_email`，
  打通“立即执行 / 定时执行 / 取消 / 错过策略”四件事。它已经服务提醒与邮件
  两条链路，只是动作数量还少。
- **P1 通用能力**：动作白名单、任务生命周期（改期/暂停/恢复/立即执行）、
  跨进程单次领取、原子落盘、执行中断恢复、CLI 与桌面的动作口径统一。
- **P2 最终形态**：在同一个模型上接入 `run_tool`（工具白名单 + 执行前权限复验）
  与 `run_agent`（只建 TaskSpine 目标，由任务脊柱推进），并补 `/schedule` 命令、
  run_tool 完整结果落盘；`notify` 错过策略与时区/DST 暂缓（§20）；
  **jarvis-desktop 定时任务面板暂缓，见 §19**。

**这是 JARVIS 的最佳解法，而不是“再造一个 cron”：**

1. **定时执行必须是确定性的**。到点后不再调 LLM，只按创建时冻结的 `action`
   与 `payload` 执行，延迟与成本可预测。
2. **动作必须走白名单**。模型可以创建任务，但不能凭一句话把任意工具/任意参数
   冻结成未来自动执行，尤其不能绕过权限确认。
3. **单步任务与多步骤目标必须分层**。简单定时动作走 `ScheduledJob`；需要条件
   等待、多步推进、失败重试的“替我盯着”走 `TaskSpine`，两者共享存储边界但
   不互相侵蚀。
4. **执行事实必须可恢复**。任务落盘、原子写、跨进程只执行一次，进程退出后
   能区分“已执行 / 执行失败 / 执行中断”，不能把崩溃伪装成成功。

> 一句话：`ScheduledJob` 是“到点做一件已授权的事”，不是“到点再问模型该做什么”。

## 2. 现状与缺口

三套“任务”概念必须继续区分：

| 概念 | 落点 | 当前能力 | 边界 |
|---|---|---|---|
| 定时执行 | `core/daemon/scheduler.py` 的 `ScheduleTask` | `trigger_at + content + action + payload`，once/daily/weekly，落盘 `~/.jarvis/schedule.json` | 单步、确定性、不调 LLM |
| 跨会话目标 | `core/tasks/spine.py` 的 `TaskGoal/TaskStep/TaskWait` | 时间/文件/感知事件等待，驱动器推进 | 多步骤、条件、可重试 |
| 不可逆动作窗口 | `core/actions/journal.py` | 确认后延迟 30 秒执行，可 `/undo cancel` | 短暂反悔窗口，不是定时器 |

P0 已完成：

- `ScheduleTask` 增加 `action / payload / miss_policy / permission_scope / last_error`，
  旧 `schedule.json` 缺字段时按 `remind + catchup` 兼容；
- `ScheduleJob` 工具支持 `remind / send_email`，创建时走权限确认；
- `SendEmailTool` 取消默认 30 秒 hold，明确“立即发送”和“定时发送”分离；
- `ProactiveHub` 按 action 分派，邮件在独立工作线程执行 SMTP；
- 定时邮件默认 `miss_policy=skip`，避免晚发比不发更糟。

P1 已补齐的缺口（本次实施）：

| 缺口 | 处理 |
|---|---|
| action 与参数校验散落在工具与 Hub | 新增 `job_actions` 注册表，工具与调度器共用一套白名单/默认策略 |
| 没有改期/暂停/恢复/立即执行 | 新增 `UpdateSchedule`，同一任务 ID 完成生命周期操作 |
| 两个进程同时读同一份 `schedule.json` | 文件锁内重新读盘领取，同一任务只被一个进程执行 |
| `_save` 直接覆盖写 | 临时文件 + `fsync` + `os.replace` 原子落盘 |
| 一次性任务先标 `fired` 再执行 | 领取时 running，执行器 `note_result` 后才落 fired/failed |
| CLI 回调不区分 action | CLI 按 action 执行邮件/提醒，未知动作记失败 |
| `ListSchedule` 的动作展示有限 | 展示动作标签、暂停/执行中状态与最近错误 |

P2-a 已补齐（2026-12-14）：

| 能力 | 处理 |
|---|---|
| `run_tool` 到点执行只读工具 | 新增动作白名单（WebSearch/FileRead/Grep 等）；创建与执行两次校验；执行走完整 `ToolOrchestrator` 管线，无 UI 时 ASK 直接 fail-closed；`run_tool` 结果只上屏/通知，不朗读长报告 |
| 桌面/CLI 执行器重复 | 抽出 `ScheduledJobWorker`，Hub 与 CLI 共用“执行 + 记结果 + 通知” |

P2-b 已补齐（2026-12-14）：

| 能力 | 处理 |
|---|---|
| `run_agent` 到点让 Agent 干活 | 只把冻结的 `goal/steps` 写入 `TaskGoal`，由既有任务脊柱驱动器推进；不把多步目标塞回 `ScheduleTask`；需 `tasks_enabled=true`，否则创建/执行时明确拒绝 |
| `/schedule` 命令 | 不经过模型直接 list/pause/resume/reschedule/run/cancel/result；支持任务 ID 前缀；CLI 与桌面斜杠命令共用 |
| run_tool 完整结果 | 超过 1200 字预览的结果落盘 `~/.jarvis/scheduled_results/<id>.txt`，通知附路径，`/schedule result <id>` 查看 |
| 定时邮件错过策略收紧 | `send_email` 固定 `miss_policy=skip`，不允许模型改成 `run_once` 导致“起床邮件”晚发 |

## 3. 目标与非目标

### 3.1 目标

- 一个通用的单步定时任务模型，动作可扩展、创建时校验；
- 用户说“现在发” → 权限确认后立即执行；
- 用户说“明天 9 点发” → 创建任务，到点执行，执行前可取消/改期/暂停；
- 同一模型服务提醒、邮件，以及后续的受控工具动作；
- 任务状态、错误、错过策略可观察；
- 多进程同时在线时，同一任务只执行一次；
- 保持现有 `schedule.json` 向后兼容。

### 3.2 非目标

- 不把 `TaskSpine` 重写成 cron；
- 不实现完整 cron 表达式；P1/P2 仍只支持 once/daily/weekly；
- P2 不开放白名单外的任意 `run_tool`；只读工具也必须执行前复验；
- 不改托盘/HUD/desktop 的 UI；jarvis-desktop 定时任务面板暂缓（见 §19）；
- 不让定时任务绕过权限与安全边界。

## 4. 职责分层

```text
用户意图
  ├─ 现在做、单步、已确认 ──────────────→ 直接执行（SendEmail 等）
  ├─ 到点做、单步、已确认 ──────────────→ ScheduledJob（本方案）
  └─ 到点后还要判断/多步/等条件 ────────→ TaskSpine（跨会话目标）
```

| 需求 | 使用 |
|---|---|
| “明天 9 点提醒我开会” | `ScheduledJob(action="remind")` |
| “明天 9 点发这封邮件” | `ScheduledJob(action="send_email")` |
| “每周一早上把周报发我” | `ScheduledJob(action="send_email", repeat="weekly")` |
| “明天 9 点查一下天气” | `ScheduledJob(action="run_tool", tool_name="WebSearch")` |
| “等这份文件出现后，读它并总结” | `TaskSpine`（条件等待 + Agent/工具步骤） |
| “每天检查项目状态，异常时继续处理” | `TaskSpine` + 定时唤醒 |
| “每周一生成周报并发邮件” | P2：`ScheduledJob(run_agent)` 或 `TaskSpine` |

**不要把多步骤任务拆成多个独立闹钟**：那会丢失上下文、审批链和失败重试。
多步骤一律进任务脊柱；简单单步动作才进 `ScheduledJob`。

## 5. 数据模型

在现有 `ScheduleTask` 上扩展字段，保留类名以免大范围改调用方，在产品与
文档层统一称为 **ScheduledJob**：

```python
@dataclass
class ScheduleTask:
    id: str
    trigger_at: str
    content: str                  # 人类可读标题（列表/通知）
    repeat: str = "once"          # once / daily / weekly
    status: str = "pending"       # 见下方状态机
    action: str = "remind"        # remind / send_email / run_tool（P2: run_agent）
    payload: dict = {}            # 动作参数（创建时冻结）
    miss_policy: str = "catchup"  # catchup / run_once / skip（P2: notify）
    permission_scope: dict = {}   # 创建时确认的授权范围，仅供审计
    last_error: str = ""          # 最近一次执行/错过原因
    created_at: str
    note: str
    # 既有提醒升级字段保留
```

兼容规则：

- 旧 `schedule.json` 没有 `action` 时，默认 `action="remind"`；
- 旧任务 `payload={}`，`miss_policy="catchup"`；
- `content` 永远是任务标题，不替代动作参数；
- `payload` 里不得保存凭据；邮件密码仍从 `[email]` 配置读取；
- 单个任务字段损坏时跳过该条，不影响其余任务。

状态机：

```text
pending ──到点──→ running ──成功──→ fired
   │                 └──失败──→ failed
   ├──取消──→ cancelled
   ├──暂停──→ paused ──恢复──→ pending
   └──错过且策略=skip──→ skipped
```

- 一次性任务在回调前进入 `running`，执行成功后由动作执行器 `note_result(ok=True)`
  落为 `fired`，失败落为 `failed`；
- 重复任务触发后仍保持 `pending`，只顺延 `trigger_at` 并记录 `last_error`；
- 进程重启时发现 `running`，说明上次执行中断，落为 `failed` 并提示用户，
  绝不假装成功。

## 6. 动作注册表

`agent/core/daemon/job_actions.py` 是动作白名单与参数校验的**单一事实源**。
新增动作必须同时满足：注册表登记、工具 schema 暴露、执行器实现、测试覆盖。

### 6.1 P1 已支持

| action | payload | 执行器 | 默认 miss_policy | 允许重复 |
|---|---|---|---|---|
| `remind` | `{}` | `ProactiveHub._deliver_reminder` / CLI notify | `catchup` | 是 |
| `send_email` | `to/cc/bcc/subject/body/attachments` | `send_email_now` | `skip`（固定） | 是 |

`send_email` 允许 `daily/weekly`，但创建时权限确认会明确展示重复频率；
每次执行仍按冻结的 payload 发信，不重新拼正文。`miss_policy` 固定 `skip`，
不允许模型改成 `run_once/catchup` 导致“起床邮件”在启动后晚发。

### 6.2 P2 动作

| action | payload | 执行器 | 状态 |
|---|---|---|---|
| `run_tool` | `tool_name/tool_args` | ToolRegistry + ToolOrchestrator | 已支持：只读白名单、创建/执行两次校验、无 UI 的 ASK fail-closed |
| `run_agent` | `goal/steps` | TaskSpine | 已支持：只写 `TaskGoal`，由驱动器后台推进；需 `tasks_enabled=true` |

动作注册表必须是**白名单**；未知 action 在创建时拒绝，而不是到点静默失败。
P2 只开放只读白名单内的 `run_tool`；`run_agent` 只做 TaskSpine 的桥，
不把多步骤/条件等待塞回 `ScheduleTask`，也不在调度器里调 LLM。

## 7. 执行语义

```text
立即执行：
用户明确“现在做” → 权限确认 → 执行 → 记账

定时执行：
用户指定“何时做” → 创建 ScheduledJob（冻结 payload）
  → 到点由 Scheduler 领取
  → 动作执行器执行
  → note_result 写回状态
  → 结果通知/审计
```

- 到点执行**不再调用 LLM**，也不重新解释用户原话；
- 定时执行**不再**进入 30 秒待发窗口；
- 30 秒窗口保留给其他不可逆动作，或用户显式要求的“发送后短暂反悔”；
- Agent 主动起草、用户尚未明确发送的邮件，仍在发送前 ASK；
- 已到点任务不重复 ASK：授权发生在创建时，执行时按冻结范围执行；
- `run_tool` 是唯一例外：执行前必须按冻结参数复验白名单/只读/权限；
  无 UI 时 ASK 直接 fail-closed，记失败并通知，不静默放行；
- `run_tool` 结果只上屏/通知，不朗读长报告；超过 1200 字的结果落盘
  `~/.jarvis/scheduled_results/<id>.txt`，通知附路径；
- `run_agent` 到点只调用 `create_goal` 写任务脊柱，立即返回“已建立目标”；
  目标是否完成由 TaskSpine 的审批/播报链路负责，需 `tasks_enabled=true` 且驱动器在跑；
- 动作执行器必须调用 `note_result` 报告结果，调度器据此维护状态；
- 执行失败只记录并通知，不在调度线程里重试轰炸。

## 8. 生命周期

| 操作 | 工具/入口 | 允许状态 | 行为 |
|---|---|---|---|
| 创建 | `ScheduleJob` | — | 校验 action/payload/时间/重复，权限确认后落盘 |
| 查询 | `ListSchedule` / `/schedule` | 全部 | 展示 action、状态、触发时间、错误、重复 |
| 改期/暂停/恢复/立即执行/取消 | `UpdateSchedule` / `CancelSchedule` / `/schedule` | pending / paused | 同左；`/schedule` 支持任务 ID 前缀 |
| 查看工具结果 | `/schedule result <id>` | 已结束 run_tool | 读取 `~/.jarvis/scheduled_results/<id>.txt` |
| 确认提醒 | `AcknowledgeReminder` | fired | 停止升级重复通知 |

改期与暂停不新建任务，避免用户看到两张相似任务、也避免历史被割裂。

## 9. 错过策略

进程不在线时到点任务无法执行，必须有明确策略：

| miss_policy | 适用 | 行为 |
|---|---|---|
| `catchup` | 提醒 | 启动后 1 小时内补触发；超过 1 小时标记 skipped 并记录原因 |
| `run_once` | `run_tool` / `run_agent` 默认 | 启动后补执行一次 |
| `skip` | 定时邮件固定 | 不补发，标记 skipped 并记录原因 |
| `notify` | 暂缓（§20） | 不执行，只通知“错过了，是否现在执行” |

当前默认：`remind=catchup`，`send_email=skip`（固定），`run_tool/run_agent=run_once`。
定时邮件发晚了通常比不发更糟，不能沿用提醒的一小时补发，也不允许模型
把 `send_email` 改成 `run_once/catchup`；只读工具/Agent 目标补跑一次通常仍有价值。

重复任务错过时不做“逐次补发”：启动后只触发一次，然后直接把下次触发时间
推进到未来，避免进程重启后连续轰炸。

## 10. 并发、持久化与恢复

P1 把调度器从“单进程内存 + 覆盖写”升级为“文件台账 + 原子写 + 跨进程领取”：

- **跨进程锁**：复用 `agent/utils/filelock.py`，锁文件与 `schedule.json` 同目录；
- **领取（claim）**：每次轮询在锁内重新读盘、找出到期任务、写回状态，再在锁外
  执行回调；另一个进程看到状态已变化就不会重复执行；
- **原子落盘**：先写同目录临时文件、`fsync`、再 `os.replace`；
- **不在锁内执行动作**：SMTP、TTS、通知都可能在锁外阻塞，锁只保护状态；
- **坏文件不崩**：JSON 损坏时保留空台账并记录日志，单条任务损坏只跳过该条；
- **中断恢复**：启动时 `running` → `failed`，`last_error` 写明“上次执行中断”；
- **锁超时**：本次轮询跳过，不抢跑；宁可晚一秒，也不重复执行。

CLI 与桌面（serve）是两个进程，可能同时在线。跨进程领取保证同一任务只被
其中一个进程执行；CLI 也会按 action 执行定时邮件，而不是把邮件当提醒播报。

## 11. 可观测性

- `ListSchedule` / `/schedule` 展示：action、状态、触发时间、重复、最近错误、任务 ID；
- 每次执行结果通过现有通知链路回推：
  - 桌面：`proactive_notify(kind="scheduled_job")`；
  - CLI：终端播报；
- `run_tool` 完整结果落盘 `~/.jarvis/scheduled_results/<id>.txt`，`/schedule result <id>` 查看；
- `run_agent` 建目标后由 TaskSpine 自己的“目标推进/卡住”播报链路回报，不重复发一条
  “已完成”；
- 执行失败与错过原因写入 `last_error`，不把失败伪装成 fired；
- 调度器日志记录领取、执行、失败与锁超时；
- 任务状态不依赖内存：重启后从 `schedule.json` 恢复。

## 12. 安全与权限

- **创建时确认**：`ScheduleJob` 的 `check_permissions` 展示 action、目标、时间、
  重复频率与内容预览；用户确认后才落盘。
- **执行时不再向用户重复询问邮件**：创建时的确认已经覆盖发送授权。
- **高风险动作例外**：`run_tool` 执行前按冻结参数复验白名单/只读/权限；
  无 UI 的 ASK 记失败并通知，不静默执行。`run_agent` 在创建与执行时复验
  `tasks_enabled` 与驱动器是否在跑；目标推进由 TaskSpine 的审批/权限链路负责。
- **凭据不入 payload**：SMTP 密码/授权码仍只从 settings/keyring 读取；
  注册表拒绝包含 password/secret/token/auth 等键的 payload。
- **动作白名单**：未知 action 创建时拒绝；旧任务中的未知 action 到点记失败并通知。
- **任务文件损坏不崩**：单条任务解析失败跳过，其余任务继续。
- **执行失败**：记录 `last_error`，通知用户；不静默重试。

## 13. 代码落点

### P0（已完成）

| 文件 | 改动 |
|---|---|
| `agent/core/daemon/scheduler.py` | `ScheduleTask` 增加 action/payload/miss_policy/permission_scope/last_error；兼容旧 JSON；`add_task` 接受动作参数；`note_result` 记录结果 |
| `agent/serve/hub.py` | `_on_fire` 按 action 分派；`send_email` 用工作线程执行 SMTP；结果回推通知 |
| `agent/tools/extensions/schedule_tool.py` | 保留 `ScheduleReminder`；新增 `ScheduleJob`；List/Cancel 展示 action 与状态 |
| `agent/tools/extensions/email_tool.py` | 立即发送不再声明为 `is_irreversible`；定时发送由 ScheduledJob 承载 |

### P1（已完成）

| 文件 | 改动 |
|---|---|
| `agent/core/daemon/job_actions.py` | 新增动作白名单、默认策略、payload 校验与动作标签 |
| `agent/core/daemon/scheduler.py` | 生命周期（改期/暂停/恢复/立即执行）、原子落盘、跨进程领取、running 恢复、重复任务顺延到未来 |
| `agent/tools/extensions/schedule_tool.py` | `ScheduleJob` 复用注册表；新增 `UpdateSchedule`；List/Cancel 展示新状态 |
| `agent/core/daemon/cli_reminder.py` | 按 action 分派：提醒播报、邮件执行、未知动作记失败 |
| `agent/serve/hub.py` | 使用动作常量；提醒送达后回报执行结果 |
| `tests/daemon/test_scheduler.py` | 生命周期、领取、原子写、恢复、错过策略 |
| `tests/tools/test_schedule_tool.py` | ScheduleJob/UpdateSchedule 校验与落盘 |
| `tests/test_cli_reminder.py` | CLI 邮件分派与未知动作 |

### P2-a（已完成：run_tool）

| 文件 | 改动 |
|---|---|
| `agent/core/daemon/job_actions.py` | `run_tool` 动作、只读白名单、递归凭据拦截、创建/执行校验、执行入口 |
| `agent/core/daemon/job_worker.py` | 新增 Hub/CLI 共用的工作线程执行器（邮件/工具 + 结果通知） |
| `agent/serve/hub.py` | 改为 `ScheduledJobWorker`；新增 `attach_tool_registry`；支持 `run_tool` 分派 |
| `agent/serve/app.py` / `agent/resident/app.py` | registry_hook 时把引擎工具表挂给 hub |
| `agent/resident/proactive_host.py` | 转发 `attach_tool_registry` |
| `agent/core/daemon/cli_reminder.py` | 复用 `ScheduledJobWorker`，记录 registry 供 run_tool 使用 |
| `agent/tools/extensions/schedule_tool.py` | `ScheduleJob` 支持 `run_tool`；创建时带 registry 校验 |
| `agent/prompts/text_blocks.py` | 系统提示增加 run_tool 与只读白名单说明 |
| `tests/daemon/test_run_tool_action.py` | 白名单、凭据、只读属性、执行入口 |
| `tests/daemon/test_job_worker.py` | 邮件/工具成功、失败、缺配置/注册表 |

### P2-b（已完成：run_agent / /schedule / 结果落盘）

| 文件 | 改动 |
|---|---|
| `agent/core/daemon/job_actions.py` | `run_agent` 动作、目标/步骤校验、`execute_run_agent`；send_email 固定 skip |
| `agent/core/daemon/job_worker.py` | run_agent 分派；run_tool 完整结果落盘与读取 |
| `agent/core/daemon/job_format.py` | 新增任务列表共用渲染（工具与 /schedule 共用） |
| `agent/commands/handlers/schedule_commands.py` | 新增 `/schedule` 命令处理器 |
| `agent/commands/router.py`、`agent/main.py` | 路由注册与 Scheduler 注入 |
| `agent/serve/engine/slash_bridge.py`、`agent/serve/app.py` | 桌面斜杠透传 `/schedule` |
| `agent/tools/extensions/schedule_tool.py` | `ScheduleJob` 支持 `run_agent`；创建期预检 tasks_enabled |
| `agent/prompts/text_blocks.py` | 系统提示补 run_agent / send_email 固定 skip |
| `tests/daemon/test_run_agent_action.py` | 目标校验、任务脊柱未启用/驱动器未运行、create_goal 桥接 |
| `tests/commands/test_schedule_command.py` | 列表/生命周期/结果/路由 |

### P2（剩余，暂缓）

- `notify` 错过策略与统一重试；
- 时区/DST 测试与审计导出；
- **jarvis-desktop「定时任务」面板：暂缓，见 §19**。

## 14. 测试矩阵

### 模型与持久化

- 旧 `schedule.json` 无 action → 默认 remind；
- action/payload/miss_policy 往返 JSON；
- 单条损坏任务不影响其余任务；
- 写盘过程不留下临时文件，目标文件始终是完整 JSON。

### 调度器

- `add_task` 拒绝未知 action / 非法 repeat / 非法 miss_policy；
- `send_email` 默认且固定 `skip`，显式传 `run_once/catchup` 创建时拒绝；
- once/daily/weekly 的下次触发时间正确；错过多天的 daily 只触发一次并顺延到未来；
- 两个 Scheduler 实例共享同一文件时，同一任务只被领取一次；
- 领取后 once=running，成功=fired，失败=failed；
- 重启发现 running → failed；
- 错过的 remind 按 catchup，错过的 email 按 skip；
- 改期/暂停/恢复/立即执行/取消的状态迁移正确；
- 执行失败写 `last_error`，不崩调度线程。

### 动作

- remind 走原有 ProactiveHub 播报，并回报结果；
- send_email 调用 `send_email_now`，参数冻结，失败回执；
- run_tool 只接受只读白名单；创建与执行两次校验；非只读/破坏性/凭据参数拒绝；
- run_tool 执行走 ToolOrchestrator，无 UI 的 ASK fail-closed；结果不朗读；
- run_tool 结果超过 1200 字时落盘并在通知附路径，`/schedule result` 可读；
- run_agent 只写 TaskGoal，不调 LLM；tasks_enabled=false 或驱动器未运行时明确失败；
- `/schedule` 支持 list/pause/resume/reschedule/run/cancel/result 与 ID 前缀；
- 未知 action 创建时拒绝，加载到的未知 action 到点记失败；
- 定时邮件不进入 30 秒 hold；
- 立即邮件在权限确认后立即发送。

### 工具

- `ScheduleReminder` 兼容旧行为；
- `ScheduleJob` 的 remind/email/run_tool/run_agent 四种 action；
- `UpdateSchedule` 的改期/暂停/恢复/立即执行；
- List/Cancel 展示和操作新字段；
- `/schedule` 路由注册与列表/生命周期/结果查看；
- 非法时间/过去时间/非法 action/非法 payload 拒绝。

## 15. 验收标准

- 用户说“明天 9 点发这封邮件” → 创建任务，列表可见，到点发送；
- 用户说“现在发” → 权限确认后立即发送，无 30 秒等待；
- 用户说“把明天 9 点那封改到 10 点” → 同一任务 ID 改期成功；
- 用户说“明天 9 点查一下天气” → run_tool 创建成功，到点执行并通知；
- run_tool 白名单外/非只读/带凭据参数 → 创建时拒绝；执行前权限失效 → 记失败并通知；
- 用户说“明天 9 点帮我整理邮件并列出待办” → run_agent 建 TaskSpine 目标（需 tasks_enabled）；
- 用户敲 `/schedule` → 直接看到任务列表，能暂停/恢复/改期/立即执行/取消；
- run_tool 结果过长时通知附落盘路径，`/schedule result <id>` 能看全文；
- 任务到点前可暂停/恢复/取消；
- 进程不在线导致错过时，邮件不晚发；提醒按 catchup；
- CLI 与桌面同时在线时，同一任务只执行一次；
- 进程在任务执行中断后重启，任务显示 failed 而不是 fired；
- 任务失败有明确错误与通知；
- 调度线程不因单任务失败退出；
- 旧 `schedule.json` 任务继续工作；
- 只开放只读白名单 `run_tool` 与任务脊柱桥 `run_agent`，不开放任意工具/任意 Agent。

## 16. 风险与回滚

| 风险 | 处理 |
|---|---|
| 定时邮件发晚 | 固定 skip，不补发；通知用户 |
| 创建时授权、执行时配置变化 | 执行前读取最新配置；认证失败记 last_error，不重试狂发 |
| 跨进程锁超时 | 本次轮询跳过，下一秒重试；绝不无锁执行 |
| 原子写失败 | 保留旧文件，记录日志；下次轮询重试 |
| 任务文件损坏 | 单条跳过，保留其余任务 |
| 用户把多步骤任务拆成多个闹钟 | 文档与工具描述明确引导 TaskSpine |
| 立即邮件去掉 30 秒窗口后误发 | 保留发送前 ASK；用户确认即视为授权 |
| 迁移破坏旧提醒 | from_dict 默认 action=remind；保留旧测试 |

回滚：

- `ScheduleTask` 新字段均有默认值，旧代码可继续读；
- 出问题可暂时把所有 action 强制回 `remind`；
- 跨进程领取可退回单进程轮询（保留原子写即可）；
- 邮件 30 秒窗口可通过配置恢复为其他不可逆动作使用，不作为邮件默认值。

## 17. 实施顺序

1. **P0（已完成）**：模型字段 + Hub 分派 + ScheduleJob + 邮件立即/定时分离；
2. **P1-a（已完成）**：动作注册表与参数校验；
3. **P1-b（已完成）**：调度器生命周期与原子落盘；
4. **P1-c（已完成）**：跨进程领取与 running 恢复；
5. **P1-d（已完成）**：UpdateSchedule 工具与 CLI 动作分派；
6. **P1-e（已完成）**：测试、文档、回归（`pytest tests/ -k "not test_start_background_check_editable_does_not_push_update"`
   → 5949 passed, 3 skipped（`test_update` 为既有环境问题，与本次改动无关）；
7. **P2-a（已完成）**：run_tool 只读白名单、创建/执行两次校验、ScheduledJobWorker；
8. **P2-b（已完成）**：run_agent 桥接任务脊柱、`/schedule` 命令、run_tool 结果落盘、
   定时邮件固定 skip；
9. **P2-c（暂缓）**：`notify` 错过策略、时区/DST、审计导出（§20）；
10. **P3（暂缓）**：jarvis-desktop 定时任务面板（§19）。

## 18. 明确不做什么

- 不把“定时任务”做成邮件专属；
- 不把 30 秒 hold 当成调度器；
- 不让简单提醒为了执行而调用 LLM；
- 不让 `run_tool` 在没有权限复验的情况下到点执行；
- 不把多步骤目标塞进 `ScheduleTask`；
- 不把 `ScheduleTask` 做成完整 cron。

## 19. 暂缓项：jarvis-desktop 定时任务面板

> **状态：暂缓（2026-12-14 决定）。用户明确要求先不做 jarvis-desktop，后续再做。**

本轮只完成后端/CLI 的通用定时执行层（P0/P1/P2-a/P2-b），不修改 jarvis-desktop 仓库，
也不在桌面壳新增「定时任务」面板。当前用户通过对话（`ListSchedule` /
`UpdateSchedule` / `CancelSchedule`）与 `/schedule` 命令管理任务。

后续接入时再做：

- serve 侧 `schedule.list` / `schedule.update` / `schedule.cancel` RPC；
- desktop 右栏「定时任务」面板：列表、状态、改期/暂停/恢复/取消
  （对应后端已有 `UpdateSchedule` 能力）；
- 桌面壳只渲染 `kind=scheduled_job` 通知，不依赖新面板即可先跑通。

前置条件：

- 后端任务模型/状态机稳定；
- `/schedule` 命令已就位，serve 侧 RPC 契约待定；
- 不阻塞当前后端与 CLI 的交付。

## 20. 暂缓项：notify、时区/DST 与审计导出

> **状态：暂缓（2026-12-14 决定）。收益低于当前复杂度，等有真实需求再做。**

- `notify` 错过策略：需要在 Scheduler 增加 `on_missed` 回调并接入 Hub/CLI 通知链；
  当前 `catchup / run_once / skip` 已覆盖提醒、邮件、只读工具、Agent 目标的主要场景，
  `notify` 使用频率低。
- 时区/DST：当前 `trigger_at` 按本机本地时间解释；单机单用户场景下收益有限，
  等有跨时区/夏令时需求再补测试与配置。
- 审计导出：现有日志与副作用账本可查；导出功能随桌面面板或运维需求一起做。
