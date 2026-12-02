"""托盘气泡：贴在托盘图标上方的聊天气泡（自定义 QWidget）。

为什么不用 `QSystemTrayIcon.showMessage`
--------------------------------------
系统通知的位置与样式由 Windows 决定（通知中心 / 右下角横幅），做不出
「托盘图标是发送者、小尾巴指向它」的聊天感，也不保证贴着图标出现。
本组件自己画一个无边框、置顶、不占任务栏的透明窗口：

- 位置：托盘图标**正上方居中**，贴边时自动钳制在屏幕内；
- 样式：深色圆角气泡 + 底部小三角尾巴指向图标 + 电光蓝描边；
- 行为：淡入 → 6 秒自动淡出；点一下就关；同时只保留一条（新的顶掉旧的）；
- 不抢焦点：`WA_ShowWithoutActivating`，弹出时不会打断用户打字。

性能约束：窗口面积小（320px 宽），无模糊无阴影，`paintEvent` 只画一次
（不跑逐帧动画，只有透明度动画 150ms/300ms），符合透明窗口的 CPU 红线。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRect,
    Qt,
    QTimer,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

#: 气泡宽度（px）
BUBBLE_W = 320
#: 内边距
PAD = 14
#: 底部尾巴高度（留给三角）
TAIL_H = 10
#: 自动关闭时长（ms）
AUTO_HIDE_MS = 6000
#: 与屏幕/图标边缘的最小间距
EDGE_GAP = 8

#: 电光蓝主题（P2 粒子接主题后可按模式换色）
ACCENT = (79, 195, 247)
BG = (16, 24, 32, 238)
TEXT = (235, 240, 245)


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


class TrayBubble(QWidget):
    """贴在托盘图标上方的聊天气泡（同时只显示一条）。"""

    def __init__(self, anchor_provider: Callable[[], QRect] | None = None) -> None:
        """
        Args:
            anchor_provider: 返回托盘图标全局矩形的回调（``QSystemTrayIcon.geometry``）。
                返回无效矩形时退化为屏幕右下角。
        """
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # 弹出不抢焦点：用户正在打字时不会被打断
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._anchor_provider = anchor_provider
        self._title = "JARVIS"
        self._text = ""
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        # 淡入/淡出用两个独立动画：共用同一个动画时，淡入结束也会触发
        # finished → _on_faded → hide()，导致第二条气泡一闪即隐。
        self._in_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._in_anim.setDuration(150)
        self._in_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._out_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._out_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._out_anim.finished.connect(self._on_faded)

    # ---- 对外入口 ----

    def show_message(self, title: str, text: str) -> None:
        """显示一条气泡：计算尺寸 → 定位 → 淡入 → 计时自动淡出。"""
        self._title = (title or "JARVIS").strip()
        self._text = (text or "").strip()
        if not self._text:
            return
        size = self._measure()
        self.resize(*size)
        self._place()
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._out_anim.stop()
        self._in_anim.stop()
        self._in_anim.setStartValue(0.0)
        self._in_anim.setEndValue(1.0)
        self._in_anim.start()
        self._timer.start(AUTO_HIDE_MS)
        self.update()

    def hide_now(self) -> None:
        """立即隐藏（退出或切模式时用）。"""
        self._timer.stop()
        self._in_anim.stop()
        self._out_anim.stop()
        self.hide()

    # ---- 尺寸与定位 ----

    def _measure(self) -> tuple[int, int]:
        """按文本量算气泡尺寸（宽固定，高自适应，正文换行）。"""
        inner_w = BUBBLE_W - PAD * 2
        body_font = QFont()
        body_font.setPointSize(9)
        metrics = QFontMetrics(body_font)
        rect = metrics.boundingRect(
            QRect(0, 0, inner_w, 10_000),
            int(Qt.TextFlag.TextWordWrap),
            self._text,
        )
        # 标题行 18 + 间距 2 + 正文 + 上下内边距 + 尾巴
        h = PAD + 18 + 2 + rect.height() + PAD + TAIL_H
        return BUBBLE_W, h

    def _place(self) -> None:
        """把气泡放到托盘图标正上方（图标不可用时退右下角）。"""
        screen = self.screen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        anchor: tuple[int, int, int, int] | None = None
        if self._anchor_provider is not None:
            try:
                geo = self._anchor_provider()
                if geo is not None and geo.isValid() and geo.width() > 0:
                    anchor = (geo.x(), geo.y(), geo.width(), geo.height())
            except Exception:  # noqa: BLE001 - 定位失败退右下角，不拦气泡
                anchor = None
        x, y = compute_position(
            (avail.x(), avail.y(), avail.width(), avail.height()),
            anchor, self.width(), self.height(),
        )
        self.move(QPoint(x, y))

    # ---- 绘制 ----

    def paintEvent(self, event) -> None:
        """画圆角气泡 + 底部尾巴 + 标题/正文（一次绘制，无逐帧动画）。"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRect(0, 0, self.width(), self.height() - TAIL_H)

        path = QPainterPath()
        path.addRoundedRect(body, 12, 12)
        tail = QPainterPath()
        cx = self.width() // 2
        tail.moveTo(cx - 9, body.bottom())
        tail.lineTo(cx, self.height() - 1)
        tail.lineTo(cx + 9, body.bottom())
        tail.closeSubpath()

        painter.setPen(QPen(QColor(*ACCENT, 190), 1))
        painter.setBrush(QColor(*BG))
        painter.drawPath(path.united(tail))

        title_font = QFont()
        title_font.setPointSize(9)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(*ACCENT))
        painter.drawText(
            QRect(PAD, PAD - 2, self.width() - PAD * 2, 18),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            self._title,
        )

        body_font = QFont()
        body_font.setPointSize(9)
        painter.setFont(body_font)
        painter.setPen(QColor(*TEXT))
        painter.drawText(
            QRect(PAD, PAD + 20, self.width() - PAD * 2, body.height() - PAD * 2 - 20),
            int(Qt.TextFlag.TextWordWrap),
            self._text,
        )
        painter.end()

    # ---- 交互 ----

    def mousePressEvent(self, event) -> None:
        """点一下即关（不阻塞用户操作）。"""
        self.hide_now()

    # ---- 淡出 ----

    def _fade_out(self) -> None:
        """6 秒到点后淡出并隐藏。"""
        self._in_anim.stop()
        self._out_anim.stop()
        self._out_anim.setDuration(300)
        self._out_anim.setStartValue(self.windowOpacity())
        self._out_anim.setEndValue(0.0)
        self._out_anim.start()

    def _on_faded(self) -> None:
        """淡出结束：隐藏（只挂在淡出动画上，淡入完成不会触发）。"""
        self.hide()
