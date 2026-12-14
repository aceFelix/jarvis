"""日程提醒工具 —— 让主 agent 能安排定时提醒。

阶段五第三刀。主 agent 调用这些工具安排/查询/取消提醒任务。
LLM 负责理解自然语言时间（"明天下午3点"），转成 ISO 时间字符串。

这是贾维斯独有的"主动感知"能力。

工具列表:
- **ScheduleReminder**: 安排一个提醒（ScheduleJob 的兼容别名）。
- **ScheduleJob**: 安排通用定时任务（提醒 / 定时邮件）。
- **UpdateSchedule**: 改期 / 暂停 / 恢复 / 立即执行一个定时任务。
- **ListSchedule**: 列出当前任务。
- **CancelSchedule**: 取消一个任务。
- **AcknowledgeReminder**: 确认已触发的提醒。

设计要点:
- Scheduler 实例通过构造函数注入（全局单例，daemon 启动时创建）
- LLM 负责时间解析：用户说"明天下午3点"，LLM 转成 "2026-06-20T15:00:00"
- 动作白名单与参数校验统一放在 ``job_actions``，工具不各自维护枚举
- 重复模式让 LLM 判断：用户说"每天提醒我喝水"→ daily；"每周一开会"→ weekly
"""

from __future__ import annotations

from typing import Any

from agent.core.context import ToolContext
from agent.core.result import PermissionBehavior, PermissionResult, ToolResult
from agent.core.daemon.job_actions import (
    ACTION_REMIND,
    ACTION_RUN_AGENT,
    ACTION_RUN_TOOL,
    ACTION_SEND_EMAIL,
    MISS_POLICIES,
    REPEATS,
    default_miss_policy,
    describe_job,
    known_actions,
    normalize_email_payload,
    normalize_run_agent_payload,
    normalize_run_tool_payload,
    validate_job,
    validate_run_agent,
    validate_run_tool,
)
from agent.core.daemon.scheduler import Scheduler
from agent.core.tool import JSONSchema, Tool


class ScheduleReminderTool(Tool):
    """安排一个定时提醒。

    主 agent 调用此工具为用户设置提醒。到时间后贾维斯会主动通知用户
    （语音播报）。
    """

    name = "ScheduleReminder"
    description = (
        "安排一个定时提醒。到时间后贾维斯会主动通知用户（语音播报）。"
        "用于用户说'提醒我...'/'XX点叫我...'等场景。"
        "你需要把用户的自然语言时间转成 ISO 格式（如'明天下午3点'→'2026-06-20T15:00:00'）。"
        "repeat: once=一次性, daily=每天重复, weekly=每周重复。默认 once。"
    )
    input_schema: JSONSchema = {
        "type": "object",
        "properties": {
            "trigger_at": {
                "type": "string",
                "description": (
                    "触发时间，ISO 8601 格式 'YYYY-MM-DDTHH:MM:SS'。"
                    "把用户的自然语言时间转成此格式。"
                    "例: '明天下午3点'→'2026-06-20T15:00:00', "
                    "'下周一早上9点'→'2026-06-22T09:00:00'"
                ),
            },
            "content": {
                "type": "string",
                "description": "提醒内容。简洁明了，如'开会''喝水''该起身活动了'。",
            },
            "repeat": {
                "type": "string",
                "description": "重复模式。once=一次性(默认), daily=每天重复, weekly=每周重复。",
                "enum": ["once", "daily", "weekly"],
                "default": "once",
            },
            "note": {
                "type": "string",
                "description": "备注（可选）。附加说明，如提醒的背景信息。",
            },
        },
        "required": ["trigger_at", "content"],
    }
    max_result_chars = 2000

    def __init__(self, scheduler: Scheduler) -> None:
        self._scheduler = scheduler

    def is_read_only(self, args: dict[str, Any]) -> bool:
        return False  # 创建提醒是写操作

    def is_concurrency_safe(self, args: dict[str, Any]) -> bool:
        return True

    def check_permissions(self, args: dict[str, Any], ctx: ToolContext) -> PermissionResult:
        return PermissionResult.allow("安排提醒")

    def activity_description(self, args: dict[str, Any] | None = None) -> str | None:
        if args is None:
            return "安排提醒"
        content = args.get("content", "")
        return f"安排提醒: {content[:30]}"

    async def call(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        trigger_at = args.get("trigger_at", "").strip()
        content = args.get("content", "").strip()
        repeat = args.get("repeat", "once")
        note = args.get("note", "").strip()

        if not trigger_at:
            return ToolResult.error("trigger_at 不能为空（ISO 时间格式，如 2026-06-20T15:00:00）")
        if not content:
            return ToolResult.error("content 不能为空（提醒内容）")

        # 校验时间格式
        from datetime import datetime
        try:
            dt = datetime.fromisoformat(trigger_at)
        except (ValueError, TypeError):
            return ToolResult.error(
                f"trigger_at 格式错误: {trigger_at}（需要 ISO 格式 YYYY-MM-DDTHH:MM:SS）"
            )

        # 校验不能是过去时间
        from datetime import datetime as _dt
        if dt < _dt.now() and repeat == "once":
            return ToolResult.error(f"触发时间 {trigger_at} 已过去，请设置未来时间")

        # 校验 repeat
        if repeat not in ("once", "daily", "weekly"):
            return ToolResult.error(f"repeat 必须是 once/daily/weekly，收到: {repeat}")

        task = self._scheduler.add_task(
            content=content,
            trigger_at=trigger_at,
            repeat=repeat,
            note=note,
            action=ACTION_REMIND,
        )

        # 构造用户友好的确认信息
        repeat_desc = {"once": "一次性", "daily": "每天重复", "weekly": "每周重复"}.get(repeat, repeat)
        return ToolResult(
            data=(
                f"✓ 已安排提醒\n"
                f"  内容: {content}\n"
                f"  时间: {trigger_at}\n"
                f"  模式: {repeat_desc}\n"
                f"  任务ID: {task.id}"
            )
        )


class ListScheduleTool(Tool):
    """列出所有待触发的提醒任务。"""

    name = "ListSchedule"
    description = (
        "列出当前仍在生命周期内的定时任务（待触发/暂停/执行中）。"
        "用于用户问'我有什么提醒'/'有哪些定时任务'等场景。"
        "返回按时间排序的任务列表。"
    )
    input_schema: JSONSchema = {
        "type": "object",
        "properties": {
            "include_done": {
                "type": "boolean",
                "description": "是否包含已触发/已取消的任务。默认 false（只看待触发的）。",
                "default": False,
            }
        },
    }
    max_result_chars = 5000

    def __init__(self, scheduler: Scheduler) -> None:
        self._scheduler = scheduler

    def is_read_only(self, args: dict[str, Any]) -> bool:
        return True

    def is_concurrency_safe(self, args: dict[str, Any]) -> bool:
        return True

    def check_permissions(self, args: dict[str, Any], ctx: ToolContext) -> PermissionResult:
        return PermissionResult.allow("查询提醒")

    async def call(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        include_done = args.get("include_done", False)

        if include_done:
            tasks = self._scheduler.list_all()
        else:
            tasks = self._scheduler.list_active()

        if not tasks:
            return ToolResult(data="当前没有待触发的定时任务。")

        from agent.core.daemon.job_format import format_task_line

        lines = [f"共 {len(tasks)} 个{'任务' if include_done else '待触发任务'}："]
        for i, t in enumerate(tasks, 1):
            lines.append(format_task_line(t, i))

        return ToolResult(data="\n".join(lines))


class CancelScheduleTool(Tool):
    """取消一个定时提醒任务。"""

    name = "CancelSchedule"
    description = (
        "取消一个尚未触发的定时任务。"
        "用于用户说'取消提醒''不要发那封邮件了'等场景。"
        "需要提供任务ID（可用 ListSchedule 查询）。"
    )
    input_schema: JSONSchema = {
        "type": "object",
        "properties": {
            "task_id": {
                "type": "string",
                "description": "要取消的任务ID（可用 ListSchedule 工具查询）。",
            }
        },
        "required": ["task_id"],
    }
    max_result_chars = 1000

    def __init__(self, scheduler: Scheduler) -> None:
        self._scheduler = scheduler

    def is_read_only(self, args: dict[str, Any]) -> bool:
        return False

    def is_concurrency_safe(self, args: dict[str, Any]) -> bool:
        return True

    def check_permissions(self, args: dict[str, Any], ctx: ToolContext) -> PermissionResult:
        return PermissionResult.allow("取消提醒")

    async def call(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        task_id = args.get("task_id", "").strip()
        if not task_id:
            return ToolResult.error("task_id 不能为空")

        if self._scheduler.cancel_task(task_id):
            return ToolResult(data=f"✓ 已取消定时任务 {task_id}")
        else:
            return ToolResult.error(
                f"未找到待触发任务 {task_id}（可能已触发或已取消，用 ListSchedule 查看当前任务）"
            )


class AcknowledgeReminderTool(Tool):
    """确认一个提醒（停止升级重复通知）。"""

    name = "AcknowledgeReminder"
    description = (
        "确认一个已触发的提醒，告诉贾维斯'我知道了'。"
        "确认后贾维斯不会重复提醒。"
        "用于用户说'知道了''收到''好的'等确认场景。"
        "需要提供任务ID（可用 ListSchedule 查询）。"
        "如果不指定 task_id，则确认最近触发的未确认提醒。"
    )
    input_schema: JSONSchema = {
        "type": "object",
        "properties": {
            "task_id": {
                "type": "string",
                "description": "要确认的任务ID。留空则确认最近触发的未确认提醒。",
            }
        },
    }
    max_result_chars = 1000

    def __init__(self, scheduler: Scheduler) -> None:
        self._scheduler = scheduler

    def is_read_only(self, args: dict[str, Any]) -> bool:
        return False

    def is_concurrency_safe(self, args: dict[str, Any]) -> bool:
        return True

    def check_permissions(self, args: dict[str, Any], ctx: ToolContext) -> PermissionResult:
        return PermissionResult.allow("确认提醒")

    async def call(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        task_id = args.get("task_id", "").strip()

        if task_id:
            # 指定了 task_id
            if self._scheduler.acknowledge(task_id):
                return ToolResult(data=f"✓ 已确认提醒 {task_id}，不再重复通知")
            else:
                return ToolResult.error(f"未找到任务 {task_id}")
        else:
            # 未指定，确认最近的未确认提醒
            unacked = self._scheduler.get_unacknowledged_fired()
            if not unacked:
                return ToolResult(data="当前没有未确认的提醒。")
            # 确认最近触发的
            latest = unacked[-1]
            self._scheduler.acknowledge(latest.id)
            return ToolResult(data=f"✓ 已确认提醒「{latest.content}」，不再重复通知")


# ---------------------------------------------------------------------------
# 注册函数
# ---------------------------------------------------------------------------


class ScheduleJobTool(Tool):
    """通用定时任务：提醒、定时邮件、只读工具或 Agent 目标。

    P1 开放 remind / send_email；P2 增加 run_tool（只读白名单）与 run_agent
    （到点把目标写入任务脊柱，不在调度器里调 LLM）。
    """

    name = "ScheduleJob"
    description = (
        "安排一个通用定时任务。action=remind 时到点提醒；action=send_email "
        "时到点发送邮件；action=run_tool 时到点执行一个只读工具（WebSearch、"
        "FileRead、Grep 等白名单工具）；action=run_agent 时到点建立一个跨会话"
        "目标，由任务脊柱后台推进（需 [tasks] enabled=true）。"
        "用户说'明天9点发这封邮件'用 send_email，说'明天9点查一下...'用 run_tool，"
        "说'明天9点帮我分析/整理...'用 run_agent，说'提醒我...'用 remind。"
        "需要把自然语言时间转成 ISO 格式；run_tool 的 tool_args 必须是 JSON 对象；"
        "send_email 的 miss_policy 固定 skip。简单定时动作不要用 ScheduleReminder。"
    )
    input_schema: JSONSchema = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": list(known_actions()),
                "description": "到点执行的动作。",
            },
            "trigger_at": {
                "type": "string",
                "description": "触发时间，ISO 8601 格式 'YYYY-MM-DDTHH:MM:SS'。",
            },
            "content": {
                "type": "string",
                "description": "任务标题；remind 时也是提醒正文。",
            },
            "repeat": {
                "type": "string",
                "enum": list(REPEATS),
                "default": "once",
            },
            "miss_policy": {
                "type": "string",
                "enum": list(MISS_POLICIES),
                "description": "错过触发时间后的策略；send_email 默认 skip。",
            },
            "to": {"type": "string", "description": "send_email 收件人；留空用默认收件人。"},
            "cc": {"type": "string", "description": "send_email 抄送。"},
            "bcc": {"type": "string", "description": "send_email 密送。"},
            "subject": {"type": "string", "description": "send_email 主题。"},
            "body": {"type": "string", "description": "send_email 正文。"},
            "attachments": {
                "type": "array",
                "items": {"type": "string"},
                "description": "send_email 本地附件路径。",
            },
            "tool_name": {
                "type": "string",
                "description": "run_tool 要执行的只读工具名（如 WebSearch / FileRead / Grep）。",
            },
            "tool_args": {
                "type": "object",
                "description": "run_tool 的冻结参数，必须是 JSON 对象。",
            },
            "goal": {
                "type": "string",
                "description": "run_agent 的目标文本（交给任务脊柱后台推进）。",
            },
            "steps": {
                "type": "array",
                "items": {"type": "string"},
                "description": "run_agent 的可选步骤列表；不填则由任务脊柱按目标拆分。",
            },
            "note": {"type": "string", "description": "备注。"},
        },
        "required": ["action", "trigger_at"],
    }
    max_result_chars = 2000

    def __init__(self, scheduler: Scheduler, registry: Any | None = None) -> None:
        self._scheduler = scheduler
        self._registry = registry

    def is_read_only(self, args: dict[str, Any]) -> bool:
        return False

    def is_concurrency_safe(self, args: dict[str, Any]) -> bool:
        return True

    def is_irreversible(self, args: dict[str, Any]) -> bool:
        """创建定时任务不是执行；到点动作由调度器负责。"""
        return False

    def check_permissions(self, args: dict[str, Any], ctx: ToolContext) -> PermissionResult:
        action = str(args.get("action") or "")
        if action == ACTION_SEND_EMAIL:
            policy = str(args.get("miss_policy") or default_miss_policy(action))
            if policy != "skip":
                return PermissionResult.deny(
                    "定时邮件固定使用 miss_policy=skip（晚发通常比不发更糟）"
                )
            detail = describe_job(action, normalize_email_payload(args))
        elif action == ACTION_RUN_TOOL:
            # 先做白名单/只读/权限预检：非法工具直接拒绝，不让用户白确认一次。
            error = self._preflight_run_tool(args, ctx)
            if error:
                return PermissionResult.deny(error)
            detail = describe_job(action, normalize_run_tool_payload(args))
        elif action == ACTION_RUN_AGENT:
            error = self._preflight_run_agent(args, ctx)
            if error:
                return PermissionResult.deny(error)
            detail = describe_job(action, normalize_run_agent_payload(args))
        else:
            detail = f"安排定时提醒: {args.get('content') or '(空)'}"
        repeat = str(args.get("repeat") or "once")
        return PermissionResult.ask(
            f"{detail}，时间: {args.get('trigger_at', '')}，重复: {repeat}"
        )

    def _preflight_run_tool(
        self, args: dict[str, Any], ctx: ToolContext,
    ) -> str | None:
        """run_tool 的创建期预检：白名单、只读属性、是否需要人工确认。"""
        payload = normalize_run_tool_payload(args)
        error = validate_run_tool(
            payload["tool_name"], payload["tool_args"], self._registry,
        )
        if error:
            return error
        if self._registry is None:
            return None
        registry_tool = self._registry.get(payload["tool_name"])
        if registry_tool is None:
            return None
        try:
            perm = registry_tool.check_permissions(payload["tool_args"], ctx)
        except Exception as exc:  # noqa: BLE001 - 权限探测失败按不可定时处理
            return f"工具权限检查失败: {exc}"
        if perm.behavior != PermissionBehavior.ALLOW:
            return (
                "该工具在无人值守时需要确认，不能创建定时任务；"
                "请改用即时执行，或把多步骤需求交给任务脊柱"
            )
        return None

    def _preflight_run_agent(
        self, args: dict[str, Any], ctx: ToolContext,
    ) -> str | None:
        """run_agent 创建期预检：目标合法且任务脊柱已启用。"""
        payload = normalize_run_agent_payload(args)
        error = validate_run_agent(payload["goal"], payload)
        if error:
            return error
        settings = getattr(ctx, "settings", None)
        if settings is not None and not bool(getattr(settings, "tasks_enabled", False)):
            return (
                "任务脊柱未启用（[tasks] enabled=false），不能创建 run_agent 定时任务；"
                "请先开启任务脊柱并重启"
            )
        return None

    def activity_description(self, args: dict[str, Any] | None = None) -> str | None:
        if args is None:
            return "安排定时任务"
        return f"定时任务: {args.get('action', '')} {args.get('trigger_at', '')}"

    async def call(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        from datetime import datetime

        action = str(args.get("action") or "").strip()
        trigger_at = str(args.get("trigger_at") or "").strip()
        repeat = str(args.get("repeat") or "once")
        miss_policy = str(args.get("miss_policy") or default_miss_policy(action))

        if action not in known_actions():
            return ToolResult.error(
                f"action 必须是 {list(known_actions())}，收到: {action}"
            )
        if not trigger_at:
            return ToolResult.error("trigger_at 不能为空（ISO 时间格式）")
        try:
            dt = datetime.fromisoformat(trigger_at)
        except (ValueError, TypeError):
            return ToolResult.error(f"trigger_at 格式错误: {trigger_at}")
        if dt < datetime.now() and repeat == "once":
            return ToolResult.error(f"触发时间 {trigger_at} 已过去，请设置未来时间")

        if action == ACTION_SEND_EMAIL:
            payload = normalize_email_payload(args)
            title = str(args.get("content") or payload["subject"]).strip()
        elif action == ACTION_RUN_TOOL:
            payload = normalize_run_tool_payload(args)
            title = str(
                args.get("content") or payload["tool_name"] or "定时工具任务"
            ).strip()
        elif action == ACTION_RUN_AGENT:
            payload = normalize_run_agent_payload(args)
            title = str(
                args.get("content") or payload["goal"][:40] or "定时 Agent 任务"
            ).strip()
        else:
            title = str(args.get("content") or "").strip()
            payload = {}

        error = validate_job(
            action, content=title, payload=payload,
            repeat=repeat, miss_policy=miss_policy,
        )
        if error:
            return ToolResult.error(error)

        if action == ACTION_RUN_TOOL:
            error = self._preflight_run_tool(args, ctx)
            if error:
                return ToolResult.error(error)
        elif action == ACTION_RUN_AGENT:
            error = self._preflight_run_agent(args, ctx)
            if error:
                return ToolResult.error(error)

        try:
            task = self._scheduler.add_task(
                content=title,
                trigger_at=trigger_at,
                repeat=repeat,
                note=str(args.get("note") or "").strip(),
                action=action,
                payload=payload,
                miss_policy=miss_policy,
                permission_scope={"action": action, "source": "ScheduleJob"},
            )
        except ValueError as exc:
            return ToolResult.error(str(exc))

        label = {
            ACTION_SEND_EMAIL: "定时邮件",
            ACTION_RUN_TOOL: "定时工具",
            ACTION_RUN_AGENT: "定时 Agent 任务",
        }.get(action, "定时提醒")
        return ToolResult(
            data=(
                f"✓ 已安排{label}\n"
                f"  标题: {title}\n"
                f"  时间: {trigger_at}\n"
                f"  模式: {repeat}\n"
                f"  错过策略: {miss_policy}\n"
                f"  任务ID: {task.id}"
            )
        )


class UpdateScheduleTool(Tool):
    """改期 / 暂停 / 恢复 / 立即执行一个定时任务。"""

    name = "UpdateSchedule"
    description = (
        "修改一个尚未触发的定时任务。operation=reschedule 改到新时间（需 trigger_at），"
        "pause 暂停，resume 恢复，run_now 立即执行。"
        "用于用户说'把明天9点那封邮件改到10点''先暂停每日提醒''现在就发'等场景。"
        "需要提供任务ID（可用 ListSchedule 查询）。"
    )
    input_schema: JSONSchema = {
        "type": "object",
        "properties": {
            "task_id": {
                "type": "string",
                "description": "要修改的任务ID（可用 ListSchedule 工具查询）。",
            },
            "operation": {
                "type": "string",
                "enum": ["reschedule", "pause", "resume", "run_now"],
                "description": "要执行的操作。",
            },
            "trigger_at": {
                "type": "string",
                "description": "reschedule 时的新的触发时间，ISO 8601 格式。",
            },
        },
        "required": ["task_id", "operation"],
    }
    max_result_chars = 1000

    _OPS = frozenset({"reschedule", "pause", "resume", "run_now"})

    def __init__(self, scheduler: Scheduler) -> None:
        self._scheduler = scheduler

    def is_read_only(self, args: dict[str, Any]) -> bool:
        return False

    def is_concurrency_safe(self, args: dict[str, Any]) -> bool:
        return True

    def check_permissions(self, args: dict[str, Any], ctx: ToolContext) -> PermissionResult:
        operation = str(args.get("operation") or "")
        task_id = str(args.get("task_id") or "")
        if operation == "reschedule":
            return PermissionResult.ask(
                f"把定时任务 {task_id} 改到 {args.get('trigger_at', '')}"
            )
        labels = {"pause": "暂停", "resume": "恢复", "run_now": "立即执行"}
        return PermissionResult.ask(
            f"{labels.get(operation, operation)}定时任务 {task_id}"
        )

    def activity_description(self, args: dict[str, Any] | None = None) -> str | None:
        if args is None:
            return "修改定时任务"
        return f"定时任务: {args.get('operation', '')} {args.get('task_id', '')}"

    async def call(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        task_id = str(args.get("task_id") or "").strip()
        operation = str(args.get("operation") or "").strip()
        trigger_at = str(args.get("trigger_at") or "").strip()

        if not task_id:
            return ToolResult.error("task_id 不能为空")
        if operation not in self._OPS:
            return ToolResult.error(f"operation 必须是 {sorted(self._OPS)}，收到: {operation}")
        if operation == "reschedule" and not trigger_at:
            return ToolResult.error("reschedule 必须提供 trigger_at")

        try:
            if operation == "reschedule":
                ok = self._scheduler.reschedule_task(task_id, trigger_at)
            elif operation == "pause":
                ok = self._scheduler.pause_task(task_id)
            elif operation == "resume":
                ok = self._scheduler.resume_task(task_id)
            else:
                ok = self._scheduler.run_now(task_id)
        except ValueError as exc:
            return ToolResult.error(str(exc))

        if not ok:
            return ToolResult.error(
                f"未找到可修改的任务 {task_id}"
                "（可能已触发/已取消/正在执行，用 ListSchedule 查看）"
            )

        messages = {
            "reschedule": f"✓ 已改期到 {trigger_at}（若任务处于暂停，恢复后生效）",
            "pause": "✓ 已暂停，恢复前不会触发",
            "resume": "✓ 已恢复调度",
            "run_now": "✓ 已安排立即执行，调度器下一拍领取",
        }
        return ToolResult(data=f"{messages[operation]}（任务ID: {task_id}）")


def register_schedule_tools(registry, scheduler: Scheduler) -> int:
    """注册日程/定时任务相关工具。返回注册数。

    Args:
        registry: ToolRegistry 实例。
        scheduler: Scheduler 实例（daemon 启动时创建的全局单例）。

    Returns: 注册的工具数。
    """
    count = 0
    tools = [
        ScheduleReminderTool, ScheduleJobTool, UpdateScheduleTool,
        ListScheduleTool, CancelScheduleTool, AcknowledgeReminderTool,
    ]
    for tool_cls in tools:
        name = tool_cls.name
        if name in registry:
            continue
        try:
            if tool_cls is ScheduleJobTool:
                # run_tool 创建时要查白名单工具是否存在；同一份注册表传进去。
                tool = tool_cls(scheduler, registry=registry)
            else:
                tool = tool_cls(scheduler)
            tool.deferred = True  # 日程工具延迟加载
            registry.register(tool)
            count += 1
        except Exception:
            pass
    return count
