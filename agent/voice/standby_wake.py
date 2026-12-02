"""待机唤醒实现（由 /talk 宿主注入，不放在 talk 包里）。

为什么不在 talk 层直接实现
--------------------------
分层守卫（tests/test_audio_layering_guard.py）规定 `agent/talk` 不得 import
`agent.voice`——而待机监听需要 STT 工厂与唤醒词拼音匹配，两者都在 voice 包。
因此由宿主（终端 `voice_commands` / 托盘 `voice_host`）注入一个 async waiter，
`RealtimeTalk` 只负责在退下后调用它：职责上也更合理——“等唤醒”是语音能力，
不是实时引擎的职责。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

#: Friday talk 的待机唤醒词（与贾维斯的「贾维斯」区分，避免互相误唤醒）
FRIDAY_WAKE_WORDS: tuple[str, ...] = ("星期五", "friday")


async def wait_for_wake(
    settings: Any,
    ui: Any,
    should_stop: Callable[[], bool] | None = None,
    wake_words: tuple[str, ...] = FRIDAY_WAKE_WORDS,
) -> bool:
    """循环短录音，直到听到唤醒词。

    Args:
        settings: 全局配置（取 STT 模型与语音 Key）。
        ui: 宿主 UI（需 `info/warn/on_status`；托盘与终端都满足）。
        should_stop: 宿主停止探针（托盘 `_stop_requested` / 终端 ESC）。
        wake_words: 唤醒词表（默认「星期五 / friday」）。

    Returns:
        True = 听到唤醒词，宿主应重连；False = 被停止 / 识别异常。
    """
    import asyncio

    from agent.voice.stt import create_stt
    from agent.voice.voice_config import _voice_api_key
    from agent.voice.wake_words import matches_wake

    def _stopped() -> bool:
        return bool(should_stop()) if should_stop is not None else False

    ui.info("💤 待机中：说「星期五」唤醒（ESC 退出）")
    ui.on_status("standby")
    stt = create_stt(
        api_key=_voice_api_key(settings),
        model=settings.stt_model,
    )
    try:
        while not _stopped():
            if _esc_pressed():
                ui.info("ESC 退出待机")
                return False
            # 不下发 ASR 热词：voice_loop 已有实测教训（2026-11-09）——
            # 热词偏置会在静音/噪声上凭空输出唤醒词，变成误唤醒；
            # 近音字交给 matches_wake 的拼音层兜底。
            result = await asyncio.to_thread(lambda: stt.listen(max_seconds=6.0))
            text = str((result or {}).get("text") or "").strip()
            if text:
                ui.info(f"待机听到：{text}")
            if matches_wake(text, wake_words):
                return True
    except Exception as e:  # noqa: BLE001 - 待机识别失败不能炸掉宿主进程
        ui.warn(f"待机识别异常：{type(e).__name__}: {e}")
        return False
    finally:
        close = getattr(stt, "close", None)
        if callable(close):
            try:
                close()
            except Exception:  # noqa: BLE001, S110 - 关闭失败无补救手段
                pass
    return False


def _esc_pressed() -> bool:
    """待机期间检查 ESC（每轮录音之间检查，最多一轮录音的延迟）。"""
    try:
        import keyboard

        return bool(keyboard.is_pressed("esc"))
    except Exception:  # noqa: BLE001 - keyboard 不可用时视为未按下
        return False


def make_wake_waiter(settings: Any) -> Callable[..., Any]:
    """构造注入给 ``RealtimeTalk(wake_waiter=...)`` 的 waiter（绑定 settings）。"""

    async def _waiter(ui: Any, should_stop: Callable[[], bool] | None = None) -> bool:
        return await wait_for_wake(settings, ui, should_stop)

    return _waiter
