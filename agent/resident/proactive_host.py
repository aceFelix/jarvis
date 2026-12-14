"""主动播报宿主：ProactiveHub + 本地队列 → 托盘气泡。

复用而非重写
------------
`serve/hub.py::ProactiveHub` 已经把 Scheduler / ProactiveEngine / DeadlineTracker
/ 感知总线 / 任务脊柱全部装配好，TTS 朗读由它的 ``_spawn_tts`` 自己起线程
（带串行锁与忙时跳过）。托盘进程与 serve 的唯一差别是事件出口：这里传一个
**本地 queue**，消费端把 ``proactive_notify`` 事件变成托盘气泡。

语音会话进行中 ``busy_probe`` 返回 True，hub 只投事件不朗读——不抢麦。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from typing import Any

from agent.config.settings import Settings


class ProactiveHost:
    """托盘侧的主动播报宿主（生命周期：start → ... → stop）。"""

    def __init__(
        self,
        settings: Settings,
        log: Any,
        *,
        on_notify: Callable[[str, str, str], None],
        busy_probe: Callable[[], bool] | None = None,
    ) -> None:
        """
        Args:
            settings: 全局配置。
            log: 常驻 Logger。
            on_notify: ``(kind, title, text)`` 回调（app 接到 Qt 信号弹气泡）。
            busy_probe: 语音是否在进行；True 时 hub 跳过 TTS 朗读。
        """
        self._log = log
        self._on_notify = on_notify
        self._queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._hub: Any = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        # 延迟构造：ProactiveHub 读配置、建调度器，失败要能如实降级
        from agent.serve.hub import ProactiveHub

        self._hub = ProactiveHub(settings, self._queue, busy_probe=busy_probe)

    def start(self) -> bool:
        """启动调度/感知/任务脊柱与队列消费线程。

        Returns:
            True = 已启动；False = hub 启动失败（已记日志，托盘照常可用）。
        """
        try:
            self._hub.start()
        except Exception:  # noqa: BLE001 - 播报是增强能力，不能拖垮托盘
            self._log.exception("主动播报启动失败（托盘其余功能不受影响）")
            return False
        self._thread = threading.Thread(
            target=self._consume, name="resident-proactive", daemon=True
        )
        self._thread.start()
        self._log.info("主动播报已启动（Scheduler / 感知 / 任务脊柱按配置装配）")
        return True

    @property
    def scheduler(self) -> Any:
        """hub 内部的 Scheduler（registry_hook 注册提醒工具用）。"""
        return self._hub.scheduler

    @property
    def deadline_tracker(self) -> Any:
        """hub 内部的 DeadlineTracker（registry_hook 注册截止日期工具用）。"""
        return self._hub.deadline_tracker

    def attach_tool_registry(self, registry: Any) -> None:
        """把引擎工具表转挂给 hub，供定时 run_tool 执行前复验。"""
        self._hub.attach_tool_registry(registry)

    def stop(self) -> None:
        """停止消费线程与 hub（幂等；退出路径必须调用）。"""
        self._stop.set()
        try:
            self._hub.stop()
        except Exception:  # noqa: BLE001 - 停机失败只记日志
            self._log.exception("主动播报停止异常")

    def _consume(self) -> None:
        """消费本地队列：只认 proactive_notify，其余事件记 debug。"""
        from agent.serve import protocol

        while not self._stop.wait(0.3):
            try:
                event = self._queue.get(timeout=0.3)
            except queue.Empty:
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") != protocol.EVT_PROACTIVE_NOTIFY:
                self._log.debug("忽略非播报事件：%s", event.get("type"))
                continue
            payload = event.get("payload") or {}
            kind = str(payload.get("kind") or "")
            title = str(payload.get("title") or "贾维斯")
            text = str(payload.get("text") or "")
            if not text:
                continue
            self._log.info("播报[%s] %s", kind, text)
            try:
                self._on_notify(kind, title, text)
            except Exception:  # noqa: BLE001 - 单个回调失败不拖垮消费线程
                self._log.exception("播报回调异常")
