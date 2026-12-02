"""ResidentUI 单测：无终端宿主的如实降级行为。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from agent.resident.ui import ResidentUI


class _Log:
    """记录日志调用的桩。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def _rec(self, level):
        def _fn(fmt, *args, **kwargs):
            self.calls.append((level, str(fmt)))
        return _fn

    def __getattr__(self, name):
        return self._rec(name)


def test_info_warn_error_go_to_log():
    log = _Log()
    ui = ResidentUI(log)
    ui.info("hello")
    ui.warn("careful")
    ui.error("boom")
    levels = [c[0] for c in log.calls]
    assert levels == ["info", "warning", "error"]


def test_ask_user_returns_empty_and_warns():
    log = _Log()
    ui = ResidentUI(log)
    assert ui.ask_user("要继续吗？") == ""
    assert any(c[0] == "warning" for c in log.calls)


def test_on_status_forwarded_to_callback():
    seen: list[str] = []
    ui = ResidentUI(_Log(), on_status=seen.append)
    ui.on_status("listening")
    assert seen == ["listening"]


def test_on_volume_forwarded_without_callback_is_safe():
    ui = ResidentUI(_Log())
    ui.on_volume(0.5)  # 未注入回调：不得抛异常


def test_realtime_transcript_callbacks_do_not_raise():
    """实时引擎会调这三个转写回调；缺一个就会让整场会话异常退出
    （2026-12-02 实机：'ResidentUI' object has no attribute 'on_user_transcript'）。"""
    log = _Log()
    ui = ResidentUI(log)
    ui.on_user_transcript("你好")
    ui.on_ai_transcript("先生，你好")
    ui.on_ai_transcript_delta("先生")
    infos = [c for c in log.calls if c[0] == "info"]
    assert len(infos) >= 2
