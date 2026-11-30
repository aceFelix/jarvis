"""MCP 跨事件循环调用测试。@author aceFelix @since 2026-11-29

背景：委派 L1 在自己的线程/asyncio loop 里调用 MCP 工具，而 MCP session 由主
loop 建立；如果不桥回 owner loop，天气等工具会挂到 120s 委派超时。
"""

from __future__ import annotations

import asyncio
import threading

from agent.core.extensions.mcp_client import MCPClient


def test_call_tool_bridges_to_owner_loop() -> None:
    client = MCPClient()
    owner_loop = asyncio.new_event_loop()
    started = threading.Event()
    seen: list[asyncio.AbstractEventLoop] = []

    async def fake_call(_server: str, _tool: str, _args: dict) -> str:
        seen.append(asyncio.get_running_loop())
        return "ok"

    client._call_tool_on_owner = fake_call  # type: ignore[method-assign]
    client._owner_loop = owner_loop

    def _run_owner() -> None:
        asyncio.set_event_loop(owner_loop)
        owner_loop.call_soon(started.set)
        owner_loop.run_forever()

    thread = threading.Thread(target=_run_owner, daemon=True)
    thread.start()
    assert started.wait(1.0)
    try:
        result = asyncio.run(client.call_tool("s", "t", {}))
        assert result == "ok"
        assert seen and seen[0] is owner_loop
    finally:
        owner_loop.call_soon_threadsafe(owner_loop.stop)
        thread.join(timeout=2.0)
        owner_loop.close()
