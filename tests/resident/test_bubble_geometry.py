"""托盘气泡定位单测：贴图标上方居中、屏幕边界钳制、无锚点兜底。

只测纯函数 `compute_position`，不创建 QWidget（无需 GUI 环境）。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from agent.resident.bubble_geometry import EDGE_GAP, compute_position

SCREEN = (0, 0, 1920, 1040)


def test_bubble_sits_above_anchor_and_centered():
    anchor = (1600, 1000, 24, 24)  # 中部托盘区域，不该被屏幕边钳制
    x, y = compute_position(SCREEN, anchor, 320, 120)
    assert x + 160 == 1612, "气泡应在图标正上方水平居中"
    assert y + 120 + EDGE_GAP == 1000, "气泡底边（尾巴）应贴图标顶部并留间距"


def test_bubble_clamped_to_right_edge():
    anchor = (1910, 1000, 20, 20)
    x, _y = compute_position(SCREEN, anchor, 320, 120)
    assert x + 320 <= 1920 - EDGE_GAP


def test_bubble_clamped_to_top_edge():
    anchor = (500, 30, 24, 24)  # 图标异常贴近顶部时
    _x, y = compute_position(SCREEN, anchor, 320, 120)
    assert y >= EDGE_GAP


def test_fallback_without_anchor_uses_bottom_right():
    x, y = compute_position(SCREEN, None, 320, 120)
    assert 0 < x < 1920
    assert 0 < y < 1040
