"""托盘图标与菜单（P1：两项语音模式 + 状态同步 + 打开日志 + 退出）。

设计要点
--------
- **Qt 主线程独占 UI**：语音线程只能经 ``TrayBridge`` 的信号回主线程更新
  菜单与 tooltip（Qt 信号跨线程 emit 自动排队，不在这里手写锁）。
- **勾选态与真实状态双向同步**：点击菜单先请求宿主启停，最终以宿主回抛的
  状态为准（启动失败要把勾选弹回去，不能"看起来开着其实没跑"）。
- **状态文字进 tooltip**：菜单项文字保持固定（避免频繁变宽变窄），
  「聆听中 / 思考中 / 播报中 / 待机」放托盘 tooltip。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import os
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLabel, QMenu, QSystemTrayIcon, QWidgetAction

from agent.resident import autostart
from agent.resident import voice_host as vh
from agent.resident.bubble import TrayBubble

#: 语音状态 → 中文（未知值原样展示，便于新状态不被藏掉）
_STATE_LABELS: dict[str, str] = {
    "dialog": "对话中",
    "listening": "聆听中",
    "thinking": "思考中",
    "speaking": "播报中",
    "standby": "待机（喊「贾维斯」唤醒）",
    "exited": "已结束",
    "connecting": "连接中",
    "启动中": "启动中",
    "已停止": "已停止",
    "已结束": "已结束",
}


#: 菜单样式：与任务驾驶舱（hud_theme.THEME_TASK）同一套配色：
#: 深渊黑底 / 电光青描边 / 选中深青块；不引外部字体文件。
_MENU_QSS = """
QMenu {
    background-color: #071019;
    border: 1px solid #0b4d66;
    padding: 6px 4px;
    color: #e6f7ff;
    font-family: "Microsoft YaHei UI";
    font-size: 13px;
}
QMenu::item {
    padding: 8px 28px 8px 22px;
    margin: 1px 4px;
    border-radius: 4px;
}
QMenu::item:selected { background-color: #0b2a38; color: #00d4ff; }
QMenu::item:disabled { color: #5e7684; }
QMenu::separator { height: 1px; background: #0b4d66; margin: 6px 10px; }
QMenu::indicator { width: 14px; height: 14px; }
"""


class TrayBridge(QObject):
    """跨线程信号桥：语音线程 emit，Qt 主线程渲染。"""

    state = Signal(str, str)   # (mode, state_text)
    notify = Signal(str, str)  # (title, text)


class ResidentTray(QObject):
    """托盘图标、菜单与状态同步（全部 UI 操作须在 Qt 主线程）。

    继承 QObject 是为了让 ``update_state`` / ``show_notify`` 能用
    ``@Slot`` + QueuedConnection：语音/播报线程 emit 信号后，Qt 把调用
    排队回主线程执行。直接连普通函数会在发射线程同步执行，跨线程操作
    QWidget 会静默不显示（2026-12-02 实机事故）。
    """

    def __init__(
        self,
        settings: Any,
        log: Any,
        *,
        voice: Any,
        icon: Any,
        open_log: Any,
        on_quit: Any,
    ) -> None:
        """
        Args:
            settings: 全局配置（取主题色与日志路径）。
            log: 常驻 Logger。
            voice: ``VoiceHost`` 实例（鸭子类型：mode/start_*/stop）。
            icon: 托盘 QIcon（app 负责绘制）。
            open_log: 打开日志文件的回调。
            on_quit: 「退出」回调（app 负责先停语音/播报再 quit）。
        """
        super().__init__()
        self._log = log
        self._voice = voice
        self._open_log = open_log
        self._on_quit = on_quit

        self.icon = QSystemTrayIcon(icon)
        self.icon.setToolTip("JARVIS（待命）")

        menu = QMenu()
        menu.setStyleSheet(_MENU_QSS)
        # 顶部状态行：原生 QAction 改不了颜色，用 QWidgetAction + QLabel 做 HUD 行
        self._status_label = QLabel("●  JARVIS · 待命")
        self._status_label.setStyleSheet(
            "color:#00d4ff; padding:7px 12px; font-family:'Microsoft YaHei UI';"
            "font-size:12px; background:transparent;"
        )
        status_action = QWidgetAction(menu)
        status_action.setDefaultWidget(self._status_label)
        menu.addAction(status_action)
        menu.addSeparator()

        self.jarvis_action = QAction("Jarvis voice", menu)
        self.jarvis_action.setCheckable(True)
        self.jarvis_action.setToolTip("半双工语音：你说一句它答一句，喊「贾维斯」唤醒")
        self.friday_action = QAction("Friday talk", menu)
        self.friday_action.setCheckable(True)
        self.friday_action.setToolTip("全双工语音：随时插话，和星期五实时对话")
        self.autostart_action = QAction("开机自启", menu)
        self.autostart_action.setCheckable(True)
        enabled, _ = autostart.status()
        self.autostart_action.setChecked(enabled)
        self.autostart_action.setToolTip("登录 Windows 后自动拉起常驻托盘，不依赖快捷方式")
        log_action = QAction("打开日志", menu)
        quit_action = QAction("退出", menu)
        menu.addAction(self.jarvis_action)
        menu.addAction(self.friday_action)
        menu.addAction(self.autostart_action)
        menu.addSeparator()
        menu.addAction(log_action)
        menu.addAction(quit_action)
        self.icon.setContextMenu(menu)
        self.menu = menu
        # 聊天气泡：贴着托盘图标上方弹出（小尾巴指向图标），不用系统通知
        self._bubble = TrayBubble(anchor_provider=self.icon.geometry)

        self.jarvis_action.triggered.connect(self._toggle_jarvis)
        self.friday_action.triggered.connect(self._toggle_friday)
        self.autostart_action.triggered.connect(self._toggle_autostart)
        log_action.triggered.connect(self._open_log)
        quit_action.triggered.connect(self._on_quit)

    # ---- 托盘显示 ----

    def show(self, message: str = "") -> None:
        """显示托盘图标；message 非空时同时弹一条气泡。"""
        self.icon.show()
        if message:
            self._bubble.show_message("JARVIS", message)

    def hide(self) -> None:
        self._bubble.hide_now()
        self.icon.hide()

    # ---- 菜单交互 ----

    def _toggle_jarvis(self, checked: bool) -> None:
        if checked:
            if not self._voice.start_jarvis():
                self._sync(vh.MODE_IDLE, "启动失败")
        else:
            self._voice.stop()

    def _toggle_friday(self, checked: bool) -> None:
        if checked:
            if not self._voice.start_friday():
                self._sync(vh.MODE_IDLE, "启动失败")
        else:
            self._voice.stop()

    def _toggle_autostart(self, checked: bool) -> None:
        """勾选/取消开机自启；失败时把勾选态弹回真实状态。"""
        ok, msg = autostart.install() if checked else autostart.uninstall()
        if not ok:
            self._log.warning("开机自启操作失败：%s", msg)
            self.autostart_action.blockSignals(True)
            self.autostart_action.setChecked(not checked)
            self.autostart_action.blockSignals(False)
            self._bubble.show_message("JARVIS", msg)
            return
        self._log.info("开机自启：%s", msg)
        self._bubble.show_message(
            "JARVIS",
            "已开启开机自启：下次登录 Windows 会自动拉起托盘。"
            if checked else "已关闭开机自启。",
        )

    # ---- 状态同步（经 TrayBridge 的 state 信号进来，队列化到主线程）----

    @Slot(str, str)
    def update_state(self, mode: str, state_text: str) -> None:
        """按宿主回抛的真实状态刷新勾选态与 tooltip。"""
        self._sync(mode, state_text)

    def _sync(self, mode: str, state_text: str) -> None:
        label = _STATE_LABELS.get(state_text, state_text or "")
        # 待机文案按人设区分：贾维斯等「贾维斯」，星期五等「星期五」
        if state_text == "standby":
            label = (
                "待机（喊「星期五」唤醒）" if mode == vh.MODE_FRIDAY
                else "待机（喊「贾维斯」唤醒）"
            )
        if mode == vh.MODE_IDLE:
            self._status_label.setText(f"●  JARVIS · {label or '待命'}")
        else:
            who = "贾维斯" if mode == vh.MODE_JARVIS else "星期五"
            self._status_label.setText(f"●  {who} · {label}")
        if mode == vh.MODE_IDLE:
            self.icon.setToolTip(f"JARVIS（待命）{(' · ' + label) if label else ''}")
        else:
            who = "贾维斯" if mode == vh.MODE_JARVIS else "星期五"
            self.icon.setToolTip(f"{who} · {label}")
        # blockSignals：程序性改勾选态不应再触发 triggered 回调
        for action, active in (
            (self.jarvis_action, mode == vh.MODE_JARVIS),
            (self.friday_action, mode == vh.MODE_FRIDAY),
        ):
            action.blockSignals(True)
            action.setChecked(active)
            action.blockSignals(False)

    # ---- 气泡 ----

    @Slot(str, str)
    def show_notify(self, title: str, text: str) -> None:
        """弹聊天气泡（主动播报与语音提示都走这里）。"""
        self._bubble.show_message(title or "JARVIS", text)


def open_log_file(log: Any) -> None:
    """用系统默认程序打开 resident.log（失败只记日志）。"""
    from agent.resident.logging import default_log_path

    path = default_log_path()
    try:
        if path.exists():
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            log.warning("日志文件还不存在：%s", path)
    except OSError as e:
        log.warning("打开日志失败：%s", e)
