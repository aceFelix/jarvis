"""常驻托盘进程的装配入口。

P0 范围（本文件当前能力）
------------------------
单实例守卫 → 日志 → Qt 主循环 + 系统托盘骨架 → 退出清理。
**不含**语音、播报与粒子窗口——那些在 P1/P2 接入，此处只保证「进程能常驻、
失败可诊断、退出不残留」。

为什么托盘用 Qt 自带（QSystemTrayIcon）而不是 pystray
----------------------------------------------------
粒子窗口（P2）已确定用 PySide6：托盘与窗口共用同一个 Qt 主循环，少一个依赖、
少一套事件循环；旧 pystray 实现仅作菜单结构参考（见 git 历史 tray.py）。

启动方式
--------
    python  -m agent.resident     # 开发期：有控制台，日志双写
    pythonw -m agent.resident     # 生产形态：无控制台，日志只落文件

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import os
import sys
from typing import Any

from agent.config.settings import Settings, load_settings
from agent.resident import logging as resident_logging
from agent.resident import single_instance

#: 两种主题的图标颜色（与 P2 粒子色板保持一致）
_THEME_COLORS: dict[str, tuple[int, int, int]] = {
    "jarvis": (79, 195, 247),   # 淡电光蓝
    "friday": (105, 240, 174),  # 淡荧光绿
}

_EXIT_OK = 0
_EXIT_DISABLED = 0        # 未开启不算错误：直接退出，零副作用
_EXIT_ALREADY_RUNNING = 1
_EXIT_NO_QT = 2


def main(argv: list[str] | None = None) -> int:
    """常驻进程入口。

    Args:
        argv: 预留（P1 接 --resident 时透传）；当前未使用。

    Returns:
        进程退出码：0 正常 / 0 未启用 / 1 已有实例 / 2 缺 PySide6。
    """
    del argv  # 预留参数位：P1 由 jarvis --resident 转调时透传
    settings = load_settings()

    if not settings.resident_enabled:
        # 默认关闭：不写锁、不建日志、不起 Qt——完全回到现状
        _say("常驻形态未启用：在 settings.toml 的 [resident] 里设 enabled = true")
        return _EXIT_DISABLED

    log = resident_logging.setup_logging(settings.resident_log_max_kb)
    ok, info = single_instance.acquire()
    if not ok:
        log.warning("启动被拒：%s", info)
        _say(info)
        return _EXIT_ALREADY_RUNNING

    log.info(
        "常驻进程启动 pid=%s theme=%s style=%s size=%s fps=%s",
        os.getpid(), settings.resident_particle_theme,
        settings.resident_particle_style,
        settings.resident_particle_size, settings.resident_particle_fps,
    )
    try:
        return _run_tray(settings, log)
    except Exception:  # 常驻进程最外层：必须落日志再退出
        log.exception("常驻进程异常退出")
        return 1
    finally:
        single_instance.release()
        log.info("常驻进程退出 pid=%s", os.getpid())


def _run_tray(settings: Settings, log: Any) -> int:
    """创建 QApplication、托盘与播报/语音宿主，进入 Qt 事件循环。

    PySide6 是可选依赖（extras `resident`）：缺失时给安装指引而不是抛栈。
    装配顺序：Qt → 信号桥 → 语音宿主 → 播报宿主 → 托盘 → 事件循环。
    """
    try:
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
        from PySide6.QtWidgets import QApplication
    except ImportError:
        log.error("未安装 PySide6：pip install \"jarvis-agent[resident]\"")
        _say("缺少 PySide6：pip install \"jarvis-agent[resident]\" 或 pip install \"PySide6>=6.5\"")
        return _EXIT_NO_QT

    from agent.resident.mcp_host import MCPHost
    from agent.resident.proactive_host import ProactiveHost
    from agent.resident.tray import ResidentTray, TrayBridge, open_log_file
    from agent.resident.voice_host import VoiceHost
    from agent.resident.window import ReactorWindow

    app = QApplication.instance() or QApplication(sys.argv)
    # 托盘应用：关掉最后一个窗口不得退出进程
    app.setQuitOnLastWindowClosed(False)

    # 跨线程信号桥：语音/播报线程 emit，Qt 主线程渲染
    bridge = TrayBridge()
    # 先建播报宿主（不启动），再建语音宿主——语音会话的提醒工具要绑定
    # hub 的 Scheduler；busy_probe 经可变容器延迟取 voice。
    voice_ref: dict[str, Any] = {}

    def _voice_busy() -> bool:
        """语音是否在“说话/听完/思考”的活跃轮次（待机不算忙）。"""
        v = voice_ref.get("voice")
        return bool(v is not None and v.is_busy())

    # MCP 常驻宿主：专用事件循环 + 跨循环代理（后台连接，不阻塞托盘）。
    # 语音会话装配时取代理注册 MCP/harness/skill，保证不比终端少一套工具。
    mcp = MCPHost(settings, log)
    mcp.start()

    proactive = ProactiveHost(
        settings, log,
        on_notify=lambda kind, title, text: bridge.notify.emit(title, text),
        busy_probe=_voice_busy,   # 语音进行中 hub 只弹气泡不朗读
    )

    def _register_proactive_tools(registry: Any) -> None:
        """托盘语音的 registry_hook：与 serve 同口径挂提醒/截止日期工具。

        不挂的话，用户在托盘里说「提醒我喝水」时模型会绕道 Bash 建 VBS
        （Windows SAPI 机械女音），而不是走 Scheduler + CosyVoice。
        """
        from agent.tools.extensions.deadline_tool import register_deadline_tools
        from agent.tools.extensions.schedule_tool import register_schedule_tools

        # 定时 run_tool 需要同一份工具表做执行前复验；先挂再注册。
        proactive.attach_tool_registry(registry)
        register_schedule_tools(registry, proactive.scheduler)
        register_deadline_tools(registry, proactive.deadline_tracker)

    voice = VoiceHost(
        settings, log,
        emit_state=lambda mode, text: bridge.state.emit(mode, text),
        notify=lambda title, text: bridge.notify.emit(title, text),
        registry_hook=_register_proactive_tools,
        # 首次语音会话等待 MCP 就绪（最多 5 秒）；超时则本次无 MCP
        mcp_provider=lambda: mcp.wait_proxy(5.0),
    )
    voice_ref["voice"] = voice

    def _quit() -> None:
        log.info("收到退出请求：先停语音与播报")
        voice.stop()
        proactive.stop()
        mcp.stop()
        reactor.close()
        app.quit()

    tray = ResidentTray(
        settings, log,
        voice=voice,
        icon=_make_icon(
            QIcon, QPixmap, QPainter, QPen, QColor, Qt,
            settings.resident_particle_theme,
        ),
        open_log=lambda: open_log_file(log),
        on_quit=_quit,
    )
    # QueuedConnection：语音/播报线程 emit 后排队回主线程执行 UI 操作；
    # 默认的 AutoConnection 对普通槽可能直接同步调用，跨线程操作 QWidget
    # 会静默不显示。
    bridge.state.connect(tray.update_state, Qt.ConnectionType.QueuedConnection)
    bridge.notify.connect(tray.show_notify, Qt.ConnectionType.QueuedConnection)

    # 反应炉粒子：同一路状态信号驱动显隐与主题（jarvis 蓝 / friday 绿）
    reactor = ReactorWindow(settings, log)
    bridge.state.connect(reactor.set_state, Qt.ConnectionType.QueuedConnection)

    tray.show("常驻已启动：右键托盘选择 Jarvis voice / Friday talk")
    # 托盘无 stdin，不能交互式提问；只在首次未设置时提示去终端跑 /me init。
    try:
        from agent.config.user_identity import VALID_STATUSES, load_identity

        if load_identity().onboarding_status not in VALID_STATUSES:
            QTimer.singleShot(
                1200,
                lambda: bridge.notify.emit(
                    "JARVIS",
                    "尚未设置用户资料；可在终端运行 /me init 设置姓名与称呼。",
                ),
            )
    except Exception:  # noqa: BLE001 - 身份提示失败不能拦住托盘
        pass
    proactive.start()

    # [resident] wake_on_start：常驻即进入 Jarvis voice 待命（默认关）。
    # 延迟 1.5 秒等托盘图标/事件循环就绪；麦克风被占或缺 key 时由语音链路的
    # on_error 气泡如实提示并回 idle（不静默失败）。
    if bool(getattr(settings, "resident_wake_on_start", False)):
        QTimer.singleShot(1500, voice.start_jarvis)
        log.info("wake_on_start=true：1.5 秒后自动进入 Jarvis voice 待命")

    log.info("托盘图标已显示，进入事件循环")

    code = app.exec()
    # 兜底：除菜单退出外的退出路径（系统注销等）也要收干净；均为幂等
    voice.stop()
    proactive.stop()
    mcp.stop()
    tray.hide()
    log.info("Qt 事件循环结束 code=%s", code)
    return _EXIT_OK


def _say(message: str) -> None:
    """向控制台输出提示（pythonw 下 sys.stdout 为 None，静默跳过）。

    生产形态是 pythonw（无控制台），`print()` 在这种环境会因为 stdout 为
    None 抛 AttributeError——提示语先经本函数，保证无控制台也能正常启动。
    """
    if sys.stdout is None:
        return
    try:
        print(message)
    except OSError:
        pass


def _make_icon(QIcon: Any, QPixmap: Any, QPainter: Any, QPen: Any,
               QColor: Any, Qt: Any, theme: str) -> Any:
    """返回托盘图标：优先使用与桌面快捷方式共用的反应炉 ICO。

    旧实现在这里直接画双层圆环，导致用户重设计图标后托盘仍显示旧图；
    ``ensure_icon(force=True)`` 每次常驻启动都刷新缓存，图标缺失或 PIL
    不可用时才退回旧的 Qt 绘制，避免托盘因图标增强失败而无法启动。
    """
    icon_file = None
    try:
        from agent.resident.shortcut import ensure_icon

        icon_file = ensure_icon(force=True)
    except (ImportError, OSError, ValueError):
        # 图标增强失败不能拦住托盘，下面回退到旧 Qt 绘制。
        icon_file = None
    if icon_file is not None:
        return QIcon(str(icon_file))

    # 兼容兜底：PIL/图标文件不可用时仍保留旧的双层圆环。
    r, g, b = _THEME_COLORS.get(theme, _THEME_COLORS["jarvis"])
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(r, g, b), 3))
    p.drawEllipse(5, 5, 54, 54)
    p.setPen(QPen(QColor(min(255, r + 40), min(255, g + 20), b), 2))
    p.drawEllipse(16, 16, 32, 32)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(min(255, r + 60), min(255, g + 40), 255, 220))
    p.drawEllipse(24, 24, 16, 16)
    p.end()
    return QIcon(pm)


def _open_log(log: Any) -> None:
    """（兼容保留）打开日志文件；新代码直接用 ``tray.open_log_file``。"""
    from agent.resident.tray import open_log_file

    open_log_file(log)
