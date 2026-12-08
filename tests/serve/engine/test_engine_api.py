"""工作台引擎纯函数与 JSBridge API 测试。

覆盖：
- _messages_to_render 历史消息渲染结构（文本/工具块折叠）
- ChatEngine 启停生命周期（不触发重型装配）
- ChatEngine.is_busy 忙时探针（send 轮次 / 半双工 / 实时双工三路）
- WorkbenchAPI 事件轮询、状态与模型/音色列表
- main.py --gui/--talk 参数解析

@author aceFelix
"""

from __future__ import annotations

import asyncio
import queue
from types import SimpleNamespace

import pytest

import agent.llm.builtin_models as builtin_models
from agent import session_manager as session_manager_mod
from agent.config.settings import Settings
from agent.core.message import Message, TextContent, ToolResultContent, ToolUseContent
from agent.serve.engine.api import WorkbenchAPI
from agent.serve.engine.engine import ChatEngine, _messages_to_render


@pytest.fixture(autouse=True)
def _no_builtin_network(monkeypatch):
    """内置清单替身（默认空）：2026-12-08 起内置模型运行时从阿里云百炼拉取，
    单测绝不能发真实网络请求。需要内置项的用例自己用 ``_patch_builtin`` 覆盖。
    """
    monkeypatch.setattr(builtin_models, "fetch_builtin_models", lambda settings=None: {})
    monkeypatch.setattr(builtin_models, "builtin_model_ids", lambda settings=None: set())
    monkeypatch.setattr(
        builtin_models, "builtin_endpoint",
        lambda settings=None: (
            "openai", "https://dashscope.aliyuncs.com/compatible-mode/v1", "",
        ),
    )


def _patch_builtin(monkeypatch, mapping: dict[str, str]) -> None:
    """把内置清单替成给定映射（覆盖 autouse 的空清单）。"""
    monkeypatch.setattr(
        builtin_models, "fetch_builtin_models", lambda settings=None: dict(mapping)
    )
    monkeypatch.setattr(
        builtin_models, "builtin_model_ids", lambda settings=None: set(mapping)
    )


# ---- 历史消息渲染 ----

def test_messages_to_render_keeps_text_and_folds_tools():
    """文本块保留，工具块折叠为计数，空消息被过滤。"""
    messages = [
        Message(role="user", content=[TextContent(text="你好")]),
        Message(role="assistant", content=[
            TextContent(text="你好，我是贾维斯"),
            ToolUseContent(id="t1", name="Bash", input={"command": "ls"}),
        ]),
        Message(role="user", content=[
            ToolResultContent(tool_use_id="t1", content="file.txt", is_error=False),
        ]),
        Message(role="user", content=[TextContent(text="   ")]),  # 空白 → 过滤
    ]
    out = _messages_to_render(messages)
    assert len(out) == 2  # 纯工具结果消息 + 空白消息均不单独成项
    assert out[0] == {"role": "user", "text": "你好"}
    assert out[1]["role"] == "assistant"
    assert out[1]["text"] == "你好，我是贾维斯"
    assert out[1]["tool_count"] == 1


def test_messages_to_render_empty():
    """空消息列表返回空渲染列表。"""
    assert _messages_to_render([]) == []


# ---- 引擎生命周期 ----

def test_engine_start_stop_without_heavy_init():
    """引擎可启动并干净退出（同步重型装配仍懒到首条指令）。

    启动时后台预热会建 registry/连 MCP（首条消息秒进优化），
    测试关 enable_mcp 保 hermetic，不真连用户 MCP server。@author aceFelix
    """
    settings = Settings()
    settings.enable_mcp = False
    event_queue: queue.Queue = queue.Queue()
    command_queue: queue.Queue = queue.Queue()
    engine = ChatEngine(settings, event_queue, command_queue)
    engine.start()
    assert engine._thread is not None and engine._thread.is_alive()
    engine.stop()
    assert engine._thread is None


# ---- 忙时探针（主动播报 TTS「忙时跳过」用） ----

def test_engine_is_busy_idle():
    """无 send 轮次、无语音会话 → is_busy False。"""
    engine = ChatEngine(Settings(), queue.Queue(), queue.Queue())
    assert engine.is_busy is False


def test_engine_is_busy_send_turn():
    """send 任务未结束 → 忙；结束 → 空闲。"""
    engine = ChatEngine(Settings(), queue.Queue(), queue.Queue())
    engine._send_task = SimpleNamespace(done=lambda: False)
    assert engine.is_busy is True
    engine._send_task = SimpleNamespace(done=lambda: True)
    assert engine.is_busy is False


def test_engine_is_busy_voice_sessions():
    """半双工语音 / 实时双工任务未结束 → 同样判忙。"""
    engine = ChatEngine(Settings(), queue.Queue(), queue.Queue())
    engine._voice_task = SimpleNamespace(done=lambda: False)
    assert engine.is_busy is True
    engine._voice_task = None
    engine._talk_task = SimpleNamespace(done=lambda: False)
    assert engine.is_busy is True
    engine._talk_task = SimpleNamespace(done=lambda: True)
    assert engine.is_busy is False


def test_engine_context_usage_uses_configured_window():
    """context_usage：窗口取引擎配置值（如 200000）且标记 configured，
    已用 token = 消息估算 + system prompt 估算，占比据此算。@author aceFelix
    """
    from agent.core.memory.compactor import estimate_text_tokens, estimate_tokens

    engine = ChatEngine(Settings(), queue.Queue(), queue.Queue())
    msgs = [Message(role="user", content=[TextContent(text="一二三四五")])]
    engine._messages = msgs
    engine._query_loop = SimpleNamespace(context_window=200000, _system="系统提示词")
    cu = engine.context_usage
    assert cu["context_window"] == 200000
    assert cu["context_configured"] is True
    expect_used = estimate_tokens(msgs) + estimate_text_tokens("系统提示词")
    assert cu["context_used"] == expect_used
    assert cu["context_percent"] == round(expect_used / 200000 * 100, 1)


def test_engine_context_usage_falls_back_when_unconfigured():
    """未配置窗口（loop.context_window=0）/ 无 loop → 回退假设值 128000、
    configured=False，不抛错。@author aceFelix
    """
    engine = ChatEngine(Settings(), queue.Queue(), queue.Queue())
    engine._messages = [Message(role="user", content=[TextContent(text="hi")])]
    engine._query_loop = SimpleNamespace(context_window=0, _system="")
    cu = engine.context_usage
    assert cu["context_window"] == 128000
    assert cu["context_configured"] is False
    # 完全未装配（无 _query_loop）同样安全回退
    engine2 = ChatEngine(Settings(), queue.Queue(), queue.Queue())
    assert engine2.context_usage["context_used"] == 0
    assert engine2.context_usage["context_percent"] == 0.0


def test_engine_new_session_resets_state():
    """new_session 指令清空轮数并推送 session_new 事件。"""
    settings = Settings()
    settings.enable_mcp = False  # 预热不真连用户 MCP server（hermetic）
    event_queue: queue.Queue = queue.Queue()
    command_queue: queue.Queue = queue.Queue()
    engine = ChatEngine(settings, event_queue, command_queue)
    # 手动预置会话状态（跳过重型装配），验证 new_session 的清理逻辑
    engine._session_ready = True
    engine._messages = [Message(role="user", content=[TextContent(text="旧消息")])]
    engine._dialog_count = 3
    engine._title_generated = True
    engine.start()
    try:
        command_queue.put_nowait({"cmd": "new_session"})
        # 等待 session_new 事件
        events = []
        for _ in range(100):
            try:
                events.append(event_queue.get(timeout=0.1))
            except queue.Empty:
                if any(e["type"] == "session_new" for e in events):
                    break
        assert any(e["type"] == "session_new" for e in events)
        assert engine._messages == []
        assert engine._dialog_count == 0
        assert engine._title_generated is False
    finally:
        engine.stop()


def test_engine_title_rename_emits_session_renamed(monkeypatch):
    """标题生成改名推 session_renamed，不得复用 session_ready（清屏语义）。

    回归背景：首轮回复后标题任务重发 session_ready，前端按初始化语义
    清空气泡，用户看到"刚开始回答就空白"。改名只应刷新会话列表。

    @author aceFelix
    """
    # 屏蔽落盘与真实标题生成：只验证事件语义
    monkeypatch.setattr(session_manager_mod, "_auto_save", lambda *a, **k: None)

    async def fake_title(ui, messages, old_name):
        return "new-title"

    monkeypatch.setattr(
        session_manager_mod, "_generate_title_from_first_user", fake_title
    )

    settings = Settings()
    event_queue: queue.Queue = queue.Queue()
    command_queue: queue.Queue = queue.Queue()
    engine = ChatEngine(settings, event_queue, command_queue)
    # 预置会话状态跳过重型装配：首轮结束触发 _gen_first 改名分支
    engine._session_ready = True
    engine._messages = [Message(role="user", content=[TextContent(text="你好")])]
    engine._session_name = "session-x"
    engine._dialog_count = 0
    engine._title_generated = False

    async def drive() -> None:
        engine._after_turn()
        # 等后台标题任务跑完（create_task 不阻塞 _after_turn）
        await asyncio.sleep(0.2)

    asyncio.run(drive())

    events = []
    while not event_queue.empty():
        events.append(event_queue.get_nowait())
    types = [e["type"] for e in events]
    assert "session_renamed" in types
    assert "session_ready" not in types  # 清屏语义事件不得在改名时出现
    renamed = next(e for e in events if e["type"] == "session_renamed")
    assert renamed["payload"]["name"] == "new-title"
    assert engine._session_name == "new-title"


# ---- JSBridge API ----

def _make_api() -> tuple[WorkbenchAPI, queue.Queue, queue.Queue]:
    settings = Settings()
    event_queue: queue.Queue = queue.Queue()
    command_queue: queue.Queue = queue.Queue()
    engine = ChatEngine(settings, event_queue, command_queue)
    api = WorkbenchAPI(event_queue, command_queue, engine, settings)
    return api, event_queue, command_queue


def test_api_poll_events_drains_queue():
    """poll_events 一次性取空事件队列。"""
    api, event_queue, _ = _make_api()
    event_queue.put_nowait({"type": "info", "payload": "a"})
    event_queue.put_nowait({"type": "info", "payload": "b"})
    events = api.poll_events()
    assert [e["payload"] for e in events] == ["a", "b"]
    assert api.poll_events() == []


def test_api_commands_enqueued():
    """前端指令入口把指令放入引擎队列（非阻塞）。"""
    api, _, command_queue = _make_api()
    api.send_message("你好")
    api.new_session()
    api.load_session("s1")
    api.answer_user("y")
    api.start_talk()
    api.stop_talk()
    cmds = []
    while True:
        try:
            cmds.append(command_queue.get_nowait()["cmd"])
        except queue.Empty:
            break
    assert cmds == ["send", "new_session", "load_session", "answer_user", "start_talk", "stop_talk"]


def test_api_get_state_and_lists():
    """get_state 含模型/音色字段；模型/音色列表至少包含当前项。"""
    api, _, _ = _make_api()
    state = api.get_state()
    assert {"vendor", "model", "tts_voice", "realtime_model", "realtime_voice", "workdir"} <= set(state.keys())

    voices = api.list_voices()
    assert voices and voices[0]["current"] is True
    # 全量目录字段（2026-09-28 音色-模型适配）：前端据此渲染适配/联动预告
    assert {"name", "voice_id", "description", "vendor", "model",
            "linked", "custom"} <= set(voices[0].keys())

    models = api.list_models()
    if models:
        assert any(m["current"] for m in models)


def test_api_list_models_includes_builtin_and_custom(monkeypatch):
    """list_models 与 /models 对齐：内置清单 + 自定义表全覆盖，当前模型置顶标 current。"""
    _patch_builtin(monkeypatch, {
        "qwen3.7-plus": "通义千问 3.7 Plus",
        "qwen3.6-flash": "通义千问 3.6 Flash",
    })
    settings = Settings(
        vendor="dashscope",
        model="qwen3.7-plus",
        custom_models={
            "glm-4.7": {"vendor": "zhipu", "model_type": "text"},
            "qwen3.7-plus": {"vendor": "dashscope"},  # 内置名的自定义覆盖：不重复列出
        },
    )
    event_queue: queue.Queue = queue.Queue()
    command_queue: queue.Queue = queue.Queue()
    engine = ChatEngine(settings, event_queue, command_queue)
    api = WorkbenchAPI(event_queue, command_queue, engine, settings)

    models = api.list_models()
    names = [m["name"] for m in models]
    # 三个模型全在且无重复（内置覆盖不重复列出）
    assert sorted(names) == ["glm-4.7", "qwen3.6-flash", "qwen3.7-plus"]
    # 当前模型置顶且唯一标 current，带内置描述；厂商经推断而非空
    assert models[0]["name"] == "qwen3.7-plus" and models[0]["current"] is True
    assert models[0]["desc"] == "通义千问 3.7 Plus"
    assert sum(1 for m in models if m["current"]) == 1
    by_name = {m["name"]: m for m in models}
    assert by_name["glm-4.7"]["vendor"] == "zhipu"
    assert by_name["qwen3.6-flash"]["vendor"] == "dashscope"


def test_api_list_sessions_returns_list():
    """list_sessions 始终返回列表（无会话时为空）。"""
    api, _, _ = _make_api()
    sessions = api.list_sessions()
    assert isinstance(sessions, list)
    for s in sessions:
        assert {"name", "updated_at", "message_count", "model"} <= set(s.keys())


def test_api_list_sessions_marks_current(monkeypatch) -> None:
    """sessions.list 每项带 current 标记：与引擎当前会话名相等的为 True，其余 False。

    左栏选中态数据源：恢复/新建/改名后任一次刷新即自愈，
    前端无需跟踪 session_* 事件序列。@author aceFelix
    """
    from agent.core.memory import store as store_mod
    from agent.core.memory.store import SessionMeta

    monkeypatch.setattr(
        store_mod,
        "list_sessions",
        lambda: [
            SessionMeta(name="opened", workdir="", message_count=2, updated_at=200),
            SessionMeta(name="other", workdir="", message_count=1, updated_at=100),
        ],
    )
    api, _, _ = _make_api()
    api._engine._session_name = "opened"
    by_name = {s["name"]: s for s in api.list_sessions()}
    assert by_name["opened"]["current"] is True
    assert by_name["other"]["current"] is False
    # 引擎未装配/无当前会话时全 False（不误标）
    api._engine._session_name = ""
    assert all(s["current"] is False for s in api.list_sessions())


def test_api_list_sessions_carries_workdir(monkeypatch) -> None:
    """sessions.list 每项带 workdir：桌面据此按当前项目过滤/分组历史会话。

    取 SessionMeta.workdir（存盘时已落）原样透出。@author aceFelix
    """
    from agent.core.memory import store as store_mod
    from agent.core.memory.store import SessionMeta

    monkeypatch.setattr(
        store_mod,
        "list_sessions",
        lambda: [
            SessionMeta(name="a", workdir="D:/proj/x", message_count=1, updated_at=200),
            SessionMeta(name="b", workdir="", message_count=1, updated_at=100),
        ],
    )
    api, _, _ = _make_api()
    by_name = {s["name"]: s for s in api.list_sessions()}
    assert by_name["a"]["workdir"] == "D:/proj/x"
    assert by_name["b"]["workdir"] == ""


# ---- 工作模式 / 思考强度运行时切换（2026-09 桌面输入区两选择器）----

def test_engine_set_mode_writes_settings_when_not_ready() -> None:
    """会话未装配时 _handle_set_mode 只写 settings（装配时 _build_checker 自然读到）。"""
    from agent.permissions.modes import parse_mode

    settings = Settings()
    engine = ChatEngine(settings, queue.Queue(), queue.Queue())
    engine._session_ready = False
    asyncio.run(engine._handle_set_mode("plan"))
    assert settings.permission_mode == parse_mode("plan")
    assert engine.current_permission_mode == "plan"


def test_engine_set_mode_swaps_orchestrator_when_ready(monkeypatch) -> None:
    """已装配时热重建 orchestrator 并 set_orchestrator 换进 loop（保留会话）。"""
    import agent.bootstrap as bs
    import agent.core.orchestrator as orch_mod

    settings = Settings()
    engine = ChatEngine(settings, queue.Queue(), queue.Queue())
    swapped: dict = {}

    class _FakeLoop:
        def set_orchestrator(self, o):  # noqa: D401
            swapped["orchestrator"] = o

    engine._query_loop = _FakeLoop()
    engine._active_registry = object()
    engine._session_ready = True
    monkeypatch.setattr(bs, "_build_checker", lambda s: object())
    monkeypatch.setattr(bs, "_build_recovery_executor", lambda s: object())
    # 避开真实 ToolOrchestrator 构造（registry 为假对象）：直接回传 kwargs
    monkeypatch.setattr(orch_mod, "ToolOrchestrator", lambda **kw: kw)

    asyncio.run(engine._handle_set_mode("yolo"))
    assert "orchestrator" in swapped
    assert engine.current_permission_mode == "yolo"


def test_engine_set_thinking_syncs_loop_and_settings_when_ready() -> None:
    """已装配时 _handle_set_thinking 写 settings + 转发档位给 loop；开关变化不报错。"""
    settings = Settings()
    engine = ChatEngine(settings, queue.Queue(), queue.Queue())
    calls: list = []

    class _FakeLoop:
        def set_thinking_effort(self, e):  # noqa: D401
            calls.append(e)

        def is_thinking_effort(self):
            return calls[-1] if calls else None

    engine._query_loop = _FakeLoop()
    engine._active_registry = None  # _rebuild_system_prompt 早退（无需真 registry）
    engine._session_ready = True

    asyncio.run(engine._handle_set_thinking("off"))
    assert settings.enable_thinking is False
    assert settings.thinking_effort == "off"
    assert calls == ["off"]
    assert engine.current_thinking_effort == "off"

    asyncio.run(engine._handle_set_thinking("low"))
    assert settings.enable_thinking is True
    assert settings.thinking_effort == "low"
    assert calls == ["off", "low"]
    assert engine.current_thinking_effort == "low"


def test_engine_set_thinking_writes_settings_when_not_ready() -> None:
    """未装配时只写 settings（不碰 loop），current_thinking_effort 回退 settings。"""
    settings = Settings()
    engine = ChatEngine(settings, queue.Queue(), queue.Queue())
    engine._session_ready = False
    asyncio.run(engine._handle_set_thinking("off"))
    assert settings.enable_thinking is False
    assert engine.current_thinking_effort == "off"


def test_api_set_mode_and_thinking_enqueue() -> None:
    """api.set_mode/set_thinking：合法入队 + 回业务 dict；非法不入队。"""
    api, _, command_queue = _make_api()
    assert api.set_mode("plan") == {"ok": True, "mode": "plan"}
    assert command_queue.get_nowait() == {"cmd": "set_mode", "mode": "plan"}
    assert api.set_mode("bogus")["ok"] is False
    assert command_queue.empty()
    assert api.set_thinking("high") == {"ok": True, "effort": "high"}
    assert command_queue.get_nowait() == {"cmd": "set_thinking", "effort": "high"}
    assert api.set_thinking("extreme")["ok"] is False
    assert command_queue.empty()


def test_api_get_state_includes_runtime_fields() -> None:
    """get_state 补 permission_mode/thinking_effort/thinking_supported（桌面选择器初值）。"""
    api, _, _ = _make_api()
    state = api.get_state()
    assert {"permission_mode", "thinking_effort", "thinking_supported"} <= set(state.keys())
    assert isinstance(state["thinking_supported"], list)


# ---- 命令行参数 ----

def test_parse_args_serve():
    """--serve 被识别（headless API 服务，供 jarvis-desktop 接入），默认关闭。"""
    from agent.main import parse_args

    assert parse_args(["--serve"]).serve is True
    assert parse_args([]).serve is False


def test_retired_gui_and_talk_flags_are_gone():
    """--gui / --talk 已于 2026-11-01 彻底移除。

    这两个参数只在 2026-10 窗口壳退役后作为“给老用户读一句下线说明”的垫子
    留着；现在连垫子也撤了，敲它们会走 argparse 的 unknown argument 分支。
    本用例守的是“别再悄悄加回来”——真要恢复 GUI 入口，应该是一套新设计，
    而不是把旧参数与旧提示原样复活。
    """
    import pytest

    from agent.main import parse_args

    for flag in ("--gui", "--talk"):
        with pytest.raises(SystemExit):
            parse_args([flag])
