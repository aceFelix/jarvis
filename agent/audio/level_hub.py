"""进程内音频电平总线：麦克风与扬声器的 RMS 统一喂到这里，供可视化读取。

为什么需要总线
--------------
反应炉粒子要随「谁在说话」波动，但电平散落在三条链路里：
- Jarvis voice 的播报电平在 `tts._PlaybackCallback.on_data`（PCM 块）；
- Jarvis voice 的聆听电平在 `stt/qwen.py` 的录音帧；
- Friday talk 的电平由 `realtime_engine` 自己算好（`ui.on_volume`）。

三条链路各自把 RMS 写进本模块，粒子窗口每帧读 `latest()`。写入是单个
float 赋值（GIL 原子），读取无锁；`latest()` 超过 `max_age` 未更新就返回 0，
避免停止说话后粒子卡在最后一下不回落。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import time

from agent.audio.dsp import rms

#: 最后一次写入的电平（0.0~1.0）
_level: float = 0.0
#: 最后一次写入的单调时钟
_fed_at: float = 0.0


def rms16(data: bytes) -> float:
    """16bit 单声道 PCM 的归一化 RMS（0.0~1.0），空数据返回 0。"""
    return rms(data)


def feed(level: float) -> None:
    """写入一帧电平（线程安全：单次 float 赋值）。非法值静默忽略。"""
    global _level, _fed_at
    try:
        _level = min(1.0, max(0.0, float(level)))
        _fed_at = time.monotonic()
    except (TypeError, ValueError):
        pass


def latest(max_age: float = 0.5) -> float:
    """读取最近电平；超过 ``max_age`` 秒没有新数据时返回 0（自然回落）。"""
    if _fed_at <= 0.0 or time.monotonic() - _fed_at > max_age:
        return 0.0
    return _level


def reset() -> None:
    """清零（语音会话结束时调用，让粒子回落到静息态）。"""
    global _level, _fed_at
    _level = 0.0
    _fed_at = 0.0


__all__ = ["feed", "latest", "reset", "rms16"]
