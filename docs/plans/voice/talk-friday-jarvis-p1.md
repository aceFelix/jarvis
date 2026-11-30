# P1：星期五 × 贾维斯稳定联动（实施文档）

> 状态：**已实现并随 v2.6.4 发布；终端/桌面全自动回归通过，真机体验待人工验收**（2026-11-30）　作者：aceFelix
> 上位方案：[talk-friday-jarvis-collaboration.md](talk-friday-jarvis-collaboration.md)
> 默认档位：**A 单音色 + S2 快照/高层事件 + 4B 语音确认 + 5A 同进程线程**

## 1. 范围

实现“退下/普通对话不受影响，复杂任务可委派”的稳定版本：

- `delegate_task` 工具：星期五只拿一个 schema；
- L1 贾维斯：主 Agent 级 QueryLoop，全量注册表（默认 + MCP + 宿主 + `Agent/Team/Task`）；
- L2 子 Agent：通过 `Agent` 工具并行派生，叶子、3~5 个上限；
- S2 共享事件流：`task/progress/permission/artifact/cancel`；
- 权限二次确认桥：`permission_request → 星期五问用户 → 一次性 token → 继续/拒绝`；
- 结果注入：等 idle 后用 user 消息承载摘要与播报指令，再触发 `response.create`，星期五单音色播报；
- 取消：退下/ESC/超时级联到 L1/L2；
- `delegate_enabled=false` 时行为与当前完全一致。

不做：双音色（P2）、A2A 跨进程（P3）、自由聊天。

## 2. 新增/修改文件

| 文件 | 类型 | 职责 |
|---|---|---|
| `agent/talk/collab_store.py` | 新增 | `SessionEvent`、`SessionEventStore`（append-only、seq、任务过滤） |
| `agent/talk/delegate.py` | 新增 | `DelegateConfig`、`DelegateRunner`、`PermissionBroker`、结果摘要 |
| `agent/talk/realtime_tools.py` | 修改 | `DELEGATE_TOOL` schema；`execute_tool` 增加 `delegate_runner` 分派 |
| `agent/talk/realtime_engine.py` | 修改 | 注入队列、`queue_system_injection`、`set_delegate_runner`、取消传播 |
| `agent/talk/realtime_recv.py` | 修改 | 用户转写喂给 `PermissionBroker`；`response.done` 后触发注入 |
| `agent/talk/realtime_talk.py` | 修改 | 组装 DelegateRunner；按开关注册 `delegate_task` |
| `agent/serve/engine/engine_talk.py` | 修改 | 桌面路径透传 settings/provider/registry |
| `agent/voice/repl_adapter.py` 或 `voice_commands.py` | 修改 | 终端路径透传 settings/provider/registry |
| `agent/config/settings.py` + `settings_domains.py` + `catalog.py` | 修改 | `[realtime_talk]` 新字段 |
| `configs/settings.example.toml` 两份 | 修改 | 示例与说明 |
| `tests/talk/test_collab_store.py` | 新增 | 事件 append/seq/过滤 |
| `tests/talk/test_delegate_runner.py` | 新增 | 单飞、超时、取消、摘要、L2 上限 |
| `tests/talk/test_permission_broker.py` | 新增 | 同意/拒绝/超时/token 校验 |
| `tests/talk/test_result_injection.py` | 新增 | idle 注入、active/speaking 门控、重复注入 |
| `tests/talk/test_talk_delegate_tool.py` | 新增 | 工具 schema、busy、accepted |

## 3. 核心接口

```python
# agent/talk/collab_store.py
@dataclass(frozen=True)
class SessionEvent:
    seq: int
    ts: float
    task_id: str | None
    source: str          # user | friday | jarvis | subagent | system
    type: str            # transcript | task | progress | permission | artifact | cancel
    payload: dict[str, Any]
    visibility: str      # voice | worker | all

class SessionEventStore:
    def append(self, *, source, type, payload, task_id=None, visibility="all") -> SessionEvent: ...
    def snapshot(self, *, task_id=None, limit=20) -> list[SessionEvent]: ...
    def events(self, *, task_id=None, after_seq=0) -> list[SessionEvent]: ...
```

```python
# agent/talk/delegate.py
@dataclass
class DelegateConfig:
    enabled: bool = False
    timeout_s: float = 120.0
    max_l2_agents: int = 3
    summary_chars: int = 400
    permission_ttl_s: float = 60.0

class PermissionBroker:
    def request(self, *, task_id: str, action: str, scope: str, risk: str) -> bool: ...
    def feed_user_text(self, text: str) -> bool: ...   # 返回是否命中当前请求
    def cancel_all(self) -> None: ...

class DelegateRunner:
    def __init__(self, *, provider, registry, workdir, settings,
                 on_inject: Callable[[str], None],
                 on_event: Callable[[SessionEvent], None] | None = None,
                 ui_factory=None): ...
    @property
    def busy(self) -> bool: ...
    async def delegate(self, task: str) -> dict[str, Any]: ...
    def cancel(self, reason: str = "user") -> None: ...
```

`execute_tool(..., delegate_runner=None)`：

- `delegate_task` 未启用/未注入 → `{"error": "委派未启用"}`；
- busy → `{"result": "busy", "message": "...不要重复委派..."}`；
- 接受 → `{"result": "accepted", "message": "完成后会自动播报..."}`；`task_id` 只留在
  内部事件流，不返回给实时模型（防轮询，2026-11-29）。

## 4. 执行流

```text
delegate_task(task)
  → runner 单飞检查
  → 创建 task_id，写 SessionEvent(task, submitted)
  → 启动后台线程（独立 asyncio loop；provider 在 worker 内重建，避免跨 loop）
       → QueryLoop(system=贾维斯提示词, registry=全量, orchestrator=正常权限)
       → 工具 ask 级 → PermissionBroker.request(...)
            → engine.queue_system_injection("需要确认：...")
            → 用户说“可以/不可以” → broker.feed_user_text
            → 一次性 token 校验 → ask_user 返回 y/n
       → Agent 工具 → L2 子 Agent（并行，叶子）
       → 完成/失败/取消 → 写 artifact 事件
  → engine.queue_system_injection("后台任务完成：<摘要>")
  → 等 idle → conversation.item.create(role=user, 摘要与播报指令) + response.create
  → 星期五单音色播报；完整结果落日志
```

## 5. 权限桥细节

- `permission_request` 必须包含：`request_id`、`task_id`、动作摘要、作用范围、风险、TTL；
- 星期五的提问必须复述动作与范围，例如“允许我修改 `agent/voice/voice_barge.py` 吗？”；
- 用户明确说“可以/允许/同意/好” → allow；明确说“不行/不要/拒绝/别” → deny；
  模糊回答视为未确认，继续等待；TTL 到期 deny；
- 一次性 token = HMAC(request_id + task_id + action_hash + expires_at, 进程内随机密钥)；
- token 只在本任务、本请求内有效；模型说“用户同意”不生成 token；
- `deny` 级规则直接拒绝，不进入语音确认。

## 6. 注入门控

`RealtimeEngine` 新增：

```python
def queue_system_injection(self, text: str, *, task_id: str | None = None) -> None: ...
```

- 内部维护 `_injection_queue`（线程安全）与 `_injection_active`；
- 每 200ms 的 watcher 检查：`not self._response_active and not self._user_speaking_server
  and not self._ai_speaking` 才发送；
- 发送：`conversation.item.create(role=user, content=[{"type":"input_text","text":"请用一句口语播报/确认：..."}])`
  → `response.create(modalities=["audio","text"])`；
  **不能只发 system item**（P0 实测：`conversation has no messages or no user message`）；
- 发送后 15s 未收到 `response.done` → 放弃本轮注入并记录，不重试；
- 结果注入文本只含摘要，不塞完整报告；
- 用户说话/响应中一律排队，不抢麦。

## 7. 配置

```toml
[realtime_talk]
delegate_enabled = false
delegate_timeout_s = 120
delegate_max_l2_agents = 3
delegate_summary_chars = 400
delegate_permission_ttl_s = 60
```

首版上下文固定 S2、可听固定单音色，不单独开配置项；P2 再做双音色开关。

Settings 字段：`realtime_delegate_enabled` 等；`settings_domains.py` 的 `[realtime_talk]`
映射同步；`settings.example.toml` 与 `config-docs/voice-setup.md` 同步。

L2 预算在 `SubagentTool.call` 里按 `ctx.extra["max_l2_agents"]` 硬门拦截；文本模式不设置该键，
行为不变。

## 8. 测试计划

| 用例 | 断言 |
|---|---|
| 工具 schema | `delegate_task` 只有 `task` 一个必填参数 |
| 未启用 | 调用返回 `委派未启用`，不创建后台任务 |
| 单飞 | 第二次调用返回 `busy`；完成后可再次调用 |
| 摘要 | 超长结果截断到 `summary_chars`，完整结果落日志 |
| 取消 | `cancel()` 置 abort；L1/L2 停止；后续事件标记 canceled |
| 权限 | 同意→执行；拒绝→不执行；超时→deny；token 篡改→deny |
| 注入 | idle 发送；active/speaking 排队；15s 超时放弃；不重复 |
| 回归 | `delegate_enabled=false` 全量 pytest 通过；`/talk` 行为不变 |
| 真机 | `/talk` 说复杂任务 → 回执 → 完成后播报；说退下 → 取消 |

## 9. 验收与回滚

- 终端 `/talk`：报时直答不触发委派；复杂任务回执、完成播报、权限确认可完成；
- 桌面 `/talk`：同口径（engine_talk 透传成功）；
- 关闭开关：`delegate_enabled=false` 时工具不注册，行为与当前一致；
- 回滚：删除 `delegate.py`/`collab_store.py` 与 wiring，或 revert 本阶段提交；
- 未完成/超时任务不残留线程；进程退出时 `cancel()` 幂等。

## 10. 实施顺序

1. `collab_store.py` + 测试；
2. `delegate.py`（不含权限桥）→ QueryLoop 跑通、摘要/取消；
3. `delegate_task` 工具 + 终端 wiring；
4. 权限桥 + engine 注入 + recv 钩子；
5. 桌面 wiring；
6. 文档、AOCI、真机验证。

## 11. 真机自测（提交前）

> 2026-11-30 状态：自动化回归已通过；以下真机步骤保留为人工验收清单，不表示已在本次收尾中重新执行。

1. 备份 `~/.jarvis/settings.toml`；
2. 在 `[realtime_talk]` 加 `delegate_enabled = true`；
3. 先跑协议探针：
   `python scripts/probe_talk_injection.py --text "后台任务完成：测试"`；
4. 启动 `jarvis` → `/talk`，说“帮我看一下当前项目有哪些测试失败”，
   观察：回执 → 后台执行 → 完成后播报；中途说“退下”确认任务取消；
5. 再测权限确认：让贾维斯修改一个文件，确认星期五会先问“可以/不可以”。

> 注意：P0 已通过；若真机注入异常，优先看探针的 `error`、事件顺序与重复播报。

## 12. 自动化收尾结果（2026-11-30）

- 委派相关定向回归：**80 passed, 1 skipped**；全量回归：**5492 passed, 4 skipped**；
- 跳过项包含 Windows 上不适用的 POSIX 盘根用例，不是新增委派用例；
- `ruff check --select F821` 与 `compileall` 通过；
- 功能代码已包含在 v2.6.4，本次只补文档与 AOCI 索引收尾。
