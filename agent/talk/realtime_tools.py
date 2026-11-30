"""实时双工语音的 Function Calling 工具层 —— /talk 专用。

2026-09 从 [realtime_talk.py](realtime_talk.py) 拆出（原文件 820 行已超
800 行上限，需先拆再改）。本模块集中三件职责：

1. 内置工具定义（``BUILTIN_TOOLS``）：时间查询、目录列表、结束对话等语音场景专用工具
2. 工具装配（``build_all_tools``）：把 ToolRegistry 全部工具转成 realtime API 格式
3. 工具执行（``execute_tool``）：内置工具 → ToolRegistry 工具的两级分派

realtime_talk.py 只保留会话生命周期与音频链路的职责。

@author aceFelix
"""

from __future__ import annotations

import json
import os
import re
import webbrowser
from pathlib import Path
from typing import Any, Callable

# ---- Function Calling 内置工具 ----
# 实时语音场景适用的工具集合，通过 session.update 注册给模型。
# 模型自主判断是否需要调用工具获取实时信息（如时间、日期）。
BUILTIN_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "获取当前的日期、时间、星期几。当用户询问时间、日期、星期、几号时调用此工具。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_url",
            "description": (
                "在系统默认浏览器中打开一个网址。用户明确要求打开网站/网页时"
                "直接调用，不要委派给贾维斯；只接受 http/https。需要页面操作、"
                "搜索或登录时才走 delegate_task。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "要打开的 http/https 网址"}
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_directory",
            "description": (
                "列出当前工作区（默认是用户启动 jarvis 的项目目录）下的文件和子目录。"
                "用户问“当前目录有什么”“列出文件”时直接调用，不要委派给贾维斯。"
                "只允许查看工作区内部；其他目录交给 delegate_task。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "可选目录路径；省略时使用用户启动 jarvis 的目录",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "end_conversation",
            "description": "结束当前对话并退出。**只有**用户明确说出“退下”“再见”“拜拜”“不聊了”“去忙”“晚安”“结束”等完整结束语时才调用；用户只说“好”“行”“先”“嗯”等短句，或转写明显不通顺（如 Among/人上）时不要调用，先问清意思。调用时同时用一句简短口语告别；若返回 continue，说明用户并未要求结束：不要告别，也不要解释规则，自然继续对话。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
]

# 委派工具：仅在 [realtime_talk] delegate_enabled=true 时注册；默认不出现，
# 避免实时模型多一个诱因、也保证关闭开关时行为与当前完全一致。
DELEGATE_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "delegate_task",
        "description": (
            "把需要多步操作、文件读写、命令执行、网页检索整理或实时模型无法直接完成的任务，"
            "交给后台全职管家执行；执行完会用一句话把结果告诉你。"
            "能直接回答的简单问题不要调用；查当前目录请直接调用 list_directory，"
            "打开网站请直接调用 open_url。"
            "调用时先用一句口语告诉用户『收到，我去办』。"
            "不要用它查询任务结果、轮询 task_id 或反复委派同一个任务；结果会自动播报。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "完整、可独立执行的任务描述，包含目标与必要上下文",
                }
            },
            "required": ["task"],
        },
    },
}

# 工具执行结果最大字符数：语音播报场景下超长输出无意义，截断保护上下文
_MAX_RESULT_CHARS = 4000


def execute_builtin_tool(
    name: str,
    args: dict[str, Any],
    *,
    workdir: str = "",
    launch_workdir: str = "",
) -> str:
    """执行内置工具函数，返回 JSON 格式的结果字符串。

    实时语音场景下工具执行在本地同步完成，不经过 ToolRegistry 权限系统，
    因为用户已在语音交互中，工具仅限只读信息查询类。
    @author aceFelix
    """
    from datetime import datetime

    if name == "get_current_time":
        now = datetime.now()
        weekdays = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
        return json.dumps({
            "datetime": now.strftime("%Y-%m-%d %H:%M:%S"),
            "date": now.strftime("%Y年%m月%d日"),
            "time": now.strftime("%H:%M"),
            "weekday": weekdays[now.weekday()],
            "timestamp": int(now.timestamp()),
        }, ensure_ascii=False)

    if name == "open_url":
        return _open_url(args)

    if name == "list_directory":
        return _list_directory(args, workdir=workdir, launch_workdir=launch_workdir)

    return json.dumps({"error": f"未知工具: {name}"}, ensure_ascii=False)


def _open_url(args: dict[str, Any]) -> str:
    """用系统默认浏览器打开网址；不再拼 firefox.exe 命令（可能不在 PATH）。"""
    url = str(args.get("url") or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        return json.dumps({"error": "只允许打开 http/https 网址"}, ensure_ascii=False)
    try:
        opened = bool(webbrowser.open(url, new=2))
    except Exception:
        opened = False
    if not opened and hasattr(os, "startfile"):
        try:
            os.startfile(url)  # type: ignore[attr-defined]
            opened = True
        except Exception:
            opened = False
    if not opened:
        return json.dumps({"error": "系统默认浏览器启动失败"}, ensure_ascii=False)
    return json.dumps({"result": "opened", "url": url, "browser": "default"}, ensure_ascii=False)


def _looks_like_delegate_poll(task: str) -> bool:
    """识别“查任务结果/轮询 task_id”的伪任务，避免自我循环委派。"""
    text = task.lower()
    has_id = "task_id" in text or "任务id" in text
    has_result = any(word in text for word in ("执行结果", "任务结果", "获取结果", "查询结果", "轮询"))
    return has_id and has_result


def _list_directory(
    args: dict[str, Any],
    *,
    workdir: str,
    launch_workdir: str,
) -> str:
    """只读目录列表；限制在会话 workdir 内，避免绕过权限读全盘。"""
    # 默认基准必须是会话 workdir：安全启动目录已被提升为 workdir；
    # 系统目录启动时 workdir 是兜底工作区，不能拿 launch_workdir 去读 C:\Windows。
    roots = [Path(workdir).expanduser().resolve()] if workdir else []
    base = Path(workdir or launch_workdir or os.getcwd()).expanduser().resolve()
    if not roots:
        roots = [base]
    raw = str(args.get("path") or "").strip()
    target = Path(raw).expanduser() if raw else base
    if not target.is_absolute():
        target = base / target
    try:
        target = target.resolve()
    except OSError as exc:
        return json.dumps({"error": f"路径无效: {exc}"}, ensure_ascii=False)
    if roots and not any(target == root or root in target.parents for root in roots):
        return json.dumps({
            "error": "只能查看工作区内部；其他目录请交给 delegate_task 并走权限确认。",
        }, ensure_ascii=False)
    if not target.exists() or not target.is_dir():
        return json.dumps({"error": f"目录不存在: {target}"}, ensure_ascii=False)
    entries: list[dict[str, str]] = []
    try:
        for entry in sorted(os.scandir(target), key=lambda e: (not e.is_dir(), e.name.lower())):
            entries.append({"name": entry.name, "type": "dir" if entry.is_dir() else "file"})
            if len(entries) >= 100:
                break
    except OSError as exc:
        return json.dumps({"error": f"读取目录失败: {exc}"}, ensure_ascii=False)
    return json.dumps({
        "path": str(target),
        "workdir": str(Path(workdir).resolve()) if workdir else "",
        "launch_workdir": str(Path(launch_workdir).resolve()) if launch_workdir else "",
        "entries": entries,
        "truncated": len(entries) >= 100,
    }, ensure_ascii=False)


def build_all_tools(workdir: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """从默认 ToolRegistry 构建工具集，转换为 realtime API tools 格式。

    接入所有工具（包括写操作），但排除以下不适用于语音场景的工具：
    - AskUser：需要键盘输入，语音场景无法使用

    高风险操作的安全性通过两层保障：
    1. instructions 引导模型对高风险操作先语音询问用户确认
    2. 代码层面 check_permissions 返回 deny 的操作拒绝执行

    Args:
        workdir: 工作目录，用于工具执行时的 ToolContext。

    Returns:
        (tools_schema, tool_map) 元组：
        - tools_schema: 符合 realtime API 格式的工具定义列表
        - tool_map: 工具名 → Tool 对象映射，用于 function_call 执行

    @author aceFelix
    """
    try:
        from agent.core.tool import build_default_registry
        registry = build_default_registry()
    except Exception:
        return [], {}

    tools_schema: list[dict[str, Any]] = []
    tool_map: dict[str, Any] = {}

    # 语音场景不适用的工具（需要键盘输入或 GUI 交互）
    _EXCLUDED_TOOLS = {"AskUser"}

    for tool in registry.all():
        # 排除不适合语音场景的工具
        if tool.name in _EXCLUDED_TOOLS:
            continue

        tools_schema.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.input_schema or {"type": "object", "properties": {}},
            },
        })
        tool_map[tool.name] = tool

    return tools_schema, tool_map


# Function Calling 函数名合法性约束（与 OpenAI 实时协议一致的安全子集）：
# 仅允许 [a-zA-Z0-9_-]，最长 64 字符。MCP 工具名形如 mcp__{server}__{tool}，
# 若上游工具名含中文/空格/点号或超长，注册给服务端后可能让模型的受限解码
# 停滞（响应创建后无任何输出，无 error 事件）。注册前统一清洗成合法别名。
_TOOL_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def sanitize_tools_for_realtime(
    tools: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """清洗工具 schema 的函数名，返回 (清洗后的 schema, 别名→原名 映射)。

    名字合法则原样保留（别名映射为空时行为零变化）；不合法则替换非法字符
    为 ``_``、截断至 64 字符，并保证会话内唯一。模型按别名发起 function_call，
    执行层经 alias_map 还原原名分派。

    Args:
        tools: 符合 realtime API 格式的工具定义列表。

    Returns:
        (clean_schema, alias_map) 元组；alias_map 仅在存在非法名时非空。

    @author aceFelix
    """
    clean: list[dict[str, Any]] = []
    alias_map: dict[str, str] = {}
    used: set[str] = set()
    for tool in tools:
        fn = (tool.get("function") or {}).get("name", "")
        if isinstance(fn, str) and _TOOL_NAME_RE.match(fn):
            used.add(fn)
            clean.append(tool)
            continue
        # 构造合法别名
        base = re.sub(r"[^a-zA-Z0-9_-]", "_", str(fn))[:64].strip("_")
        if not base:
            base = "tool"
        alias = base
        n = 2
        while alias in used:
            suffix = f"_{n}"
            alias = base[: 64 - len(suffix)] + suffix
            n += 1
        used.add(alias)
        alias_map[alias] = str(fn)
        new_tool = dict(tool)
        new_fn = dict(new_tool.get("function") or {})
        new_fn["name"] = alias
        new_tool["function"] = new_fn
        clean.append(new_tool)
    return clean, alias_map


async def execute_tool(
    name: str,
    args: dict[str, Any],
    *,
    registry_tool_map: dict[str, Any],
    workdir: str,
    ui: Any,
    on_end_conversation: Callable[[], None] | None = None,
    allow_end: Callable[[], bool] | None = None,
    tool_alias_map: dict[str, str] | None = None,
    delegate_runner: Any = None,
    launch_workdir: str = "",
    capability_router: Any = None,
) -> str:
    """执行 Function Calling 工具，返回 JSON 格式的结果字符串。

    执行顺序：
    1. 内置工具（get_current_time 等同步快速工具）
    2. ToolRegistry 工具（FileRead、Glob、Bash、FileWrite 等全部工具）

    安全策略：
    - instructions 引导模型对高风险操作先语音询问用户确认
    - check_permissions 返回 deny 的操作拒绝执行
    - 工具结果超长时截断，避免语音播报过长

    Args:
        name: 工具名。
        args: 工具参数。
        registry_tool_map: 工具名 → Tool 对象映射（由 build_all_tools 产出）。
        workdir: 工作目录，用于 ToolContext。
        ui: UI 适配器，透传给工具用于交互反馈。
        on_end_conversation: end_conversation 触发时的回调，由会话层设置
            优雅停止宽限期（工具层不直接持有会话状态）。
        allow_end: end_conversation 的意图门。返回 False 时拒绝执行，并把
            原因作为工具结果回给模型（防模型把“停一下”当“退下”）。
        tool_alias_map: sanitize_tools_for_realtime 产出的别名→原名映射，
            模型以别名调用时先还原再分派（通常为 None，无清洗时零开销）。

    @author aceFelix
    """
    # 0. 委派工具：只在 runner 注入时可用；未启用时返回明确错误，不伪装成功。
    if name == "delegate_task":
        if delegate_runner is None:
            return json.dumps({"error": "委派未启用"}, ensure_ascii=False)
        task = str(args.get("task") or "").strip()
        if not task:
            return json.dumps({"error": "任务为空"}, ensure_ascii=False)
        # 高置信度直带能力不允许绕道委派：返回结构化提示，模型下一轮调用直带工具。
        if capability_router is not None:
            decision = capability_router.route(task)
            if decision.action == "direct":
                return json.dumps({
                    "result": "direct_required",
                    "tool": decision.tool,
                    "message": f"这个任务请直接调用 {decision.tool}，不要委派。",
                }, ensure_ascii=False)
            if decision.action == "ask":
                return json.dumps({
                    "result": "need_clarification",
                    "message": "任务缺少必要参数，请先向用户确认。",
                }, ensure_ascii=False)
        # 硬门：实时模型不能把 delegate_task 当“查任务结果”用。
        # 2026-11-29 实机：模型拿到 task_id 后反复委派“获取任务ID…结果”，
        # 后台贾维斯去全盘 grep，越查越久；结果其实会自动播报。
        if _looks_like_delegate_poll(task):
            return json.dumps({
                "result": "busy",
                "message": "不要用 delegate_task 查询/轮询任务结果；后台完成后会自动播报。",
            }, ensure_ascii=False)
        result = await delegate_runner.delegate(task)
        if result.get("result") == "accepted":
            # 不把 task_id 交给实时模型：它会误以为要轮询/查任务结果（2026-11-29 实机）。
            return json.dumps({
                "result": "accepted",
                "message": "已交给后台贾维斯；完成后会自动播报，不要再次委派或轮询结果。",
            }, ensure_ascii=False)
        if result.get("result") == "busy":
            return json.dumps({
                "result": "busy",
                "message": "贾维斯还在处理上一个任务；不要重复委派，等结果自动播报。",
            }, ensure_ascii=False)
        return json.dumps(result, ensure_ascii=False)

    # 1. 内置工具
    builtin_names = {t["function"]["name"] for t in BUILTIN_TOOLS}
    if name in builtin_names:
        # end_conversation 需要停止会话循环（等待告别语音播放后再停）
        if name == "end_conversation":
            if allow_end is not None and not allow_end():
                # 只回中性标记，不回可被照念的规则句：旧实现把“用户没有明确说…”
                # 作为工具结果，模型会把它原封不动念给用户（2026-11-26 实机），
                # 表现成“教训用户该怎么说话”。
                return json.dumps({"result": "continue"}, ensure_ascii=False)
            if on_end_conversation is not None:
                on_end_conversation()
            return json.dumps({"result": "好的，我先退下了。需要时随时叫我。"}, ensure_ascii=False)
        return execute_builtin_tool(
            name,
            args,
            workdir=workdir,
            launch_workdir=launch_workdir,
        )

    # 2. ToolRegistry 工具（先还原注册前的清洗别名，如 mcp__ 工具被改名的情况）
    if tool_alias_map:
        name = tool_alias_map.get(name, name)
    if name in registry_tool_map:
        tool = registry_tool_map[name]
        try:
            from agent.core.context import ToolContext
            ctx = ToolContext(
                workdir=workdir,
                messages=[],
                permission_mode="yolo",
                ui=ui,
            )

            # 权限检查：deny 拒绝，ask/allow 放行
            # 高风险操作的确认由模型通过 instructions 引导处理
            try:
                perm = tool.check_permissions(args, ctx)
                if hasattr(perm, "action") and perm.action == "deny":
                    reason = getattr(perm, "reason", "安全策略拒绝")
                    return json.dumps(
                        {"error": f"操作被安全策略拒绝: {reason}"},
                        ensure_ascii=False,
                    )
            except Exception:
                pass

            # 能力前置门：语音链路自己拼工具调度，不经 ToolOrchestrator，所以主
            # 会话加的拦不在这里生效。缺件时直接给回结构化错误，而不是让工具跑
            # 出一个堆栈文本——语音模型拿到「unknown error」会倾向于编一个听得
            # 过去的理由（“页面我没打开但功能应该是正常的”），拿到缺什么 + 补法才会如实告知。
            # @author aceFelix
            try:
                from agent.capabilities import tool_block_reason

                blocked = tool_block_reason(name)
            except Exception:  # noqa: BLE001 - 自检故障不拦正常调用
                blocked = ""
            if blocked:
                return json.dumps(
                    {
                        "error": blocked,
                        "retry": False,
                        "instruction": "把这个缺失如实告诉用户，不要声称已执行或已看到结果",
                    },
                    ensure_ascii=False,
                )

            tool_result = await tool.call(args, ctx)
            # ToolResult.data → JSON 字符串
            data = tool_result.data
            if isinstance(data, str):
                result_str = data
            elif data is None:
                result_str = json.dumps({"result": "（无输出）"}, ensure_ascii=False)
            else:
                result_str = json.dumps(data, ensure_ascii=False, default=str)

            # 截断超长结果，避免语音播报过长
            if len(result_str) > _MAX_RESULT_CHARS:
                result_str = result_str[:_MAX_RESULT_CHARS] + "\n...（结果已截断）"
            return result_str
        except Exception as e:
            return json.dumps(
                {"error": f"工具 {name} 执行失败: {e}"},
                ensure_ascii=False,
            )

    # 3. 未知工具
    return json.dumps({"error": f"未知工具: {name}"}, ensure_ascii=False)
