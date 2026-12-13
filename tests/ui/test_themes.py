"""终端主题注册表测试：默认值、色板约束与适配器。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

import pytest

from agent.ui.themes import (
    DEFAULT_THEME,
    THEMES,
    get_theme,
    theme_choices,
    to_prompt_toolkit_style,
    to_rich_theme,
)


def test_default_and_choices_keep_jarvis_first():
    assert DEFAULT_THEME == "jarvis"
    assert theme_choices()[0] == "jarvis"
    assert set(theme_choices()) == {"jarvis", "neon"}


def test_unknown_theme_falls_back_to_default_for_reading_old_config():
    assert get_theme("does-not-exist").name == "jarvis"


def test_neon_has_cyan_primary_and_rare_magenta_accent():
    neon = THEMES["neon"]
    assert neon.primary == "#00d4ff"
    assert neon.primary_bright == "#8deeff"
    assert neon.accent == "#ff2d78"
    assert neon.accent != neon.primary
    assert neon.ok != neon.accent


def test_both_themes_define_all_semantic_tokens():
    tokens = (
        "bg_deep", "bg_mid", "bg_center", "primary", "primary_soft",
        "primary_bright", "primary_dim", "structure", "structure_dark",
        "tick", "accent", "accent_soft", "text", "text_soft", "dim",
        "core_top", "core_bottom", "ok", "warn", "error",
    )
    for theme in THEMES.values():
        assert all(getattr(theme, token) for token in tokens)


def test_rich_theme_overrides_existing_style_aliases():
    rich_theme = to_rich_theme(THEMES["neon"])
    assert rich_theme.styles["cyan"].color.name == "#00d4ff"
    assert rich_theme.styles["magenta"].color.name == "#ff2d78"
    assert rich_theme.styles["jarvis.thinking.text"].color.name == THEMES["neon"].dim


def test_prompt_style_is_optional():
    style = to_prompt_toolkit_style(THEMES["neon"])
    if style is None:
        pytest.skip("prompt_toolkit 未安装")
    assert style is not None
