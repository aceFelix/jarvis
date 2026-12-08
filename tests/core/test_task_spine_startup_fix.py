"""任务脊柱回归：审批阻塞不自动重试 + 启动时不再静默续跑。

2026-12-03 实机：桌面图标开 REPL（workdir E:\\J.A.R.V.I.S_Work），屏幕上莫名
刷出一串 `▶ Bash`。台账里有 2026-12-02 遗留的「两分钟后提醒先生喝水」目标，其
第二步（口语播报）被权限拦下后 `blocked_reason=approval`，但驱动器每小时自动重跑
一次；每次重跑子代理都会先探仓库找发声办法，再试图调系统语音被硬拒，如此往复。
另外启动提示只在 verbose 下打印，用户完全不知道有目标在后台推进。

本文件盯两条口径：
- 审批阻塞是「等人」：`next_run_at` 过期也不自动重试，只有 `/tasks approve`
  （`request_approval`）才放行；
- `CliSpineHost.start()` 非 verbose 也必须报一行「有目标会在后台继续」，并把
  等授权的目标点名；
- 步骤提示词写死「出声只用 ScheduleReminder、禁止 Bash 系统语音」。

@author aceFelix
"""

from __future__ import annotations

import time
from types import SimpleNamespace

from agent.core.tasks.cli_host import CliSpineHost
from agent.core.tasks.driver import StepOutcome, TaskDriver
from agent.core.tasks.spine import (
    BLOCK_APPROVAL,
    STEP_BLOCKED,
    SpineStore,
    TaskGoal,
    TaskStep,
)

_DENIAL = {"tool": "Bash", "reason": "禁止用 Windows 系统语音（SAPI/System.Speech）播报"}


def _settings(**over) -> SimpleNamespace:
    base = {
        "tasks_enabled": True,
        "tasks_step_max_attempts": 3,
        "tasks_retry_backoff_s": 60,
        "tasks_blocked_ask_days": 3,
        "tasks_wait_deadline_hours": 72,
        "workdir": r"E:\J.A.R.V.I.S_Work",
        "provider_sdk": "",
        "api_key": "",
        "verbose": False,
    }
    base.update(over)
    return SimpleNamespace(**base)


class _Spawn:
    """计数型 spawn 桩：第一次回报「被硬拦」，之后回报成功。"""

    def __init__(self) -> None:
        self.calls = 0
        self.prompts: list[str] = []

    def spawn(self, definition, prompt: str, **_kw) -> StepOutcome:
        self.calls += 1
        self.prompts.append(prompt)
        if self.calls == 1:
            return StepOutcome(success=True, report="想用系统语音播报，被拒了", denials=[dict(_DENIAL)])
        return StepOutcome(success=True, report="已改用 ScheduleReminder")


def _goal() -> TaskGoal:
    return TaskGoal(
        goal="两分钟后提醒先生喝水",
        steps=[TaskStep(desc="口语播报一句：先生，两分钟到了，该喝水了。")],
    )


def _driver(tmp_path, spawn: _Spawn, goal: TaskGoal | None = None) -> tuple[TaskDriver, SpineStore]:
    store = SpineStore(tmp_path / "goals")
    driver = TaskDriver(
        settings=_settings(),
        store=store,
        notifier=lambda *a, **k: None,
        spawn=spawn.spawn,
    )
    if goal is not None:
        store.save(goal)
    return driver, store


class TestApprovalBlockedNeverAutoRetries:
    """审批阻塞不再按小时偷偷重跑（2026-12-03 实机：一个阻塞步重跑了 6 次）。"""

    def test_hold_expired_still_no_spawn(self, tmp_path):
        spawn = _Spawn()
        goal = _goal()
        driver, store = _driver(tmp_path, spawn, goal=goal)

        driver._tick()  # 第一次执行 → 被拒 → approval 阻塞
        step = store.load(goal.id).steps[0]
        assert step.state == STEP_BLOCKED and step.block_reason == BLOCK_APPROVAL
        assert spawn.calls == 1

        # 把「下次复查」推到过去，模拟安全退避到期（旧行为会在这里再跑一次）。
        # 必须重新 load：驱动器的 tick 写的是它自己的副本，拿旧对象 save 会把
        # 刚写进去的 blocked 状态覆盖回 pending（测试自身的陷阱）。
        fresh = store.load(goal.id)
        fresh.steps[0].next_run_at = time.time() - 1
        store.save(fresh)
        for _ in range(3):
            driver._tick()
        assert spawn.calls == 1, "批准前自动重试只会再撞同一条无 UI 判定，纯烧 token"

    def test_approve_still_resumes_and_runs(self, tmp_path):
        spawn = _Spawn()
        goal = _goal()
        driver, store = _driver(tmp_path, spawn, goal=goal)
        driver._tick()

        step = store.load(goal.id).steps[0]
        assert driver.request_approval(goal.id, step.id, approve=True) is True
        driver._tick()

        assert spawn.calls == 2
        assert store.load(goal.id).steps[0].state != STEP_BLOCKED


class TestPromptHardConstraints:
    """步骤提示词必须写死「出声走 ScheduleReminder、禁 Bash 系统语音」。"""

    def test_prompt_forbids_bash_speech(self, tmp_path):
        spawn = _Spawn()
        goal = _goal()
        driver, _ = _driver(tmp_path, spawn, goal=goal)
        driver._tick()

        prompt = spawn.prompts[0]
        assert "ScheduleReminder" in prompt
        assert "禁止用 Bash" in prompt and "System.Speech" in prompt
        assert "不要换着法子绕道重试" in prompt


class _UI:
    def __init__(self) -> None:
        self.infos: list[str] = []
        self.warns: list[str] = []

    def info(self, msg: str = "") -> None:
        self.infos.append(str(msg))

    def warn(self, msg: str = "") -> None:
        self.warns.append(str(msg))

    def notify_reminder(self, msg: str = "") -> None:
        self.infos.append(str(msg))


class _FakeDriver:
    def __init__(self, goals: list[TaskGoal]) -> None:
        self._goals = goals
        self.started = False

    def resume(self) -> int:
        return 0

    def start(self) -> bool:
        self.started = True
        return True

    def stop(self) -> None:
        pass

    def active_goals(self, limit: int = 50) -> list[TaskGoal]:
        return list(self._goals)


def _host(monkeypatch, fake: _FakeDriver) -> tuple[CliSpineHost, _UI]:
    """把 cli_host 内部的 build_driver 换掉，只测启动提示。"""
    import agent.core.tasks.driver as driver_mod

    monkeypatch.setattr(driver_mod, "build_driver", lambda *a, **k: fake)
    ui = _UI()
    host = CliSpineHost(_settings(), ui=ui, provider=object(), session_name="t")
    host.start()
    return host, ui


class TestStartupAnnouncement:
    """启动时不再静默续跑：有目标就报一行，等授权的点名。"""

    def test_announces_active_goals_without_verbose(self, monkeypatch):
        goal = _goal()
        goal.steps[0].state = STEP_BLOCKED
        goal.steps[0].block_reason = BLOCK_APPROVAL
        goal.steps[0].last_error = "Bash 被拒"
        host, ui = _host(monkeypatch, _FakeDriver([goal]))
        try:
            text = " ".join(ui.infos)
            assert "任务脊柱" in text and goal.goal[:6] in text
            assert any("等授权" in w and "/tasks approve" in w for w in ui.warns)
        finally:
            host.stop()

    def test_no_goals_says_nothing(self, monkeypatch):
        host, ui = _host(monkeypatch, _FakeDriver([]))
        try:
            assert ui.infos == [] and ui.warns == []
        finally:
            host.stop()
