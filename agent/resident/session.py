"""常驻进程的 Agent 会话装配（半双工语音所需的 QueryLoop + ToolContext）。

装配口径对齐 ``serve/engine/engine_session.py::_ensure_session``：
``_build_provider`` → ``build_default_registry`` → ToolSearch → orchestrator →
``compose_system_prompt`` → ``QueryLoop`` → ``_build_context``。

P1 刻意省略的两项（P4 补，托盘日志会明说）：
- **MCP 连接**：serve/CLI 都在异步装配里连 MCP，托盘 P1 先不接，避免
  「连不上就把启动拖慢」；工具面因此比终端少 MCP 类工具。
- **持久化**：托盘语音不落会话文件（ctx.messages 仅内存），重启即新会话。
  语音轮次落库需要 main.py 那套 session 命名与标题生成逻辑，P4 再对齐。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from agent.config.settings import Settings


@dataclass
class SessionBundle:
    """一次装配好的 Agent 会话栈（托盘进程生命周期内复用）。"""

    query_loop: Any
    ctx: Any
    provider: Any
    registry: Any


def build_session(
    settings: Settings,
    ui: Any,
    log: Any,
    registry_hook: Callable[[Any], None] | None = None,
    mcp_provider: Callable[[], Any] | None = None,
) -> SessionBundle:
    """构建 provider / 工具注册表 / QueryLoop / ToolContext。

    Args:
        settings: 全局配置。
        ui: ``ResidentUI`` 实例（工具执行时的输出通道）。
        log: 常驻 Logger（只用于装配过程记录，不参与运行时）。
        registry_hook: 可选钩子，在系统提示词拼装前拿到 registry——与 serve
            的 ``registry_hook`` 同口径：托盘用它挂提醒/截止日期工具
            （复用 ProactiveHub 的 Scheduler / DeadlineTracker）。
        mcp_provider: 可选钩子，返回已连接的 MCP 代理（``MCPHost.wait_proxy``）。
            与终端 ``register_dynamic_tools`` 同口径，保证常驻模式不阙割能力。

    Returns:
        SessionBundle：voice_loop 直接消费 query_loop 与 ctx。
    """
    from agent.bootstrap import (
        _build_checker,
        _build_context,
        _build_provider,
        _build_recovery_executor,
        _model_type_for,
    )
    from agent.core.orchestrator import ToolOrchestrator
    from agent.core.query_loop import QueryLoop
    from agent.core.tool import build_default_registry
    from agent.prompts.system import compose_system_prompt

    provider = _build_provider(settings, model_type=_model_type_for(settings))
    registry = build_default_registry()

    # ToolSearch 是延迟加载的钥匙工具，必须在系统提示词拼装前注册，
    # 否则模型被告知「用 ToolSearch 加载工具」却在列表里找不到它。
    if settings.tools_deferred_loading:
        from agent.tools.tool_search import ToolSearchTool

        if "ToolSearch" not in registry:
            registry.register(ToolSearchTool(registry))

    checker = _build_checker(settings)
    recovery = _build_recovery_executor(settings)
    orchestrator = ToolOrchestrator(
        registry=registry, permission_checker=checker, recovery_executor=recovery
    )

    # 宿主钩子：必须在 compose_system_prompt 之前——提醒/截止日期工具只有
    # 先注册，模型才能在工具清单里看到它们；否则「提醒我喝水」会被绕道
    # 成 Bash 建 VBS（Windows 系统语音，不是贾维斯的声音）。
    if registry_hook is not None:
        try:
            registry_hook(registry)
        except Exception:  # 钩子失败降级为「没有提醒工具」
            log.exception("工具注册钩子失败（提醒/截止日期工具缺失）")

    # 动态工具：MCP（常驻循环代理）+ CLI-Anything harness + LoadSkill。
    # 与终端 `register_dynamic_tools` 同口径：常驻模式不能比终端少一套工具。
    mcp_proxy = None
    if mcp_provider is not None:
        try:
            mcp_proxy = mcp_provider()
        except Exception:  # 获取失败降级为无 MCP
            log.exception("获取 MCP 代理失败")
    try:
        from agent.core.tool import register_dynamic_tools

        dynamic_count = register_dynamic_tools(registry, mcp_proxy, settings.workdir)
        if dynamic_count:
            log.info("动态工具已注册 %s 个（MCP/harness/skill）", dynamic_count)
    except Exception:  # 动态工具失败不能拦住语音装配
        log.exception("动态工具注册失败")

    model = settings.model or provider.default_model
    system_prompt = compose_system_prompt(settings, registry, model_name=model)
    query_loop = QueryLoop(
        provider=provider,
        registry=registry,
        orchestrator=orchestrator,
        system=system_prompt,
        model=model,
        max_iterations=settings.max_iterations,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
        enable_compaction=settings.context_compaction,
        context_window=settings.context_window,
        compact_ratio=settings.compact_ratio,
        compact_refreeze_growth=settings.compact_refreeze_growth,
        compact_max_output_tokens=settings.compact_max_output_tokens,
        tool_result_keep_recent=settings.tool_result_keep_recent,
        vendor_fallback=settings.vendor_fallback,
        custom_models=settings.custom_models,
        deferred_loading=settings.tools_deferred_loading,
        chat_detection=settings.tools_chat_detection,
    )

    # 托盘语音不落会话文件：messages 仅内存（见模块 docstring 的 P1 边界）。
    ctx = _build_context(settings, ui, [])
    log.info(
        "会话装配完成：provider=%s model=%s tools=%s deferred=%s",
        settings.provider, model, len(registry), settings.tools_deferred_loading,
    )
    return SessionBundle(query_loop=query_loop, ctx=ctx, provider=provider, registry=registry)
