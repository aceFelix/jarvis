"""ScheduleJob / UpdateSchedule / ListSchedule 工具测试。

覆盖：
- 提醒与邮件的创建、payload 归一化、默认错过策略；
- 非法动作/时间/参数/凭据的拒绝；
- 改期、暂停、恢复、立即执行、取消的状态迁移；
- 列表展示动作与暂停状态。

调度器使用真实实例，持久化文件重定向到 tmp_path；时间用真实时钟，
只构造“未来/过去”的相对时间，避免依赖具体日期。

@author aceFelix
"""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from agent.core.context import ToolContext
from agent.core.daemon.job_actions import validate_job
from agent.core.daemon.scheduler import (
    STATUS_CANCELLED,
    STATUS_PAUSED,
    STATUS_PENDING,
    Scheduler,
)
from agent.core.result import PermissionBehavior, PermissionResult, ToolResult
from agent.core.tool import Tool, ToolRegistry
from agent.tools.extensions.schedule_tool import (
    CancelScheduleTool,
    ListScheduleTool,
    ScheduleJobTool,
    UpdateScheduleTool,
)


@pytest.fixture
def scheduler(monkeypatch, tmp_path):
    """真实 Scheduler + tmp 持久化，不碰用户主目录。"""
    import agent.core.daemon.scheduler as mod

    monkeypatch.setattr(mod, "_schedule_file", lambda: tmp_path / "schedule.json")
    return Scheduler(on_fire=lambda task: None)


@pytest.fixture
def ctx(tmp_path):
    return ToolContext(workdir=str(tmp_path), messages=[])


def _future(**kwargs) -> str:
    """未来 1 小时的 ISO 时间（秒级，避免微秒导致的边界抖动）。"""
    delta = kwargs.pop("hours", 1)
    return (datetime.now() + timedelta(hours=delta)).isoformat(timespec="seconds")


class _ReadTool(Tool):
    """run_tool 白名单替身工具。"""

    name = "WebSearch"
    description = "搜索"
    input_schema = {"type": "object", "properties": {}}

    def __init__(self, *, read_only: bool = True) -> None:
        self._read_only = read_only

    def is_read_only(self, args):
        return self._read_only

    def check_permissions(self, args, ctx):
        return PermissionResult.allow("只读")

    async def call(self, args, ctx):
        return ToolResult(data="ok")


class _AskTool(_ReadTool):
    """执行时需要确认的只读工具：不能创建为无人值守任务。"""

    def check_permissions(self, args, ctx):
        return PermissionResult.ask("需要确认")


# ---------------------------------------------------------------------------
# ScheduleJob
# ---------------------------------------------------------------------------


async def test_schedule_remind_creates_job(scheduler, ctx):
    """remind 创建 action=remind 的任务，默认 catchup。"""
    tool = ScheduleJobTool(scheduler)
    result = await tool.call(
        {"action": "remind", "trigger_at": _future(), "content": "开会"}, ctx,
    )

    assert result.is_error is False
    task = scheduler.list_pending()[0]
    assert task.content == "开会"
    assert task.action == "remind"
    assert task.payload == {}
    assert task.miss_policy == "catchup"


async def test_schedule_email_normalizes_payload_and_defaults_skip(scheduler, ctx):
    """邮件 payload 只保留已知字段，默认 skip，未知字段（含凭据）被丢弃。"""
    tool = ScheduleJobTool(scheduler)
    result = await tool.call(
        {
            "action": "send_email",
            "trigger_at": _future(),
            "to": "  me@x.com ",
            "cc": "",
            "subject": "  周报 ",
            "body": "  正文 ",
            "attachments": [" a.pdf ", ""],
            "password": "should-not-land",
        },
        ctx,
    )

    assert result.is_error is False
    task = scheduler.list_pending()[0]
    assert task.action == "send_email"
    assert task.miss_policy == "skip"
    assert task.payload == {
        "to": "me@x.com",
        "cc": "",
        "bcc": "",
        "subject": "周报",
        "body": "正文",
        "attachments": ["a.pdf"],
    }


async def test_schedule_email_allows_weekly_repeat(scheduler, ctx):
    """重复邮件是通用定时能力的一部分，创建时保留 repeat。"""
    tool = ScheduleJobTool(scheduler)
    result = await tool.call(
        {
            "action": "send_email",
            "trigger_at": _future(hours=24),
            "repeat": "weekly",
            "subject": "周报",
            "body": "正文",
        },
        ctx,
    )

    assert result.is_error is False
    assert scheduler.list_pending()[0].repeat == "weekly"


async def test_schedule_email_rejects_non_skip_miss_policy(scheduler, ctx):
    """定时邮件固定 skip，不允许模型改成 run_once 导致晚发。"""
    tool = ScheduleJobTool(scheduler)
    args = {
        "action": "send_email",
        "trigger_at": _future(hours=1),
        "subject": "起床",
        "body": "正文",
        "miss_policy": "run_once",
    }

    perm = tool.check_permissions(args, ctx)
    assert perm.behavior == PermissionBehavior.DENY

    result = await tool.call(args, ctx)
    assert result.is_error is True
    assert "固定使用 miss_policy=skip" in str(result.data)


async def test_schedule_run_agent_requires_tasks_enabled(scheduler, tmp_path):
    """run_agent 需要任务脊柱已启用；未启用时在确认前就拒绝。"""
    enabled_ctx = ToolContext(
        workdir=str(tmp_path), messages=[],
        settings=SimpleNamespace(tasks_enabled=True),
    )
    tool = ScheduleJobTool(scheduler)
    args = {
        "action": "run_agent",
        "trigger_at": _future(hours=12),
        "goal": "整理昨天的邮件并列出今天待办",
        "steps": ["搜索昨天的邮件", "总结并列出待办"],
    }

    result = await tool.call(args, enabled_ctx)
    assert result.is_error is False
    task = scheduler.list_pending()[0]
    assert task.action == "run_agent"
    assert task.payload["goal"].startswith("整理昨天")
    assert task.payload["steps"] == ["搜索昨天的邮件", "总结并列出待办"]
    assert task.miss_policy == "run_once"

    disabled_ctx = ToolContext(
        workdir=str(tmp_path), messages=[],
        settings=SimpleNamespace(tasks_enabled=False),
    )
    perm = tool.check_permissions(args, disabled_ctx)
    assert perm.behavior == PermissionBehavior.DENY
    denied = await tool.call(args, disabled_ctx)
    assert denied.is_error is True
    assert "任务脊柱未启用" in str(denied.data)


async def test_schedule_run_tool_creates_job(scheduler, ctx):
    """run_tool 只接受白名单只读工具，payload 冻结工具名与参数。"""
    registry = ToolRegistry()
    registry.register(_ReadTool())
    tool = ScheduleJobTool(scheduler, registry=registry)

    result = await tool.call(
        {
            "action": "run_tool",
            "trigger_at": _future(),
            "content": "查天气",
            "tool_name": "WebSearch",
            "tool_args": {"query": "天气"},
        },
        ctx,
    )

    assert result.is_error is False
    task = scheduler.list_pending()[0]
    assert task.action == "run_tool"
    assert task.payload == {"tool_name": "WebSearch", "tool_args": {"query": "天气"}}
    assert task.miss_policy == "run_once"


async def test_schedule_run_tool_rejects_non_readonly_or_missing(scheduler, ctx):
    """非只读 / 不在注册表的工具都不能创建定时任务。"""
    writable = ToolRegistry()
    writable.register(_ReadTool(read_only=False))
    tool = ScheduleJobTool(scheduler, registry=writable)
    result = await tool.call(
        {
            "action": "run_tool", "trigger_at": _future(),
            "content": "写文件", "tool_name": "WebSearch", "tool_args": {},
        },
        ctx,
    )
    assert result.is_error is True and "只读" in str(result.data)

    missing = ScheduleJobTool(scheduler, registry=ToolRegistry())
    result = await missing.call(
        {
            "action": "run_tool", "trigger_at": _future(),
            "content": "查天气", "tool_name": "WebSearch", "tool_args": {},
        },
        ctx,
    )
    assert result.is_error is True and "没有工具" in str(result.data)

    asks = ToolRegistry()
    asks.register(_AskTool())
    ask_tool = ScheduleJobTool(scheduler, registry=asks)
    result = await ask_tool.call(
        {
            "action": "run_tool", "trigger_at": _future(),
            "content": "查天气", "tool_name": "WebSearch", "tool_args": {},
        },
        ctx,
    )
    assert result.is_error is True and "需要确认" in str(result.data)


async def test_schedule_job_rejects_bad_inputs(scheduler, ctx):
    """未知动作、缺主题/正文、过去时间、非法 repeat 都要在创建时拒绝。"""
    tool = ScheduleJobTool(scheduler)

    bad_action = await tool.call(
        {"action": "run_tool", "trigger_at": _future(), "content": "x"}, ctx,
    )
    assert bad_action.is_error is True

    no_subject = await tool.call(
        {"action": "send_email", "trigger_at": _future(), "body": "b"}, ctx,
    )
    assert no_subject.is_error is True and "subject" in str(no_subject.data)

    past = (datetime.now() - timedelta(minutes=1)).isoformat(timespec="seconds")
    past_result = await tool.call(
        {"action": "remind", "trigger_at": past, "content": "x", "repeat": "once"}, ctx,
    )
    assert past_result.is_error is True and "已过去" in str(past_result.data)

    bad_repeat = await tool.call(
        {"action": "remind", "trigger_at": _future(), "content": "x", "repeat": "hourly"}, ctx,
    )
    assert bad_repeat.is_error is True


def test_validate_job_rejects_credentials():
    """任何动作的 payload 都不允许出现 password/secret/token 一类字段。"""
    error = validate_job(
        "send_email",
        payload={"subject": "s", "body": "b", "smtp_password": "x"},
    )
    assert error is not None and "凭据" in error


# ---------------------------------------------------------------------------
# UpdateSchedule / CancelSchedule
# ---------------------------------------------------------------------------


async def test_update_schedule_pause_resume_reschedule_run_now(scheduler, ctx):
    """改期 / 暂停 / 恢复 / 立即执行的完整状态迁移。"""
    tool = UpdateScheduleTool(scheduler)
    task = scheduler.add_task(content="周报", trigger_at=_future(hours=2))

    paused = await tool.call(
        {"task_id": task.id, "operation": "pause"}, ctx,
    )
    assert paused.is_error is False and task.status == STATUS_PAUSED

    resumed = await tool.call(
        {"task_id": task.id, "operation": "resume"}, ctx,
    )
    assert resumed.is_error is False and task.status == STATUS_PENDING

    new_time = _future(hours=3)
    moved = await tool.call(
        {"task_id": task.id, "operation": "reschedule", "trigger_at": new_time}, ctx,
    )
    assert moved.is_error is False
    assert task.trigger_at == new_time.replace("T", "T")

    now_run = await tool.call(
        {"task_id": task.id, "operation": "run_now"}, ctx,
    )
    assert now_run.is_error is False
    assert task.status == STATUS_PENDING
    assert datetime.fromisoformat(task.trigger_at) <= datetime.now() + timedelta(seconds=2)


async def test_update_schedule_rejects_missing_or_terminal(scheduler, ctx):
    """缺 task_id / 非法 operation / 已结束任务都要明确报错。"""
    tool = UpdateScheduleTool(scheduler)
    task = scheduler.add_task(content="x", trigger_at=_future())

    assert (await tool.call({"operation": "pause"}, ctx)).is_error is True
    assert (
        await tool.call({"task_id": task.id, "operation": "explode"}, ctx)
    ).is_error is True

    task.status = STATUS_CANCELLED
    assert (
        await tool.call({"task_id": task.id, "operation": "resume"}, ctx)
    ).is_error is True


async def test_cancel_paused_task(scheduler, ctx):
    """暂停中的任务也应允许取消。"""
    task = scheduler.add_task(content="x", trigger_at=_future())
    scheduler.pause_task(task.id)

    result = await CancelScheduleTool(scheduler).call({"task_id": task.id}, ctx)

    assert result.is_error is False
    assert task.status == STATUS_CANCELLED


# ---------------------------------------------------------------------------
# ListSchedule
# ---------------------------------------------------------------------------


async def test_list_schedule_shows_action_and_paused(scheduler, ctx):
    """默认列表展示动作标签与暂停状态，便于用户恢复。"""
    remind = scheduler.add_task(content="开会", trigger_at=_future(hours=1))
    email = scheduler.add_task(
        content="周报", trigger_at=_future(hours=2),
        action="send_email", payload={"subject": "s", "body": "b"},
    )
    tool_job = scheduler.add_task(
        content="查天气", trigger_at=_future(hours=3),
        action="run_tool",
        payload={"tool_name": "WebSearch", "tool_args": {"query": "天气"}},
    )
    scheduler.pause_task(remind.id)

    result = await ListScheduleTool(scheduler).call({}, ctx)

    assert result.is_error is False
    text = str(result.data)
    assert "提醒" in text and "邮件" in text and "工具" in text
    assert "⏸" in text
    assert remind.id in text and email.id in text and tool_job.id in text
