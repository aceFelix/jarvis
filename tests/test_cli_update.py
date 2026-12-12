"""``jarvis --update`` 非交互升级入口测试。

@author aceFelix
@since 2026-12-10
"""

from __future__ import annotations

from agent.commands.handlers import update_commands


def test_cli_flag_parses():
    from agent.cli_args import parse_args

    assert parse_args(["--update"]).update is True


def test_up_to_date_returns_zero(monkeypatch, capsys):
    import agent.update as upd

    monkeypatch.setattr(upd, "current_version", lambda: "2.8.2")
    monkeypatch.setattr(upd, "latest_version", lambda: "2.8.2")

    assert update_commands.run_update_cli() == 0
    assert "当前已是最新版本" in capsys.readouterr().out


def test_offline_returns_one(monkeypatch, capsys):
    import agent.update as upd

    monkeypatch.setattr(upd, "current_version", lambda: "2.8.2")
    monkeypatch.setattr(upd, "latest_version", lambda: None)

    assert update_commands.run_update_cli() == 1
    assert "无法连接" in capsys.readouterr().err


def test_installer_upgrade_prints_and_returns_zero(monkeypatch, capsys):
    import agent.update as upd

    calls: list[str] = []
    monkeypatch.setattr(upd, "current_version", lambda: "2.8.2")
    monkeypatch.setattr(upd, "latest_version", lambda: "2.8.3")
    monkeypatch.setattr(upd, "is_newer", lambda latest, cur: True)
    monkeypatch.setattr(upd, "detect_installer", lambda: "installer")

    def _run_upgrade(on_progress=None, latest=None):
        calls.append(latest or "missing")
        return True, "新版 2.8.3 已下载并校验"

    monkeypatch.setattr(upd, "run_upgrade", _run_upgrade)
    monkeypatch.setattr(update_commands.time, "sleep", lambda _s: None)

    assert update_commands.run_update_cli() == 0
    out = capsys.readouterr().out
    assert calls == ["2.8.3"]
    assert "发现新版本 2.8.3" in out
    assert "即将退出" in out


def test_pip_upgrade_reports_restart(monkeypatch, capsys):
    import agent.update as upd

    monkeypatch.setattr(upd, "current_version", lambda: "2.8.2")
    monkeypatch.setattr(upd, "latest_version", lambda: "2.8.3")
    monkeypatch.setattr(upd, "is_newer", lambda latest, cur: True)
    monkeypatch.setattr(upd, "detect_installer", lambda: "pip")
    monkeypatch.setattr(
        upd, "run_upgrade", lambda on_progress=None, latest=None: (True, "ok")
    )

    assert update_commands.run_update_cli() == 0
    assert "重新启动" in capsys.readouterr().out


def test_installer_spawn_is_silent_but_visible(monkeypatch, tmp_path):
    """升级安装器用 /SILENT 去掉勾选/下一步，但不隐藏进度窗口。"""
    import agent.update as upd

    seen: dict = {}

    def _popen(args, **kwargs):
        seen["args"] = args
        seen["kwargs"] = kwargs
        return object()

    monkeypatch.setattr(upd.subprocess, "Popen", _popen)
    upd._spawn_deferred_installer(
        tmp_path / "Jarvis-Setup-2.8.7.exe", tmp_path, tmp_path / "upgrade.log"
    )

    assert "/SILENT" in seen["args"]
    assert "/SUPPRESSMSGBOXES" not in seen["args"]
    assert "creationflags" not in seen["kwargs"]
    assert any(str(arg).startswith("/WAITPID=") for arg in seen["args"])
