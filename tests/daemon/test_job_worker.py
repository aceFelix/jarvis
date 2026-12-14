"""ScheduledJobWorker 的动作分派、结果回报与通知测试。

工作线程本身只做一层包装；这里直接调 ``_run``，避免测试等待线程调度。
邮件/工具的底层执行用替身，重点验证：
- 成功 → ``note_result(ok=True)`` + “已执行”通知；
- 失败 → ``note_result(ok=False)`` + “执行失败”通知；
- 配置/注册表缺失 → 明确失败，不静默；
- run_tool 结果不朗读（speak=False），邮件回执可朗读。

@author aceFelix
"""

from __future__ import annotations

from agent.core.daemon import job_worker
from agent.core.daemon.scheduler import ScheduleTask
from agent.core.daemon.job_worker import ScheduledJobWorker, preview_result


class _Sched:
    """只记录 note_result 的调度器替身。"""

    def __init__(self) -> None:
        self.results: list[tuple[str, bool, str]] = []

    def note_result(self, task_id, *, ok, message=""):
        self.results.append((task_id, ok, message))


class _Emit:
    """收集通知关键字参数。"""

    def __init__(self) -> None:
        self.events: list[dict] = []

    def __call__(self, **kwargs):
        self.events.append(kwargs)


def _worker(*, settings=object(), registry=object()):
    sched = _Sched()
    emit = _Emit()
    worker = ScheduledJobWorker(
        sched, settings,
        registry_provider=lambda: registry,
        emit=emit,
    )
    return worker, sched, emit


def test_email_success_reports_and_speaks(monkeypatch):
    """邮件成功：结果写回 fired，通知可朗读。"""
    monkeypatch.setattr(
        job_worker, "execute_send_email",
        lambda settings, payload: "✓ 邮件已发送\n  收件人: me@x.com",
    )
    worker, sched, emit = _worker()
    task = ScheduleTask(
        id="e1", content="周报", action="send_email",
        payload={"subject": "s", "body": "b"},
    )

    worker._run(task)

    assert sched.results == [("e1", True, "")]
    assert emit.events[0]["kind"] == "scheduled_job"
    assert "已执行" in emit.events[0]["text"]
    assert emit.events[0]["speak"] is True


def test_run_tool_success_is_not_spoken(monkeypatch, tmp_path):
    """run_tool 结果只上屏/通知，不朗读长报告；完整结果落盘。"""
    seen: dict[str, object] = {}

    def fake_run_tool(settings, registry, payload):
        seen["registry"] = registry
        seen["payload"] = payload
        return "搜索结果：晴"

    monkeypatch.setattr(job_worker, "execute_run_tool", fake_run_tool)
    monkeypatch.setattr(
        job_worker, "result_file", lambda task_id: tmp_path / f"{task_id}.txt",
    )
    registry = object()
    worker, sched, emit = _worker(registry=registry)
    task = ScheduleTask(
        id="t1", content="查天气", action="run_tool",
        payload={"tool_name": "WebSearch", "tool_args": {"query": "天气"}},
    )

    worker._run(task)

    assert seen["registry"] is registry
    assert seen["payload"]["tool_name"] == "WebSearch"
    assert sched.results == [("t1", True, "")]
    assert "搜索结果" in emit.events[0]["text"]
    assert emit.events[0]["speak"] is False
    assert (tmp_path / "t1.txt").read_text(encoding="utf-8") == "搜索结果：晴"


def test_long_run_tool_result_saves_and_links_full_file(monkeypatch, tmp_path):
    """超过预览上限时，通知里附上完整结果文件路径。"""
    long_text = "x" * 2000
    monkeypatch.setattr(
        job_worker, "execute_run_tool", lambda settings, registry, payload: long_text,
    )
    monkeypatch.setattr(
        job_worker, "result_file", lambda task_id: tmp_path / f"{task_id}.txt",
    )
    worker, sched, emit = _worker()
    task = ScheduleTask(
        id="t3", content="长报告", action="run_tool",
        payload={"tool_name": "WebSearch", "tool_args": {}},
    )

    worker._run(task)

    assert sched.results == [("t3", True, "")]
    assert "完整结果" in emit.events[0]["text"]
    assert (tmp_path / "t3.txt").read_text(encoding="utf-8") == long_text


def test_run_agent_success_dispatches(monkeypatch):
    """run_agent 只建任务脊柱目标，结果通知不朗读。"""
    seen: dict[str, object] = {}

    def fake_run_agent(settings, payload):
        seen["payload"] = payload
        return "已建立目标〔g1〕（由任务脊柱后台推进）"

    monkeypatch.setattr(job_worker, "execute_run_agent", fake_run_agent)
    worker, sched, emit = _worker()
    task = ScheduleTask(
        id="a1", content="整理邮件", action="run_agent",
        payload={"goal": "整理昨天的邮件", "steps": []},
    )

    worker._run(task)

    assert seen["payload"]["goal"] == "整理昨天的邮件"
    assert sched.results == [("a1", True, "")]
    assert "已建立目标" in emit.events[0]["text"]
    assert emit.events[0]["speak"] is False


def test_failure_marks_failed_and_notifies(monkeypatch):
    """底层抛错：落 failed，通知里带原因。"""
    def boom(settings, payload):
        raise ValueError("SMTP 认证失败")

    monkeypatch.setattr(job_worker, "execute_send_email", boom)
    worker, sched, emit = _worker()
    task = ScheduleTask(id="e2", content="周报", action="send_email")

    worker._run(task)

    assert sched.results[0][0] == "e2" and sched.results[0][1] is False
    assert "SMTP" in sched.results[0][2]
    assert "执行失败" in emit.events[0]["text"]


def test_missing_settings_fails_explicitly():
    """没有全局配置时不能假装发送成功。"""
    worker, sched, emit = _worker(settings=None)
    task = ScheduleTask(id="e3", content="周报", action="send_email")

    worker._run(task)

    assert sched.results[0][1] is False
    assert "全局配置" in sched.results[0][2]
    assert "执行失败" in emit.events[0]["text"]


def test_missing_registry_fails_explicitly():
    """registry 未就绪时 run_tool 明确失败。"""
    worker, sched, _emit = _worker(registry=None)
    task = ScheduleTask(
        id="t2", content="查天气", action="run_tool",
        payload={"tool_name": "WebSearch", "tool_args": {}},
    )

    worker._run(task)

    assert sched.results[0][1] is False
    assert "注册表" in sched.results[0][2]


def test_unknown_action_fails_explicitly():
    """未知动作不能静默跳过。"""
    worker, sched, _emit = _worker()
    task = ScheduleTask(id="x1", content="怪任务", action="explode")

    worker._run(task)

    assert sched.results[0][1] is False
    assert "未知定时动作" in sched.results[0][2]


def test_preview_result_truncates_long_output():
    """长结果截断并注明，避免撑爆通知。"""
    out = preview_result("x" * 2000)
    assert len(out) < 2000
    assert "结果已截断" in out
    assert preview_result("") == "(无输出)"
