"""``/schedule`` 命令测试：列表、生命周期操作、结果查看与路由注册。

@author aceFelix
"""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from agent.commands.handlers import schedule_commands
from agent.commands.handlers.schedule_commands import handle_schedule
from agent.core.daemon.scheduler import Scheduler


class _UI:
    def __init__(self) -> None:
        self.infos: list[str] = []
        self.warns: list[str] = []

    def info(self, text: str) -> None:
        self.infos.append(text)

    def warn(self, text: str) -> None:
        self.warns.append(text)


@pytest.fixture
def scheduler(monkeypatch, tmp_path):
    import agent.core.daemon.scheduler as mod

    monkeypatch.setattr(mod, "_schedule_file", lambda: tmp_path / "schedule.json")
    return Scheduler(on_fire=lambda task: None)


def _ctx(scheduler=None):
    return SimpleNamespace(ui=_UI(), scheduler=scheduler)


def _future(hours: int = 1) -> str:
    return (datetime.now() + timedelta(hours=hours)).isoformat(timespec="seconds")


def test_without_scheduler_warns():
    ctx = _ctx(None)
    assert handle_schedule(ctx, "/schedule") is True
    assert any("未装配调度器" in w for w in ctx.ui.warns)


def test_empty_list():
    scheduler = Scheduler(on_fire=lambda task: None)
    ctx = _ctx(scheduler)
    handle_schedule(ctx, "/schedule")
    assert "当前没有定时任务" in "\n".join(ctx.ui.infos)


def test_list_shows_action_status_and_ids(scheduler):
    remind = scheduler.add_task(content="开会", trigger_at=_future(1))
    scheduler.pause_task(remind.id)
    email = scheduler.add_task(
        content="周报", trigger_at=_future(2),
        action="send_email", payload={"subject": "s", "body": "b"},
    )
    ctx = _ctx(scheduler)

    handle_schedule(ctx, "/schedule")

    text = "\n".join(ctx.ui.infos)
    assert "提醒" in text and "邮件" in text
    assert "⏸" in text
    assert remind.id in text and email.id in text


def test_pause_resume_reschedule_run_cancel_by_prefix(scheduler):
    task = scheduler.add_task(content="开会", trigger_at=_future(2))
    prefix = task.id[:6]
    ctx = _ctx(scheduler)

    handle_schedule(ctx, f"/schedule pause {prefix}")
    assert task.status == "paused"

    handle_schedule(ctx, f"/schedule resume {prefix}")
    assert task.status == "pending"

    target = _future(5)
    handle_schedule(ctx, f"/schedule reschedule {prefix} {target}")
    assert task.trigger_at == target

    handle_schedule(ctx, f"/schedule run {prefix}")
    assert task.status == "pending"
    assert datetime.fromisoformat(task.trigger_at) <= datetime.now() + timedelta(seconds=2)

    handle_schedule(ctx, f"/schedule cancel {prefix}")
    assert task.status == "cancelled"


def test_unknown_id_and_unknown_subcommand_warn(scheduler):
    ctx = _ctx(scheduler)
    handle_schedule(ctx, "/schedule pause deadbeef")
    assert any("未找到任务" in w for w in ctx.ui.warns)

    handle_schedule(ctx, "/schedule explode")
    assert any("未知子命令" in w for w in ctx.ui.warns)


def test_result_reads_run_tool_output(scheduler, monkeypatch):
    task = scheduler.add_task(
        content="查天气", trigger_at=_future(),
        action="run_tool",
        payload={"tool_name": "WebSearch", "tool_args": {}},
    )
    monkeypatch.setattr(
        schedule_commands, "read_tool_result",
        lambda task_id: f"完整结果 for {task_id}",
    )
    ctx = _ctx(scheduler)

    handle_schedule(ctx, f"/schedule result {task.id[:6]}")

    assert f"完整结果 for {task.id}" in "\n".join(ctx.ui.infos)


def test_result_rejects_non_tool_task(scheduler):
    task = scheduler.add_task(content="开会", trigger_at=_future())
    ctx = _ctx(scheduler)
    handle_schedule(ctx, f"/schedule result {task.id[:6]}")
    assert any("不是 run_tool" in w for w in ctx.ui.warns)


def test_command_is_routed():
    from agent.commands.router import COMMAND_HANDLERS, PREFIX_HANDLERS

    assert COMMAND_HANDLERS["/schedule"] is handle_schedule
    assert any(prefix == "/schedule " for prefix, _ in PREFIX_HANDLERS)
