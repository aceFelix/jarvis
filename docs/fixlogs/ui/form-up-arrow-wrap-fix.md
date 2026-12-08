# 表单列表首项按 ↑ 跳到末项，回不到上一个字段

- 日期：2026-12-08
- 影响版本：`form_input` 的 select/catalog 字段上线起
- 类型：交互缺陷（键盘导航）
- 严重度：中——用户被困在当前字段，只能靠 Tab 出去，而界面没写 Tab

## 1. 问题现象

`/models → 添加其他模型` 的表单里，焦点在「模型名」（catalog 字段，展开模型列表）时：

> 到选模型这里后，我想回到上一个选项，比如 API key、模型厂商，箭头逻辑会回到最下面，无法回到上一个选项

按 ↑ 想回上一个字段，结果跳到了列表**最下面**（末项是「手动输入模型名…」），永远出不去。

## 2. 排查过程

### 2.1 代码落点

`agent/ui/terminal_picker.py` 的 `form_input`：

```python
# 旧实现
index = (index - 1) % len(options)   # up，无条件取模
```

首项（index 0）按 ↑ → `(0 - 1) % n = n - 1` → 末项。**循环**在单字段列表里是便利，
在多字段表单里等于把用户锁死在当前字段。

### 2.2 确认没有别的出口

表单本来就支持 `Tab` / `Shift+Tab` 切字段，但**标题的按键提示里没写**，用户不知道。

## 3. 根因分析

上下键的「越界」语义被写死成「循环」，而表单场景真正需要的是「越界 = 离开这个字段」。
两个场景共用一个按键处理，语义没分开。

## 4. 修复方案

口径由用户拍板：**只让 ↑ 回上一字段**（`↓` 保持循环），并**把 Shift+Tab 写进提示**。

- 新增模块级纯函数 `_step_option_index(index, count, delta, *, wrap) -> int | None`：
  越界时 `wrap=True` 循环、`wrap=False` 返回 `None`；
- `_up` 用 `wrap=False`：拿到 `None` 就 `_focus(focused[0] - 1)` 回到上一个字段；
- `_down` 保持 `wrap=True`（末项按 ↓ 回第一项，行为不变）；
- 标题按键提示补上 `Tab/Shift+Tab 切换字段`。

`↓` 不改是有意的：用户只反馈了 ↑ 的问题，末项按 ↓ 回首项是既有便利，不该顺手改掉。

## 5. 验证结果

- 新增 `tests/ui/test_terminal_picker_form_keys.py`：**纯函数边界用例 + 管道输入真按键驱动**，先红后绿；
- prompt_toolkit 3.0.52 的 `Application.run()` **没有** `input`/`output` 参数，测试改为
  monkeypatch `prompt_toolkit.application.Application` 成注入 `PipeInput` + `DummyOutput` 的子类，
  用 `PipeInput.send_text()` 发真实按键序列（`\x1b[A` = ↑、`\x1b[B` = ↓、`\r` = Enter）；
- 全量回归通过；用户未再复现。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `agent/ui/terminal_picker.py` | 新增 `_step_option_index`；`_up` 越界回上一字段；提示补 `Shift+Tab` |
| `tests/ui/test_terminal_picker_form_keys.py` | 新增：纯函数边界 + 真按键驱动（先红后绿） |
| `docs/log/CHANGELOG.md` | Unreleased 修复条目 |

## 7. 经验总结

- **「循环」在多字段表单里是陷阱**：同一颗按键在单列表里该循环，在表单里该「越界即离开」。
  这类语义差异要显式建模（`wrap` 参数），不要靠取模默认。
- **界面上没写的快捷键等于不存在**：Shift+Tab 一直可用，但用户不知道，问题就表现为「回不去」。
- prompt_toolkit 的按键行为只能靠**真按键驱动**的测试钉住；纯函数测试覆盖不到按键绑定那一层。
