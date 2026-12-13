"""终端主题配置测试：默认值、TOML 映射、ConfigSpec 与实际落盘。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

import sys

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

from agent.config.config_specs import SPEC_BY_KEY, save_value
from agent.config.settings import Settings
from agent.config.settings_domains import FLAT_DOMAINS


def test_settings_defaults_to_jarvis():
    assert Settings().ui_theme == "jarvis"


def test_ui_theme_is_mapped_from_ui_table():
    by_section = dict(FLAT_DOMAINS)
    assert ("theme", "ui_theme") in by_section["ui"]


def test_ui_theme_spec_is_enum_with_two_choices():
    spec = SPEC_BY_KEY["ui_theme"]
    assert spec.kind == "enum"
    assert spec.choices == ("jarvis", "neon")
    assert spec.default == "jarvis"
    assert spec.apply_mode == "ui_theme"


def test_ui_theme_saves_only_to_ui_table(tmp_path):
    target = tmp_path / "settings.toml"
    assert save_value(SPEC_BY_KEY["ui_theme"], "neon", path=target) is True
    data = tomllib.loads(target.read_text(encoding="utf-8"))
    assert data["ui"]["theme"] == "neon"
