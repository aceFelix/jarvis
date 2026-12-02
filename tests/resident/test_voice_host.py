"""语音宿主状态机单测：进入/退出模式、幂等停止、停止打断运行中的会话。

不碰真实音频：monkeypatch `voice_loop` 为快速返回 / 响应 stop_event 的假协程。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import asyncio
import sys
import time

from agent.resident import voice_host as vh


def _patch_voice_loop(monkeypatch, fake) -> None:
    """把 ``agent.voice.voice_loop`` 模块里的 voice_loop 换成假协程。

    注意不能直接 monkeypatch ``agent.voice.voice_loop``：包属性已被重导出为
    函数（``agent/voice/__init__.py``），属性访问拿到的是函数不是模块；
    必须从 sys.modules 取真模块再换属性。
    """
    monkeypatch.setattr(sys.modules["agent.voice.voice_loop"], "voice_loop", fake)


class _Log:
    """最小 Logger 桩：吞掉所有日志调用。"""

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


class _FakeSession:
    query_loop = None
    ctx = None
    provider = None
    registry = None


def _make_host() -> vh.VoiceHost:
    events: list[tuple[str, str]] = []
    host = vh.VoiceHost(
        settings=object(),
        log=_Log(),
        emit_state=lambda mode, text: events.append((mode, text)),
        session_factory=lambda: _FakeSession(),
    )
    host.events = events  # 测试辅助属性（VoiceHost 无 __slots__）
    return host


def _wait_idle(host: vh.VoiceHost, timeout: float = 2.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if host.mode == vh.MODE_IDLE:
            return True
        time.sleep(0.02)
    return False


def test_initial_state_is_idle():
    host = _make_host()
    assert host.mode == vh.MODE_IDLE
    assert host.is_active() is False


def test_start_jarvis_enters_mode_then_exits(monkeypatch):
    async def fake_loop(events, settings, loop, ctx, *, stop_event=None,
                        interrupt_event=None, on_turn_end=None):
        await asyncio.sleep(0.05)

    _patch_voice_loop(monkeypatch, fake_loop)
    host = _make_host()
    assert host.start_jarvis() is True
    assert host.mode == vh.MODE_JARVIS
    assert host.is_active() is True
    assert _wait_idle(host), "假协程结束后应回到 idle"
    assert (vh.MODE_JARVIS, "启动中") in host.events
    assert (vh.MODE_IDLE, "已结束") in host.events


def test_stop_is_idempotent_when_idle():
    host = _make_host()
    host.stop()
    host.stop()
    assert host.mode == vh.MODE_IDLE


def test_stop_interrupts_running_session(monkeypatch):
    async def fake_loop(events, settings, loop, ctx, *, stop_event=None,
                        interrupt_event=None, on_turn_end=None):
        while stop_event is not None and not stop_event.is_set():
            await asyncio.sleep(0.01)

    _patch_voice_loop(monkeypatch, fake_loop)
    host = _make_host()
    host.start_jarvis()
    time.sleep(0.1)
    assert host.mode == vh.MODE_JARVIS
    host.stop()
    assert host.mode == vh.MODE_IDLE
    assert _wait_idle(host), "停止信号发出后线程应自行退出"


def test_is_busy_excludes_standby():
    """待机不算忙：否则待机时所有主动提醒都会跳过朗读（2026-12-02 事故）。"""
    host = _make_host()
    assert host.is_busy() is False
    host._mode = vh.MODE_JARVIS
    host._set_state("standby")
    assert host.is_busy() is False, "待机不应被视为忙"
    host._set_state("listening")
    assert host.is_busy() is True, "聆听中应视为忙"
    host._set_state("speaking")
    assert host.is_busy() is True, "播报中应视为忙"
    host._mode = vh.MODE_IDLE
    assert host.is_busy() is False
