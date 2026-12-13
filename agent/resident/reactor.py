"""反应炉动画的纯模型（不依赖 Qt，可 CI 单测）。

模型只负责把 SVG 参考图里的环层、刻度、三角核心和卫星点参数化，并按
``step(dt, level, state)`` 推进角度与电平响应；实际绘制在
``reactor_paint.paint_reactor`` 中完成。这样可以在没有 QApplication 的 Linux
CI 上验证环段归一化、状态映射和语音电平响应。

@author aceFelix
@since 2026-12-12
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from agent.reactor_spec import RING_SPECS, SATELLITES, TAU, RingSpec, dash_segments
from agent.resident.particles import THEME_COLORS

#: 语音粒子上限；360px/30fps 下的性能红线。
_VOICE_MAX_PARTICLES = 150
#: 声波环上限；电平持续满值时也只保留一圈可辨识的波前。
_VOICE_MAX_RIPPLES = 20

@dataclass
class VoiceParticle:
    """说话/聆听时从核心抛出的粒子；坐标仍使用相对半径与角度。"""

    angle: float          # 当前角度（度）
    radius: float         # 当前相对半径
    radial_speed: float   # 相对半径扩张速度（1/s）
    tangential_speed: float  # 角速度（度/秒）
    size: float           # 相对窗口尺寸的直径
    life: float           # 剩余寿命（秒）
    max_life: float       # 总寿命（秒），用于淡出
    accent: bool          # 是否使用品红点缀


# 环层与 dash 规格已抽到 agent/reactor_spec.py：终端启动动画与托盘 Qt
# 绘制共用同一真源；这里保留 re-export，既有 import 路径不变。
# @author aceFelix
# @updated 2026-12-13


class ReactorField:
    """反应炉动画状态：环相位、核心脉动与卫星轨道。"""

    def __init__(self, size: int, theme: str = "jarvis") -> None:
        """初始化固定尺寸的反应炉状态。

        Args:
            size: 窗口边长（px），用于把相对半径换算给绘制层。
            theme: ``jarvis`` / ``friday``，未知值回退 ``jarvis``。
        """
        self.size = max(120, int(size))
        self.theme = theme if theme in THEME_COLORS else "jarvis"
        self._scale = self.size / 360.0
        self.phases = [0.0 for _ in RING_SPECS]
        self.satellite_phases = [0.0 for _ in SATELLITES]
        self.core_phase = 0.0
        self.voice_particles: list[VoiceParticle] = []
        self.ripples: list[float] = []
        self._particle_cd = 0.0
        self._ripple_cd = 0.0
        # 固定种子：同一输入序列的画面节奏稳定，便于测试与调参。
        self._rng = random.Random(20261212)

    @property
    def color(self) -> tuple[int, int, int]:
        """当前主题色（RGB）。"""
        return THEME_COLORS[self.theme]

    def set_theme(self, theme: str) -> None:
        """切换主题，未知值回退 ``jarvis``。"""
        self.theme = theme if theme in THEME_COLORS else "jarvis"

    def step(self, dt: float, level: float, state: str) -> None:
        """推进一帧动画。

        Args:
            dt: 帧间隔（秒），由窗口层钳制。
            level: 已平滑的语音电平，范围 0~1。
            state: 语音状态（listening/thinking/speaking/...）。
        """
        level = min(1.0, max(0.0, level))
        factor = self._state_speed_factor(state, level)
        for index, spec in enumerate(RING_SPECS):
            self.phases[index] = (self.phases[index] + spec.speed * factor * dt) % 360.0
        for index, (_, speed, _, _) in enumerate(SATELLITES):
            self.satellite_phases[index] = (self.satellite_phases[index] + speed * factor * dt) % 360.0
        core_rate = 1.6 + level * 2.5
        if state == "thinking":
            core_rate = 4.6
        elif state == "standby":
            core_rate = 0.8
        self.core_phase = (self.core_phase + core_rate * dt) % TAU
        self._advance_voice(dt, level, state)

    def _advance_voice(self, dt: float, level: float, state: str) -> None:
        """推进声波环与抛射粒子；thinking/standby 只做机械环，不叠语音波。"""
        if state in {"thinking", "standby"}:
            self.voice_particles.clear()
            self.ripples.clear()
            self._particle_cd = 0.0
            self._ripple_cd = 0.0
            return

        self._particle_cd = max(0.0, self._particle_cd - dt)
        self._ripple_cd = max(0.0, self._ripple_cd - dt)
        if state == "speaking":
            particle_threshold = 0.035
            ripple_threshold = 0.070
        else:
            particle_threshold = 0.070
            ripple_threshold = 0.100

        if level >= particle_threshold and self._particle_cd <= 0.0:
            count = 1 + int(level * 2)
            for _ in range(count):
                self._spawn_voice_particle(level, state == "speaking")
            # 电平越高发射越密；说话时比聆听时明显更活跃。
            base_cd = 0.062 if state == "speaking" else 0.105
            self._particle_cd = base_cd * (1.15 - level * 0.55)

        if level >= ripple_threshold and self._ripple_cd <= 0.0:
            self.ripples.append(0.125)
            self._ripple_cd = 0.075 * (1.15 - level * 0.50)

        for index in range(len(self.ripples) - 1, -1, -1):
            self.ripples[index] += dt * (0.24 + level * 0.40)
            if self.ripples[index] >= 0.54:
                self.ripples.pop(index)

        for index in range(len(self.voice_particles) - 1, -1, -1):
            particle = self.voice_particles[index]
            particle.radius += particle.radial_speed * dt * (0.65 + level * 0.85)
            particle.angle = (particle.angle + particle.tangential_speed * dt) % 360.0
            particle.life -= dt
            if particle.life <= 0.0 or particle.radius >= 0.52:
                self.voice_particles.pop(index)
        if len(self.voice_particles) > _VOICE_MAX_PARTICLES:
            del self.voice_particles[: len(self.voice_particles) - _VOICE_MAX_PARTICLES]
        if len(self.ripples) > _VOICE_MAX_RIPPLES:
            del self.ripples[: len(self.ripples) - _VOICE_MAX_RIPPLES]

    def _spawn_voice_particle(self, level: float, speaking: bool) -> None:
        """从核心边缘生成一个外抛粒子；电平越大速度/尺寸越大。"""
        life = self._rng.uniform(0.42, 0.95)
        self.voice_particles.append(
            VoiceParticle(
                angle=self._rng.uniform(0.0, 360.0),
                radius=self._rng.uniform(0.105, 0.135),
                radial_speed=self._rng.uniform(0.17, 0.30) * (1.0 + level * 1.1),
                tangential_speed=self._rng.uniform(-55.0, 55.0) * (0.6 + level),
                size=self._rng.uniform(0.004, 0.011) * (1.0 + level * 0.7),
                life=life,
                max_life=life,
                accent=speaking and self._rng.random() < 0.22,
            )
        )

    @staticmethod
    def _state_speed_factor(state: str, level: float) -> float:
        """按状态与电平给所有环层一个统一转速倍率。"""
        if state == "thinking":
            return 2.2
        if state == "speaking":
            return 1.0 + level * 2.0
        if state == "listening":
            return 1.0 + level * 1.2
        if state == "standby":
            return 0.6
        return 1.0 + level * 0.6

    def ring_segments(self, index: int) -> list[tuple[float, float]]:
        """返回第 ``index`` 层的可见弧段，已叠加该层旋转相位。"""
        spec = RING_SPECS[index]
        return dash_segments(spec.dash, self.phases[index])

    def ring_scale(self, index: int, level: float, state: str) -> float:
        """返回第 ``index`` 层的半径倍率；thinking/standby 不做音频外扩。"""
        if state in {"thinking", "standby"}:
            return 1.0
        amount = 0.07 if state == "listening" else 0.13
        # 小幅相间脉动：同电平下相邻环不完全同步，避免看起来像刚性放大。
        wobble = 0.010 * math.sin(self.core_phase * 1.7 + index * 1.1)
        return max(0.85, 1.0 + min(1.0, max(0.0, level)) * amount + wobble)

    def core_scale(self, level: float, state: str) -> float:
        """返回三角核心缩放倍率：呼吸 + 语音电平 + thinking 脉动。"""
        level = min(1.0, max(0.0, level))
        breathe = 0.04 * math.sin(self.core_phase)
        if state == "thinking":
            return 1.0 + 0.08 + 0.07 * math.sin(self.core_phase * 1.7)
        if state == "standby":
            return 0.92 + breathe * 0.5
        return 1.0 + breathe + level * 0.38

    def satellite_angle(self, index: int) -> float:
        """返回第 ``index`` 个卫星点的当前角度（度）。"""
        return self.satellite_phases[index] % 360.0

    def ring_alpha(self, index: int, level: float, state: str) -> int:
        """返回第 ``index`` 层的透明度，语音电平只做有限增强。"""
        spec = RING_SPECS[index]
        boost = 0.0 if state in {"thinking", "standby"} else level * 85
        return min(255, int(spec.alpha + boost))

    def particle_positions(
        self,
    ) -> list[tuple[float, float, float, float, bool]]:
        """返回语音粒子的绘制参数。

        Returns:
            ``(角度°, 相对半径, 相对尺寸, 存活比例, 是否品红)``。
        """
        return [
            (
                particle.angle,
                particle.radius,
                particle.size,
                max(0.0, min(1.0, particle.life / particle.max_life)),
                particle.accent,
            )
            for particle in self.voice_particles
        ]

    @property
    def scale(self) -> float:
        """相对 360px 基准的尺寸倍率。"""
        return self._scale


__all__ = [
    "RING_SPECS",
    "SATELLITES",
    "ReactorField",
    "RingSpec",
    "VoiceParticle",
    "dash_segments",
]
