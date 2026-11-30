"""协作驾驶舱：星期五 ↔ 贾维斯（L0/L1/L2）的只读橙色 HUD。

设计见 docs/plans/voice/talk-collab-cockpit.md：
- 纯模型 ``CollabViewModel`` 不依赖 Tk/talk，可单测；
- ``CollabCockpitWindow`` 独占 Tk 线程，主线程只往队列投事件；
- 颜色来自 ``hud_theme.THEME_COLLAB``（荧光橙），不改其它三舱。

@author aceFelix
@since 2026-11-29
"""

# ruff: noqa: BLE001, S110
# 驾驶舱是观测层：Tk/活动台账/事件队列任何异常都不能反噬语音会话。

from __future__ import annotations

import queue
import re
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from typing import Any

from agent.ui.hud_theme import (
    FONT_LABEL,
    FONT_MONO,
    FONT_SMALL,
    FONT_TEXT,
    FONT_TITLE,
    THEME_COLLAB,
    clip,
    draw_background,
    draw_frame,
    fmt_elapsed,
    glow_text,
)

_SECRET_RE = re.compile(r"sk-[A-Za-z0-9_-]{8,}")
_WINDOW_W, _WINDOW_H = 560, 760
_MAX_TIMELINE = 200
_MAX_RAW = 500


def _safe_text(value: Any) -> str:
    """脱敏：不把 sk- 形式密钥打到 HUD。"""
    return _SECRET_RE.sub("sk-***", str(value or ""))


def _preview(value: Any, limit: int) -> str:
    """单行预览：脱敏 + 压缩空白 + 按显示宽度截断。"""
    return clip(_safe_text(" ".join(str(value or "").split())), limit)


@dataclass
class ToolRow:
    tool_id: str
    name: str
    layer: str = "L1"
    status: str = "running"
    started: float = field(default_factory=time.time)
    duration_ms: float = 0.0
    args_preview: str = ""
    result_preview: str = ""
    error: str = ""


@dataclass
class PermissionRow:
    request_id: str
    action: str
    scope: str
    risk: str
    state: str = "pending"
    expires: float = 0.0


class CollabViewModel:
    """把 SessionEvent/事件 dict 折叠成驾驶舱视图。"""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.task_id = ""
        self.goal = ""
        self.state = "idle"
        self.started = 0.0
        self.ended = 0.0
        self.voice_state = "standby"
        self.jarvis_status = "idle"
        self.model = ""
        self.workdir = ""
        self.children: dict[str, dict[str, Any]] = {}
        self.timeline: deque[dict[str, Any]] = deque(maxlen=_MAX_TIMELINE)
        self.tools: OrderedDict[str, ToolRow] = OrderedDict()
        self.permission: PermissionRow | None = None
        self.permission_history: deque[dict[str, Any]] = deque(maxlen=10)
        self.result_summary = ""
        self.result_state = ""
        self.result_log = ""
        self.metrics = {"event_count": 0, "tool_ms": 0.0, "failures": 0, "l2": 0}
        self.raw: deque[dict[str, Any]] = deque(maxlen=_MAX_RAW)
        self.raw_expanded = False

    # ---- 输入 ----

    def feed(self, event: Any) -> None:
        """接受 SessionEvent 或 dict；异常值静默忽略。"""
        try:
            if hasattr(event, "seq"):
                typ = str(getattr(event, "type", ""))
                source = str(getattr(event, "source", "system"))
                payload = dict(getattr(event, "payload", {}) or {})
                seq = int(getattr(event, "seq", 0) or 0)
                ts = float(getattr(event, "ts", time.time()) or time.time())
                task_id = getattr(event, "task_id", None)
            elif isinstance(event, dict):
                typ = str(event.get("type") or "")
                source = str(event.get("source") or "system")
                payload = dict(event.get("payload") or {})
                seq = int(event.get("seq") or 0)
                ts = float(event.get("ts") or time.time())
                task_id = event.get("task_id")
            else:
                return
        except Exception:
            return
        if not typ:
            return
        self.metrics["event_count"] += 1
        self.raw.append({
            "seq": seq,
            "ts": ts,
            "source": source,
            "type": typ,
            "task_id": task_id,
            "payload": _preview(payload, 240),
        })
        self._apply(typ, source, payload, seq, ts, task_id)

    def feed_agents(self, items: list[dict[str, Any]]) -> None:
        """活动台账快照：映射 L2 子 Agent 卡片。"""
        self.children.clear()
        for item in list(items or []):
            agent_id = str(item.get("agent_id") or item.get("id") or "")
            if not agent_id:
                continue
            self.children[agent_id] = {
                "id": agent_id,
                "type": str(item.get("role") or item.get("agent_type") or "agent"),
                "status": str(item.get("status") or "idle"),
                "duration_ms": float(item.get("elapsed_ms") or 0.0),
            }
        self.metrics["l2"] = len(self.children)

    def set_voice_state(self, state: str) -> None:
        self.voice_state = str(state or "standby")

    # ---- 折叠 ----

    def _apply(self, typ: str, source: str, payload: dict, seq: int, ts: float, task_id: Any) -> None:
        if typ == "task":
            tid = str(task_id or payload.get("task_id") or "")
            if tid and tid != self.task_id:
                self.reset()
                self.task_id = tid
                self.started = ts
            self.goal = str(payload.get("task") or self.goal or "—")
            self.state = str(payload.get("state") or "working")
            if self.state == "submitted":
                self.state = "working"
            self._timeline(source, typ, "任务提交", self.goal, ts, seq)
            return
        if typ == "progress":
            self.jarvis_status = _safe_text(payload.get("state") or "working")
            self._timeline(source, typ, "贾维斯执行", self.jarvis_status, ts, seq)
            return
        if typ == "tool_start":
            tool_id = str(payload.get("tool_id") or f"tool-{seq}")
            row = ToolRow(
                tool_id=tool_id,
                name=str(payload.get("tool") or "tool"),
                layer=str(payload.get("layer") or "L1"),
                started=ts,
                args_preview=_preview(payload.get("args_preview"), 60),
            )
            self.tools[tool_id] = row
            self._timeline(source, typ, f"工具 {row.name}", row.args_preview, ts, seq)
            return
        if typ == "tool_end":
            tool_id = str(payload.get("tool_id") or "")
            row = self.tools.get(tool_id)
            if row is None:
                row = ToolRow(tool_id=tool_id or f"tool-{seq}", name=str(payload.get("tool") or "tool"))
                self.tools[row.tool_id] = row
            row.status = str(payload.get("status") or "ok")
            row.duration_ms = float(payload.get("duration_ms") or 0.0)
            row.result_preview = _preview(payload.get("result_preview"), 80)
            row.error = _preview(payload.get("error"), 80)
            if row.status != "ok":
                self.metrics["failures"] += 1
            self.metrics["tool_ms"] += row.duration_ms
            self._timeline(
                source, typ, f"工具 {row.name}",
                f"{row.status} · {fmt_elapsed(row.duration_ms)}" + (f" · {row.error}" if row.error else ""),
                ts, seq,
            )
            return
        if typ == "agent_spawn":
            agent_id = str(payload.get("agent_id") or f"agent-{seq}")
            self.children[agent_id] = {
                "id": agent_id,
                "type": str(payload.get("agent_type") or "agent"),
                "status": "running",
                "duration_ms": 0.0,
            }
            self.metrics["l2"] = len(self.children)
            self._timeline(source, typ, "派生 L2", str(payload.get("agent_type") or ""), ts, seq)
            return
        if typ == "agent_done":
            agent_id = str(payload.get("agent_id") or "")
            child = self.children.setdefault(agent_id, {"id": agent_id, "type": "agent"})
            child["status"] = str(payload.get("status") or "done")
            child["duration_ms"] = float(payload.get("duration_ms") or 0.0)
            self._timeline(source, typ, "L2 完成", child["status"], ts, seq)
            return
        if typ == "permission_request":
            self.permission = PermissionRow(
                request_id=str(payload.get("request_id") or ""),
                action=_preview(payload.get("action"), 70),
                scope=_preview(payload.get("scope"), 50),
                risk=str(payload.get("risk") or "ask"),
                expires=time.time() + float(payload.get("ttl_s") or 60.0),
            )
            self._timeline(source, typ, "权限请求", self.permission.action, ts, seq)
            return
        if typ == "permission_response":
            allow = bool(payload.get("allow"))
            row = self.permission
            self.permission_history.append({
                "action": row.action if row else "",
                "allow": allow,
                "reason": _preview(payload.get("reason"), 40),
            })
            self.permission = None
            self._timeline(source, typ, "权限结果", "允许" if allow else "拒绝", ts, seq)
            return
        if typ == "artifact":
            self.result_state = str(payload.get("state") or "completed")
            self.result_summary = _preview(payload.get("summary"), 220)
            self.result_log = str(payload.get("log_path") or "")
            if self.result_state in ("completed", "failed", "timeout", "canceled"):
                self.state = self.result_state
                self.ended = ts
            if self.state == "failed":
                self.metrics["failures"] += 1
            self._timeline(source, typ, "任务结果", self.result_state, ts, seq)
            return
        if typ == "cancel":
            self.state = "canceled"
            self.ended = ts
            if self.permission is not None:
                self.permission.state = "canceled"
                self.permission = None
            self._timeline(source, typ, "任务取消", str(payload.get("reason") or ""), ts, seq)
            return
        if typ == "speak":
            state = str(payload.get("state") or "")
            if state:
                self.voice_state = state
            if state == "interrupted":
                self._timeline(source, typ, "语音被打断", str(payload.get("reason") or "turn_detected"), ts, seq)
            return
        # 其他事件仍进入原始流；只把非噪声事件放上时间线
        if typ not in ("transcript", "progress"):
            self._timeline(source, typ, typ, _preview(payload, 70), ts, seq)

    def _timeline(self, source: str, typ: str, title: str, detail: str, ts: float, seq: int) -> None:
        self.timeline.append({
            "seq": seq,
            "ts": ts,
            "source": source,
            "type": typ,
            "title": title,
            "detail": _safe_text(detail),
        })

    # ---- 输出 ----

    def snapshot(self) -> dict[str, Any]:
        """渲染快照（Tk 线程只读这个 dict）。"""
        now = self.ended or time.time()
        elapsed_ms = max(0.0, (now - self.started) * 1000) if self.started else 0.0
        ttl = 0.0
        if self.permission is not None:
            ttl = max(0.0, self.permission.expires - time.time())
        return {
            "task_id": self.task_id,
            "goal": self.goal,
            "state": self.state,
            "elapsed_ms": elapsed_ms,
            "voice_state": self.voice_state,
            "jarvis_status": self.jarvis_status,
            "children": list(self.children.values()),
            "timeline": list(self.timeline)[-14:],
            "tools": [
                {
                    "tool_id": row.tool_id,
                    "name": row.name,
                    "layer": row.layer,
                    "status": row.status,
                    "duration_ms": row.duration_ms,
                    "args_preview": row.args_preview,
                    "result_preview": row.result_preview,
                    "error": row.error,
                }
                for row in list(self.tools.values())[-5:]
            ],
            "permission": (
                {
                    "action": self.permission.action,
                    "scope": self.permission.scope,
                    "risk": self.permission.risk,
                    "ttl": ttl,
                }
                if self.permission is not None
                else None
            ),
            "permission_history": list(self.permission_history)[-3:],
            "result_summary": self.result_summary,
            "result_state": self.result_state,
            "result_log": self.result_log,
            "metrics": dict(self.metrics) | {"elapsed_ms": elapsed_ms},
            "raw": list(self.raw)[-6:] if self.raw_expanded else [],
            "raw_expanded": self.raw_expanded,
        }


class CollabVoiceTap:
    """UI 代理：把 on_status 同步到协作驾驶舱，其余原样转发。"""

    def __init__(self, ui: Any, window: CollabCockpitWindow) -> None:
        self._ui = ui
        self._window = window

    def __getattr__(self, name: str) -> Any:
        return getattr(self._ui, name)

    def on_status(self, status: str) -> None:
        try:
            self._window.set_voice_state(status)
        except Exception:
            pass
        return self._ui.on_status(status)


class CollabCockpitWindow:
    """独立 Tk 窗口；对外只暴露 feed/feed_agents/set_voice_state/shutdown。"""

    def __init__(self, *, topmost: bool = True) -> None:
        self._events: queue.Queue[dict[str, Any]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._closed = threading.Event()
        self._disabled = False
        self._topmost = topmost
        self._model = CollabViewModel()
        self._root: Any = None
        self._canvas: Any = None
        self._started = False
        self._hidden = False
        self._drag: tuple[int, int] | None = None
        self._observer_bound = False

    # ---- 对外接口 ----

    def feed(self, event: Any) -> None:
        """投递事件；首次 task 事件才真正创建窗口。"""
        if self._closed.is_set() or self._disabled:
            return
        typ = str(getattr(event, "type", "") or (event.get("type") if isinstance(event, dict) else ""))
        payload = dict(getattr(event, "payload", {}) or (event.get("payload") if isinstance(event, dict) else {}) or {})
        try:
            if typ == "task" and not self._started:
                self._ensure_started()
            elif typ == "task" and self._hidden:
                self._events.put({"kind": "show"})
            self._events.put({"kind": "event", "event": {"type": typ, "source": getattr(event, "source", "") or (event.get("source") if isinstance(event, dict) else ""), "payload": payload, "seq": getattr(event, "seq", 0) or (event.get("seq") if isinstance(event, dict) else 0) or 0, "ts": getattr(event, "ts", 0) or (event.get("ts") if isinstance(event, dict) else 0) or 0, "task_id": getattr(event, "task_id", None) or (event.get("task_id") if isinstance(event, dict) else None)}})
        except Exception:
            pass

    def feed_agents(self, items: list[dict[str, Any]]) -> None:
        if self._closed.is_set() or self._disabled:
            return
        self._events.put({"kind": "agents", "items": list(items or [])})

    def set_voice_state(self, state: str) -> None:
        if self._closed.is_set() or self._disabled:
            return
        self._events.put({"kind": "voice", "state": str(state or "")})

    def shutdown(self, *, wait: bool = True) -> None:
        self._unbind_observer()
        self._closed.set()
        thread = self._thread
        if thread is None:
            return
        try:
            self._events.put({"kind": "shutdown"})
        except Exception:
            return
        if wait and thread.is_alive():
            thread.join(timeout=1.5)

    # ---- Tk 线程 ----

    def _ensure_started(self) -> None:
        if self._thread is not None or self._closed.is_set():
            return
        self._thread = threading.Thread(target=self._thread_main, name="collab-cockpit", daemon=True)
        self._thread.start()
        self._started = True

    def _thread_main(self) -> None:
        try:
            import tkinter as tk
        except Exception:
            self._disabled = True
            return
        try:
            root = tk.Tk()
            root.title("FRIDAY ↔ JARVIS · 协作驾驶舱")
            root.overrideredirect(True)
            root.attributes("-topmost", bool(self._topmost))
            root.configure(bg=THEME_COLLAB.bg)
            root.geometry(self._initial_geometry(root))
            self._root = root
            canvas = tk.Canvas(root, width=_WINDOW_W, height=_WINDOW_H,
                               bg=THEME_COLLAB.bg, highlightthickness=0, bd=0)
            canvas.pack()
            self._canvas = canvas
            canvas.tag_bind("close", "<Button-1>", lambda _e: self._hide())
            canvas.tag_bind("raw", "<Button-1>", lambda _e: self._toggle_raw())
            canvas.bind("<Button-1>", self._on_press)
            canvas.bind("<B1-Motion>", self._on_drag)
            canvas.bind("<ButtonRelease-1>", self._on_release)
            self._bind_observer()
            root.after(40, self._pump)
            root.mainloop()
        except Exception:
            self._disabled = True
        finally:
            self._root = None
            self._canvas = None

    def _initial_geometry(self, root: Any) -> str:
        try:
            from agent.ui.cockpit_position import load_collab_position
            saved = load_collab_position()
        except Exception:
            saved = None
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        # 2026-11-29 用户要求：协作驾驶舱固定落在屏幕左侧。
        # 旧版本默认在右半屏，会把已保存的旧位置迁回左侧；用户在左半屏内
        # 手动拖动过的位置仍保留。
        if saved and 0 <= saved[0] < sw // 2 and 0 <= saved[1] < max(0, sh - 120):
            return f"{_WINDOW_W}x{_WINDOW_H}+{saved[0]}+{saved[1]}"
        return f"{_WINDOW_W}x{_WINDOW_H}+24+{max(0, sh - _WINDOW_H - 48)}"

    def _pump(self) -> None:
        if self._closed.is_set():
            self._destroy()
            return
        changed = False
        while True:
            try:
                item = self._events.get_nowait()
            except queue.Empty:
                break
            kind = item.get("kind")
            if kind == "shutdown":
                self._destroy()
                return
            if kind == "event":
                self._model.feed(item["event"])
                changed = True
            elif kind == "agents":
                self._model.feed_agents(item.get("items") or [])
                changed = True
            elif kind == "voice":
                self._model.set_voice_state(item.get("state") or "")
                changed = True
            elif kind == "show":
                self._show()
                changed = True
        if changed:
            self._draw()
        if self._root is not None:
            self._root.after(40, self._pump)

    def _destroy(self) -> None:
        self._unbind_observer()
        root = self._root
        if root is not None:
            try:
                root.destroy()
            except Exception:
                pass

    def _hide(self) -> None:
        self._hidden = True
        if self._root is not None:
            self._root.withdraw()

    def _show(self) -> None:
        self._hidden = False
        if self._root is not None:
            self._root.deiconify()

    def _toggle_raw(self) -> None:
        self._model.raw_expanded = not self._model.raw_expanded
        self._draw()

    def _on_press(self, event: Any) -> None:
        tags = self._canvas.gettags("current") if self._canvas else ()
        if "close" in tags or "raw" in tags:
            return
        self._drag = (event.x_root, event.y_root)

    def _on_drag(self, event: Any) -> None:
        if self._drag is None or self._root is None:
            return
        dx, dy = event.x_root - self._drag[0], event.y_root - self._drag[1]
        self._drag = (event.x_root, event.y_root)
        x, y = self._root.winfo_x() + dx, self._root.winfo_y() + dy
        self._root.geometry(f"+{x}+{y}")

    def _on_release(self, _event: Any) -> None:
        if self._root is None:
            return
        try:
            from agent.ui.cockpit_position import save_collab_position
            save_collab_position(self._root.winfo_x(), self._root.winfo_y())
        except Exception:
            pass
        self._drag = None

    def _bind_observer(self) -> None:
        if self._observer_bound:
            return
        try:
            from agent.collaboration.activity import get_activity_registry
            get_activity_registry().add_observer(self.feed_agents)
            self._observer_bound = True
        except Exception:
            pass

    def _unbind_observer(self) -> None:
        if not self._observer_bound:
            return
        self._observer_bound = False
        try:
            from agent.collaboration.activity import get_activity_registry
            get_activity_registry().remove_observer(self.feed_agents)
        except Exception:
            pass

    # ---- 绘制 ----

    def _draw(self) -> None:
        canvas = self._canvas
        if canvas is None:
            return
        state = self._model.snapshot()
        canvas.delete("all")
        draw_background(canvas, THEME_COLLAB, _WINDOW_W, _WINDOW_H)
        draw_frame(canvas, THEME_COLLAB, _WINDOW_W, _WINDOW_H)
        self._header(state)
        self._chain(state)
        self._timeline(state)
        self._permission(state)
        self._result(state)
        self._tools(state)
        self._metrics(state)
        self._raw(state)

    def _text(self, x: int, y: int, text: Any, *, font=FONT_SMALL, fill=None, anchor="w", tags=()) -> None:
        self._canvas.create_text(x, y, text=_safe_text(text), font=font,
                                 fill=fill or THEME_COLLAB.text, anchor=anchor, tags=tags)

    def _label(self, x: int, y: int, text: str) -> None:
        self._text(x, y, text, font=FONT_LABEL, fill=THEME_COLLAB.dim)

    def _header(self, state: dict) -> None:
        glow_text(self._canvas, 20, 22, "FRIDAY ↔ JARVIS // COLLAB COCKPIT",
                  theme=THEME_COLLAB, font=FONT_TITLE, anchor="w")
        self._text(540, 22, "×", font=FONT_TITLE, anchor="e", tags=("close",))
        self._label(20, 44, "TASK")
        self._text(58, 44, clip(state["goal"] or "—", 34), font=FONT_TEXT)
        self._text(20, 62, clip(f"{state['state'].upper()}  {fmt_elapsed(state['elapsed_ms'])}", 30),
                   font=FONT_MONO, fill=THEME_COLLAB.accent)

    def _chain(self, state: dict) -> None:
        y = 94
        self._text(20, y, "① 协作链", font=FONT_LABEL, fill=THEME_COLLAB.accent)
        self._text(20, y + 18, f"FRIDAY  [{state['voice_state']}]", font=FONT_TEXT)
        self._text(190, y + 18, "──delegate──▶", font=FONT_MONO, fill=THEME_COLLAB.accent_dim)
        self._text(330, y + 18, "JARVIS", font=FONT_TEXT)
        self._text(390, y + 18, f"[{state['jarvis_status']}]", font=FONT_MONO, fill=THEME_COLLAB.dim)
        self._text(20, y + 36, f"L2 ×{len(state['children'])}", font=FONT_SMALL, fill=THEME_COLLAB.dim)

    def _timeline(self, state: dict) -> None:
        self._text(20, 154, "② 时间线", font=FONT_LABEL, fill=THEME_COLLAB.accent)
        y = 176
        for row in state["timeline"]:
            mark = {"friday": "↗", "jarvis": "◷", "subagent": "◇"}.get(row["source"], "·")
            self._text(20, y, f"{mark} {clip(row['title'], 20)}", font=FONT_SMALL,
                       fill=THEME_COLLAB.text if row["type"] != "tool_end" else THEME_COLLAB.dim)
            self._text(210, y, clip(row["detail"], 44), font=FONT_SMALL, fill=THEME_COLLAB.dim)
            y += 15
            if y > 350:
                break

    def _permission(self, state: dict) -> None:
        self._text(20, 364, "④ 权限", font=FONT_LABEL, fill=THEME_COLLAB.accent)
        perm = state["permission"]
        if perm:
            self._text(20, 384, clip(f"等待确认 TTL {perm['ttl']:.0f}s", 44), font=FONT_SMALL,
                       fill=THEME_COLLAB.warn)
            self._text(20, 400, clip(perm["action"], 52), font=FONT_SMALL)
            self._text(20, 416, clip(f"{perm['risk']} · {perm['scope']}", 52), font=FONT_SMALL,
                       fill=THEME_COLLAB.dim)
        else:
            self._text(20, 384, "当前：无", font=FONT_SMALL, fill=THEME_COLLAB.dim)
        for i, item in enumerate(state["permission_history"]):
            self._text(20, 434 + i * 14,
                       f"{'允许' if item['allow'] else '拒绝'} · {clip(item['action'] or '', 38)}",
                       font=FONT_SMALL, fill=THEME_COLLAB.dim)

    def _result(self, state: dict) -> None:
        self._text(20, 482, "⑤ 结果与产物", font=FONT_LABEL, fill=THEME_COLLAB.accent)
        summary = state["result_summary"] or "—"
        self._text(20, 502, clip(summary, 62), font=FONT_SMALL)
        self._text(20, 518, clip(state["result_log"] or "", 62), font=FONT_SMALL, fill=THEME_COLLAB.dim)

    def _tools(self, state: dict) -> None:
        self._text(20, 540, "③ 工具执行", font=FONT_LABEL, fill=THEME_COLLAB.accent)
        y = 558
        for row in state["tools"]:
            self._text(20, y, f"{clip(row['name'], 14):14} {row['layer']}  {row['status']:<8} {fmt_elapsed(row['duration_ms'])}",
                       font=FONT_MONO, fill=THEME_COLLAB.text if row["status"] == "ok" else THEME_COLLAB.fail)
            y += 15

    def _metrics(self, state: dict) -> None:
        m = state["metrics"]
        self._text(20, 650,
                   f"⑥ 指标  总 {fmt_elapsed(m['elapsed_ms'])} · 工具 {fmt_elapsed(m['tool_ms'])} · 失败 {m['failures']}",
                   font=FONT_SMALL, fill=THEME_COLLAB.dim)
        self._text(20, 670, f"⑦ 语音  {state['voice_state']}", font=FONT_SMALL)

    def _raw(self, state: dict) -> None:
        label = "⑧ 原始事件流  [收起]" if state["raw_expanded"] else "⑧ 原始事件流  [展开]"
        self._text(20, 694, label, font=FONT_LABEL, fill=THEME_COLLAB.accent, tags=("raw",))
        y = 710
        for item in state["raw"]:
            self._text(20, y, f"{item['seq']:>3} {item['source']:<8} {clip(item['payload'], 54)}",
                       font=FONT_MONO, fill=THEME_COLLAB.dim)
            y += 10
