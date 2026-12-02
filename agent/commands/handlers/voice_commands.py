"""语音相关命令处理器。

包含 /listen, /voice, /talk 命令。

@author aceFelix
"""

from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent.commands.router import CommandContext


def _say(ui, settings, text: str) -> None:
    """用 TTS 朗读一段文字。/say 命令的执行体。"""
    text = text.strip()
    if not text:
        ui.warn("用法: /say <要朗读的文字>")
        return
    try:
        from agent.voice.tts import CosyVoiceTTS
    except ImportError as e:
        ui.error(f"语音模块不可用: {e}")
        return

    tts = CosyVoiceTTS(
        api_key=settings.api_key,
        model=settings.tts_model,
        voice=settings.tts_voice,
        volume=settings.tts_volume,
        speech_rate=settings.tts_speech_rate,
        pitch_rate=settings.tts_pitch_rate,
    )
    ui.info(f"朗读（音色 {settings.tts_voice}）: {text[:60]}{'...' if len(text) > 60 else ''}")
    t0 = time.time()
    result = tts.speak(text, on_first_data=lambda: ui.info("🔊 开始播放..."))
    elapsed = time.time() - t0
    if result.get("error"):
        ui.error(f"语音合成失败: {result['error']}")
        return
    ui.info(
        f"播放完成（{elapsed:.1f}s，"
        f"音频 {result.get('total_seconds', 0)}s，"
        f"首包延迟 {result.get('first_package_delay_ms', '?')}ms）"
    )


def _listen(ui, settings, loop, ctx) -> None:
    """录音→识别成文字。/listen 命令的执行体。"""
    try:
        from agent.voice import create_stt
    except ImportError as e:
        ui.error(f"语音模块不可用: {e}")
        return

    # 语音厂商与密钥统一经 voice_providers + voice_key 解析（阶段一仅 dashscope）。
    # 旧实现用 settings.api_key：LLM 换成 DeepSeek 时会拿别家 key 连阿里云。
    from agent.config import voice_key as vk
    from agent.audio import providers as vp

    vendor = vp.resolve_vendor(settings, kind="stt")
    try:
        meta = vp.provider_for(vendor, kind="stt")
    except vp.VoiceProviderError as e:
        ui.error(str(e))
        return
    api_key = vk.resolve(settings, vendor=vendor)
    if not api_key:
        ui.error(vk.missing_hint(settings))
        return
    stt = create_stt(
        api_key=api_key,
        model=getattr(settings, "stt_model", "") or meta.stt_models[0],
        vendor=vendor,
    )
    ui.info(
        f"正在聆听...（模型 {settings.stt_model}，最多 {settings.stt_max_seconds}s，"
        f"停顿 {settings.stt_silence_seconds}s 自动结束）"
    )

    def _on_partial(text: str) -> None:
        sys.stdout.write(f"\r  识别中: {text}")
        sys.stdout.flush()

    def _on_open() -> None:
        ui.info("麦克风已就绪，请说话")

    t0 = time.time()
    result = stt.listen(
        max_seconds=settings.stt_max_seconds,
        silence_seconds=settings.stt_silence_seconds,
        on_partial=_on_partial,
        on_open=_on_open,
    )
    elapsed = time.time() - t0
    sys.stdout.write("\r" + " " * 80 + "\r")
    sys.stdout.flush()

    if result.get("error"):
        ui.error(f"语音识别失败: {result['error']}")
        return

    text = result.get("text", "").strip()
    duration = result.get("duration", 0)
    ui.info(f"识别完成（{elapsed:.1f}s，录音 {duration}s）")
    if text:
        ui.info(f"识别结果: {text}")
    else:
        ui.warn("未识别到内容（可能环境噪音或未说话）")


async def _voice_mode(ui, settings, loop, ctx, cmd_ctx=None) -> None:
    """进入语音对话模式。/voice 命令的执行体。

    二期解耦：voice_loop 不再直接依赖 RichCLI，这里构造 REPL 适配器
    （RichCLIVoiceAdapter）把事件映射回终端输出，并挂接键盘空格打断
    （置位 interrupt_event 由 voice_loop 轮询响应）；voice_loop 退出后
    回收键盘 watcher。serve / 桌面壳路径用 ServeVoiceAdapter，不走本函数。

    ``cmd_ctx``（CommandContext）用于把每轮语音对话接回**与文本对话同一套**
    会话收尾：轮数 +1、增量保存、按需生成 ≤15 字标题（2026-11-09 用户要求：
    语音会话此前一直沿用启动时间戳名字，从不生成标题）。

    @author aceFelix
    """
    try:
        from agent.voice.voice_loop import voice_loop
        from agent.voice.repl_adapter import RichCLIVoiceAdapter
    except ImportError as e:
        ui.error(f"语音模块不可用: {e}")
        return
    adapter = RichCLIVoiceAdapter(ui)
    interrupt_event = threading.Event()

    async def _on_turn_end() -> None:
        """一轮语音结束后走统一会话收尾（保存 + 标题生成）。"""
        if cmd_ctx is None:
            return
        from agent.session_manager import advance_session

        try:
            name, count, titled = await advance_session(
                ui,
                cmd_ctx.messages,
                session_name=cmd_ctx.session_name,
                dialog_count=cmd_ctx.dialog_count,
                title_generated=cmd_ctx.title_generated,
                provider=cmd_ctx.provider,
                model=cmd_ctx.model,
                workdir=getattr(cmd_ctx.settings, "workdir", "") or "",
                settings=cmd_ctx.settings,
            )
        except Exception:
            return
        cmd_ctx.session_name = name
        cmd_ctx.dialog_count = count
        cmd_ctx.title_generated = titled
        # 会话名可能已按标题改名：同步给后续工具/检查点使用的运行时上下文
        try:
            cmd_ctx.ctx.extra["session_name"] = name
        except Exception:
            pass

    # barge_in_key 是键盘打断总开关；关掉后仍可用语音关键词/退下退出
    if getattr(settings, "voice_barge_in_key", True):
        if not adapter.start_key_watcher(interrupt_event):
            ui.info("   ⚠ keyboard 库未安装，空格打断不可用（pip install keyboard）")
    else:
        ui.info("   键盘打断已关闭（[voice] barge_in_key = false）")
    try:
        await voice_loop(
            adapter,
            settings,
            loop,
            ctx,
            interrupt_event=interrupt_event,
            on_turn_end=_on_turn_end,
        )
    finally:
        adapter.stop_key_watcher()


async def _realtime_talk(ui, settings, cmd_ctx=None) -> None:
    """/talk 命令 —— 实时双工语音对话（纯终端）。

    2026-09 调整（aceFelix）：下线 pywebview 独立窗口路径，/talk 一律
    直接在终端内运行全双工对话（引擎不变，UI 为 RichCLI 转录文字流）；
    图形化实时聊天由 jarvis-desktop 桌面应用承担（曾由三栏工作台窗口
    的中栏实时模式承担，该窗口壳已于 2026-10 退役删除）。

    2026-11-09（用户要求「/talk 也要存会话」）：实时语音同样不经 QueryLoop，
    因此用 ``TalkHistoryRecorder`` 包一层 UI，把 user/ai 转写按轮配对后写入
    ``cmd_ctx.messages``，并复用一个串行落库任务调用 ``advance_session``
    —— 与文本、``/voice`` 共用「每轮保存 + 15 字标题」口径。

    实时语音/多模态服务由 DashScope 提供，必须使用 DashScope API Key。
    如果当前 LLM 是 deepseek/openai 等其它厂商，settings.api_key 会是另一家 key，
    不能直接用于 DashScope WebSocket 鉴权，因此只认独立的 dashscope_api_key
    （或当前 LLM 本身就是 DashScope 时复用它的 key）。

    @author aceFelix
    """
    # 统一口径见 agent/config/voice_key.py。这里原本自己写了一份解析，/voice
    # 又写了另一份、并且写错了（只认环境变量 + 无条件回退主 LLM key，拿别家
    # key 硬连 DashScope 必被 1007 Access denied 秒拒）。现在三处共用一个实现。
    from agent.config import voice_key as vk
    from agent.audio import providers as vp

    vendor = vp.resolve_vendor(settings)
    try:
        meta = vp.provider_for(vendor, kind="realtime")
    except vp.VoiceProviderError as e:
        ui.error(str(e))
        return
    api_key = vk.resolve(settings, vendor=vendor)
    if not api_key:
        # fail-fast：不启动引擎，直接给中文指引（否则用户只能看到英文 1007）
        ui.error(
            vk.missing_hint(settings)
            + "\n并确认百炼账号无欠费、已开通实时语音模型"
            "（qwen-audio-3.0-realtime-flash）。"
        )
        return

    try:
        from agent.talk.realtime_talk import RealtimeTalk
    except ImportError as e:
        ui.error(f"实时语音模块不可用: {e}")
        return

    # 待机唤醒由宿主注入：talk 层不依赖 voice（分层守卫，2026-12-02）
    from agent.voice.standby_wake import make_wake_waiter

    config = {
        "api_key": api_key,
        "model": getattr(settings, "realtime_model", "") or meta.realtime_models[0],
        "voice": getattr(settings, "realtime_voice", "") or meta.default_voice,
        "ws_url": getattr(settings, "realtime_ws_url", "") or meta.ws_url,
        "workdir": getattr(settings, "workdir", "") or os.getcwd(),
        # 事件时间线日志开关（[realtime_talk] event_log，默认关）
        "event_log": bool(getattr(settings, "realtime_event_log", False)),
        # AI 说话期间的麦克风二次压低（[realtime_talk] echo_suppress_with_aec，
        # 默认开：关掉后残余回声会打断并取消 AI 每一轮回复）
        "echo_suppress_with_aec": bool(
            getattr(settings, "realtime_echo_suppress_with_aec", True)
        ),
        # 半双工（默认关=全双工）：开着时 AI 说话期间不上传麦克风，规避外放回声卡住下一轮
        "half_duplex": bool(getattr(settings, "realtime_half_duplex", False)),
        # 响应救援（默认开）：turn_detected 取消/无响应时补发 response.create
        "rescue": bool(getattr(settings, "realtime_rescue", True)),
        # 轮次检测（默认 server_vad 官方免提推荐；smart_turn 仅安静环境/耳机）
        # 能力门：厂商不支持的取值直接报错，不静默替换（见 voice_providers）
        "turn_detection": vp.validate_turn_detection(
            meta, getattr(settings, "realtime_turn_detection", "server_vad")
        ),
        "silence_duration_ms": int(getattr(settings, "realtime_silence_ms", 500)),
        # 工具模式已废弃：星期五固定 builtin（时间/目录/结束），全量任务走委派。
        "tools_mode": getattr(settings, "realtime_tools_mode", "builtin"),
        # 委派联动（默认关）：只有开关打开且宿主有 provider/registry 才注册 delegate_task。
        "delegate_enabled": bool(getattr(settings, "realtime_delegate_enabled", False)),
        "delegate_provider": getattr(cmd_ctx, "provider", None) if cmd_ctx else None,
        "delegate_registry": getattr(cmd_ctx, "registry", None) if cmd_ctx else None,
        "delegate_settings": settings,
        "wake_waiter": make_wake_waiter(settings),
    }

    # ---- 转写落库（2026-11-09）----
    # 串行队列 + 单个 worker：保证多轮语音的保存/标题按到达顺序应用，
    # 避免两轮同时进入 LLM 标题生成时 dialog_count / session_name 互相覆盖。
    recorder = ui
    persist_queue: asyncio.Queue[object] | None = None
    persist_task: asyncio.Task | None = None
    if cmd_ctx is not None:
        from agent.core.message import Message
        from agent.session_manager import advance_session
        from agent.talk.talk_history import TalkHistoryRecorder

        persist_queue = asyncio.Queue()

        async def _persist_loop() -> None:
            """串行消费落库信号：每轮保存 + 按需生成标题。"""
            while True:
                item = await persist_queue.get()  # type: ignore[union-attr]
                if item is None:
                    return
                try:
                    name, count, titled = await advance_session(
                        ui,
                        cmd_ctx.messages,
                        session_name=cmd_ctx.session_name,
                        dialog_count=cmd_ctx.dialog_count,
                        title_generated=cmd_ctx.title_generated,
                        provider=cmd_ctx.provider,
                        model=cmd_ctx.model,
                        workdir=getattr(cmd_ctx.settings, "workdir", "") or "",
                        settings=cmd_ctx.settings,
                    )
                except Exception:
                    continue
                cmd_ctx.session_name = name
                cmd_ctx.dialog_count = count
                cmd_ctx.title_generated = titled
                try:
                    cmd_ctx.ctx.extra["session_name"] = name
                except Exception:
                    pass

        def _commit(user_text, ai_text) -> None:
            """一对（或单项）转写：先写消息，再通知 worker 保存。"""
            if user_text:
                cmd_ctx.messages.append(Message.user_text(user_text))
            if ai_text:
                cmd_ctx.messages.append(Message.assistant_text(ai_text))
            persist_queue.put_nowait(True)  # type: ignore[union-attr]

        recorder = TalkHistoryRecorder(ui, _commit)
        persist_task = asyncio.create_task(_persist_loop())

    # 纯终端全双工对话（原「优先拉起 pywebview 独立窗口」路径已于 2026-09 下线）
    rt = RealtimeTalk(**config)
    try:
        await rt.run(recorder)
    finally:
        # 收尾：先把配对缓冲里的残轮写进历史，再等 worker 落盘完（不丢最后一轮）
        if cmd_ctx is not None and persist_queue is not None:
            recorder.flush_pending_transcripts()
            persist_queue.put_nowait(None)
            if persist_task is not None:
                try:
                    await persist_task
                except Exception:
                    pass


async def handle_listen(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /listen /mic。"""
    _listen(ctx.ui, ctx.settings, ctx.loop, ctx.ctx)
    return True


async def handle_voice(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /voice。"""
    await _voice_mode(ctx.ui, ctx.settings, ctx.loop, ctx.ctx, cmd_ctx=ctx)
    return True


async def handle_talk(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /talk。"""
    await _realtime_talk(ctx.ui, ctx.settings, cmd_ctx=ctx)
    return True


# ---- /tts-voice：TTS 音色选择 / 切换 / 添加（仅支持阿里云 DashScope）----

_ADD_VOICE_MARKER = "__jarvis_add_tts_voice__"


def _switch_tts_voice(ui, settings, voice_id: str, label: str) -> bool:
    """切换当前 TTS 音色（含模型联动与持久化，终端只做文案展示）。

    硬约束逻辑收敛在 tts_voices.apply_voice_switch（与 serve/工作台共用）；
    目录未命中的历史遗留直传 voice_id 退回仅持久化，不阻断切换。

    @author aceFelix
    """
    if not voice_id:
        return False
    from agent.voice.tts_voices import apply_voice_switch
    res = apply_voice_switch(settings, voice_id)
    if res is None:
        settings.tts_voice = voice_id
        try:
            from agent.config.settings import save_tts_voice
            save_tts_voice(voice_id)
        except Exception:
            pass
        ui.info(f"🎙️ TTS 音色已切换: {label}（{voice_id}）")
        return True
    ui.info(f"🎙️ TTS 音色已切换: {res['name']}（{res['voice_id']}）")
    if res["linked_model"]:
        ui.info(f"🔗 TTS 模型已联动音色: {res['old_model']} → {res['linked_model']}")
    return True


def _add_tts_voice_flow(ui, settings) -> bool:
    """单屏表单添加自定义 TTS 音色（当前仅支持阿里云 DashScope 厂商）。

    音色名 + DashScope 音色 ID（voice 参数，含声音复刻 voice_id）+ 适配模型
    → 保存。适配模型必填语义：系统音色选家族（cosyvoice-v3），声音复刻选
    创建时指定的 target_model；选“不限”则切换时不联动改模型。

    @author aceFelix
    """
    from agent.ui.terminal_picker import form_input

    fields = [
        {
            "name": "音色名",
            "type": "text",
            "placeholder": "例如: 我的专属音色, 温柔女声",
            "default": "",
        },
        {
            "name": "DashScope 音色 ID",
            "type": "text",
            "placeholder": "例如: longxiaochun_v3（声音复刻的 voice_id 也可）",
            "default": "",
        },
        {
            "name": "适配模型",
            "type": "select",
            "options": [
                ("cosyvoice-v3", "CosyVoice v3 全系（系统 _v3 音色）"),
                ("cosyvoice-v3-flash", "cosyvoice-v3-flash（复刻 target_model）"),
                ("cosyvoice-v3-plus", "cosyvoice-v3-plus（复刻 target_model）"),
                ("cosyvoice-v3.5-plus", "cosyvoice-v3.5-plus（复刻 target_model）"),
                ("", "不限（自行保证音色与模型匹配）"),
            ],
            "default": "cosyvoice-v3",
        },
        {
            "name": "描述",
            "type": "text",
            "placeholder": "例如: 声音复刻 - 我的声音（可留空）",
            "default": "",
        },
    ]

    result = form_input(title="添加自定义 TTS 音色（DashScope）", fields=fields)
    if result is None:
        ui.info("已取消")
        return False

    name = (result.get("音色名") or "").strip()
    voice_id = (result.get("DashScope 音色 ID") or "").strip()
    if not name:
        ui.warn("音色名不能为空")
        return False
    if not voice_id:
        ui.warn("DashScope 音色 ID 不能为空")
        return False
    description = (result.get("描述") or "").strip() or name
    voice_model = (result.get("适配模型") or "").strip()

    config = {
        "name": name,
        "voice_id": voice_id,
        "description": description,
        "vendor": "dashscope",
        "model": voice_model,
    }
    try:
        from agent.config.settings import save_custom_voice
        if save_custom_voice(name, config):
            settings.custom_voices[name] = config
            model_note = f"，适配 {voice_model}" if voice_model else ""
            ui.info(f"音色「{name}」已添加并保存（{voice_id}{model_note}）")
            return True
        ui.warn("保存失败：找不到 ~/.jarvis/settings.toml")
        return False
    except Exception as e:
        ui.error(f"保存音色失败: {e}")
        return False


def _delete_custom_voice(ui, settings, name: str) -> None:
    """删除自定义音色（从内存与 settings.toml 中移除）。"""
    from agent.ui.terminal_picker import pick_from_list

    confirm_items = [
        ("no", "否，取消", "保留该音色"),
        ("yes", "是，删除", "从配置中移除该音色"),
    ]
    choice = pick_from_list(confirm_items, title=f"⚠ 确认删除音色「{name}」？", current="no")
    if choice != "yes":
        return

    settings.custom_voices.pop(name, None)
    try:
        from agent.config.settings import remove_custom_voice
        remove_custom_voice(name)  # 段不存在返回 False，不阻断（内存已清）
        ui.info(f"音色「{name}」已删除")
    except Exception as e:
        ui.error(f"删除音色失败: {e}")


async def handle_tts_voice(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /tts-voice：选择 / 切换 / 添加 TTS 音色（仅 DashScope）。

    用法:
        /tts-voice            → 交互式选择（Space 管理自定义音色）
        /tts-voice <前缀>      → 前缀匹配切换音色

    @author aceFelix
    """
    from agent.ui.terminal_picker import pick_from_list
    from agent.voice.tts_voices import all_tts_voices

    ui = ctx.ui
    settings = ctx.settings

    arg = stripped[len("/tts-voice"):].strip()
    if arg:
        # ---- 带参：前缀匹配切换 ----
        voices = all_tts_voices(settings)
        want = arg.lower()

        # 候选列表 (label, voice_id)：内置 name==voice_id；自定义 name 与 voice_id 都收录
        pairs: list[tuple[str, str]] = []
        for name, cfg in voices.items():
            pairs.append((name, cfg["voice_id"]))
            if cfg["voice_id"] != name:
                pairs.append((cfg["voice_id"], cfg["voice_id"]))

        exact = next(((n, vid) for n, vid in pairs if vid.lower() == want), None)
        if exact:
            _switch_tts_voice(ui, settings, exact[1], exact[0])
            return True

        matches = [(n, vid) for n, vid in pairs if n.lower().startswith(want)]
        seen: set[tuple[str, str]] = set()
        uniq: list[tuple[str, str]] = []
        for n, vid in matches:
            if (n, vid) not in seen:
                seen.add((n, vid))
                uniq.append((n, vid))

        if not uniq:
            ui.warn(f"无匹配音色: {arg}（用 /tts-voice 查看可用列表）")
        elif len(uniq) == 1:
            _switch_tts_voice(ui, settings, uniq[0][1], uniq[0][0])
        else:
            desc_map = {cfg["voice_id"]: cfg["description"] for cfg in voices.values()}
            items = [(vid, n, desc_map.get(vid, "")) for n, vid in uniq]
            picked = pick_from_list(items, title=f"「{arg}」匹配 {len(uniq)} 个音色", current=settings.tts_voice)
            if picked:
                _switch_tts_voice(ui, settings, picked, picked)
        return True

    # ---- 无参：交互式选择器 ----
    voices = all_tts_voices(settings)
    custom_names = set(getattr(settings, "custom_voices", {}).keys())

    items: list[tuple[str, str, str]] = []
    for name, cfg in voices.items():
        label = name if name == cfg["voice_id"] else f"{name} ({cfg['voice_id']})"
        tag = " ✎ 自定义" if name in custom_names else ""
        # 适配模型透出：与当前 tts_model 不兼容的音色标注联动去向，切换前一目了然
        model_hint = ""
        if cfg.get("model"):
            from agent.voice.tts_voices import aligned_tts_model
            link = aligned_tts_model(cfg["model"], settings.tts_model)
            model_hint = f"（联动 {link}）" if link else f"（适配 {cfg['model']}）"
        items.append((cfg["voice_id"], label, f"{cfg['description']}{model_hint}{tag}"))
    items.append((_ADD_VOICE_MARKER, "+ 添加音色", "新增自定义 TTS 音色（DashScope）"))

    space_tags = {
        str(cfg.get("voice_id", n))
        for n, cfg in getattr(settings, "custom_voices", {}).items()
        if isinstance(cfg, dict)
    }

    picked = pick_from_list(items, title="选择 TTS 音色", current=settings.tts_voice, space_tags=space_tags)
    if picked is None:
        return True

    if picked == _ADD_VOICE_MARKER:
        _add_tts_voice_flow(ui, settings)
        return True

    if picked.startswith("__SPACE__"):
        vid = picked[len("__SPACE__"):]
        cname = next(
            (n for n, cfg in getattr(settings, "custom_voices", {}).items()
             if isinstance(cfg, dict) and str(cfg.get("voice_id", n)) == vid),
            None,
        )
        if cname:
            _delete_custom_voice(ui, settings, cname)
        return True

    # 正常切换
    label = next((name for name, cfg in voices.items() if cfg["voice_id"] == picked), picked)
    _switch_tts_voice(ui, settings, picked, label)
    return True
