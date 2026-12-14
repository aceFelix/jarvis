"""定时任务动作注册表 —— 白名单、默认策略与参数校验的单一事实源。

为什么单独成模块：
- 调度器只负责“什么时候触发”，不应该知道每种动作的字段含义；
- 工具层只负责收集用户参数，不应该重复维护 action 枚举与默认 miss_policy；
- 新增动作（P2 的 ``run_tool`` / ``run_agent``）必须在一处登记，避免三处漂移。

安全边界：
- 动作白名单之外的 action 一律拒绝创建；
- ``payload`` 不得包含密码、授权码、token 等凭据，凭据只从 settings/keyring 读；
- 邮件动作只接受结构化字段，不接受任意工具名或任意脚本。

@author aceFelix
"""

from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass
from typing import Any, Callable

# ---- 动作名 ----

ACTION_REMIND = "remind"
ACTION_SEND_EMAIL = "send_email"
ACTION_RUN_TOOL = "run_tool"
ACTION_RUN_AGENT = "run_agent"

# ---- 重复模式 ----

REPEAT_ONCE = "once"
REPEAT_DAILY = "daily"
REPEAT_WEEKLY = "weekly"
REPEATS = (REPEAT_ONCE, REPEAT_DAILY, REPEAT_WEEKLY)

# ---- 错过策略 ----

MISS_CATCHUP = "catchup"
MISS_RUN_ONCE = "run_once"
MISS_SKIP = "skip"
#: ``notify`` 预留给 P2：不执行、只询问用户是否现在补做。
MISS_NOTIFY = "notify"
MISS_POLICIES = (MISS_CATCHUP, MISS_RUN_ONCE, MISS_SKIP)

#: payload 中不允许出现的键片段：凭据永远不进任务文件。
_SENSITIVE_KEY_PARTS = ("password", "passwd", "secret", "token", "auth", "credential")

#: ``run_tool`` 只允许只读工具。白名单按 canonical name 维护；
#: 新增工具必须同时证明 ``is_read_only=True`` 且无外部副作用。
RUN_TOOL_ALLOWLIST = frozenset({
    "WebSearch", "WebFetch", "WebExtract",
    "FileRead", "Glob", "Grep",
    "Location", "GetScreenSize",
    "EmailBox", "RecallProfile",
    "DiskReport", "SystemHealth",
    "ConfigList", "ConfigExplain",
})

#: 显式禁止：即使白名单被误改，也不允许这些工具进入定时执行。
RUN_TOOL_FORBIDDEN = frozenset({
    "Bash", "FileWrite", "FileEdit", "SendEmail",
    "ScheduleJob", "ScheduleReminder", "UpdateSchedule",
    "CancelSchedule", "AcknowledgeReminder",
    "MemoryUpdate", "Preference", "ConfigSet", "TrackGoal",
    "DevServer", "AskUser", "Agent", "ToolSearch",
})


@dataclass(frozen=True)
class JobActionSpec:
    """一个动作的静态规格（不包含执行器，执行器由宿主注入）。"""

    name: str
    label: str
    default_miss_policy: str
    allow_repeat: bool
    validate: Callable[[str, dict[str, Any]], str | None]


def _validate_remind(content: str, payload: dict[str, Any]) -> str | None:
    """提醒只需要标题；payload 留空，避免把无关参数偷偷带进任务文件。"""
    if not content.strip():
        return "remind 任务必须提供 content"
    if payload:
        return "remind 不接受 payload（提醒内容请放在 content）"
    return None


def normalize_email_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """把邮件动作的原始参数收敛成可落盘的结构化 payload。

    只保留已知字段，字符串去首尾空白，附件列表过滤空项；未知字段一律丢弃，
    避免模型把额外参数（尤其是凭据）冻进任务文件。
    """
    attachments = raw.get("attachments") or []
    if not isinstance(attachments, list):
        attachments = []
    return {
        "to": str(raw.get("to") or "").strip(),
        "cc": str(raw.get("cc") or "").strip(),
        "bcc": str(raw.get("bcc") or "").strip(),
        "subject": str(raw.get("subject") or "").strip(),
        "body": str(raw.get("body") or "").strip(),
        "attachments": [str(a).strip() for a in attachments if str(a).strip()],
    }


def normalize_run_tool_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """把 run_tool 的原始参数收敛成 ``{tool_name, tool_args}``。

    ``tool_args`` 必须是 JSON 对象；非对象一律置空，交由校验层拒绝，
    避免把字符串/列表当成工具参数冻进任务文件。
    """
    args = raw.get("tool_args")
    if args is None:
        args = {}
    return {
        "tool_name": str(raw.get("tool_name") or "").strip(),
        # 非对象保留 None，让 validate_run_tool 明确报错，而不是静默变成空参数。
        "tool_args": dict(args) if isinstance(args, dict) else None,
    }


def validate_run_tool(
    tool_name: str,
    tool_args: Any,
    registry: Any | None = None,
) -> str | None:
    """校验一个 run_tool 任务；返回错误文案，合法返回 None。

    Args:
        tool_name: 要执行的工具 canonical name。
        tool_args: 冻结参数，必须是 dict。
        registry: 当前工具注册表；提供时会额外检查工具存在性与只读属性。
    """
    name = str(tool_name or "").strip()
    if not name:
        return "run_tool 必须提供 tool_name"
    if name in RUN_TOOL_FORBIDDEN or name not in RUN_TOOL_ALLOWLIST:
        return f"定时工具不在只读白名单: {name}"
    if not isinstance(tool_args, dict):
        return "tool_args 必须是 JSON 对象"

    sensitive = find_sensitive_key(tool_args)
    if sensitive:
        return f"tool_args 不允许包含凭据字段: {sensitive}"

    if registry is not None:
        tool = registry.get(name)
        if tool is None:
            return f"当前环境没有工具: {name}"
        try:
            if not tool.is_read_only(tool_args):
                return f"工具 {name} 对本次参数不是只读操作，禁止定时执行"
            if tool.is_irreversible(tool_args) or tool.is_destructive(tool_args):
                return f"工具 {name} 声明了破坏性/不可逆行为，禁止定时执行"
        except Exception as exc:  # noqa: BLE001 - 安全属性探测失败必须 fail-closed
            return f"工具 {name} 的安全属性检查失败: {exc}"
    return None


def _validate_send_email(_content: str, payload: dict[str, Any]) -> str | None:
    """邮件必须有主题与正文；收件人可留空走默认收件人。"""
    subject = str(payload.get("subject") or "").strip()
    body = str(payload.get("body") or "").strip()
    if not subject or not body:
        return "定时邮件必须提供 subject 和 body"
    attachments = payload.get("attachments")
    if attachments is not None and not isinstance(attachments, list):
        return "attachments 必须是本地附件路径列表"
    return None


def _validate_run_tool_job(content: str, payload: dict[str, Any]) -> str | None:
    """run_tool 任务：标题必填，工具与参数走只读白名单校验。"""
    if not content.strip():
        return "run_tool 任务必须提供 content"
    return validate_run_tool(
        str(payload.get("tool_name") or ""),
        payload.get("tool_args"),
        None,
    )


def normalize_run_agent_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """把 run_agent 的原始参数收敛成 ``{goal, steps}``。"""
    steps = raw.get("steps")
    return {
        "goal": str(raw.get("goal") or raw.get("content") or "").strip(),
        "steps": [str(s).strip() for s in steps if str(s).strip()]
        if isinstance(steps, list) else [],
    }


def validate_run_agent(content: str, payload: dict[str, Any]) -> str | None:
    """run_agent 只冻结目标文本与可选步骤；不在此调用 LLM。"""
    goal = str(payload.get("goal") or "").strip()
    if not goal:
        return "run_agent 必须提供 goal"
    if len(goal) > 4000:
        return "run_agent 的 goal 过长（上限 4000 字）"
    steps = payload.get("steps")
    if steps is not None and (
        not isinstance(steps, list) or any(not isinstance(s, str) for s in steps)
    ):
        return "steps 必须是字符串数组"
    return None


def _validate_run_agent_job(content: str, payload: dict[str, Any]) -> str | None:
    """run_agent 任务：标题可缺省（工具层会用 goal 兜底），目标必填。"""
    return validate_run_agent(content, payload)


_SPECS: dict[str, JobActionSpec] = {
    ACTION_REMIND: JobActionSpec(
        name=ACTION_REMIND,
        label="提醒",
        default_miss_policy=MISS_CATCHUP,
        allow_repeat=True,
        validate=_validate_remind,
    ),
    ACTION_SEND_EMAIL: JobActionSpec(
        name=ACTION_SEND_EMAIL,
        label="邮件",
        default_miss_policy=MISS_SKIP,
        allow_repeat=True,
        validate=_validate_send_email,
    ),
    ACTION_RUN_TOOL: JobActionSpec(
        name=ACTION_RUN_TOOL,
        label="工具",
        default_miss_policy=MISS_RUN_ONCE,
        allow_repeat=True,
        validate=_validate_run_tool_job,
    ),
    ACTION_RUN_AGENT: JobActionSpec(
        name=ACTION_RUN_AGENT,
        label="Agent",
        default_miss_policy=MISS_RUN_ONCE,
        allow_repeat=True,
        validate=_validate_run_agent_job,
    ),
}


def known_actions() -> tuple[str, ...]:
    """返回当前允许创建的动作名（白名单）。"""
    return tuple(_SPECS)


def is_known_action(action: str) -> bool:
    """动作是否在白名单内。"""
    return str(action or "") in _SPECS


def action_label(action: str) -> str:
    """动作的中文短标签；未知动作原样返回，便于展示坏数据。"""
    spec = _SPECS.get(str(action or ""))
    return spec.label if spec is not None else str(action or "未知")


def default_miss_policy(action: str) -> str:
    """动作的默认错过策略；未知动作按最保守的 skip。"""
    spec = _SPECS.get(str(action or ""))
    return spec.default_miss_policy if spec is not None else MISS_SKIP


def allow_repeat(action: str) -> bool:
    """动作是否允许 daily/weekly 重复。"""
    spec = _SPECS.get(str(action or ""))
    return bool(spec and spec.allow_repeat)


def find_sensitive_key(raw: Any, prefix: str = "") -> str:
    """返回 payload 中第一个疑似凭据的键名；没有返回空串。

    递归检查嵌套 dict/list：``run_tool`` 的 ``tool_args`` 可能藏一层。
    """
    if isinstance(raw, dict):
        for key, value in raw.items():
            lowered = str(key).lower()
            if any(part in lowered for part in _SENSITIVE_KEY_PARTS):
                return f"{prefix}{key}" if prefix else str(key)
            found = find_sensitive_key(value, f"{prefix}{key}.")
            if found:
                return found
    elif isinstance(raw, (list, tuple)):
        for index, item in enumerate(raw):
            found = find_sensitive_key(item, f"{prefix}{index}.")
            if found:
                return found
    return ""


def validate_job(
    action: str,
    *,
    content: str = "",
    payload: dict[str, Any] | None = None,
    repeat: str = REPEAT_ONCE,
    miss_policy: str | None = None,
) -> str | None:
    """校验一个待创建任务；返回错误文案，全部合法返回 None。

    Args:
        action: 动作名，必须在白名单内。
        content: 人类可读标题（remind 时也是提醒正文）。
        payload: 动作参数；邮件应先经 :func:`normalize_email_payload`。
        repeat: once / daily / weekly。
        miss_policy: 错过策略；None 时按动作默认值。
    """
    action = str(action or "")
    spec = _SPECS.get(action)
    if spec is None:
        return f"未知定时动作: {action}（可用: {', '.join(known_actions())}）"
    if repeat not in REPEATS:
        return f"repeat 必须是 {'/'.join(REPEATS)}，收到: {repeat}"
    if not spec.allow_repeat and repeat != REPEAT_ONCE:
        return f"{spec.label}任务暂不支持重复执行"
    policy = str(miss_policy or spec.default_miss_policy)
    if policy not in MISS_POLICIES:
        return f"miss_policy 必须是 {'/'.join(MISS_POLICIES)}，收到: {policy}"
    if action == ACTION_SEND_EMAIL and policy != MISS_SKIP:
        return "定时邮件固定使用 miss_policy=skip（晚发通常比不发更糟）"

    data = dict(payload or {})
    sensitive = find_sensitive_key(data)
    if sensitive:
        return f"payload 不允许包含凭据字段: {sensitive}"
    return spec.validate(content, data)


def describe_job(action: str, payload: dict[str, Any] | None = None) -> str:
    """生成权限确认用的一句话摘要（不含凭据）。"""
    data = dict(payload or {})
    if action == ACTION_SEND_EMAIL:
        target = str(data.get("to") or "默认收件人")
        subject = str(data.get("subject") or "(空)")
        return f"发送邮件给 {target}，主题: {subject}"
    if action == ACTION_REMIND:
        return "提醒"
    if action == ACTION_RUN_TOOL:
        name = str(data.get("tool_name") or "(空)")
        args_preview = json.dumps(data.get("tool_args") or {}, ensure_ascii=False)
        if len(args_preview) > 120:
            args_preview = args_preview[:117] + "..."
        return f"执行工具 {name}，参数 {args_preview}"
    if action == ACTION_RUN_AGENT:
        goal = str(data.get("goal") or "(空)")
        return f"建立跨会话目标：{goal[:80]}"
    return action_label(action)


def execute_send_email(settings: Any, payload: dict[str, Any]) -> str:
    """执行一封已授权的定时邮件（阻塞，调用方需在工作线程里跑）。

    统一的执行入口让桌面与 CLI 不会各自实现一份“怎么发定时邮件”；
    配置校验、附件处理与错误文案全部复用 ``send_email_now``。
    """
    from agent.tools.extensions.email_tool import send_email_now

    return send_email_now(settings, dict(payload))


def execute_run_tool(settings: Any, registry: Any, payload: dict[str, Any]) -> str:
    """执行一个已授权的只读定时工具（阻塞，调用方需在工作线程里跑）。

    安全边界：
    - 只接受 ``RUN_TOOL_ALLOWLIST`` 内的 canonical name；
    - 执行前按冻结参数重新检查工具是否存在、是否仍为只读、是否声明破坏性；
    - 走完整 ``ToolOrchestrator`` 管线（PermissionChecker + policy_gate + 钩子），
      没有 UI 时 ASK 会 fail-closed 拒绝，绝不静默放行；
    - ``Tool.is_irreversible`` 为 True 的工具直接拒绝，不进入 30 秒待发窗口。

    Raises:
        ValueError: 白名单/权限/执行失败，文案可直接告给用户。
    """
    if settings is None:
        raise ValueError("未加载全局配置，无法执行定时工具")
    if registry is None:
        raise ValueError("工具注册表未就绪，无法执行定时工具")
    tool_name = str(payload.get("tool_name") or "")
    tool_args = payload.get("tool_args")
    error = validate_run_tool(tool_name, tool_args, registry)
    if error:
        raise ValueError(error)
    tool = registry.get(tool_name)
    if tool is None:
        raise ValueError(f"当前环境没有工具: {tool_name}")

    from agent.bootstrap import _build_checker
    from agent.core.context import ToolContext
    from agent.core.message import ToolUseContent
    from agent.core.orchestrator import ToolOrchestrator

    checker = _build_checker(settings)
    mode = getattr(settings, "permission_mode", "default")
    mode_value = getattr(mode, "value", str(mode))

    async def _run() -> str:
        ctx = ToolContext(
            workdir=str(getattr(settings, "workdir", "") or ""),
            messages=[],
            settings=settings,
            permission_mode=mode_value,
        )
        orchestrator = ToolOrchestrator(registry, checker)
        call = ToolUseContent(
            id=f"scheduled-{uuid.uuid4().hex[:12]}",
            name=tool_name,
            input=dict(tool_args),
        )
        results = await orchestrator.execute_calls([call], ctx)
        if not results:
            raise ValueError("工具没有返回结果")
        result = results[0]
        if result.is_error:
            raise ValueError(str(result.content))
        return str(result.content)

    return asyncio.run(_run())


def execute_run_agent(settings: Any, payload: dict[str, Any]) -> str:
    """到点把一个 Agent 目标交给任务脊柱（只建目标，不在调度器里调 LLM）。

    设计边界：``run_agent`` 不把多步骤/条件等待塞回 ``ScheduleTask``；它只把
    冻结的目标与步骤写入 ``TaskGoal``，后续由既有驱动器推进、审批与播报。

    Raises:
        ValueError: 任务脊柱未启用/驱动器未运行/落盘失败。
    """
    if settings is None:
        raise ValueError("未加载全局配置，无法执行定时 Agent 目标")
    if not bool(getattr(settings, "tasks_enabled", False)):
        raise ValueError(
            "任务脊柱未启用（[tasks] enabled=false），无法执行 run_agent；"
            "请先在配置中开启任务脊柱并重启"
        )

    goal = str(payload.get("goal") or "").strip()
    steps = payload.get("steps") or []
    error = validate_run_agent(goal, {"goal": goal, "steps": steps})
    if error:
        raise ValueError(error)

    from agent.core.tasks.driver import get_driver

    driver = get_driver()
    if driver is None or not getattr(driver, "running", False):
        raise ValueError(
            "任务脊柱驱动器未运行，无法执行 run_agent；"
            "请确认 [tasks] enabled=true 并重启"
        )

    from agent.core.tasks.spine_ops import create_goal

    res = create_goal(
        goal,
        steps=[str(s) for s in steps] if steps else None,
        workdir=str(getattr(settings, "workdir", "") or ""),
    )
    if not res.ok:
        raise ValueError(res.message)
    return f"{res.message}（由任务脊柱后台推进）"
