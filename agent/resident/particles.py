"""反应炉粒子的纯模型（不依赖 Qt，可单测）。

三层粒子环 + 中心核的动画状态；`step(dt, level, state)` 只做数值演进，
真正绘制在 `window.ReactorWindow.paintEvent` 里。这样：
- 单测不需要 QApplication（CI 无 GUI 也能跑）；
- 绘制代码集中在一个文件，调视觉效果时不用碰模型。

半径用「相对窗口边长的比例」表示，与 DPI/窗口尺寸解耦。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import math
from dataclasses import dataclass

TAU = math.tau

#: 双主题色板（与托盘图标、气泡同一套颜色）
THEME_COLORS: dict[str, tuple[int, int, int]] = {
    "jarvis": (79, 195, 247),   # 淡电光蓝
    "friday": (105, 240, 174),  # 淡荧光绿
}


#: 思考态横向电磁波：三条错相位的正弦波，沿窗口横向传播
_WAVE_BANDS = 3
_WAVE_SAMPLES = 72
_WAVE_FREQUENCY = 2.6
_WAVE_AMPLITUDE = 0.11


@dataclass
class Particle:
    """单个粒子：角度决定位置，速度决定公转，phase 给半径加个体差异。"""

    angle: float
    base_radius: float   # 相对半径（0~0.5）
    speed: float         # rad/s（正=逆时针，负=顺时针）
    size: float          # 直径（px，按 360 基准）
    phase: float         # 个体相位（0~TAU），让扩散不同步
    #: 每帧计算出的实际半径（含电平外扩），供绘制读
    radius: float = 0.0


#: 三层环：(数量, 基础相对半径, 公转速度 rad/s, 粒子直径基准)
#: 2026-12-02 二次调优：粒子数 110 → 160（用户要求“周边粒子多一点”）
_LAYERS: tuple[tuple[int, float, float, float], ...] = (
    (48, 0.18, 0.55, 2.4),
    (68, 0.28, -0.32, 2.0),
    (44, 0.40, 0.18, 1.8),
)


class ThinkingHold:
    """思考态最短展示时间：推理很快时也至少让电磁波可见一小段时间。"""

    def __init__(self, min_seconds: float = 1.2) -> None:
        self.min_seconds = max(0.0, float(min_seconds))
        self._until = 0.0

    def observe(self, state: str, now: float) -> None:
        """收到状态时调用；进入 thinking 才延长展示窗口。"""
        if state == "thinking":
            self._until = max(self._until, now + self.min_seconds)

    def resolve(self, state: str, now: float) -> str:
        """返回本帧用于绘制的状态。"""
        return "thinking" if now < self._until else state


class ParticleField:
    """一批粒子的状态集（同一主题、同一窗口尺寸）。"""

    def __init__(self, size: int, theme: str = "jarvis") -> None:
        """
        Args:
            size: 窗口边长（px）；粒子基准尺寸按 360 归一。
            theme: ``jarvis`` / ``friday``。
        """
        self.size = max(120, int(size))
        self.theme = theme if theme in THEME_COLORS else "jarvis"
        self._scale = self.size / 360.0
        self.particles: list[Particle] = []
        rng = 12_345  # 固定种子：同尺寸同主题每次生成一致，便于对比调参
        for count, radius, speed, psize in _LAYERS:
            for i in range(count):
                rng = (1103515245 * rng + 12345) % (2**31)
                jitter = (rng % 1000) / 1000.0 - 0.5
                self.particles.append(
                    Particle(
                        angle=(i / count) * TAU + jitter * 0.15,
                        base_radius=radius + jitter * 0.02,
                        speed=speed * (0.9 + 0.2 * ((rng >> 8) % 100) / 100.0),
                        size=max(1.0, psize * self._scale),
                        phase=jitter * TAU,
                    )
                )
        #: 中心核呼吸相位（随电平放大）
        self.core_phase = 0.0
        #: 思考态横向电磁波相位（沿 x 方向传播）
        self.wave_phase = 0.0
        #: 从核心向外扩散的声波环（相对半径列表）；电平足够大时才生成
        self.ripples: list[float] = []
        self._ripple_cd = 0.0

    # ---- 主题 ----

    @property
    def color(self) -> tuple[int, int, int]:
        """当前主题色（RGB）。"""
        return THEME_COLORS[self.theme]

    def set_theme(self, theme: str) -> None:
        """切主题（jarvis ↔ friday），未知值回退 jarvis。"""
        self.theme = theme if theme in THEME_COLORS else "jarvis"

    # ---- 演进 ----

    def _wave_y(self, x: float, band: int) -> float:
        """思考态电磁波在归一化坐标中的 y 值。"""
        envelope = 0.55 + 0.45 * math.sin(x * math.pi)
        phase = self.wave_phase + band * 1.3
        return 0.5 + _WAVE_AMPLITUDE * envelope * math.sin(
            x * TAU * _WAVE_FREQUENCY - phase
        )

    def wave_path(self, band: int) -> list[tuple[float, float]]:
        """一条电磁波的归一化折线点（供窗口绘制连续波形）。"""
        return [
            (i / (_WAVE_SAMPLES - 1), self._wave_y(i / (_WAVE_SAMPLES - 1), band))
            for i in range(_WAVE_SAMPLES)
        ]

    def wave_points(self) -> list[tuple[float, float, float]]:
        """把现有粒子映射到三条横向电磁波上，返回 (x, y, size)。"""
        total = len(self.particles)
        return [
            (
                (i + 0.5) / total,
                self._wave_y((i + 0.5) / total, i % _WAVE_BANDS),
                p.size,
            )
            for i, p in enumerate(self.particles)
        ]

    def step(self, dt: float, level: float, state: str) -> None:
        """推进一帧。

        Args:
            dt: 帧间隔（秒），外部已钳制上限（防长时间挂起后跳帧）。
            level: 当前音频电平 0.0~1.0（已平滑、已做视觉增益）。
            state: 语音状态（listening/thinking/speaking/...）。
        """
        level = min(1.0, max(0.0, level))
        # 思考态：不再画同心圆环，改由窗口把粒子铺到横向电磁波上。
        if state == "thinking":
            self.wave_phase = (self.wave_phase + dt * 4.8) % TAU
            self.core_phase = (self.core_phase + dt * 3.2) % TAU
            self.ripples.clear()
            for p in self.particles:
                p.radius = p.base_radius
            return
        # 说话时整体转得更快：音量越大环转得越快，单独加外扩不够“活”
        speed_scale = 1.0 + level * 0.9
        # 电平外扩：幅度放大到峰值 0.285 相对半径（360px 下约 100px）
        expand = 0.025 + level * 0.26
        self.core_phase = (self.core_phase + dt * 1.6) % TAU

        for p in self.particles:
            p.angle = (p.angle + p.speed * speed_scale * dt) % TAU
            # 个体相位让同一环的粒子扩散不同步，看起来像波而不是同心圆
            wobble = 0.5 + 0.5 * math.sin(self.core_phase * 1.7 + p.phase)
            p.radius = max(0.02, p.base_radius + expand * wobble)

        # 声波环：电平超过阈值时每隔一小段时间从核心发一圈，向外扩散并衰减
        self._ripple_cd = max(0.0, self._ripple_cd - dt)
        if level > 0.08 and self._ripple_cd <= 0.0:
            self.ripples.append(0.10)
            self._ripple_cd = 0.08
        for i in range(len(self.ripples) - 1, -1, -1):
            self.ripples[i] += dt * (0.35 + level * 0.35)
            if self.ripples[i] > 0.52:
                self.ripples.pop(i)

    def core_radius(self, level: float) -> float:
        """中心核当前半径（px）：基础 + 电平脉动（0.07→0.135，接近一倍）。"""
        return self.size * (0.07 + 0.065 * min(1.0, max(0.0, level)))
