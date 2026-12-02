"""常驻宿主的最小 UI 适配器（工具与语音引擎的鸭子类型依赖）。

为什么需要它
------------
`ToolContext.ui` 与 `RealtimeEngine.run(ui)` 都按鸭子类型取 UI：
前者要 ``info/warn/error/tool_use/...``，后者要 ``on_status / on_user_speaking /
on_ai_speaking / on_volume``。托盘进程没有 RichCLI（pythonw 下连 stdout 都没有），
所以这里给一个**如实降级**的实现：

- 文本类回调一律落日志，不往不存在的终端写；
- ``ask_user`` 无法弹窗时返回空串并告警——让 AskUser 类工具如实失败，
  而不是假装用户同意了（确认式安全体系里，假装同意比报错更危险）；
- 语音状态（on_status / on_volume 等）转给宿主回调（P1 用于托盘状态文字，
  P2 直接接粒子动画）。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class ResidentUI:
    """无终端宿主的 UI 实现：写日志 + 状态回调。

    Args:
        log: 常驻进程 Logger。
        on_status: 语音状态回调（realtime 引擎的 ``on_status`` 原文透传）。
        on_energy: 音量回调（0.0~1.0，来自 realtime 引擎；P2 粒子驱动备用）。
    """

    def __init__(
        self,
        log: Any,
        on_status: Callable[[str], None] | None = None,
        on_energy: Callable[[float], None] | None = None,
    ) -> None:
        self._log = log
        self._on_status = on_status
        self._on_energy = on_energy

    # ---- 通用输出（工具 / 引擎调用的基础接口）----

    def info(self, msg: str = "", *args: Any, **kwargs: Any) -> None:
        self._log.info("ui.info %s", msg)

    def warn(self, msg: str = "", *args: Any, **kwargs: Any) -> None:
        self._log.warning("ui.warn %s", msg)

    def error(self, msg: str = "", *args: Any, **kwargs: Any) -> None:
        self._log.error("ui.error %s", msg)

    def write(self, msg: str = "", *args: Any, **kwargs: Any) -> None:
        self._log.debug("ui.write %s", msg)

    # ---- 对话渲染（托盘无转写面板；P2 粒子窗口再消费）----

    def tool_use(self, name: str = "", *args: Any, **kwargs: Any) -> None:
        self._log.info("tool_use %s", name)

    def tool_result(self, *args: Any, **kwargs: Any) -> None:
        self._log.debug("tool_result")

    def assistant_text(self, text: str = "", *args: Any, **kwargs: Any) -> None:
        self._log.debug("assistant_text %s", text)

    def assistant_thinking(self, *args: Any, **kwargs: Any) -> None:
        pass

    # ---- 交互式提问（无窗口宿主：如实失败）----

    def ask_user(self, question: str = "", *args: Any, **kwargs: Any) -> str:
        """无法弹窗时返回空串，并在日志里留下「谁在问、问了什么」。"""
        self._log.warning("托盘宿主无法交互提问（返回空答案）：%s", question)
        return ""

    async def ask_user_async(self, question: str = "", *args: Any, **kwargs: Any) -> str:
        """异步宿主优先入口（error_recovery / orchestrator 会先探测它）。"""
        return self.ask_user(question)

    # ---- realtime 引擎的语音状态回调 ----

    def on_status(self, status: str) -> None:
        self._log.info("talk_status %s", status)
        if self._on_status is not None:
            self._on_status(status)

    def on_user_transcript(self, text: str) -> None:
        """实时语音：用户一轮转写的定稿（P2 先落日志，后续可接气泡/字幕）。"""
        self._log.info("你说：%s", text)

    def on_ai_transcript(self, text: str) -> None:
        """实时语音：星期五一轮回复的完整转写。"""
        self._log.info("星期五：%s", text)

    def on_ai_transcript_delta(self, delta: str) -> None:
        """实时语音：回复流式增量（只记 debug，避免刷屏）。"""
        self._log.debug("ai_delta %s", delta)

    def on_user_speaking(self, active: bool) -> None:
        self._log.debug("user_speaking %s", active)

    def on_ai_speaking(self, active: bool) -> None:
        self._log.debug("ai_speaking %s", active)

    def on_volume(self, level: float) -> None:
        if self._on_energy is not None:
            self._on_energy(level)
