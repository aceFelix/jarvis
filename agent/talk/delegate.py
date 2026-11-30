"""星期五 → 贾维斯（L1）后台执行器与权限二次确认桥。

设计要点（见 docs/plans/voice/talk-friday-jarvis-p1.md）：
- L1 是主 Agent 级 QueryLoop，注册表由宿主注入（默认 + MCP + 宿主 + Agent/Team/Task）；
- 单飞：同一时刻只有一个任务；任务在自己的线程 + 独立 asyncio 循环里跑；
- 权限 ASK 走 PermissionBroker：星期五语音问用户，用户明确回答后返回一次性 token；
- 结果通过 on_inject 交给实时引擎排队注入，不在工具线程里直接写 WebSocket。

@author aceFelix
@since 2026-11-29
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from agent.core.context import ToolContext
from agent.core.orchestrator import ToolOrchestrator
from agent.core.query_loop import QueryLoop
from agent.core.tool import ToolRegistry
from agent.permissions.checker import PermissionChecker
from agent.permissions.modes import parse_mode
from agent.permissions.rules import RuleSet, load_rules
from agent.prompts.system import build_system_prompt
from agent.talk.collab_store import SessionEvent, SessionEventStore

_log = logging.getLogger(__name__)


@dataclass
class DelegateConfig:
    """委派运行参数；默认关闭，由 settings 注入。"""

    enabled: bool = False
    timeout_s: float = 120.0
    max_l2_agents: int = 3
    summary_chars: int = 400
    permission_ttl_s: float = 60.0

    @classmethod
    def from_settings(cls, settings: Any) -> DelegateConfig:
        """从 Settings 读取 [realtime_talk] 字段；缺省保持安全默认。"""
        return cls(
            enabled=bool(getattr(settings, "realtime_delegate_enabled", False)),
            timeout_s=float(getattr(settings, "realtime_delegate_timeout_s", 120.0)),
            max_l2_agents=int(getattr(settings, "realtime_delegate_max_l2_agents", 3)),
            summary_chars=int(getattr(settings, "realtime_delegate_summary_chars", 400)),
            permission_ttl_s=float(
                getattr(settings, "realtime_delegate_permission_ttl_s", 60.0)
            ),
        )


class PermissionBroker:
    """把工具层的同步 ask_user 变成“星期五语音问用户”的桥。

    工作线程调用 ``request()`` 会阻塞等待；实时引擎线程收到用户转写后调用
    ``feed_user_text()`` 解析并放行/拒绝。超时默认拒绝。
    """

    _ALLOW_EXACT = ("可以", "行", "同意", "允许", "确认", "好", "没问题", "yes", "y", "ok", "okay")
    _ALLOW_PREFIX = ("可以", "同意", "允许", "确认", "没问题")
    _DENY = ("不可以", "不行", "不要", "拒绝", "别", "不", "no", "n", "cancel")

    def __init__(
        self,
        *,
        ask_callback: Callable[[str], None],
        ttl_s: float = 60.0,
        on_event: Callable[[SessionEvent], None] | None = None,
    ) -> None:
        self._ask_callback = ask_callback
        self._ttl_s = max(0.05, float(ttl_s))
        self._on_event = on_event
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[threading.Event, dict[str, Any]]] = {}
        self._secret = secrets.token_bytes(32)
        self.last_token: str = ""

    def request(self, *, task_id: str, action: str, scope: str = "", risk: str = "ask") -> bool:
        """发起一次确认；返回是否允许。超时/取消/模糊回答都拒绝。"""
        request_id = uuid.uuid4().hex
        done = threading.Event()
        state: dict[str, Any] = {"allow": False, "answer": "", "expires": time.time() + self._ttl_s}
        with self._lock:
            self._pending[request_id] = (done, state)
        question = self._build_question(action, scope)
        self._emit(
            "permission_request",
            {
                "request_id": request_id,
                "task_id": task_id,
                "action": action,
                "scope": scope,
                "risk": risk,
                "ttl_s": self._ttl_s,
                "question": question,
            },
        )
        # 由实时引擎把问题排进注入队列；这里是跨线程调用，引擎侧必须线程安全。
        try:
            self._ask_callback(question)
        except Exception:  # noqa: BLE001 - 回调失败按拒绝处理
            _log.warning("permission ask callback failed", exc_info=True)
            self._resolve(request_id, False, "callback_error")
            return False

        done.wait(self._ttl_s + 0.2)
        with self._lock:
            self._pending.pop(request_id, None)
        if not done.is_set():
            state["answer"] = "timeout"
            self._emit("permission_response", {"request_id": request_id, "allow": False, "reason": "timeout"})
            return False
        if not state.get("allow"):
            return False
        # 一次性 token：绑定 request_id + task_id + 动作哈希 + 过期时间。
        token = self._make_token(request_id, task_id, action, float(state["expires"]))
        self.last_token = token
        self._emit(
            "permission_response",
            {
                "request_id": request_id,
                "allow": True,
                "token": token,
                "expires": state["expires"],
            },
        )
        return True

    def feed_user_text(self, text: str) -> bool:
        """实时引擎收到用户转写时调用；命中当前请求返回 True。"""
        normalized = (text or "").strip().lower()
        if not normalized:
            return False
        with self._lock:
            if not self._pending:
                return False
            request_id = next(iter(self._pending))
            _done, _state = self._pending[request_id]
        if any(w in normalized for w in self._DENY):
            self._resolve(request_id, False, text)
            return True
        if normalized in self._ALLOW_EXACT or any(
            normalized.startswith(w) for w in self._ALLOW_PREFIX
        ):
            self._resolve(request_id, True, text)
            return True
        # 模糊回答不作为授权，继续等；TTL 到期由 request() 兜底拒绝。
        return True

    def cancel_all(self) -> None:
        """任务取消/会话退出：所有待确认请求立即拒绝。"""
        with self._lock:
            items = list(self._pending.items())
        for request_id, (done, state) in items:
            self._resolve(request_id, False, "canceled")

    def _resolve(self, request_id: str, allow: bool, answer: str) -> None:
        with self._lock:
            item = self._pending.get(request_id)
        if not item:
            return
        done, state = item
        state["allow"] = allow
        state["answer"] = answer
        done.set()

    def _make_token(self, request_id: str, task_id: str, action: str, expires: float) -> str:
        action_hash = hashlib.sha256(action.encode("utf-8")).hexdigest()
        message = f"{request_id}|{task_id}|{action_hash}|{expires:.3f}".encode()
        return hmac.new(self._secret, message, hashlib.sha256).hexdigest()

    def _build_question(self, action: str, scope: str) -> str:
        # 语音里只念动作摘要，避免把整段 JSON/diff 念给用户。
        action = " ".join((action or "").split())[:180]
        scope = " ".join((scope or "").split())[:120]
        if scope:
            return f"后台任务需要确认：{action}（范围：{scope}）。可以说“可以”或“不可以”。"
        return f"后台任务需要确认：{action}。可以说“可以”或“不可以”。"

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._on_event is None:
            return
        try:
            self._on_event(
                SessionEvent(
                    seq=0,
                    ts=time.time(),
                    task_id=str(payload.get("task_id") or "") or None,
                    source="jarvis",
                    type=event_type,
                    payload=payload,
                    visibility="voice",
                )
            )
        except Exception:  # noqa: BLE001 - 事件回调失败不影响主流程
            _log.debug("permission event callback failed", exc_info=True)


class _DelegateUI:
    """QueryLoop 用的最小 UI：中间输出丢弃，工具事件外抛，ask_user 走权限桥。"""

    def __init__(
        self,
        broker: PermissionBroker,
        task_id: str,
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self._broker = broker
        self._task_id = task_id
        self._on_event = on_event
        self._started: dict[str, float] = {}
        self._chunks: list[str] = []

    def assistant_text(self, text: str) -> None:
        if text:
            self._chunks.append(text)

    def assistant_thinking(self, text: str) -> None:
        return None

    def end_thinking(self) -> None:
        return None

    def tool_use(self, tool_name: str, tool_input: dict[str, Any], tool_use_id: str) -> None:
        self._started[tool_use_id] = time.monotonic()
        self._emit("tool_start", {
            "tool": tool_name,
            "tool_id": tool_use_id,
            "layer": "L1",
            "args_preview": _short_json(tool_input, 120),
        })

    def tool_result(self, tool_name: str, tool_use_id: str, content: str, *, is_error: bool = False) -> None:
        started = self._started.pop(tool_use_id, None)
        duration_ms = (time.monotonic() - started) * 1000 if started else 0.0
        self._emit("tool_end", {
            "tool": tool_name,
            "tool_id": tool_use_id,
            "layer": "L1",
            "status": "error" if is_error else "ok",
            "duration_ms": round(duration_ms, 1),
            "result_preview": _preview_text(content, 200),
        })

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._on_event is None:
            return
        try:
            self._on_event(event_type, payload)
        except Exception:  # noqa: BLE001 - 观测失败不影响任务
            return

    def info(self, text: str) -> None:
        return None

    def warn(self, text: str) -> None:
        _log.warning("delegate warn: %s", text)

    def error(self, text: str) -> None:
        _log.warning("delegate error: %s", text)

    def ask_user(self, prompt: str) -> str:
        # 从 orchestrator 的提示里取动作摘要（不追求完美，权限桥另有完整事件）。
        return "y" if self._broker.request(task_id=self._task_id, action=prompt) else "n"

    @property
    def text(self) -> str:
        return "".join(self._chunks)


class DelegateRunner:
    """L1 贾维斯执行器：单飞、后台线程、全量注册表、结果回调。"""

    def __init__(
        self,
        *,
        provider: Any,
        registry: ToolRegistry,
        workdir: str,
        settings: Any = None,
        launch_workdir: str = "",
        config: DelegateConfig | None = None,
        on_inject: Callable[[str], None] | None = None,
        on_event: Callable[[SessionEvent], None] | None = None,
        loop_factory: Callable[[], Any] | None = None,
        provider_factory: Callable[[], Any] | None = None,
        context_provider: Callable[[], list[str]] | None = None,
    ) -> None:
        self._provider = provider
        self._provider_factory = provider_factory
        self._registry = registry
        self._workdir = workdir or "."
        self._settings = settings
        self._launch_workdir = str(launch_workdir or "")
        self._config = config or DelegateConfig.from_settings(settings)
        self._on_inject = on_inject or (lambda _text: None)
        self._on_event = on_event
        self._loop_factory = loop_factory
        self._context_provider = context_provider
        self.store = SessionEventStore()
        self._lock = threading.Lock()
        self._busy = False
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._worker_loop: asyncio.AbstractEventLoop | None = None
        self._abort_event: asyncio.Event | None = None
        self._current_task_id: str = ""
        self._broker = PermissionBroker(
            ask_callback=self._ask_user,
            ttl_s=self._config.permission_ttl_s,
            on_event=self._broker_event,
        )

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._busy

    @property
    def broker(self) -> PermissionBroker:
        return self._broker

    async def delegate(self, task: str) -> dict[str, Any]:
        """接受任务并立即返回；后台线程负责执行。"""
        if not self._config.enabled:
            return {"error": "委派未启用"}
        task = (task or "").strip()
        if not task:
            return {"error": "任务为空"}
        with self._lock:
            if self._busy:
                return {"result": "busy"}
            self._busy = True
            self._cancel.clear()
        task_id = uuid.uuid4().hex[:12]
        self._current_task_id = task_id
        recent_turns: list[str] = []
        if self._context_provider is not None:
            try:
                recent_turns = list(self._context_provider() or [])[-3:]
            except Exception:  # noqa: BLE001 - 上下文读失败不阻断委派
                recent_turns = []
        self._emit("task", task_id, {"state": "submitted", "task": task})
        self._thread = threading.Thread(
            target=self._thread_main,
            args=(task_id, task, recent_turns),
            name=f"jarvis-delegate-{task_id}",
            daemon=True,
        )
        self._thread.start()
        return {"result": "accepted", "task_id": task_id}

    def cancel(self, reason: str = "user") -> None:
        """请求取消当前任务；幂等。"""
        self._cancel.set()
        self._broker.cancel_all()
        loop = self._worker_loop
        event = self._abort_event
        if loop is not None and event is not None:
            try:
                loop.call_soon_threadsafe(event.set)
            except RuntimeError:
                pass
        with self._lock:
            self._emit("cancel", None, {"reason": reason})

    def _ask_user(self, question: str) -> None:
        # 由引擎实现为线程安全的注入队列。
        self._on_inject(question)

    def _broker_event(self, event: SessionEvent) -> None:
        """权限桥事件转存到统一事件流，供驾驶舱/日志消费。"""
        self._emit(event.type, event.task_id, event.payload, visibility=event.visibility)

    def _ui_event(self, event_type: str, payload: dict[str, Any]) -> None:
        """L1 工具开始/结束事件（由 _DelegateUI 从 worker 线程回调）。"""
        self._emit(event_type, self._current_task_id, payload)

    def _thread_main(self, task_id: str, task: str, recent_turns: list[str]) -> None:
        loop = asyncio.new_event_loop()
        self._worker_loop = loop
        asyncio.set_event_loop(loop)
        self._abort_event = asyncio.Event()
        if self._cancel.is_set():
            self._abort_event.set()
        try:
            result = loop.run_until_complete(self._run_task(task_id, task, recent_turns))
        except Exception as exc:  # noqa: BLE001 - 后台失败必须转成语音可读结果
            _log.exception("delegate task failed")
            result = {"state": "failed", "summary": f"后台执行失败：{exc}"}
            self._emit("artifact", task_id, result, visibility="all")
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            finally:
                loop.close()
                self._worker_loop = None
                self._abort_event = None
        summary = str(result.get("summary") or "").strip()
        if summary and not self._cancel.is_set():
            self._on_inject(f"后台任务已完成：{summary}")
        with self._lock:
            self._busy = False

    async def _run_task(self, task_id: str, task: str, recent_turns: list[str] | None = None) -> dict[str, Any]:
        if self._cancel.is_set():
            self._emit("artifact", task_id, {"state": "canceled", "summary": ""})
            return {"state": "canceled", "summary": ""}
        if self._loop_factory is not None:
            qloop = self._loop_factory()
        else:
            qloop = self._build_query_loop(self._provider_for_worker(), recent_turns)
        ui = _DelegateUI(
            self._broker,
            task_id,
            on_event=lambda typ, payload: self._ui_event(typ, payload),
        )
        ctx = ToolContext(
            workdir=self._workdir,
            messages=[],
            abort_event=self._abort_event or asyncio.Event(),
            permission_mode=str(getattr(self._settings, "permission_mode", "default")),
            ui=ui,
            settings=self._settings,
            extra={
                "task_id": task_id,
                "delegate": True,
                "max_l2_agents": int(self._config.max_l2_agents),
            },
        )
        self._emit("progress", task_id, {"state": "working"})
        try:
            await asyncio.wait_for(qloop.run(task, ctx), timeout=self._config.timeout_s)
            if self._cancel.is_set():
                # 用户已退下/取消：即使最后一轮刚好跑完，也不再产出 completed 结果，
                # 避免会话结束后又冒出“任务完成”的播报（2026-11-29 实机）。
                self._emit("artifact", task_id, {"state": "canceled", "summary": ""})
                return {"state": "canceled", "summary": ""}
            text = _last_assistant_text(ctx.messages) or ui.text
            summary = _truncate(text, self._config.summary_chars)
            self._emit("artifact", task_id, {"state": "completed", "summary": summary})
            return {"state": "completed", "summary": summary}
        except TimeoutError:
            self._emit("artifact", task_id, {"state": "timeout", "summary": "任务超时，已停止。"})
            return {"state": "timeout", "summary": "任务超时，已停止。"}
        except asyncio.CancelledError:
            self._emit("artifact", task_id, {"state": "canceled", "summary": ""})
            return {"state": "canceled", "summary": ""}
        except Exception as exc:  # noqa: BLE001
            self._emit("artifact", task_id, {"state": "failed", "summary": f"执行失败：{exc}"})
            return {"state": "failed", "summary": f"执行失败：{exc}"}

    def _build_query_loop(self, provider: Any | None = None, recent_turns: list[str] | None = None) -> QueryLoop:
        mode = parse_mode(getattr(self._settings, "permission_mode", "default"))
        # 与文本模式主贾维斯同源：加载用户的 permissions.yaml；空 RuleSet 会让
        # “直接对话能过、委派后被卡”成为两套权限口径（2026-11-30 对齐）。
        rules = RuleSet()
        permissions_file = str(getattr(self._settings, "permissions_file", "") or "")
        if permissions_file:
            try:
                rules = rules.merge(load_rules(permissions_file))
            except Exception:  # noqa: BLE001 - 规则文件坏了不能阻断委派
                _log.warning("delegate permissions load failed", exc_info=True)
        checker = PermissionChecker(rules=rules, mode=mode)
        orchestrator = ToolOrchestrator(
            registry=self._registry,
            permission_checker=checker,
        )
        system = build_system_prompt(
            self._workdir,
            self._registry,
            settings=self._settings,
        )
        if self._launch_workdir and self._launch_workdir != self._workdir:
            system += (
                f"\n当前工作区（文件操作以此为准）：{self._workdir}。"
                f"用户本次启动 jarvis 的目录：{self._launch_workdir}。"
                "被问到“当前目录”时先说明启动目录，再说明工作区，不要混用。"
            )
        # 外部应用/URL 的“打开”是一次性动作：成功启动就是完成。
        # 2026-11-30 实机：打开 B 站 294ms 已成功，L1 又用 Get-Process + sleep
        # 轮询窗口标题 3 次，整整多花 22s；这类任务不需要二次验收。
        system += (
            "\n打开网站/应用/文件类任务：启动命令返回成功后立即总结；"
            "不要用 Get-Process、sleep、截图或重复命令轮询窗口/进程，"
            "只有启动命令真正报错时才重试一次。"
            "打开网页必须让 URL 作为启动目标（如 cmd /c start \"\" \"<URL>\"）；"
            "不要写 firefox.exe 这类可执行名，它可能不在 PATH，start 仍会返回 0。"
        )
        if recent_turns:
            system += "\n# 本次委派上下文\n最近用户请求（从旧到新，仅作约束参考）：\n"
            system += "\n".join(f"- {turn}" for turn in recent_turns if turn)
            system += "\n不要重复询问已经明确的参数；任务描述与这些上下文冲突时，以本次 task 为准。"
        return QueryLoop(
            provider=provider or self._provider,
            registry=self._registry,
            orchestrator=orchestrator,
            system=system,
            max_iterations=25,
            deferred_loading=bool(getattr(self._settings, "tools_deferred_loading", True)),
        )

    def _provider_for_worker(self) -> Any:
        """为后台线程构造独立 provider，避免复用绑定在主事件循环上的客户端。

        注：provider 通常持有 AsyncOpenAI/httpx client，跨事件循环复用会报
        “bound to a different event loop”。有 settings 时在 worker 线程内重建；
        无 settings（测试/嵌入）时才回退到注入的 provider。
        """
        if self._provider_factory is not None:
            return self._provider_factory()
        if self._settings is not None:
            try:
                from agent.bootstrap import _build_provider, _model_type_for

                return _build_provider(
                    self._settings,
                    model_type=_model_type_for(self._settings),
                )
            except Exception:  # noqa: BLE001 - 重建失败回退共享 provider
                _log.warning("delegate provider rebuild failed; fallback", exc_info=True)
        return self._provider

    def _emit(self, event_type: str, task_id: str | None, payload: dict[str, Any], *, visibility: str = "all") -> None:
        try:
            event = self.store.append(
                source="jarvis",
                type=event_type,
                payload=payload,
                task_id=task_id,
                visibility=visibility,
            )
        except Exception:  # noqa: BLE001 - 事件写失败只丢观测，不影响任务
            return
        if self._on_event is not None:
            try:
                self._on_event(event)
            except Exception:  # noqa: BLE001 - 回调失败只丢观测
                _log.debug("delegate event callback failed", exc_info=True)


def _last_assistant_text(messages: list[Any]) -> str:
    for message in reversed(messages):
        if getattr(message, "role", None) != "assistant":
            continue
        getter = getattr(message, "get_text", None)
        if callable(getter):
            text = getter() or ""
            if text.strip():
                return text.strip()
        text = getattr(message, "text", None)
        if isinstance(text, str) and text.strip():
            return text.strip()
    return ""


def _truncate(text: str, limit: int) -> str:
    text = (text or "").strip()
    limit = max(20, int(limit))
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _preview_text(value: Any, limit: int) -> str:
    return _truncate(" ".join(str(value or "").split()), limit)


def _short_json(value: Any, limit: int) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    except Exception:  # noqa: BLE001 - 参数不是 JSON 时退回 repr
        text = str(value)
    return _preview_text(text, limit)
