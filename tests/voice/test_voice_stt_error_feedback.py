"""语音 STT 错误反馈与永久错误停止重试回归测试（aceFelix）。

背景（2026-12-15，见 docs/fixlogs/voice/voice-stt-error-feedback-fix.md）：
DashScope 账号状态异常时，服务端下发一条没有 ``type`` 的
``{"message": "Access denied, ..."}`` 后关闭 WebSocket。旧实现把它吞掉，
用户只看到反复「没听清」+ 麦克风图标闪烁。本文件锁定：

1. 无 ``type`` 的网关错误与标准 ``error`` 事件都能被提取并翻译；
2. 账号/鉴权/额度类永久错误上抛 ``VoiceServiceUnavailableError``，
   voice_loop 干净退出并外抛真实原因，不再每 3 秒重开麦克风；
3. 瞬时错误仍按原行为继续下一轮。

@author aceFelix
@since 2026-12-15
"""

from __future__ import annotations

import asyncio
import sys
import threading
from types import SimpleNamespace

import pytest

# 包 __init__ 用同名函数重导出遮蔽了模块属性，需从 sys.modules 取模块本体
import agent.voice.voice_loop  # noqa: F401
from agent.voice import stt as stt_module
from agent.voice.voice_errors import (
    VoiceServiceUnavailableError,
    extract_service_error,
    friendly_stt_error,
    is_permanent_stt_error,
)
from agent.voice.voice_events import STATE_EXITED, CollectingVoiceEvents

vl = sys.modules["agent.voice.voice_loop"]


class _FakeSTT:
    """最小 STT 假件：listen() 固定返回带 error 的结果。"""

    def __init__(self, error: str) -> None:
        self._error = error

    def listen(self, **kwargs) -> dict:
        return {"text": "", "duration": 0.0, "error": self._error}


@pytest.fixture(autouse=True)
def _reset_stop_flag():
    """隔离 STT 全局停止标志：避免其它用例残留导致误判。"""
    stt_module._reset_stop()
    yield
    stt_module._reset_stop()


def test_extract_service_error_accepts_typeless_gateway_payload() -> None:
    """无 type 的网关错误与标准 error 事件都要能提取，正常事件不误判。"""
    payload = {"message": "Access denied, please make sure your account is in good standing."}
    assert extract_service_error(payload) == payload["message"]
    assert extract_service_error(
        {"type": "error", "error": {"code": "Arrearage", "message": "Access denied"}}
    ) == "Arrearage - Access denied"
    assert extract_service_error({"type": "session.created", "message": "ignored"}) == ""


def test_friendly_error_keeps_raw_and_marks_permanent() -> None:
    """翻译后的提示保留原始信息、幂等，并能被永久错误判定识别。"""
    raw = "Access denied, please make sure your account is in good standing."
    msg = friendly_stt_error(raw)
    assert "拒绝访问" in msg
    assert raw in msg, "原始错误信息不能丢"
    assert is_permanent_stt_error(msg)
    assert friendly_stt_error(msg) == msg, "已翻译消息不应被二次包装"
    assert not is_permanent_stt_error("network timeout")


def test_round_raises_service_unavailable_on_permanent_error() -> None:
    """账号被拒绝属于永久错误：上抛致命错误，不能再打印「没听清」继续刷屏。"""
    events = CollectingVoiceEvents()
    settings = SimpleNamespace(
        voice_max_seconds=5,
        stt_silence_seconds=1.0,
        voice_idle_standby_seconds=10.0,
    )
    stt = _FakeSTT(
        friendly_stt_error("Access denied, please make sure your account is in good standing.")
    )

    with pytest.raises(VoiceServiceUnavailableError):
        asyncio.run(
            vl._voice_loop_round(
                events,
                settings,
                SimpleNamespace(),
                SimpleNamespace(),
                SimpleNamespace(),
                stt,
                threading.Event(),
                threading.Event(),
            )
        )

    assert not any(
        "没听清" in str(payload)
        for kind, payload in events.records
        if kind == "info"
    ), "永久错误不应被报成「没听清」"


def test_round_continues_on_transient_error() -> None:
    """普通瞬时错误仍继续下一轮，并把真实原因外抛给宿主。"""
    events = CollectingVoiceEvents()
    settings = SimpleNamespace(voice_max_seconds=5, stt_silence_seconds=1.0)
    stt = _FakeSTT("network timeout")

    cont = asyncio.run(
        vl._voice_loop_round(
            events,
            settings,
            SimpleNamespace(),
            SimpleNamespace(),
            SimpleNamespace(),
            stt,
            threading.Event(),
            threading.Event(),
        )
    )

    assert cont is True
    assert any(k == "error" and "network timeout" in str(p) for k, p in events.records)


def test_standby_round_raises_on_permanent_error() -> None:
    """待机唤醒遇到账号/鉴权错误同样退出，不能静默每 6 秒重开麦克风。"""
    stt = _FakeSTT(
        friendly_stt_error("Access denied, please make sure your account is in good standing.")
    )

    with pytest.raises(VoiceServiceUnavailableError):
        asyncio.run(vl._standby_round(SimpleNamespace(), stt))


def test_standby_round_ignores_transient_error() -> None:
    """待机时偶发网络错误保持静默继续等待唤醒。"""
    stt = _FakeSTT("network timeout")
    assert asyncio.run(vl._standby_round(SimpleNamespace(), stt)) == ""


def test_voice_loop_surfaces_permanent_error_and_exits(monkeypatch) -> None:
    """voice_loop 收到永久错误后应外抛真实原因并退出，不进入重试/待机循环。"""
    import agent.audio.mic_lock as voice_state
    import agent.voice as voice_pkg
    import agent.voice.tts as tts_mod

    monkeypatch.setattr(voice_pkg, "create_stt", lambda **kw: SimpleNamespace())
    monkeypatch.setattr(
        tts_mod, "CosyVoiceTTS", lambda **kw: SimpleNamespace(stop=lambda: None)
    )
    monkeypatch.setattr(voice_state, "acquire_voice_lock", lambda: (True, ""))
    monkeypatch.setattr(voice_state, "release_voice_lock", lambda: None)
    monkeypatch.setattr(vl, "_VOICE_REQUIRED_MODULES", ())

    async def fake_round(events, settings, loop, ctx, tts, stt, intr, stop, silence_state=None):
        raise VoiceServiceUnavailableError(
            friendly_stt_error(
                "Access denied, please make sure your account is in good standing."
            )
        )

    monkeypatch.setattr(vl, "_voice_loop_round", fake_round)

    class _Ctx:
        def __init__(self) -> None:
            self.messages: list = []
            self.abort_event = asyncio.Event()
            self.on_assistant_text = None
            self.tts_ok = True

    class _Loop:
        def __init__(self) -> None:
            self._system = ""
            self._thinking = False

        def is_thinking_enabled(self) -> bool:
            return self._thinking

        def set_thinking_enabled(self, on: bool) -> None:
            self._thinking = on

    settings = SimpleNamespace(
        api_key="test-key",
        verbose=False,
        voice_max_seconds=5,
        stt_silence_seconds=1.0,
        stt_model="fake-stt",
        tts_model="fake-tts",
        tts_voice="fake-voice",
        tts_volume=50,
        tts_speech_rate=1.0,
        tts_pitch_rate=1.0,
    )
    events = CollectingVoiceEvents()

    asyncio.run(
        vl.voice_loop(
            events,
            settings,
            _Loop(),
            _Ctx(),
            stop_event=threading.Event(),
            interrupt_event=threading.Event(),
        )
    )

    errors = [str(payload) for kind, payload in events.records if kind == "error"]
    assert any("拒绝访问" in err and "已退出语音模式" in err for err in errors), (
        f"真实原因未外抛给宿主: {errors!r}"
    )
    assert events.states()[-1] == STATE_EXITED
    assert "standby" not in events.states(), "永久错误后不应退到待机继续开麦"
