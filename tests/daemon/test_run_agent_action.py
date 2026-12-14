"""run_agent 定时动作的校验与任务脊柱桥接测试。

run_agent 不在调度器里调 LLM：它到点只把目标写进 TaskSpine，由既有驱动器推进。
测试重点：
- 目标/步骤校验；
- 任务脊柱未启用或驱动器未运行时明确失败；
- 驱动器可用时调用 create_goal 并原样传 goal/steps/workdir。

@author aceFelix
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from agent.core.daemon.job_actions import (
    ACTION_RUN_AGENT,
    default_miss_policy,
    execute_run_agent,
    known_actions,
    normalize_run_agent_payload,
    validate_job,
    validate_run_agent,
)


class _Settings:
    tasks_enabled = True
    workdir = "E:/lab"


def test_run_agent_is_registered_with_run_once_default():
    """run_agent 是正式动作，缺省错过策略 run_once。"""
    assert ACTION_RUN_AGENT in known_actions()
    assert default_miss_policy(ACTION_RUN_AGENT) == "run_once"
    assert validate_job(
        ACTION_RUN_AGENT,
        content="整理邮件",
        payload={"goal": "整理昨天的邮件并列出待办", "steps": []},
    ) is None


def test_validate_run_agent_rejects_empty_goal_and_bad_steps():
    """空目标、超长目标、非字符串步骤都拒绝。"""
    assert "goal" in (validate_run_agent("", {"goal": ""}) or "")
    assert "过长" in (validate_run_agent("x", {"goal": "x" * 4001}) or "")
    assert "字符串数组" in (
        validate_run_agent("x", {"goal": "目标", "steps": [1, 2]}) or ""
    )


def test_normalize_run_agent_payload_defaults_goal_from_content():
    """goal 缺省时回退 content；步骤去空白。"""
    payload = normalize_run_agent_payload(
        {"content": "  整理邮件 ", "steps": [" 第一步 ", "", "第二步"]}
    )
    assert payload == {"goal": "整理邮件", "steps": ["第一步", "第二步"]}


def test_execute_run_agent_requires_enabled_tasks():
    """tasks_enabled=false 时不建目标，明确报错。"""
    settings = SimpleNamespace(tasks_enabled=False, workdir="E:/lab")
    with pytest.raises(ValueError, match="任务脊柱未启用"):
        execute_run_agent(settings, {"goal": "整理邮件"})


def test_execute_run_agent_requires_running_driver(monkeypatch):
    """没有运行中的驱动器时不能建一个永远不动的目标。"""
    import agent.core.tasks.driver as driver_mod

    monkeypatch.setattr(driver_mod, "get_driver", lambda: None)
    with pytest.raises(ValueError, match="驱动器未运行"):
        execute_run_agent(_Settings(), {"goal": "整理邮件"})

    monkeypatch.setattr(
        driver_mod, "get_driver", lambda: SimpleNamespace(running=False),
    )
    with pytest.raises(ValueError, match="驱动器未运行"):
        execute_run_agent(_Settings(), {"goal": "整理邮件"})


def test_execute_run_agent_creates_spine_goal(monkeypatch):
    """驱动器就绪时把冻结目标交给 create_goal。"""
    import agent.core.tasks.driver as driver_mod
    import agent.core.tasks.spine_ops as ops_mod

    seen: dict[str, object] = {}

    def fake_create_goal(goal_text, *, steps=None, workdir="", **kwargs):
        seen.update(goal=goal_text, steps=steps, workdir=workdir)
        return SimpleNamespace(ok=True, message="已建立目标〔g1〕：整理邮件（2 步）")

    monkeypatch.setattr(driver_mod, "get_driver", lambda: SimpleNamespace(running=True))
    monkeypatch.setattr(ops_mod, "create_goal", fake_create_goal)

    out = execute_run_agent(
        _Settings(),
        {"goal": "整理邮件", "steps": ["搜索", "总结"]},
    )

    assert "已建立目标" in out
    assert "任务脊柱后台推进" in out
    assert seen == {
        "goal": "整理邮件",
        "steps": ["搜索", "总结"],
        "workdir": "E:/lab",
    }


def test_execute_run_agent_propagates_create_failure(monkeypatch):
    """create_goal 落盘失败时转成 ValueError。"""
    import agent.core.tasks.driver as driver_mod
    import agent.core.tasks.spine_ops as ops_mod

    monkeypatch.setattr(driver_mod, "get_driver", lambda: SimpleNamespace(running=True))
    monkeypatch.setattr(
        ops_mod, "create_goal",
        lambda *a, **k: SimpleNamespace(ok=False, message="台账落盘失败"),
    )

    with pytest.raises(ValueError, match="台账落盘失败"):
        execute_run_agent(_Settings(), {"goal": "整理邮件"})
