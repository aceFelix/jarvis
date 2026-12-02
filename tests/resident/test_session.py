"""会话装配的 registry_hook 单测：钩子必须在提示词生成前生效。

背景（2026-12-02）：托盘语音最初没挂提醒工具，用户说「提醒我喝水」时
模型绕道 Bash 建 VBS（Windows SAPI 机械女音）。本用例钉住钩子调用点，
防止再退化。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from agent.config.settings import Settings
from agent.resident.session import build_session
from agent.resident.ui import ResidentUI


class _Log:
    """最小 Logger 桩。"""

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def _patch_agent_stack(monkeypatch) -> None:
    """把 provider/context/提示词换掉（不连真实模型，也不读用户默认配置）。"""
    import agent.bootstrap as bs
    import agent.prompts.system as ps

    class _FakeProvider:
        default_model = "fake-model"

    monkeypatch.setattr(bs, "_build_provider", lambda *a, **k: _FakeProvider())
    monkeypatch.setattr(bs, "_build_checker", lambda s: object())
    monkeypatch.setattr(bs, "_build_recovery_executor", lambda s: None)
    monkeypatch.setattr(bs, "_model_type_for", lambda s: "unknown")
    monkeypatch.setattr(bs, "_build_context", lambda s, ui, msgs: object())
    monkeypatch.setattr(ps, "compose_system_prompt", lambda *a, **k: "system")


def test_registry_hook_is_called_during_build(monkeypatch):
    _patch_agent_stack(monkeypatch)
    seen: dict[str, int] = {}

    def hook(registry):
        seen["tools"] = len(registry)

    bundle = build_session(Settings(), ResidentUI(_Log()), _Log(), registry_hook=hook)
    assert "tools" in seen, "registry_hook 必须在装配时被调用"
    assert seen["tools"] > 0
    assert len(bundle.registry) >= seen["tools"]


def test_build_without_hook_still_works(monkeypatch):
    """不传钩子时不得报错（终端/测试等宿主没有提醒工具的正常路径）。"""
    _patch_agent_stack(monkeypatch)
    bundle = build_session(Settings(), ResidentUI(_Log()), _Log())
    assert len(bundle.registry) > 0
