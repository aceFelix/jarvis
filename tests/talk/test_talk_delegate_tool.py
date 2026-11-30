"""delegate_task 工具 schema 与分派测试。@author aceFelix @since 2026-11-29"""

from __future__ import annotations

import json

import pytest

from agent.talk.capabilities import CapabilityRouter
from agent.talk.realtime_tools import BUILTIN_TOOLS, DELEGATE_TOOL, execute_builtin_tool, execute_tool


class _FakeRunner:
    def __init__(self, result: dict | None = None) -> None:
        self.result = result or {"result": "accepted", "task_id": "t1"}
        self.tasks: list[str] = []

    async def delegate(self, task: str) -> dict:
        self.tasks.append(task)
        return self.result


def test_schema_has_single_required_task() -> None:
    fn = DELEGATE_TOOL["function"]
    assert fn["name"] == "delegate_task"
    assert fn["parameters"]["required"] == ["task"]
    assert set(fn["parameters"]["properties"]) == {"task"}
    # 默认 builtin 面不变：delegate 不在 BUILTIN_TOOLS 里，只有开关打开才追加
    assert "delegate_task" not in {t["function"]["name"] for t in BUILTIN_TOOLS}
    assert "list_directory" in {t["function"]["name"] for t in BUILTIN_TOOLS}
    assert "open_url" in {t["function"]["name"] for t in BUILTIN_TOOLS}


@pytest.mark.asyncio
async def test_dispatch_without_runner_returns_error() -> None:
    result = await execute_tool(
        "delegate_task",
        {"task": "查一下"},
        registry_tool_map={},
        workdir=".",
        ui=object(),
        delegate_runner=None,
    )
    assert json.loads(result)["error"] == "委派未启用"


@pytest.mark.asyncio
async def test_dispatch_accepted_and_busy() -> None:
    runner = _FakeRunner()
    result = await execute_tool(
        "delegate_task",
        {"task": "查一下"},
        registry_tool_map={},
        workdir=".",
        ui=object(),
        delegate_runner=runner,
    )
    assert json.loads(result)["result"] == "accepted"
    assert "task_id" not in json.loads(result)
    assert "不要" in json.loads(result)["message"]
    assert runner.tasks == ["查一下"]

    runner.result = {"result": "busy"}
    busy = await execute_tool(
        "delegate_task",
        {"task": "再查一下"},
        registry_tool_map={},
        workdir=".",
        ui=object(),
        delegate_runner=runner,
    )
    assert json.loads(busy)["result"] == "busy"
    assert "不要" in json.loads(busy)["message"]


@pytest.mark.asyncio
async def test_direct_capability_blocks_delegate() -> None:
    runner = _FakeRunner()
    result = await execute_tool(
        "delegate_task",
        {"task": "打开B站"},
        registry_tool_map={},
        workdir=".",
        ui=object(),
        delegate_runner=runner,
        capability_router=CapabilityRouter(),
    )
    data = json.loads(result)
    assert data["result"] == "direct_required"
    assert data["tool"] == "open_url"
    assert runner.tasks == []


@pytest.mark.asyncio
async def test_open_url_without_target_asks_before_delegate() -> None:
    runner = _FakeRunner()
    result = await execute_tool(
        "delegate_task",
        {"task": "打开那个网站"},
        registry_tool_map={},
        workdir=".",
        ui=object(),
        delegate_runner=runner,
        capability_router=CapabilityRouter(),
    )
    assert json.loads(result)["result"] == "need_clarification"
    assert runner.tasks == []


@pytest.mark.asyncio
async def test_polling_task_is_rejected_without_calling_runner() -> None:
    runner = _FakeRunner()
    result = await execute_tool(
        "delegate_task",
        {"task": "获取任务ID 959b19807212 的执行结果"},
        registry_tool_map={},
        workdir=".",
        ui=object(),
        delegate_runner=runner,
    )
    assert json.loads(result)["result"] == "busy"
    assert runner.tasks == []


@pytest.mark.asyncio
async def test_list_directory_direct_tool(tmp_path) -> None:
    (tmp_path / "snake.html").write_text("x", encoding="utf-8")
    (tmp_path / ".jarvis").mkdir()
    result = await execute_tool(
        "list_directory",
        {},
        registry_tool_map={},
        workdir=str(tmp_path),
        launch_workdir=str(tmp_path),
        ui=object(),
    )
    data = json.loads(result)
    assert data["path"] == str(tmp_path)
    assert {entry["name"] for entry in data["entries"]} == {"snake.html", ".jarvis"}


@pytest.mark.asyncio
async def test_list_directory_rejects_outside_path(tmp_path) -> None:
    result = await execute_tool(
        "list_directory",
        {"path": str(tmp_path.parent)},
        registry_tool_map={},
        workdir=str(tmp_path),
        launch_workdir=str(tmp_path),
        ui=object(),
    )
    assert "error" in json.loads(result)


def test_open_url_rejects_non_http() -> None:
    result = json.loads(execute_builtin_tool("open_url", {"url": "file:///etc/passwd"}))
    assert "error" in result


def test_open_url_uses_default_browser(monkeypatch) -> None:
    seen: list[str] = []

    def fake_open(url: str, new: int = 0) -> bool:
        seen.append(url)
        return True

    monkeypatch.setattr("agent.talk.realtime_tools.webbrowser.open", fake_open)
    result = json.loads(execute_builtin_tool("open_url", {"url": "https://www.bilibili.com"}))
    assert result["result"] == "opened"
    assert seen == ["https://www.bilibili.com"]
