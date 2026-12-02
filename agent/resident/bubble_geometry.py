"""托盘气泡的几何计算与尺寸常量（纯函数，不依赖 Qt）。

为什么单独成文件
----------------
CI 只装 `[dev]`，不装可选依赖 PySide6；而 `bubble.py` 顶层 import Qt，
测试一旦 import 它就会在收集阶段 `ModuleNotFoundError`（2026-12-02 CI
实发）。把纯计算拆出来后，`tests/resident/test_bubble_geometry.py`
只依赖本模块，CI 无需 GUI 依赖即可跑。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

#: 气泡宽度（px）
BUBBLE_W = 320
#: 内边距
PAD = 14
#: 底部尾巴高度（留给三角）
TAIL_H = 10
#: 与屏幕/图标边缘的最小间距
EDGE_GAP = 8


def compute_position(
    screen: tuple[int, int, int, int],
    anchor: tuple[int, int, int, int] | None,
    width: int,
    height: int,
) -> tuple[int, int]:
    """计算气泡左上角坐标：优先贴在托盘图标上方居中，越界则钳制。

    Args:
        screen: 屏幕可用区域的 ``(x, y, w, h)``。
        anchor: 托盘图标的 ``(x, y, w, h)``；None 时退化为右下角。
        width: 气泡宽度（含尾巴）。
        height: 气泡总高（含尾巴）。

    Returns:
        ``(x, y)`` 左上角坐标，保证完整落在屏幕可用区域内。

    @author aceFelix
    @since 2026-12-02
    """
    sx, sy, sw, sh = screen
    if anchor is not None:
        ax, ay, aw, _ah = anchor
        cx = ax + aw // 2
        bottom = ay
    else:
        cx = sx + sw - 48
        bottom = sy + sh - 48

    x = cx - width // 2
    y = bottom - height - EDGE_GAP
    x = max(x, sx + EDGE_GAP)
    if x + width > sx + sw - EDGE_GAP:
        x = sx + sw - EDGE_GAP - width
    y = max(y, sy + EDGE_GAP)
    return x, y
