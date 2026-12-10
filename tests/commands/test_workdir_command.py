"""``/workdir`` 默认工作区命令与路由单测。

@author aceFelix
@since 2026-12-10
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from agent.commands.handlers import workdir_commands as commands


class _UI:
    def __init__(self) -> None:
        self.infos: list[str] = []
        self.warns: list[str] = []

    def info(self, text: str) -> None:
        self.infos.append(text)

    def warn(self, text: str) -> None:
        self.warns.append(text)


def _ctx(tmp_path, calls: list[dict], monkeypatch) -> SimpleNamespace:
    settings = SimpleNamespace(
        workdir=str(tmp_path / "current"),
        launch_workdir=str(tmp_path / "launch"),
        resident_default_workdir="",
        permission_mode="default",
    )

    def _apply(settings, patch, **kwargs):
        calls.append({"settings": settings, "patch": patch, **kwargs})
        return SimpleNamespace(ok=True, text="已保存")

    monkeypatch.setattr(commands, "apply_config_patch", _apply)
    return SimpleNamespace(ui=_UI(), settings=settings, calls=calls)


def _run(ctx, command: str) -> None:
    assert asyncio.run(commands.handle_workdir(ctx, command)) is True


def test_show_reports_current_launch_and_default(tmp_path, monkeypatch):
    calls: list[dict] = []
    ctx = _ctx(tmp_path, calls, monkeypatch)
    ctx.settings.resident_default_workdir = str(tmp_path / "desktop")

    _run(ctx, "/workdir")

    text = "\n".join(ctx.ui.infos)
    assert "当前会话" in text
    assert "本次启动目录" in text
    assert str(tmp_path / "desktop") in text
    assert "jarvis --workdir" in text


def test_set_creates_directory_and_persists_default(tmp_path, monkeypatch):
    calls: list[dict] = []
    ctx = _ctx(tmp_path, calls, monkeypatch)
    target = tmp_path / "new-project"

    _run(ctx, f'/workdir "{target}"')

    assert target.is_dir()
    assert calls[-1]["patch"] == {"default_workdir": str(target.resolve())}
    assert calls[-1]["entry"] == "terminal"


def test_default_uses_recommended_workspace(tmp_path, monkeypatch):
    calls: list[dict] = []
    ctx = _ctx(tmp_path, calls, monkeypatch)
    recommended = tmp_path / "recommended"
    monkeypatch.setattr(commands, "default_workspace", lambda: recommended)

    _run(ctx, "/workdir default")

    assert recommended.is_dir()
    assert calls[-1]["patch"]["default_workdir"] == str(recommended.resolve())


def test_reset_persists_empty_value(tmp_path, monkeypatch):
    calls: list[dict] = []
    ctx = _ctx(tmp_path, calls, monkeypatch)

    _run(ctx, "/workdir reset")

    assert calls[-1]["patch"] == {"default_workdir": ""}
    assert any("已清除" in item for item in ctx.ui.infos)


def test_unsafe_directory_is_rejected(tmp_path, monkeypatch):
    calls: list[dict] = []
    ctx = _ctx(tmp_path, calls, monkeypatch)
    monkeypatch.setattr(commands, "unsafe_reason", lambda _p: "系统目录")

    _run(ctx, f"/workdir {tmp_path}")

    assert calls == []
    assert any("不适合" in item for item in ctx.ui.warns)


def test_failed_persist_is_reported(tmp_path, monkeypatch):
    calls: list[dict] = []
    ctx = _ctx(tmp_path, calls, monkeypatch)

    def _fail(*_args, **_kwargs):
        return SimpleNamespace(ok=False, text="写入失败")

    monkeypatch.setattr(commands, "apply_config_patch", _fail)
    _run(ctx, f"/workdir {tmp_path / 'x'}")

    assert any("写入失败" in item for item in ctx.ui.warns)


def test_router_and_desktop_bridge_register_workdir():
    from agent.commands.router import COMMAND_HANDLERS, PREFIX_HANDLERS
    from agent.serve.engine.slash_bridge import ALLOWED_COMMANDS

    assert COMMAND_HANDLERS["/workdir"] is commands.handle_workdir
    assert any(prefix == "/workdir " and handler is commands.handle_workdir
               for prefix, handler in PREFIX_HANDLERS)
    assert "/workdir" in ALLOWED_COMMANDS
