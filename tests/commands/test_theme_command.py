"""``/theme`` 命令、路由与一次性 apply hook 测试。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

from types import SimpleNamespace

from agent.commands.handlers import theme_commands
from agent.config.config_specs import run_apply_hooks
from agent.config.config_specs_ui import UI_THEME_APPLY


class _UI:
    def __init__(self) -> None:
        self.infos: list[str] = []
        self.warns: list[str] = []
        self.themes: list[str] = []
        self._console = None

    def info(self, text: str) -> None:
        self.infos.append(text)

    def warn(self, text: str) -> None:
        self.warns.append(text)

    def set_theme(self, name: str) -> None:
        self.themes.append(name)


def _ctx() -> SimpleNamespace:
    return SimpleNamespace(
        ui=_UI(),
        settings=SimpleNamespace(ui_theme="jarvis", workdir="", permission_mode="default"),
    )


def _install_apply(monkeypatch, ctx, calls):
    """模拟 apply_config_patch：更新 settings、执行 hook、返回成功。"""
    def _apply(settings, patch, **kwargs):
        calls.append({"patch": patch, **kwargs})
        for key, value in patch.items():
            if key == "ui_theme":
                settings.ui_theme = value
                run_apply_hooks(UI_THEME_APPLY)
        return SimpleNamespace(ok=True, text="已保存")

    monkeypatch.setattr(theme_commands, "apply_config_patch", _apply)


def test_bare_theme_lists_current_and_choices():
    ctx = _ctx()
    theme_commands.handle_theme(ctx, "/theme")
    text = "\n".join(ctx.ui.infos)
    assert "当前终端主题：jarvis" in text
    assert "neon" in text
    assert "preview" in text


def test_theme_neon_persists_and_applies_hook(monkeypatch):
    ctx = _ctx()
    calls: list[dict] = []
    _install_apply(monkeypatch, ctx, calls)

    theme_commands.handle_theme(ctx, "/theme neon")

    assert calls[-1]["patch"] == {"ui_theme": "neon"}
    assert calls[-1]["entry"] == "terminal"
    assert ctx.settings.ui_theme == "neon"
    assert ctx.ui.themes[-1] == "neon"
    assert any("下次启动" in item for item in ctx.ui.infos)


def test_theme_reset_uses_default(monkeypatch):
    ctx = _ctx()
    calls: list[dict] = []
    _install_apply(monkeypatch, ctx, calls)

    theme_commands.handle_theme(ctx, "/theme reset")

    assert calls[-1]["patch"] == {"ui_theme": "jarvis"}


def test_unknown_theme_does_not_write(monkeypatch):
    ctx = _ctx()
    calls: list[dict] = []
    _install_apply(monkeypatch, ctx, calls)

    theme_commands.handle_theme(ctx, "/theme nope")

    assert calls == []
    assert any("没有主题" in item for item in ctx.ui.warns)


def test_preview_does_not_write(monkeypatch):
    ctx = _ctx()
    calls: list[dict] = []
    _install_apply(monkeypatch, ctx, calls)

    theme_commands.handle_theme(ctx, "/theme preview neon")

    assert calls == []
    assert ctx.ui.themes == []


def test_router_registers_theme_exact_and_prefix():
    from agent.commands.router import COMMAND_HANDLERS, PREFIX_HANDLERS

    assert COMMAND_HANDLERS.get("/theme") is theme_commands.handle_theme
    assert ("/theme ", theme_commands.handle_theme) in PREFIX_HANDLERS
