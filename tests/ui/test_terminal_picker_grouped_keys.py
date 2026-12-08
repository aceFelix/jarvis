"""`pick_from_grouped_list` 的 Tab/Shift+Tab 分组跳转与滚动可见性（2026-12-08）。

现象（用户实测）：`/models` 的「选择模型」界面按厂商分组，分组多（17 个）时用 ↑↓
逐项挪到「其他 → + 添加其他模型」要按几十次；且列表超出屏幕时不会自动滚动，
跳到屏幕外的分组看不到高亮。

@author aceFelix
@since 2026-12-08
"""

from __future__ import annotations

import pytest

import agent.ui.terminal_picker as tp


TAB = "\t"
SHIFT_TAB = "\x1b[Z"
ENTER = "\r"
DOWN = "\x1b[B"


def _run(monkeypatch, groups, keys, *, rows=40, current="", space_tags=None):
    """用管道输入驱动一次 `pick_from_grouped_list`，返回 (结果, 最后一次渲染的行)。"""
    import prompt_toolkit.application as pt_app
    import prompt_toolkit.layout.controls as pt_controls
    from prompt_toolkit.application import Application
    from prompt_toolkit.data_structures import Size
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    rendered: list[list[tuple[str, str]]] = []

    class _Out(DummyOutput):
        def get_size(self):  # noqa: D102
            return Size(rows=rows, columns=80)

    class _RecordingControl(pt_controls.FormattedTextControl):
        def __init__(self, text, *a, **k):  # noqa: D107
            def _wrapped():
                lines = text()
                rendered.append(list(lines))
                return lines

            super().__init__(_wrapped, *a, **k)

    with create_pipe_input() as pipe_input:
        pipe_input.send_text(keys)

        class _TestApp(Application):
            def __init__(self, *a, **k):  # noqa: D107
                k["input"] = pipe_input
                k["output"] = _Out()
                super().__init__(*a, **k)

        monkeypatch.setattr(pt_app, "Application", _TestApp)
        monkeypatch.setattr(pt_controls, "FormattedTextControl", _RecordingControl)
        result = tp.pick_from_grouped_list(
            groups, title="t", current=current, space_tags=space_tags,
        )
    return result, (rendered[-1] if rendered else [])


def _groups():
    return [
        ("组A", [("a1", "a1", "A1"), ("a2", "a2", "A2")]),
        ("组B", [("b1", "b1", "B1")]),
        ("组C", [("c1", "c1", "C1")]),
    ]


# ---------------------------------------------------------------------------
# 纯函数：滚动偏移
# ---------------------------------------------------------------------------


class TestScrollOffset:
    def test_short_list_no_scroll(self) -> None:
        assert tp._scroll_offset(0, 2, 4, height=20, total=10) == 0

    def test_selected_above_window_scrolls_up(self) -> None:
        assert tp._scroll_offset(10, 2, 4, height=5, total=30) == 2

    def test_selected_below_window_scrolls_down(self) -> None:
        assert tp._scroll_offset(0, 20, 22, height=5, total=30) == 17

    def test_offset_clamped_to_tail(self) -> None:
        assert tp._scroll_offset(0, 29, 30, height=5, total=30) == 25

    def test_zero_height_is_safe(self) -> None:
        assert tp._scroll_offset(0, 5, 7, height=0, total=30) == 0


# ---------------------------------------------------------------------------
# 真按键驱动
# ---------------------------------------------------------------------------


class TestGroupJump:
    def test_tab_jumps_to_next_group(self, monkeypatch) -> None:
        result, _ = _run(monkeypatch, _groups(), TAB + ENTER)
        assert result == "b1"

    def test_tab_twice_reaches_third_group(self, monkeypatch) -> None:
        result, _ = _run(monkeypatch, _groups(), TAB * 2 + ENTER)
        assert result == "c1"

    def test_tab_wraps_from_last_group(self, monkeypatch) -> None:
        result, _ = _run(monkeypatch, _groups(), TAB + ENTER, current="c1")
        assert result == "a1"

    def test_shift_tab_goes_to_previous_group(self, monkeypatch) -> None:
        result, _ = _run(monkeypatch, _groups(), SHIFT_TAB + ENTER, current="b1")
        assert result == "a1"

    def test_shift_tab_wraps_from_first_group(self, monkeypatch) -> None:
        result, _ = _run(monkeypatch, _groups(), SHIFT_TAB + ENTER)
        assert result == "c1"

    def test_arrows_still_move_within_and_across_groups(self, monkeypatch) -> None:
        """↑↓ 行为不变：逐项移动，可越过分组边界。"""
        result, _ = _run(monkeypatch, _groups(), DOWN * 2 + ENTER)
        assert result == "b1"


class TestScrollVisibility:
    def test_selected_item_rendered_when_list_longer_than_screen(self, monkeypatch) -> None:
        """列表比屏幕高时，选中项必须出现在渲染结果里（否则跳到屏幕外看不到高亮）。"""
        items = [(f"m{i}", f"m{i}", f"desc{i}") for i in range(40)]
        groups = [("长组", items)]
        result, lines = _run(monkeypatch, groups, "\x1b[F" + ENTER, rows=12)  # End → 末项
        assert result == "m39"
        text = "".join(t for _style, t in lines)
        assert "m39" in text
        assert "›" in text  # 选中标记跟着滚进可视区

    def test_tab_target_visible_after_jump(self, monkeypatch) -> None:
        """Tab 跳到屏幕外的分组后，该分组首项要滚进可视区。"""
        groups = [
            ("组A", [(f"a{i}", f"a{i}", "") for i in range(20)]),
            ("组B", [("b1", "b1", "")]),
        ]
        result, lines = _run(monkeypatch, groups, TAB + ENTER, rows=12)
        assert result == "b1"
        text = "".join(t for _style, t in lines)
        assert "b1" in text


if __name__ == "__main__":  # pragma: no cover
    pytest.main([__file__, "-q"])
