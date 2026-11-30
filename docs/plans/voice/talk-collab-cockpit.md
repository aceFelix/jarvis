# 星期五 × 贾维斯协作驾驶舱（实施文档）

> 状态：**已实现（终端 /talk，待真机验收）**（2026-11-29）　作者：aceFelix
> 上位方案：[talk-friday-jarvis-collaboration.md](talk-friday-jarvis-collaboration.md)
> 视觉依据：`posters/jarvis-cyberpunk-design-philosophy.md`（Neon Doctrine）
> 已定：**标准 8 项信息 / 独立窗口 / 权限只读（仍走语音确认）**

## 1. 目标

把 L0 星期五 → L1 贾维斯 → L2 子 Agent 的协作过程，变成一块**独立、只读、实时**的
橙色 HUD。用户不读终端也能看到：谁在做什么、调用了什么工具、卡在哪、要授权什么、
最后结果是什么、为什么被打断。

不做：窗口内审批、完整提示词/思维链、完整文件内容、第二套 Agent 控制通道。

## 2. 视觉：Neon Doctrine → 荧光橙

沿用 `Neon Doctrine` 的三条纪律：暗色承载、亮色必带辉光、暗部保留网格/扫描线/颗粒；
只把主色从电光青换成荧光橙。

| Token | 值 | 用途 |
|---|---|---|
| `BG` | `#050505` | 深渊黑背景 |
| `BG_PANEL` | `#0A0705` | 面板底 |
| `ORANGE` | `#FF6A00` | 主色：边框、标题、主数据 |
| `ORANGE_BRIGHT` | `#FFB000` | 当前步骤、选中项、高亮刻度 |
| `ORANGE_DIM` | `#7A2E00` | 未激活线路/刻度/次级文字 |
| `RED` | `#FF3B30` | 失败、权限拒绝、取消 |
| `TEXT` | `#F5E6D8` | 正文（暖白，避免纯白刺眼） |

- L0 星期五：亮橙；L1 贾维斯：主橙；L2 子 Agent：暗橙 —— 只靠明度区分层级；
- 标题 Tektur，角落 HUD Silkscreen，中文粗黑；扫描线/发丝网格/噪点作为底材质；
- 发光分两层：内层锐利描边 + 外层柔光，不给大面积色块加辉光；
- 关闭/隐藏/置顶沿用现有 `cockpit_zorder` 与 `cockpit_position` 的交互。

## 3. 窗口布局（标准 8 项）

```text
┌────────────────────────────────────────────────────┐
│ FRIDAY ↔ JARVIS // COLLAB COCKPIT          [×] [⚙]│
│ TASK 查看当前目录          RUNNING   03.6s   L0/L1 │
├────────────────────────────────────────────────────┤
│ ① 协作链                                            │
│   FRIDAY ──delegate_task──▶ JARVIS ──▶ L2 ×2        │
│   语音: 聆听 / 思考 / 播报      模型: qwen-audio... │
├───────────────────────┬────────────────────────────┤
│ ② 时间线               │ ④ 权限                      │
│  seq 时间 来源 事件     │  当前: 无 / 等待中 TTL 42s  │
│  ↗ 星期五：收到，我去办 │  动作: 修改 voice_barge.py  │
│  ◷ 贾维斯：开始执行     │  风险: ASK / 范围: ...      │
│  ⚙ Bash · 449ms · ✓     │  历史: 允许 / 拒绝          │
│  🔐 权限请求            ├────────────────────────────┤
│  ✓ 结果：4 文件夹...    │ ⑤ 结果与产物                │
│                        │  摘要: ...                  │
│                        │  日志: ~/.jarvis/logs/...   │
├───────────────────────┴────────────────────────────┤
│ ③ 工具执行（L1；L2 详情 P2）                         │
│  Bash      L1  ✓ 449ms   FileRead  L1  ✓ 120ms      │
├────────────────────────────────────────────────────┤
│ ⑥ 指标   总 3.6s / 模型 3.2s / 工具 449ms / 失败 0  │
│ ⑦ 语音   聆听 · 思考 · 播报 · 被打断（turn_detected）│
│ ⑧ 原始事件流  [展开]  seq=42  2026-...  jarvis ...  │
└────────────────────────────────────────────────────┘
```

窗口默认尺寸约 `560×760`，默认贴屏幕左侧（x=24），可拖拽/吸附；窄屏时 ②④⑤ 改为纵向折叠。
颜色只用橙色明度层级，不引入青/紫/绿；失败与取消才用红色。

## 4. 八项信息定义

| # | 面板 | 内容 | 来源 |
|---|---|---|---|
| ① | 协作链 | L0 Friday 语音状态；L1 Jarvis 状态/模型/workdir；L2 数量与状态 | Realtime UI + DelegateRunner |
| ② | 时间线 | 最近 200 条：task/progress/tool/permission/artifact/cancel，含 seq/时间/来源 | `SessionEventStore` |
| ③ | 工具执行 | L1 工具名、状态、耗时、失败原因；参数/结果脱敏预览 | `_DelegateUI.tool_use/tool_result` |
| ④ | 权限 | 当前请求动作/范围/风险/TTL 倒计时；历史允许/拒绝 | `PermissionBroker` |
| ⑤ | 结果与产物 | 完成摘要、状态、完整日志路径；可复制路径 | `DelegateRunner` artifact |
| ⑥ | 指标 | 总耗时、模型耗时、工具耗时、失败数、L2 数、事件数 | 事件时间差 |
| ⑦ | 语音状态 | 聆听/思考/播报/被打断；`turn_detected` 作为事件徽标 | RealtimeEngine UI 回调 |
| ⑧ | 原始事件流 | 可折叠 JSONL 预览（最多 500 条，默认折叠） | `SessionEventStore` |

脱敏规则：工具参数预览 ≤80 字、结果预览 ≤200 字；不显示完整文件内容、密钥、环境变量、
完整提示词/思维链；完整任务结果只给日志路径。

## 5. 数据与事件扩展

现有 `collab_store.SessionEvent` 已支持 `seq/ts/task_id/source/type/payload/visibility`，
新增事件类型（只追加，不改旧事件）：

| type | payload 关键字段 |
|---|---|
| `tool_start` | `tool`, `tool_id`, `layer`（L1/L2）, `agent_id?`, `args_preview` |
| `tool_end` | `tool_id`, `status`（ok/error）, `duration_ms`, `result_preview`, `error?` |
| `agent_spawn` | `agent_id`, `agent_type`, `parent_id`, `prompt_preview` |
| `agent_done` | `agent_id`, `status`, `duration_ms`, `summary_preview` |
| `speak` | `state`（listening/thinking/speaking/interrupted）, `text_preview?` |

当前落地状态：

- `_DelegateUI.tool_use/tool_result` 已发 `tool_start/tool_end`（2026-11-29）；
- `PermissionBroker` 已通过 `DelegateRunner._broker_event` 写入 `SessionEventStore`；
- L2 活动由 `CollabCockpitWindow` 订阅 `AgentActivityRegistry`，映射成子 Agent 卡片；
  L2 的工具明细首版不展示（子 Agent 复用 parent UI，无法可靠区分 agent_id）；
- 结果注入的 `turn_detected` 取消由 `RealtimeEngine` 发 `speak(interrupted)` 事件。

## 6. 代码落点

| 文件 | 改动 |
|---|---|
| `agent/ui/hud_theme.py` | 新增 `COLLAB` 橙色主题 token（不动 TASK/CRAWL/IMAGE） |
| `agent/ui/cockpit_collab.py` | 新增纯数据模型 `CollabViewModel` + Tk 窗口 `CollabCockpitWindow`；复用 `cockpit_position`/`cockpit_zorder` 的交互 |
| `agent/talk/collab_store.py` | 不改结构；新增事件类型由写入方决定 |
| `agent/talk/delegate.py` | `_DelegateUI` 发 tool_start/tool_end；`PermissionBroker` 事件写入 store；`agent_spawn/agent_done` 由 L2 活动回调映射 |
| `agent/talk/realtime_engine.py` | 语音状态/打断事件转 `speak`；暴露 `on_collab_event` 回调 |
| `agent/talk/realtime_talk.py` | `delegate_enabled` 时创建/注入 `CollabCockpitWindow`，会话结束 shutdown |
| `agent/serve/engine/engine_talk.py` | 桌面路径同样创建窗口（或由桌面壳承担，P2） |
| `agent/config/settings.py` + `settings_domains.py` + `catalog.py` | 复用 `[visualization]` 总开关与 `task_cockpit`，首版不新增字段 |
| `configs/settings.example.toml` + `config-docs/voice-setup.md` | 示例与说明 |
| `tests/talk/test_collab_cockpit_model.py` | 事件 → ViewModel 映射、脱敏、截断、状态机 |
| `tests/talk/test_collab_cockpit_queue.py` | 队列/线程收尾（不创建真 Tk，或使用虚拟显示） |

`CollabCockpitWindow` 只依赖事件 dict/`SessionEvent`，不 import `agent.talk`，避免
UI 与语音链路反向依赖；由宿主把 runner 的 `on_event` 接到窗口 `feed()`。

## 7. 窗口生命周期

- `delegate_enabled=true` 且 `[visualization] enabled=true`、`task_cockpit != "off"` 时，
  首次 `delegate_task` 创建窗口（不在闲聊时弹空窗）；首版不新增独立配置项。
- 任务结束不关闭窗口，保留最终汇总；下一次任务 `task` 事件到来时清空旧视图；
- 用户点 `×` 只隐藏；下一次任务开始自动重现（对齐现有任务驾驶舱行为）；
- 会话结束 `shutdown()`，Tk 线程 join，避免 `Tcl_AsyncDelete`；
- 窗口创建失败静默禁用并写 diag，不阻断 `/talk`。

## 8. 测试与验收

| 层 | 用例 |
|---|---|
| 模型 | task→running；tool_start/end 配对；permission pending→allow/deny；cancel→canceled；artifact→completed |
| 脱敏 | 参数/结果超长截断；不包含 `sk-` 形式密钥；不包含完整文件内容 |
| 语音 | `turn_detected` 显示为 interrupted，不标红为失败 |
| 窗口 | 队列消费、隐藏后下次任务重现、shutdown 不泄漏线程（无 Tk 环境跳过） |
| 真机 | `/talk` 说“查看当前目录” → 窗口出现 ①~⑧；权限请求出现倒计时；退下 → canceled |

## 9. 阶段

1. **P0 事件补全**：`_DelegateUI` 工具事件、PermissionBroker 写 store、语音状态事件；
2. **P1 独立窗口**：橙色 HUD + 8 面板 + 终端 `/talk` 接线；
3. **P2 增强**：L2 工具级明细、窗口内审批（需 token 通道）、桌面壳内嵌、历史任务。

## 10. 待确认

> 已确认（2026-11-29）：默认 `560×760`、屏幕左侧；旧版右半屏位置自动迁回左侧；
> 标题显示当前任务目标（超长截断）；
- 历史任务列表首版不做。

## 11. 已交付验证

- `tests/ui/test_cockpit_collab_model.py`：4 例（工具/权限/脱敏/L2）；
- `pytest tests/ui tests/talk`：449 passed；全量 `pytest tests/`：5472 passed, 3 skipped；
- 合成事件截图验收：橙色 HUD、8 面板、L2 卡片、权限 TTL、结果/指标均正常；
- build：2.6.3 wheel/sdist 成功。
