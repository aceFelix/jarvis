"""待机唤醒实现单测：听到即返回、停止/ESC 退出、STT 关闭。

不碰真实音频：STT 用假实现注入。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import asyncio

from agent.config.settings import Settings
from agent.voice import standby_wake


class _UI:
    """最小 UI 桩。"""

    def __init__(self) -> None:
        self.infos: list[str] = []
        self.status: list[str] = []

    def info(self, msg: str = "") -> None:
        self.infos.append(str(msg))

    def warn(self, msg: str = "") -> None:
        self.infos.append("WARN:" + str(msg))

    def on_status(self, status: str) -> None:
        self.status.append(status)


class _FakeSTT:
    """按序返回预设转写；记录是否被关闭。"""

    def __init__(self, texts: list[str]) -> None:
        self._texts = list(texts)
        self.closed = False

    def listen(self, **kwargs) -> dict:
        return {"text": self._texts.pop(0) if self._texts else ""}

    def close(self) -> None:
        self.closed = True


def _patch_stt(monkeypatch, fake: _FakeSTT) -> None:
    import agent.voice.stt as stt_pkg

    monkeypatch.setattr(stt_pkg, "create_stt", lambda **kwargs: fake)
    monkeypatch.setattr("agent.voice.voice_config._voice_api_key", lambda s: "k")
    monkeypatch.setattr(standby_wake, "_esc_pressed", lambda: False)


def test_wait_for_wake_hits(monkeypatch):
    fake = _FakeSTT(["随便说说", "星期五"])
    _patch_stt(monkeypatch, fake)
    ui = _UI()
    assert asyncio.run(standby_wake.wait_for_wake(Settings(), ui)) is True
    assert fake.closed is True, "待机结束必须关闭 STT 连接"
    assert "standby" in ui.status


def test_wait_for_wake_respects_stop(monkeypatch):
    fake = _FakeSTT(["a", "b"])
    _patch_stt(monkeypatch, fake)
    assert (
        asyncio.run(
            standby_wake.wait_for_wake(
                Settings(), _UI(), should_stop=lambda: True
            )
        )
        is False
    )


def test_wait_for_wake_esc_exits(monkeypatch):
    fake = _FakeSTT(["a"])
    _patch_stt(monkeypatch, fake)
    monkeypatch.setattr(standby_wake, "_esc_pressed", lambda: True)
    assert asyncio.run(standby_wake.wait_for_wake(Settings(), _UI())) is False
