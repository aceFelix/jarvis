"""内置模型清单的终端渲染（从 model_manager 拆出，聚焦「怎么画」）。

只负责把「模型名 → 说明」这份映射画成 rich 表格或纯文本，不拉取、不判定：
清单来源是 ``agent/llm/builtin_models.py``（运行时从阿里云百炼拉最新前 10），
由调用方取好再传进来。

@author aceFelix
@since 2026-12-08
"""

from __future__ import annotations

from typing import Mapping

_NO_BUILTIN_HINT = (
    "暂无内置模型：需要阿里云百炼 Key（环境变量 DASHSCOPE_API_KEY），"
    "或用 /models → 添加其他模型 自己配"
)


def render_builtin_model_list(ui, models: Mapping[str, str], current: str) -> None:
    """渲染内置模型清单，当前模型带 ★ 标记。

    Args:
        ui: 终端 UI（``RichCLI`` 或其替身）；有 ``_console`` 走 rich 表格，否则纯文本。
        models: 模型名 → 说明。
        current: 当前运行中的模型名。

    @author aceFelix
    @since 2026-12-08
    """
    if not models:
        if ui._console:
            ui._console.print(f"[dim]{_NO_BUILTIN_HINT}[/dim]")
        else:
            print(_NO_BUILTIN_HINT)
        return

    if ui._console:
        from rich.table import Table

        table = Table(title="可选模型", show_header=True)
        table.add_column("模型", style="cyan", no_wrap=True)
        table.add_column("说明", style="dim")
        for name, desc in models.items():
            marker = " ★ 当前" if name == current else ""
            table.add_row(name + marker, str(desc))
        ui._console.print(table)
        return

    print("[可选模型]")
    for name, desc in models.items():
        mark = " ★ 当前" if name == current else ""
        print(f"  {name}{mark}  — {desc}")
