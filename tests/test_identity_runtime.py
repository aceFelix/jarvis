"""运行时播报/语音称呼从用户档案动态读取的契约测试。

@author aceFelix
@since 2026-12-10
"""

from __future__ import annotations

import time

import pytest

import agent.config.user_identity as identity_mod


@pytest.fixture
def address(monkeypatch):
    def _set(value: str):
        monkeypatch.setattr(identity_mod, "address_text", lambda: value)

    return _set


def test_hub_reminder_prefix_uses_address(address):
    from agent.serve.hub import _reminder_prefix

    address("Felix先生")
    assert _reminder_prefix() == "Felix先生，提醒您："
    address("您")
    assert _reminder_prefix() == "提醒您："


def test_realtime_farewell_and_confirm_use_address(address):
    from agent.talk.realtime_talk import default_instructions

    address("Felix先生")
    text = default_instructions("builtin")
    assert "好的Felix先生，我先退下了" in text
    assert "Felix先生，您是说……吗？" in text

    address("您")
    text = default_instructions("builtin")
    assert "好的，我先退下了" in text
    assert "您是说……吗？" in text
    assert "先生" not in text


def test_voice_mode_prompt_uses_address(address):
    from agent.voice.voice_config import voice_mode_prompt

    address("Felix先生")
    assert "好的Felix先生，我先退下了" in voice_mode_prompt()
    address("您")
    assert "好的，我先退下了" in voice_mode_prompt()


def test_work_break_uses_address(address):
    from agent.core.daemon.monitor import MonitorConfig, SystemMonitor

    monitor = SystemMonitor(
        MonitorConfig(work_break_interval=60),
        on_alert=lambda _a: None,
    )
    monitor.get_idle_time_seconds = lambda: 5  # type: ignore[method-assign]
    monitor._work_start_time = time.time() - 120

    address("Felix先生")
    assert monitor.check_work_break().startswith("Felix先生，您已连续工作")

    monitor._work_start_time = time.time() - 120
    address("您")
    assert monitor.check_work_break().startswith("您已连续工作")


def test_tool_search_hint_is_neutral():
    from pathlib import Path

    import agent.tools.tool_search as mod

    source = Path(mod.__file__).read_text(encoding="utf-8")
    assert "告知先生" not in source
    assert "告知用户" in source
