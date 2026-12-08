"""装配工厂 —— 从 settings 构建 provider / checker / recovery / context。

从 main 拆出，供 main、daemon、query_loop、model_manager 等模块共用，
避免"只想用 _build_provider 却要 import 整个 main"的重型依赖。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from agent.config.settings import Settings
from agent.core.context import ToolContext
from agent.core.message import Message
from agent.llm.model_capability import MODEL_TYPE_UNKNOWN
from agent.permissions import PermissionChecker
from agent.permissions.rules import RuleSet, load_rules
from agent.ui.cli import RichCLI

if TYPE_CHECKING:
    # 只给 `_build_recovery_executor() -> "ToolRecoveryExecutor"` 这串注解用；
    # 运行时仍在函数内延迟 import（error_recovery 反过来依赖本模块的产物）。
    # @author aceFelix
    from agent.core.error_recovery import ToolRecoveryExecutor


def _model_type_for(settings: Settings, model_name: str | None = None) -> str:
    """当前（或指定）模型的 model_type —— 转发到唯一裁决点。

    以前这里是自己算一份（自定义缺失默认 multimodal、内置一律 multimodal），
    而同样的判断在 model_manager / serve / completer / 工具回执里各写了一遍。
    现在只保留薄壳：调用面广（main / engine_session / tasks driver 都进这里），
    把它们全改为直接依赖新模块属于另一次重构。

    @author aceFelix
    """
    from agent.llm.model_capability import resolve_model_type

    return resolve_model_type(settings, model_name)


def _build_provider(
    settings: Settings,
    model_type: str = MODEL_TYPE_UNKNOWN,
    *,
    dedicated_client: bool = False,
):
    """根据 settings 构造 LLM provider —— 配置表驱动。

    A-04 改进：原 if-else 链已被 PROVIDER_SDK_REGISTRY 取代。
    新增厂商只需在 provider_sdk_registry.py 加一行 ProviderSDKMeta，
    无需修改此函数。

    Args:
        settings: 模型域配置
        model_type: 视觉能力（"text" / "multimodal" / "unknown"）。默认是
            ``unknown`` 而不是 ``multimodal``：漏传一个参数不应该变成「凭空
            给模型长一双眼睛」（详见 ``agent/llm/model_capability.py``）。
            所有真实调用点都显式传值，默认值只是给忘了传的人一个错的方向。
        dedicated_client: True 时给 provider 建**独占 HTTP 连接池**。
            后台任务（记忆画像提炼等）应当传 True：它们跑在独立线程里与
            主对话并发，共用同一连接池时，后台任务的流量与关闭会直接影响
            前台可用连接。仅 OpenAI 系 provider 支持，其余自动忽略。
            @author aceFelix
    """
    from agent.llm.provider_sdk_registry import PROVIDER_SDK_REGISTRY

    fmt = settings.provider_sdk.lower()
    meta = PROVIDER_SDK_REGISTRY.get(fmt)
    if not meta:
        raise ValueError(
            f"未知 provider: {fmt}"
            f"（可选: {', '.join(PROVIDER_SDK_REGISTRY.keys())}）"
        )

    # 从 settings 收集构造参数（model_type 与 dedicated_client 是调用方传入的
    # 非 settings 字段，单独处理）
    kwargs: dict[str, Any] = {}
    # 字符串字段：空字符串 → None（api_key/base_url/model）
    _STR_KEYS = frozenset({"api_key", "base_url", "model"})
    for key in meta.init_keys:
        if key == "model_type":
            kwargs[key] = model_type
        elif key == "dedicated_client":
            kwargs[key] = dedicated_client
        else:
            val = getattr(settings, key, None)
            kwargs[key] = val or None if key in _STR_KEYS else val

    provider = meta.create(**kwargs)
    # 应用运行时思考强度档位（off/low/medium/high/on）：仅在思考开启时下发，
    # 避免把已关闭的思考又打开；关闭态由 enable_thinking 决定。@author aceFelix
    if getattr(settings, "enable_thinking", True):
        effort = getattr(settings, "thinking_effort", None)
        if effort:
            provider.set_thinking_effort(effort)
    return provider


def _build_checker(settings: Settings) -> PermissionChecker:
    """构造权限校验器。

    @author aceFelix
    """
    rules = RuleSet()
    if settings.permissions_file:
        loaded = load_rules(settings.permissions_file)
        rules = rules.merge(loaded)
    return PermissionChecker(rules=rules, mode=settings.permission_mode)


def _build_recovery_executor(settings: Settings) -> "ToolRecoveryExecutor":
    """构造工具错误自愈执行器。

    @author aceFelix
    """
    from agent.core.error_recovery import ToolRecoveryExecutor

    return ToolRecoveryExecutor(global_enabled=settings.enable_tool_self_healing)


def init_actions(settings: Settings) -> list:
    """装配副作用账本并作废上一次进程遗留的待发动作（宿主启动时调一次）。

    为什么需要“作废”而不是“补发”：延时窗口的意义在于用户此刻还能喊停，
    重启后没人在场，自动把一个外发不可逆动作发出去是最不该发生的事。
    所以遗留项一律转 cancelled 并交给调用方播报，账本上留得下痕迹。

    Args:
        settings: 已加载的配置（读 ``[actions]`` 字段）。

    Returns:
        被作废的待发动作列表（空=无遗留）。
    @author aceFelix
    """
    from agent.core.actions import configure_journal, get_journal, get_window, resume_pending

    configure_journal(enabled=bool(getattr(settings, "actions_journal_enabled", True)))
    stale = resume_pending(get_journal(), get_window())
    if stale:
        try:
            from agent.core.diag import diag_log

            diag_log("actions", f"作废上次遗留的待发动作 {len(stale)} 项")
        except Exception:
            pass  # 诊断日志挂了不影响启动与记账
    return stale


def init_extension_switches(settings: Settings) -> None:
    """把「技能包 / 插件系统」两个总开关写进各自模块（宿主启动时调一次）。

    **为什么用模块级开关而不是逐层传参**：这两类加载入口散在 UI、工具、命令三条
    路上（技能 8 处、插件 11 处），逐层传参漏一处就会出现「面板里关掉了、模型还在
    用」——而这正是本次修的那个毛病（``enable_skills`` / ``enable_plugins`` 以前
    存在、能从 TOML 读进来，但全文没有任何一处读它们）。

    口径与 ``enable_mcp`` / ``enable_lsp`` 一致：**启动期快照，改完要重启**。

    Args:
        settings: 已加载的配置（读 ``enable_skills`` / ``enable_plugins``）。

    @author aceFelix
    """
    from agent.core.extensions.plugins import set_plugins_enabled
    from agent.core.extensions.skills import set_skills_enabled

    set_skills_enabled(bool(getattr(settings, "enable_skills", True)))
    set_plugins_enabled(bool(getattr(settings, "enable_plugins", True)))


def _build_context(settings: Settings, ui: RichCLI, messages: list[Message]) -> ToolContext:
    """构造工具执行上下文。

    顺带按配置装配副作用账本单例（W3.2）：账本是进程级全局状态，放这里是因为
    全部宿主（repl / serve / daemon / model_manager）都经本函数，装配一处不漏挂。
    重建单例不会丢数据（台账在磁盘上），也不影响已登记的延时窗口。
    @author aceFelix
    """
    from agent.core.actions import configure_journal

    configure_journal(enabled=bool(getattr(settings, "actions_journal_enabled", True)))
    return ToolContext(
        workdir=settings.workdir,
        messages=messages,
        permission_mode=settings.permission_mode.value,
        ui=ui,
        settings=settings,
    )
