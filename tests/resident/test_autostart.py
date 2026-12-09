"""开机自启（HKCU Run）的纯逻辑单测。

@author aceFelix
@since 2026-12-09
"""

from __future__ import annotations

import pytest

from agent.resident import autostart


class _FakeWinreg:
    HKEY_CURRENT_USER = object()
    KEY_SET_VALUE = 1
    KEY_READ = 2
    REG_SZ = 1

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def CreateKeyEx(self, *_args):
        return self

    def OpenKey(self, *_args):
        return self

    def SetValueEx(self, _key, name, _reserved, _kind, value):
        self.values[name] = value

    def QueryValueEx(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def DeleteValue(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]

    def CloseKey(self, _key):
        return None


@pytest.fixture
def fake_registry(monkeypatch):
    fake = _FakeWinreg()
    monkeypatch.setattr(autostart.sys, "platform", "win32")
    monkeypatch.setattr(autostart, "_winreg", lambda: fake)
    return fake


def test_build_command_targets_resident_module() -> None:
    command = autostart.build_command()
    assert "-m agent.resident" in command
    assert "agent.resident.launcher" not in command


def test_install_status_uninstall_roundtrip(fake_registry) -> None:
    ok, _ = autostart.install()
    assert ok is True
    enabled, command = autostart.status()
    assert enabled is True
    assert "-m agent.resident" in command

    ok, _ = autostart.uninstall()
    assert ok is True
    enabled, _ = autostart.status()
    assert enabled is False


def test_non_windows_degrades_cleanly(monkeypatch) -> None:
    monkeypatch.setattr(autostart.sys, "platform", "linux")
    ok, message = autostart.install()
    assert ok is False
    assert "仅 Windows" in message
