"""反应炉 Qt 绘制层：只负责把 ``ReactorField`` 画出来。

本模块不推进动画、不读取音频、不创建窗口；窗口层每帧把已经平滑好的电平和
状态传进来即可。绘制只用 QPainter 的弧线、多边形与径向渐变，不使用模糊滤镜，
以保持透明窗口 30fps 的性能红线。

@author aceFelix
@since 2026-12-12
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient

from agent.resident.reactor import RING_SPECS, SATELLITES, ReactorField

#: SVG 中的品红点缀色；主题色仍由 ReactorField 提供。
_ACCENT = (255, 45, 111)
#: SVG 中的高亮青色；用于扫过弧与核心描边。
_HIGHLIGHT = (141, 238, 255)
#: 结构线的深蓝色。
_STRUCTURE = (15, 77, 112)
#: 暗层底色：叠在亮弧下面形成机械层次。
_DARK = (13, 60, 92)


def _color(rgb: tuple[int, int, int], alpha: int) -> QColor:
    """把 RGB 与透明度转换为 QColor，并钳制 alpha。"""
    return QColor(rgb[0], rgb[1], rgb[2], max(0, min(255, int(alpha))))


def _role_color(role: str, theme: tuple[int, int, int]) -> tuple[int, int, int]:
    """按环层角色选择颜色。"""
    if role == "accent":
        return _ACCENT
    if role == "highlight":
        return _HIGHLIGHT
    if role == "line":
        return _STRUCTURE
    if role == "tick":
        return (29, 106, 146)
    return theme


def _draw_glow(painter: QPainter, cx: float, cy: float, size: float, theme: tuple[int, int, int], level: float) -> None:
    """绘制三层低透明度径向辉光，替代 SVG 的 Gaussian blur。"""
    painter.setPen(Qt.PenStyle.NoPen)
    for scale, alpha in ((0.46, 22), (0.34, 36), (0.22, 56)):
        radius = size * scale * (1.0 + level * 0.12)
        gradient = QRadialGradient(QPointF(cx, cy), radius)
        gradient.setColorAt(0.0, _color(theme, alpha + level * 60))
        gradient.setColorAt(1.0, _color(theme, 0))
        painter.setBrush(gradient)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)


def _draw_rings(
    painter: QPainter,
    field: ReactorField,
    cx: float,
    cy: float,
    size: float,
    level: float,
    state: str,
) -> None:
    """按 SVG 环层顺序绘制暗层与亮层分段弧。"""
    for index, spec in enumerate(RING_SPECS):
        radius = size * spec.radius * field.ring_scale(index, level, state)
        rect = QRectF(cx - radius, cy - radius, radius * 2.0, radius * 2.0)
        width = max(1.0, size * spec.width)
        rgb = _role_color(spec.role, field.color)
        alpha = field.ring_alpha(index, level, state)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if not spec.dash:
            painter.setPen(QPen(_color(rgb, alpha), width))
            painter.drawEllipse(rect)
            continue

        segments = field.ring_segments(index)
        # 暗层先画，亮层叠加，避免透明背景下分段环显得单薄。
        painter.setPen(QPen(_color(_DARK, max(40, alpha // 2)), width))
        for start, span in segments:
            painter.drawArc(rect, int(start * 16), int(span * 16))
        painter.setPen(QPen(_color(rgb, alpha), width))
        for start, span in segments:
            painter.drawArc(rect, int(start * 16), int(span * 16))


def _draw_core(
    painter: QPainter,
    field: ReactorField,
    cx: float,
    cy: float,
    size: float,
    level: float,
    state: str,
) -> None:
    """绘制倒三角核心：外描边 + 内实心渐变 + 核心辉光。"""
    scale = field.core_scale(level, state)
    radius = size * 0.083 * scale
    outer = QPolygonF(
        [
            QPointF(cx, cy + radius * 1.05),
            QPointF(cx + radius * 0.90, cy - radius * 0.52),
            QPointF(cx - radius * 0.90, cy - radius * 0.52),
        ]
    )
    inner = QPolygonF(
        [
            QPointF(cx, cy + radius * 0.46),
            QPointF(cx + radius * 0.40, cy - radius * 0.24),
            QPointF(cx - radius * 0.40, cy - radius * 0.24),
        ]
    )

    glow_radius = size * 0.122 * (1.0 + level * 0.16)
    glow = QRadialGradient(QPointF(cx, cy), glow_radius)
    glow.setColorAt(0.0, QColor(255, 255, 255, 235))
    glow.setColorAt(0.35, _color(field.color, 150))
    glow.setColorAt(1.0, _color(field.color, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(glow)
    painter.drawEllipse(QPointF(cx, cy), glow_radius, glow_radius)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_color(_HIGHLIGHT, 235), max(1.5, size * 0.010)))
    painter.drawPolygon(outer)

    fill = QLinearGradient(QPointF(cx, cy - radius), QPointF(cx, cy + radius))
    fill.setColorAt(0.0, QColor(157, 242, 255, 235))
    fill.setColorAt(1.0, _color(field.color, 215))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(fill)
    painter.drawPolygon(inner)


def _draw_satellites(
    painter: QPainter,
    field: ReactorField,
    cx: float,
    cy: float,
    size: float,
    level: float,
) -> None:
    """绘制三层轨道卫星点；电平只增强亮度，不改变轨道半径。"""
    painter.setPen(Qt.PenStyle.NoPen)
    for index, (radius, _speed, dot_size, accent) in enumerate(SATELLITES):
        angle = math.radians(field.satellite_angle(index))
        orbit = size * radius
        point = QPointF(cx + math.cos(angle) * orbit, cy + math.sin(angle) * orbit)
        rgb = _ACCENT if accent else _HIGHLIGHT
        alpha = min(255, 190 + int(level * 60))
        painter.setBrush(_color(rgb, alpha))
        dot = max(1.5, size * dot_size * (1.0 + level * 0.5))
        painter.drawEllipse(point, dot, dot)


def paint_reactor(
    painter: QPainter,
    field: ReactorField,
    width: int,
    height: int,
    level: float,
    state: str,
) -> None:
    """把反应炉模型绘制到当前 QPainter。

    Args:
        painter: 已设置抗锯齿的 QPainter。
        field: 反应炉纯模型。
        width: 窗口宽度（px）。
        height: 窗口高度（px）。
        level: 已平滑的语音电平，范围 0~1。
        state: 语音状态，用于决定外扩与核心脉动。

    Note:
        本函数不修改 ``field``；动画推进由窗口层在每帧调用 ``field.step``。
    """
    size = float(min(width, height))
    cx = width / 2.0
    cy = height / 2.0
    level = min(1.0, max(0.0, level))
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _draw_glow(painter, cx, cy, size, field.color, level)
    _draw_rings(painter, field, cx, cy, size, level, state)
    _draw_core(painter, field, cx, cy, size, level, state)
    _draw_satellites(painter, field, cx, cy, size, level)
    painter.restore()


__all__ = ["paint_reactor"]
