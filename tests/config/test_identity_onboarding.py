"""用户身份首启引导的判定与降级单测。

@author aceFelix
@since 2026-12-10
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from agent.config import user_identity as ui


class _UI:
    def __init__(self, answers=None, error: BaseException | None = None) -> None:
        self.answers = list(answers or [])
        self.error = error
        self.infos: list[str] = []
        self.warns: list[str] = []
        self.printed: list[str] = []
        self.prompts: list[str] = []
        self._console = SimpleNamespace(print=self._print)

    def _print(self, *args, **_kwargs) -> None:
        self.printed.append(" ".join(str(item) for item in args))

    def info(self, text: str) -> None:
        self.infos.append(text)

    def warn(self, text: str) -> None:
        self.warns.append(text)

    def ask_user(self, prompt: str = "") -> str:
        if self.error is not None:
            raise self.error
        self.prompts.append(prompt)
        return self.answers.pop(0) if self.answers else ""


@pytest.fixture
def target(tmp_path):
    return tmp_path / "user.json"


def test_should_ask_is_independent_from_model_configuration(target, monkeypatch):
    monkeypatch.delenv("JARVIS_SKIP_IDENTITY_PROMPT", raising=False)
    assert ui.should_ask_identity(target, can_prompt=True) is True


@pytest.mark.parametrize(
    "status", [ui.STATUS_COMPLETED, ui.STATUS_SKIPPED, ui.STATUS_DECLINED]
)
def test_finished_or_declined_never_asks_again(target, status):
    ui.save_identity(ui.UserIdentity(onboarding_status=status), target)
    assert ui.should_ask_identity(target, can_prompt=True) is False


def test_non_interactive_and_env_skip_do_not_ask(target, monkeypatch):
    assert ui.should_ask_identity(target, can_prompt=False) is False
    monkeypatch.setenv("JARVIS_SKIP_IDENTITY_PROMPT", "1")
    assert ui.should_ask_identity(target, can_prompt=True) is False


def test_onboarding_saves_entered_address(target, monkeypatch):
    monkeypatch.setattr(ui, "_can_prompt_impl", lambda: True)
    fake = _UI(["Felix", "男", "先生"])

    assert ui.run_identity_onboarding(fake, target) is True
    identity = ui.load_identity(target)
    assert identity.name == "Felix"
    assert identity.gender == ui.GENDER_MALE
    assert identity.address == "先生"
    assert identity.onboarding_status == ui.STATUS_COMPLETED


def test_onboarding_blank_address_is_not_auto_filled(target, monkeypatch):
    """第三问只展示“如 先生”，不替用户生成称呼。"""
    monkeypatch.setattr(ui, "_can_prompt_impl", lambda: True)
    fake = _UI(["Felix", "男", ""])

    assert ui.run_identity_onboarding(fake, target) is True
    identity = ui.load_identity(target)
    assert identity.address == ""
    address_prompt = next(p for p in fake.prompts if "称呼" in p)
    assert "如 先生" in address_prompt
    assert "Felix" not in address_prompt
    assert "建议" not in address_prompt


def test_onboarding_gender_prompt_is_chinese_only(target, monkeypatch):
    """英文别名只兼容输入，不在中文界面展示。"""
    monkeypatch.setattr(ui, "_can_prompt_impl", lambda: True)
    fake = _UI(["Felix", "man", ""])

    assert ui.run_identity_onboarding(fake, target) is True
    gender_prompt = next(p for p in fake.prompts if "性别" in p)
    assert "男 / 女 / 其他 / 不想说" in gender_prompt
    assert "man" not in gender_prompt
    assert "woman" not in gender_prompt
    assert ui.load_identity(target).gender == ui.GENDER_MALE


def test_onboarding_all_blank_is_skipped(target, monkeypatch):
    monkeypatch.setattr(ui, "_can_prompt_impl", lambda: True)
    fake = _UI(["", "", ""])

    assert ui.run_identity_onboarding(fake, target) is True
    identity = ui.load_identity(target)
    assert identity.name == ""
    assert identity.address == ""
    assert identity.onboarding_status == ui.STATUS_SKIPPED


def test_onboarding_other_gender_does_not_add_honorific(target, monkeypatch):
    monkeypatch.setattr(ui, "_can_prompt_impl", lambda: True)
    fake = _UI(["Felix", "其他", ""])

    assert ui.run_identity_onboarding(fake, target) is True
    identity = ui.load_identity(target)
    assert identity.gender == ui.GENDER_OTHER
    assert identity.address == ""


def test_onboarding_rejects_nonbinary_and_keeps_asking(target, monkeypatch):
    monkeypatch.setattr(ui, "_can_prompt_impl", lambda: True)
    fake = _UI(["Felix", "非二元", "老板"])

    assert ui.run_identity_onboarding(fake, target) is True
    identity = ui.load_identity(target)
    assert identity.gender == ""
    assert identity.address == "老板"
    assert fake.warns


def test_onboarding_cancel_marks_declined(target, monkeypatch):
    monkeypatch.setattr(ui, "_can_prompt_impl", lambda: True)
    fake = _UI(error=KeyboardInterrupt())

    assert ui.run_identity_onboarding(fake, target) is True
    assert ui.load_identity(target).onboarding_status == ui.STATUS_DECLINED


def test_non_interactive_onboarding_writes_nothing(target, monkeypatch):
    monkeypatch.setattr(ui, "_can_prompt_impl", lambda: False)
    assert ui.run_identity_onboarding(_UI(["Felix"]), target) is False
    assert not target.exists()


def test_write_failure_does_not_block_and_returns_false(target, monkeypatch):
    monkeypatch.setattr(ui, "_can_prompt_impl", lambda: True)
    monkeypatch.setattr(ui, "save_identity", lambda *_a, **_k: (False, "磁盘只读"))
    fake = _UI(["Felix", "男", "Felix先生"])

    assert ui.run_identity_onboarding(fake, target) is False
    assert fake.warns == ["磁盘只读"]


def test_cli_dispatch_runs_identity_onboarding_independently(monkeypatch):
    from agent import cli_dispatch

    calls: list[str] = []
    monkeypatch.setattr(ui, "should_ask_identity", lambda: True)
    monkeypatch.setattr(ui, "run_identity_onboarding", lambda _ui: calls.append("run"))
    monkeypatch.setattr("agent.ui.cli.RichCLI", lambda **_kwargs: object())

    args = SimpleNamespace(serve=False, config_show=False, no_identity=False)
    cli_dispatch._maybe_run_identity_onboarding(args)
    assert calls == ["run"]


def test_cli_dispatch_skips_diagnostic_serve_and_explicit_flag(monkeypatch):
    from agent import cli_dispatch

    calls: list[str] = []
    monkeypatch.setattr(ui, "should_ask_identity", lambda: True)
    monkeypatch.setattr(ui, "run_identity_onboarding", lambda _ui: calls.append("run"))

    for args in (
        SimpleNamespace(serve=True, config_show=False, no_identity=False),
        SimpleNamespace(serve=False, config_show=True, no_identity=False),
        SimpleNamespace(serve=False, config_show=False, no_identity=True),
    ):
        cli_dispatch._maybe_run_identity_onboarding(args)
    assert calls == []


def test_cli_flag_parses():
    from agent.cli_args import parse_args

    assert parse_args(["--no-identity"]).no_identity is True
