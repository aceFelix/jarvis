"""prompt_toolkit 终端内联选择器 + 文本输入。

在同一个终端窗口内显示，不弹独立窗口。

用法:
    # 选择列表
    items = [(value, label, description), ...]
    result = pick_from_list(items, current="qwen3.7-plus")

    # 文本输入
    text = input_text(title="请输入模型名", placeholder="例如 gpt-4o")
"""

from __future__ import annotations

import concurrent.futures
from typing import Any


def pick_from_list(
    items: list[tuple[str, str, str]],
    *,
    title: str = "选择",
    current: str = "",
    space_tags: set[str] | None = None,
) -> str | None:
    """在终端内弹出内联选择列表。

    Args:
        items: [(value, label, description), ...]
        title: 标题文字
        current: 当前值（高亮标注）
        space_tags: 空格键触发特殊操作的值集合（返回 "__SPACE__<value>" 而非 value）

    Returns:
        选中的 value，取消返回 None。
        当 space_tags 非空且空格键命中时返回 "__SPACE__<value>"。
    """
    if not items:
        return None

    try:
        from prompt_toolkit.application import Application
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import Layout, HSplit, Window
        from prompt_toolkit.layout.controls import FormattedTextControl
        from prompt_toolkit.styles import Style
    except ImportError:
        return None

    selected_idx = [0]
    cancelled = [False]

    # 预选当前项
    for i, (val, _, _) in enumerate(items):
        if val == current:
            selected_idx[0] = i
            break

    kb = KeyBindings()

    @kb.add("up")
    def _up(event):
        selected_idx[0] = (selected_idx[0] - 1) % len(items)

    @kb.add("down")
    def _down(event):
        selected_idx[0] = (selected_idx[0] + 1) % len(items)

    @kb.add("enter")
    def _enter(event):
        event.app.exit(result=items[selected_idx[0]][0])

    @kb.add("space")
    def _space(event):
        val = items[selected_idx[0]][0]
        if space_tags and val in space_tags:
            event.app.exit(result=f"__SPACE__{val}")

    @kb.add("escape")
    @kb.add("c-c")
    def _cancel(event):
        cancelled[0] = True
        event.app.exit(result=None)

    @kb.add("home")
    def _home(event):
        selected_idx[0] = 0

    @kb.add("end")
    def _end(event):
        selected_idx[0] = len(items) - 1

    def _get_text():
        hint = "↑↓ 移动  Enter 确认  Esc 取消"
        if space_tags:
            hint += "  Space 更多操作"
        lines: list[tuple[str, str]] = [
            ("", "\n"),
            ("bold #5bc8ff", f"  ◆ {title}"),
            ("dim", f"  ({hint})"),
            ("", "\n\n"),
        ]
        for i, (val, label, desc) in enumerate(items):
            is_current = val == current
            is_selected = i == selected_idx[0]

            if is_current and is_selected:
                prefix = "  ●"
                style = "bold #5bc8ff"
            elif is_current:
                prefix = "  ○"
                style = "#5bc8ff"
            elif is_selected:
                prefix = "  ›"
                style = "bold #ffffff"
            else:
                prefix = "   "
                style = ""

            lines.append((style, f"{prefix} {label:<24}"))
            lines.append(("dim #888888", f"  {desc}"))
            if is_current:
                lines.append(("italic #5bc8ff", "  当前"))
            lines.append(("", "\n"))

        lines.append(("", "\n"))
        return lines

    content = FormattedTextControl(_get_text)
    root = HSplit([Window(content)])

    style = Style.from_dict({
        "window": "bg:#0a0e14",
    })

    app = Application(
        layout=Layout(root),
        key_bindings=kb,
        style=style,
        full_screen=True,
    )

    # Application.run() 内部调 asyncio.run()，不能在已有事件循环里直接调。
    # 用线程池跑——新线程无事件循环，asyncio.run() 正常工作。
    result: list[Any] = [None]

    def _run() -> None:
        result[0] = app.run()

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(_run).result()

    if cancelled[0]:
        return None
    return result[0]


def _scroll_offset(offset: int, start: int, end: int, *, height: int, total: int) -> int:
    """让选中行区间 ``[start, end)`` 落在可视窗口内所需的滚动偏移。

    为什么需要它（2026-12-08）：`pick_from_grouped_list` 的 ``Window`` 没有光标，
    prompt_toolkit 不会自动滚动。分组多、列表超出屏幕时，Tab 跳到屏幕外的分组会
    看不到高亮（用户实测）。滚动逻辑抽成纯函数，便于单测。

    Args:
        offset: 当前滚动偏移（行）。
        start: 选中内容起始行。
        end: 选中内容结束行（不含）。
        height: 可视区行数。
        total: 内容总行数。

    Returns:
        新的滚动偏移；内容不足一屏或高度未知时为 0。

    @author aceFelix
    @since 2026-12-08
    """
    if height <= 0 or total <= height:
        return 0
    if start < offset:
        offset = start
    if end > offset + height:
        offset = end - height
    return max(0, min(offset, total - height))


def pick_from_grouped_list(
    groups: list[tuple[str, list[tuple[str, str, str]]]],
    *,
    title: str = "选择",
    current: str = "",
    space_tags: set[str] | None = None,
) -> str | None:
    """在终端内弹出按分组显示的列表选择器。

    每个分组有一个不可选的标题，分组内选项可上下移动选择。

    Args:
        groups: [(group_label, [(value, label, description), ...]), ...]
        title: 顶部标题。
        current: 当前值（高亮标注）。
        space_tags: 空格键触发特殊操作的 value 集合（返回 "__SPACE__<value>"）。

    Returns:
        选中的 value；取消返回 None；命中 space_tags 时返回 "__SPACE__<value>"。

    @author aceFelix
    """
    if not groups:
        return None

    try:
        from prompt_toolkit.application import Application
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import Layout, HSplit, Window
        from prompt_toolkit.layout.controls import FormattedTextControl
        from prompt_toolkit.styles import Style
    except ImportError:
        return None

    # 扁平化：每个元素 (value, label, desc, group_index, is_header)
    flat: list[tuple[str, str, str, int, bool]] = []
    for gi, (group_name, items) in enumerate(groups):
        flat.append(("", group_name, "", gi, True))
        for val, label, desc in items:
            flat.append((val, label, desc, gi, False))

    # 可选项索引（跳过标题）
    selectable = [i for i, item in enumerate(flat) if not item[4]]
    if not selectable:
        return None

    # 每个有内容的分组在 selectable 中的首个位置（Tab/Shift+Tab 跳分组用）。
    # 2026-12-08：分组多（17 家厂商）时逐项挪到「其他 → 添加其他模型」要按几十次。
    group_first_pos: dict[int, int] = {}
    for pos, idx in enumerate(selectable):
        group_first_pos.setdefault(flat[idx][3], pos)
    group_order = sorted(group_first_pos)

    # 预选当前项
    selected_pos = [0]
    for pos in selectable:
        val = flat[pos][0]
        if val == current:
            selected_pos[0] = selectable.index(pos)
            break

    cancelled = [False]
    scroll = [0]

    kb = KeyBindings()

    def _jump_group(delta: int) -> None:
        """跳到下/上一个有内容的分组的首项（循环）。"""
        cur_gi = flat[selectable[selected_pos[0]]][3]
        pos = group_order.index(cur_gi)
        selected_pos[0] = group_first_pos[group_order[(pos + delta) % len(group_order)]]

    @kb.add("up")
    def _up(event):
        selected_pos[0] = (selected_pos[0] - 1) % len(selectable)

    @kb.add("down")
    def _down(event):
        selected_pos[0] = (selected_pos[0] + 1) % len(selectable)

    @kb.add("tab")
    def _tab(event):
        _jump_group(1)

    @kb.add("s-tab")
    def _shift_tab(event):
        _jump_group(-1)

    @kb.add("enter")
    def _enter(event):
        idx = selectable[selected_pos[0]]
        event.app.exit(result=flat[idx][0])

    @kb.add("space")
    def _space(event):
        idx = selectable[selected_pos[0]]
        val = flat[idx][0]
        if space_tags and val in space_tags:
            event.app.exit(result=f"__SPACE__{val}")

    @kb.add("escape")
    @kb.add("c-c")
    def _cancel(event):
        cancelled[0] = True
        event.app.exit(result=None)

    @kb.add("home")
    def _home(event):
        selected_pos[0] = 0

    @kb.add("end")
    def _end(event):
        selected_pos[0] = len(selectable) - 1

    def _get_text():
        hint = "↑↓ 移动  Tab/Shift+Tab 切换分组  Enter 确认  Esc 取消"
        if space_tags:
            hint += "  Space 更多操作"
        head: list[tuple[str, str]] = [
            ("", "\n"),
            ("bold #5bc8ff", f"  ◆ {title}"),
            ("dim", f"  ({hint})"),
            ("", "\n\n"),
        ]

        body: list[tuple[str, str]] = []
        sel_start = sel_end = 0
        for i, (val, label, desc, gi, is_header) in enumerate(flat):
            if is_header:
                body.append(("bold #ffffff", f"  {label}"))
                body.append(("", "\n"))
                continue

            real_idx = selectable.index(i)
            is_selected = real_idx == selected_pos[0]
            is_current = val == current

            if is_current and is_selected:
                prefix = "    ●"
                style = "bold #5bc8ff"
            elif is_current:
                prefix = "    ○"
                style = "#5bc8ff"
            elif is_selected:
                prefix = "    ›"
                style = "bold #ffffff"
            else:
                prefix = "     "
                style = ""

            # label 与 desc 横向对齐；当前标记直接跟在 desc 后面
            current_tag = "  当前" if is_current else ""
            if is_selected:
                sel_start = len(body)
            body.append((style, f"{prefix} {label:<28}"))
            body.append(("dim #888888", f"  {desc}{current_tag}"))
            body.append(("", "\n"))
            if is_selected:
                sel_end = len(body)

        body.append(("", "\n"))

        # 滚动：让选中项落在可视区内（Window 无光标，不会自动滚动）
        cum: list[int] = []
        lines = 0
        for _style, text in body:
            lines += text.count("\n")
            cum.append(lines)
        total = lines
        head_lines = sum(t.count("\n") for _s, t in head)
        try:
            rows = app.output.get_size().rows
        except Exception:  # noqa: BLE001 - 拿不到尺寸就整表渲染
            rows = 0
        height = max(1, rows - head_lines - 1) if rows else total
        start_line = cum[sel_start - 1] if sel_start > 0 else 0
        end_line = cum[sel_end - 1] if sel_end > 0 else 0
        scroll[0] = _scroll_offset(
            scroll[0], start_line, end_line, height=height, total=total,
        )
        if total > height:
            visible = [
                (s, t) for (s, t), c in zip(body, cum)
                if scroll[0] < c <= scroll[0] + height
            ]
        else:
            visible = body

        return head + (visible or body)

    content = FormattedTextControl(_get_text)
    root = HSplit([Window(content)])

    style = Style.from_dict({
        "window": "bg:#0a0e14",
    })

    app = Application(
        layout=Layout(root),
        key_bindings=kb,
        style=style,
        full_screen=True,
    )

    result: list[Any] = [None]

    def _run() -> None:
        result[0] = app.run()

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(_run).result()

    if cancelled[0]:
        return None
    return result[0]


def input_text(
    *,
    title: str = "输入",
    placeholder: str = "",
    default: str = "",
    password: bool = False,
    allow_empty: bool = True,
) -> str | None:
    """在终端内弹出内联文本输入框。

    Args:
        title: 提示文字
        placeholder: 占位文字（灰色显示，未输入时）
        default: 默认值（Enter 直接确认时返回）
        password: 密码模式（输入字符显示为 *）
        allow_empty: 是否允许空输入（False 时空输入按 Enter 无效）

    Returns:
        输入的文本，取消返回 None。
    """
    try:
        from prompt_toolkit.application import Application
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import Layout, HSplit, Window
        from prompt_toolkit.layout.controls import FormattedTextControl
        from prompt_toolkit.styles import Style
    except ImportError:
        return None

    text_buffer = [default]
    cancelled = [False]

    kb = KeyBindings()

    @kb.add("enter")
    def _enter(event):
        if not allow_empty and not text_buffer[0].strip():
            return  # 不允许空输入时忽略 Enter
        event.app.exit(result=text_buffer[0])

    @kb.add("escape")
    @kb.add("c-c")
    def _cancel(event):
        cancelled[0] = True
        event.app.exit(result=None)

    @kb.add("backspace")
    def _backspace(event):
        text_buffer[0] = text_buffer[0][:-1]

    # 处理可打印字符
    @kb.add("<any>")
    def _any(event):
        if event.data and len(event.data) == 1 and event.data.isprintable():
            text_buffer[0] += event.data

    def _get_text():
        lines: list[tuple[str, str]] = [
            ("", "\n"),
            ("bold #5bc8ff", f"  ◆ {title}"),
            ("dim", "  (输入后 Enter 确认  Esc 取消)"),
            ("", "\n\n"),
        ]

        current = text_buffer[0]
        if current:
            if password:
                display = "*" * len(current)
            else:
                display = current
            lines.append(("bold #ffffff", f"  {display}"))
        elif placeholder:
            lines.append(("dim #666666", f"  {placeholder}"))
        else:
            lines.append(("dim #666666", "  _"))

        lines.append(("", "\n\n"))
        return lines

    content = FormattedTextControl(_get_text)
    root = HSplit([Window(content)])

    style = Style.from_dict({
        "window": "bg:#0a0e14",
    })

    app = Application(
        layout=Layout(root),
        key_bindings=kb,
        style=style,
        full_screen=True,
    )

    result: list[Any] = [None]

    def _run() -> None:
        result[0] = app.run()

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(_run).result()

    if cancelled[0]:
        return None
    return result[0]


def _step_option_index(index: int, count: int, delta: int, *, wrap: bool) -> int | None:
    """select/catalog 选项下标的移动结果；``wrap=False`` 时越界返回 ``None``。

    为什么需要它（2026-12-08）：`/models` 的「模型名」是 catalog 字段，列表展开时
    ↑↓ 只在列表里移动。旧实现无条件取模循环，于是第一项按 ↑ 落到末项，用户想回到
    上一个字段（API Key / 模型厂商）却永远出不去（实测反馈）。把"越界要不要循环"
    显式做成参数，调用方才能在越界时改为切换字段。

    Args:
        index: 当前选项下标。
        count: 选项总数。
        delta: 位移（-1 上一项 / +1 下一项）。
        wrap: 越界是否循环；False 时越界返回 None，由调用方改为切换字段。

    Returns:
        移动后的下标；越界且不循环（或没有选项）时为 None。

    @author aceFelix
    @since 2026-12-08
    """
    if count <= 0:
        return None
    nxt = index + delta
    if 0 <= nxt < count:
        return nxt
    if not wrap:
        return None
    return nxt % count


def form_input(
    *,
    title: str = "填写表单",
    fields: list[dict],
) -> dict[str, str | None] | None:
    """在终端内弹出内联表单——多个字段在同一屏输入。

    内联表单——多个字段在同一屏输入，支持四种字段类型:
    - text: 普通文本输入
    - password: 密码模式（输入显示为 *）
    - select: 选择列表（↑↓ 在列表项中移动，Tab 切换字段）
    - catalog: 焦点进入时调用 ``loader(当前值)`` 拉取动态选项（如厂商模型列表），
      拉取失败/为空自动退化为 text 手输；选项末项为“手动输入模型名…”。

    Args:
        title: 表单标题
        fields: [{"name": "模型名", "type": "text", "placeholder": "...", "default": ""},
                 {"name": "Provider SDK", "type": "select", "options": [("openai", "OpenAI SDK"), ...], "default": "openai"},
                 ...]

    Returns:
        {field_name: value} 字典，取消返回 None。
    """
    try:
        from prompt_toolkit.application import Application
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import Layout, HSplit, Window
        from prompt_toolkit.layout.controls import FormattedTextControl
        from prompt_toolkit.styles import Style
    except ImportError:
        return None

    # ---- 构建字段状态 ----
    field_state: list[dict] = []
    for f in fields:
        ftype = f.get("type", "text")
        fs = {"name": f["name"], "type": ftype}
        if ftype == "select":
            options = f.get("options", [])
            default = f.get("default", options[0][0] if options else "")
            idx = 0
            for i, (v, _) in enumerate(options):
                if v == default:
                    idx = i
                    break
            fs["options"] = options
            fs["index"] = idx
        elif ftype == "catalog":
            fs["options"] = []
            fs["index"] = 0
            fs["loader"] = f.get("loader")
            fs["loaded"] = False
            fs["loaded_key"] = None
            fs["hint"] = f.get("placeholder", "移动到此处自动拉取模型…")
        else:
            fs["buffer"] = f.get("default", "")
            fs["placeholder"] = f.get("placeholder", "")
        field_state.append(fs)

    focused = [0]
    cancelled = [False]

    def _values() -> dict[str, str]:
        """当前已填值（供 catalog loader 使用）。"""
        out: dict[str, str] = {}
        for fs in field_state:
            if fs["type"] in ("text", "password"):
                out[fs["name"]] = fs.get("buffer", "")
            elif fs["type"] == "select" and fs.get("options"):
                out[fs["name"]] = fs["options"][fs["index"]][0]
            elif fs["type"] == "catalog":
                out[fs["name"]] = ""
        return out

    def _load_catalog(fs: dict) -> None:
        """焦点进入 catalog 字段时拉取选项；失败退化为 text。"""
        if fs["type"] != "catalog":
            return
        values = _values()
        reload_key = (values.get("模型厂商"), values.get("API Key"))
        if fs.get("loaded") and fs.get("loaded_key") == reload_key:
            return
        loader = fs.get("loader")
        options: list[tuple[str, str]] = []
        if loader:
            try:
                options = list(loader(values) or [])
            except Exception:
                options = []
        if not options:
            fs["type"] = "text"
            fs["buffer"] = ""
            fs["placeholder"] = "未拉取到模型，请手动输入模型名"
            fs["loaded"] = True
            return
        options = options + [("__manual__", "手动输入模型名…")]
        fs["options"] = options
        fs["index"] = 0
        fs["loaded"] = True
        fs["loaded_key"] = reload_key

    def _focus(idx: int) -> None:
        focused[0] = idx % len(field_state)
        _load_catalog(field_state[focused[0]])

    kb = KeyBindings()

    @kb.add("tab")
    def _tab(event):
        _focus(focused[0] + 1)

    @kb.add("s-tab")
    def _s_tab(event):
        _focus(focused[0] - 1)

    @kb.add("down")
    def _down(event):
        fs = field_state[focused[0]]
        # select/catalog 展开时，↓ 在选项列表中移动（末项循环回第一项）；否则切换字段焦点
        if fs["type"] in ("select", "catalog") and fs.get("options"):
            nxt = _step_option_index(fs["index"], len(fs["options"]), 1, wrap=True)
            if nxt is not None:
                fs["index"] = nxt
        else:
            _focus(focused[0] + 1)

    @kb.add("up")
    def _up(event):
        fs = field_state[focused[0]]
        if fs["type"] in ("select", "catalog") and fs.get("options"):
            # 第一项按 ↑ 不循环，改为回到上一个字段（2026-12-08：原先会跳到列表最下面，
            # 用户无法从「模型名」回到 API Key / 模型厂商）。
            nxt = _step_option_index(fs["index"], len(fs["options"]), -1, wrap=False)
            if nxt is None:
                _focus(focused[0] - 1)
            else:
                fs["index"] = nxt
        else:
            _focus(focused[0] - 1)

    @kb.add("left")
    def _left(event):
        fs = field_state[focused[0]]
        if fs["type"] in ("select", "catalog") and fs.get("options"):
            nxt = _step_option_index(fs["index"], len(fs["options"]), -1, wrap=True)
            if nxt is not None:
                fs["index"] = nxt

    @kb.add("right")
    def _right(event):
        fs = field_state[focused[0]]
        if fs["type"] in ("select", "catalog") and fs.get("options"):
            nxt = _step_option_index(fs["index"], len(fs["options"]), 1, wrap=True)
            if nxt is not None:
                fs["index"] = nxt

    @kb.add("backspace")
    def _backspace(event):
        fs = field_state[focused[0]]
        if fs["type"] in ("text", "password"):
            fs["buffer"] = fs["buffer"][:-1]

    @kb.add("<any>")
    def _any(event):
        if event.data and len(event.data) == 1 and event.data.isprintable():
            fs = field_state[focused[0]]
            if fs["type"] in ("text", "password"):
                fs["buffer"] += event.data

    @kb.add("space")
    def _space(event):
        fs = field_state[focused[0]]
        if fs["type"] in ("text", "password"):
            fs["buffer"] += " "

    @kb.add("enter")
    def _enter(event):
        fs = field_state[focused[0]]
        # catalog 选中“手动输入…”：就地转为文本字段，继续编辑
        if fs["type"] == "catalog" and fs.get("options"):
            value = fs["options"][fs["index"]][0]
            if value == "__manual__":
                fs["type"] = "text"
                fs["buffer"] = ""
                fs["placeholder"] = "请输入模型名"
                return
        # 最后一个字段：提交。否则跳下一字段（类标准表单行为）
        if focused[0] == len(field_state) - 1:
            event.app.exit(result=True)
        else:
            _focus(focused[0] + 1)

    @kb.add("escape")
    @kb.add("c-c")
    def _cancel(event):
        cancelled[0] = True
        event.app.exit(result=None)

    def _get_text():
        lines: list[tuple[str, str]] = [
            ("", "\n"),
            ("bold #5bc8ff", f"  ◆ {title}"),
            ("dim", "  (Tab/Shift+Tab 切换字段  ↑↓ 选择列表项  Enter 下一项/提交  Esc 取消)"),
            ("", "\n\n"),
        ]
        for i, fs in enumerate(field_state):
            is_focused = i == focused[0]
            label = fs["name"]
            ftype = fs["type"]

            if is_focused:
                lines.append(("bold #5bc8ff", f"  › {label}"))
            else:
                lines.append(("", f"    {label}"))
            lines.append(("", "\n"))

            if ftype in ("select", "catalog"):
                options = fs.get("options", [])
                idx = fs.get("index", 0)
                if not options:
                    lines.append(("dim #666666", f"      {fs.get('hint', '')}"))
                elif is_focused:
                    # 焦点在 select 上时展开竖向列表，↑↓ 直接选择
                    for j, (val, opt_label) in enumerate(options):
                        if j == idx:
                            lines.append(("bold #5bc8ff", f"      › {opt_label}"))
                        else:
                            lines.append(("dim #888888", f"        {opt_label}"))
                        lines.append(("", "\n"))
                else:
                    # 非焦点时只显示当前选中值
                    label_text = options[idx][1] if idx < len(options) else "?"
                    lines.append(("dim #888888", f"      {label_text}"))
            else:
                buf = fs["buffer"]
                placeholder = fs.get("placeholder", "")
                if buf:
                    if ftype == "password":
                        display = "*" * len(buf)
                    else:
                        display = buf
                    if is_focused:
                        lines.append(("bold #ffffff", f"      {display}│"))
                    else:
                        lines.append(("", f"      {display}"))
                elif placeholder:
                    lines.append(("dim #666666", f"      {placeholder}"))
                else:
                    if is_focused:
                        lines.append(("bold #666666", "      │"))
                    else:
                        lines.append(("dim #444444", "      _"))
            lines.append(("", "\n"))

        lines.append(("", "\n"))
        lines.append(("dim", "  Enter 提交（最后一栏）  Esc 取消"))
        lines.append(("", "\n"))
        return lines

    content = FormattedTextControl(_get_text)
    root = HSplit([Window(content)])

    style = Style.from_dict({
        "window": "bg:#0a0e14",
    })

    app = Application(
        layout=Layout(root),
        key_bindings=kb,
        style=style,
        full_screen=True,
    )

    def _run() -> None:
        app.run()

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(_run).result()

    if cancelled[0]:
        return None

    result: dict[str, str | None] = {}
    for fs in field_state:
        if fs["type"] in ("select", "catalog"):
            options = fs.get("options", [])
            idx = fs.get("index", 0)
            result[fs["name"]] = options[idx][0] if idx < len(options) else None
        else:
            result[fs["name"]] = fs["buffer"].strip() or None

    return result
