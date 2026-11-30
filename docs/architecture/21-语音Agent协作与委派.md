# 21 - 语音 Agent 协作与委派

> 状态：当前架构（2026-11-30） ｜ 作者：aceFelix
>
> 本文描述 `/talk` 星期五（L0）与后台贾维斯（L1）、子 Agent（L2）之间的协作架构。
> 设计来源：[talk-friday-jarvis-p1.md](../plans/voice/talk-friday-jarvis-p1.md)、
> [talk-friday-jarvis-collaboration.md](../plans/voice/talk-friday-jarvis-collaboration.md)、
> [talk-capability-routing.md](../plans/voice/talk-capability-routing.md)、
> [talk-collab-cockpit.md](../plans/voice/talk-collab-cockpit.md)。

## 一、解决什么问题

`/talk` 是低延迟实时语音前台，不适合把完整工具表、文件操作、浏览器、MCP 和长任务都塞进实时会话。但用户希望“对星期五说一句话，就能让整个贾维斯把事办了”。

因此采用 **L0 轻前台 + L1 全能力后台 + L2 叶子并行** 的三层结构：

```text
L0 星期五（实时语音，唯一对外发声者）
  ├─ 4 个直带工具：时间 / 打开网址 / 列目录 / 结束对话
  └─ delegate_task（可选）
        │  任务描述 + 最近 3 轮上下文快照
        ▼
L1 贾维斯（DelegateRunner，主 Agent 级 QueryLoop）
  ├─ 全量 ToolRegistry：默认 + MCP + 宿主 + Agent/Team/Task
  ├─ 完整权限管线、沙箱、副作用账本、任务脊柱
  ├─ PermissionBroker：ASK 转成语音二次确认
  └─ Agent → L2 子 Agent（并行、叶子、默认上限 3）
        │  高层事件 + 最终摘要
        ▼
L0 idle 窗口注入结果 → 星期五单音色播报
```

### 硬边界

- **L0 不做自由委派闲聊**：只开放授权、澄清、任务提交、结果接收；
- **L1 必须是主 Agent 级 QueryLoop**：不能使用会阉割工具集的 `SubagentRunner` / `TeammateRunner`；
- **L2 是叶子**：禁止再派生，防止递归与成本失控；
- **单飞**：同一时刻只允许一个 L1 任务；L1 内部可并行多个 L2；
- **取消级联**：退下 / ESC / 超时 → L1 abort → L2 取消；
- **默认关闭**：`delegate_enabled=false` 时 `/talk` 行为与未启用委派时完全一致。

## 二、进程与线程拓扑

整套协作位于**同一个 Python 进程**内，但使用独立的线程与事件循环：

| 执行体 | 线程 / 循环 | 职责 |
|---|---|---|
| `RealtimeEngine` | 实时语音事件循环 | WebSocket、音频、VAD、工具调用、结果注入 |
| `DelegateRunner` | 独立 daemon 线程 + 独立 asyncio loop | 运行 L1 QueryLoop，不阻塞音频线程 |
| L1 `QueryLoop` | L1 worker loop | ReAct 循环、工具编排、权限与上下文管理 |
| L2 `SubagentTool` | L1 loop 内的 asyncio 任务 | 并行子任务，叶子执行 |
| `PermissionBroker` | 工作线程阻塞 + 实时线程喂转写 | 跨线程审批桥 |
| `SessionEventStore` | `threading.Lock` | L0/L1 共享 append-only 事件流 |
| `CollabCockpitWindow` | 独立 Tk 线程 | 只读可视化，不参与控制 |

关键约束：

- L1 provider 通常在 worker 线程内重建，避免复用绑定主事件循环的 HTTP client；
- MCP session 仍由主事件循环持有，调用时通过 owner-loop 桥接；
- 工具线程不能直接写 WebSocket，必须把结果放进注入队列；
- Tk 只在驾驶舱线程运行，其他线程只投事件。

## 三、核心模块

| 模块 | 职责 |
|---|---|
| [talk/realtime_tools.py](../../agent/talk/realtime_tools.py) | 4 个直带工具、`delegate_task` schema、工具执行分派 |
| [talk/capabilities.py](../../agent/talk/capabilities.py) | `CapabilityRouter`：direct / delegate / ask 高置信度路由 |
| [talk/delegate.py](../../agent/talk/delegate.py) | `DelegateConfig`、`DelegateRunner`、`PermissionBroker`、`_DelegateUI` |
| [talk/collab_store.py](../../agent/talk/collab_store.py) | `SessionEvent` / `SessionEventStore` 协作事件协议 |
| [talk/realtime_engine.py](../../agent/talk/realtime_engine.py) | 注入队列、委派执行器挂载、取消传播、语音状态事件 |
| [talk/realtime_recv.py](../../agent/talk/realtime_recv.py) | 转写喂给权限桥、`response.done` 释放注入锁 |
| [talk/realtime_talk.py](../../agent/talk/realtime_talk.py) | 终端装配：provider/registry/settings 注入、驾驶舱创建与回收 |
| [serve/engine/engine_talk.py](../../agent/serve/engine/engine_talk.py) | 桌面/serve 路径装配，复用主会话 provider/registry |
| [ui/cockpit_collab.py](../../agent/ui/cockpit_collab.py) | 荧光橙协作驾驶舱：ViewModel + Tk Window |
| [core/extensions/mcp_client.py](../../agent/core/extensions/mcp_client.py) | MCP owner loop 记录与跨事件循环调用桥 |

## 四、能力路由：直带还是委派

`CapabilityRouter` 把“该不该交给贾维斯”从模型软约束提升为确定性守卫：

| 输入 | 决策 | 原因 |
|---|---|---|
| 时间 / 日期 / 星期 | `direct` → `get_current_time` | 一次调用、低延迟 |
| 打开明确 URL / 站点 | `direct` → `open_url` | 一次调用、低延迟 |
| 当前目录 / 列出文件 | `direct` → `list_directory` | 只读、工作区内 |
| 包含“并且 / 然后 / 搜索 / 修改 / 删除 / 运行 / 部署”等 | `delegate` | 多步或写操作 |
| 打开网站但没给网址 | `ask` | 不猜参数 |
| 未登记能力 | `delegate` | L1 全能力处理 |
| 空任务 | `ask` | 无有效目标 |

路由只做**高置信度拦截**，不替模型补参数、不把自然语言解析成完整执行计划。

## 五、L1 委派执行器

### 5.1 接收任务

`DelegateRunner.delegate(task)`：

1. 检查 `delegate_enabled`；
2. 拒绝空任务；
3. 用锁保证单飞，忙时返回 `busy`；
4. 生成 `task_id`；
5. 读取最近 3 轮用户请求作为上下文快照；
6. 写 `task(submitted)` 事件；
7. 启动 daemon 线程，立即返回 `accepted`。

### 5.2 构建 L1

L1 与文本模式贾维斯同源：

- 使用宿主注入的完整 `ToolRegistry`；
- 加载同一份 `permissions.yaml`；
- 使用同一个 `Settings` 与权限模式；
- 重新构建包含画像、长期记忆、能力段的 system prompt；
- 设置 `max_iterations=25`；
- `ctx.extra` 注入 `task_id`、`delegate=True`、`max_l2_agents`。

如果启动目录与工作目录不同，system prompt 会同时说明两者，避免“当前目录”答错。

### 5.3 执行与结果

- `asyncio.wait_for(qloop.run(...), timeout=delegate_timeout_s)`；
- 成功：取最后一条 assistant 文本，截断到 `summary_chars`；
- 超时：返回“任务超时，已停止”；
- 取消：不产出 completed 结果，避免退出后突然播报；
- 失败：转成语音可读的失败摘要；
- 事件流只保留任务状态与最终摘要，当前不持久化完整中间输出。

### 5.4 L2 预算

`SubagentTool` 从 `ctx.extra["max_l2_agents"]` 读取上限：

- 默认 3；
- 派发前检查 `used + count <= limit`；
- 超限直接拒绝；
- `finally` 释放计数；
- L2 不允许再派生。

## 六、权限二次确认桥

L1 工具触发 ASK 时，`_DelegateUI.ask_user()` 调用 `PermissionBroker.request()`：

```text
L1 工作线程                实时引擎线程              用户
    │ request(action)          │                       │
    │─────────────────────────>│ 注入“需要确认…”       │
    │                          │──────────────────────>│
    │                          │<──────────────────────│ “可以/不可以”
    │                          │ feed_user_text()      │
    │<─────────────────────────│ 一次性 token / 拒绝    │
    │ 继续或终止                │                       │
```

安全语义：

- token 绑定 `request_id + task_id + action_hash + expires`；
- TTL 默认 60 秒；
- 明确同意才放行；
- 拒绝、模糊回答、超时、取消全部按拒绝；
- 不改变原权限管线：DENY 不会被语音确认覆盖；
- 审批事件写入统一事件流，驾驶舱可显示待确认动作。

## 七、协作事件流

`SessionEventStore` 是进程内 append-only 事件存储：

```python
SessionEvent(
    seq=1,
    ts=...,
    task_id="...",
    source="jarvis" | "voice" | "system",
    type="task" | "progress" | "permission_request" | "artifact" | "cancel" | ...,
    payload={...},
    visibility="voice" | "worker" | "all",
)
```

约束：

- `seq` 从 1 开始单调递增；
- 事件不可变，返回副本；
- 支持按 `task_id`、`after_seq`、`visibility` 过滤；
- 进程退出即丢弃，不落盘；
- 驾驶舱、日志、权限桥共用这一份事件，避免各写一套状态。

## 八、结果注入与播报

L1 完成后不能直接写 WebSocket，而是调用 `on_inject("后台任务已完成：...")`：

1. 文本进入线程安全注入队列；
2. 注入 watcher 等待会话 idle；
3. 无活跃响应、无用户说话、无 AI 说话时才取队头；
4. 以 user 消息承载“摘要 + 播报指令”；
5. 触发 `response.create`；
6. 星期五用单音色播报；
7. 注入锁默认 15 秒未释放则自动复位，避免异常状态永久阻塞后续注入；
8. 会话结束时丢弃队列，不再补播。

`response.done` 会释放注入锁，保证下一次注入不会与上一轮重叠。

## 九、协作驾驶舱

`CollabCockpitWindow` 是独立 Tk 窗口，只读展示 L0/L1/L2 协作：

- 荧光橙主题（`THEME_COLLAB`）；
- 默认位于屏幕左侧，旧版本右半屏位置会自动迁回；
- 展示协作链、任务状态、时间线、工具执行、权限确认、结果、指标、语音状态、原始事件；
- `CollabViewModel` 是纯 Python 模型，不依赖 Tk，可单测；
- Tk 线程独占，其他线程只投队列；
- 密钥形态文本自动脱敏；
- 窗口故障不影响语音主流程。

## 十、MCP 跨事件循环桥

L1 在独立事件循环运行，但 MCP session 在主事件循环建立。直接跨 loop 调用 anyio 流会挂起，实机曾表现为“天气查询从 200ms 变成 120s”。

`MCPClient` 现在记录 `_owner_loop`：

```python
if current_loop is not owner_loop:
    future = asyncio.run_coroutine_threadsafe(
        self._call_tool_on_owner(server, tool, args), owner_loop
    )
    return await asyncio.wrap_future(future)
return await self._call_tool_on_owner(...)
```

边界：

- owner loop 已停止 → 明确报错，不静默重连；
- 熔断器仍在 owner loop 上统一维护；
- 该机制适用于所有由 L1 调用的 MCP 工具。

## 十一、配置

| 配置 | 默认 | 含义 |
|---|---:|---|
| `realtime_delegate_enabled` | `false` | 是否注册 `delegate_task` |
| `realtime_delegate_timeout_s` | `120` | 单次 L1 总时限 |
| `realtime_delegate_max_l2_agents` | `3` | L2 并行上限 |
| `realtime_delegate_summary_chars` | `400` | 回传语音摘要上限；完整中间输出当前不落盘 |
| `realtime_delegate_permission_ttl_s` | `60` | 语音审批 token TTL |

`realtime_tools_mode` 已废弃，仅为兼容旧配置保留；运行时固定 `builtin`。

## 十二、失败与降级

| 场景 | 行为 |
|---|---|
| provider / registry 未就绪 | 不启用委派，L0 继续直带工具 |
| 第二个任务到达 | 返回 `busy`，不排队、不抢占 |
| L1 超时 | 停止任务，播报超时摘要 |
| 用户退下 / ESC | 取消 L1 与全部 L2，不再播报完成 |
| 权限桥超时 / 模糊回答 | 拒绝 |
| MCP owner loop 停止 | 明确失败，不假装成功 |
| 结果注入锁 15 秒未释放 | 自动复位，后续注入继续；会话结束则丢弃队列 |
| 驾驶舱创建失败 | 静默降级，不影响语音 |

## 十三、安全边界

- L0 直带工具只做只读信息查询与打开 URL，不经 ToolRegistry；
- L1 走完整权限、沙箱、审计、副作用账本；
- 语音确认只能放宽 ASK，不能覆盖 DENY；
- L2 叶子 + 数量硬门，禁止无限递归；
- 单飞 + 超时 + 取消级联，避免后台失控；
- 事件流与驾驶舱不记录密钥明文；
- 默认关闭，必须用户显式开启。

## 十四、测试与验收

| 测试 | 覆盖 |
|---|---|
| `tests/talk/test_permission_broker.py` | 同意 / 拒绝 / 超时 / token |
| `tests/talk/test_delegate_runner.py` | 单飞、超时、取消、摘要、L2 上限 |
| `tests/talk/test_collab_store.py` | seq、过滤、visibility、线程安全 |
| `tests/talk/test_result_injection.py` | idle 注入、active/speaking 门控、重复注入 |
| `tests/talk/test_subagent_budget.py` | L2 预算硬门 |
| `tests/core/test_mcp_cross_loop.py` | MCP 调用回到 owner loop |
| `tests/talk/test_capability_router.py` | direct / delegate / ask 路由 |
| `tests/ui/test_cockpit_collab_model.py` | ViewModel 折叠与状态展示 |

## 十五、已知限制

- 事件流只在内存中，进程重启不重放；
- L1 完整中间输出当前不持久化，只保留最终摘要与工具预览；
- L1 与 L0 共享同一进程，L1 崩溃会影响宿主进程（线程异常被转成失败摘要）；
- 最近上下文只取 3 轮，不是完整对话历史；
- 结果注入依赖实时服务端接受 user 消息 + `response.create`；
- 语音确认是自然语言判定，不是严格意图分类；
- 当前只支持 DashScope 实时语音协议。

## 十六、相关文档

- [06-语音系统](06-语音系统.md)
- [11-多Agent协作](11-多Agent协作.md)
- [04-权限系统](04-权限系统.md)
- [07-UI层](07-UI层.md)
- [10-扩展生态](10-扩展生态.md)
- [18-W3兑现层](18-W3兑现层.md)
