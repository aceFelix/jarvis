# 委派 L1 调用 MCP 工具挂起 120 秒：跨事件循环调用修复

> 作者：aceFelix　日期：2026-11-29　状态：**已修复**

## 1. 问题现象

用户让星期五查明天天气，`delegate_task` 委派给贾维斯：

- 直接对文本贾维斯说“查天气”：约 6 秒完成（ToolSearch 304ms + Location 187ms +
  `mcp__amap-maps__maps_weather` 211ms）；
- 通过星期五委派：后台 L1 的天气工具一直 `running`，约 2 分钟后才返回。

协作驾驶舱显示 L1 已进入 working，`mcp__amap-maps__maps_weather` 长时间不结束，
正好等于委派总时限 `realtime_delegate_timeout_s = 120`。

## 2. 排查过程

1. 对比两条路径的工具耗时：直查 MCP 200ms，排除 MCP server 本身慢。
2. 看 `DelegateRunner`：L1 在独立线程 + 独立 asyncio loop 中运行 QueryLoop。
3. 看 `MCPClient`：`McpConnection._session` 由主 loop 的 `connect()` 建立，
   `call_tool()` 直接 `await conn._session.call_tool(...)`。
4. 结论：worker loop 调用绑定在 main loop 的 MCP session/anyio 流，跨 loop
   await 不会正常完成；一直挂到 DelegateRunner 的 120s 超时。

## 3. 根因

L1 的 provider 已经做了“worker 线程重建”，但 MCP 连接没有做跨 loop 处理。
MCP 是外部进程 + anyio stream，绑定创建它的 event loop；在另一个 loop 里直接
调用会挂起，而不是立即报“bound to a different loop”。

## 4. 修复方案

`agent/core/extensions/mcp_client.py`：

- `MCPClient` 记录建立连接的 `_owner_loop`；
- `call_tool()` 检测当前 loop：
  - 同 loop → 原路径；
  - 不同 loop 且 owner 仍在运行 → `asyncio.run_coroutine_threadsafe` 桥回；
  - owner 已停止 → 立即抛明确错误，不再挂到超时；
- 原调用逻辑拆到 `_call_tool_on_owner()`，熔断器/锁/session 全部在 owner loop 执行。

不重建 MCP 连接，不增加子进程；只把一次工具调用桥回它所属的 loop。

## 5. 验证结果

- 新增 `tests/core/test_mcp_cross_loop.py`：worker loop 调用时，实际执行发生在
  owner loop，返回正常；
- `pytest tests/talk tests/core`：通过；
- 全量 `pytest tests/`：5481 passed, 3 skipped；
- build：2.6.3 wheel/sdist 成功。

## 6. 涉及文件

| 文件 | 改动 |
|---|---|
| `agent/core/extensions/mcp_client.py` | owner loop + 跨 loop 桥接 |
| `tests/core/test_mcp_cross_loop.py` | 跨 loop 回归测试 |

## 7. 经验总结

- 后台 Agent 不是“换个线程跑 QueryLoop”就够：所有持有异步资源的工具
  （MCP/HTTP/DB/子进程流）都必须检查 loop 绑定。
- 出现“直查快、委派慢且正好等于超时时间”时，优先怀疑跨 loop 挂起，而不是
  模型或 MCP server 慢。
- 异步资源跨执行器调用应桥回 owner loop；重连/重建只能作为无法桥接时的兜底。
