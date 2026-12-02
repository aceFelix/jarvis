"""RealtimeTalk 待机循环单测：waiter 注入、停止探针、退下/退出分流。

唤醒实现本身在 `agent/voice/standby_wake.py`（见 tests/voice/test_standby_wake.py）；
这里只验证 talk 层的控制流（不依赖 voice，遵守分层守卫）。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import asyncio

from agent.config.settings import Settings
from agent.talk.realtime_talk import RealtimeTalk
from agent.voice.standby_wake import FRIDAY_WAKE_WORDS
from agent.voice.wake_words import matches_wake


class _UI:
    """最小 UI 桩。"""

    def __init__(self) -> None:
        self.infos: list[str] = []
        self.status: list[str] = []

    def info(self, msg: str = "") -> None:
        self.infos.append(str(msg))

    def warn(self, msg: str = "") -> None:
        self.infos.append("WARN:" + str(msg))

    def error(self, msg: str = "") -> None:
        self.infos.append("ERR:" + str(msg))

    def on_status(self, status: str) -> None:
        self.status.append(status)


def _make_rt(wake_waiter=None) -> RealtimeTalk:
    return RealtimeTalk(
        api_key="test-key",
        delegate_settings=Settings(),
        wake_waiter=wake_waiter,
    )


def test_friday_wake_words_matching():
    """「星期五 / friday」能命中；普通句子与贾维斯的词不误唤醒。"""
    assert matches_wake("星期五", FRIDAY_WAKE_WORDS)
    assert matches_wake("friday", FRIDAY_WAKE_WORDS)
    assert not matches_wake("今天天气不错", FRIDAY_WAKE_WORDS)
    assert not matches_wake("贾维斯", FRIDAY_WAKE_WORDS)


def test_wait_for_wake_returns_true_when_waiter_says_yes():
    async def waiter(ui, should_stop=None):
        ui.on_status("standby")
        return True

    rt = _make_rt(waiter)
    ui = _UI()
    assert asyncio.run(rt._wait_for_wake(ui)) is True
    assert "standby" in ui.status


def test_wait_for_wake_without_waiter_exits():
    """宿主未注入 waiter 时直接退出（不假装待机）。"""
    rt = _make_rt()
    assert asyncio.run(rt._wait_for_wake(_UI())) is False


def test_wait_for_wake_receives_stop_probe():
    async def waiter(ui, should_stop=None):
        return not (should_stop is not None and should_stop())

    rt = _make_rt(waiter)
    rt._stop_requested = True
    assert asyncio.run(rt._wait_for_wake(_UI())) is False


def test_graceful_stop_marks_standby():
    """end_conversation（退下）走待机；ESC/stop 走彻底退出。"""
    rt = _make_rt()
    assert rt._ended_by_tool is False
    rt._request_graceful_stop()
    assert rt._ended_by_tool is True


def test_stop_sets_stop_requested():
    rt = _make_rt()
    rt.stop()
    assert rt._stop_requested is True
