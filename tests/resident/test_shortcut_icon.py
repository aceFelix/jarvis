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


def test_force_refreshes_existing_icon(monkeypatch, tmp_path):
    icon = tmp_path / ".jarvis" / "jarvis.ico"
    icon.parent.mkdir(parents=True)
    icon.write_bytes(b"old-icon")
    monkeypatch.setattr(shortcut.Path, "home", classmethod(lambda _cls: tmp_path))

    result = shortcut.ensure_icon(force=True)

    assert result == icon
    assert icon.read_bytes() != b"old-icon"


def test_tray_icon_prefers_shared_ico(monkeypatch, tmp_path):
    from agent.resident import app

    icon_file = tmp_path / "jarvis.ico"
    icon_file.write_bytes(b"icon")

    class _FakeQIcon:
        def __init__(self, path):
            self.path = path

    monkeypatch.setattr(shortcut, "ensure_icon", lambda force=False: icon_file)

    icon = app._make_icon(_FakeQIcon, None, None, None, None, None, "jarvis")

    assert icon.path == str(icon_file)
