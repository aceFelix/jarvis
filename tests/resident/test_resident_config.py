"""[resident] 配置域的单元测试：默认值 / 真源表一致性 / TOML 映射。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from agent.config.config_specs import SPEC_BY_KEY
from agent.config.config_specs_resident import RESIDENT_SPECS, TERMINAL_CHOICES
from agent.config.settings import Settings
from agent.config.settings_domains import apply_domain_tables
from agent.config.settings_resident import ResidentFields


def test_settings_inherits_resident_fields():
    assert isinstance(Settings(), ResidentFields)


def test_defaults():
    s = Settings()
    assert s.resident_enabled is False
    assert s.resident_wake_on_start is False
    assert s.resident_particle_theme == "jarvis"
    assert s.resident_particle_style == "reactor"
    assert s.resident_particle_size == 360
    assert s.resident_particle_fps == 30
    assert s.resident_idle_hide_seconds == 3.0
    assert s.resident_default_terminal == "auto"
    assert s.resident_default_workdir == ""
    assert s.resident_log_max_kb == 512


def test_specs_registered_in_base_table():
    """10 项全部进入 CONFIG_SPECS，且协议键唯一。"""
    assert len(RESIDENT_SPECS) == 10
    for spec in RESIDENT_SPECS:
        assert SPEC_BY_KEY[spec.key] is spec


def test_spec_attr_exists_and_default_matches():
    """真源表的 default 必须与 dataclass 字段默认值一致（防两处漂移）。"""
    s = Settings()
    for spec in RESIDENT_SPECS:
        assert hasattr(s, spec.attr), spec.key
        assert getattr(s, spec.attr) == spec.default, spec.key


def test_enum_choices_declared():
    theme = SPEC_BY_KEY["particle_theme"]
    assert theme.choices == ("jarvis", "friday")
    style = SPEC_BY_KEY["particle_style"]
    assert style.choices == ("reactor", "particles")
    assert style.default == "reactor"
    terminal = SPEC_BY_KEY["default_terminal"]
    assert terminal.choices == TERMINAL_CHOICES
    assert "auto" in terminal.choices


def test_toml_table_maps_to_fields():
    """[resident] 表 → Settings 字段（settings_domains 声明式映射）。"""
    updates: dict[str, object] = {}
    apply_domain_tables(
        {
            "resident": {
                "enabled": True,
                "wake_on_start": True,
                "particle_theme": "friday",
                "particle_style": "particles",
                "particle_size": 400,
                "particle_fps": 24,
                "idle_hide_seconds": 5.0,
                "default_terminal": "gitbash",
                "default_workdir": "E:/work",
                "log_max_kb": 1024,
            }
        },
        updates,
    )
    assert updates == {
        "resident_enabled": True,
        "resident_wake_on_start": True,
        "resident_particle_theme": "friday",
        "resident_particle_style": "particles",
        "resident_particle_size": 400,
        "resident_particle_fps": 24,
        "resident_idle_hide_seconds": 5.0,
        "resident_default_terminal": "gitbash",
        "resident_default_workdir": "E:/work",
        "resident_log_max_kb": 1024,
    }


def test_missing_table_keeps_defaults():
    """没有 [resident] 表时不写入 updates（多文件分层合并的核心防线）。"""
    updates: dict[str, object] = {}
    apply_domain_tables({}, updates)
    assert "resident_enabled" not in updates
