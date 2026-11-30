"""结果注入门控测试。@author aceFelix @since 2026-11-29"""

from __future__ import annotations

import asyncio
import json

import pytest

from agent.talk.realtime_engine import RealtimeEngine


class _FakeWS:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, payload: str) -> None:
        self.sent.append(json.loads(payload))


@pytest.mark.asyncio
async def test_inject_only_when_idle() -> None:
    engine = RealtimeEngine("sk-test", workdir=".")
    ws = _FakeWS()
    engine._running = True
    engine._response_active = True
    engine.queue_system_injection("后台任务完成：测试")
    watcher = asyncio.create_task(engine._injection_watcher(ws))
    await asyncio.sleep(0.3)
    assert ws.sent == []  # 响应中：不发送

    engine._response_active = False
    await asyncio.sleep(0.3)
    assert [m["type"] for m in ws.sent] == ["conversation.item.create", "response.create"]
    # P0 实测：只发 system item 会被 response.create 拒绝（no user message），
    # 因此注入必须是 user 消息。
    item = ws.sent[0]["item"]
    assert item["role"] == "user"
    assert "后台任务完成" in item["content"][0]["text"]
    engine._running = False
    await asyncio.wait_for(watcher, timeout=1.0)


@pytest.mark.asyncio
async def test_user_speaking_blocks_injection() -> None:
    engine = RealtimeEngine("sk-test", workdir=".")
    ws = _FakeWS()
    engine._running = True
    engine._user_speaking_server = True
    engine.queue_system_injection("权限确认")
    watcher = asyncio.create_task(engine._injection_watcher(ws))
    await asyncio.sleep(0.4)
    assert ws.sent == []
    engine._running = False
    await asyncio.wait_for(watcher, timeout=1.0)


def test_can_inject_requires_running_and_idle() -> None:
    engine = RealtimeEngine("sk-test", workdir=".")
    assert engine._can_inject() is False
    engine._running = True
    assert engine._can_inject() is True
    engine._ai_speaking = True
    assert engine._can_inject() is False
