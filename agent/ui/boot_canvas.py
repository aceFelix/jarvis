"""启动反应炉的 Braille 画布与几何。

从 ``boot_animation.py`` 拆出（2026-12-13）：主题渲染需要新增角色色、
dash 弧段、线段、多边形与径向辉光，继续堆在编排文件里会越过 900 行门禁。
本模块只负责像素、图元与 Braille 渲染，不读终端尺寸、不创建 Rich Live。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

# ---- 盲文像素映射 ----
# 盲文字符 U+2800..U+28FF，每个字符是 2 列 × 4 行的点阵。
_DOT_BITS = (
    (0x01, 0x02, 0x04, 0x08),  # dx=0（左列）
    (0x10, 0x20, 0x40, 0x80),  # dx=1（右列）
)
_BRAILLE_BASE = 0x2800


class PixelRole(IntEnum):
    """一个像素的语义角色；数值越大，在同一个 Braille 单元里优先级越高。"""

    DIM = 0
    STRUCTURE = 1
    PRIMARY = 2
    HIGHLIGHT = 3
    ACCENT = 4


# ---- JARVIS 经典蓝色光谱（从暗到亮）----
def classic_color_for(intensity: float) -> str:
    """按亮度映射到现有 JARVIS 蓝色谱，保持默认主题零回归。"""
    if intensity >= 0.85:
        return "#bfe8ff"  # 近白青 —— 核心高光
    if intensity >= 0.65:
        return "#5bc8ff"  # 亮青蓝
    if intensity >= 0.45:
        return "#2f8fe0"  # 蓝
    if intensity >= 0.28:
        return "#1c5a96"  # 深蓝
    return "#133352"  # 深海蓝


def _role_color(theme: Any, role: PixelRole, intensity: float) -> str:
    """把角色与亮度映射为该主题的十六进制颜色。"""
    if theme is None or getattr(theme, "name", "jarvis") == "jarvis":
        # 经典主题的角色也走同一亮度谱；现有启动动画没有任何角色标记，
        # 因此输出与拆分前完全一致。作者：aceFelix
        return classic_color_for(intensity)
    if role == PixelRole.ACCENT:
        return theme.accent
    if role == PixelRole.HIGHLIGHT:
        return theme.primary_bright
    if role == PixelRole.STRUCTURE:
        return theme.structure
    if role == PixelRole.DIM:
        return theme.dim
    if intensity >= 0.82:
        return theme.primary_bright
    if intensity >= 0.58:
        return theme.primary_soft
    if intensity >= 0.30:
        return theme.primary
    return theme.primary_dim


class BrailleCanvas:
    """2D 像素画布，渲染成盲文字符。

    每个像素同时记录亮度与角色。Braille 字符本身只能有一个前景色，因此
    2×4 单元取最高优先级角色，再按该单元的亮度选择该角色的色阶。
    """

    __slots__ = ("_buf", "_roles", "h", "w")

    def __init__(self, width_px: int, height_px: int) -> None:
        self.w = width_px
        self.h = height_px
        self._buf: list[list[float]] = [[0.0] * width_px for _ in range(height_px)]
        self._roles: list[list[int]] = [
            [int(PixelRole.DIM)] * width_px for _ in range(height_px)
        ]

    def clear(self) -> None:
        for row in self._buf:
            for index in range(len(row)):
                row[index] = 0.0
        for row in self._roles:
            for index in range(len(row)):
                row[index] = int(PixelRole.DIM)

    def _set(self, x: int, y: int, value: float, role: PixelRole = PixelRole.PRIMARY) -> None:
        if not (0 <= x < self.w and 0 <= y < self.h):
            return
        old_role = self._roles[y][x]
        new_role = int(role)
        if new_role > old_role:
            self._roles[y][x] = new_role
            self._buf[y][x] = value
        elif new_role == old_role and value > self._buf[y][x]:
            self._buf[y][x] = value

    def _add(self, x: int, y: int, value: float, role: PixelRole = PixelRole.PRIMARY) -> None:
        if not (0 <= x < self.w and 0 <= y < self.h):
            return
        new_role = int(role)
        if new_role > self._roles[y][x]:
            self._roles[y][x] = new_role
            self._buf[y][x] = value
        elif new_role == self._roles[y][x]:
            self._buf[y][x] = min(1.0, self._buf[y][x] + value)

    # ---- 图元 ----

    def ring(self, cx: float, cy: float, r: float, intensity: float = 1.0,
             width: float = 1.0, step: float = 1.0,
             role: PixelRole = PixelRole.PRIMARY) -> None:
        """圆环（环形带），逐像素填充，无间隙。step>1 时跳步加速大画布。"""
        ri = r - width
        ro = r + width
        x0, x1 = int(cx - ro - 1), int(cx + ro + 2)
        y0, y1 = int(cy - ro - 1), int(cy + ro + 2)
        st = max(1.0, step)
        for y in range(y0, y1):
            ey = float(y)
            for x in range(x0, x1, int(st)):
                d = math.hypot(x - cx, ey - cy)
                if ri <= d <= ro:
                    edge = 1.0 - abs(d - r) / (width + 0.001) * 0.4
                    self._set(x, y, intensity * max(0.4, edge), role)

    def arc(self, cx: float, cy: float, r: float, a0: float, a1: float,
            intensity: float = 1.0, width: float = 1.0,
            role: PixelRole = PixelRole.PRIMARY) -> None:
        """一段圆弧（角度单位为弧度）。"""
        span = a1 - a0
        steps = max(8, int(abs(span) * r * 2.0))
        for i in range(steps + 1):
            a = a0 + span * i / steps
            ca, sa = math.cos(a), math.sin(a)
            self._set(round(cx + r * ca), round(cy + r * sa), intensity, role)
            if width > 0:
                self._set(round(cx + (r - 1) * ca), round(cy + (r - 1) * sa),
                          intensity * 0.6, role)
                self._set(round(cx + (r + 1) * ca), round(cy + (r + 1) * sa),
                          intensity * 0.6, role)

    def arc_segments(self, cx: float, cy: float, r: float,
                     segments: list[tuple[float, float]], intensity: float = 1.0,
                     width: float = 1.0,
                     role: PixelRole = PixelRole.PRIMARY) -> None:
        """按 ``(起始角, 跨度)``（度）绘制多段弧；SVG dash 直接可用。"""
        for start, span in segments:
            if span <= 0:
                continue
            self.arc(
                cx, cy, r,
                math.radians(start), math.radians(start + span),
                intensity=intensity, width=width, role=role,
            )

    def line(self, x0: float, y0: float, x1: float, y1: float,
             intensity: float = 1.0,
             role: PixelRole = PixelRole.PRIMARY) -> None:
        """直线段（Bresenham 采样），用于标题下的短下划线与核心描边。"""
        dx, dy = x1 - x0, y1 - y0
        steps = max(1, int(max(abs(dx), abs(dy)) * 2))
        for i in range(steps + 1):
            t = i / steps
            self._set(round(x0 + dx * t), round(y0 + dy * t), intensity, role)

    def polygon(self, points: list[tuple[float, float]], intensity: float = 1.0,
                role: PixelRole = PixelRole.PRIMARY, fill: bool = False) -> None:
        """多边形描边或填充；启动动画只用于倒三角核心。"""
        if not points:
            return
        for index, (x, y) in enumerate(points):
            nx, ny = points[(index + 1) % len(points)]
            self.line(x, y, nx, ny, intensity, role)
        if not fill:
            return
        min_x = int(min(x for x, _ in points))
        max_x = int(max(x for x, _ in points))
        min_y = int(min(y for _, y in points))
        max_y = int(max(y for _, y in points))
        for y in range(min_y, max_y + 1):
            for x in range(min_x, max_x + 1):
                if _point_in_polygon(x, y, points):
                    self._set(x, y, intensity, role)

    def disc(self, cx: float, cy: float, r: float, intensity: float = 1.0,
             glow: bool = True, role: PixelRole = PixelRole.PRIMARY) -> None:
        """实心圆，带径向衰减发光。"""
        if r <= 0:
            self._set(round(cx), round(cy), intensity, role)
            return
        x0, x1 = int(cx - r - 1), int(cx + r + 2)
        y0, y1 = int(cy - r - 1), int(cy + r + 2)
        for y in range(y0, y1):
            ey = float(y)
            for x in range(x0, x1):
                d = math.hypot(x - cx, ey - cy)
                if d <= r:
                    falloff = (1.0 - (d / r) * 0.35) if glow else 1.0
                    self._set(x, y, intensity * falloff, role)

    def erase_disc(self, cx: float, cy: float, r: float) -> None:
        """清空一个圆形区域，供核心三角覆盖前切断底层环线。

        Braille 的 ``_set`` 只升不降；如果没有显式清空，密集环线会从三角
        内部透出来，终端小画布上看起来就是一坨实心色块。
        """
        x0, x1 = int(cx - r - 1), int(cx + r + 2)
        y0, y1 = int(cy - r - 1), int(cy + r + 2)
        for y in range(y0, y1):
            for x in range(x0, x1):
                if math.hypot(x - cx, y - cy) <= r and 0 <= x < self.w and 0 <= y < self.h:
                    self._buf[y][x] = 0.0
                    self._roles[y][x] = int(PixelRole.DIM)

    def radial_glow(self, cx: float, cy: float, radius: float,
                    intensity: float = 1.0,
                    role: PixelRole = PixelRole.PRIMARY,
                    layers: tuple[tuple[float, float], ...] = (
                        (1.0, 0.20), (0.78, 0.28), (0.56, 0.42), (0.34, 0.62),
                    )) -> None:
        """用多层圆盘模拟径向辉光；终端没有高斯模糊。"""
        for scale, alpha in layers:
            self.disc(cx, cy, max(0.5, radius * scale),
                      intensity * alpha, glow=True, role=role)

    def point(self, cx: float, cy: float, intensity: float = 1.0,
              role: PixelRole = PixelRole.PRIMARY) -> None:
        """亮点 + 十字/对角光晕。"""
        ix, iy = round(cx), round(cy)
        self._set(ix, iy, intensity, role)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            self._add(ix + dx, iy + dy, intensity * 0.45, role)
        for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            self._add(ix + dx, iy + dy, intensity * 0.2, role)

    # ---- 渲染 ----

    def render(self, theme: Any = None) -> Any:
        """渲染成带逐字配色的 Rich Text。

        Args:
            theme: ``CliTheme`` 或 None；None 使用经典 jarvis 蓝色谱，
                保证既有测试与默认启动输出不变。
        """
        from rich.text import Text

        text = Text(no_wrap=True)
        cols = (self.w + 1) // 2
        rows = (self.h + 3) // 4
        for gr in range(rows):
            for gc in range(cols):
                bits = 0
                vmax = 0.0
                vsum = 0.0
                non = 0
                role = PixelRole.DIM
                for dx in (0, 1):
                    for dy in (0, 1, 2, 3):
                        px = gc * 2 + dx
                        py = gr * 4 + dy
                        if 0 <= px < self.w and 0 <= py < self.h:
                            v = self._buf[py][px]
                            if v > 0.15:
                                bits |= _DOT_BITS[dx][dy]
                                vsum += v
                                vmax = max(vmax, v)
                                pixel_role = PixelRole(self._roles[py][px])
                                role = max(role, pixel_role)
                                non += 1
                if bits == 0:
                    text.append(" ")
                else:
                    ch = chr(_BRAILLE_BASE + bits)
                    avg = vsum / non if non else 0.0
                    inten = vmax * 0.6 + avg * 0.4
                    text.append(ch, style=_role_color(theme, role, inten))
            if gr < rows - 1:
                text.append("\n")
        return text


def _point_in_polygon(x: float, y: float, points: list[tuple[float, float]]) -> bool:
    """射线法判断点是否在多边形内；核心三角填充用。"""
    inside = False
    j = len(points) - 1
    for i, (xi, yi) in enumerate(points):
        xj, yj = points[j]
        if ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi
        ):
            inside = not inside
        j = i
    return inside


# ---- 反应炉几何参数 ----
@dataclass(frozen=True)
class ReactorGeo:
    """缩放后的反应炉几何参数（基于基准 56px 画布线性缩放）。"""

    w: int
    h: int
    cx: float
    cy: float
    r_out: float
    r_coil: float
    r_in: float
    r_core: float
    r_part: float
    step: float


# 基准几何（56px 画布）
_BASE_W = 56
_BASE_R_OUT = 23.0
_BASE_R_COIL = 18.0
_BASE_R_IN = 12.0
_BASE_R_CORE = 5.5
_BASE_R_PART = 26.0
#: 反应炉只吃可用高度的比例；剩余留给命令行输入区。
_CANVAS_RATIO = 0.72


def calc_geo(cons_width: int, cons_height: int, *,
             reserve_rows: int = 11, canvas_ratio: float = _CANVAS_RATIO) -> ReactorGeo | None:
    """根据终端尺寸计算最佳盲文画布大小和反应炉几何。

    盲文每字符=2列×4行像素；默认底部预留约 11 行给标题/信息文本行。
    Neon 主题会传入更小的 reserve_rows 与更大的 canvas_ratio，以换到
    足以分辨多圈层的像素尺寸；经典主题保持原参数，避免行为回归。
    返回 None 表示终端太小不适合播放动画。
    """
    if cons_width < 34 or cons_height < 26:
        return None
    avail_rows = cons_height - reserve_rows
    if avail_rows < 10:
        return None
    px_w = cons_width * 2
    px_h = avail_rows * 4
    side = min(px_w, px_h) * canvas_ratio
    side = max(44, min(128, int(side)))
    scale = side / _BASE_W
    step = max(1.0, scale / 2.0)
    return ReactorGeo(
        w=side,
        h=side,
        cx=(side - 1) / 2.0,
        cy=(side - 1) / 2.0,
        r_out=_BASE_R_OUT * scale,
        r_coil=_BASE_R_COIL * scale,
        r_in=_BASE_R_IN * scale,
        r_core=_BASE_R_CORE * scale,
        r_part=_BASE_R_PART * scale,
        step=step,
    )


__all__ = [
    "BrailleCanvas",
    "PixelRole",
    "ReactorGeo",
    "calc_geo",
    "classic_color_for",
]
