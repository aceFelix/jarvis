"""RichCLI 主题初始化与即时切换测试。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

import pytest

rich = pytest.importorskip("rich")

from agent.ui.cli import RichCLI  # noqa: E402


def test_cli_starts_with_requested_theme():
    ui = RichCLI(boot_animation=False, theme="neon")
    assert ui._theme_name == "neon"
    assert ui._console is not None
    assert ui._console.get_style("cyan").color.name == "#00d4ff"


def test_cli_set_theme_switches_console_theme():
    ui = RichCLI(boot_animation=False, theme="neon")
    ui.set_theme("jarvis")
    assert ui._theme_name == "jarvis"
    assert ui._console.get_style("cyan").color.name == "#5bc8ff"


def test_cli_unknown_theme_falls_back_to_default():
    ui = RichCLI(boot_animation=False, theme="not-a-theme")
    assert ui._theme_name == "jarvis"
