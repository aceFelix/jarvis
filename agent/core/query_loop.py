"""Agent 主循环 —— Agent 的大脑。

（含 3 种压缩、context collapse、token budget、stop hooks、SDK 适配……），
v0.1 实现最核心的闭环:

    user 输入 -> LLM 流 -> (有 tool_use? -> 执行工具 -> 回灌 -> 再调 LLM) -> 结束

核心循环逻辑:
    while True:
        events = await provider.stream(messages, tools)
        assistant_msg = accumulate(events)         # 文本 + tool_use
        messages.append(assistant_msg)
        if not assistant_msg.has_tool_use:
            break                                   # 模型说完了
        tool_results = await orchestrator.execute(assistant_msg.tool_uses)
        messages.append(user(tool_results))        # 工具结果作为新 user 消息
        # 继续下一轮，让模型看到工具结果

防护:
- max_iterations: 防止无限循环（默认 25）
- abort_event: 用户中断
- 单轮失败不炸主循环，错误回灌给模型让它自我修正
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass, field
from typing import Any

# LLM 调用失败必须落日志（2026-10 排查教训）：此前这里一个日志都不打，
# 出事后 jarvis.log 里只留下几个字符「provider_error」，异常原文、底层
# cause 链全丢了，于是「反复 Connection error」只能靠猜。
# @author aceFelix
logger = logging.getLogger(__name__)

from agent.core.cache_attribution import CacheAttribution
from agent.core.context import ToolContext
from agent.core.message import (
    ContentBlock,
    ImageContent,
    Message,
    TextContent,
    ThinkingContent,
    ToolResultContent,
    ToolUseContent,
)
from agent.core.orchestrator import ToolOrchestrator
from agent.core.tool import ToolRegistry
from agent.core.memory.compactor import (
    DEFAULT_KEEP_RECENT,
    compact_messages,
    estimate_text_tokens,
    estimate_tokens,
    restore_recent_files,
    update_session_memory,
)
from agent.llm.base import (
    LLMEvent,
    LLMProvider,
    Stop,
    TextDelta,
    ThinkingDelta,
    ToolCall,
    ToolCallEnd,
    ToolDef,
    Usage,
)
from agent.llm.base import ProviderError
# 模型视觉能力的唯一裁决点（S5）：纯常量与纯函数，不依赖任何 SDK。
# @author aceFelix
from agent.llm.model_capability import normalize_model_type
# 历史裁剪纯函数已迁到 agent/core/memory/prune.py（LayeredContext 与 QueryLoop
# 共用）；此处保留旧名导入，维持既有导入路径（tests 与历史文档引用）。
# @author aceFelix
from agent.core.memory.prune import (  # noqa: F401
    collapse_old_tool_results as _collapse_old_tool_results,
    evict_old_images as _evict_old_images,
)
# 多 Agent 团队邮箱注入已迁到 agent/core/team_notify.py（职责拆分），
# 此处保留旧名绑定：既有的调用点与测试 monkeypatch 路径不变。
# @author aceFelix
from agent.core.team_notify import (  # noqa: F401
    inject_teammate_notifications as _inject_teammate_notifications,
)
from agent.core.tool_pairing import (
    REASON_ABORTED,
    REASON_EXEC_ERROR,
    REASON_TRUNCATED,
    make_placeholder_results,
)
# 工具 schema 下发决策（延迟加载分组 + 纯聊天零工具）已迁到
# agent/core/tool_dispatch.py；此处保留旧方法名作为薄委托，既有调用点、
# 测试与文档引用路径不变。
# @author aceFelix
from agent.core.tool_dispatch import build_tool_defs, is_chat_only


@dataclass
class QueryStats:
    """单次 query 的统计信息。"""

    iterations: int = 0
    tool_calls: int = 0
    usage: Usage = field(default_factory=Usage)
    stopped_reason: str = "stop"


class QueryLoop:
    """Agent 主循环。

    用法::

        loop = QueryLoop(provider=..., registry=..., orchestrator=..., system=...)
        await loop.run(user_text, ctx)
    """

    def __init__(
        self,
        provider: LLMProvider,
        registry: ToolRegistry,
        orchestrator: ToolOrchestrator,
        *,
        system: str = "",
        model: str | None = None,
        max_iterations: int = 20,
        max_tokens: int = 4096,
        temperature: float | None = None,
        enable_compaction: bool = True,
        context_window: int = 128000,
        compact_ratio: float = 0.5,
        compact_refreeze_growth: float = 1.25,
        compact_max_output_tokens: int = 2048,
        keep_recent_messages: int = DEFAULT_KEEP_RECENT,
        tool_result_keep_recent: int = 4,
        vendor_fallback: str = "",
        custom_models: dict | None = None,
        deferred_loading: bool = True,
        chat_detection: bool = True,
    ) -> None:
        self._provider = provider
        self._registry = registry
        self._orchestrator = orchestrator
        self._system = system
        self._model = model or provider.default_model
        self._max_iterations = max_iterations
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._enable_compaction = enable_compaction
        # 唯一压缩机制：总 token（含 system prompt）≥ context_window × compact_ratio 才压缩
        self._context_window = context_window
        self._compact_ratio = compact_ratio
        # 防抖倍数与摘要输出上限（均可从 settings.toml [context] 段配置）
        self._compact_refreeze_growth = compact_refreeze_growth
        self._compact_max_output_tokens = compact_max_output_tokens
        self._keep_recent_messages = keep_recent_messages
        self._tool_result_keep_recent = tool_result_keep_recent
        self._vendor_fallback = vendor_fallback
        self._custom_models = custom_models or {}
        self._failover_tried = False
        self._task_budget_remaining: int | None = None  # 任务预算追踪（Phase 2）
        # 思考模式覆盖标志：voice_loop 通过 set_thinking_enabled() 设置后，
        # _try_failover 重建 provider 时会把这个状态同步到新 provider，
        # 避免故障转移后思考模式被意外恢复（语音模式下必须保持关闭）。
        # None 表示不强制，使用 provider 默认状态。
        self._thinking_override: bool | None = None
        # 思考强度档位覆盖（off/low/medium/high/on）：桌面壳「思考」选择器与终端
        # /think 设置后，switch_model / _try_failover 重建 provider 时同步到新 provider，
        # 避免切换/回退后档位丢失。None 表示未覆盖（用 provider 默认）。
        self._thinking_effort_override: str | None = None
        # 工具延迟加载开关
        self._deferred_loading = deferred_loading
        # 纯聊天零工具检测开关
        self._chat_detection = chat_detection
        # 网络错误重试计数（每轮 run() 只重试一次）
        self._network_retried: bool = False
        # 会话级 token 累计（跨多轮 run() 累加，供 /cost 展示缓存命中率）
        self._session_usage = Usage()
        # 成本与缓存失效归因（换模型/工具块变化 → 结构性未命中）
        self._attrib = CacheAttribution()

    def set_thinking_enabled(self, enabled: bool | None) -> None:
        """统一开关思考模式，同时同步到当前 provider。

        enabled=None 表示清除覆盖（恢复 provider 默认状态）。
        enabled=True/False 会同时设置 provider 并记录到 _thinking_override，
        这样 _try_failover 重建 provider 后能自动同步状态。
        """
        self._thinking_override = enabled
        if enabled is not None:
            self._provider.set_thinking_enabled(enabled)

    def is_thinking_enabled(self) -> bool | None:
        """返回思考模式覆盖状态。None 表示未覆盖（使用 provider 默认）。"""
        if self._thinking_override is not None:
            return self._thinking_override
        return self._provider.is_thinking_enabled()

    def set_thinking_effort(self, level: str | None) -> None:
        """统一设置思考强度档位，同步到当前 provider 并记录覆盖。

        level: off/low/medium/high/on；off 等价关闭思考。档位与开/关共用一套
        覆盖机制：记录到 _thinking_effort_override，并把 on/off 同步到
        _thinking_override，保证 switch_model / _try_failover 重建 provider 后不丢状态。
        @author aceFelix
        """
        self._thinking_effort_override = level
        if level is not None:
            self._thinking_override = level != "off"
        self._provider.set_thinking_effort(level)

    def is_thinking_effort(self) -> str | None:
        """返回当前生效的思考强度档位（未覆盖时取 provider 实际状态）。"""
        if self._thinking_effort_override is not None:
            return self._thinking_effort_override
        return self._provider.is_thinking_effort()

    def set_orchestrator(self, orchestrator: "ToolOrchestrator") -> None:
        """就地替换工具编排器（权限模式热切换 /mode、mode.set 链路）。

        只换 _orchestrator（内含新的 permission_checker / recovery_executor），
        不重建 QueryLoop —— 会话消息、session_usage、思考模式覆盖全部保留，
        下一轮 run() 即用新权限策略。@author aceFelix
        """
        self._orchestrator = orchestrator

    def switch_model(self, provider: LLMProvider, model: str) -> LLMProvider | None:
        # 换模型 = 换一个缓存空间（DeepSeek 按模型隔离），攒的缓存全废。
        # 记下"当时上下文多大"，才能算出这一次切换烧掉多少 token。@author aceFelix
        if model and model != self._model and self._session_usage.input_tokens:
            self._cache_breaks.append(
                {
                    "reason": "model_switch",
                    "from": self._model,
                    "to": model,
                    "context": self._session_usage.last_input_tokens,
                }
            )
        """就地热切换 provider / 模型（工作台与桌面壳的 models.select 链路）。

        与 _try_failover 同构：只替换 _provider / _model，不重建 QueryLoop ——
        会话级 token 累计（session_usage）、思考模式覆盖（_thinking_override）
        与消息上下文全部保留，切换对用户是一次无感续聊。切换是手动行为，
        故障转移预算（_failover_tried）复位，新模型仍可触发一次厂商回退。

        Args:
            provider: 目标 provider（由调用方按目标模型构造，
                见 model_manager._build_switched_provider）。
            model: 目标模型名。

        Returns:
            被替换下来的旧 provider（与入参同一实例时返回 None），
            调用方据此 ``await old.close()`` 释放其 HTTP client。
        """
        old = self._provider
        self._provider = provider
        self._model = model
        if old is provider:
            return None
        self._failover_tried = False
        # 语音等场景强制关闭思考时，新 provider 必须继承该覆盖
        if self._thinking_override is not None:
            provider.set_thinking_enabled(self._thinking_override)
        # 思考强度档位覆盖优先（set_thinking_effort 内部会一并管开/关）
        if self._thinking_effort_override is not None:
            provider.set_thinking_effort(self._thinking_effort_override)
        return old

    def update_system_prompt(self, text: str) -> None:
        """就地替换系统提示词（桌面切项目 project_switch 链路）。

        与 switch_model 同构：不重建 QueryLoop —— 会话消息上下文、session_usage
        累计、思考模式覆盖全部保留，只换 ``_system``。切 workdir 后环境段
        （含 workdir）与项目级技能/记忆随之变化，用新提示词就地刷新即可。

        Args:
            text: 新的系统提示词全文。

        @author aceFelix
        """
        self._system = text

    async def compact_now(self, ctx: ToolContext) -> bool:
        """手动触发一次上下文压缩。成功返回 True，跳过/失败返回 False。"""
        if not self._enable_compaction:
            return False
        try:
            result = await compact_messages(
                provider=self._provider,
                model=self._model,
                messages=ctx.messages,
                keep_recent=self._keep_recent_messages,
                max_output_tokens=self._compact_max_output_tokens,
                on_progress=ctx.ui.info if ctx.ui else None,
                task_budget_remaining=self._task_budget_remaining,
            )
            if result.messages_summarized == 0:
                return False
            ctx.messages[:] = result.new_messages
            # 压缩成功后，把摘要持久化到会话记忆文件
            update_session_memory(ctx.workdir, result)
            return True
        except Exception as e:
            if ctx.ui:
                ctx.ui.warn(f"上下文压缩失败，继续使用完整历史: {e}")
            return False

    async def run(
        self,
        user_text: str,
        ctx: ToolContext,
        images: list[ImageContent] | None = None,
    ) -> QueryStats:
        """跑一轮对话（从用户消息开始，直到模型不再调用工具）。

        会修改 ctx.messages（追加 assistant/user 消息）。
        传入的 images 会作为 user message 的 image content block 一并发给模型。
        """
        stats = QueryStats()
        self._network_retried = False  # 每轮重置重试计数

        # ---- Hook: user_prompt ----
        # 钩子可以修改用户输入（modify_input 为字符串则替换）
        try:
            from agent.core.hooks import get_hooks, HookEvent
            hook_result = await get_hooks().trigger(HookEvent.USER_PROMPT, {
                "text": user_text,
                "ctx": ctx,
            })
            if hook_result.modify_input is not None and isinstance(hook_result.modify_input, str):
                user_text = hook_result.modify_input
        except Exception:
            pass  # 非关键异常，不影响主流程

        # 追加用户消息（文本 + 可选图片）
        content_blocks: list[ContentBlock] = [TextContent(text=user_text)]

        # ── Skill 按需加载：触发词匹配 ──
        # system prompt 只含 skill 摘要（省 60k+ token），
        # 用户消息匹配到触发词时，把完整正文作为上下文附加到当前消息。
        try:
            from agent.core.extensions.skills import match_skills_for_message
            skill_content = match_skills_for_message(user_text, ctx.workdir)
            if skill_content:
                content_blocks.insert(0, TextContent(text=skill_content))
        except Exception:
            pass  # skill 加载失败不影响主流程

        if images:
            content_blocks.extend(images)
        ctx.messages.append(Message(role="user", content=content_blocks))

        # ── 分层上下文：冻结前缀 + 滑动窗口（缓存友好）──
        # 原水位线方案原地篡改历史消息 → 破坏 LLM 前缀缓存。
        # LayeredContext 将压缩后的摘要锁定为"冻结区"永不修改，
        # 后续请求前缀稳定 → 缓存持续命中。
        from agent.core.layered_context import LayeredContext
        layered = LayeredContext(ctx.messages)

        if self._enable_compaction:
            # 冻结：总 token（含 system prompt 固定开销）超窗口比例 → 一次性压缩 + 锁定前缀
            # 防抖：冻结后总量增长不足 compact_refreeze_growth 倍不重复压缩
            frozen = await layered.freeze_if_needed(
                self._provider, self._model,
                window_limit=int(self._context_window * self._compact_ratio),
                keep_recent=self._keep_recent_messages,
                base_tokens=estimate_text_tokens(self._system),
                on_progress=ctx.ui.info if ctx.ui else None,
                based_on_total=True,
                refreeze_growth=self._compact_refreeze_growth,
                max_output_tokens=self._compact_max_output_tokens,
            )
            if frozen and ctx.ui:
                ctx.ui.info(f"上下文冻结完成（活跃 {layered.active_tokens()} → 总计 {layered.total_tokens()} tokens）")
            # 压缩成功后，把摘要持久化到会话记忆文件
            if frozen and layered.last_compact_result:
                update_session_memory(ctx.workdir, layered.last_compact_result)
            # 工具结果折叠（仅活跃窗口，不影响冻结区）
            layered.collapse_old_tool_results(keep_recent=self._tool_result_keep_recent)
            # 图片淘汰（仅活跃窗口，不影响冻结区）
            layered.evict_old_images()

        # ── 截断续写熔断（2026-10-14 贪吃蛇空转案）──
        # 新一轮任务开头复位空转检测窗口（只统计本轮调用序列，不跨轮误报）
        from agent.core.policy.loop_detect import get_loop_detector
        get_loop_detector().reset()

        # 思考型模型在 max_tokens 预算内写不完「长思考 + 工具调用 JSON」时，
        # 每轮都被截断 → 续写指令又诱导它用散文继续写代码 → 反复空转直至
        # 烧满迭代。连续续写封顶 _MAX_CONTINUATIONS 次仍凑不出完整响应就
        # 停下来向用户汇报，把决定权交还人。详见 docs/fixlogs/agent-runtime/agent-loop-stall-fix.md。
        # @author aceFelix
        _MAX_CONTINUATIONS = 2
        cont_streak = 0

        for iteration in range(self._max_iterations):
            if ctx.abort_event.is_set():
                stats.stopped_reason = "aborted"
                break

            stats.iterations = iteration + 1

            # 给 LLM 发送分层上下文的冻结快照（冻结区永不改 → 缓存友好）
            # 注意: 用 in-place 切片同步而非重绑定。重绑定会让 ctx.messages 与
            # 调用方持有的列表（如 repl 的 messages）脱钩，导致 assistant 回复
            # 永远进不了调用方的对话历史（自动保存丢回复、len(messages) 不涨、
            # 第 2 轮 LLM 标题永不触发）。
            ctx.messages[:] = layered.messages

            try:
                assistant_msg, stop_event = await self._stream_once(ctx)
            except asyncio.CancelledError:
                # 用户 Ctrl+C 中断 LLM 流式输出
                stats.stopped_reason = "aborted"
                ctx.abort_event.set()
                # 重置 abort_event，否则后续 run() 第一行检查就 break
                ctx.abort_event = asyncio.Event()
                break
            except ProviderError as e:
                # 反应式压缩：API 报 context too long → 强制压缩后重试
                error_str = str(e).lower()
                if self._enable_compaction and any(
                    kw in error_str for kw in ("prompt_too_long", "context_length", "reduce length", "too long")
                ):
                    # 使用 LayeredContext 的反应式压缩（冻结前缀不变）
                    if await layered.compact_reactive(
                        self._provider, self._model,
                        keep_recent=self._keep_recent_messages,
                        max_output_tokens=self._compact_max_output_tokens,
                    ):
                        # 压缩成功后，把摘要持久化到会话记忆文件
                        if layered.last_compact_result:
                            update_session_memory(ctx.workdir, layered.last_compact_result)
                        if ctx.ui:
                            ctx.ui.warn(
                                f"上下文过长，已自动压缩后重试"
                                f"（{layered.total_tokens()} tokens）"
                            )
                        continue  # 重试本轮
                # 网络类错误：自动重试一次（1.5s 退避），最多重试 1 次。
                # 判据改用分类，不再匹配「网络错误」这四个字：旧写法把**用户可见文案**
                # 当控制流开关，谁改一句提示语就会让这条分支静默失效、测试还全绿。
                # 2026-11-03 的实机后果是反过来的那一头：503 被 classify 误判成网络错误，
                # 于是先白耗一次 1.5s 退避 + 一次注定失败的请求，才轮到下面的厂商故障转移。
                from agent.llm.errors import ErrorCategory, effective_category

                if (
                    effective_category(e) == ErrorCategory.NETWORK.value
                    and not self._network_retried
                ):
                    self._network_retried = True
                    # 记下第一次失败的真实原因（含 cause 链）：重试成功后这里
                    # 是唯一的现场，不记就再也查不到了。
                    logger.warning("LLM 网络错误，1.5s 后重试一次: %r", e, exc_info=True)
                    await asyncio.sleep(1.5)
                    if ctx.ui:
                        ctx.ui.warn("网络异常，自动重试中...")
                    continue  # 重试本轮
                # Provider 故障转移：尝试切到备选厂商
                if self._try_failover():
                    if ctx.ui:
                        ctx.ui.warn(f"主 provider 失败，已切到备选厂商: {e}")
                    continue  # 重试本轮

                # LLM 错误: 通知并结束（不回灌错误给 LLM，避免循环）
                # exc_info=True 才能把底层 cause 链写进日志：APIConnectionError
                # 的 str 只有「Connection error.」，真正原因（DNS / TLS / 服务端
                # 断开 / 代理）只能在 cause 里看到。
                logger.error(
                    "LLM 调用失败（stopped_reason=provider_error）: %r", e,
                    exc_info=True,
                )
                if ctx.ui:
                    ctx.ui.error(f"LLM 调用失败: {e}")
                stats.stopped_reason = "provider_error"
                break

            # 过滤空 assistant 消息
            if not assistant_msg.content:
                if ctx.ui:
                    ctx.ui.error("模型返回了空回复，未加入对话历史")
                stats.stopped_reason = "empty_response"
                break

            # 追加到分层上下文（而非 ctx.messages）
            layered.append(assistant_msg)
            if isinstance(stop_event, Stop):
                stats.usage = stop_event.usage

            # 输出截断恢复。
            # reason 口径：openai 协议 finish_reason="length"；anthropic 协议原生
            # stop_reason="max_tokens"（含推理预算耗尽的截断）。此前只认 "length"，
            # 导致 anthropic 协议下截断轮被静默当作最终答案（只剩 thinking、
            # 无正文无工具调用），见 docs/fixlogs/desktop-serve/serve-mcp-truncation-fix.md。
            # @author aceFelix
            if isinstance(stop_event, Stop) and stop_event.reason in ("length", "max_tokens"):
                cont_streak += 1
                if cont_streak > _MAX_CONTINUATIONS:
                    # 熔断：不再回灌续写指令，终止本轮，让用户决定是否
                    # 提高 max_tokens / 换非思考模式 / 重述任务后继续。
                    stats.stopped_reason = "truncation_fuse"
                    if ctx.ui:
                        ctx.ui.warn(
                            f"输出连续 {cont_streak} 次被截断（思考占满了 max_tokens 预算），"
                            "已熔断停止，避免无意义空转。"
                            "建议：/config 提高 max_tokens（当前可能仅 4096）或简述任务后重试"
                        )
                    break
                # 截断轮若已含 tool_use，必须补占位结果后再续写：provider 侧的
                # JSON 容错会让残缺工具调用照样产出（anthropic_provider 对
                # input_json 截断会补 } 或退化为 {"_raw": ...}），而这里不执行
                # 工具 → 不补结果就会留下悬空 tool_use，让该会话所有后续请求被
                # API 拒收（见 docs/fixlogs/agent-runtime/dangling-tool-use-fix.md）。
                # 占位结果与续写指令合并进同一条 user 消息，保持 role 交替合法。
                continuation: list[ContentBlock] = []
                truncated_uses = assistant_msg.get_tool_uses()
                if truncated_uses:
                    continuation.extend(
                        make_placeholder_results(truncated_uses, reason=REASON_TRUNCATED)
                    )
                continuation.append(TextContent(
                    text=(
                        "[输出被截断，请从中断处继续，不要重复已输出的内容。"
                        "注意：成品（代码/文档）必须通过工具调用（如 FileWrite）交付，"
                        "禁止在思考或正文里用散文继续写代码片段]"
                    )
                ))
                if ctx.ui:
                    ctx.ui.warn("⚠ 输出被截断（max_tokens），自动续写...")
                layered.append(Message(role="user", content=continuation))
                continue

            tool_uses = assistant_msg.get_tool_uses()
            if not tool_uses:
                # 模型输出纯文本，本轮结束（完整轮次 → 复位续写计数，
                # 熔断只惩罚「连续」截断，不惩罚零星截断）
                cont_streak = 0
                stats.stopped_reason = stop_event.reason if isinstance(stop_event, Stop) else "stop"
                break

            # 正常推进（本轮产出了工具调用）→ 复位截断计数
            cont_streak = 0
            # 执行工具
            stats.tool_calls += len(tool_uses)
            # 工具执行期退出（中断/异常）必须给这批 tool_use 留下配对结果：
            # assistant 消息已在上面入历史，缺失结果会留下悬空调用，使该会话
            # 所有后续请求被 API 拒收（DeepSeek/Anthropic 报 "tool_use ids were
            # found without tool_result blocks"）。详见
            # docs/fixlogs/agent-runtime/dangling-tool-use-fix.md。
            # @author aceFelix
            try:
                tool_results = await self._orchestrator.execute_calls(tool_uses, ctx)
            except asyncio.CancelledError:
                # 用户 Ctrl+C → 不再 re-raise，优雅退出本轮
                layered.append(Message(
                    role="user",
                    content=make_placeholder_results(tool_uses, reason=REASON_ABORTED),
                ))
                stats.stopped_reason = "aborted"
                ctx.abort_event.set()
                ctx.abort_event = asyncio.Event()  # 重置，否则后续 run() 直接跳过
                break
            except Exception as e:
                # 编排器自身异常（恢复执行器/hook 等非工具内异常）：补齐占位结果
                # 后结束本轮，不让半截历史污染会话
                layered.append(Message(
                    role="user",
                    content=make_placeholder_results(tool_uses, reason=REASON_EXEC_ERROR),
                ))
                if ctx.ui:
                    ctx.ui.error(f"工具执行异常: {type(e).__name__}: {e}")
                stats.stopped_reason = "tool_error"
                break

            # 工具结果追加到分层上下文
            layered.append(
                Message(role="user", content=list(tool_results))
            )

            # Phase 1: 多 Agent 团队——自动检查队友邮箱
            # 先同步 ctx.messages 到 layered 最新状态（含刚追加的工具结果），
            # 让 _inject_teammate_notifications 能看到完整对话历史。
            # 之前缺少这步同步 → 注入函数读到的是旧快照、看不到工具结果，
            # 且注入的消息因长度比较基准错误而无法同步回 layered（死代码）。
            ctx.messages[:] = layered.messages
            _inject_teammate_notifications(ctx)
            # 检查 ctx.messages 是否被注入额外消息（比 layered.messages 多）
            if len(ctx.messages) > len(layered.messages):
                for extra in ctx.messages[len(layered.messages):]:
                    layered.append(extra)
        else:
            # for-else: 达到 max_iterations 仍未结束
            stats.stopped_reason = "max_iterations"
            if ctx.ui:
                # 必须明确"可能停在中间态"：2026-11 一次改贪吃蛇尺寸的会话在第 47 步
                # 被熔断，CSS 已改成新布局而 HTML 还没跟上——文件是坏的，收尾那句话
                # 却说"完成"。用户拿到半成品却毫不知情，比慢更糟。@author aceFelix
                ctx.ui.warn(
                    f"达到最大迭代次数 {self._max_iterations}，强制停止"
                    f"（改动可能停在中间态：继续之前先确认产物还能跑，别当成已完成）"
                )

        # ---- Hook: assistant_response ----
        # 同步 ctx.messages 到分层上下文的最新快照（hooks 读 ctx.messages）
        # in-place 同步，保证调用方持有的原列表引用仍能看到完整对话历史
        ctx.messages[:] = layered.messages

        # 取最后一条 assistant 消息的文本作为响应
        try:
            from agent.core.hooks import get_hooks, HookEvent
            last_assistant = None
            for m in reversed(ctx.messages):
                if m.role == "assistant":
                    last_assistant = m
                    break
            if last_assistant:
                resp_text = "".join(
                    b.text for b in last_assistant.content
                    if hasattr(b, "text")
                )
                await get_hooks().trigger(HookEvent.ASSISTANT_RESPONSE, {
                    "text": resp_text,
                    "stats": stats,
                    "ctx": ctx,
                })
        except Exception:
            pass  # 非关键异常，不影响主流程

        # 会话级累计（本轮 usage 并入，供 /cost 展示缓存命中统计与金额）
        # 金额按**本笔请求实际发生的时段**结算：会话跨峰谷时，用 /cost 那一刻的
        # 时段统一折算会把谷时的便宜单算成高峰价（反之亦然）。@author aceFelix
        from agent.llm import pricing

        turn = stats.usage
        # 未命中 token 已在 provider 归一化时算好（厂商给 prompt_cache_miss_tokens
        # 就取原值，否则按协议推导），这里直接用，不再二次猜协议——猜错会把
        # 缓存单按全价或全价单按缓存价入账。@author aceFelix
        settled = pricing.compute_cost(
            self._model,
            cache_hit_tokens=turn.cache_read_tokens,
            cache_miss_tokens=turn.cache_miss_tokens,
            output_tokens=turn.output_tokens,
        )
        prev = self._session_usage
        self._session_usage = Usage(
            input_tokens=prev.input_tokens + turn.input_tokens,
            output_tokens=prev.output_tokens + turn.output_tokens,
            cache_read_tokens=prev.cache_read_tokens + turn.cache_read_tokens,
            cache_creation_tokens=prev.cache_creation_tokens + turn.cache_creation_tokens,
            cost_cny=prev.cost_cny + (settled.cost_cny if settled.priced else 0.0),
            unpriced_input_tokens=prev.unpriced_input_tokens
            + (0 if settled.priced else turn.input_tokens),
            reasoning_tokens=prev.reasoning_tokens + turn.reasoning_tokens,
            # 只保留最近一次：/cost --raw 用它核对厂商返回的字段口径
            raw_usage=turn.raw_usage or prev.raw_usage,
            # 当前上下文的真实规模（最近一次请求的输入 token，API 实计）
            last_input_tokens=turn.last_input_tokens or prev.last_input_tokens,
            cache_miss_tokens=prev.cache_miss_tokens + turn.cache_miss_tokens,
        )

        self._attrib.add_turn(self._model, turn, settled)

        return stats

    @property
    def session_usage(self) -> Usage:
        """会话级累计 token 用量（跨多轮对话）。"""
        return self._session_usage

    @property
    def cost_by_model(self) -> dict[str, dict[str, float]]:
        """按模型拆分的累计用量与金额（/cost 用来解释"钱花在哪家模型上"）。"""
        return self._attrib.by_model

    @property
    def cache_breaks(self) -> list[dict[str, Any]]:
        """本会话的缓存失效事件（换模型 / 工具块变化），带当时的上下文规模。"""
        return self._attrib.breaks

    def _note_tool_block(self, tool_defs: Any) -> None:
        """兼容入口：实际逻辑在 cache_attribution（纯记账，单独可测）。"""
        self._attrib.note_tool_block(tool_defs)

    @property
    def keep_recent_messages(self) -> int:
        """压缩时保留的最近消息数（供 /compact 提前判断是否值得压缩）。"""
        return self._keep_recent_messages

    @property
    def enable_compaction(self) -> bool:
        """压缩功能是否启用（供 /compact 显示准确原因）。"""
        return self._enable_compaction

    @property
    def context_window(self) -> int:
        """比例压缩模式的模型窗口大小（token）。0 = 未配置（绝对阈值模式）。"""
        return self._context_window

    async def _stream_once(
        self, ctx: ToolContext,
        messages: list[Message] | None = None,
    ) -> tuple[Message, LLMEvent | None]:
        """调用一次 LLM 流式接口，累积成 assistant Message。

        处理顺序:
        1. ThinkingDelta → 累积为 ThinkingContent（思考阶段）
        2. TextDelta → 累积为 TextContent（正式回复）
        3. ToolCall → 累积为 ToolUseContent（工具调用）

        Args:
            ctx: 工具上下文
            messages: 可选的消息列表（None 则用 ctx.messages）。
                      LayeredContext 场景下传入快照，避免原地篡改破坏缓存。

        返回 (assistant_message, 最后一个事件)。
        """
        msgs = messages if messages is not None else ctx.messages
        content_blocks: list[TextContent | ThinkingContent | ToolUseContent] = []
        thinking_buf = ""
        text_buf = ""
        last_event: LLMEvent | None = None

        # 通知 UI: 开始流式
        def _flush_text() -> None:
            nonlocal text_buf
            if text_buf:
                content_blocks.append(TextContent(text=text_buf))

        def _flush_thinking() -> None:
            nonlocal thinking_buf
            if thinking_buf:
                content_blocks.append(ThinkingContent(text=thinking_buf))

        tool_defs = self._build_tool_defs(ctx)
        self._attrib.note_tool_block(tool_defs)

        # Ctrl+C 打断检查点（2026-10-14）：语音模式的 SIGINT 处理器刻意**只置标志不抛
        # 异常**（在主线程 raise 会撕裂 asyncio.run，导致整个进程退出），由
        # _poll_interrupt 线程把 stop_event 转成 ctx.abort_event。但本函数此前只有
        # 「流自然结束」才返回，而 abort_event 只在 run() 的下一轮循环顶部被检查——
        # 深度思考模型一轮流式可跑数十秒、事件源源不断，用户按 Ctrl+C 完全无反应。
        # 故此处逐个事件检查 abort：置位即抛 CancelledError，交由 run() 既有的
        # except 分支收口（不入历史，避免残缺 tool_use 悬空污染会话）。
        # finally 显式 aclose 异步生成器，中断时及时释放底层 HTTP 连接。
        # 详见 docs/fixlogs/agent-runtime/agent-loop-stall-fix.md。
        # @author aceFelix
        stream = self._provider.stream(
            model=self._model,
            system=self._system,
            messages=msgs,
            tools=tool_defs,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
            # 库内**全部**工具名（不只是本轮下发的）：供文本态调用兜底的
            # valid_names 用。纯聊天轮 / 延迟工具都没下 schema，但模型能从系统
            # 提示的名字摘要里知道它们，一旦它把调用写成 DSML 文本，只有按全集
            # 校验才能把调用救回来执行（否则变成一堆裸码）。详见
            # agent/llm/base.py 的 known_tool_names。@author aceFelix
            known_tool_names={t.name for t in self._registry.all()},
        )
        try:
            async for event in stream:
                if ctx.abort_event.is_set():
                    raise asyncio.CancelledError
                last_event = event
                if isinstance(event, ThinkingDelta):
                    # 深度思考：reasoning_content 先于 content 到达
                    if event.text:
                        thinking_buf += event.text
                        if ctx.ui:
                            ctx.ui.assistant_thinking(event.text)
                elif isinstance(event, TextDelta):
                    if event.text:
                        text_buf += event.text
                        if ctx.ui:
                            ctx.ui.assistant_text(event.text)
                        # 阶段三语音模式：文本增量同时喂给 TTS 流式合成
                        if ctx.on_assistant_text is not None:
                            try:
                                ctx.on_assistant_text(event.text)
                            except Exception:
                                pass
                elif isinstance(event, ToolCall):
                    _flush_thinking()
                    _flush_text()
                    thinking_buf = ""
                    text_buf = ""
                    content_blocks.append(
                        ToolUseContent(
                            id=event.id, name=event.name, input=event.input
                        )
                    )
                elif isinstance(event, ToolCallEnd):
                    pass  # 简化: ToolCall 已带完整 input
                elif isinstance(event, Stop):
                    pass  # 记录在 last_event
        except ProviderError:
            _flush_thinking()
            _flush_text()
            if content_blocks:
                msgs.append(Message(role="assistant", content=content_blocks))
            raise
        finally:
            # 思考面板收尾：UI 那边的自动收尾挂在 assistant_text 的第一行里，而「正文
            # 一个字都没到」的失败轮（实机 503：思考 69 字、正文 0 字）走不到那里，于是
            # 面板停在首帧——用户只看到「用户」两字，剩下的思考内容已在缓冲里却不再刷新，
            # Live 也从未 stop。放 finally 里保证异常/中断/取消都收口；实现幂等，且收尾
            # 失败不能掩盖正文里真正的 ProviderError / CancelledError。（aceFelix，2026-11-03）
            end_thinking = getattr(ctx.ui, "end_thinking", None)
            if callable(end_thinking):
                # suppress 而不是 try/except-pass：与仓内同类收尾清理（imap logout、
                # transport close）保持同一写法；收尾失败必须静默，不能掩盖正文里的真异常
                with contextlib.suppress(Exception):
                    end_thinking()
            # 正常耗尽时 aclose 是空操作；被打断/异常退出时确保生成器及早关闭。
            # 关闭本身失败不能外抛：否则会掩盖正文里真正的 ProviderError / 用户的
            # CancelledError（CancelledError 继承 BaseException，需单独子句）。
            # @author aceFelix
            try:
                await stream.aclose()  # type: ignore[attr-defined]
            except (asyncio.CancelledError, Exception):
                pass

        _flush_thinking()
        _flush_text()
        assistant_msg = Message(role="assistant", content=content_blocks)
        return assistant_msg, last_event

    def _try_failover(self) -> bool:
        """尝试切换到备选厂商的模型。成功返回 True，失败/不移用返回 False。"""
        if self._failover_tried or not self._vendor_fallback:
            return False

        self._failover_tried = True
        vendor = self._vendor_fallback

        # 在 custom_models 中找同 vendor 的模型
        for name, cfg in self._custom_models.items():
            if isinstance(cfg, dict) and cfg.get("vendor") == vendor:
                try:
                    from agent.config.settings import Settings
                    from dataclasses import replace
                    from agent.bootstrap import _build_provider

                    # 用自定义模型的配置重建 provider。
                    # vendor 是厂商、provider_sdk 是接入协议，两者都要传给装配层：
                    # 只传 provider_sdk 会让备选模型丢失厂商身份（2026-12-08 命名统一）。
                    api_fmt = cfg.get("provider_sdk", "openai")
                    settings = Settings(vendor=vendor, provider_sdk=api_fmt)
                    custom_settings = replace(
                        settings,
                        vendor=vendor,
                        provider_sdk=api_fmt,
                        base_url=cfg.get("base_url", ""),
                        api_key=cfg.get("api_key", ""),
                    )
                    self._provider = _build_provider(
                        custom_settings,
                        # 备选模型没写 model_type 时走 unknown（按无视觉处理），
                        # 不能默认多模态：故障转移过去的那家常常正是纯文本模型。
                        # @author aceFelix
                        model_type=normalize_model_type(cfg.get("model_type")),
                    )
                    self._model = name
                    # 故障转移后同步思考模式状态：语音模式下必须保持关闭
                    if self._thinking_override is not None:
                        self._provider.set_thinking_enabled(self._thinking_override)
                    # 思考强度档位覆盖优先（重建 provider 后不丢档位）
                    if self._thinking_effort_override is not None:
                        self._provider.set_thinking_effort(self._thinking_effort_override)
                    return True
                except Exception:
                    continue

        return False

    def _build_tool_defs(self, ctx: ToolContext | None = None) -> list[ToolDef]:
        """把注册表里的工具转成给 LLM 的 ToolDef。

        实现已迁至 `agent/core/tool_dispatch.py`（延迟加载分组 + 纯聊天零工具）。
        此处保留方法作为薄委托：既有调用点、测试与文档引用路径均不变。
        策略细节与历史教训见 tool_dispatch 模块 docstring。
        """
        return build_tool_defs(
            self._registry,
            ctx,
            deferred_loading=self._deferred_loading,
            chat_detection=self._chat_detection,
        )

    def _is_chat_only(self, ctx: ToolContext) -> bool:
        """纯聊天检测（实现已迁至 tool_dispatch.is_chat_only，此处保留旧入口）。"""
        return is_chat_only(ctx)


# 多 Agent 团队邮箱自动同步（Phase 1+）已迁到 agent/core/team_notify.py，
# 导入别名见文件头部：_inject_teammate_notifications = inject_teammate_notifications
