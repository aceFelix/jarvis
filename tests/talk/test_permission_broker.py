"""权限二次确认桥测试。@author aceFelix @since 2026-11-29"""

from __future__ import annotations

import threading
import time

from agent.talk.delegate import PermissionBroker


def _broker(ttl: float = 0.5) -> tuple[PermissionBroker, list[str]]:
    questions: list[str] = []
    broker = PermissionBroker(ask_callback=questions.append, ttl_s=ttl)
    return broker, questions


def _wait_result(broker: PermissionBroker, **kwargs) -> tuple[threading.Thread, dict]:
    result: dict = {}

    def run() -> None:
        result["allow"] = broker.request(**kwargs)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, result


def test_allow_and_token() -> None:
    broker, questions = _broker()
    thread, result = _wait_result(
        broker,
        task_id="t1",
        action="修改 voice_barge.py",
        scope="agent/voice/voice_barge.py",
    )
    time.sleep(0.05)
    assert questions and "voice_barge.py" in questions[0]
    assert broker.feed_user_text("可以，允许") is True
    thread.join(1.0)
    assert result["allow"] is True
    assert broker.last_token


def test_deny() -> None:
    broker, _ = _broker()
    thread, result = _wait_result(broker, task_id="t1", action="删除文件")
    time.sleep(0.05)
    assert broker.feed_user_text("不行") is True
    thread.join(1.0)
    assert result["allow"] is False


def test_timeout_denies() -> None:
    broker, _ = _broker(ttl=0.05)
    thread, result = _wait_result(broker, task_id="t1", action="外发邮件")
    thread.join(1.0)
    assert result["allow"] is False


def test_fuzzy_answer_is_not_authorization() -> None:
    broker, _ = _broker(ttl=0.2)
    thread, result = _wait_result(broker, task_id="t1", action="写文件")
    time.sleep(0.05)
    assert broker.feed_user_text("我再想想") is True  # 命中待确认，但不放行
    assert result.get("allow") is None
    broker.feed_user_text("不行")
    thread.join(1.0)
    assert result["allow"] is False


def test_farewell_does_not_count_as_yes() -> None:
    """“好的好的退下吧”不能被当成授权（旧实现按子串“好”会误放行）。"""
    broker, _ = _broker(ttl=0.3)
    thread, result = _wait_result(broker, task_id="t1", action="写文件")
    time.sleep(0.05)
    assert broker.feed_user_text("好的好的退下吧") is True
    assert result.get("allow") is None
    broker.feed_user_text("不行")
    thread.join(1.0)
    assert result["allow"] is False
