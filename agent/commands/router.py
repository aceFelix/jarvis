"""命令路由模块。

定义 REPL 运行时的共享状态 CommandContext，维护命令分发路由表，
把 repl() 中巨大的斜杠命令 if-else 链条拆分到各领域处理器。

@author aceFelix
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from agent.commands.handlers.cli_anything_commands import (
    handle_cli_anything,
)
from agent.commands.handlers.collab_commands import (
    handle_agents,
    handle_plan,
    handle_tasks,
)
from agent.commands.handlers.core_commands import (
    handle_clear,
    handle_compact,
    handle_context,
    handle_cost,
    handle_diff,
    handle_doctor,
    handle_exit,
    handle_help,
    handle_mode,
    handle_reset,
    handle_rewind,
    handle_think,
)
from agent.commands.handlers.net_commands import (
    handle_net,
)
from agent.commands.handlers.media_commands import (
    handle_image,
    handle_paste,
    handle_say,
)
from agent.commands.handlers.model_commands import (
    handle_model,
    handle_models,
)
from agent.commands.handlers.phone_commands import (
    handle_connect_phone,
)
from agent.commands.handlers.policy_commands import (  # W1 运行时层（阶段 8）@author aceFelix
    handle_away,
    handle_back,
    handle_lease,
    handle_pending,
)
from agent.commands.handlers.plugin_commands import (
    handle_plugin,
    handle_plugins,
)
from agent.commands.handlers.session_commands import (
    handle_load,
    handle_loads,
    handle_memory,
    handle_save,
    handle_sessions,
)
from agent.commands.handlers.repair_commands import handle_repair  # 能力自我修复闸门 @author aceFelix
from agent.commands.handlers.schedule_commands import handle_schedule
from agent.commands.handlers.skill_commands import (
    handle_dispatch_skill,
    handle_skills,
)
# 系统维护层（清理/查毒/性能诊断，BLUEPRINT 6.1/6.2/6.4）@author aceFelix
from agent.commands.handlers.system_commands import (
    handle_clean,
    handle_disk,
    handle_health,
)
from agent.commands.handlers.theme_commands import handle_theme
from agent.commands.handlers.tool_commands import (
    handle_mcp,
    handle_server,
    handle_tools,
)
from agent.commands.handlers.undo_commands import handle_undo  # W3.2 副作用账本 @author aceFelix
from agent.commands.handlers.trace_commands import handle_trace  # 操作可见性（2026-11）
from agent.commands.handlers.update_commands import handle_update
from agent.commands.handlers.voice_commands import (
    handle_listen,
    handle_talk,
    handle_tts_voice,
    handle_voice,
)
from agent.commands.handlers.init_command import handle_init
from agent.commands.handlers.identity_commands import handle_me
from agent.commands.handlers.workdir_commands import handle_workdir
from agent.commands.handlers.wechat_commands import (
    handle_connect_wechat,
    handle_disconnect_wechat,
)
from agent.commands.handlers.config_commands import handle_config_show
from agent.commands.handlers.prefs_commands import handle_prefs  # 阶段 12 P3 偏好账本
from agent.core.message import Message
from agent.core.orchestrator import ToolOrchestrator
from agent.core.query_loop import QueryLoop
from agent.core.tool import ToolRegistry
from agent.permissions import PermissionChecker
from agent.ui.cli import RichCLI


CommandHandler = Callable[["CommandContext", str], Awaitable[bool] | bool]


@dataclass
class CommandContext:
    """REPL 运行时共享状态上下文。

    聚合命令处理过程中需要读写的全部状态，避免处理器依赖 main.py 中的局部变量。

    @author aceFelix
    """

    ui: RichCLI
    settings: Any
    provider: Any
    registry: ToolRegistry
    checker: PermissionChecker
    recovery: Any
    orchestrator: ToolOrchestrator
    loop: QueryLoop
    ctx: Any  # ToolContext
    model: str
    messages: list[Message]
    dialog_count: int
    team_mgr: Any
    task_list: Any
    mcp_client: Any
    session_name: str
    title_generated: bool
    system_prompt: str
    should_exit: bool = False
    # /load 加载会话后填充：{session_name, dialog_count, title_generated}，
    # REPL 主循环消费后恢复轮数计数与标题状态（避免重新生成标题/重置轮数）
    last_load_info: dict | None = None
    # /schedule 用的调度器句柄（CLI 宿主与 serve 宿主各注入自己的实例）
    scheduler: Any | None = None


# 精确匹配命令表
COMMAND_HANDLERS: dict[str, CommandHandler] = {
    "/exit": handle_exit,
    "/quit": handle_exit,
    "/q": handle_exit,
    "/help": handle_help,
    "/h": handle_help,
    "?": handle_help,
    "/mode": handle_mode,
    "/reset": handle_reset,
    "/clear": handle_clear,
    "/compact": handle_compact,
    "/cost": handle_cost,
    "/c": handle_cost,  # /cost 缩写（精确匹配，不影响 /clear /compact 等）
    "/context": handle_context,
    "/rewind": handle_rewind,
    "/diff": handle_diff,
    "/doctor": handle_doctor,
    "/save": handle_save,
    "/loads": handle_loads,
    "/sessions": handle_sessions,
    "/ls-sessions": handle_sessions,
    "/memory": handle_memory,
    "/skills": handle_skills,
    "/plugin": handle_plugins,
    "/plugins": handle_plugins,
    "/agents": handle_agents,
    "/tasks": handle_tasks,
    "/schedule": handle_schedule,
    "/mcp": handle_mcp,
    "/tools": handle_tools,
    "/plan": handle_plan,
    "/think": handle_think,
    "/listen": handle_listen,
    "/mic": handle_listen,
    "/voice": handle_voice,
    "/talk": handle_talk,
    "/tts-voice": handle_tts_voice,
    "/connect-phone": handle_connect_phone,
    "/phone": handle_connect_phone,
    "/connect-wechat": handle_connect_wechat,
    "/wechat": handle_connect_wechat,
    "/disconnect-wechat": handle_disconnect_wechat,
    "/paste": handle_paste,
    "/p": handle_paste,
    "/clipboard": handle_paste,
    "/image": handle_image,
    "/img": handle_image,
    "/say": handle_say,
    "/models": handle_models,
    "/harnesses": handle_cli_anything,
    "/cli_anything": handle_cli_anything,
    "/init": handle_init,
    "/me": handle_me,
    "/workdir": handle_workdir,
    "/config": handle_config_show,
    "/theme": handle_theme,
    "/update": handle_update,
    # W1 运行时层命令（阶段 8）：无人值守 + 授权租约 @author aceFelix
    "/away": handle_away,
    "/back": handle_back,
    "/pending": handle_pending,
    "/lease": handle_lease,
    # W3.2 兑现层命令（阶段 10）：副作用账本 /undo @author aceFelix
    "/undo": handle_undo,
    # 阶段 12 P3 偏好账本（带条件的"以后…"）@author aceFelix
    "/prefs": handle_prefs,
    # 系统维护层：只读体检与安全诊断（/clean 带参数时走前缀表）
    "/disk": handle_disk,
    "/health": handle_health,
    "/clean": handle_clean,   # 裸 /clean 不是“全清”，而是给用法提示
    # 能力自我修复的急停开关（/repair 不带参给闸门状态与台账）@author aceFelix
    "/repair": handle_repair,
    # 操作可见性（2026-11）：回看最近一轮操作轨迹 @author aceFelix
    "/trace": handle_trace,
    # 网络诊断（2026-11）：出口、引擎可达性、关键站点可达性
    "/net": handle_net,
}

# 前缀匹配命令表（按注册顺序优先匹配）
PREFIX_HANDLERS: list[tuple[str, CommandHandler]] = [
    # 带空格的前缀：接住 /cost --raw 这类带参数写法，又不吞掉 /costly 这种同前缀命令。
    # 精确匹配只看整行，`/cost --raw` 在 COMMAND_HANDLERS 里取不到，必须走前缀表，
    # 否则参数会被静默丢弃（2026-11-11 实测：/cost --raw 无任何输出）。@author aceFelix
    ("/cost ", handle_cost),
    ("/mode ", handle_mode),
    ("/save ", handle_save),
    ("/load ", handle_load),
    ("/load", handle_load),  # /load 无参数时仍走 handle_load
    ("/plugin install ", handle_plugin),
    ("/plugin uninstall ", handle_plugin),
    ("/plugin search", handle_plugin),
    ("/plugin info ", handle_plugin),
    ("/plugin update", handle_plugin),
    ("/plugin enable ", handle_plugin),
    ("/plugin disable ", handle_plugin),
    ("/plugin create ", handle_plugin),
    ("/plugin validate ", handle_plugin),
    ("/cli_anything ", handle_cli_anything),
    ("/model ", handle_model),
    ("/tts-voice ", handle_tts_voice),
    ("/rewind ", handle_rewind),
    ("/diff ", handle_diff),
    ("/server ", handle_server),
    ("/server", handle_server),
    ("/image ", handle_image),
    ("/img ", handle_image),
    ("/say ", handle_say),
    ("/think ", handle_think),
    ("/config ", handle_config_show),
    ("/config", handle_config_show),
    ("/theme ", handle_theme),
    # /init 的子流程：精确表只认裸 /init，所以带参数时必须在这里兜住。
    # 漏了这行的后果（2026-10 实测）：`/init voice` 匹配不到任何 handler，
    # 被当成普通对话发给模型——用户看到的是“敲了命令什么都没发生”。
    # `/init full` 同样中招过（handler 里早有分流，但路由一直没配前缀）。
    ("/init ", handle_init),
    ("/me ", handle_me),  # /me set|clear|reset|undo|init 带参形态
    ("/workdir ", handle_workdir),  # /workdir <路径>|default|reset
    ("/lease ", handle_lease),  # /lease list|revoke|签发带参 @author aceFelix
    ("/undo ", handle_undo),   # /undo list|cancel|<id>|--task <id> @author aceFelix
    ("/prefs ", handle_prefs),  # /prefs forget <id>|clear @author aceFelix
    ("/tasks ", handle_tasks),  # /tasks add|show|pause|resume|cancel|advance|delete @author aceFelix
    ("/schedule ", handle_schedule),  # /schedule list|pause|resume|reschedule|run|cancel|result
    # 系统维护层：带参数的全部走前缀（精确表不认带参形态）@author aceFelix
    ("/disk ", handle_disk),
    ("/clean ", handle_clean),
    ("/health ", handle_health),
    ("/repair ", handle_repair),
    ("/trace ", handle_trace),
]


async def dispatch_command(ctx: CommandContext, stripped: str) -> bool:
    """分发斜杠命令到对应处理器。

    Args:
        ctx: REPL 共享状态。
        stripped: 用户输入去除首尾空格的字符串。

    Returns:
        True 表示命令已被处理（repl 应 continue 或根据 ctx.should_exit 退出）；
        False 表示不是已知命令，应走普通对话流程。
    """
    cmd = stripped.lower()

    # 精确匹配
    handler = COMMAND_HANDLERS.get(cmd)
    if handler is not None:
        result = handler(ctx, stripped)
        if inspect.isawaitable(result):
            return await result
        return result

    # 前缀匹配
    for prefix, handler in PREFIX_HANDLERS:
        if cmd.startswith(prefix):
            result = handler(ctx, stripped)
            if inspect.isawaitable(result):
                return await result
            return result

    # 动态 skill 匹配：/<skill-name>
    result = handle_dispatch_skill(ctx, stripped)
    if inspect.isawaitable(result):
        result = await result
    if result:
        return True

    return False
