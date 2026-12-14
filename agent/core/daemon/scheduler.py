"""定时任务调度器 —— 贾维斯的"生物钟"。

阶段五第三刀（主动感知）的核心基础设施。让贾维斯能在指定时间主动行动，
而不是被动等用户提问。

核心概念:
1. **ScheduleTask**: 一个定时任务（产品层称 ScheduledJob）。含触发时间、
   标题、动作、冻结参数、重复模式与状态。
2. **Scheduler**: 后台线程，每秒检查到期任务，触发回调。持久化到
   ``~/.jarvis/schedule.json``，daemon 重启不丢失任务。
3. **重复模式**: 一次性（once）、每日（daily）、每周（weekly）。
   到期触发后，重复任务自动计算下一次触发时间。

工作流:
    用户对贾维斯说"明天下午3点发这封邮件"
      → 主 agent 调 ScheduleJobTool
      → LLM 把自然语言时间转成 ISO 时间字符串
      → 工具校验动作与参数，创建 ScheduleTask 加入 Scheduler
      → Scheduler 后台线程轮询，到点领取任务
      → 回调按 action 分派执行（提醒播报 / SMTP / 后续受控动作）
      → 一次性任务标记 fired/failed；重复任务顺延到下一次

设计要点:
- **线程安全**: _lock 保护 _tasks 列表（后台线程读写 + 工具线程增删）
- **跨进程单次领取**: 到点任务在文件锁内重新读盘并写回状态，CLI 与 serve
  同时在线时同一任务只会被一个进程执行
- **原子持久化**: 临时文件 + os.replace；写到一半崩溃不会留下坏 JSON
- **中断恢复**: 启动时把 running 任务标记 failed，不把崩溃伪装成成功
- **错过补偿**: 一次性任务按 miss_policy 处理（catchup/run_once/skip）
- **轻量**: 用 threading.Thread + time.sleep 轮询，不引入第三方调度库

@author aceFelix
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from agent.core.daemon.job_actions import (
    ACTION_REMIND,
    ACTION_SEND_EMAIL,
    MISS_CATCHUP,
    MISS_NOTIFY,
    MISS_POLICIES,
    MISS_RUN_ONCE,
    MISS_SKIP,
    REPEAT_DAILY,
    REPEAT_ONCE,
    REPEAT_WEEKLY,
    REPEATS,
    default_miss_policy,
    is_known_action,
)
from agent.utils.filelock import file_lock

logger = logging.getLogger(__name__)

# ---- 任务状态 ----

STATUS_PENDING = "pending"      # 待触发
STATUS_RUNNING = "running"      # 已领取，动作执行中
STATUS_FIRED = "fired"          # 一次性任务执行成功
STATUS_FAILED = "failed"        # 一次性任务执行失败/中断
STATUS_SKIPPED = "skipped"      # 错过且策略不补发
STATUS_CANCELLED = "cancelled"  # 用户取消
STATUS_PAUSED = "paused"        # 用户暂停

#: 仍在生命周期内、需要被 list_active 展示的状态。
ACTIVE_STATUSES = (STATUS_PENDING, STATUS_PAUSED, STATUS_RUNNING)

#: running 任务的租约（秒）。超过这个时间仍未回报，视为执行进程已退出/卡死。
#: 取 10 分钟：SMTP 超时 30s、提醒播报是秒级，正常动作不会占用这么久。
RUNNING_LEASE_SEC = 600


# ---------------------------------------------------------------------------
# 任务数据模型
# ---------------------------------------------------------------------------


@dataclass
class ScheduleTask:
    """一个定时任务（ScheduledJob）。

    Attributes:
        id: 任务唯一 ID（uuid hex）。
        trigger_at: 触发时间（ISO 8601 字符串，如 "2026-06-20T15:00:00"）。
        content: 任务标题/提醒正文（列表、通知使用）。
        repeat: 重复模式。"once"=一次性, "daily"=每日, "weekly"=每周。
            重复任务触发后自动计算下次时间。
        status: 任务状态。pending / running / fired / failed / skipped /
            cancelled / paused。
        created_at: 创建时间（ISO 字符串）。
        note: 备注（可选，LLM 可附加说明；内部任务也用它做标记）。
        action: 到点执行的动作（remind / send_email；P2 扩展 run_tool / run_agent）。
        payload: 冻结的动作参数；不得包含密码/凭据。
        miss_policy: 错过策略（catchup / run_once / skip；P2 预留 notify）。
        permission_scope: 创建时确认的授权范围，仅作审计。
        last_error: 最近一次执行失败或错过的原因。
        acknowledged: 用户是否已确认此提醒（P2-3 提醒升级机制）。
        escalate_count: 已升级（重复通知）次数。
        max_escalate: 最大升级次数（超过后停止重复通知，避免轰炸）。
        last_fired_at: 上次触发时间（ISO 字符串，用于计算升级间隔）。
    """

    id: str = ""
    trigger_at: str = ""
    content: str = ""
    repeat: str = "once"  # once / daily / weekly
    status: str = STATUS_PENDING
    created_at: str = ""
    note: str = ""
    # 通用定时执行：旧任务缺省 remind，保证 schedule.json 向后兼容。
    action: str = ACTION_REMIND
    payload: dict[str, Any] = field(default_factory=dict)
    miss_policy: str = MISS_CATCHUP
    permission_scope: dict[str, Any] = field(default_factory=dict)
    last_error: str = ""
    # P2-3 提醒升级/确认机制
    acknowledged: bool = False
    escalate_count: int = 0
    max_escalate: int = 3
    last_fired_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ScheduleTask:
        action = str(d.get("action") or ACTION_REMIND)
        return cls(
            id=d.get("id", ""),
            trigger_at=d.get("trigger_at", ""),
            content=d.get("content", ""),
            repeat=str(d.get("repeat") or REPEAT_ONCE),
            status=str(d.get("status") or STATUS_PENDING),
            created_at=d.get("created_at", ""),
            note=d.get("note", ""),
            action=action,
            payload=dict(d.get("payload")) if isinstance(d.get("payload"), dict) else {},
            miss_policy=str(d.get("miss_policy") or default_miss_policy(action)),
            permission_scope=dict(d.get("permission_scope"))
            if isinstance(d.get("permission_scope"), dict) else {},
            last_error=str(d.get("last_error") or ""),
            acknowledged=d.get("acknowledged", False),
            escalate_count=d.get("escalate_count", 0),
            max_escalate=d.get("max_escalate", 3),
            last_fired_at=d.get("last_fired_at", ""),
        )

    @property
    def trigger_time(self) -> datetime | None:
        """解析 trigger_at 为 datetime 对象。失败返回 None。"""
        if not self.trigger_at:
            return None
        try:
            return datetime.fromisoformat(self.trigger_at)
        except (ValueError, TypeError):
            return None


# ---------------------------------------------------------------------------
# 调度器
# ---------------------------------------------------------------------------


def _schedule_file() -> Path:
    """定时任务持久化文件路径: ~/.jarvis/schedule.json"""
    return Path.home() / ".jarvis" / "schedule.json"


def _lock_file() -> Path:
    """跨进程锁文件：与 schedule.json 同目录。"""
    path = _schedule_file()
    return path.with_name(path.name + ".lock")


class Scheduler:
    """定时任务调度器。

    后台 daemon 线程每秒检查到期任务，触发回调。

    用法::

        scheduler = Scheduler(on_fire=lambda task: print(f"提醒: {task.content}"))
        scheduler.start()
        scheduler.add_task(content="开会", trigger_at="2026-06-20T15:00:00")
        # ... daemon 运行中 ...
        scheduler.stop()
    """

    def __init__(self, on_fire: Callable[[ScheduleTask], None]) -> None:
        """
        Args:
            on_fire: 任务到期触发的回调。接收 ScheduleTask 参数。
                回调在调度器线程执行，应快速返回（重活另起线程）。
        """
        self._on_fire = on_fire
        self._tasks: list[ScheduleTask] = []
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._started = False

    # ---- 生命周期 ----

    def start(self) -> None:
        """启动调度器后台线程。加载持久化任务，开始轮询。"""
        if self._started:
            return
        self._started = True
        self._load()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="jarvis-scheduler")
        self._thread.start()

    def stop(self) -> None:
        """停止调度器。"""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        self._started = False

    # ---- 任务管理 ----

    def add_task(
        self,
        *,
        content: str,
        trigger_at: str | datetime,
        repeat: str = REPEAT_ONCE,
        note: str = "",
        action: str = ACTION_REMIND,
        payload: dict[str, Any] | None = None,
        miss_policy: str | None = None,
        permission_scope: dict[str, Any] | None = None,
    ) -> ScheduleTask:
        """添加一个定时任务。

        Args:
            content: 任务标题（人类可读，列表/通知使用）。
            trigger_at: 触发时间。ISO 字符串或 datetime 对象。
            repeat: "once" / "daily" / "weekly"。
            note: 备注。
            action: 到点执行的动作；P1 支持 remind / send_email。
            payload: 冻结的动作参数。
            miss_policy: 错过策略；None 时按动作默认值（remind=catchup,
                send_email=skip）。
            permission_scope: 创建时确认的授权范围。

        Returns: 创建的 ScheduleTask。

        Raises:
            ValueError: action / repeat / miss_policy 不在白名单内。
        """
        action = str(action or ACTION_REMIND)
        repeat = str(repeat or REPEAT_ONCE)
        policy = str(miss_policy or default_miss_policy(action))

        if not is_known_action(action):
            raise ValueError(f"未知定时动作: {action}")
        if repeat not in REPEATS:
            raise ValueError(f"repeat 必须是 {'/'.join(REPEATS)}，收到: {repeat}")
        if policy not in MISS_POLICIES:
            raise ValueError(f"miss_policy 必须是 {'/'.join(MISS_POLICIES)}，收到: {policy}")

        if isinstance(trigger_at, datetime):
            trigger_at = trigger_at.strftime("%Y-%m-%dT%H:%M:%S")

        task = ScheduleTask(
            id=uuid.uuid4().hex[:12],
            trigger_at=trigger_at,
            content=content,
            repeat=repeat,
            status=STATUS_PENDING,
            created_at=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            note=note,
            action=action,
            payload=dict(payload or {}),
            miss_policy=policy,
            permission_scope=dict(permission_scope or {}),
        )

        with self._lock:
            self._tasks.append(task)
            self._save()
        return task

    def cancel_task(self, task_id: str) -> bool:
        """取消一个任务。返回是否找到并取消成功。

        只允许取消 pending / paused；running 表示动作已经交给执行器，
        此时停不下来，不能给用户“已取消”的假象。
        """
        with self._lock:
            for t in self._tasks:
                if t.id == task_id and t.status in (STATUS_PENDING, STATUS_PAUSED):
                    t.status = STATUS_CANCELLED
                    self._save()
                    return True
        return False

    def pause_task(self, task_id: str) -> bool:
        """暂停一个 pending 任务。返回是否找到。"""
        with self._lock:
            for t in self._tasks:
                if t.id == task_id and t.status == STATUS_PENDING:
                    t.status = STATUS_PAUSED
                    self._save()
                    return True
        return False

    def resume_task(self, task_id: str) -> bool:
        """恢复一个 paused 任务。返回是否找到。

        错过时间的任务保持 pending，由下一拍按正常触发流程执行一次；
        重复任务随后会把下次时间推进到未来，不会连续轰炸。
        """
        with self._lock:
            for t in self._tasks:
                if t.id == task_id and t.status == STATUS_PAUSED:
                    t.status = STATUS_PENDING
                    t.last_error = ""
                    self._save()
                    return True
        return False

    def reschedule_task(self, task_id: str, trigger_at: str | datetime) -> bool:
        """改期一个 pending / paused 任务。返回是否找到。

        Raises:
            ValueError: 时间格式非法或已经过去。
        """
        if isinstance(trigger_at, datetime):
            target = trigger_at
        else:
            try:
                target = datetime.fromisoformat(str(trigger_at))
            except (ValueError, TypeError) as exc:
                raise ValueError(f"trigger_at 格式错误: {trigger_at}") from exc
        if target <= datetime.now():
            raise ValueError(f"触发时间 {target.isoformat()} 已过去，请设置未来时间")

        value = target.strftime("%Y-%m-%dT%H:%M:%S")
        with self._lock:
            for t in self._tasks:
                if t.id == task_id and t.status in (STATUS_PENDING, STATUS_PAUSED):
                    t.trigger_at = value
                    t.last_error = ""
                    self._save()
                    return True
        return False

    def run_now(self, task_id: str) -> bool:
        """把一个 pending / paused 任务的触发时间改到现在，由下一拍执行。"""
        value = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        with self._lock:
            for t in self._tasks:
                if t.id == task_id and t.status in (STATUS_PENDING, STATUS_PAUSED):
                    t.trigger_at = value
                    t.status = STATUS_PENDING
                    t.last_error = ""
                    self._save()
                    return True
        return False

    def list_pending(self) -> list[ScheduleTask]:
        """列出所有待触发任务（按触发时间排序）。"""
        with self._lock:
            pending = [t for t in self._tasks if t.status == STATUS_PENDING]
        pending.sort(key=lambda t: t.trigger_at)
        return pending

    def list_active(self) -> list[ScheduleTask]:
        """列出仍在生命周期内的任务（pending / paused / running）。"""
        with self._lock:
            active = [t for t in self._tasks if t.status in ACTIVE_STATUSES]
        active.sort(key=lambda t: t.trigger_at)
        return active

    def list_all(self) -> list[ScheduleTask]:
        """列出所有任务（含已触发/已取消）。"""
        with self._lock:
            return list(self._tasks)

    def note_result(self, task_id: str, *, ok: bool, message: str = "") -> None:
        """记录一次动作执行结果。

        一次性任务领取时是 running：成功落 fired，失败落 failed；
        重复任务保持 pending，只记 last_error，避免“本次失败”打断下次调度。
        """
        with self._lock:
            for task in self._tasks:
                if task.id != task_id:
                    continue
                if ok:
                    task.last_error = ""
                    if task.repeat == REPEAT_ONCE and task.status in (
                        STATUS_RUNNING, STATUS_FIRED,
                    ):
                        task.status = STATUS_FIRED
                else:
                    task.last_error = str(message)[:500]
                    if task.repeat == REPEAT_ONCE and task.status in (
                        STATUS_RUNNING, STATUS_FIRED,
                    ):
                        task.status = STATUS_FAILED
                self._save()
                return

    def acknowledge(self, task_id: str) -> bool:
        """确认一个提醒任务（停止升级重复通知）。返回是否找到。"""
        with self._lock:
            for t in self._tasks:
                if t.id == task_id:
                    t.acknowledged = True
                    self._save()
                    return True
        return False

    def get_unacknowledged_fired(self) -> list[ScheduleTask]:
        """获取已触发但未确认的任务（用于升级检查）。"""
        with self._lock:
            return [
                t for t in self._tasks
                if t.status == STATUS_FIRED and not t.acknowledged
                and t.escalate_count < t.max_escalate
            ]

    def clear_completed(self, keep_recent: int = 50) -> int:
        """清理已结束任务，保留最近 keep_recent 条记录。

        仍在生命周期内的 pending / paused / running 一律保留。

        Returns: 清理的数量。
        """
        with self._lock:
            before = len(self._tasks)
            active = [t for t in self._tasks if t.status in ACTIVE_STATUSES]
            done = [t for t in self._tasks if t.status not in ACTIVE_STATUSES]
            done.sort(key=lambda t: t.trigger_at, reverse=True)
            self._tasks = active + done[:keep_recent]
            cleaned = before - len(self._tasks)
            if cleaned > 0:
                self._save()
            return cleaned

    # ---- 内部：轮询与触发 ----

    def _run(self) -> None:
        """调度器主循环。每秒检查到期任务。"""
        while not self._stop_event.is_set():
            try:
                self._check_and_fire()
            except Exception:
                # 调度器不能因单次异常挂掉
                logger.exception("调度器轮询异常")
            self._stop_event.wait(timeout=1.0)

    def _check_and_fire(self) -> None:
        """领取到期任务并逐个执行。"""
        for task in self._claim_due_tasks():
            self._invoke(task)

    def _claim_due_tasks(self) -> list[ScheduleTask]:
        """在跨进程锁内领取到期任务。

        为什么每次都要重新读盘：CLI 与 serve 可能同时在线，任何一方都可能
        改过任务状态。锁内以磁盘为真相，把内存任务按 id 合并；领取成功后
        先写回 running/下次触发时间，再在锁外执行动作。
        """
        now = datetime.now()
        try:
            with self._lock:
                with file_lock(_lock_file(), stale_after=60.0):
                    disk_tasks = self._read_tasks()
                    recovered = self._recover_stale_running(disk_tasks, now)
                    local = {t.id: t for t in self._tasks}
                    merged: list[ScheduleTask] = []
                    claimed: list[ScheduleTask] = []

                    for disk_task in disk_tasks:
                        task = local.pop(disk_task.id, None)
                        if task is not None:
                            # 内存对象保留引用，属性以磁盘为准（另一进程可能改过）
                            task.__dict__.update(disk_task.__dict__)
                        else:
                            task = disk_task
                        if task.status == STATUS_PENDING:
                            trigger_time = task.trigger_time
                            if trigger_time is not None and trigger_time <= now:
                                self._prepare_fire(task, now)
                                claimed.append(task)
                        merged.append(task)

                    # 保留本进程尚未成功落盘的活跃任务，避免文件锁短暂失败时丢任务
                    for task in local.values():
                        if task.status in ACTIVE_STATUSES:
                            merged.append(task)

                    if claimed:
                        self._write_tasks(merged)
                    elif recovered:
                        self._write_tasks(merged)
                    self._tasks = merged
                    return claimed
        except TimeoutError:
            logger.warning("定时任务文件锁超时，本轮跳过（避免重复执行）")
            return []
        except Exception:
            logger.exception("领取定时任务失败，本轮跳过")
            return []

    def _fire_task(self, task: ScheduleTask) -> None:
        """直接触发指定任务（内部/测试入口，不经过跨进程领取）。"""
        with self._lock:
            self._prepare_fire(task, datetime.now())
            self._save()
        self._invoke(task)

    def _invoke(self, task: ScheduleTask) -> None:
        """执行回调；异常落为 failed，并保证调度线程继续。"""
        try:
            self._on_fire(task)
        except Exception as exc:  # noqa: BLE001 - 单任务失败不能拖垮调度器
            logger.exception("定时任务回调失败 task=%s", task.id)
            self.note_result(task.id, ok=False, message=f"回调执行失败: {exc}")

    @classmethod
    def _prepare_fire(cls, task: ScheduleTask, now: datetime) -> None:
        """把任务标记为“已领取”。

        重复任务顺延到未来并保持 pending；一次性任务进入 running，
        等动作执行器调用 note_result 落 fired/failed。
        """
        next_trigger = cls._next_future_trigger(task, now)
        if next_trigger is not None:
            task.trigger_at = next_trigger.strftime("%Y-%m-%dT%H:%M:%S")
            task.status = STATUS_PENDING
        else:
            task.status = STATUS_RUNNING
        task.last_fired_at = now.strftime("%Y-%m-%dT%H:%M:%S")
        task.last_error = ""
        task.acknowledged = False
        task.escalate_count = 0

    @staticmethod
    def _calc_next_trigger(task: ScheduleTask) -> datetime | None:
        """计算重复任务的“下一次”触发时间（只加一个周期）。"""
        current = task.trigger_time
        if current is None:
            return None

        if task.repeat == REPEAT_DAILY:
            return current + timedelta(days=1)
        if task.repeat == REPEAT_WEEKLY:
            return current + timedelta(weeks=1)
        # once 或未知 → 无下次
        return None

    @classmethod
    def _next_future_trigger(cls, task: ScheduleTask, now: datetime) -> datetime | None:
        """把重复任务的下次时间推进到未来，避免错过多天后连续补触发。"""
        next_trigger = cls._calc_next_trigger(task)
        if next_trigger is None:
            return None
        step = timedelta(days=1) if task.repeat == REPEAT_DAILY else timedelta(weeks=1)
        while next_trigger <= now:
            next_trigger += step
        return next_trigger

    # ---- 内部：持久化 ----

    def _save(self) -> None:
        """保存任务列表到 schedule.json。调用方需持 _lock。"""
        try:
            with file_lock(_lock_file(), stale_after=60.0):
                self._write_tasks(self._tasks)
        except Exception as exc:  # noqa: BLE001 - 保存失败不能打断工具线程
            logger.warning("定时任务保存失败: %s", exc)

    def _write_tasks(self, tasks: list[ScheduleTask]) -> None:
        """原子写入任务列表：临时文件 + fsync + os.replace。"""
        path = _schedule_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = [t.to_dict() for t in tasks]
        fd, tmp_name = tempfile.mkstemp(
            prefix=path.name + ".", suffix=".tmp", dir=str(path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def _read_tasks(self) -> list[ScheduleTask]:
        """从 schedule.json 读取任务；坏文件/坏单条都不抛异常。"""
        path = _schedule_file()
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - 坏文件不该让调度器起不来
            logger.warning("定时任务文件损坏，按空台账启动: %s", exc)
            return []
        if not isinstance(data, list):
            logger.warning("定时任务文件格式不是列表，按空台账启动")
            return []

        tasks: list[ScheduleTask] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            try:
                tasks.append(ScheduleTask.from_dict(item))
            except Exception:
                logger.exception("跳过损坏的定时任务: %s", item)
        return tasks

    def _load(self) -> None:
        """从 schedule.json 加载任务，并处理中断恢复与错过补偿。"""
        with self._lock:
            self._tasks = self._read_tasks()
            self._apply_startup_policy()
            try:
                with file_lock(_lock_file(), stale_after=60.0):
                    self._write_tasks(self._tasks)
            except TimeoutError:
                logger.warning("加载定时任务时文件锁超时，先使用内存台账")
            except Exception as exc:  # noqa: BLE001
                logger.warning("加载定时任务后写回失败: %s", exc)

    def _apply_startup_policy(self) -> None:
        """启动时的状态修复：过期 running → failed，一次性错过按策略处理。"""
        now = datetime.now()
        self._recover_stale_running(self._tasks, now)
        for task in self._tasks:
            if task.status != STATUS_PENDING:
                continue

            trigger_time = task.trigger_time
            if trigger_time is None or task.repeat != REPEAT_ONCE:
                continue
            if trigger_time >= now:
                continue

            missed = (now - trigger_time).total_seconds()
            policy = task.miss_policy or default_miss_policy(task.action)
            if policy == MISS_RUN_ONCE:
                # 保持 pending，启动后立即执行一次。
                continue
            if policy == MISS_SKIP or task.action == ACTION_SEND_EMAIL:
                task.status = STATUS_SKIPPED
                task.last_error = f"错过触发时间 {missed:.0f}s（skip）"
            elif policy == MISS_CATCHUP and missed <= 3600:
                # 1 小时内保留 pending，启动后立即补触发。
                continue
            elif policy == MISS_NOTIFY:
                task.status = STATUS_SKIPPED
                task.last_error = f"错过触发时间 {missed:.0f}s（notify 待人工确认）"
            else:
                task.status = STATUS_SKIPPED
                task.last_error = f"错过触发时间 {missed:.0f}s（超过 1 小时不补发）"

    @staticmethod
    def _recover_stale_running(tasks: list[ScheduleTask], now: datetime) -> bool:
        """把租约过期的 running 任务落为 failed。返回是否有改动。

        为什么需要租约：CLI 与 serve 可能同时在线，另一个进程启动时看到
        running 不能立刻判死——那会把正在发送的邮件标成失败。只有超过
        RUNNING_LEASE_SEC 仍未回报，才视为执行进程已退出或卡死。
        邮件动作绝不自动重发，避免用户收到两封。
        """
        changed = False
        for task in tasks:
            if task.status != STATUS_RUNNING:
                continue
            fired_at = task.last_fired_at
            try:
                started = datetime.fromisoformat(fired_at) if fired_at else None
            except (ValueError, TypeError):
                started = None
            if started is not None and (now - started).total_seconds() <= RUNNING_LEASE_SEC:
                continue
            task.status = STATUS_FAILED
            task.last_error = "上次执行中断（进程退出或执行超时）"
            changed = True
        return changed
