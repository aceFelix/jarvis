"""MCP 批量连接的限流与失败原因契约。

@author aceFelix
@since 2026-12-09
"""

from __future__ import annotations

import asyncio

from agent.core.extensions.mcp_client import MCPClient, _tool_input_schema


def test_connect_all_limits_parallel_server_starts() -> None:
    """冷启动时最多同时拉起两个 server，避免 npx 下载互相抢资源。"""
    client = MCPClient()
    active = 0
    peak = 0

    async def _fake_connect(name: str, config: dict) -> object:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return object()

    client.connect = _fake_connect  # type: ignore[method-assign]
    result = asyncio.run(
        client.connect_all({name: {"command": "x"} for name in ("a", "b", "c", "d")})
    )

    assert result == {"a": True, "b": True, "c": True, "d": True}
    assert peak <= client._CONNECT_CONCURRENCY


def test_last_errors_is_a_copy_and_starts_empty() -> None:
    client = MCPClient()
    assert client.last_errors == {}
    client._last_errors["demo"] = "TimeoutError"
    assert client.last_errors == {"demo": "TimeoutError"}
    client.last_errors.clear()
    assert client._last_errors == {"demo": "TimeoutError"}


def test_tool_schema_accepts_both_sdk_spellings() -> None:
    """mcp SDK 升级后 Tool 字段从 inputSchema 改为 input_schema，两种都要认。"""
    class _NewTool:
        input_schema = {"type": "object", "properties": {"q": {"type": "string"}}}

    class _OldTool:
        inputSchema = {"type": "object", "properties": {"q": {"type": "string"}}}

    expected = {"type": "object", "properties": {"q": {"type": "string"}}}
    assert _tool_input_schema(_NewTool()) == expected
    assert _tool_input_schema(_OldTool()) == expected
    assert _tool_input_schema(object()) == {"type": "object", "properties": {}}


def test_error_text_redacts_credentials() -> None:
    text = MCPClient._error_text(RuntimeError("token=abc Bearer secret-value"))
    assert "abc" not in text
    assert "secret-value" not in text
    assert "RuntimeError" in text
