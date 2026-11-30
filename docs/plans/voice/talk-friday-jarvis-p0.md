# P0：结果注入协议验证（实施文档）

> 状态：**idle 真机复测通过；active/speaking 门控已实现并由测试覆盖**（2026-11-30）　作者：aceFelix
> 上位方案：[talk-friday-jarvis-collaboration.md](talk-friday-jarvis-collaboration.md)
> 目标：在不改正式行为的前提下，验证 DashScope 实时会话能否安全地把后台结果注入并触发播报。

## 0. 首轮结论（2026-11-29）

- `conversation.item.create(role=system)` 被服务端接受（`conversation.item.created`）；
- 但紧接着的 `response.create` 返回：
  `invalid_request_error: Cannot create response: conversation has no messages or no user message.`
- **结论：只发 system item 不够，会话里必须至少有一条 user 消息。**
- P1 已改为用 user 消息承载“结果/确认问题 + 播报指令”，再发 `response.create`；
  探针同步修改。
- **复测（2026-11-29，user 消息）**：`conversation.item.created(role=user)` →
  `response.created` → `response.audio_transcript.done`（「测试后台任务已成功完成。」）
  → `response.done(status=completed)`，无重复播报、无 error。**P0 通过。**

## 1. 要回答的三个问题

1. `conversation.item.create(role=system)` 在“等待用户下一轮输入”状态是否被接受、是否毒化后续轮次；
2. 紧随其后的 `response.create` 是否能稳定触发一轮播报，且不产生重复响应；
3. 用户正在说话 / 已有响应进行中时注入，会返回什么错误；引擎需要怎样的门控。

### 已证实（2026-11-29）

- `role=system` 可以创建，但 `response.create` 要求会话至少有一条 user 消息；
  纯 system 注入会被拒绝。

## 2. 交付物

- `scripts/probe_talk_injection.py`：手动探针，连接真实 `/talk` 会话，按参数注入 system item + `response.create`，打印事件序列；
- `docs/fixlogs/voice/talk-result-injection-probe.md`：记录每次运行的事件序列与结论（不写密钥）；
- 不改 `agent/talk` 生产逻辑；探针只复用现有引擎的发送/事件日志能力。

## 3. 探针参数

```text
python scripts/probe_talk_injection.py --mode idle      # 用户刚说完、无响应
python scripts/probe_talk_injection.py --mode speaking  # 用户持续说话时注入
python scripts/probe_talk_injection.py --mode active    # 已有响应生成中注入
python scripts/probe_talk_injection.py --text "后台任务完成：..."
```

每个模式跑 3 次，记录：

| 记录项 | 说明 |
|---|---|
| 发送时刻 | 注入前是否 `_response_active` / `_user_speaking_server` |
| 服务端事件 | `conversation.item.created`、`error`、`response.created`、`response.done` |
| 音频 | 是否听到播报；是否重复播报 |
| 后续轮次 | 注入后再说一句，模型是否正常应答（毒化检查） |

## 4. 验收标准

- **idle**：3/3 注入成功，播报一次，后续轮次正常；
- **speaking**：返回可识别错误（或客户端门控不发送），不打断用户；
- **active**：返回 `Cannot create response while another response is in progress` 类错误，或客户端门控不发送；
- 任何模式下都不出现“重复播报”“会话毒化（后续每轮被 cancel）”。

## 5. 结论去向

探针结果写入 fixlog；若与文档假设不一致，先改 P1 的门控设计，再进入 P1 编码。

## 6. 收尾状态（2026-11-30）

- idle：user 消息注入复测通过，完成事件与播报时序符合预期；
- active/speaking：由 RealtimeEngine 门控排队，不直接向服务端并发创建响应；
- 结果注入、结束门控与事件序列已纳入自动化回归；
- P0 完成，后续以 P1 的生产实现与测试为准。
