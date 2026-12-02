"""MCP 常驻宿主单测：跨循环代理投递、未启用降级、fake client 全链路。

不连接真实 MCP server；用 fake client 验证循环绑定与生命周期。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import asyncio
import threading

from agent.config.settings import Settings
from agent.resident.mcp_host import MCPHost, MCPProxy


class _Log:
    def __getattr__(self, name):
        return lambda *args, **kwargs: None


class _FakeClient:
    """最小 MCPClient 桩：记录调用线程，支持 connect/disconnect。"""

    def __init__(self) -> None:
        self.available = True
        self.calls: list[tuple[str, str, int]] = []
        self.disconnected = False

    async def connect_all(self, config):
        return {name: True for name in config}

    async def call_tool(self, server, tool, args):
        self.calls.append((server, tool, threading.get_ident()))
        return f"ok:{tool}"

    def list_tools(self):
        return []

    def list_connections(self):
        return []

    def breaker_remaining(self, name):
        return None

    async def disconnect_all(self):
        self.disconnected = True


def _start_loop() -> tuple[asyncio.AbstractEventLoop, threading.Thread]:
    """在后台线程跑一个常驻循环（模拟 MCPHost 的专用循环）。"""
    loop = asyncio.new_event_loop()
    ready = threading.Event()

    def _run() -> None:
        asyncio.set_event_loop(loop)
        ready.set()
        loop.run_forever()

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    ready.wait(2)
    return loop, thread


def test_proxy_cross_loop_dispatches_to_mcp_thread():
    """调用方在自己的循环里调用，实际执行发生在 MCP 线程（核心保障）。"""
    client = _FakeClient()
    loop, thread = _start_loop()
    proxy = MCPProxy(client, loop)

    async def _caller():
        return await proxy.call_tool("srv", "tool", {})

    try:
        assert asyncio.run(_caller()) == "ok:tool"
        assert client.calls and client.calls[0][2] == thread.ident
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join(2)


def test_proxy_same_loop_calls_directly():
    client = _FakeClient()
    loop = asyncio.new_event_loop()
    proxy = MCPProxy(client, loop)

    async def _caller():
        return await proxy.call_tool("srv", "tool", {})

    try:
        assert loop.run_until_complete(_caller()) == "ok:tool"
    finally:
        loop.close()


def test_wait_proxy_none_when_mcp_disabled():
    settings = Settings()
    settings.enable_mcp = False
    host = MCPHost(settings, _Log())
    host.start()
    assert host.wait_proxy(0.1) is None


def test_mcp_host_lifecycle_with_fake_client(monkeypatch):
    import agent.core.extensions.mcp_client as mcp_mod

    monkeypatch.setattr(mcp_mod, "load_mcp_config", lambda: {"demo": {"command": "x"}})
    settings = Settings()
    settings.enable_mcp = True
    client = _FakeClient()
    host = MCPHost(settings, _Log(), client_factory=lambda: client)
    host.start()
    try:
        proxy = host.wait_proxy(3)
        assert proxy is not None
        assert proxy.list_tools() == []
    finally:
        host.stop()
    assert client.disconnected is True
