"""Neon 启动反应炉画布测试：角色色、dash、三角核心与定格帧。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

from agent.ui.boot_animation import _final_renderable, render_theme_preview
from agent.ui.boot_canvas import BrailleCanvas, PixelRole, calc_geo
from agent.ui.boot_reactor import draw_neon
from agent.ui.themes import get_theme


def test_braille_cell_prefers_accent_over_primary():
    canvas = BrailleCanvas(4, 4)
    canvas._set(1, 1, 0.4, PixelRole.PRIMARY)
    canvas._set(1, 1, 0.4, PixelRole.ACCENT)
    text = canvas.render(get_theme("neon"))
    styles = {span.style for span in text.spans}
    assert get_theme("neon").accent in styles


def test_neon_draw_produces_braille_and_accent_pixels():
    geo = calc_geo(100, 30)
    assert geo is not None
    canvas = BrailleCanvas(geo.w, geo.h)
    draw_neon(canvas, geo, elapsed=2.0, power=1.0)
    text = canvas.render(get_theme("neon"))
    plain = text.plain
    assert any("\u2800" <= ch <= "\u28ff" for ch in plain)
    styles = {span.style for span in text.spans}
    assert get_theme("neon").accent in styles


def test_neon_static_frame_keeps_reactor_and_theme_title(monkeypatch):
    import io
    from rich.console import Console

    monkeypatch.setattr(
        "shutil.get_terminal_size",
        lambda *args, **kwargs: __import__("os").terminal_size((100, 30)),
    )
    buf = io.StringIO()
    Console(file=buf, width=100, force_terminal=False, legacy_windows=False).print(
        _final_renderable(("deepseek", "deepseek-flash", "E:\\work"),
                          render_width=100, theme=get_theme("neon"))
    )
    text = buf.getvalue()
    assert "J.A.R.V.I.S" in text
    assert any("\u2800" <= ch <= "\u28ff" for ch in text)


def test_theme_preview_returns_three_rows():
    preview = render_theme_preview("neon")
    assert len(preview.renderables) == 3
