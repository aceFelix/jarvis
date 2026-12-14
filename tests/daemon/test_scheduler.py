"""定时任务调度器（agent.core.daemon.scheduler）单元测试。

覆盖:
- ScheduleTask 数据模型：序列化往返、旧字段兼容、trigger_time 解析
- Scheduler 任务管理：注册 / 取消 / 暂停 / 恢复 / 改期 / 立即执行 / 确认 / 清理
- 到点触发：跨进程领取、_fire_task、重复任务下次时间计算、回调失败
- 生命周期：start / stop / _run 主循环
- 持久化：原子写 / _load / 中断恢复 / 错过补偿

时间类逻辑通过 FakeDatetime 注入固定时钟，持久化文件通过
monkeypatch _schedule_file 重定向到 tmp_path，避免污染真实主目录。

@author aceFelix
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime

import pytest

from agent.core.daemon.scheduler import (
    STATUS_CANCELLED,
    STATUS_FAILED,
    STATUS_FIRED,
    STATUS_PAUSED,
    STATUS_PENDING,
    STATUS_RUNNING,
    STATUS_SKIPPED,
    ScheduleTask,
    Scheduler,
)
from tests.daemon._fakes import FakeDatetime


class _FakeThread:
    """不真正启动线程的替身，避免测试留下后台线程。"""

    def __init__(self, target=None, daemon=None, name=None):
        self.target = target
        self.name = name
        self.started = False

    def start(self):
        self.started = True

    def join(self, timeout=None):
        pass


@pytest.fixture
def scheduler_mod(monkeypatch, tmp_path):
    """注入固定时钟 + 重定向持久化文件，返回 scheduler 模块。"""
    import agent.core.daemon.scheduler as mod

    FakeDatetime.set_now("2026-01-01 10:00:00")
    monkeypatch.setattr(mod, "datetime", FakeDatetime)
    monkeypatch.setattr(mod, "_schedule_file", lambda: tmp_path / "schedule.json")
    monkeypatch.setattr(mod.threading, "Thread", _FakeThread)
    return mod


@pytest.fixture
def make_scheduler(scheduler_mod):
    """构造一个 Scheduler 工厂（已注入假时钟与 tmp 持久化）。"""

    def _make(on_fire=None):
        fired = []
        if on_fire is None:
            on_fire = fired.append
        return Scheduler(on_fire=on_fire), fired

    return _make


# ---------------------------------------------------------------------------
# ScheduleTask 数据模型
# ---------------------------------------------------------------------------


class TestScheduleTask:
    """ScheduleTask 序列化与时间解析。"""

    def test_to_dict_from_dict_roundtrip(self):
        """to_dict → from_dict 应保持所有字段一致。"""
        task = ScheduleTask(
            id="abc123",
            trigger_at="2026-01-01T09:00:00",
            content="开会",
            repeat="daily",
            status=STATUS_FIRED,
            created_at="2026-01-01T08:00:00",
            note="备注",
            action="send_email",
            payload={"to": "me@x.com", "subject": "s", "body": "b"},
            miss_policy="skip",
            permission_scope={"action": "send_email"},
            last_error="上次失败",
            acknowledged=True,
            escalate_count=2,
            max_escalate=5,
            last_fired_at="2026-01-01T09:00:00",
        )
        restored = ScheduleTask.from_dict(task.to_dict())
        assert restored == task

    def test_from_dict_missing_fields_use_defaults(self):
        """from_dict 缺字段时应回退默认值（旧 schedule.json 兼容）。"""
        task = ScheduleTask.from_dict({})
        assert task.id == ""
        assert task.action == "remind"
        assert task.repeat == "once"
        assert task.status == STATUS_PENDING
        assert task.miss_policy == "catchup"
        assert task.payload == {}
        assert task.acknowledged is False
        assert task.escalate_count == 0
        assert task.max_escalate == 3

    def test_from_dict_email_defaults_to_skip(self):
        """send_email 缺 miss_policy 时按动作默认 skip，而不是提醒的 catchup。"""
        task = ScheduleTask.from_dict({"action": "send_email"})
        assert task.miss_policy == "skip"

    def test_trigger_time_valid(self):
        """合法 ISO 字符串应解析为 datetime。"""
        task = ScheduleTask(trigger_at="2026-01-01T09:00:00")
        assert task.trigger_time == datetime(2026, 1, 1, 9, 0, 0)

    def test_trigger_time_invalid_returns_none(self):
        """非法字符串应返回 None 而非抛异常。"""
        assert ScheduleTask(trigger_at="not-a-date").trigger_time is None

    def test_trigger_time_empty_returns_none(self):
        """空字符串应返回 None。"""
        assert ScheduleTask(trigger_at="").trigger_time is None


# ---------------------------------------------------------------------------
# 任务管理
# ---------------------------------------------------------------------------


class TestTaskManagement:
    """Scheduler 任务增删改查。"""

    def test_add_task_creates_pending_task(self, make_scheduler):
        """add_task 应创建 pending 任务并持久化到文件。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(content="开会", trigger_at="2026-01-01T15:00:00", note="n1")

        assert task.status == STATUS_PENDING
        assert task.repeat == "once"
        assert task.action == "remind"
        assert task.miss_policy == "catchup"
        assert len(task.id) == 12
        assert task.note == "n1"
        assert task.trigger_at == "2026-01-01T15:00:00"

        import agent.core.daemon.scheduler as mod

        data = json.loads(mod._schedule_file().read_text(encoding="utf-8"))
        assert len(data) == 1
        assert data[0]["id"] == task.id

    def test_add_task_accepts_datetime_object(self, make_scheduler):
        """trigger_at 传 datetime 对象应转成 ISO 字符串。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(content="x", trigger_at=FakeDatetime(2026, 1, 2, 8, 30))
        assert task.trigger_at == "2026-01-02T08:30:00"

    def test_add_email_defaults_to_skip_and_keeps_payload(self, make_scheduler):
        """邮件任务缺省 skip，payload 原样落盘。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(
            content="周报",
            trigger_at="2026-01-01T15:00:00",
            action="send_email",
            payload={"to": "me@x.com", "subject": "s", "body": "b"},
        )
        assert task.miss_policy == "skip"
        assert task.payload["to"] == "me@x.com"

    def test_add_task_rejects_unknown_action(self, make_scheduler):
        """未知 action 在创建时拒绝，不等到点静默失败。"""
        scheduler, _ = make_scheduler()
        with pytest.raises(ValueError, match="未知定时动作"):
            scheduler.add_task(content="x", trigger_at="2026-01-01T15:00:00", action="explode")

    def test_add_task_rejects_bad_repeat_and_miss_policy(self, make_scheduler):
        """非法 repeat / miss_policy 在创建时拒绝。"""
        scheduler, _ = make_scheduler()
        with pytest.raises(ValueError, match="repeat"):
            scheduler.add_task(content="x", trigger_at="2026-01-01T15:00:00", repeat="hourly")
        with pytest.raises(ValueError, match="miss_policy"):
            scheduler.add_task(content="x", trigger_at="2026-01-01T15:00:00", miss_policy="notify")

    def test_list_pending_sorted_by_trigger(self, make_scheduler):
        """list_pending 应按触发时间升序且只含 pending。"""
        scheduler, _ = make_scheduler()
        scheduler.add_task(content="晚", trigger_at="2026-01-01T20:00:00")
        early = scheduler.add_task(content="早", trigger_at="2026-01-01T08:00:00")
        scheduler.add_task(content="已取消", trigger_at="2026-01-01T09:00:00")
        scheduler.cancel_task(scheduler.list_all()[-1].id)

        pending = scheduler.list_pending()
        assert [t.content for t in pending] == ["早", "晚"]
        assert pending[0].id == early.id

    def test_list_active_includes_paused_and_running(self, make_scheduler):
        """list_active 要展示 paused/running，否则用户看不到可恢复的任务。"""
        scheduler, _ = make_scheduler()
        paused = scheduler.add_task(content="暂停", trigger_at="2026-01-01T11:00:00")
        running = scheduler.add_task(content="执行中", trigger_at="2026-01-01T11:00:00")
        cancelled = scheduler.add_task(content="取消", trigger_at="2026-01-01T11:00:00")
        scheduler.pause_task(paused.id)
        running.status = STATUS_RUNNING
        scheduler.cancel_task(cancelled.id)

        names = {t.content for t in scheduler.list_active()}
        assert names == {"暂停", "执行中"}

    def test_cancel_task_active_only(self, make_scheduler):
        """cancel_task 只能取消 pending / paused。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(content="a", trigger_at="2026-01-01T09:00:00")
        assert scheduler.cancel_task(task.id) is True
        assert task.status == STATUS_CANCELLED
        assert scheduler.cancel_task(task.id) is False
        assert scheduler.cancel_task("no-such-id") is False

        running = scheduler.add_task(content="b", trigger_at="2026-01-01T09:00:00")
        running.status = STATUS_RUNNING
        assert scheduler.cancel_task(running.id) is False
        assert running.status == STATUS_RUNNING

    def test_pause_and_resume(self, make_scheduler):
        """暂停后不再 pending，恢复后回到 pending。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(content="a", trigger_at="2026-01-01T09:00:00")
        assert scheduler.pause_task(task.id) is True
        assert task.status == STATUS_PAUSED
        assert scheduler.pause_task(task.id) is False
        assert scheduler.resume_task(task.id) is True
        assert task.status == STATUS_PENDING
        assert scheduler.resume_task(task.id) is False

    def test_reschedule_rejects_past_and_terminal(self, make_scheduler):
        """改期只接受未来时间；已结束任务不能再改。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(content="a", trigger_at="2026-01-01T12:00:00")

        with pytest.raises(ValueError, match="已过去"):
            scheduler.reschedule_task(task.id, "2026-01-01T09:00:00")
        with pytest.raises(ValueError, match="格式错误"):
            scheduler.reschedule_task(task.id, "bad-time")

        assert scheduler.reschedule_task(task.id, "2026-01-01T18:00:00") is True
        assert task.trigger_at == "2026-01-01T18:00:00"

        task.status = STATUS_FIRED
        assert scheduler.reschedule_task(task.id, "2026-01-02T18:00:00") is False

    def test_run_now_moves_trigger_and_resumes(self, make_scheduler):
        """立即执行把时间改到现在，并把 paused 拉回 pending。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(content="a", trigger_at="2026-01-02T09:00:00")
        scheduler.pause_task(task.id)

        assert scheduler.run_now(task.id) is True
        assert task.status == STATUS_PENDING
        assert task.trigger_at == "2026-01-01T10:00:00"
        assert scheduler.run_now("no-such-id") is False

    def test_note_result_marks_once_fired_or_failed(self, make_scheduler):
        """一次性任务 running 后由 note_result 落 fired/failed。"""
        scheduler, _ = make_scheduler()
        ok = scheduler.add_task(content="ok", trigger_at="2026-01-01T09:00:00")
        ok.status = STATUS_RUNNING
        scheduler.note_result(ok.id, ok=True)
        assert ok.status == STATUS_FIRED

        bad = scheduler.add_task(content="bad", trigger_at="2026-01-01T09:00:00")
        bad.status = STATUS_RUNNING
        scheduler.note_result(bad.id, ok=False, message="SMTP 失败")
        assert bad.status == STATUS_FAILED
        assert "SMTP" in bad.last_error

    def test_note_result_keeps_repeat_pending(self, make_scheduler):
        """重复任务失败只记 last_error，不打断下一次调度。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(
            content="每日", trigger_at="2026-01-01T09:00:00", repeat="daily",
        )
        scheduler.note_result(task.id, ok=False, message="网络失败")
        assert task.status == STATUS_PENDING
        assert "网络" in task.last_error

    def test_acknowledge_marks_task(self, make_scheduler):
        """acknowledge 应标记任务为已确认。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(content="a", trigger_at="2026-01-01T09:00:00")
        assert scheduler.acknowledge(task.id) is True
        assert task.acknowledged is True
        assert scheduler.acknowledge("no-such-id") is False

    def test_get_unacknowledged_fired_filters(self, make_scheduler):
        """get_unacknowledged_fired 只返回 fired + 未确认 + 未达升级上限的任务。"""
        scheduler, _ = make_scheduler()

        fireable = scheduler.add_task(content="可升级", trigger_at="2026-01-01T08:00:00")
        fireable.status = STATUS_FIRED

        acked = scheduler.add_task(content="已确认", trigger_at="2026-01-01T08:00:00")
        acked.status = STATUS_FIRED
        acked.acknowledged = True

        maxed = scheduler.add_task(content="已到上限", trigger_at="2026-01-01T08:00:00")
        maxed.status = STATUS_FIRED
        maxed.escalate_count = maxed.max_escalate

        scheduler.add_task(content="还没触发", trigger_at="2026-01-02T08:00:00")

        result = scheduler.get_unacknowledged_fired()
        assert [t.id for t in result] == [fireable.id]

    def test_clear_completed_keeps_active(self, make_scheduler):
        """clear_completed 保留 pending/paused/running 与最近 keep_recent 条已结束任务。"""
        scheduler, _ = make_scheduler()
        scheduler.add_task(content="待触发", trigger_at="2026-01-02T08:00:00")
        paused = scheduler.add_task(content="暂停", trigger_at="2026-01-02T08:00:00")
        scheduler.pause_task(paused.id)
        for hh in ("08", "09", "10"):
            t = scheduler.add_task(content=f"done-{hh}", trigger_at=f"2026-01-01T{hh}:00:00")
            t.status = STATUS_FIRED

        cleaned = scheduler.clear_completed(keep_recent=2)
        assert cleaned == 1  # 最旧的一条 done-08 被清理
        all_tasks = scheduler.list_all()
        assert len(all_tasks) == 4
        assert {t.content for t in all_tasks} == {"待触发", "暂停", "done-09", "done-10"}

    def test_clear_completed_returns_zero_when_nothing_cleaned(self, make_scheduler):
        """没有可清理的任务时返回 0。"""
        scheduler, _ = make_scheduler()
        scheduler.add_task(content="a", trigger_at="2026-01-02T08:00:00")
        assert scheduler.clear_completed() == 0


# ---------------------------------------------------------------------------
# 到点触发
# ---------------------------------------------------------------------------


class TestFire:
    """任务到期触发逻辑。"""

    def test_check_and_fire_claims_once_as_running(self, make_scheduler):
        """到期任务先领取为 running，动作执行器回报后才落 fired。"""
        scheduler, fired = make_scheduler()
        task = scheduler.add_task(content="开会", trigger_at="2026-01-01T09:59:59")

        scheduler._check_and_fire()

        assert fired == [task]
        assert task.status == STATUS_RUNNING
        assert task.last_fired_at == "2026-01-01T10:00:00"

        scheduler.note_result(task.id, ok=True)
        assert task.status == STATUS_FIRED

    def test_check_and_fire_future_task_not_fired(self, make_scheduler):
        """未到期任务不应被触发。"""
        scheduler, fired = make_scheduler()
        task = scheduler.add_task(content="开会", trigger_at="2026-01-01T10:00:01")

        scheduler._check_and_fire()

        assert fired == []
        assert task.status == STATUS_PENDING

    def test_check_and_fire_invalid_trigger_skipped(self, make_scheduler):
        """trigger_at 解析失败的任务应被跳过。"""
        scheduler, fired = make_scheduler()
        scheduler.add_task(content="坏任务", trigger_at="bad-time")
        scheduler._check_and_fire()
        assert fired == []

    def test_second_scheduler_does_not_reclaim(self, make_scheduler):
        """两个进程共享同一文件时，同一任务只被一个进程领取。"""
        first, first_fired = make_scheduler()
        task = first.add_task(content="只发一次", trigger_at="2026-01-01T09:00:00")

        first._check_and_fire()
        assert first_fired == [task]
        assert task.status == STATUS_RUNNING

        second, second_fired = make_scheduler()
        second._load()
        second._check_and_fire()
        assert second_fired == [], "另一个进程不能重复执行同一任务"

        first.note_result(task.id, ok=True)
        assert task.status == STATUS_FIRED

    def test_fire_daily_task_updates_next_trigger(self, make_scheduler):
        """daily 重复任务触发后应顺延到明天且保持 pending。"""
        scheduler, fired = make_scheduler()
        task = scheduler.add_task(
            content="每日提醒", trigger_at="2026-01-01T09:00:00", repeat="daily"
        )
        task.acknowledged = True
        task.escalate_count = 2

        scheduler._fire_task(task)

        assert fired == [task]
        assert task.status == STATUS_PENDING
        assert task.trigger_at == "2026-01-02T09:00:00"
        assert task.acknowledged is False
        assert task.escalate_count == 0
        assert task.last_fired_at == "2026-01-01T10:00:00"

    def test_fire_weekly_task_updates_next_trigger(self, make_scheduler):
        """weekly 重复任务触发后应顺延 7 天。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(
            content="周会", trigger_at="2026-01-01T09:00:00", repeat="weekly"
        )
        scheduler._fire_task(task)
        assert task.trigger_at == "2026-01-08T09:00:00"
        assert task.status == STATUS_PENDING

    def test_missed_daily_advances_to_future_without_burst(self, make_scheduler):
        """错过 3 天的 daily 只触发一次，并把下次时间推进到未来。"""
        scheduler, fired = make_scheduler()
        task = scheduler.add_task(
            content="饮水", trigger_at="2025-12-29T09:00:00", repeat="daily",
        )
        scheduler._fire_task(task)
        assert len(fired) == 1
        assert task.trigger_at == "2026-01-02T09:00:00"
        assert task.status == STATUS_PENDING

    def test_fire_once_task_marked_running(self, make_scheduler):
        """一次性任务触发后进入 running，等执行器回报。"""
        scheduler, _ = make_scheduler()
        task = scheduler.add_task(content="一次性", trigger_at="2026-01-01T09:00:00")
        scheduler._fire_task(task)
        assert task.status == STATUS_RUNNING

    def test_callback_exception_marks_failed(self, make_scheduler):
        """回调抛异常应落 failed，而不是让任务停在 running。"""
        def boom(task):
            raise RuntimeError("回调失败")

        scheduler, _ = make_scheduler(boom)
        task = scheduler.add_task(content="a", trigger_at="2026-01-01T09:00:00")
        scheduler._fire_task(task)
        assert task.status == STATUS_FAILED
        assert "回调失败" in task.last_error

    def test_calc_next_trigger(self):
        """_calc_next_trigger 应按重复模式计算下一次时间。"""
        once = ScheduleTask(trigger_at="2026-01-01T09:00:00", repeat="once")
        assert Scheduler._calc_next_trigger(once) is None

        daily = ScheduleTask(trigger_at="2026-01-01T09:00:00", repeat="daily")
        assert Scheduler._calc_next_trigger(daily) == datetime(2026, 1, 2, 9, 0, 0)

        weekly = ScheduleTask(trigger_at="2026-01-01T09:00:00", repeat="weekly")
        assert Scheduler._calc_next_trigger(weekly) == datetime(2026, 1, 8, 9, 0, 0)

        unknown = ScheduleTask(trigger_at="2026-01-01T09:00:00", repeat="hourly")
        assert Scheduler._calc_next_trigger(unknown) is None

        invalid = ScheduleTask(trigger_at="bad", repeat="daily")
        assert Scheduler._calc_next_trigger(invalid) is None

    def test_next_future_trigger_skips_missed_periods(self):
        """错过多天时直接推进到未来，不逐天补触发。"""
        task = ScheduleTask(trigger_at="2025-12-29T09:00:00", repeat="daily")
        now = datetime(2026, 1, 1, 10, 0, 0)
        assert Scheduler._next_future_trigger(task, now) == datetime(2026, 1, 2, 9, 0, 0)


# ---------------------------------------------------------------------------
# 生命周期与主循环
# ---------------------------------------------------------------------------


class TestLifecycle:
    """start / stop / _run。"""

    def test_start_loads_persisted_tasks(self, scheduler_mod, tmp_path):
        """start 时应从文件加载任务，且不重复启动。"""
        path = tmp_path / "schedule.json"
        path.write_text(
            json.dumps([
                {"id": "saved1", "trigger_at": "2026-01-01T11:00:00", "content": "已存任务"}
            ]),
            encoding="utf-8",
        )
        scheduler = Scheduler(on_fire=lambda t: None)
        scheduler.start()

        assert scheduler._started is True
        assert scheduler._thread is not None
        assert [t.id for t in scheduler.list_all()] == ["saved1"]

        scheduler._tasks.append(ScheduleTask(id="extra"))
        scheduler.start()
        assert len(scheduler.list_all()) == 2

        scheduler.stop()
        assert scheduler._started is False
        assert scheduler._thread is None

    def test_stop_without_start_is_safe(self, make_scheduler):
        """未启动直接 stop 不应抛异常。"""
        scheduler, _ = make_scheduler()
        scheduler.stop()

    def test_run_exits_when_stop_event_set(self, make_scheduler):
        """stop_event 已设置时 _run 应立即退出。"""
        scheduler, _ = make_scheduler()
        scheduler._stop_event.set()
        scheduler._run()

    def test_run_swallows_check_exceptions(self, make_scheduler):
        """_check_and_fire 抛异常时主循环不应崩溃。"""
        scheduler, _ = make_scheduler()
        scheduler._stop_event.set()
        scheduler._check_and_fire = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        scheduler._run()


# ---------------------------------------------------------------------------
# 持久化与错过补偿
# ---------------------------------------------------------------------------


class TestPersistence:
    """_save / _load / 中断恢复 / 错过补偿。"""

    def test_save_is_atomic_and_leaves_no_tmp_file(self, make_scheduler, tmp_path):
        """写盘后目标文件是完整 JSON，目录里不残留临时文件。"""
        scheduler, _ = make_scheduler()
        scheduler.add_task(content="a", trigger_at="2026-01-01T11:00:00")

        path = tmp_path / "schedule.json"
        assert json.loads(path.read_text(encoding="utf-8"))[0]["content"] == "a"
        assert list(tmp_path.glob("*.tmp")) == []

    def test_stale_lock_is_recovered(self, make_scheduler, tmp_path):
        """持锁进程崩溃留下的陈旧锁会被清理，不能永久卡住保存。"""
        scheduler, _ = make_scheduler()
        lock = tmp_path / "schedule.json.lock"
        lock.write_text("stale", encoding="utf-8")
        old = time.time() - 120
        os.utime(lock, (old, old))

        scheduler.add_task(content="a", trigger_at="2026-01-01T11:00:00")

        data = json.loads((tmp_path / "schedule.json").read_text(encoding="utf-8"))
        assert data[0]["content"] == "a"
        assert not lock.exists()

    def test_load_running_becomes_failed(self, scheduler_mod, tmp_path):
        """进程在执行中途退出：running 任务启动时落 failed，不假装成功。"""
        path = tmp_path / "schedule.json"
        path.write_text(
            json.dumps([
                {"id": "crashed", "trigger_at": "2026-01-01T09:00:00",
                 "status": "running", "content": "发邮件"},
            ]),
            encoding="utf-8",
        )
        scheduler = Scheduler(on_fire=lambda t: None)
        scheduler._load()

        task = next(t for t in scheduler.list_all() if t.id == "crashed")
        assert task.status == STATUS_FAILED
        assert "中断" in task.last_error

    def test_load_missed_compensation(self, scheduler_mod, tmp_path):
        """一次性错过按策略处理：提醒 30 分钟内补发，超过 1 小时跳过。"""
        path = tmp_path / "schedule.json"
        # 假时间 2026-01-01 10:00:00
        path.write_text(
            json.dumps([
                # 一次性提醒，错过 2 小时 → 超过补发窗口，标记 skipped
                {"id": "missed-2h", "trigger_at": "2026-01-01T08:00:00",
                 "repeat": "once", "action": "remind"},
                # 一次性提醒，错过 30 分钟 → 保留 pending，启动后立即触发
                {"id": "missed-30m", "trigger_at": "2026-01-01T09:30:00",
                 "repeat": "once", "action": "remind"},
                # 每日任务，错过 2 小时 → 保持 pending（重复任务不补偿标记）
                {"id": "daily-old", "trigger_at": "2026-01-01T08:00:00", "repeat": "daily"},
            ]),
            encoding="utf-8",
        )
        scheduler = Scheduler(on_fire=lambda t: None)
        scheduler._load()

        by_id = {t.id: t for t in scheduler.list_all()}
        assert by_id["missed-2h"].status == STATUS_SKIPPED
        assert by_id["missed-30m"].status == STATUS_PENDING
        assert by_id["daily-old"].status == STATUS_PENDING

    def test_load_missed_email_is_skipped(self, scheduler_mod, tmp_path):
        """定时邮件错过默认不补发，避免晚发比不发更糟。"""
        path = tmp_path / "schedule.json"
        path.write_text(
            json.dumps([
                {"id": "email-missed", "trigger_at": "2026-01-01T09:59:00",
                 "repeat": "once", "action": "send_email",
                 "payload": {"subject": "s", "body": "b"}},
            ]),
            encoding="utf-8",
        )
        scheduler = Scheduler(on_fire=lambda t: None)
        scheduler._load()

        task = scheduler.list_all()[0]
        assert task.status == STATUS_SKIPPED
        assert "skip" in task.last_error

    def test_load_run_once_keeps_pending(self, scheduler_mod, tmp_path):
        """run_once 策略错过也保留 pending，启动后补执行一次。"""
        path = tmp_path / "schedule.json"
        path.write_text(
            json.dumps([
                {"id": "r1", "trigger_at": "2026-01-01T08:00:00",
                 "repeat": "once", "miss_policy": "run_once"},
            ]),
            encoding="utf-8",
        )
        scheduler = Scheduler(on_fire=lambda t: None)
        scheduler._load()
        assert scheduler.list_all()[0].status == STATUS_PENDING

    def test_load_missing_file_is_noop(self, make_scheduler):
        """持久化文件不存在时加载为空列表。"""
        scheduler, _ = make_scheduler()
        scheduler._load()
        assert scheduler.list_all() == []

    def test_load_corrupt_json_resets_tasks(self, scheduler_mod, tmp_path):
        """JSON 损坏时 _tasks 应重置为空而非崩溃。"""
        path = tmp_path / "schedule.json"
        path.write_text("{ not valid json !!!", encoding="utf-8")
        scheduler = Scheduler(on_fire=lambda t: None)
        scheduler._load()
        assert scheduler.list_all() == []

    def test_load_skips_single_bad_task(self, scheduler_mod, tmp_path):
        """单条任务字段损坏只跳过该条，其余任务继续加载。"""
        path = tmp_path / "schedule.json"
        path.write_text(
            json.dumps([
                "not-a-dict",
                {"id": "good", "trigger_at": "2026-01-01T11:00:00", "content": "好任务"},
            ]),
            encoding="utf-8",
        )
        scheduler = Scheduler(on_fire=lambda t: None)
        scheduler._load()
        assert [t.id for t in scheduler.list_all()] == ["good"]
