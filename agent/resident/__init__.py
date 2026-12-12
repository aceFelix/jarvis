"""常驻托盘进程包（v2.7）。

模块划分：
- ``app``：进程装配（单实例 → 日志 → Qt → 托盘/播报/语音 → 退出清理）
- ``tray``：托盘图标、菜单、状态同步与跨线程信号桥
- ``voice_host``：Jarvis voice / Friday talk 的单飞启停与状态机
- ``proactive_host``：ProactiveHub + 本地队列 → 托盘气泡
- ``session``：半双工语音所需的 QueryLoop / ToolContext 装配
- ``ui``：无终端宿主的 UI 鸭子类型（写日志、无法交互时如实降级）
- ``single_instance``：常驻进程唯一性守卫（pid + 时间戳 + TTL）
- ``logging``：``~/.jarvis/logs/resident.log`` 文件日志与轮转
- ``particles`` / ``reactor`` / ``reactor_paint``：粒子与反应炉视觉模型/绘制

后续阶段见 ``docs/plans/voice/resident-tray-voice-plan.md``：
P2 粒子窗口（``window`` / ``particles`` / ``level``）、P3 终端启动器
（``shells`` / ``launcher`` / ``shortcut``）。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

__all__ = [
    "app",
    "logging",
    "proactive_host",
    "reactor",
    "reactor_paint",
    "session",
    "single_instance",
    "tray",
    "ui",
    "voice_host",
]
