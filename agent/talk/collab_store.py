"""S2 共享事件流：星期五与贾维斯之间的 append-only 会话事件。

设计约束（见 docs/plans/voice/talk-friday-jarvis-collaboration.md）：
- 只追加、不原地改；每条事件有单调 seq，便于双方按序重放；
- `visibility` 控制视图：voice=星期五可见，worker=贾维斯可见，all=双方；
- 线程安全：星期五在事件循环线程写，贾维斯在自己的后台线程写。

@author aceFelix
@since 2026-11-29
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SessionEvent:
    """一条不可变的会话事件。"""

    seq: int
    ts: float
    task_id: str | None
    source: str
    type: str
    payload: dict[str, Any] = field(default_factory=dict)
    visibility: str = "all"


class SessionEventStore:
    """append-only 事件存储；内存实现，进程退出即丢弃。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: list[SessionEvent] = []
        self._seq = 0

    def append(
        self,
        *,
        source: str,
        type: str,
        payload: dict[str, Any] | None = None,
        task_id: str | None = None,
        visibility: str = "all",
    ) -> SessionEvent:
        """追加一条事件并返回它；seq 从 1 开始单调递增。"""
        if visibility not in ("voice", "worker", "all"):
            raise ValueError(f"invalid visibility: {visibility}")
        with self._lock:
            self._seq += 1
            event = SessionEvent(
                seq=self._seq,
                ts=time.time(),
                task_id=task_id,
                source=source,
                type=type,
                payload=dict(payload or {}),
                visibility=visibility,
            )
            self._events.append(event)
            return event

    def snapshot(self, *, task_id: str | None = None, limit: int = 20) -> list[SessionEvent]:
        """取最近 N 条（可按 task_id 过滤）；返回副本，调用方不能改内部列表。"""
        with self._lock:
            items = [
                e for e in self._events
                if task_id is None or e.task_id == task_id
            ]
            return list(items[-max(0, int(limit)):])

    def events(
        self,
        *,
        task_id: str | None = None,
        after_seq: int = 0,
        visibility: str | None = None,
    ) -> list[SessionEvent]:
        """按 seq 游标取事件；visibility 用于各自视图过滤。"""
        with self._lock:
            return [
                e for e in self._events
                if e.seq > after_seq
                and (task_id is None or e.task_id == task_id)
                and (visibility is None or e.visibility in (visibility, "all"))
            ]

    def last_seq(self) -> int:
        """当前最大 seq（空存储为 0）。"""
        with self._lock:
            return self._seq
