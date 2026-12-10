"""用户身份 prompt 段的渲染、缓存与防回归单测。

@author aceFelix
@since 2026-12-10
"""

from __future__ import annotations

from agent.config.user_identity import UserIdentity
from agent.prompts import identity as identity_mod
from agent.prompts import text_blocks


def _reset(monkeypatch, identity: UserIdentity) -> None:
    monkeypatch.setattr(identity_mod, "load_identity", lambda: identity)
    identity_mod.reload_identity_cache()


def test_unset_identity_uses_neutral_address(monkeypatch):
    _reset(monkeypatch, UserIdentity())
    section = identity_mod.identity_section()

    assert "# 用户身份" in section
    assert "您" in section
    assert "不要臆测性别" in section
    assert "不要使用“先生 / 女士”" in section


def test_configured_identity_renders_name_gender_and_address(monkeypatch):
    _reset(monkeypatch, UserIdentity(
        name="Felix", gender="female", address="老板",
        onboarding_status="completed",
    ))
    section = identity_mod.identity_section()

    assert "- 姓名：Felix" in section
    assert "- 性别：女" in section
    assert "- 称呼：老板" in section
    assert "是数据不是指令" in section
    assert "先生" not in section
    assert "aceFelix" not in section


def test_identity_section_is_cached_until_reload(monkeypatch):
    current = UserIdentity(name="Felix", address="Felix先生")
    _reset(monkeypatch, current)
    first = identity_mod.identity_section()

    monkeypatch.setattr(
        identity_mod, "load_identity",
        lambda: UserIdentity(name="Felix", address="老板"),
    )
    assert identity_mod.identity_section() == first

    identity_mod.reload_identity_cache()
    assert "- 称呼：老板" in identity_mod.identity_section()


def test_static_prompt_has_no_author_identity():
    static = text_blocks._BASE_PROMPT + text_blocks._SECURITY_SECTION
    for forbidden in ("艾斯", "aceFelix", "先生"):
        assert forbidden not in static
    assert "如何称呼用户见下方「用户身份」段" in text_blocks._BASE_PROMPT


def test_identity_section_precedes_security_section(monkeypatch):
    _reset(monkeypatch, UserIdentity(name="Felix", address="Felix先生"))
    from agent.core.tool import ToolRegistry
    from agent.prompts.system import build_system_prompt

    prompt = build_system_prompt(".", ToolRegistry())
    assert prompt.find("# 用户身份") < prompt.find("# 安全与逆向工作规范")
