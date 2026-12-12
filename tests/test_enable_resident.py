"""安装器辅助脚本 enable_resident.py 的单元测试。

@author aceFelix
@since 2026-12-05
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "packaging" / "installer" / "enable_resident.py"


def _load():
    spec = importlib.util.spec_from_file_location("enable_resident", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_creates_section_when_missing(tmp_path):
    mod = _load()
    path = tmp_path / "settings.toml"
    path.write_text("[voice]\nenabled = false\n", encoding="utf-8")
    assert mod.enable_resident(path) is True
    text = path.read_text(encoding="utf-8")
    assert "[resident]" in text and "enabled = true" in text
    assert "[voice]" in text


def test_flips_existing_false(tmp_path):
    mod = _load()
    path = tmp_path / "settings.toml"
    path.write_text("[resident]\nenabled = false\nmax_kb = 512\n", encoding="utf-8")
    assert mod.enable_resident(path) is True
    text = path.read_text(encoding="utf-8")
    assert "enabled = true" in text and "max_kb = 512" in text
    # 幂等
    assert mod.enable_resident(path) is False


def test_inserts_key_into_section(tmp_path):
    mod = _load()
    path = tmp_path / "settings.toml"
    path.write_text("[resident]\nmax_kb = 512\n\n[voice]\nenabled = true\n", encoding="utf-8")
    assert mod.enable_resident(path) is True
    lines = path.read_text(encoding="utf-8").splitlines()
    idx = lines.index("[resident]")
    assert lines[idx + 1].strip() == "enabled = true"


def test_honors_jarvis_home(tmp_path, monkeypatch, capsys):
    mod = _load()
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "home"))
    assert mod.main(["enable_resident.py", "--no-shortcut"]) == 0
    assert (tmp_path / "home" / "settings.toml").is_file()
    assert "enabled" in capsys.readouterr().out


def test_tray_shortcut_script_has_resident_and_hotkey():
    mod = _load()
    script = mod.tray_shortcut_script()
    assert "JARVIS Tray.lnk" in script
    assert "-m agent.resident" in script
    assert "CTRL+SHIFT+J" in script


def test_create_tray_shortcut_skips_non_windows(monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod.sys, "platform", "linux")
    ok, message = mod.create_tray_shortcut()
    assert ok is False
    assert "非 Windows" in message


def test_main_creates_shortcut_unless_disabled(tmp_path, monkeypatch):
    mod = _load()
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "home"))
    calls: list[str] = []
    monkeypatch.setattr(
        mod, "create_tray_shortcut", lambda: (calls.append("called") or (True, "ok"))
    )
    assert mod.main(["enable_resident.py"]) == 0
    assert calls == ["called"]
