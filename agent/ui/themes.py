"""终端主题注册表与 Rich / prompt_toolkit 适配。

主题只描述语义色板，不直接依赖 Rich 或 prompt_toolkit；两个适配函数在调用时
惰性导入，缺少可选依赖时由上层回退。新增主题只改本文件的 ``THEMES``，启动动画、
CLI、补全与思考面板都从这里取色。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DEFAULT_THEME = "jarvis"


@dataclass(frozen=True)
class CliTheme:
    """一套终端主题的完整语义色板。"""

    name: str
    label: str
    description: str
    bg_deep: str
    bg_mid: str
    bg_center: str
    primary: str
    primary_soft: str
    primary_bright: str
    primary_dim: str
    structure: str
    structure_dark: str
    tick: str
    accent: str
    accent_soft: str
    text: str
    text_soft: str
    dim: str
    core_top: str
    core_bottom: str
    ok: str
    warn: str
    error: str


#: 现有蓝色方舟反应炉的终端色板；保持旧观感。
THEME_JARVIS = CliTheme(
    name="jarvis",
    label="JARVIS Blue",
    description="现有电光蓝方舟反应炉，默认主题",
    bg_deep="#03060a",
    bg_mid="#071019",
    bg_center="#0a1830",
    primary="#5bc8ff",
    primary_soft="#2f8fe0",
    primary_bright="#bfe8ff",
    primary_dim="#1c5a96",
    structure="#133352",
    structure_dark="#0d3c5c",
    tick="#1d6a92",
    accent="#ff2d78",
    accent_soft="#ff7ba6",
    text="#e6f7ff",
    text_soft="#dff8ff",
    dim="#7f9db0",
    core_top="#ffffff",
    core_bottom="#5bc8ff",
    ok="#33f0c0",
    warn="#ffb347",
    error="#ff4d6a",
)

#: Neon Doctrine：深渊黑 + 电光青主色 + 品红稀有强调。
THEME_NEON = CliTheme(
    name="neon",
    label="Neon Reactor",
    description="SVG 同源九层反应炉与青/品红赛博配色",
    bg_deep="#01040a",
    bg_mid="#050d1c",
    bg_center="#0a1830",
    primary="#00d4ff",
    primary_soft="#35e0ff",
    primary_bright="#8deeff",
    primary_dim="#0b4d66",
    structure="#0f4d70",
    structure_dark="#0d3c5c",
    tick="#1d6a92",
    accent="#ff2d78",
    accent_soft="#ff7ba6",
    text="#eefaff",
    text_soft="#dff8ff",
    dim="#5fc8e8",
    core_top="#9df2ff",
    core_bottom="#00b4e6",
    ok="#33f0c0",
    warn="#ffb347",
    error="#ff4d6a",
)

THEMES: dict[str, CliTheme] = {
    THEME_JARVIS.name: THEME_JARVIS,
    THEME_NEON.name: THEME_NEON,
}


def theme_choices() -> tuple[str, ...]:
    """返回可选主题名（默认主题在前）。"""
    return (DEFAULT_THEME, *(name for name in THEMES if name != DEFAULT_THEME))


def get_theme(name: str) -> CliTheme:
    """按名称取主题；未知名称回退默认主题。

    只用于读取旧配置和启动降级；``/theme <未知值>`` 的校验由命令层负责，
    不能把未知值静默写回配置。
    """
    return THEMES.get(str(name or "").strip().lower(), THEMES[DEFAULT_THEME])


def to_rich_theme(theme: CliTheme) -> Any:
    """把语义色板转换为 Rich ``Theme``。

    同时覆盖 ``cyan/blue/magenta/green/yellow/red/dim`` 等内置样式名，使现有
    工具面板、表格、Markdown 和状态输出无需逐处改色即可跟随主题。
    """
    from rich.theme import Theme

    return Theme({
        "jarvis.primary": theme.primary,
        "jarvis.primary_soft": theme.primary_soft,
        "jarvis.primary_bright": theme.primary_bright,
        "jarvis.primary_dim": theme.primary_dim,
        "jarvis.structure": theme.structure,
        "jarvis.accent": theme.accent,
        "jarvis.text": theme.text,
        "jarvis.dim": theme.dim,
        "jarvis.ok": theme.ok,
        "jarvis.warn": theme.warn,
        "jarvis.error": theme.error,
        "jarvis.thinking.text": theme.dim,
        "jarvis.thinking.border": theme.structure,
        "cyan": theme.primary,
        "bright_cyan": theme.primary_bright,
        "blue": theme.primary_soft,
        "magenta": theme.accent,
        "green": theme.ok,
        "yellow": theme.warn,
        "red": theme.error,
        "dim": theme.dim,
    })


def to_prompt_toolkit_style(theme: CliTheme) -> Any:
    """把色板转换为 prompt_toolkit 补全菜单样式；无依赖时返回 None。"""
    try:
        from prompt_toolkit.styles import Style
    except ImportError:  # pragma: no cover - 无 prompt_toolkit 的运行形态
        return None
    return Style.from_dict({
        "completion-menu": f"bg:{theme.bg_deep} border:{theme.structure}",
        "completion-menu.completion": "",
        "completion-menu.completion.current": f"bg:{theme.bg_center} {theme.text}",
        "completion-menu.meta.completion": theme.primary,
        "completion-menu.meta.completion.current": theme.primary_bright,
        "scrollbar.background": theme.bg_mid,
        "scrollbar.button": theme.structure,
    })


__all__ = [
    "DEFAULT_THEME",
    "THEMES",
    "THEME_JARVIS",
    "THEME_NEON",
    "CliTheme",
    "get_theme",
    "theme_choices",
    "to_prompt_toolkit_style",
    "to_rich_theme",
]
