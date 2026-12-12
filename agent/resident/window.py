"""反应炉窗口：透明置顶、点击穿透、静默自隐。

支持两种视觉：``reactor``（SVG 风格机械环 + 三角核心）与 ``particles``
（三层粒子 + 声波环）。窗口层只负责状态、电平平滑和帧循环，具体绘制分别
委托给 ``reactor_paint`` 和本文件的粒子绘制分支。

三个硬约束（对应本仓透明窗口的 CPU 事故）：
- 固定小窗口（`[resident] particle_size`，默认 360，上限 480），不做全屏；
- 帧率上限 30（`particle_fps`），隐藏时**停表**（不空转）；
- 不用模糊/阴影特效，只用 QPainter 画椭圆与径向渐变。

交互约束：
- `WindowTransparentForInput`：鼠标完全穿透，用户感觉不到它存在；
- `WA_ShowWithoutActivating`：弹出不抢焦点；
- `Tool`：不占任务栏、不参与 Alt+Tab。

状态由托盘信号（QueuedConnection）驱动：listening/thinking/speaking 显示，
standby 静默 `idle_hide_seconds` 后隐藏，idle/exited 立即隐藏。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import math
import time
from typing import Any

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from agent.audio import level_hub
from agent.resident.particles import ParticleField, ThinkingHold
from agent.resident.reactor import ReactorField
from agent.resident.reactor_paint import paint_reactor

#: 需要显示窗口的状态（对话中的各阶段）
_VISIBLE_STATES = frozenset(
    {"listening", "thinking", "speaking", "dialog", "connecting", "启动中"}
)
#: 立即隐藏的状态
_HIDDEN_STATES = frozenset({"idle", "exited", "已停止", "已结束"})

#: 平滑系数（电平上升/下降的跟随速度，1/s；越高越跟手）
_SMOOTH_RATE = 16.0
#: 视觉增益：真实 RMS（说话常在 0.05~0.2）直接驱动几乎看不出波动，
#: 乘这个系数后再封顶 1.0，让正常说话就能把粒子推到明显外扩。
#: 2026-12-02 二次调优：2.5 → 3.5（用户反馈还要更强）。
_LEVEL_GAIN = 3.5


class ReactorWindow(QWidget):
    """屏幕居中的反应炉粒子层（无边框、透明、点击穿透）。"""

    def __init__(self, settings: Any, log: Any) -> None:
        """
        Args:
            settings: 全局配置（读 particle_size / particle_fps / theme /
                idle_hide_seconds）。
            log: 常驻 Logger。
        """
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._settings = settings
        self._log = log

        size = int(getattr(settings, "resident_particle_size", 360) or 360)
        size = max(120, min(480, size))
        fps = int(getattr(settings, "resident_particle_fps", 30) or 30)
        fps = max(10, min(30, fps))
        self.setFixedSize(size, size)
        theme = str(getattr(settings, "resident_particle_theme", "jarvis") or "jarvis")
        self._theme = theme
        style = str(getattr(settings, "resident_particle_style", "reactor") or "reactor")
        self._style = style if style in {"reactor", "particles"} else "particles"
        self._field: ParticleField | None = None
        self._reactor: ReactorField | None = None
        self._activate_style(self._style, size, theme)

        self._timer = QTimer(self)
        self._timer.setInterval(max(16, int(1000 / fps)))
        self._timer.timeout.connect(self._tick)

        self._level = 0.0
        self._mode = "idle"
        self._state = "idle"
        self._display_state = "idle"
        self._thinking_hold = ThinkingHold()
        self._idle_since: float | None = None
        self._last_tick = time.monotonic()
        self.hide()

    def _activate_style(self, style: str, size: int, theme: str) -> None:
        """按配置创建活动模型；未知风格与绘制异常都回退到现有粒子模式。"""
        self._style = style if style in {"reactor", "particles"} else "particles"
        self._field = None
        self._reactor = None
        if self._style == "reactor":
            self._reactor = ReactorField(size, theme)
        else:
            self._field = ParticleField(size, theme)

    # ---- 状态驱动（Qt 主线程，经 QueuedConnection 进入）----

    def set_state(self, mode: str, state: str) -> None:
        """按语音状态显隐窗口并切换主题色。"""
        self._mode = mode
        self._state = state
        self._thinking_hold.observe(state, time.monotonic())
        theme = "friday" if mode == "friday" else "jarvis"
        if mode == "idle":
            theme = str(getattr(self._settings, "resident_particle_theme", "jarvis") or "jarvis")
        self._theme = theme
        if self._reactor is not None:
            self._reactor.set_theme(theme)
        elif self._field is not None:
            self._field.set_theme(theme)

        if state in _VISIBLE_STATES:
            self._idle_since = None
            self._show_center()
        elif state == "standby":
            # 待机不立刻藏：记下时间点，由 _tick 按 idle_hide_seconds 藏
            if self._idle_since is None:
                self._idle_since = time.monotonic()
        elif state in _HIDDEN_STATES or mode == "idle":
            self._hide_now()

    def _show_center(self) -> None:
        """显示到主屏工作区正中（每轮唤醒重新居中，防分辨率变化偏位）。"""
        screen = self.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.move(
                avail.center().x() - self.width() // 2,
                avail.center().y() - self.height() // 2,
            )
        if not self.isVisible():
            self._last_tick = time.monotonic()
            self.show()
        if not self._timer.isActive():
            self._timer.start()
        self.raise_()

    def _hide_now(self) -> None:
        """隐藏并停表（隐藏即零 CPU）。"""
        self._timer.stop()
        self._idle_since = None
        self.hide()

    # ---- 帧循环 ----

    def _tick(self) -> None:
        """每帧：读电平 → 平滑 → 推进粒子 → 重绘；待机超时则隐藏。"""
        now = time.monotonic()
        dt = min(0.1, max(0.0, now - self._last_tick))
        self._last_tick = now

        idle_hide = float(getattr(self._settings, "resident_idle_hide_seconds", 3.0) or 0.0)
        if self._idle_since is not None and now - self._idle_since >= idle_hide:
            self._hide_now()
            return

        target = level_hub.latest()
        # 视觉增益后再平滑：先说 0.05 的音量也能推动粒子显出波纹
        target = min(1.0, target * _LEVEL_GAIN)
        self._level += (target - self._level) * min(1.0, dt * _SMOOTH_RATE)
        self._display_state = self._thinking_hold.resolve(self._state, now)
        if self._reactor is not None:
            self._reactor.step(dt, self._level, self._display_state)
        elif self._field is not None:
            self._field.step(dt, self._level, self._display_state)
        self.update()

    def closeEvent(self, event) -> None:
        """关闭时确保定时器停止。"""
        self._timer.stop()
        super().closeEvent(event)

    # ---- 绘制 ----

    def _paint_thinking_wave(self, painter: QPainter, w: int, r: int, g: int, b: int) -> None:
        """思考态：三条横向电磁波 + 沿波分布的粒子，替代同心圆环。"""
        height = self.height()
        for band in range(3):
            path = QPainterPath()
            for index, (x, y) in enumerate(self._field.wave_path(band)):
                point = QPointF(x * w, y * height)
                if index == 0:
                    path.moveTo(point)
                else:
                    path.lineTo(point)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(r, g, b, 70), max(2.0, w * 0.012)))
            painter.drawPath(path)
            painter.setPen(QPen(QColor(r, g, b, 215), max(1.0, w * 0.004)))
            painter.drawPath(path)

        painter.setPen(Qt.PenStyle.NoPen)
        for x, y, size in self._field.wave_points():
            painter.setBrush(QColor(r, g, b, 190))
            painter.drawEllipse(QPointF(x * w, y * height), size / 2.0, size / 2.0)

    def paintEvent(self, event) -> None:
        """画光晕 + 三层粒子 + 中心核（无模糊/阴影，小面积逐帧绘制）。"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._reactor is not None:
            try:
                paint_reactor(
                    painter,
                    self._reactor,
                    self.width(),
                    self.height(),
                    self._level,
                    self._display_state,
                )
            except Exception as exc:  # noqa: BLE001 - 绘制层必须兜底，不能让常驻窗口崩溃
                self._log.error("reactor 绘制失败，回退 particles：%s", exc)
                self._activate_style("particles", self.width(), self._theme)
            else:
                painter.end()
                return
        if self._field is None:
            self._activate_style("particles", self.width(), self._theme)
        w = self.width()
        cx = w / 2.0
        cy = self.height() / 2.0
        r, g, b = self._field.color

        # 三层光晕：透明度很低，负责「反应炉在发光」的底；音量越大光晕越大越亮
        painter.setPen(Qt.PenStyle.NoPen)
        level = self._level
        for scale, alpha in ((0.46, 24), (0.34, 38), (0.22, 58)):
            radius = w * scale * (1.0 + level * 0.12)
            grad = QRadialGradient(QPointF(cx, cy), radius)
            grad.setColorAt(0.0, QColor(r, g, b, min(180, int(alpha + level * 60))))
            grad.setColorAt(1.0, QColor(r, g, b, 0))
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(cx, cy), radius, radius)

        if self._display_state == "thinking":
            self._paint_thinking_wave(painter, w, r, g, b)
        else:
            # 声波环：从核心向外扩散的圆环（电平足够大时才生成），衰减式描边
            for ripple in self._field.ripples:
                fade = max(0.0, 1.0 - ripple / 0.52)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(r, g, b, int(160 * fade)), max(1.0, w * 0.004)))
                painter.drawEllipse(QPointF(cx, cy), ripple * w, ripple * w)
            painter.setPen(Qt.PenStyle.NoPen)

            # 粒子环：半径与亮度/尺寸随电平（_level 已平滑且做了增益）
            for p in self._field.particles:
                px = cx + math.cos(p.angle) * p.radius * w
                py = cy + math.sin(p.angle) * p.radius * w
                size = p.size * (0.6 + level * 2.2)
                alpha = int(85 + 170 * level)
                painter.setBrush(QColor(r, g, b, min(255, alpha)))
                painter.drawEllipse(QPointF(px, py), size / 2.0, size / 2.0)

        # 中心核：白心 → 主题色 → 透明的径向渐变
        core = self._field.core_radius(level)
        grad = QRadialGradient(QPointF(cx, cy), core * 2.2)
        grad.setColorAt(0.0, QColor(238, 250, 255, 240))
        grad.setColorAt(0.35, QColor(r, g, b, 205))
        grad.setColorAt(1.0, QColor(r, g, b, 0))
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(cx, cy), core * 2.2, core * 2.2)
        painter.end()
