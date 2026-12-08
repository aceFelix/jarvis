"""/think 的能力判定必须看「当前运行模型」而不是配置默认模型。

回归背景（2026-12-08 真机）：
`/model kimi-k3.1-pro` 切换后执行 `/think off`，提示却是「深度思考: ❌ 关」，
实际请求仍在思考。根因是命令层把 `settings.model`（配置文件里的默认模型）
当成运行模型传给 `can_disable_thinking`——切换模型只更新了 `ctx.model` / QueryLoop，
配置默认值不会跟着变。

@author aceFelix
@since 2026-12-08
"""

from __future__ import annotations

from types import SimpleNamespace

from agent.commands.handlers import core_commands


class _UI:
    """记录 info / warn 的最小 UI 替身。"""

    def __init__(self) -> None:
        self.infos: list[str] = []
        self.warns: list[str] = []

    def info(self, text: str) -> None:
        self.infos.append(str(text))

    def warn(self, text: str) -> None:
        self.warns.append(str(text))


class _Loop:
    """记录档位的最小 QueryLoop 替身。"""

    def __init__(self) -> None:
        self._system = ""
        self.effort: str | None = None

    def set_thinking_effort(self, level: str | None) -> None:
        self.effort = level


def _provider() -> SimpleNamespace:
    """K3 系列关不掉、K2 及更早可关的 Provider 替身。"""

    def can_disable(model: str) -> bool:
        return not (model or "").lower().startswith("kimi-k3")

    return SimpleNamespace(_enable_thinking=True, can_disable_thinking=can_disable)


def _run(monkeypatch, runtime_model: str, settings_model: str) -> _UI:
    ui = _UI()
    settings = SimpleNamespace(
        model=settings_model, enable_thinking=True, thinking_effort="high"
    )
    # 命令层会重算 system prompt；本用例只关心能力判定，屏蔽拼接过程。
    monkeypatch.setattr(core_commands, "compose_system_prompt", lambda *_a: "")
    core_commands._toggle_thinking(
        ui, settings, _provider(), _Loop(), object(), "/think off",
        model=runtime_model,
    )
    return ui


def test_think_off_uses_runtime_model_not_settings_model(monkeypatch) -> None:
    """运行模型是 K3（关不掉）时，即使 settings.model 是别的模型也必须提示降档。"""
    ui = _run(monkeypatch, runtime_model="kimi-k3.1-pro", settings_model="deepseek-flash")
    assert any("最低档 low" in w for w in ui.warns), ui.infos
    assert not any("❌ 关" in i for i in ui.infos)


def test_think_off_closes_when_runtime_model_can_disable(monkeypatch) -> None:
    """运行模型可关闭（K2.6）时，即使 settings.model 停在 MiniMax 也应回执已关。"""
    ui = _run(monkeypatch, runtime_model="kimi-k2.6", settings_model="MiniMax-M4")
    assert any("❌ 关" in i for i in ui.infos), ui.warns
    assert not ui.warns
