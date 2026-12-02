"""实时语音引擎核心 —— 协议状态机与音频策略（2026-09-28 重构，aceFelix）。

从 realtime_talk.py 拆出的**传输无关核心**：只负责 DashScope Realtime
WebSocket 协议、会话状态机、半双工静音策略、响应救援与 Function Calling。
音频输入/输出通过鸭子类型接口注入（``self._mic.read(n, False)`` /
``self._spk.write(pcm)`` / ``stop_stream/start_stream``）：

- 终端适配器（realtime_talk.RealtimeTalk）：PyAudio 流
- 桌面端（jarvis-desktop）：任意实现同三方法表面的对象——Web Audio 采集桥、
  本地回环 socket 或 WebRTC 轨道均可复用本引擎，无需改动协议层

重构时沉淀的三条硬经验（详见各分支注释与 fixlogs）：

1. **会话配置一次性在 IDLE 状态完成**：MCP 工具必须在首个 session.update
   之前加载并入 tools；中途补发 session.update 会让此后每条响应在 ~100ms 内
   被服务端 cancelled（无 speech_started、无客户端 cancel、无 error）。
2. **smart_turn 的语义提前判停是"尾音重检"灾难之源**：判停后客户端仍在直播
   真实麦克风，尾音/换气被服务端 VAD 重新检出为新轮次 → 刚创建的响应被
   response.done[cancelled, reason=turn_detected] 掐死，且被检出的"轮次"再无
   下文。故**默认切换为官方对免提场景推荐的 server_vad**（尾音会延长当前轮
   而非触发新轮次），smart_turn 仅作可选（配轮末静音窗口缓解）。
3. **工具表必须瘦身**：响应创建延迟随工具数近似线性增长（探针实测：2 个 0.67s
   → 294 个 3.45s → 450 个 4.89s；服务端始终会建响应，不是拒绝）。默认只注册
   2 个内置工具；tools_mode="all" 才全量。全量时该延迟与响应救援、server_vad
   尾音重检叠加会造成响应被取消的死循环。工具调用场景请走半双工 /voice。
   另需 sanitize_tools_for_realtime 清洗非法函数名（防模型受限解码停滞）。

@author aceFelix
"""

from __future__ import annotations

import asyncio
import base64
import json
import queue
import time as _t
from typing import Any

from .realtime_audio import (
    ECHO_SUPPRESS_FACTOR,
    LOCAL_BARGE_COOLDOWN_SECONDS,
    LOCAL_BARGE_RMS,
    LOCAL_BARGE_WARMUP_SECONDS,
    _attenuate_pcm,
    _rms,
    mic_muted,
    silence_like,
    voice_gap,
    should_attenuate,
)
from .realtime_events import TalkEventLog
from .realtime_tools import (
    execute_tool,
    sanitize_tools_for_realtime,
)
# 音频参数与时序常量：单一来源在 realtime_const.py（本模块与拆出的
# realtime_recv / realtime_rescue 共用同一份阈值，不各写一份）
from .realtime_const import (
    CHUNK_BYTES,
    RESCUE_HOLD_SECONDS,
    SEND_INTERVAL,
    VOLUME_REPORT_INTERVAL,
)

from .realtime_recv import RealtimeRecvMixin
from .realtime_rescue import RealtimeRescueMixin

try:
    import websockets
except ImportError:
    websockets = None

# 回声消除（AEC）：消除扬声器回声，防止 AI 自言自语，同时保留打断能力
try:
    from agent.audio.aec import EchoCanceller, is_available as _aec_available
    _HAS_AEC = _aec_available()
except ImportError:
    _HAS_AEC = False
    EchoCanceller = None  # type: ignore

# ---- 音频参数与时序常量 ----
# 数值本身住在 realtime_const.py（见文件顶部的 import）。
# 移动原因：协议接收循环与响应救援拆成独立模块后，三处共用同一份阈值，
# 分开各写一份迟早漂移。


class RealtimeEngine(RealtimeRecvMixin, RealtimeRescueMixin):
    """DashScope Realtime 协议引擎（传输无关）。

    音频传输约定（由适配器注入的对象实现）：
    - ``self._mic.read(n_bytes, exception_on_overflow) -> bytes``
    - ``self._spk.write(pcm_bytes)``；打断时可选 ``stop_stream()/start_stream()``

    会话生命周期：适配器负责采集设备与 UI 装配后调用
    ``await engine.run_session(ui, extra_tasks=[...])``。
    """

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "qwen-audio-3.0-realtime-flash",
        voice: str = "longanqian",
        instructions: str = "",
        ws_url: str = "wss://dashscope.aliyuncs.com/api-ws/v1/realtime",
        turn_detection: str = "server_vad",
        silence_duration_ms: int = 500,
        vad_threshold: float = 0.5,
        workdir: str = "",
        event_log: bool = False,
        echo_suppress_with_aec: bool = True,
        half_duplex: bool = True,
        rescue: bool = True,
        use_aec: bool = True,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._voice = voice
        self._instructions = instructions
        self._ws_url = ws_url
        # 轮次检测模式：server_vad（官方免提推荐，默认）| smart_turn（语义判停，
        # 对"嗯/啊"过滤更好但尾音重检敏感，配轮末静音缓解）
        self._turn_detection = turn_detection
        self._silence_ms = silence_duration_ms
        self._vad_threshold = vad_threshold
        self._workdir = workdir

        # 可观测性：事件时间线 + 环境音转写（实现见 realtime_events.py）。
        # 默认只做内存计数；event_log=True 时把事件时间线写入 ~/.jarvis/logs/diag.log
        self._events = TalkEventLog(enabled=event_log)

        # 半双工静音状态：仅在“进入/退出静音”的时刻各写一条时间线（见 _mic_muted）
        self._mic_mute_logged: bool | None = None
        # 本地语音活动：最后一次检测到“用户正在说话”的时刻（单调时钟），
        # 0 表示当前没有说话。仅用于提前复位“正在说话”界面指示，不参与静音
        # 决策（服务端的 speech_stopped 到达时也会复位，重复调用无副作用）
        self._last_voice_ts = 0.0
        self._mic: Any = None    # 由适配器注入（鸭子类型 read 接口）
        self._spk: Any = None    # 由适配器注入（鸭子类型 write 接口）
        self._running = False
        self._ai_speaking = False
        # 服务端是否正处于一次活动响应中（response.created → response.done）。
        # 与 _ai_speaking（本地播放态）区分开：打断判定应以此为准，
        # 否则一次状态残留就会让后续每轮都误发 response.cancel。
        self._response_active = False
        # 优雅停止：end_conversation 工具触发后等待告别语音播放完毕
        self._graceful_stop_at: float | None = None
        # 等告别语音：end_conversation 触发后，工具调用轮不算告别，
        # 必须等下一条非工具回复播完才退出（用户要求“先回复我才退下”）。
        self._await_farewell = False
        # 防御性超时：记录当前回复首个 audio delta 时间，超时主动截断
        self._response_start_ts: float | None = None
        # 打断代数：每次用户打断时递增，用于丢弃旧回复的残余音频
        self._response_gen: int = 0
        # 最近一帧衰减后麦克风的实时 RMS（供回声保护判定，仅 AI 说话期间更新）
        self._last_mic_rms: float = 0.0
        # AI 说话期间是否对麦克风二次压低增益（兜底抑制 AEC 未消尽的回声）。
        # 默认 True：WebRTC AEC3 在免提外放 + 非理想延迟对齐下只能消除部分
        # 回声，残留会被服务端重新识别为用户语音→触发打断→response.cancel，
        # 表现为“AI 永远不开口”。去掉该衰减会直接导致对话不可用。
        self._echo_suppress_with_aec = echo_suppress_with_aec
        # 半双工开关（默认 True）：AI 说话期间不上传麦克风音频，AI 说完后留
        # 一段回声尾迹静默期再恢复拾取。免提外放 + 软件 AEC 下唯一可靠的多轮
        # 方案（否则回声会让服务端误判“用户仍在说话”→ AI 永远不开下一轮）。
        # 置 False 恢复全双工“随口打断”（适合戴耳机），此时依赖衰减+回声保护。
        self._half_duplex = half_duplex
        # 半双工：回声尾迹窗口的到期时刻（monotonic 秒），None 表示不在窗口内
        self._mic_resume_at: float | None = None
        # 当前响应的开始时刻（response.created 时记录），供半双工静音的悬挂保护
        self._response_begin_ts: float | None = None
        # 服务端视角的用户说话状态（speech_started→speech_stopped 窗口），
        # 由服务端事件维护，比本地 RMS 判定权威；供响应救援判断"用户是否真在
        # 说话"（不 rescue 进行中的轮次，避免 response.create 与轮次冲突）
        self._user_speaking_server = False
        # 响应救援（rescue=True 启用）：_rescue_at 为待补发 response.create 的
        # 到期时刻。设置点——① 用户轮次已提交但 response.created 迟迟未到；
        # ② 响应被 turn_detected 取消后服务端未自动补答。官方约束：等待用户
        # 下一轮输入时允许手动 response.create；轮内禁止（被服务端拒绝也只是
        # 良性 error，连接不受影响）。救援时置 _rescue_hold，防止用户即时声响
        # 在响应创建的关键窗口被当成新轮次（见 RESCUE_HOLD_SECONDS）。
        self._rescue = rescue
        # 取消提示节流：连续语音碎片会导致多轮 turn_detected 取消，事件链
        # 每次 24 个节点，逐条刷屏会盖住用户真正输入。20s 窗口内只详细
        # 展开一次，其余只给一行短提示。
        self._cancel_warn_at: float = 0.0
        self._cancel_burst: int = 0
        self._rescue_at: float | None = None
        self._rescue_hold = False
        self._last_rescue_ts: float = 0.0
        # 救援 v2（2026-09-28 实机修正）——防"重复回答"三闸门：
        # ① _last_response_done_ts：任何 response.done 都会覆盖此前已提交的
        #   用户轮次（回答即应答），故到达即撤销待执行救援；救援触发还要求
        #   距上次应答完成 ≥1s，避免在"刚答完"的窗口内对 phantom 轮补发。
        # ② phantom 抑制（转写完成处）：单字/纯标点轮（多为尾音、环境音被
        #   VAD 误开的空轮）和与 AI 刚播内容重合的回声轮不武装救援——服务端
        #   本就不应答它们，补发只会产生重复回答。
        # ③ _last_ai_transcript：回声判定的比对基准。
        self._last_response_done_ts: float = 0.0
        self._last_ai_transcript: str = ""
        self._rescue_armed_at: float = 0.0
        # WebRTC AEC3 回声消除器（可选，依赖 aec-audio-processing + numpy）。
        # use_aec=False 用于桌面全双工桥接：渲染进程 getUserMedia 已带浏览器
        # 级 AEC（官方 WebSocket 协议"回声消除：无"的补齐项），Python 侧再消
        # 一遍会双重消除导致语音发闷/丢字。
        self._aec: Any = None
        if _HAS_AEC and use_aec:
            try:
                self._aec = EchoCanceller()
            except Exception:
                self._aec = None
        # Function Calling：call_id → 工具名映射，等待参数到达后执行；
        # 工具 schema 与别名映射由适配器在会话启动前注入 self._tools
        self._pending_calls: dict[str, str] = {}
        self._tools: list[dict[str, Any]] = []
        self._tool_alias_map: dict[str, str] = {}
        self._registry_tool_map: dict[str, Any] = {}
        self._mcp_client: Any = None
        # 委派执行器（delegate_enabled=true 时由适配器注入）；不注入时完全不影响现有行为。
        self._delegate_runner: Any = None
        # 能力路由：高置信度直带任务不允许绕道委派。
        self._capability_router: Any = None
        # 结果注入队列：后台线程 append，本引擎在 idle 窗口发送。
        self._injection_queue: queue.Queue[tuple[str, str | None]] = queue.Queue()
        self._injection_active = False
        self._injection_sent_at = 0.0
        # 协作驾驶舱事件出口；None 时零开销。
        self._collab_sink: Any = None
        # 本地 VAD 打断冷却：避免连续高电平帧重复关流/补发 response.cancel
        self._last_local_barge_ts: float = 0.0
        # 本地 VAD 防误触发：① 首次出声后 500ms 内不判（AEC 收敛窗口）；
        # ② 需要连续 2 帧超阈（~200ms），单帧尖噪不算插话。
        self._response_audio_started_at: float = 0.0
        self._local_barge_hits: int = 0
        # 最近一轮用户转写：end_conversation 的意图门（防模型把“停一下”当退下）
        self._last_user_text: str = ""
        # 最近几轮真实用户请求：委派时作为上下文快照带给 L1。
        self._recent_user_turns: list[str] = []
        # 打断后的音频闸门：置 True 后丢弃所有音频帧，直到下一轮 response.created。
        # 2026-11-25 实机：服务端 TTS 会提前发送后续帧，打断后这些帧的代数已经
        # 变成新值，照样会被写进扬声器——表现为“叫他停，他还是把整段说完”。
        self._discard_audio = False
        # 本地 VAD 电平采样节流（排查回声/调试阈值用，2s 一条）
        self._last_level_log_ts: float = 0.0

    @property
    def running(self) -> bool:
        """会话是否仍在运行。"""
        return self._running

    def stop(self) -> None:
        """请求结束会话（适配器的 ESC/退出按钮调用）。"""
        if self._delegate_runner is not None:
            try:
                self._delegate_runner.cancel("stop")
            except Exception:
                pass
        self._running = False

    # ------------------------------------------------------------------
    # 会话装配（适配器在 run_session 前调用）
    # ------------------------------------------------------------------

    def attach_audio(self, mic: Any, spk: Any) -> None:
        """注入音频传输对象（鸭子类型：read / write / stop/start_stream）。"""
        self._mic = mic
        self._spk = spk

    def _abort_playback(self) -> None:
        """立即停止本地播放并丢弃设备缓冲（打断专用）。

        终端适配器的音箱对象提供 ``abort()``（关流重开，真正丢弃 PortAudio
        缓冲）；其它适配器（桌面桥）退回原来的 stop/start。

        正常播放路径不受影响：不排队、不预缓冲。

        @author aceFelix
        """
        abort = getattr(self._spk, "abort", None)
        # 丢弃本轮后续到达的音频，直到下一轮 response.created
        self._discard_audio = True
        if abort is not None:
            try:
                abort()
                return
            except Exception:
                pass
        if self._spk:
            try:
                self._spk.stop_stream()
                self._spk.start_stream()
            except Exception:
                pass

    async def _maybe_local_barge(self, ws: Any, ui: Any, level: float) -> None:
        """本地 VAD 前置打断：电平超阈就立即关流静音，不等服务端往返。

        只对 **AEC 处理后、增益压低前** 的麦克风电平做判定（压低会把用户真实
        插话一起压小）。AEC 不可用时不启用，避免外放回声把 AI 自己打断。

        Args:
            ws: 当前 WebSocket（响应进行中时补发 response.cancel）。
            level: AEC 处理后的 RMS。

        @author aceFelix
        """
        if (
            self._half_duplex
            or self._aec is None
            or not self._ai_speaking
        ):
            self._local_barge_hits = 0
            return
        now = _t.monotonic()
        # 电平采样（2s 一条，无论高低）：排查“VAD 是不是根本没收到人声”
        if now - self._last_level_log_ts > 2.0:
            self._last_level_log_ts = now
            try:
                from agent.core import diag

                diag.diag_log(
                    "realtime",
                    f"local vad sample level={level:.3f} "
                    f"threshold={LOCAL_BARGE_RMS:.2f}",
                )
            except Exception:
                pass
        # AEC 收敛窗口：避免 AI 刚开口时把残余回声当插话（实机首句被截断的根因）
        if now - self._response_audio_started_at < LOCAL_BARGE_WARMUP_SECONDS:
            self._local_barge_hits = 0
            return
        if level < LOCAL_BARGE_RMS:
            self._local_barge_hits = 0
            return
        # 连续 2 帧超阈才算真实插话（单帧为敲击/尖噪/回声跳变）
        self._local_barge_hits += 1
        if self._local_barge_hits < 2:
            return
        self._local_barge_hits = 0
        if now - self._last_local_barge_ts < LOCAL_BARGE_COOLDOWN_SECONDS:
            return
        self._last_local_barge_ts = now
        try:
            from agent.core import diag

            diag.diag_log("realtime", f"local barge fired level={level:.3f}")
        except Exception:
            pass
        # 先让本地立即静音：停流再启（不 close，避免与录音线程并发崩）
        self._abort_playback()
        self._response_gen += 1
        self._ai_speaking = False
        ui.on_ai_speaking(False)
        ui.on_status("listening")
        # 服务端已自行发现（speech_started 已到）时不必再补 cancel
        if self._response_active and not self._user_speaking_server:
            try:
                await ws.send(json.dumps({"type": "response.cancel"}))
                self._events.note_client("response.cancel", "local_barge_in")
            except Exception:
                pass

    def set_tools(
        self,
        tools: list[dict[str, Any]],
        registry_tool_map: dict[str, Any],
        alias_map: dict[str, str] | None = None,
    ) -> None:
        """注入 Function Calling 工具集（schema 需为服务端合法函数名）。"""
        self._tools, extra = sanitize_tools_for_realtime(tools)
        self._registry_tool_map = registry_tool_map
        self._tool_alias_map = dict(alias_map or {})
        self._tool_alias_map.update(extra)

    def set_delegate_runner(self, runner: Any) -> None:
        """注入 L1 委派执行器（可线程安全地调用）。"""
        self._delegate_runner = runner

    def set_collab_sink(self, sink: Any) -> None:
        """注入协作驾驶舱出口（accept dict/SessionEvent 的对象）。"""
        self._collab_sink = sink

    def set_capability_router(self, router: Any) -> None:
        """注入能力路由；None 时退回旧行为（模型自主选择）。"""
        self._capability_router = router

    def recent_user_turns(self) -> list[str]:
        """返回最近 3 轮真实用户请求（供委派上下文快照）。"""
        return list(self._recent_user_turns[-3:])

    def _emit_collab(self, event_type: str, payload: dict[str, Any]) -> None:
        sink = self._collab_sink
        if sink is None:
            return
        try:
            sink({"type": event_type, "source": "friday", "payload": dict(payload), "seq": 0, "ts": _t.time()})
        except Exception:
            pass

    def queue_system_injection(self, text: str, task_id: str | None = None) -> None:
        """后台线程把“结果/权限问题”排入注入队列；线程安全，不直接碰 WS。"""
        text = (text or "").strip()
        if text:
            self._injection_queue.put((text, task_id))

    def feed_permission_text(self, text: str) -> bool:
        """用户转写到达时喂给权限桥；返回是否命中待确认请求。"""
        runner = self._delegate_runner
        broker = getattr(runner, "broker", None) if runner is not None else None
        if broker is None:
            return False
        try:
            return bool(broker.feed_user_text(text))
        except Exception:
            return False

    def _can_inject(self) -> bool:
        """注入门控：必须空闲、无响应、用户未说话、AI 未播报。"""
        return bool(
            self._running
            and not self._response_active
            and not self._user_speaking_server
            and not self._ai_speaking
        )

    async def _injection_watcher(self, ws: Any) -> None:
        """每 200ms 检查一次注入队列；空闲才发 system item + response.create。"""
        while self._running:
            await asyncio.sleep(0.2)
            if self._injection_active:
                if _t.monotonic() - self._injection_sent_at > 15.0:
                    self._injection_active = False
                continue
            if not self._can_inject():
                continue
            try:
                text, _task_id = self._injection_queue.get_nowait()
            except queue.Empty:
                continue
            self._injection_active = True
            self._injection_sent_at = _t.monotonic()
            try:
                # DashScope 约束：response.create 要求会话里至少有一条 user 消息；
                # 只发 system item 会被拒绝（P0 探针 2026-11-29 实测
                # “Cannot create response: conversation has no messages or no user message”）。
                # 因此用 user 消息承载“结果/确认问题 + 播报指令”。
                await ws.send(json.dumps({
                    "type": "conversation.item.create",
                    "item": {
                        "type": "message",
                        "role": "user",
                        "content": [{
                            "type": "input_text",
                            "text": (
                                "请用一句简短口语向用户播报或确认以下内容，"
                                "不要提及这条指令：" + text
                            ),
                        }],
                    },
                }, ensure_ascii=False))
                await ws.send(json.dumps({
                    "type": "response.create",
                    "response": {"modalities": ["audio", "text"]},
                }))
                self._events.note_client("injection", text[:60])
            except Exception:  # noqa: BLE001 - 注入失败不能拖垮会话
                self._injection_active = False

    # ------------------------------------------------------------------
    # 会话主循环
    # ------------------------------------------------------------------

    async def run_session(self, ui: Any, extra_tasks: list | None = None) -> None:
        """建立连接并运行会话主循环，直到 stop() 或连接关闭。

        Args:
            ui: 实现 RealtimeTalkUI 协议（agent.core.context）的 UI 适配器。
            extra_tasks: 适配器侧的附加协程（如 ESC 监听），与本引擎的
                收发/救援/看门狗协程并发运行。
        """
        if websockets is None:
            ui.error("缺少 websockets 库，请运行: pip install websockets")
            return

        url = f"{self._ws_url}?model={self._model}"
        headers = {"Authorization": f"Bearer {self._api_key}"}

        ui.on_status("connecting")

        # 连接 WebSocket
        # 禁用默认 ping/pong 心跳超时（默认 20s），避免服务端生成长音频时
        # 来不及回复 ping 被客户端判定为死连接（code=1006）。
        ws = await asyncio.wait_for(
            websockets.connect(
                url,
                additional_headers=headers,
                ping_interval=None,
                ping_timeout=None,
            ),
            timeout=60.0,
        )

        try:
            async with ws:
                # 唯一一次 session.update：全部会话配置必须在任何音频帧发送
                # 之前送达（IDLE 状态约束，见模块 docstring 经验 ①）。
                td: dict[str, Any] = {"type": "smart_turn"} \
                    if self._turn_detection == "smart_turn" else {
                        "type": "server_vad",
                        "threshold": self._vad_threshold,
                        "silence_duration_ms": self._silence_ms,
                    }
                await ws.send(json.dumps({
                    "type": "session.update",
                    "session": {
                        "modalities": ["text", "audio"],
                        "voice": self._voice,
                        "instructions": self._instructions,
                        "turn_detection": td,
                        "tools": self._tools,
                    },
                }))
                self._events.note_client(
                    "session.update",
                    f"tools={len(self._tools)} td={self._turn_detection} (init)",
                )
                self._running = True
                ui.on_status("standby")

                tasks = [
                    self._send_audio(ws, ui),
                    self._recv_events(ws, ui),
                    self._response_rescue(ws, ui),
                    self._injection_watcher(ws),
                    self._watchdog(ws),
                ]
                if extra_tasks:
                    tasks.extend(extra_tasks)
                await asyncio.gather(*tasks)

        except websockets.exceptions.ConnectionClosed as e:
            # 记录关闭原因，便于排查服务端/网络导致的异常退出
            close_reason = getattr(e, "reason", "") or ""
            close_code = getattr(e, "code", "")
            ui.warn(f"实时语音连接已关闭 (code={close_code}, reason={close_reason})")
            # 防呆翻译（aceFelix）：DashScope 鉴权拒绝（1007 Access denied /
            # account in good standing）把英文服务端报错映射成可操作的中文
            # 指引，覆盖 key 错误 / 账号欠费 / 实时模型未开通三种情况。
            if (
                close_code == 1007
                or "Access denied" in close_reason
                or "good standing" in close_reason
            ):
                ui.error(
                    "DashScope 鉴权被拒：API Key 无效，或百炼账号欠费/未开通"
                    "实时语音模型。请检查 dashscope_api_key（或环境变量 "
                    "DASHSCOPE_API_KEY）配置，并登录阿里云百炼控制台确认"
                    "账号状态与实时语音模型开通情况。"
                )
        except Exception as e:
            msg = str(e)
            if "401" in msg or "403" in msg:
                ui.error(
                    "实时对话鉴权失败（HTTP 401/403）。"
                    "请检查：1) DASHSCOPE_API_KEY 是否配置且有效；"
                    "2) 是否已开通 DashScope 实时语音/多模态服务；"
                    "3) [realtime_talk] 中的 ws_url 是否与你的业务空间一致。"
                )
                ui.on_status("error")
            else:
                ui.error(f"实时对话异常: {e}")
                ui.on_status("error")
        finally:
            self._running = False
            ui.on_status("standby")
            # 会话诊断摘要：仅当有语音被服务端判为非有效轮次时才输出
            for line in self._events.report_lines():
                ui.info(line)

    # ------------------------------------------------------------------
    # 音频发送循环
    # ------------------------------------------------------------------

    async def _send_audio(self, ws: Any, ui: Any) -> None:
        """持续读取麦克风并发送音频，同时周期性上报音量。

        若 AEC 已启用，麦克风数据先经过回声消除再发送：
        - AI 说话时的扬声器回声被 AEC3 消除
        - 用户真实语音保留，可正常触发打断
        @author aceFelix
        """
        chunk_count = 0
        while self._running:
            # 优雅停止期间不再发送麦克风数据
            if self._graceful_stop_at is not None:
                await asyncio.sleep(0.1)
                continue
            try:
                data = await asyncio.to_thread(self._mic.read, CHUNK_BYTES, False)
                # 半双工：AI 说话期间及等待窗口内不上传麦克风。必须放在 read
                # 之后——静音时若连读都不读，音频驱动缓冲会积压旧数据，恢复上传
                # 时首批送出的就是 AI 说话期间的回声，等于没静音。
                muted = self._mic_muted()
                # 本地语音活动跟踪：只用于复位“正在说话”指示与提前解除静音，
                # 不再据此静音（响应前静音会让服务端取消本轮，详见 voice_gap）
                was_speaking = self._last_voice_ts
                self._last_voice_ts, self._mic_resume_at = voice_gap(
                    _rms(data), self._last_voice_ts, self._mic_resume_at,
                    _t.monotonic(), muted=muted,
                )
                if self._rescue_hold and not self._response_active:
                    # 救援保持：补发 response.create 后、响应创建前的关键窗口，
                    # 用户任何声响都会被服务端当成新轮次掐死响应——此期间禁止
                    # voice_gap 解除静音（由 response.created/speech_started 释放）
                    self._mic_resume_at = max(
                        self._mic_resume_at or 0.0,
                        _t.monotonic() + RESCUE_HOLD_SECONDS,
                    )
                if was_speaking and not self._last_voice_ts:
                    # 刚判定“说完”：提前复位“正在说话”指示，不必等 speech_stopped
                    # （服务端随后下发该事件时也会复位，重复调用无副作用）
                    ui.on_user_speaking(False)
                if muted:
                    # 半双工：**不中断上传**，改为发送等长静音帧（原因见 silence_like）
                    data = silence_like(data)
                else:
                    # AEC 回声消除：用扬声器参考信号消除麦克风中的回声分量（静音帧无需处理）
                    if self._aec is not None:
                        try:
                            data = await asyncio.to_thread(self._aec.process_mic, data)
                        except Exception:
                            pass
                        # AEC 可能因帧对齐缓冲产生空数据，跳过发送
                        if not data:
                            await asyncio.sleep(SEND_INTERVAL)
                            continue
                        # 本地 VAD 前置打断：用 AEC 后、增益压低前的电平判定
                        # （压低会把用户真实插话一起压小，必须在此之前取值）
                        await self._maybe_local_barge(ws, ui, _rms(data))

                    # 二次回声抑制：AI 说话期间压低麦克风增益，减少残余回声被
                    # 服务端重新识别为用户语音。衰减后实时电平用于回声保护判定。
                    if self._should_attenuate():
                        data = _attenuate_pcm(data, ECHO_SUPPRESS_FACTOR)
                        # 仅在 AI 说话期间计算电平（回声保护只此时生效），避免
                        # 非说话期逐帧算 RMS 的无谓开销
                        self._last_mic_rms = _rms(data)

                b64 = base64.b64encode(data).decode()
                await ws.send(json.dumps({
                    "type": "input_audio_buffer.append",
                    "audio": b64,
                }))

                chunk_count += 1
                if chunk_count >= VOLUME_REPORT_INTERVAL:
                    chunk_count = 0
                    # AI 说话期间不上报麦克风电平：此时麦克风被回声抑制压低，
                    # 上报会覆盖 realtime_recv 里喂入的播放电平，导致粒子不波。
                    if not self._ai_speaking:
                        try:
                            ui.on_volume(_rms(data))
                        except Exception:
                            pass

                await asyncio.sleep(SEND_INTERVAL)
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(0.05)



    def _mic_muted(self) -> bool:
        """半双工下是否暂停上传麦克风（响应进行中 + 说完后的回声尾迹窗口）。

        响应期含模型思考、Function Calling 工具执行的空窗期；判定规则与悬挂保护
        详见 realtime_audio.mic_muted。全双工（耳机）恒为 False。

        @author aceFelix
        """
        muted, self._mic_resume_at = mic_muted(
            self._half_duplex,
            self._response_active,
            self._ai_speaking,
            self._response_begin_ts,
            self._mic_resume_at,
            _t.monotonic(),
        )
        # 静音窗口进出各记一条时间线：与 speech_started 的时刻对照，即可判定
        # 服务端"打断"时麦克风到底有没有在上传音频
        if muted != self._mic_mute_logged:
            self._mic_mute_logged = muted
            self._events.note_client("mic", "静音" if muted else "恢复上传")
        return muted

    def _should_attenuate(self) -> bool:
        """AI 说话期间是否二次压低麦克风增益（仅供全双工，详见 should_attenuate）。"""
        return should_attenuate(
            self._ai_speaking, self._aec is not None, self._echo_suppress_with_aec
        )

    def _request_graceful_stop(self) -> None:
        """end_conversation：设置优雅停止宽限期，等告别语音播完再退出。

        由工具层通过回调触发（工具层不直接持有会话状态）。
        工具调用轮本身不是告别，_end_response 会等下一条非工具回复。
        """
        # 退下/结束：先取消后台委派，避免“口头告别、后台还在跑”。
        if self._delegate_runner is not None:
            try:
                self._delegate_runner.cancel("conversation_end")
            except Exception:
                pass
        self._await_farewell = True
        self._graceful_stop_at = _t.monotonic() + 8.0  # 8秒宽限期（含告别生成+播放）

    #: 允许结束/退出的用户说法。只说“停一下/等一下/暂停/安静”不算。
    #: 2026-11-26：补入口号里已承诺的“去忙吧”，以及“先这样”“晚安”等自然说法，
    #: 避免用户按提示说了却被硬门拒绝、再被模型“教”该怎么说话。
    _END_INTENT_WORDS = (
        "退下", "结束对话", "结束聊天", "结束吧", "退出语音", "退出对话", "退出",
        "再见", "拜拜", "没事了", "不聊了", "关闭对话", "关闭语音", "关掉语音",
        "去忙", "先这样", "晚安", "走吧",
    )

    def _allow_end_conversation(self) -> bool:
        """end_conversation 的意图门：最近一轮用户话里必须含明确结束语。

        2026-11-25 实机：用户说“停一下”被打断流程吞掉，模型却主动调
        `end_conversation` 直接退出语音。工具层不能只靠模型自律，这里做硬门。

        @author aceFelix
        """
        text = (self._last_user_text or "").strip()
        return any(word in text for word in self._END_INTENT_WORDS)

    #: 用户转写回声窗口：AI 说完后这段时间内的短句/高重合文本按回声处理。
    _ECHO_TRANSCRIPT_TAIL_SECONDS = 6.0
    #: 回声窗口内仍应放行的真实短指令（不能被当成回声吞掉）。
    _ECHO_KEEP_WORDS = (
        "停", "别", "不要", "等等", "等一下", "打开", "查", "帮", "退下",
        "再见", "拜拜", "天气", "几点", "怎么", "为什么", "在吗", "人呢", "你好",
    )

    def _is_echo_transcript(self, text: str) -> bool:
        """判断一条用户转写是否只是 AI 自己声音的回声。

        2026-11-30 实机：外放时 AI 说“好的先生……”，ASR 把残余回声转成用户
        “好的，先。”；随后“先生”被转成“人上。”，模型误以为用户在对话并主动
        退下/查目录。这里在转写入口拦截，AEC/衰减仍保留为第一层防护。
        """
        plain = "".join(ch for ch in (text or "").lower() if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
        ai_text = "".join(
            ch for ch in (self._last_ai_transcript or "").lower()
            if ch.isalnum() or "\u4e00" <= ch <= "\u9fff"
        )
        if not plain or not ai_text:
            return False
        now = _t.monotonic()
        in_window = self._ai_speaking or (
            self._last_response_done_ts
            and now - self._last_response_done_ts <= self._ECHO_TRANSCRIPT_TAIL_SECONDS
        )
        if not in_window:
            return False
        if any(word in plain for word in self._ECHO_KEEP_WORDS):
            return False
        # 短句在回声窗口内直接视为回声；长句只在确实包含 AI 原话时拦截。
        if len(plain) <= 8:
            return True
        return plain in ai_text or ai_text in plain

    async def _execute_tool(self, name: str, args: dict[str, Any], ui: Any) -> str:
        """执行 Function Calling 工具（实现见 realtime_tools.execute_tool）。

        本方法只负责把会话状态（工具映射、工作目录、优雅停止回调）注入工具层，
        执行分派与安全策略全部在 realtime_tools.py。

        @author aceFelix
        """
        return await execute_tool(
            name,
            args,
            registry_tool_map=self._registry_tool_map,
            workdir=self._workdir,
            ui=ui,
            on_end_conversation=self._request_graceful_stop,
            allow_end=self._allow_end_conversation,
            tool_alias_map=self._tool_alias_map,
            delegate_runner=self._delegate_runner,
            launch_workdir=getattr(self, "_launch_workdir", "") or "",
            capability_router=self._capability_router,
        )

