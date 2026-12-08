"""`form_input` 的方向键越界行为（2026-12-08 修复）。

现象（用户实测）：`/models` 添加自定义模型时，焦点在「模型名」（catalog 字段、
列表已展开）按 ↑ 想回到上一个字段（API Key / 模型厂商），结果焦点跳到列表最下面
（`手动输入模型名…`），永远出不去。

根因：`up` 对 select/catalog 无条件取模循环（`(index - 1) % len(options)`），
第一项按 ↑ 落到末项。修复后第一项按 ↑ 改为回到上一个字段；`down` 保持循环。

@author aceFelix
@since 2026-12-08
"""

from __future__ import annotations

import pytest

import agent.ui.terminal_picker as tp


# ---------------------------------------------------------------------------
# 纯函数：选项下标移动
# ---------------------------------------------------------------------------


class TestStepOptionIndex:
    def test_move_inside_range(self) -> None:
        assert tp._step_option_index(1, 3, -1, wrap=False) == 0
        assert tp._step_option_index(1, 3, 1, wrap=False) == 2

    def test_out_of_range_without_wrap_returns_none(self) -> None:
        """越界且不循环时返回 None，调用方据此改为切换字段。"""
        assert tp._step_option_index(0, 3, -1, wrap=False) is None
        assert tp._step_option_index(2, 3, 1, wrap=False) is None

    def test_wrap_keeps_legacy_behavior(self) -> None:
        assert tp._step_option_index(0, 3, -1, wrap=True) == 2
        assert tp._step_option_index(2, 3, 1, wrap=True) == 0

    def test_empty_options(self) -> None:
        assert tp._step_option_index(0, 0, -1, wrap=True) is None


# ---------------------------------------------------------------------------
# 真按键驱动：验证焦点确实回到上一个字段
# ---------------------------------------------------------------------------


def _run_form(monkeypatch, fields: list[dict], keys: str):
    """用管道输入驱动一次 `form_input`，返回结果字典。"""
    import prompt_toolkit.application as pt_app
    from prompt_toolkit.application import Application
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    with create_pipe_input() as pipe_input:
        pipe_input.send_text(keys)

        class _TestApp(Application):
            def __init__(self, *a, **k):
                k["input"] = pipe_input
                k["output"] = DummyOutput()
                super().__init__(*a, **k)

        monkeypatch.setattr(pt_app, "Application", _TestApp)
        return tp.form_input(title="t", fields=fields)


def _fields() -> list[dict]:
    return [
        {"name": "A", "type": "text"},
        {"name": "B", "type": "catalog",
         "loader": lambda _values: [("m1", "m1"), ("m2", "m2")]},
        {"name": "C", "type": "text"},
    ]


UP = "\x1b[A"
DOWN = "\x1b[B"
TAB = "\t"
ENTER = "\r"


class TestArrowKeys:
    def test_up_at_first_option_goes_to_previous_field(self, monkeypatch) -> None:
        """第一项按 ↑ → 回到上一个字段（随后输入落在 A 上）。"""
        result = _run_form(monkeypatch, _fields(), TAB + UP + "x" + ENTER * 3)
        assert result is not None
        assert result["A"] == "x"
        assert result["B"] == "m1"

    def test_up_inside_list_still_moves_up(self, monkeypatch) -> None:
        """列表中间按 ↑ 仍在列表内移动，不越界。"""
        result = _run_form(monkeypatch, _fields(),
                           TAB + DOWN + UP + ENTER * 2)
        assert result is not None
        assert result["B"] == "m1"

    def test_down_still_wraps(self, monkeypatch) -> None:
        """↓ 保持循环：末项按 ↓ 回到第一项（本次只改 ↑）。"""
        result = _run_form(monkeypatch, _fields(),
                           TAB + DOWN * 3 + ENTER * 2)
        assert result is not None
        assert result["B"] == "m1"


if __name__ == "__main__":  # pragma: no cover
    pytest.main([__file__, "-q"])
