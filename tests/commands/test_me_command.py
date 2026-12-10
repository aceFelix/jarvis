"""``/me`` 命令、路由与当前会话热生效单测。

@author aceFelix
@since 2026-12-10
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from agent.commands.handlers import identity_commands as commands
from agent.config import user_identity as identity


class _UI:
    def __init__(self) -> None:
        self.infos: list[str] = []
        self.warns: list[str] = []
        self._console = SimpleNamespace(print=lambda *_a, **_k: None)

    def info(self, text: str) -> None:
        self.infos.append(text)

    def warn(self, text: str) -> None:
        self.warns.append(text)


class _Loop:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def update_system_prompt(self, text: str) -> None:
        self.prompts.append(text)


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    ui = _UI()
    loop = _Loop()
    calls: list[dict] = []

    def _compose(settings, registry, *, model_name=""):
        calls.append({"settings": settings, "registry": registry, "model_name": model_name})
        current = identity.load_identity()
        return f"prompt:{identity.address_text(current)}"

    monkeypatch.setattr("agent.prompts.system.compose_system_prompt", _compose)
    with patch.object(Path, "home", return_value=tmp_path):
        yield SimpleNamespace(
            ui=ui,
            settings=SimpleNamespace(),
            registry=object(),
            model="runtime-model",
            loop=loop,
            calls=calls,
        )


def _run(ctx, command: str) -> None:
    assert asyncio.run(commands.handle_me(ctx, command)) is True


def test_show_reports_current_identity(ctx):
    identity.save_identity(identity.UserIdentity(
        name="Felix", gender=identity.GENDER_MALE, address="Felix先生",
        onboarding_status=identity.STATUS_COMPLETED,
    ))
    _run(ctx, "/me")

    text = "\n".join(ctx.ui.infos)
    assert "姓名：Felix" in text
    assert "性别：男" in text
    assert "称呼：Felix先生" in text


def test_set_updates_file_and_rebuilds_prompt_with_runtime_model(ctx):
    _run(ctx, "/me set name Felix")

    current = identity.load_identity()
    assert current.name == "Felix"
    assert current.onboarding_status == identity.STATUS_COMPLETED
    assert ctx.loop.prompts == ["prompt:Felix"]
    assert ctx.calls[-1]["model_name"] == "runtime-model"


def test_set_address_preserves_spaces(ctx):
    _run(ctx, "/me set address Felix 先生")
    assert identity.load_identity().address == "Felix 先生"


def test_invalid_value_is_rejected_without_write_or_rebuild(ctx):
    _run(ctx, "/me set name Felix#标题")

    assert identity.load_identity().name == ""
    assert ctx.loop.prompts == []
    assert ctx.ui.warns
    assert "未修改" in ctx.ui.warns[-1]


def test_nonbinary_gender_is_rejected(ctx):
    _run(ctx, "/me set gender 非二元")

    assert identity.load_identity().gender == ""
    assert ctx.ui.warns
    assert ctx.loop.prompts == []


def test_clear_and_reset(ctx):
    identity.save_identity(identity.UserIdentity(
        name="Felix", gender=identity.GENDER_MALE, address="Felix先生",
        onboarding_status=identity.STATUS_COMPLETED,
    ))

    _run(ctx, "/me clear name")
    assert identity.load_identity().name == ""

    _run(ctx, "/me reset")
    assert identity.load_identity().address == "Felix先生"

    _run(ctx, "/me reset yes")
    current = identity.load_identity()
    assert current.name == ""
    assert current.gender == ""
    assert current.address == ""
    assert current.onboarding_status == ""
    assert identity.should_ask_identity(can_prompt=True) is True


def test_undo_restores_previous_identity(ctx):
    identity.save_identity(identity.UserIdentity(
        name="Felix", address="Felix先生", onboarding_status=identity.STATUS_COMPLETED,
    ))
    identity.save_identity(identity.UserIdentity(
        name="Felix", address="老板", onboarding_status=identity.STATUS_COMPLETED,
    ))

    _run(ctx, "/me undo")
    assert identity.load_identity().address == "Felix先生"
    assert ctx.loop.prompts[-1] == "prompt:Felix先生"


def test_init_in_non_interactive_host_only_explains_usage(ctx, monkeypatch):
    monkeypatch.setattr(identity, "can_prompt", lambda: False)
    _run(ctx, "/me init")

    assert ctx.ui.warns
    assert "/me set" in ctx.ui.warns[-1]
    assert not identity.user_identity_path().exists()


def test_router_registers_bare_and_prefix_forms():
    from agent.commands.router import COMMAND_HANDLERS, PREFIX_HANDLERS

    assert COMMAND_HANDLERS["/me"] is commands.handle_me
    assert any(prefix == "/me " and handler is commands.handle_me
               for prefix, handler in PREFIX_HANDLERS)


def test_desktop_bridge_allows_me_command():
    from agent.serve.engine.slash_bridge import ALLOWED_COMMANDS

    assert "/me" in ALLOWED_COMMANDS
