"""JARVIS 启动动画 —— 方舟反应炉粒子动态光环。

终端形态由三部分组成：``boot_canvas``（Braille 像素/几何）、``boot_reactor``
（经典与 Neon 两套反应炉帧）、本文件（时间线、Live、终端尺寸与定格帧）。

**两阶段动画 + 定格帧分流**:
  Phase-1 启动渐亮 (0~1.0s) —— power 从 0→1 渐亮，画布随窗口尺寸动态调整
  Phase-2 展示循环 (1.0~3.5s) —— 满功率持续旋转/脉动/粒子跑动
  Live 退出后按"定格瞬间的窗口大小"输出静态定格帧：
  - 小窗（宽 ≤ 120 列）：静态反应炉定格帧 + 标题 + 紧凑信息面板；
    尺寸与动画最后一帧完全一致（直接继承其几何参数，不缩放）；
  - 大窗/最大化（宽 > 120 列）：大号 J.A.R.V.I.S 方块艺术字 + 紧凑信息面板。

降级策略：终端太窄/太矮/非 TTY/无 Rich 时返回 False，调用方回退简单横幅。

@author aceFelix
@since 2026-12-02
@updated 2026-12-13  # 拆出 boot_canvas / boot_reactor，新增主题参数
"""

from __future__ import annotations

import shutil
import time
from typing import Any

from rich.align import Align
from rich.console import Console, Group
from rich.live import Live
from rich.padding import Padding
from rich.text import Text

from agent.ui.boot_canvas import BrailleCanvas, ReactorGeo
from agent.ui.boot_canvas import calc_geo as _calc_geo
from agent.ui.boot_reactor import draw_reactor
from agent.ui.themes import DEFAULT_THEME, CliTheme, get_theme

# ---- 兼容旧测试/调用点：这些名字原先在本模块定义 ----
# 新实现位于 boot_canvas / boot_reactor；保留 re-export 不改变 import 路径。
# 作者：aceFelix

# 命令提示行：必须单行展示。加入 /theme 后仍由 _banner_content_width 动态定宽。
_HELP_HINT = "/help 命令 · /theme 主题 · /voice 语音 · /talk 实时聊天 · /exit 退出"
_BANNER_MIN_CONTENT_WIDTH = 40
_BANNER_WIDTH_SLACK = 4
_BANNER_MAX_PAD = 20


def _smoothstep(x: float) -> float:
    """0~1 平滑插值，用于启动渐亮与收束。"""
    x = 0.0 if x < 0 else (1.0 if x > 1 else x)
    return x * x * (3 - 2 * x)


def _compose(canvas: BrailleCanvas, _geo: ReactorGeo,
             power: float, elapsed: float, *,
             phase: str, info: tuple[str, str, str] | None = None,
             theme: CliTheme | None = None) -> Group:
    """把反应炉 + 标题/状态组合成一组居中渲染块。"""
    theme = theme or get_theme(DEFAULT_THEME)
    parts: list = [Align.center(canvas.render(theme))]

    parts.append(Align.center(
        Text("J.A.R.V.I.S", style=f"bold {theme.primary}")
    ))
    parts.append(Align.center(
        Text("Just A Rather Very Intelligent System", style=theme.dim)
    ))

    if phase == "boot":
        dots = "." * (int(elapsed * 5) % 4)
        parts.append(Align.center(Text(f"系统启动中{dots}", style=theme.primary_dim)))
    elif phase == "showcase":
        parts.append(Align.center(
            Text("系统就绪", style=f"{theme.primary_bright} {theme.primary}")
        ))
    return Group(*parts)


def _banner_content_width(info: tuple[str, str, str]) -> int:
    """按会话信息动态计算面板内容宽（作者：aceFelix）。"""
    from rich.cells import cell_len

    vendor, model, _workdir = info
    widths = [cell_len(_HELP_HINT)]
    if vendor or model:
        widths.append(cell_len(f"vendor {vendor}   model {model}"))
    return max(max(widths) + _BANNER_WIDTH_SLACK, _BANNER_MIN_CONTENT_WIDTH)


def _banner_total_width(info: tuple[str, str, str]) -> int:
    """面板外框总宽 = 内容宽 + 左右 padding 各 1 + 左右边框各 1。"""
    return _banner_content_width(info) + 4


def _compact_banner(info: tuple[str, str, str],
                    theme: CliTheme | None = None) -> Any:
    """紧凑会话信息面板；宽度按内容动态计算。"""
    theme = theme or get_theme(DEFAULT_THEME)
    vendor, model, workdir = info

    lines: list[Text] = []
    if vendor or model:
        line1 = Text()
        line1.append("vendor ", style=theme.dim)
        line1.append(vendor, style=theme.primary)
        line1.append("   model ", style=theme.dim)
        line1.append(model, style=theme.primary)
        lines.append(line1)
    if workdir:
        line2 = Text()
        line2.append("workdir  ", style=theme.dim)
        line2.append(workdir, style=theme.primary_soft)
        lines.append(line2)
    lines.append(Text())
    lines.append(Text(_HELP_HINT, style=theme.dim))

    from rich.panel import Panel

    return Panel(
        Text("\n").join(lines),
        width=_banner_total_width(info),
        border_style=theme.primary,
        padding=(0, 1),
    )


# 动画时间线常量（总时长 ≤ 8s）
_BOOT_DURATION = 1.0
_SHOWCASE_DURATION = 3.5
_BANNER_DURATION = 4.5
_FRAME_INTERVAL = 0.045

# 大窗（最大化）判定阈值（列）。
_LARGE_TERMINAL_WIDTH = 120
_RESTORE_TARGET_WIDTH = 80


def _geo_for(cols: int, rows: int, theme: CliTheme) -> ReactorGeo | None:
    """按主题选择画布预算。

    Neon 的层数更多，必须换更大的画布：普通终端多留 1 行给反应炉，
    并将可用高度利用率从 0.72 提到 0.80；经典主题保持原尺寸。
    """
    if theme.name == "neon":
        return _calc_geo(cols, rows, reserve_rows=10, canvas_ratio=0.80)
    return _calc_geo(cols, rows)

# ---- J.A.R.V.I.S 方块艺术字（7 行字形）----
_ART_GLYPHS: dict[str, tuple[str, ...]] = {
    "J": (
        "     ██╗", "     ██║", "     ██║", "██   ██║", "╚█████╔╝",
        " ╚════╝ ", "        ",
    ),
    "A": (
        " █████╗ ", "██╔══██╗", "███████║", "██╔══██║", "██║  ██║",
        "╚═╝  ╚═╝", "        ",
    ),
    "R": (
        "██████╗ ", "██╔══██╗", "██████╔╝", "██╔══██╗", "██║  ██║",
        "╚═╝  ╚═╝", "        ",
    ),
    "V": (
        "██╗   ██╗", "██║   ██║", "██║   ██║", "╚██╗ ██╔╝", " ╚███╔═╝ ",
        "  ╚══╝   ", "         ",
    ),
    "I": ("██╗", "██║", "██║", "██║", "██║", "╚═╝", "   "),
    "S": (
        "███████╗ ", "██╔════╝ ", "╚█████╗  ", " ╚═══██╗ ", "██████╔╝ ",
        "╚═════╝  ", "         ",
    ),
}
_ART_GAP = 1


def play_boot_animation(console: Console | None,
                        vendor: str, model: str, workdir: str,
                        *, theme: str = DEFAULT_THEME) -> bool:
    """播放启动动画（自适应尺寸 + 两阶段展示 + 静态横幅）。

    Args:
        console: REPL 的 Rich Console。
        vendor / model / workdir: 会话信息。
        theme: ``jarvis`` / ``neon``；未知值回退 jarvis。

    Returns:
        成功返回 True；环境不支持时返回 False（调用方回退简单 Panel）。
    """
    if console is None:
        return False
    theme_spec = get_theme(theme)
    try:
        init_size = console.size
        is_tty = console.is_terminal
    except Exception:
        return False
    del init_size, is_tty

    try:
        live_console = Console()
        if not live_console.is_terminal:
            live_console = console
    except Exception:
        live_console = console

    def _fresh_geo() -> ReactorGeo | None:
        try:
            size = live_console.size
        except Exception:
            return None
        return _geo_for(size.width, size.height, theme_spec)

    geo = _fresh_geo()
    if geo is None:
        return False

    canvas = BrailleCanvas(geo.w, geo.h)
    start = time.monotonic()
    total = _BANNER_DURATION
    info = (vendor, model, workdir)
    _resize_check_every = 8

    try:
        with Live(console=live_console, refresh_per_second=22,
                  transient=True, screen=False) as live:
            frame = 0
            while True:
                elapsed = time.monotonic() - start
                if elapsed >= total:
                    break
                if frame % _resize_check_every == 0:
                    new_geo = _fresh_geo()
                    if new_geo is not None and (
                        new_geo.w != geo.w or new_geo.h != geo.h
                    ):
                        geo = new_geo
                        canvas = BrailleCanvas(geo.w, geo.h)
                power = _smoothstep(min(1.0, elapsed / 0.6))
                if elapsed < _BOOT_DURATION:
                    phase = "boot"
                elif elapsed < _SHOWCASE_DURATION:
                    phase = "showcase"
                else:
                    break
                draw_reactor(canvas, geo, elapsed, power, theme_spec)
                live.update(_compose(canvas, geo, power, elapsed,
                                     phase=phase, info=None, theme=theme_spec))
                time.sleep(_FRAME_INTERVAL)
                frame += 1
    except KeyboardInterrupt:
        try:
            console.print(_banner_with_safe_center(info, console.size.width,
                                                   theme=theme_spec))
        except Exception:
            return False
    except Exception:
        return False

    try:
        console.print(_final_renderable(info, console.size.width,
                                        anim_geo=geo, theme=theme_spec))
    except Exception:
        try:
            console.print(_banner_with_safe_center(info, console.size.width,
                                                   theme=theme_spec))
        except Exception:
            pass
    return True


def _banner_with_safe_center(info: tuple[str, str, str],
                             render_width: int | None = None,
                             assume_width: int | None = None,
                             theme: CliTheme | None = None) -> Any:
    """紧凑横幅 + 安全居中（作者：aceFelix）。"""
    theme = theme or get_theme(DEFAULT_THEME)
    if assume_width is not None:
        real_w = assume_width
    else:
        try:
            real_w = shutil.get_terminal_size().columns
        except Exception:
            real_w = 80
    box_w = _banner_total_width(info)
    candidates = [(real_w - box_w) // 2, _BANNER_MAX_PAD]
    if render_width is not None:
        candidates.append(render_width - box_w)
    pad = max(0, min(candidates))
    return Padding(_compact_banner(info, theme), (1, 0, 0, pad))


def _ascii_art_lines(word: str = "JARVIS") -> list[str]:
    """拼接方块字符艺术字行；逐行校验等宽并剔除全空行。"""
    glyphs = [_ART_GLYPHS[c] for c in word.upper()]
    for glyph in glyphs:
        assert len(set(map(len, glyph))) == 1, "艺术字字形各行宽度不一致"
    n_rows = len(glyphs[0])
    gap = " " * _ART_GAP
    rows = [gap.join(g[r] for g in glyphs) for r in range(n_rows)]
    return [r for r in rows if r.strip()]


def _ascii_art_banner(info: tuple[str, str, str],
                      render_width: int | None = None,
                      theme: CliTheme | None = None) -> Any:
    """大窗（最大化）定格帧：方块艺术字 + 紧凑信息面板。"""
    theme = theme or get_theme(DEFAULT_THEME)
    art = Text()
    lines = _ascii_art_lines("JARVIS")
    for i, line in enumerate(lines):
        color = theme.primary_bright if i < len(lines) // 2 else theme.primary
        art.append(line + "\n", style=color)
    subtitle = "Just A Rather Very Intelligent System"

    from rich.cells import cell_len

    def _pre_center_pad(width: int) -> int:
        candidates = [(_RESTORE_TARGET_WIDTH - width) // 2]
        if render_width is not None:
            candidates.append(render_width - width)
        return max(0, min(candidates))

    art_pad = _pre_center_pad(max(len(line) for line in lines))
    sub_pad = _pre_center_pad(cell_len(subtitle))
    return Group(
        Padding(art, (1, 0, 0, art_pad)),
        Padding(Text(subtitle, style=theme.dim), (0, 0, 0, sub_pad)),
        Text(),
        _banner_with_safe_center(info, render_width=render_width,
                                 assume_width=_RESTORE_TARGET_WIDTH, theme=theme),
    )


def _static_reactor_frame(geo: ReactorGeo, info: tuple[str, str, str],
                          theme: CliTheme | None = None) -> Group:
    """小窗定格帧：满功率静态反应炉 + 标题三行 + 紧凑信息面板。"""
    theme = theme or get_theme(DEFAULT_THEME)
    canvas = BrailleCanvas(geo.w, geo.h)
    draw_reactor(canvas, geo, elapsed=2.0, power=1.0, theme=theme)
    title = Text("J.A.R.V.I.S", style=f"bold {theme.primary}")
    subtitle = Text("Just A Rather Very Intelligent System", style=theme.dim)
    ready = Text("系统就绪", style=theme.primary_bright)
    return Group(
        Align.center(canvas.render(theme)),
        Align.center(title),
        Align.center(subtitle),
        Align.center(ready),
        Text(),
        _banner_with_safe_center(info, theme=theme),
    )


def _final_renderable(info: tuple[str, str, str],
                      render_width: int | None = None,
                      anim_geo: ReactorGeo | None = None,
                      theme: CliTheme | None = None) -> Any:
    """启动完成定格帧分流（作者：aceFelix）。"""
    theme = theme or get_theme(DEFAULT_THEME)
    try:
        cols = shutil.get_terminal_size().columns
        rows = shutil.get_terminal_size().lines
    except Exception:
        cols, rows = 80, 24
    if cols <= _LARGE_TERMINAL_WIDTH:
        geo = anim_geo if anim_geo is not None else _geo_for(cols, rows, theme)
        if geo is not None:
            return _static_reactor_frame(geo, info, theme)
    return _ascii_art_banner(info, render_width=render_width, theme=theme)


def render_theme_preview(theme_name: str, width: int = 64) -> Any:
    """渲染 `/theme preview` 用的小型静态反应炉与主题标签。"""
    theme = get_theme(theme_name)
    geo = _geo_for(max(44, width), 30, theme) or ReactorGeo(
        w=44, h=44, cx=21.5, cy=21.5,
        r_out=18.0, r_coil=14.0, r_in=9.5, r_core=4.3, r_part=20.0, step=1.0,
    )
    canvas = BrailleCanvas(geo.w, geo.h)
    draw_reactor(canvas, geo, elapsed=2.0, power=1.0, theme=theme)
    return Group(
        Align.center(canvas.render(theme)),
        Align.center(Text(theme.label, style=f"bold {theme.primary}")),
        Align.center(Text(theme.description, style=theme.dim)),
    )


__all__ = [
    "_BANNER_MAX_PAD",
    "_HELP_HINT",
    "_RESTORE_TARGET_WIDTH",
    "_ascii_art_lines",
    "_banner_total_width",
    "_banner_with_safe_center",
    "_calc_geo",
    "_compact_banner",
    "_final_renderable",
    "_static_reactor_frame",
    "play_boot_animation",
    "render_theme_preview",
]
