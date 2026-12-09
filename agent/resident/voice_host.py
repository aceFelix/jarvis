"""语音宿主：托盘进程内的 Jarvis voice / Friday talk 单飞控制。

职责边界
--------
- **只管启停与状态**：真正的语音闭环分别在 ``voice_loop``（半双工）与
  ``RealtimeTalk``（全双工）里，本模块不复制任何音频逻辑；
- **进程内单飞**：同一时刻只允许一种模式；切换时先停旧再起新。跨进程互斥
  由两条链路内部的 ``mic_lock`` 负责（失败经 ``on_error`` 转托盘提示）；
- **线程模型**：每种模式一个后台 daemon 线程，线程内 ``asyncio.run`` 建
  自己的事件循环；状态经 ``emit_state(mode, text)`` 外抛，由 app 接到 Qt 信号
  （Qt 信号跨线程 emit 是安全的，UI 更新全部回主线程）。

P1 的已知边界（P2/P4 再补）：
- 托盘没有转写面板：用户说的话只落日志（P2 粒子窗口再显示）；
- 半双工会话不落盘（见 ``session.py`` 的说明）。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from typing import Any

from agent.config.settings import Settings
from agent.voice.voice_events import VoiceEventsBase

MODE_IDLE = "idle"
MODE_JARVIS = "jarvis"
MODE_FRIDAY = "friday"

#: 不算「忙」的状态：待机/空闲/已结束——它们不占用麦克风与扬声器，
#: 主动播报可以在这些状态正常朗读（否则待机时提醒永远不出声）。
_IDLE_STATES = frozenset({"", "standby", "exited", "启动中", "已停止", "已结束"})


class _JarvisEvents(VoiceEventsBase):
    """把 ``voice_loop`` 的事件协议转成宿主回调（线程安全由 emit 保证）。"""

    def __init__(self, host: VoiceHost) -> None:
        self._host = host

    def on_state(self, state: str) -> None:
        # 状态是粒子动画的唯一输入：留一行日志，实机可核对 thinking 是否真的到达。
        self._host._log.info("voice_state %s", state)
        self._host._set_state(state)

    def on_user_transcript(self, text: str) -> None:
        self._host._log.info("你说：%s", text)

    def on_ai_text(self, text: str) -> None:
        self._host._log.info("贾维斯：%s", text)

    def on_info(self, msg: str, level: str = "info") -> None:
        self._host._log.info("voice: %s", msg)

    def on_error(self, msg: str) -> None:
        # 语音锁被占 / 依赖缺失都从这里出来：托盘要能看到原因
        self._host._log.error("voice: %s", msg)
        self._host._notify("语音提示", msg)


class VoiceHost:
    """两种语音模式的启停与状态机（不做音频，不碰 Qt）。"""

    def __init__(
        self,
        settings: Settings,
        log: Any,
        *,
        emit_state: Callable[[str, str], None],
        notify: Callable[[str, str], None] | None = None,
        session_factory: Callable[[], Any] | None = None,
        ui_factory: Callable[[Callable[[str], None]], Any] | None = None,
        registry_hook: Callable[[Any], None] | None = None,
        mcp_provider: Callable[[], Any] | None = None,
    ) -> None:
        """
        Args:
            settings: 全局配置。
            log: 常驻 Logger。
            emit_state: ``(mode, state_text)`` 状态外抛（app 接到 Qt 信号）。
            notify: ``(title, text)`` 气泡提示（无则只记日志）。
            session_factory: 返回 SessionBundle 的工厂；None 时首次启动才装配
                （延迟到用户点菜单，避免托盘一启动就建 provider）。
            ui_factory: ``(on_status) -> ui``；None 时用 ResidentUI 默认实现。
            registry_hook: 会话装配时的注册表钩子（挂提醒/截止日期工具，
                必须在系统提示词拼装前生效）。
            mcp_provider: 返回 MCP 代理的钩子（常驻 MCP 宿主），
                与终端同口径注册 MCP / harness / LoadSkill 工具。
        """
        self._settings = settings
        self._log = log
        self._emit = emit_state
        self._notify = notify or (lambda title, text: None)
        self._session_factory = session_factory
        self._ui_factory = ui_factory
        self._registry_hook = registry_hook
        self._mcp_provider = mcp_provider
        self._lock = threading.Lock()
        self._mode = MODE_IDLE
        self._state = ""
        self._thread: threading.Thread | None = None
        self._session: Any = None
        self._ui: Any = None
        self._stop_event: threading.Event | None = None
        self._interrupt_event: threading.Event | None = None
        self._rt: Any = None

    # ---- 只读状态 ----

    @property
    def mode(self) -> str:
        """当前模式：idle / jarvis / friday。"""
        return self._mode

    def is_active(self) -> bool:
        """是否有语音会话在进行（供播报 busy_probe 判定不抢麦）。"""
        return self._mode != MODE_IDLE

    def is_busy(self) -> bool:
        """是否处于会占用扬声器的活跃轮次（待机/空闲不算忙）。

        为什么不能用 is_active：语音链路「退下」后仍停在待机（mode 仍为
        jarvis/friday），但它并没有在说话——把待机算忙会导致待机时所有
        主动提醒只弹气泡、永远不朗读（2026-12-02 实机事故）。
        """
        if self._mode == MODE_IDLE:
            return False
        return self._state not in _IDLE_STATES

    # ---- 启动 ----

    def start_jarvis(self) -> bool:
        """启动半双工语音（voice_loop）。已在该模式时幂等返回 True。

        会话装配放在后台线程里做：首次启动要建 provider/registry（含工具
        import），在 Qt 主线程同步装配会把托盘卡住 1–2 秒。
        """
        with self._lock:
            if self._mode == MODE_JARVIS:
                return True
            self._stop_locked()
            self._mode = MODE_JARVIS
            self._state = "启动中"
            self._stop_event = threading.Event()
            self._interrupt_event = threading.Event()
            self._emit(MODE_JARVIS, "启动中")
            self._thread = threading.Thread(
                target=self._jarvis_thread,
                name="resident-jarvis-voice", daemon=True,
            )
            self._thread.start()
            return True

    def start_friday(self) -> bool:
        """启动全双工语音（RealtimeTalk）。已在该模式时幂等返回 True。"""
        with self._lock:
            if self._mode == MODE_FRIDAY:
                return True
            self._stop_locked()
            self._mode = MODE_FRIDAY
            self._state = "启动中"
            self._ui = self._build_ui()
            self._emit(MODE_FRIDAY, "启动中")
            self._thread = threading.Thread(
                target=self._friday_thread,
                name="resident-friday-talk", daemon=True,
            )
            self._thread.start()
            return True

    # ---- 停止 ----

    def stop(self) -> None:
        """停止当前语音会话（幂等）。托盘退出前必须调用。"""
        with self._lock:
            self._stop_locked()

    def _stop_locked(self) -> None:
        """持锁停止：置停止信号 → 打断阻塞录音 → 停实时引擎。"""
        if self._mode == MODE_IDLE:
            return
        mode = self._mode
        if self._stop_event is not None:
            self._stop_event.set()
        # voice_loop 的 stt.listen() 是阻塞 C 调用，不吃 asyncio 取消，
        # 必须经模块级停止标志打断（与 serve 的 _handle_stop_voice 同口径）。
        try:
            from agent.voice import stt as stt_module

            stt_module._request_stop()
        except Exception:  # noqa: BLE001 - 打断失败最坏等录音自然返回
            self._log.debug("打断阻塞录音失败（将等待录音自然返回）", exc_info=True)
        if self._rt is not None:
            try:
                self._rt.stop()
            except Exception:  # noqa: BLE001
                self._log.warning("停止实时引擎失败", exc_info=True)
        self._mode = MODE_IDLE
        self._state = ""
        self._emit(MODE_IDLE, "已停止")
        self._log.info("语音会话停止请求已发出（原模式 %s）", mode)

    # ---- 线程实现 ----

    def _jarvis_thread(self) -> None:
        from agent.voice.voice_loop import voice_loop

        try:
            session = self._ensure_session()
        except Exception:  # noqa: BLE001 - 装配失败要回执给用户
            self._log.exception("会话装配失败，无法启动语音")
            self._notify("启动失败", "会话装配失败，详见 resident.log")
            self._on_thread_exit(MODE_JARVIS)
            return

        async def _main() -> None:
            await voice_loop(
                _JarvisEvents(self), self._settings,
                session.query_loop, session.ctx,
                stop_event=self._stop_event,
                interrupt_event=self._interrupt_event,
            )

        try:
            asyncio.run(_main())
        except Exception:  # noqa: BLE001 - 线程最外层必须落日志
            self._log.exception("Jarvis voice 线程异常退出")
        finally:
            self._on_thread_exit(MODE_JARVIS)

    def _friday_thread(self) -> None:
        try:
            session = self._ensure_session()
        except Exception:  # noqa: BLE001
            self._log.exception("会话装配失败，无法启动 Friday talk")
            self._notify("启动失败", "会话装配失败，详见 resident.log")
            self._on_thread_exit(MODE_FRIDAY)
            return
        try:
            from agent.audio import providers as vp
            from agent.config import voice_key as vk
            from agent.talk.realtime_talk import RealtimeTalk
            from agent.voice.standby_wake import make_wake_waiter
        except ImportError as e:
            self._log.error("实时语音模块不可用：%s", e)
            self._notify("Friday talk 不可用", str(e))
            self._on_thread_exit(MODE_FRIDAY)
            return

        s = self._settings
        vendor = vp.resolve_vendor(s)
        try:
            meta = vp.provider_for(vendor, kind="realtime")
        except vp.VoiceProviderError as e:
            self._log.error("实时语音厂商不可用：%s", e)
            self._notify("Friday talk 不可用", str(e))
            self._on_thread_exit(MODE_FRIDAY)
            return
        api_key = vk.resolve(s, vendor=vendor)
        if not api_key:
            msg = f"未配置 {vp.vendor_label(vendor)} 语音 Key，无法启动 Friday talk"
            self._log.error(msg)
            self._notify("Friday talk 不可用", msg)
            self._on_thread_exit(MODE_FRIDAY)
            return

        rt = RealtimeTalk(
            api_key=api_key,
            model=getattr(s, "realtime_model", "") or meta.realtime_models[0],
            voice=getattr(s, "realtime_voice", "") or meta.default_voice,
            ws_url=getattr(s, "realtime_ws_url", "") or meta.ws_url,
            workdir=getattr(s, "workdir", "") or "",
            event_log=bool(getattr(s, "realtime_event_log", False)),
            echo_suppress_with_aec=bool(getattr(s, "realtime_echo_suppress_with_aec", True)),
            half_duplex=bool(getattr(s, "realtime_half_duplex", False)),
            rescue=bool(getattr(s, "realtime_rescue", True)),
            turn_detection=getattr(s, "realtime_turn_detection", "server_vad"),
            silence_duration_ms=int(getattr(s, "realtime_silence_ms", 500)),
            # 委派联动默认关；开启时复用托盘这份 provider/registry（全能力 L1）
            delegate_enabled=bool(getattr(s, "realtime_delegate_enabled", False)),
            delegate_provider=getattr(session, "provider", None),
            delegate_registry=getattr(session, "registry", None),
            delegate_settings=s,
            # 待机唤醒：宿主注入（talk 层不依赖 voice，见分层守卫）
            wake_waiter=make_wake_waiter(s),
        )
        self._rt = rt

        async def _main() -> None:
            await rt.run(self._ui)

        try:
            asyncio.run(_main())
        except Exception:  # noqa: BLE001
            self._log.exception("Friday talk 线程异常退出")
        finally:
            self._rt = None
            self._on_thread_exit(MODE_FRIDAY)

    # ---- 内部装配 ----

    def _ensure_session(self) -> Any:
        """懒装配会话栈（首次点菜单才建 provider/registry）。"""
        if self._session is not None:
            return self._session
        if self._session_factory is None:
            from agent.resident.session import build_session

            ui = self._build_ui()
            self._session = build_session(
                self._settings, ui, self._log,
                registry_hook=self._registry_hook,
                mcp_provider=self._mcp_provider,
            )
        else:
            self._session = self._session_factory()
        return self._session

    def _build_ui(self) -> Any:
        if self._ui_factory is not None:
            return self._ui_factory(self._set_state)
        from agent.audio import level_hub
        from agent.resident.ui import ResidentUI

        # Friday 的 on_volume 直接喂电平总线：反应炉粒子随实时语音波动
        return ResidentUI(
            self._log, on_status=self._set_state, on_energy=level_hub.feed
        )

    def _set_state(self, state: str) -> None:
        """记录当前语音状态并外抛（Jarvis 六态 / Friday on_status 共用）。"""
        self._state = state
        self._emit(self._mode, state)

    def _on_thread_exit(self, mode: str) -> None:
        """线程收尾：仅当仍处于该模式时回 idle（避免覆盖刚切到的新模式）。"""
        with self._lock:
            if self._mode != mode:
                return
            self._mode = MODE_IDLE
            self._state = ""
            self._thread = None
            self._emit(MODE_IDLE, "已结束")
