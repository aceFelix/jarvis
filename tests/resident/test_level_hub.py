"""电平总线单测：写入/读取/过期回落/清零/非法值。"""

from __future__ import annotations

import time

from agent.audio import level_hub


def test_feed_and_latest_roundtrip():
    level_hub.reset()
    level_hub.feed(0.42)
    assert abs(level_hub.latest() - 0.42) < 1e-6
    level_hub.reset()


def test_feed_clamps_out_of_range():
    level_hub.reset()
    level_hub.feed(5.0)
    assert level_hub.latest() == 1.0
    level_hub.feed(-1.0)
    assert level_hub.latest() == 0.0
    level_hub.reset()


def test_latest_expires_to_zero():
    level_hub.reset()
    level_hub.feed(0.8)
    time.sleep(0.05)
    assert level_hub.latest(max_age=0.01) == 0.0
    level_hub.reset()


def test_invalid_value_ignored():
    level_hub.reset()
    level_hub.feed("not-a-number")  # type: ignore[arg-type]
    assert level_hub.latest() == 0.0
    level_hub.reset()


def test_rms16_on_silence_and_tone():
    assert level_hub.rms16(b"") == 0.0
    # 16bit 满幅方波：RMS 约为 1.0（取 0x7FFF 两样本）
    loud = (32767).to_bytes(2, "little", signed=True) * 64
    assert level_hub.rms16(loud) > 0.9
