"""DelegateRunner 单飞/超时/取消/注入测试。@author aceFelix @since 2026-11-29"""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

from agent.core.tool import ToolRegistry
from agent.talk.delegate import DelegateConfig, DelegateRunner


class _FakeLoop:
    def __init__(self, *, delay: float = 0.0, text: str = "后台完成", wait_abort: bool = False,
                 tools: bool = False) -> None:
        self.delay = delay
        self.text = text
        self.wait_abort = wait_abort
        self.tools = tools
        self.started = False

    async def run(self, _task: str, ctx) -> None:
        self.started = True
        if self.wait_abort:
            await ctx.abort_event.wait()
            raise asyncio.CancelledError()
        if self.tools:
            ctx.ui.tool_use("Bash", {"command": "ls"}, "call-1")
            ctx.ui.tool_result("Bash", "call-1", "file-a\nfile-b", is_error=False)
        await asyncio.sleep(self.delay)
        ctx.ui.assistant_text(self.text)


def _runner(loop: _FakeLoop, *, config: DelegateConfig | None = None) -> tuple[DelegateRunner, list[str]]:
    injected: list[str] = []
    runner = DelegateRunner(
        provider=object(),
        registry=ToolRegistry(),
        workdir=".",
        settings=None,
        config=config or DelegateConfig(enabled=True, timeout_s=2.0),
        on_inject=injected.append,
        loop_factory=lambda: loop,
    )
    return runner, injected


def _wait_idle(runner: DelegateRunner, timeout: float = 2.0) -> None:
    end = time.time() + timeout
    while runner.busy and time.time() < end:
        time.sleep(0.01)
    assert not runner.busy


def test_delegate_returns_accepted_and_injects_summary() -> None:
    runner, injected = _runner(_FakeLoop(text="已经改好了"))
    result = asyncio.run(runner.delegate("改一下文件"))
    assert result["result"] == "accepted"
    assert result["task_id"]
    _wait_idle(runner)
    assert any("已经改好了" in text for text in injected)


def test_single_flight_busy() -> None:
    runner, _ = _runner(_FakeLoop(delay=0.3))
    assert asyncio.run(runner.delegate("任务一"))["result"] == "accepted"
    assert asyncio.run(runner.delegate("任务二"))["result"] == "busy"
    _wait_idle(runner, timeout=2.0)


def test_timeout_reports_and_stops() -> None:
    runner, injected = _runner(
        _FakeLoop(delay=1.0),
        config=DelegateConfig(enabled=True, timeout_s=0.05),
    )
    assert asyncio.run(runner.delegate("慢任务"))["result"] == "accepted"
    _wait_idle(runner, timeout=2.0)
    assert any("超时" in text for text in injected)


def test_cancel_sets_abort_and_clears_busy() -> None:
    runner, injected = _runner(_FakeLoop(wait_abort=True), config=DelegateConfig(enabled=True, timeout_s=5))
    assert asyncio.run(runner.delegate("等待任务"))["result"] == "accepted"
    runner.cancel("user")
    _wait_idle(runner, timeout=2.0)
    assert not any("后台任务已完成" in text for text in injected)


def test_disabled_returns_error() -> None:
    runner, _ = _runner(_FakeLoop(), config=DelegateConfig(enabled=False))
    result = asyncio.run(runner.delegate("任务"))
    assert result["error"] == "委派未启用"


def test_tool_events_are_emitted() -> None:
    runner, _ = _runner(_FakeLoop(tools=True))
    assert asyncio.run(runner.delegate("查文件"))["result"] == "accepted"
    _wait_idle(runner)
    types = [event.type for event in runner.store.events()]
    assert "tool_start" in types and "tool_end" in types


def test_context_snapshot_is_injected_into_l1_prompt() -> None:
    runner = DelegateRunner(
        provider=SimpleNamespace(default_model="m"),
        registry=ToolRegistry(),
        workdir=".",
        settings=None,
        config=DelegateConfig(enabled=True),
    )
    loop = runner._build_query_loop(
        SimpleNamespace(default_model="m"),
        ["把文件改一下", "不要动其他目录"],
    )
    assert "本次委派上下文" in loop._system
    assert "不要动其他目录" in loop._system
