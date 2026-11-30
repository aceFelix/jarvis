# 星期五能力路由与委派边界（实施文档）

> 状态：**P0/P1 + P2 权限/上下文已实现（2026-11-30）；P3 未做**　作者：aceFelix
> 上位方案：[talk-friday-jarvis-collaboration.md](talk-friday-jarvis-collaboration.md)
> 相关：[talk-hybrid-tools-delegation.md](talk-hybrid-tools-delegation.md)、
> [talk-friday-jarvis-p1.md](talk-friday-jarvis-p1.md)
>
> 结论：**不推翻 L0/L1/L2 架构，新增“能力路由层 + 工具分层元数据”，并补齐 L1 的
> 权限、上下文与澄清能力。**

## 1. 要解决的问题

当前“直带还是委派”完全由实时模型在 Function Calling 里自主决定：

- 星期五固定直带：`get_current_time` / `open_url` / `list_directory` /
  `end_conversation`；
- 复杂任务由 `delegate_task` 交给 L1 贾维斯；
- 提示词要求“简单任务直做、复杂任务委派”，但**没有代码级路由**。

因此会出现：

1. 星期五明明有直带工具，仍可能调用 `delegate_task`；
2. 以后给星期五加工具，只要模型仍倾向委派，就会继续委派；
3. 委派后的 L1 与直接对话的主贾维斯存在能力差距：
   - L1 `messages=[]`，只拿一条任务描述，没有对话上下文；
   - L1 使用空 `RuleSet()`，不加载 `permissions.yaml`；
   - L1 不能自然追问，只能通过权限桥问“允许/拒绝”；
   - L1 有 120s 总时限、25 轮上限、400 字摘要上限；
   - L1 在独立线程/事件循环中运行，部分异步资源仍可能有 loop 亲和性。

本方案把“能力归属”从提示词软约束变成**可测试的工程规则**。

## 2. 目标与非目标

### 目标

- 直带工具能完成的请求，优先且稳定由星期五完成；
- 委派只用于直带工具确实做不了、或需要多步/写操作的任务；
- 新增工具时必须显式声明 `direct` / `delegate` / `both`，不允许默认混入直带面；
- L1 在权限和上下文上尽量与直接对话的主贾维斯同源；
- 路由决策可观测、可回放、可测试；
- 不引入新的远程服务或框架，不改变 L0/L1/L2 拓扑。

### 非目标

- 不把全量工具注入实时会话；
- 不实现星期五与贾维斯的自由聊天；
- 不改变 `delegate_task` 的后台单飞/取消/结果播报协议；
- 不在本阶段实现“自动执行任意 URL/文件路径解析”的复杂 NLU。

## 3. 核心设计

### 3.1 工具三层

| tier | 含义 | 暴露给星期五 | 例子 |
|---|---|---|---|
| `direct` | 一次调用、低延迟、只读或一次性动作 | 是 | 报时、打开 URL、列当前目录、结束对话 |
| `delegate` | 多步、写操作、外部工具或需要完整主 Agent | 否（只保留 `delegate_task`） | 改文件、跑命令、天气 MCP、网页检索整理 |
| `both` | 简单参数可直做，复杂参数/写操作走 L1 | 是（带约束） | 读文件、简单搜索、打开应用 |

默认规则：**没有声明 tier 的工具一律视为 `delegate`**，不允许进入星期五直带面。

### 3.2 单一能力清单

新增 `agent/talk/capabilities.py`（纯数据，不依赖 Tk/网络）：

```python
@dataclass(frozen=True)
class RealtimeCapability:
    name: str                    # 稳定能力名
    tier: str                    # direct / delegate / both
    tool_name: str | None        # 直带工具名；delegate 可为 None
    patterns: tuple[str, ...]    # 高置信度意图词/正则
    latency_budget_ms: int       # direct 才需要
    note: str = ""


CAPABILITIES = (
    RealtimeCapability(
        name="time",
        tier="direct",
        tool_name="get_current_time",
        patterns=("几点", "时间", "日期", "星期", "几号"),
        latency_budget_ms=100,
    ),
    RealtimeCapability(
        name="open_url",
        tier="direct",
        tool_name="open_url",
        patterns=("打开网站", "打开网页", "打开http", "open http", "b站", "bilibili"),
        latency_budget_ms=500,
    ),
    RealtimeCapability(
        name="list_directory",
        tier="direct",
        tool_name="list_directory",
        patterns=("当前目录", "列出文件", "目录下有什么", "看一下目录"),
        latency_budget_ms=300,
    ),
    # 未列出的能力默认 delegate
)
```

约束：

- `CAPABILITIES` 是唯一真源；`BUILTIN_TOOLS` 的直带 schema 必须能在这里对上；
- 每个 `direct` 能力必须同时有工具实现、schema、路由模式和测试；
- 直带工具总数上限 **8 个**（schema 数继续增长会拖慢实时建响应）；
- `patterns` 只用于高置信度拦截，不做完整意图理解；命中不确定时走 `ask` 或
  `delegate`。

### 3.3 路由决策

新增 `RouteDecision`：

```python
@dataclass(frozen=True)
class RouteDecision:
    action: str          # direct / delegate / ask
    capability: str
    tool: str | None
    reason: str
```

`CapabilityRouter.route(task)`：

1. 去掉标点/空白，匹配 `direct` 的 patterns；
2. 命中且参数足够（例如 URL、目录名）→ `direct`；
3. 命中但参数不足（“打开那个网站”没有 URL）→ `ask`；
4. 未命中 → `delegate`；
5. 多步/写操作词（改、写、删除、执行、运行、搜索后整理）优先 `delegate`，
   即使它也包含 direct 关键词。

### 3.4 `delegate_task` 守卫

`execute_tool("delegate_task")` 在调用 `DelegateRunner` 前先过路由：

```text
task = "打开B站"
→ route = direct(open_url)
→ 不创建后台任务
→ 返回 {"result": "direct_required", "tool": "open_url",
        "message": "这个任务可以直接用 open_url，不要委派"}
```

模型下一轮调用 `open_url`；提示词要求“看到 direct_required 不要念给用户，直接
调用指定工具”。

边界：

- 只有在**高置信度** direct 命中时才拦截；参数不足返回 `ask`，不要猜 URL/路径；
- `both` 能力只有在单步、只读、参数明确时才 direct；
- 拦截路径不写 `_last_user_text`、不播报“收到，我去办”。

### 3.5 L1 对齐（不改变 L1 是主 Agent）

#### 权限同源

`DelegateRunner._build_query_loop()` 不再用 `RuleSet()` 空规则：

```python
rules = RuleSet()
if getattr(settings, "permissions_file", ""):
    rules = rules.merge(load_rules(settings.permissions_file))
checker = PermissionChecker(rules=rules, mode=mode)
```

验收：同一工具、同一参数，直接贾维斯与 L1 的 allow/ask/deny 结果一致；ASK 统一
走 `PermissionBroker` 语音确认。

#### 上下文快照

新增 `DelegateContext`（首版先用 `recent_user_turns: list[str]` 实现）：

```python
@dataclass(frozen=True)
class DelegateContext:
    recent_user_turns: tuple[str, ...]   # 最近 2~3 轮，去重、截断
    current_goal: str
    workspace: str
    constraints: tuple[str, ...]         # 用户明确说过的限制
    route_reason: str                    # 为什么委派
```

`DelegateRunner.delegate(task, context=None)` 把它拼进 L1 系统提示的一小段
`# 本次委派上下文`；不把全量聊天历史塞进去，控制 token 与记忆污染。
首版由 `context_provider` 读取 `recent_user_turns`，只保留最近 3 轮；

#### 澄清通道

L1 遇到任务描述缺少关键参数时，允许发一条 `question` 高层事件：

```text
L1 → 星期五：需要澄清“要修改哪个文件？”
星期五 → 用户：先生，要修改哪个文件？
用户回答 → ClarificationBroker → L1 继续
```

首版可先只做**一次澄清 + TTL 60s**；超时按失败返回，不自动猜。

#### 预算

- 本次先沿用 25 轮 / 120s / 400 字摘要；max_iterations 与超时前进度事件放到 P3，
  不在本阶段改预算口径。

## 4. 代码落点

| 文件 | 改动 |
|---|---|
| `agent/talk/capabilities.py` | 新增能力清单、RouteDecision、CapabilityRouter |
| `agent/talk/realtime_tools.py` | 直带 schema 与执行器从能力清单校验；delegate_task 前置守卫 |
| `agent/talk/realtime_talk.py` | 初始化 Router；把 Router 注入 `execute_tool`；提示词补 direct_required 行为 |
| `agent/talk/delegate.py` | 权限 RuleSet 同源、recent_user_turns 上下文快照（已实现） |
| `agent/talk/delegate.py` | 可选 `ClarificationBroker`（P3，未实现） |
| `agent/talk/realtime_engine.py` | 记录最近用户轮次；接收 progress/question 事件（上下文部分已实现） |
| `agent/config/settings.py`、`catalog.py` | Router 开关/上下文轮数/迭代上限（P3 再加；首版固定开启、3 轮） |
| `agent/ui/cockpit_collab.py` | 时间线显示 `route`（P3，未实现） |
| `tests/talk/test_capability_router.py` | 新增路由表测试 |
| `tests/talk/test_delegate_runner.py` | 权限同源、上下文快照、澄清/超时 |
| `tests/talk/test_talk_delegate_tool.py` | direct_required 守卫 |

## 5. 配置

首版**固定开启**，不新增配置项：

```text
capability_router = true   # 固定；P3 再加可回滚开关
delegate_context_turns = 3 # 固定；P3 可配置
delegate_max_iterations = 25
```

关闭路由需要后续版本提供显式开关；当前不提供静默回退。

## 6. 路由判定表（测试基线）

| 用户请求 | 期望 |
|---|---|
| 现在几点 | direct：get_current_time |
| 打开 B 站 / 打开 https://... | direct：open_url |
| 当前目录有什么 / 列出文件 | direct：list_directory |
| 明天天气怎么样 | delegate：需要 MCP/多步查询 |
| 帮我把 voice_barge.py 的关流顺序改一下 | delegate：写操作 |
| 运行测试并修到全绿 | delegate：多步写操作 |
| 打开那个网站（无 URL/站点名） | ask：先确认 |
| 打开 B 站并搜索钢铁侠 | delegate：页面操作/多步 |
| 未知新工具请求 | 默认 delegate，除非新工具声明 direct |

## 7. 新增工具的强制规则

以后新增工具时，必须同时完成：

1. 在 `Tool` 类声明：
   ```python
   realtime_tier = "delegate"   # 默认
   realtime_intent_patterns = ()
   realtime_latency_budget_ms = 0
   ```
2. 若为 `direct`：
   - 提供 realtime schema；
   - 在 `CAPABILITIES` 注册；
   - 有路由/拒绝测试；
   - 延迟预算 ≤ 500ms，结果短、只读或一次性动作；
3. 若为 `both`：
   - 明确“单步只读 direct，写/多步 delegate”的判定函数；
4. 未声明 tier 的工具：
   - 只能进入 L1 注册表，不能进入星期五直带面；
   - CI 增加门禁：`direct` schema 必须能在 `CAPABILITIES` 找到对应项。

## 8. 分阶段

| 阶段 | 内容 | 行为变化 |
|---|---|---|
| P0 | 能力清单 + Router + 决策日志，**只记录不拦截** | 已实现（Router/清单） |
| P1 | 直带工具清单化；delegate_task 对高置信度 direct 返回 direct_required | 已实现 |
| P2 | L1 权限同源 + 上下文快照 | 已实现 |
| P3 | 澄清桥 + 进度事件 + 驾驶舱 route 事件 | 未实现 |
| P4 | 新工具 metadata CI 门禁 | 未实现（下一阶段） |

## 9. 风险与取舍

| 风险 | 处理 |
|---|---|
| 关键词路由误判 | 只拦截高置信度；参数不足走 ask；保留 `capability_router=false` 回滚 |
| direct_required 多一轮模型调用 | 只用于高置信度场景；比 120s 委派便宜；提示词明确“不要念给用户” |
| 直带工具过多拖慢响应 | 上限 8 个；每个 direct 必须有 latency 预算测试 |
| 上下文快照污染/膨胀 | 只取最近 2~3 轮 + 明确约束；token 上限；不进 L1 的长期记忆 |
| L1 权限同源后行为变化 | 用同一 RuleSet，不额外放宽；ASK 仍走语音确认；加回归测试 |
| 澄清桥阻塞 | 首版最多一次、TTL 60s，超时失败并回收，不静默重试 |

## 10. 验收标准

- [x] 打开 URL、列出当前目录、报时：测试不创建 `delegate_task`；
- [x] 天气、文件修改、多步任务：仍正常委派；
- [x] `delegate_task` 收到高置信度 direct 任务返回 `direct_required`，不创建后台任务；
- [x] L1 与直接贾维斯对同一工具的权限结果一致（加载 permissions.yaml）；
- [x] L1 系统提示能看到最近 3 轮任务上下文，而不是只有一句 task；
- [ ] 驾驶舱/事件流能看到 `route=direct|delegate|ask` 与原因（P3）；
- [ ] 新增未声明 tier 的工具不会出现在星期五直带 schema（P4 CI 门禁）；
- [x] 全量 `pytest tests/` 通过，build 成功。

## 11. 已确认默认

1. `capability_router` 默认开启；
2. 直带工具数量上限 8；
3. 首版先做 direct_required + 权限同源，澄清桥放 P3；
4. L1 上下文快照保留最近 3 轮。
