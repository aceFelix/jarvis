"""定时任务列表的共用渲染（ListSchedule 工具与 /schedule 命令共用）。

两处各自拼一遍状态图标/动作标签/重复描述，迟早漂移；把展示口径收在一处。
只依赖 scheduler 的任务对象与 job_actions 的标签函数，不碰 UI。

@author aceFelix
"""

from __future__ import annotations

from agent.core.daemon.job_actions import action_label
from agent.core.daemon.scheduler import ScheduleTask

_STATUS_ICONS = {
    "pending": "⏳",
    "running": "…",
    "paused": "⏸",
    "fired": "✓",
    "failed": "✗",
    "skipped": "⏭",
    "cancelled": "✗",
}

_REPEAT_DESC = {
    "once": "",
    "daily": "（每天）",
    "weekly": "（每周）",
}


def format_task_line(task: ScheduleTask, index: int | None = None) -> str:
    """把一个任务渲染成一行（含可选备注/错误子行）。"""
    status = _STATUS_ICONS.get(task.status, "?")
    action = action_label(task.action)
    repeat = _REPEAT_DESC.get(task.repeat, "")
    prefix = f"{index}. " if index is not None else ""
    note = f"\n   备注: {task.note}" if task.note else ""
    error = f"\n   错误: {task.last_error}" if task.last_error else ""
    return (
        f"{prefix}{status} [{action}] {task.trigger_at} {task.content}{repeat}"
        f" (ID: {task.id}){note}{error}"
    )
