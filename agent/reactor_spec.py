"""反应炉 SVG 的共享纯数据与纯函数。

托盘 Qt 绘制和终端启动动画必须使用同一套半径、dash、旋转方向与核心几何，
否则两处视觉会逐渐漂移。本模块不依赖 Qt、Rich 或任何 UI 框架，可在 CI
无图形环境下直接测试。

参数来源：``assets/jarvis-reactor-header.svg``。半径以 SVG 外刻度环
``r=134`` 为 1.0 归一，角度按 ``pathLength=360`` 解释。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

import math
from dataclasses import dataclass

TAU = math.tau

#: SVG 外刻度环半径；所有相对半径都以它为 1.0。
OUTER_RADIUS = 134.0


@dataclass(frozen=True)
class RingSpec:
    """一层反应炉圆环的静态参数。

    Attributes:
        radius: 相对外刻度环半径。
        width: 相对外刻度环半径的线宽。
        dash: SVG ``stroke-dasharray``，按 360° 归一化后解释。
        speed: 基础角速度（度/秒），正负表示旋转方向。
        role: 绘制角色（``tick`` / ``segment`` / ``highlight`` / ``accent`` / ``line``）。
        alpha: 基础透明度（0~255）。
    """

    radius: float
    width: float
    dash: tuple[float, ...]
    speed: float
    role: str
    alpha: int


#: SVG 参考图的九层环；半径按 134px 外环归一。
RING_SPECS: tuple[RingSpec, ...] = (
    RingSpec(0.372, 0.014, (1.2, 4.8), 4.0, "tick", 150),
    RingSpec(0.311, 0.044, (38, 7, 20, 7, 55, 7, 16, 7, 70, 7, 30, 7, 42, 7, 33, 7), -7.8, "segment", 200),
    RingSpec(0.311, 0.044, (0, 45, 38, 205, 22, 50), 25.7, "highlight", 235),
    RingSpec(0.311, 0.044, (160, 24, 20, 156), -15.7, "accent", 170),
    RingSpec(0.275, 0.004, (), 0.0, "line", 150),
    RingSpec(0.239, 0.003, (), 0.0, "line", 120),
    RingSpec(0.211, 0.025, (26, 9, 48, 9, 14, 9, 60, 9, 36, 9, 22, 9, 52, 9, 30, 9), 12.0, "segment", 205),
    RingSpec(0.161, 0.019, (1.5, 3.5), -10.0, "tick", 160),
    RingSpec(0.131, 0.022, (40, 8, 18, 8, 58, 8, 26, 8, 34, 8, 48, 8, 22, 8, 50, 8), 18.0, "segment", 215),
)

#: 轨道卫星点：(相对半径, 角速度（度/秒）, 相对尺寸, 是否品红)。
SATELLITES: tuple[tuple[float, float, float, bool], ...] = (
    (0.311, 32.7, 0.018, False),
    (0.211, -51.4, 0.014, False),
    (0.372, 21.2, 0.012, True),
)

#: 外刻度环上的四段品红定位弧（SVG 的 4/86，偏移 45°）。
OUTER_ACCENT_RADIUS = 0.372
OUTER_ACCENT_DASH: tuple[float, ...] = (4.0, 86.0)
OUTER_ACCENT_OFFSET = 45.0

#: 核心几何：SVG 外三角 r=30、内三角 r=13、辉光 r=44。
CORE_OUTER_RADIUS = 30.0 / OUTER_RADIUS
CORE_INNER_RADIUS = 13.0 / OUTER_RADIUS
CORE_GLOW_RADIUS = 44.0 / OUTER_RADIUS
CORE_OUTER_TRIANGLE: tuple[tuple[float, float], ...] = (
    (0.0, 30.0),
    (26.0, -15.0),
    (-26.0, -15.0),
)
CORE_INNER_TRIANGLE: tuple[tuple[float, float], ...] = (
    (0.0, 13.0),
    (11.5, -7.0),
    (-11.5, -7.0),
)


def dash_segments(dash: tuple[float, ...], phase: float = 0.0) -> list[tuple[float, float]]:
    """把 SVG dash 数组转换为可见弧段 ``(起始角, 跨度)``（单位：度）。

    SVG 的 ``pathLength=360`` 让 dash 数组的每个数值直接对应 1°；数组总和小于
    360 时沿圆周重复，``phase`` 叠加到起始角。调用方用它实现整层旋转。

    Args:
        dash: dash 数组；空数组表示整圆。
        phase: 起始相位（度）。

    Returns:
        ``(start, span)`` 列表，start 已归一化到 ``[0, 360)``。
    """
    if not dash:
        return [(0.0, 360.0)]
    pattern = tuple(max(0.0, value) for value in dash)
    if not any(pattern):
        return []
    segments: list[tuple[float, float]] = []
    cursor = phase % 360.0
    remaining = 360.0
    while remaining > 1e-9:
        progressed = False
        for index, value in enumerate(pattern):
            if value <= 0:
                continue
            span = min(value, remaining)
            if index % 2 == 0 and span > 0:
                segments.append((cursor % 360.0, span))
            cursor += span
            remaining -= span
            progressed = True
            if remaining <= 1e-9:
                break
        if not progressed:
            break
    return segments


__all__ = [
    "CORE_GLOW_RADIUS",
    "CORE_INNER_RADIUS",
    "CORE_INNER_TRIANGLE",
    "CORE_OUTER_RADIUS",
    "CORE_OUTER_TRIANGLE",
    "OUTER_ACCENT_DASH",
    "OUTER_ACCENT_OFFSET",
    "OUTER_ACCENT_RADIUS",
    "OUTER_RADIUS",
    "RING_SPECS",
    "SATELLITES",
    "TAU",
    "RingSpec",
    "dash_segments",
]
