"""能力路由表测试。@author aceFelix @since 2026-11-30"""

from __future__ import annotations

from agent.talk.capabilities import CapabilityRouter


def test_direct_capabilities_are_kept_on_friday() -> None:
    router = CapabilityRouter()
    assert router.route("现在几点了").action == "direct"
    assert router.route("打开B站").tool == "open_url"
    assert router.route("当前目录下有什么").tool == "list_directory"


def test_multi_step_and_write_tasks_delegate() -> None:
    router = CapabilityRouter()
    for task in (
        "打开B站并搜索钢铁侠",
        "把 voice_barge.py 的关流顺序改一下",
        "运行测试并修复",
        "查明天天气",
    ):
        assert router.route(task).action == "delegate", task


def test_open_url_without_target_asks() -> None:
    router = CapabilityRouter()
    decision = router.route("打开那个网站")
    assert decision.action == "ask"
    assert decision.tool == "open_url"


def test_unknown_task_delegates_by_default() -> None:
    assert CapabilityRouter().route("帮我处理一下那个东西").action == "delegate"