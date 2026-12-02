"""快捷方式路径计算单测（不实际创建 .lnk）。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from agent.resident import shortcut


def test_shortcut_path_under_desktop(monkeypatch, tmp_path):
    monkeypatch.setattr(shortcut, "_shell_folder", lambda name: tmp_path)
    assert shortcut.shortcut_path() == tmp_path / "JARVIS.lnk"


def test_icon_path_in_jarvis_home():
    ico = shortcut.icon_path()
    assert ico.name == "jarvis.ico"
    assert ico.parent.name == ".jarvis"


def test_desktop_dir_falls_back_when_registry_missing(monkeypatch):
    monkeypatch.setattr(shortcut, "_shell_folder", lambda name: None)
    assert shortcut.desktop_dir().name == "Desktop"


def test_status_text_contains_launcher_target(monkeypatch, tmp_path):
    monkeypatch.setattr(shortcut, "_shell_folder", lambda name: tmp_path)
    text = shortcut.status_text()
    assert "agent.resident.launcher" in text
    assert "JARVIS.lnk" in text
