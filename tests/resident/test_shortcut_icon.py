"""桌面快捷方式图标生成回归测试。

用户重设计了反应炉图标；这里锁定输出尺寸、透明通道与关键配色，避免后续
改动把图标生成成空白图或破坏安装器/桌面快捷方式的视觉一致性。

@author aceFelix
@since 2026-12-11
"""

from __future__ import annotations

from agent.resident import shortcut


def test_draw_icon_returns_rgba_256_image():
    image = shortcut._draw_icon()

    assert image.size == (256, 256)
    assert image.mode == "RGBA"
    assert image.getbbox() is not None, "图标不能是全透明空白图"


def test_draw_icon_contains_cyan_and_magenta_accents():
    pixels = shortcut._draw_icon().getdata()
    colors = {pixel[:3] for pixel in pixels if pixel[3] > 0}

    assert any(blue > red and blue > green for red, green, blue in colors)
    assert any(red > green and red > blue for red, green, blue in colors)
