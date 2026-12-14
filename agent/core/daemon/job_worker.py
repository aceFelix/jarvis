"""定时任务动作的工作线程执行器。

为什么单独成模块：
- Hub 与 CLI 都要执行邮件/只读工具，但两者的事件出口不同（serve 事件队列 /
  终端播报）；把“执行 + 记结果 + 通知”收在一处，避免两份实现漂移；
- SMTP、HTTP、文件读取都是阻塞 IO，不能占调度器回调线程；本模块统一起
  daemon 工作线程；
- ``run_tool`` 的结果可能很长，通知里只放预览，避免把桌面气泡/TTS 撑爆。

分工：
- 本模块只执行“单步、已授权、确定性”的动作；
- 多步骤/条件等待仍由任务脊柱负责，不在这里调度。

@author aceFelix
"""

from __future__ import annotations

import logging
import re
import threading
from pathlib import Path
from typing import Any, Callable

from agent.core.daemon.job_actions import (
    ACTION_RUN_AGENT,
    ACTION_RUN_TOOL,
    ACTION_SEND_EMAIL,
    execute_run_agent,
    execute_run_tool,
    execute_send_email,
)
from agent.core.daemon.scheduler import ScheduleTask

logger = logging.getLogger(__name__)

#: 定时任务结果通知的协议 kind/标题（桌面壳按 kind 做差异化渲染）。
SCHEDULED_JOB_KIND = "scheduled_job"
SCHEDULED_JOB_TITLE = "定时任务"

#: 通知里保留的结果字符数；超过则完整结果落盘并给路径。
RESULT_PREVIEW_CHARS = 1200

#: run_tool 完整结果落盘目录（~/.jarvis/scheduled_results/<task_id>.txt）。
_RESULT_DIR = ".jarvis/scheduled_results"


def result_file(task_id: str) -> Path:
    """一个定时任务的结果文件路径；id 先清洗以防路径穿越。"""
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(task_id or "")) or "unknown"
    return Path.home() / _RESULT_DIR / f"{safe}.txt"


def save_tool_result(task_id: str, text: str) -> Path | None:
    """保存 run_tool 的完整结果；失败只记日志，不影响任务成功。"""
    try:
        path = result_file(task_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(text or ""), encoding="utf-8")
        return path
    except Exception as exc:  # noqa: BLE001 - 落盘失败只是少一份全文
        logger.warning("定时工具结果落盘失败 task=%s: %s", task_id, exc)
        return None


def read_tool_result(task_id: str, limit: int = 20000) -> str | None:
    """读取已落盘的 run_tool 结果；不存在返回 None。"""
    path = result_file(task_id)
    if not path.is_file():
        return None
    try:
        data = path.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return None
    if len(data) > limit:
        return data[:limit] + "\n…（结果过长，已截断）"
    return data


def preview_result(text: str, limit: int = RESULT_PREVIEW_CHARS) -> str:
    """把工具/邮件回执压缩成适合通知展示的一段文本。"""
    value = str(text or "").strip()
    if len(value) > limit:
        value = value[:limit] + "\n…（结果已截断）"
    return value or "(无输出)"


class ScheduledJobWorker:
    """执行定时任务的邮件 / 只读工具动作。

    用法::

        worker = ScheduledJobWorker(
            scheduler, settings,
            registry_provider=lambda: registry,
            emit=hub._emit,
        )
        worker.start(task)
    """

    def __init__(
        self,
        scheduler: Any,
        settings: Any,
        *,
        registry_provider: Callable[[], Any],
        emit: Callable[..., None],
    ) -> None:
        """
        Args:
            scheduler: 用于 ``note_result`` 的 Scheduler 实例。
            settings: 全局 Settings；None 时邮件/工具动作会明确失败。
            registry_provider: 返回当前 ToolRegistry 的回调；未就绪返回 None。
            emit: 通知回调，关键字参数 ``kind/title/text/task_id``；可接受
                ``speak``（桌面侧用它决定是否 TTS）。
        """
        self._scheduler = scheduler
        self._settings = settings
        self._registry_provider = registry_provider
        self._emit = emit

    def start(self, task: ScheduleTask) -> None:
        """起工作线程执行任务；调度器回调线程立即返回。"""
        threading.Thread(
            target=self._run,
            args=(task,),
            name=f"scheduled-{task.action or 'job'}",
            daemon=True,
        ).start()

    def _run(self, task: ScheduleTask) -> None:
        """执行并回报结果；任何异常都落 failed，不拖垮调度线程。"""
        try:
            summary = self._execute(task)
        except Exception as exc:  # noqa: BLE001 - 单任务失败不能打断调度器
            message = str(exc)
            self._scheduler.note_result(task.id, ok=False, message=message)
            logger.warning("定时任务失败 task=%s action=%s: %s",
                           task.id, task.action, message)
            self._emit(
                kind=SCHEDULED_JOB_KIND,
                title=SCHEDULED_JOB_TITLE,
                text=f"⏰ {task.content} 执行失败：{message}",
                task_id=task.id,
            )
            return

        self._scheduler.note_result(task.id, ok=True)
        logger.info("定时任务已执行 task=%s action=%s", task.id, task.action)
        result_path = None
        if task.action == ACTION_RUN_TOOL:
            result_path = save_tool_result(task.id, summary)
        text = f"⏰ {task.content} 已执行：{preview_result(summary)}"
        if result_path is not None and len(str(summary or "")) > RESULT_PREVIEW_CHARS:
            text += f"\n完整结果：{result_path}"
        self._emit(
            kind=SCHEDULED_JOB_KIND,
            title=SCHEDULED_JOB_TITLE,
            text=text,
            task_id=task.id,
            # 邮件回执很短可以朗读；工具结果可能是一篇报告，只上屏/通知。
            speak=(task.action == ACTION_SEND_EMAIL),
        )

    def _execute(self, task: ScheduleTask) -> str:
        """按 action 执行；未知动作明确失败，不静默跳过。"""
        if task.action == ACTION_SEND_EMAIL:
            if self._settings is None:
                raise RuntimeError("未加载全局配置，无法发送定时邮件")
            return execute_send_email(self._settings, task.payload)

        if task.action == ACTION_RUN_TOOL:
            if self._settings is None:
                raise RuntimeError("未加载全局配置，无法执行定时工具")
            registry = self._registry_provider()
            if registry is None:
                raise RuntimeError("工具注册表未就绪，无法执行定时工具")
            return execute_run_tool(self._settings, registry, task.payload)

        if task.action == ACTION_RUN_AGENT:
            if self._settings is None:
                raise RuntimeError("未加载全局配置，无法执行定时 Agent 目标")
            return execute_run_agent(self._settings, task.payload)

        raise RuntimeError(f"未知定时动作：{task.action}")
