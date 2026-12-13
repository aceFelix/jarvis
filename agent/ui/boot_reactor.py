"""启动动画的反应炉绘制：经典 jarvis 与 Neon Reactor 两套风格。

几何、dash 与卫星都来自 ``agent/reactor_spec.py``；本模块只把纯数据翻译成
Braille 图元。终端没有 SVG 滤镜，Neon 的辉光用多层圆盘叠加模拟。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

import math
from typing import Any

from agent.reactor_spec import (
    CORE_INNER_TRIANGLE,
    CORE_OUTER_TRIANGLE,
    OUTER_ACCENT_OFFSET,
    OUTER_RADIUS,
    RING_SPECS,
    SATELLITES,
    dash_segments,
)
from agent.ui.boot_canvas import BrailleCanvas, PixelRole, ReactorGeo

#: 终端外环的品红定位弧。SVG 的 4/86 在 75px 画布上只有约 2px 长，
#: 终端改为 24/66（四段各 24°），保留四段节奏同时肉眼可见。
_TERMINAL_ACCENT_DASH: tuple[float, ...] = (24.0, 66.0)

#: 启动动画只有约 3.5 秒；SVG 的 14–90 秒周期直接照搬几乎静止。
#: 保留方向与相对速度比，统一加速到可辨识的启动节奏。
_NEON_SPEED_FACTOR = 12.0

#: 终端小画布没有 SVG 的高分辨率，九层环直接叠加会糊成一坨。
#: 这里保留 SVG 的六条主层级（外刻度 / A 环青段 / A 环亮青高亮 / A 环品红弧 /
#: B 环 / 内刻度），两条细整圆结构线在 Braille 分辨率下会变成噪点，不参与渲染。
#: 内部分段环（r=47）贴核心，改在核心清空后补画，否则会被 erase_disc 擦掉。
#:
#: 径向比例按 SVG 的 r=134 归一等比映射（外刻度 1.0 / A 0.836 / B 0.567 /
#: 内刻度 0.433），基准 0.42；2026-12-13 把 B 与内刻度各外移一档，
#: 解决"B 环与内圈贴得太紧"，内环相应内收并改为单像素弧。
_NEON_LAYERS = (
    (0.42, RING_SPECS[0]),
    (0.35, RING_SPECS[1]),
    (0.35, RING_SPECS[2]),  # A 环亮青高亮扫过弧（SVG 的 0/45/38/205/22/50）
    (0.35, RING_SPECS[3]),  # A 环长品红弧，SVG 的 160° 主强调
    (0.255, RING_SPECS[6]),
    (0.195, RING_SPECS[7]),
)

#: 极小画布（<60px）只保留外刻度 + A 环青段 + A 环品红主强调。
#: 不能直接切 ``_NEON_LAYERS[:3]``——那会取到高亮弧而丢掉品红强调。
_NEON_LAYERS_COMPACT = (
    (0.42, RING_SPECS[0]),
    (0.35, RING_SPECS[1]),
    (0.35, RING_SPECS[3]),
)

#: 内部分段环（SVG r=47）半径比例；单像素弧，避免与内刻度糊成一圈。
_INNER_SEG_RATIO = 0.155
_INNER_SEG_WIDTH = 0.0


def _role_for(role: str) -> PixelRole:
    """把共享规格的字符串角色映射为画布角色。"""
    if role == "accent":
        return PixelRole.ACCENT
    if role == "highlight":
        return PixelRole.HIGHLIGHT
    if role == "line":
        return PixelRole.STRUCTURE
    if role == "tick":
        return PixelRole.PRIMARY
    return PixelRole.PRIMARY


def _pt(cx: float, cy: float, raw_x: float, raw_y: float, size: float) -> tuple[float, float]:
    """把 SVG 的 134 基准坐标换算到当前画布坐标。"""
    return (
        cx + raw_x / OUTER_RADIUS * size,
        cy + raw_y / OUTER_RADIUS * size,
    )


def draw_classic(canvas: BrailleCanvas, geo: ReactorGeo,
                 elapsed: float, power: float) -> None:
    """绘制一帧经典方舟反应炉；与拆分前 ``_draw`` 输出保持一致。"""
    canvas.clear()
    cx, cy = geo.cx, geo.cy
    st = geo.step
    r_out, r_coil, r_in, r_core, r_part = (
        geo.r_out, geo.r_coil, geo.r_in, geo.r_core, geo.r_part,
    )

    if power > 0.05:
        canvas.ring(cx, cy, r_out + 2.5 * (geo.w / 56),
                    intensity=0.18 * power, width=1.0, step=st)
    if power > 0.1:
        canvas.ring(cx, cy, r_out, intensity=0.5 * power, width=1.0, step=st)
    if power > 0.3:
        spin = elapsed * (2 * math.pi / 1.3)
        n = 8
        seg = (2 * math.pi / n) * 0.6
        for i in range(n):
            a0 = spin + i * (2 * math.pi / n)
            canvas.arc(cx, cy, r_coil, a0, a0 + seg,
                       intensity=0.85 * power, width=1.0)
        for i in range(n):
            a = spin + i * (2 * math.pi / n)
            canvas.point(
                cx + r_coil * math.cos(a),
                cy + r_coil * math.sin(a),
                0.9 * power,
            )
    if power > 0.5:
        canvas.ring(cx, cy, r_in, intensity=0.7 * power, width=1.0, step=st)
        canvas.ring(cx, cy, r_in - 2.0 * (geo.w / 56),
                    intensity=0.35 * power, width=0.8, step=st)
    if power > 0.65:
        pulse = 0.5 + 0.5 * math.sin(elapsed * 2 * math.pi * 2.2)
        core_r = r_core + 0.6 * pulse * (geo.w / 56)
        canvas.disc(cx, cy, core_r + 1.8 * (geo.w / 56),
                    intensity=0.45 * power)
        canvas.disc(cx, cy, core_r, intensity=(0.8 + 0.2 * pulse) * power)
        canvas.disc(cx, cy, core_r * 0.45, intensity=1.0 * power)
    if power > 0.8:
        for i in range(3):
            a = -elapsed * (2 * math.pi / (1.6 + 0.25 * i)) + i * (2 * math.pi / 3)
            canvas.point(
                cx + r_part * math.cos(a),
                cy + r_part * math.sin(a),
                0.95,
            )


def _draw_tick_ring(canvas: BrailleCanvas, cx: float, cy: float,
                    radius: float, phase: float, power: float,
                    *, count: int = 48, halo: bool = True) -> None:
    """用离散点画外刻度/内刻度，避免 dash 弧在 Braille 上叠成实心环。"""
    for index in range(count):
        angle = math.radians(index * (360.0 / count) + phase * 0.35)
        x = cx + math.cos(angle) * radius
        y = cy + math.sin(angle) * radius
        # line(x,y,x,y) 只写一个像素，不附带 point 的十字光晕。
        canvas.line(x, y, x, y, intensity=0.62 * power,
                    role=PixelRole.PRIMARY)
    if halo:
        canvas.ring(cx, cy, radius, intensity=0.20 * power,
                    width=0.75, role=PixelRole.STRUCTURE)


def draw_neon(canvas: BrailleCanvas, geo: ReactorGeo,
              elapsed: float, power: float) -> None:
    """绘制一帧 Neon Reactor：主层级环、品红定位弧、倒三角核心与卫星。

    设计取舍：SVG 的九层环在 44–80px 的 Braille 画布上会互相吞掉，
    因此终端保留外刻度 / A 环（青段+亮青高亮+品红弧）/ B / 内刻度六条主层级，
    并扩大径向间距；内部分段环（r=47）在核心清空后补画。九层规格仍由
    ``agent/reactor_spec.py`` 统一维护，Qt 托盘继续用全量。
    """
    canvas.clear()
    cx, cy = geo.cx, geo.cy
    size = float(geo.w)
    spin = elapsed * _NEON_SPEED_FACTOR
    compact = size < 60.0

    # 极小画布也保留 A 环品红主强调；常规画布再补高亮弧、B 环与内刻度。
    layers = _NEON_LAYERS_COMPACT if compact else _NEON_LAYERS
    for radius_ratio, spec in layers:
        if power <= 0.04:
            continue
        radius = size * radius_ratio
        intensity = spec.alpha / 255.0 * power
        phase = spec.speed * spin
        if spec.role == "tick":
            inner_tick = spec is RING_SPECS[7]
            _draw_tick_ring(
                canvas, cx, cy, radius, phase, power,
                count=20 if inner_tick else 48,
                halo=not inner_tick,
            )
            continue
        segments = dash_segments(spec.dash, phase)
        # 单像素暗底勾出环的轮廓，亮弧只负责层次；不叠粗暗层。
        # 弧宽由 arc() 的 width>0 自动补 r±1（3px ≈ 半径 13%，与 SVG 的 14.3% 相当），
        # 实测再加偏移弧只多 1 个墨迹单元，属无效代码，故不额外加厚。
        canvas.ring(cx, cy, radius, intensity=0.14 * power,
                    width=0.5, role=PixelRole.STRUCTURE)
        canvas.arc_segments(
            cx, cy, radius, segments,
            intensity=intensity, width=0.5,
            role=_role_for(spec.role),
        )

    # 2) 外刻度环的四段品红定位弧：只保留细点/短线，不参与主环厚度。
    accent_segments = dash_segments(_TERMINAL_ACCENT_DASH, OUTER_ACCENT_OFFSET)
    pulse = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(elapsed * 2 * math.pi * 0.4))
    canvas.arc_segments(
        cx, cy, size * 0.42, accent_segments,
        intensity=pulse * power, width=0.5,
        role=PixelRole.ACCENT,
    )

    # 3) 核心区域先清空：否则内环与 A 环会从三角内部透出来，中心仍是实心。
    triangle_scale = size * (0.16 if compact else 0.135) / 30.0
    core_clear = size * (0.18 if compact else 0.145)
    if power > 0.25:
        if not compact:
            # 大画布保留一圈极淡的径向辉光，不压三角。
            canvas.radial_glow(
                cx, cy, size * 0.22, intensity=0.16 * power,
                role=PixelRole.PRIMARY,
                layers=((1.0, 0.20), (0.68, 0.26), (0.38, 0.34)),
            )
        canvas.erase_disc(cx, cy, core_clear)
        if not compact:
            # 内部分段环（SVG r=47）：贴核心那圈，填核心外围的空档。
            # 必须在 erase_disc 之后画，否则会被清空区域擦掉。
            inner_spec = RING_SPECS[8]
            inner_segments = dash_segments(inner_spec.dash, inner_spec.speed * spin)
            canvas.arc_segments(
                cx, cy, size * _INNER_SEG_RATIO, inner_segments,
                intensity=inner_spec.alpha / 255.0 * power,
                width=_INNER_SEG_WIDTH,
                role=PixelRole.PRIMARY,
            )
        outer = [
            (cx + x * triangle_scale, cy + y * triangle_scale)
            for x, y in CORE_OUTER_TRIANGLE
        ]
        inner = [
            (cx + x * triangle_scale, cy + y * triangle_scale)
            for x, y in CORE_INNER_TRIANGLE
        ]
        # 三角整块填充 + 亮描边 + 最亮内芯：SVG 侧是"亮描边 + 渐变填充"，
        # 终端若只描边会显得粒子稀疏（2026-12-13 用户反馈），故把外三角也填上。
        canvas.polygon(outer, intensity=(0.42 if compact else 0.52) * power,
                       role=PixelRole.PRIMARY, fill=True)
        canvas.polygon(outer, intensity=1.0 * power,
                       role=PixelRole.HIGHLIGHT)
        canvas.polygon(inner, intensity=(0.80 if compact else 1.0) * power,
                       role=PixelRole.HIGHLIGHT, fill=True)

    # 4) 三颗轨道卫星：显式放在主环外侧/环上，强调旋转方向。
    for radius, speed, dot_size, accent in SATELLITES:
        angle = math.radians(speed * spin)
        point = (
            cx + radius * size * math.cos(angle),
            cy + radius * size * math.sin(angle),
        )
        canvas.point(
            point[0], point[1],
            intensity=0.95 if not compact else 0.80,
            role=PixelRole.ACCENT if accent else PixelRole.HIGHLIGHT,
        )
        if not compact:
            canvas.disc(point[0], point[1], max(1.0, size * dot_size),
                        intensity=0.20, role=PixelRole.PRIMARY)

    # 5) 大画布才加低调氛围点；小画布保持干净，避免再次变成噪点团。
    if not compact and power > 0.82:
        for raw_x, raw_y in ((-300.0, -180.0), (300.0, 170.0)):
            x, y = _pt(cx, cy, raw_x, raw_y, size)
            canvas.point(x, y, intensity=0.20, role=PixelRole.DIM)



def draw_reactor(canvas: BrailleCanvas, geo: ReactorGeo,
                 elapsed: float, power: float, theme: Any = None) -> None:
    """按主题分派绘制；未知主题回退经典渲染。"""
    if getattr(theme, "name", "jarvis") == "neon":
        draw_neon(canvas, geo, elapsed, power)
    else:
        draw_classic(canvas, geo, elapsed, power)


__all__ = ["draw_classic", "draw_neon", "draw_reactor"]
