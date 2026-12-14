"""run_tool 定时动作的白名单、参数校验与执行入口测试。

安全边界是这一组用例的重点：
- 只允许只读白名单工具；
- ``tool_args`` 递归拒绝凭据；
- 注册表存在时必须仍是只读、无破坏性；
- 执行入口把冻结参数完整交给 ToolOrchestrator，错误如实抛出。

执行器本体的 ASK/无 UI fail-closed 已有 ``tests/test_orchestrator.py`` 覆盖；
这里用替身验证参数与管线接线，避免重复搭一套 orchestrator 环境。

@author aceFelix
"""

from __future__ import annotations

import pytest

from agent.core.daemon.job_actions import (
    ACTION_RUN_TOOL,
    default_miss_policy,
    execute_run_tool,
    known_actions,
    normalize_run_tool_payload,
    validate_job,
    validate_run_tool,
)
from agent.core.result import ToolResult
from agent.core.tool import Tool, ToolRegistry


class _ReadTool(Tool):
    """只读工具替身，按需声明只读/破坏性。"""

    name = "WebSearch"
    description = "搜索"
    input_schema = {"type": "object", "properties": {"query": {"type": "string"}}}

    def __init__(self, *, read_only: bool = True, destructive: bool = False) -> None:
        self._read_only = read_only
        self._destructive = destructive

    def is_read_only(self, args):
        return self._read_only

    def is_destructive(self, args):
        return self._destructive

    async def call(self, args, ctx):
        return ToolResult(data="ok")


class _Settings:
    """execute_run_tool 只读这几项；checker 用替身，不碰真实规则文件。"""

    permissions_file = ""
    permission_mode = "default"
    workdir = "E:/lab"


def test_run_tool_is_registered_with_run_once_default():
    """run_tool 是正式动作，缺省错过策略为 run_once。"""
    assert ACTION_RUN_TOOL in known_actions()
    assert default_miss_policy(ACTION_RUN_TOOL) == "run_once"
    assert validate_job(
        ACTION_RUN_TOOL,
        content="查天气",
        payload={"tool_name": "WebSearch", "tool_args": {"query": "天气"}},
    ) is None


def test_validate_rejects_non_whitelist_and_forbidden():
    """白名单外的工具、显式禁止的工具都必须拒绝。"""
    assert "白名单" in (validate_run_tool("Bash", {"command": "dir"}) or "")
    assert "白名单" in (validate_run_tool("UnknownTool", {}) or "")


def test_validate_rejects_sensitive_nested_args():
    """凭据字段藏在嵌套 tool_args 里也要拒绝。"""
    error = validate_run_tool(
        "WebSearch",
        {"headers": {"Authorization": "Bearer x"}},
    )
    assert error is not None and "凭据" in error


def test_validate_rejects_non_dict_args():
    """tool_args 必须是 JSON 对象。"""
    assert "JSON 对象" in (validate_run_tool("WebSearch", ["query"]) or "")


def test_registry_checks_read_only_and_destructive():
    """注册表可用时按冻结参数复验只读/破坏性属性。"""
    not_read_only = ToolRegistry()
    not_read_only.register(_ReadTool(read_only=False))
    assert "不是只读" in (
        validate_run_tool("WebSearch", {"query": "x"}, not_read_only) or ""
    )

    destructive = ToolRegistry()
    destructive.register(_ReadTool(read_only=True, destructive=True))
    assert "破坏性" in (
        validate_run_tool("WebSearch", {"query": "x"}, destructive) or ""
    )

    safe = ToolRegistry()
    safe.register(_ReadTool())
    assert validate_run_tool("WebSearch", {"query": "x"}, safe) is None


def test_registry_missing_tool_is_rejected():
    """注册表里没有该工具时不能等到点才静默失败。"""
    error = validate_run_tool("WebSearch", {"query": "x"}, ToolRegistry())
    assert error is not None and "没有工具" in error


def test_normalize_run_tool_payload_keeps_invalid_args_for_validation():
    """非对象 tool_args 保留 None，交给校验层明确拒绝。"""
    payload = normalize_run_tool_payload(
        {"tool_name": " WebSearch ", "tool_args": ["x"]}
    )
    assert payload == {"tool_name": "WebSearch", "tool_args": None}
    assert "JSON 对象" in (validate_run_tool(
        payload["tool_name"], payload["tool_args"]
    ) or "")


def test_execute_run_tool_builds_frozen_call(monkeypatch):
    """执行入口把 tool_name/tool_args 原样交给编排器并返回内容。"""
    seen: dict[str, object] = {}

    async def fake_execute(self, calls, ctx):
        seen["call"] = calls[0]
        seen["ctx"] = ctx
        from agent.core.message import ToolResultContent

        return [ToolResultContent(tool_use_id=calls[0].id, content="搜索结果")]

    import agent.core.orchestrator as orch_mod

    monkeypatch.setattr(orch_mod.ToolOrchestrator, "execute_calls", fake_execute)
    monkeypatch.setattr("agent.bootstrap._build_checker", lambda settings: object())

    registry = ToolRegistry()
    registry.register(_ReadTool())

    out = execute_run_tool(
        _Settings(), registry,
        {"tool_name": "WebSearch", "tool_args": {"query": "天气"}},
    )

    assert out == "搜索结果"
    call = seen["call"]
    assert call.name == "WebSearch"
    assert call.input == {"query": "天气"}
    assert seen["ctx"].workdir == "E:/lab"
    assert seen["ctx"].settings is not None


def test_execute_run_tool_propagates_permission_error(monkeypatch):
    """编排器返回 is_error（含无 UI 的权限拒绝）时转成 ValueError。"""
    async def fake_execute(self, calls, ctx):
        from agent.core.message import ToolResultContent

        return [ToolResultContent(
            tool_use_id=calls[0].id,
            content="权限拒绝: 需要用户确认但当前环境无 UI",
            is_error=True,
        )]

    import agent.core.orchestrator as orch_mod

    monkeypatch.setattr(orch_mod.ToolOrchestrator, "execute_calls", fake_execute)
    monkeypatch.setattr("agent.bootstrap._build_checker", lambda settings: object())

    registry = ToolRegistry()
    registry.register(_ReadTool())

    with pytest.raises(ValueError, match="无 UI"):
        execute_run_tool(
            _Settings(), registry,
            {"tool_name": "WebSearch", "tool_args": {"query": "天气"}},
        )


def test_execute_run_tool_requires_settings_and_registry():
    """缺配置或缺注册表都必须明确失败。"""
    with pytest.raises(ValueError, match="全局配置"):
        execute_run_tool(None, ToolRegistry(), {"tool_name": "WebSearch"})
    with pytest.raises(ValueError, match="注册表"):
        execute_run_tool(_Settings(), None, {"tool_name": "WebSearch"})
