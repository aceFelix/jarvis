"""实时双工语音对话 —— /talk 终端适配器（2026-09-28 重构，aceFelix）。

本模块是 :class:`RealtimeEngine`（realtime_engine.py，协议状态机核心）的
**终端适配层**：负责 PyAudio 采集设备、ESC 退出监听、会话横幅与工具装配，
随后把音频流注入引擎并驱动会话主循环。

架构（为 jarvis-desktop 桥接预留）::

    RealtimeEngine（协议/状态机/静音/救援/Function Calling，传输无关）
        ↑ 鸭子类型音频接口：_mic.read(n, False) / _spk.write(pcm)
    RealtimeTalk（本文件：PyAudio 终端适配器）
    未来桌面适配器：Web Audio 采集 / 本地回环 / WebRTC 轨道实现同一接口

重构要点（详见 realtime_engine.py docstring 与 fixlogs）：
- 默认 ``turn_detection = "server_vad"``（官方免提推荐）：尾音延长当前轮，
  规避 smart_turn 语义提前判停导致的"尾音重检 → turn_detected 掐死响应"。
- 工具面固定为 builtin（get_current_time / open_url / list_directory / end_conversation）；
  2026-11-29 起移除 tools_mode="all" 与 MCP 全量装配：全量 schema 会让响应创建
  延迟随工具数近似线性增长，并与响应救援/尾音重检叠加成 response.done[cancelled]
  死循环。复杂任务统一交给 delegate_task 的后台贾维斯。

用法: /talk 启动，ESC 退出
"""

from __future__ import annotations

import asyncio
import threading
from typing import Any

from .capabilities import CapabilityRouter
from .realtime_engine import RealtimeEngine
from .realtime_tools import BUILTIN_TOOLS, DELEGATE_TOOL
# 默认端点/音色/模型统一由注册表提供（阶段一只搬 dashscope，行为不变）
from agent.audio.providers import DASHSCOPE_QWEN_AUDIO

try:
    import pyaudio
except ImportError:
    pyaudio = None

# PyAudio 的 paInt16 常量（枚举值 8）。CI 等无 pyaudio 环境里模块为 None，
# 但 _TerminalSpeaker 的单测用假设备构造，仍需要一个格式值；
# 运行期真实打开设备时 pyaudio 必然存在，结果与 paInt16 一致。
_PA_INT16 = getattr(pyaudio, "paInt16", 8)

# 常量再导出：保持重构前 realtime_talk 的模块级公共面（测试与外部调用方
# 以 rt_mod.CHUNK_BYTES / rt_mod.ECHO_GUARD_RMS 等方式引用，行为不变）
from .realtime_const import (  # noqa: F401
    CHUNK_BYTES,
    INPUT_RATE,
    MAX_RESPONSE_SECONDS,
    OUTPUT_RATE,
    RESCUE_AFTER_CANCEL_SECONDS,
    RESCUE_AFTER_COMMIT_SECONDS,
    RESCUE_HOLD_SECONDS,
    RESCUE_MIN_INTERVAL_SECONDS,
    SEND_INTERVAL,
)
from .realtime_audio import (  # noqa: F401
    ECHO_GUARD_RMS,
    ECHO_SUPPRESS_FACTOR,
    MIC_MUTE_MAX_SECONDS,
    MIC_TAIL_SECONDS,
    MIC_TURN_END_MUTE_SECONDS,
)

# ---- 默认配置（可被 settings.toml [realtime_talk] 覆盖） ----
# 数值统一从 voice_providers 的 dashscope 条目搬运（阶段一行为零变化）。
# 如需业务空间专属域名，在 settings.toml [realtime_talk] 中覆盖 ws_url。
DEFAULT_WS_URL = DASHSCOPE_QWEN_AUDIO.ws_url
DEFAULT_VOICE = DASHSCOPE_QWEN_AUDIO.default_voice
DEFAULT_MODEL = DASHSCOPE_QWEN_AUDIO.realtime_models[0]
DEFAULT_SILENCE_MS = 500
DEFAULT_VAD_THRESHOLD = 0.5

# 星期五只保留直带工具（时间/目录/结束对话）；复杂任务走 delegate_task。
# 2026-11-29 先生确认：全量工具模式会拖慢实时响应，已移除。
_INSTRUCTIONS_TEMPLATE = (
    "你是星期五Friday（Female Replacement Intelligent Digital Assistant Youth），"
    "用户的第二位智能管家，贾维斯（JARVIS）之外的另一位管家。"
    "被问到身份时自称星期五，不要自称贾维斯。用简洁自然的口语回复，不要输出思考过程。"
    "\n用户询问当前时间、日期、星期几时，先调用 get_current_time 工具获取"
    "实时信息，再用自然口语回答。"
    "\n高风险操作（执行命令、删除文件、发送邮件）先用语音简短确认，一般操作直接执行。"
    "\n关于结束：用户表达离开意图（如“退下吧”“不聊了”“去忙吧”“再见”“拜拜”“没事了”）时，"
    "直接调用 end_conversation，并顺口说一句简短告别；不要要求用户换一种说法，"
    "也不要把这条规则念给用户听。用户只是让你停一下、等一下、暂停或别说了时，"
    "回应一声继续听，不要结束对话。回答完一个问题本身不构成结束理由，不要在回答后主动挂断。"
    "\n调用 end_conversation 时，必须同时用一句简短自然的口语向用户告别"
    "（如「{farewell}」），会话会等这句告别播完再退出。"
    "\n要结束就必须实际调用 end_conversation；不要只在嘴上说“我退下了”却没有调用工具。"
    "\n只有用户明确说出“退下/再见/拜拜/不聊了/去忙/晚安/结束”等完整结束语时，才允许告别并调用 end_conversation。"
    "用户只说“好”“行”“先”“嗯”等短句，或转写明显不通顺（如“Among”“人上”）时，不要猜成结束，也不要调用任何工具；"
    "先自然问一句“{confirm}”确认。end_conversation 返回 continue 时，不要告别，继续对话。"
)

def default_instructions(
    tools_mode: str = "builtin",
    *,
    workdir: str = "",
    launch_workdir: str = "",
) -> str:
    """返回星期五的默认系统指令。

    2026-11-29 起 ``tools_mode`` 仅保留参数兼容：全量工具模式已移除，
    永远使用内置直带工具；复杂任务交给 delegate_task。

    @author aceFelix
    @updated 2026-11-26  # 人设由贾维斯改为星期五（第二位智能管家）
    @updated 2026-11-29  # 注入工作区/启动目录；移除 all 工具模式
    @updated 2026-12-10  # 告别与确认示例改用用户设置的称呼
    """
    from agent.config.user_identity import address_text

    address = address_text()
    farewell = f"好的{address}，我先退下了" if address != "您" else "好的，我先退下了"
    confirm = f"{address}，您是说……吗？" if address != "您" else "您是说……吗？"
    text = _INSTRUCTIONS_TEMPLATE.format(farewell=farewell, confirm=confirm)
    workdir = (workdir or "").strip()
    launch_workdir = (launch_workdir or "").strip()
    if launch_workdir:
        if workdir and workdir != launch_workdir:
            text += (
                f"\n当前工作区（文件操作以此为准）：{workdir}。"
                f"用户本次启动 jarvis 的目录：{launch_workdir}。"
                "被问到“当前目录/你在哪”时，先说明启动目录，再说明工作区；"
                "不要假设两者相同，也不要把启动目录当成可写工作区。"
            )
        else:
            text += f"\n当前工作区/启动目录：{launch_workdir}。"
    text += (
        "\n用户问“当前目录有什么/列出文件”时，直接调用 list_directory，不要委派给贾维斯。"
        "用户明确要求打开网站/网页时，直接调用 open_url（系统默认浏览器），不要委派；"
        "需要页面搜索、登录或点击操作时才走 delegate_task。"
        "如果 delegate_task 返回 direct_required，直接调用它指定的工具，不要向用户复述，也不要再次委派。"
        "委派 delegate_task 后不要再次调用它查询结果、轮询 task_id 或重复委派；"
        "后台完成后会自动把结果告诉你。"
    )
    return text


class _TerminalSpeaker:
    """可中断的 PyAudio 输出包装（终端专用）。

    正常路径与原来完全一致：直接 `write`，不排队、不预缓冲，保证播放连续。
    打断时只做 `stop_stream()/start_stream()`：**绝不 close 输出流**——
    2026-11-25 实机 `close()+open()` 与另一线程的麦克风 `read()` 并发，
    在 Windows 上直接 Segmentation fault（PortAudio 非线程安全）。

    残余缓冲靠“接收端分片写（≤ 40ms/片）+ 写前代数检查”压到最小：
    打断后最多再播一片。

    @author aceFelix
    """

    def __init__(self, pa: Any) -> None:
        self._pa = pa
        self._stream = self._open()
        # 同一输出流的 write/abort 可能来自不同任务（recv 写、send 侧本地 VAD 打断），
        # PortAudio 非线程安全，必须串行化。锁只包输出流，不阻塞麦克风 read。
        self._lock = threading.Lock()

    def _open(self) -> Any:
        return self._pa.open(
            format=_PA_INT16, channels=1, rate=OUTPUT_RATE, output=True
        )

    def write(self, pcm: bytes) -> None:
        stream = self._stream
        if stream is not None:
            with self._lock:
                stream.write(pcm)

    def abort(self) -> None:
        """打断：停流再启（不销毁流对象，避免与录音线程并发导致崩溃）。"""
        stream = self._stream
        if stream is None:
            return
        with self._lock:
            try:
                stream.stop_stream()
                stream.start_stream()
            except Exception:
                pass

    # ---- 兼容旧鸭子接口（看门狗/收尾/单测替身）----
    def stop_stream(self) -> None:
        if self._stream is not None:
            with self._lock:
                self._stream.stop_stream()

    def start_stream(self) -> None:
        if self._stream is not None:
            with self._lock:
                self._stream.start_stream()

    def close(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            with self._lock:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass


class RealtimeTalk(RealtimeEngine):
    """实时双工语音对话（终端 PyAudio 适配器）。

    构造函数参数与重构前保持兼容（voice_commands / workbench 两处调用点
    无需修改），新增 ``turn_detection`` 与 ``tools_mode`` 两个开关。
    """

    def __init__(
        self,
        api_key: str,
        *,
        model: str = DEFAULT_MODEL,
        voice: str = DEFAULT_VOICE,
        instructions: str = "",
        ws_url: str = DEFAULT_WS_URL,
        silence_duration_ms: int = DEFAULT_SILENCE_MS,
        vad_threshold: float = DEFAULT_VAD_THRESHOLD,
        workdir: str = "",
        event_log: bool = False,
        echo_suppress_with_aec: bool = True,
        half_duplex: bool = True,
        rescue: bool = True,
        turn_detection: str = "server_vad",
        # tools_mode 仅为旧调用方保留参数兼容；2026-11-29 起永远 builtin。
        tools_mode: str = "builtin",
        delegate_enabled: bool = False,
        delegate_provider: Any = None,
        delegate_registry: Any = None,
        delegate_settings: Any = None,
        delegate_config: Any = None,
        wake_waiter: Any = None,
    ) -> None:
        self._tools_mode = "builtin"  # 全量模式已移除，仅保留属性兼容旧测试/日志
        self._delegate_enabled = bool(delegate_enabled)
        self._delegate_provider = delegate_provider
        self._delegate_registry = delegate_registry
        self._delegate_settings = delegate_settings
        self._delegate_config = delegate_config
        # 启动目录（只读）：直带 list_directory 默认用它，工具/委派仍以 workdir 为准。
        self._launch_workdir = str(getattr(delegate_settings, "launch_workdir", "") or "")
        # 协作驾驶舱（可选）：只在 delegate_enabled + 可视化开启时创建。
        self._collab_window: Any = None
        # 未显式传入 instructions 时使用星期五默认话术；
        # 同时带上“工作区 + 启动目录”，让模型回答“当前目录”时不张冠李戴。
        if not instructions:
            instructions = default_instructions(
                tools_mode,
                workdir=workdir or str(getattr(delegate_settings, "workdir", "") or ""),
                launch_workdir=str(
                    getattr(delegate_settings, "launch_workdir", "") or ""
                ),
            )
        super().__init__(
            api_key,
            model=model,
            voice=voice,
            instructions=instructions,
            ws_url=ws_url,
            turn_detection=turn_detection,
            silence_duration_ms=silence_duration_ms,
            vad_threshold=vad_threshold,
            workdir=workdir,
            event_log=event_log,
            echo_suppress_with_aec=echo_suppress_with_aec,
            half_duplex=half_duplex,
            rescue=rescue,
        )
        self._pya: Any = None
        #: 本次会话是否由 end_conversation（退下）结束：True=进待机，False=彻底退出
        self._ended_by_tool = False
        #: 宿主彻底停止（ESC / 托盘菜单）：待机循环也靠它退出
        self._stop_requested = False
        #: 待机唤醒实现（宿主注入；talk 层不依赖 voice，见分层守卫）
        self._wake_waiter = wake_waiter

    def _make_speaker(self) -> "_TerminalSpeaker":
        """构造终端输出流包装（支持打断时关流重开）。"""
        return _TerminalSpeaker(self._pya)

    async def run(self, ui) -> None:
        """启动实时对话；说「退下」进待机，喊「星期五」重连；ESC 彻底退出。

        2026-12-02 新增待机唤醒：end_conversation 不再退出进程，而是断开实时
        连接进入本地待机（QwenASR 短录音 + 唤醒词匹配），听到「星期五」后
        重连新会话。重连是**新会话**，待机前的实时上下文不保留（在服务端）。
        """

        if pyaudio is None:
            ui.error("缺少 pyaudio 库，请运行: pip install pyaudio（Windows 上可能需要从 https://www.lfd.uci.edu/~gohlke/pythonlibs/#pyaudio 下载 whl 安装）")
            return

        # 麦克风互斥：/voice 与 /talk、以及两个 /talk 不能同时跑。
        # 2026-11-25 实机：两个引擎同时开麦/放音，互相把对方的声音当插话，
        # 表现为双份 local barge、声音混乱。没有锁时只能靠用户自己避。
        # 锁放在 run 外层：待机听唤醒词期间仍要占用麦克风，不能中途释放。
        from agent.audio.mic_lock import acquire_voice_lock, release_voice_lock

        lock_ok, lock_info = acquire_voice_lock()
        if not lock_ok:
            ui.error(f"麦克风被其他语音会话占用：{lock_info}")
            return

        self._stop_requested = False
        try:
            while not self._stop_requested:
                reason = await self._run_once(ui)
                if reason != "standby" or self._stop_requested:
                    break
                if not await self._wait_for_wake(ui):
                    break
                self._ended_by_tool = False
                ui.info("🔔 已唤醒，重新连接实时对话…")
        finally:
            release_voice_lock()
            self._cleanup()
            ui.info("\n已退出实时语音对话")

    async def _run_once(self, ui) -> str:
        """建立一次实时会话并跑到结束。

        Returns:
            ``"standby"``（说了退下，进待机）、``"exit"``（ESC/正常退出）、
            ``"error"``（音频设备或连接失败）。
        """
        # 初始化 PyAudio（音频传输对象，注入引擎鸭子类型接口）
        # INPUT_RATE / OUTPUT_RATE 已在模块顶部从 realtime_const 导入，此处不再局部重复导入
        self._pya = pyaudio.PyAudio()
        try:
            mic = self._pya.open(
                format=_PA_INT16, channels=1, rate=INPUT_RATE, input=True
            )
        except Exception as e:
            ui.error(f"音频设备初始化失败: {e}")
            self._cleanup()
            return "error"
        self.attach_audio(mic, self._make_speaker())

        mode = "半双工轮替·AI 说完你再说" if self._half_duplex else "全双工·说话打断"
        ui.info("=" * 56)
        ui.info("🎙️  实时双工语音对话已开启")
        ui.info(f"   模型: {self._model}  ·  音色: {self._voice}")
        launch_dir = str(
            getattr(self._delegate_settings, "launch_workdir", "") or ""
        )
        if launch_dir and launch_dir != self._workdir:
            ui.info(f"   工作区: {self._workdir}")
            ui.info(f"   启动目录: {launch_dir}")
        ui.info(f"   轮次检测: {self._turn_detection} · {mode} · ESC 退出")
        if self._aec is not None:
            ui.info("   AEC 回声消除已启用")
        else:
            ui.info("   （未启用 AEC，建议 pip install aec-audio-processing 以消除回声）")
        if self._tools_mode == "all":
            ui.info("   工具模式: 全量（注册表 + MCP）—— 会话启动稍慢")
        else:
            ui.info("   工具模式: 内置（时间/目录/结束对话）—— 低延迟优先")
        if self._delegate_enabled:
            ui.info("   委派联动: 开（delegate_task → 后台贾维斯）")
        # 识别结果图例：服务端判为非有效轮次的语音走环境音转写通道（🔇 前缀）
        ui.info("   识别结果：✅ 进入对话轮 ｜ 🔇 未入对话轮（服务端判为非有效语音）")
        log_hint = self._events.log_hint()
        if log_hint:
            ui.info(f"   事件时间线日志: 开 → {log_hint}")
        ui.info("=" * 56)

        # 工具装配：星期五永远只带内置工具（时间/目录/结束对话）+ 委派入口。
        # 2026-11-29 先生确认：全量注册表/MCP 模式会拖慢实时响应，已移除；
        # 复杂任务统一走 delegate_task 交给后台贾维斯。
        tools = list(BUILTIN_TOOLS)
        registry_tool_map: dict[str, Any] = {}

        # 能力路由：高置信度直带任务不允许绕道委派（默认开启，见能力路由文档）。
        self.set_capability_router(CapabilityRouter())
        # 委派工具：只有 enable 且宿主提供了 provider/registry 才注册；
        # 默认关闭，保证 /talk 行为与当前完全一致。
        delegate_runner = None
        collab_window = None
        if self._delegate_enabled and self._delegate_settings is not None:
            if bool(getattr(self._delegate_settings, "visual_enabled", True)) and \
                    str(getattr(self._delegate_settings, "visual_cockpit", "window")) != "off":
                try:
                    from agent.ui.cockpit_collab import CollabCockpitWindow

                    collab_window = CollabCockpitWindow()
                    self._collab_window = collab_window
                    self.set_collab_sink(collab_window.feed)
                except Exception as e:  # noqa: BLE001 - 驾驶舱失败不阻断语音
                    ui.warn(f"协作驾驶舱不可用: {e}")
        if self._delegate_enabled:
            if self._delegate_provider is None or self._delegate_registry is None:
                ui.warn("委派已开启，但宿主未提供 provider/registry，本次不启用")
            else:
                from agent.talk.delegate import DelegateConfig, DelegateRunner

                cfg = self._delegate_config or DelegateConfig.from_settings(
                    self._delegate_settings
                )
                # 以适配器开关为准：即使 settings 缺失/为默认 false，也不静默降级。
                cfg.enabled = True
                delegate_runner = DelegateRunner(
                    provider=self._delegate_provider,
                    registry=self._delegate_registry,
                    workdir=self._workdir,
                    settings=self._delegate_settings,
                    launch_workdir=str(
                        getattr(self._delegate_settings, "launch_workdir", "") or ""
                    ),
                    config=cfg,
                    on_inject=self.queue_system_injection,
                    on_event=(collab_window.feed if collab_window is not None else None),
                    context_provider=self.recent_user_turns,
                )
                self.set_delegate_runner(delegate_runner)
                tools = list(tools) + [DELEGATE_TOOL]
        self.set_tools(tools, registry_tool_map)

        try:
            run_ui = ui
            if collab_window is not None:
                from agent.ui.cockpit_collab import CollabVoiceTap

                run_ui = CollabVoiceTap(ui, collab_window)
            await self.run_session(run_ui, extra_tasks=[self._esc_watcher(ui)])
        finally:
            if delegate_runner is not None:
                delegate_runner.cancel("session_end")
            if collab_window is not None:
                collab_window.shutdown()
                self._collab_window = None
            self._cleanup()
        return "standby" if self._ended_by_tool else "exit"

    async def _wait_for_wake(self, ui) -> bool:
        """待机：调用宿主注入的 waiter（实现见 `agent/voice/standby_wake.py`）。

        为什么不在 talk 层直接实现：分层守卫规定 talk 不得 import voice，
        而唤醒监听需要 STT 工厂与唤醒词匹配（均在 voice 包）。

        Returns:
            True = 听到唤醒词，可重连；False = 被停止/未注入/识别异常。
        """
        if self._wake_waiter is None:
            ui.warn("宿主未提供待机唤醒能力，本次直接退出")
            return False
        try:
            return bool(
                await self._wake_waiter(ui, lambda: self._stop_requested)
            )
        except Exception as e:  # 等待器异常不能炸掉整个会话循环
            ui.warn(f"待机唤醒异常：{type(e).__name__}: {e}")
            return False

    def stop(self) -> None:
        """宿主彻底停止（ESC / 托盘菜单）：待机循环也靠 _stop_requested 退出。

        不在 talk 层直接打断 voice 的阻塞录音（分层守卫：talk 不依赖 voice）；
        待机 waiter 每轮之间检查 _stop_requested，最多滞后一轮短录音。
        """
        self._stop_requested = True
        super().stop()

    def _request_graceful_stop(self) -> None:
        """end_conversation（退下）：标记「进待机」，再走父类 8 秒告别宽限。"""
        self._ended_by_tool = True
        super()._request_graceful_stop()

    # ------------------------------------------------------------------
    # 终端侧辅助
    # ------------------------------------------------------------------

    async def _esc_watcher(self, ui) -> None:
        """ESC 键退出。"""
        try:
            import keyboard
            while self._running:
                if keyboard.is_pressed("esc"):
                    ui.info("\nESC 退出...")
                    self._running = False
                    return
                await asyncio.sleep(0.15)
        except ImportError:
            # keyboard 库不可用 → 静默等待（靠 Ctrl+C 退出）
            while self._running:
                await asyncio.sleep(0.5)

    def _cleanup(self) -> None:
        # 断开 MCP 连接
        mcp = getattr(self, "_mcp_client", None)
        if mcp:
            try:
                asyncio.get_event_loop().create_task(mcp.disconnect_all())
            except Exception:
                pass

        for dev in ("_mic", "_spk"):
            obj = getattr(self, dev, None)
            if obj:
                try:
                    obj.stop_stream()
                    obj.close()
                except Exception:
                    pass
        if self._pya:
            try:
                self._pya.terminate()
            except Exception:
                pass
