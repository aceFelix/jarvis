"""Anthropic Claude Provider。
Anthropic官方 anthropic SDK 的流式接口。
消息格式转换要点:
- agent.core.Message 的 content blocks 翻译成 Anthropic 的 content 格式
- system 消息单独传（Anthropic API 的 system 参数）
- ToolUseContent -> {"type": "tool_use", ...}
- ToolResultContent -> {"type": "tool_result", "tool_use_id": ..., "content": ...}
"""

from __future__ import annotations

import json
from typing import Any, AsyncIterator

from agent.core.message import ImageContent, Message, TextContent, ToolResultContent, ToolUseContent
# 发送前修复 tool_use / tool_result 配对（悬空调用会被 Anthropic 兼容端点整体拒收）
# @author aceFelix
from agent.core.tool_pairing import ensure_tool_pairing
from agent.llm.base import (
    LLMEvent,
    LLMProvider,
    ProviderError,
    Stop,
    TextDelta,
    ThinkingDelta,
    ToolCall,
    ToolCallEnd,
    ToolDef,
    Usage,
)
from agent.llm.cache_policy import CACHE_POLICIES
# 图片能否随消息发出 = 模型有没有视觉能力，判据与 openai/dashscope/zai 同一出处。
# 以前这一家完全没有 skip_images 分支：纯文本模型走 Anthropic 兼容端点时图片照送。
# @author aceFelix
from agent.llm.model_capability import (
    IMAGE_OMITTED_NOTE,
    MODEL_TYPE_UNKNOWN,
    model_has_vision,
)
# 文本态工具调用兜底：DeepSeek 等 Anthropic 兼容端点偶发把工具调用以 DSML 文本吐进
# text block（服务端没拦成 tool_use block），没有兜底时裸码会原样回显且工具不触发。
# @author aceFelix
from agent.llm.text_tool_calls import TextualToolCallGuard


def _block_to_anthropic(block: Any, *, skip_images: bool = False) -> dict[str, Any]:
    """把 agent.core 内容块翻译成 Anthropic content 格式。

    skip_images=True（纯文本或未确认视觉能力）时，图片块换成一句文字省略说明：
    默默抽掉会让模型以为屏幕上什么都没有，而它其实只是没收到。
    （与 openai_provider 同一口径，措辞共用 IMAGE_OMITTED_NOTE）

    @author aceFelix
    """
    if isinstance(block, TextContent):
        return {"type": "text", "text": block.text}
    if isinstance(block, ToolUseContent):
        return {
            "type": "tool_use",
            "id": block.id,
            "name": block.name,
            "input": block.input,
        }
    if isinstance(block, ImageContent):
        # 用户直接传入的图片（/image /paste）
        if skip_images:
            return {"type": "text", "text": f"[附带图片{IMAGE_OMITTED_NOTE}]"}
        return {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": block.media_type,
                "data": block.data,
            },
        }
    if isinstance(block, ToolResultContent):
        # 多模态: 带 images 时 content 序列化成 [text, image...] 列表，
        # 让支持视觉的 Claude 直接看到图片（如 ScreenShot 截图回传）。
        if block.images and not skip_images:
            content_list: list[dict[str, Any]] = [
                {"type": "text", "text": block.content}
            ]
            for img in block.images:
                content_list.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": img.media_type,
                            "data": img.data,
                        },
                    }
                )
            return {
                "type": "tool_result",
                "tool_use_id": block.tool_use_id,
                "content": content_list,
                "is_error": block.is_error,
            }
        if block.images:
            # 无视觉能力：tool_result 收成单串文本（OpenAI 系同样要求 tool 消息为
            # string），并写清图片被省略了多少张。
            text = block.content + f"\n[附带 {len(block.images)} 张图片{IMAGE_OMITTED_NOTE}]"
        else:
            text = block.content
        return {
            "type": "tool_result",
            "tool_use_id": block.tool_use_id,
            "content": text,
            "is_error": block.is_error,
        }
    raise ValueError(f"Unknown content block: {block!r}")


def _messages_to_anthropic(
    messages: list[Message], *, skip_images: bool = False
) -> tuple[str, list[dict[str, Any]]]:
    """转换对话历史。system 消息提取出来单独返回（Anthropic API 要求）。

    skip_images 逐块透传给 _block_to_anthropic（图片与带图 tool_result 在那一层翻译）。

    出口兜底：转换前先跑 ensure_tool_pairing，保证每个 tool_use 后面都有配对的
    tool_result（悬空调用会让请求在受理前就被拒收，用户表现为该会话永久失败，
    见 docs/fixlogs/agent-runtime/dangling-tool-use-fix.md）。
    """
    messages = ensure_tool_pairing(messages)
    from agent.core.message import ThinkingContent
    system_parts: list[str] = []
    api_msgs: list[dict[str, Any]] = []
    for msg in messages:
        if msg.role == "system":
            system_parts.append(msg.get_text())
            continue
        # 过滤掉 ThinkingContent：思考内容是模型内部状态，
        # DeepSeek 等第三方 anthropic 兼容端点不支持 thinking block，
        # 传过去会报 "Unknown content block" 错误
        blocks = [_block_to_anthropic(b, skip_images=skip_images) for b in msg.content
                  if not isinstance(b, ThinkingContent)]
        if not blocks:
            # 空 content 会被 Anthropic 拒收（如只含 thinking 的消息）。补占位文本
            # 而不是跳过：跳过会破坏 user/assistant 交替（同样被拒收）。
            blocks = [{"type": "text", "text": "(此消息不含可发送内容)"}]
        api_msgs.append(
            {
                "role": msg.role,
                "content": blocks,
            }
        )
    return "\n\n".join(system_parts), api_msgs


class AnthropicProvider(LLMProvider):
    """Anthropic Claude provider。需要 ANTHROPIC_API_KEY 环境变量。"""

    default_model = "claude-3-5-sonnet-20241022"

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model_type: str = MODEL_TYPE_UNKNOWN,
        vendor: str = "",
    ) -> None:
        """初始化 Anthropic 客户端。

        Args:
            api_key: Anthropic API Key。
            base_url: 自定义 endpoint（DeepSeek 等 Anthropic 兼容端点）。
            model_type: 视觉能力（"multimodal" / "text" / "unknown"），控制图片块
                是否随消息发送。默认 unknown：这一家以前根本没有这个参数，
                图片对任何模型都照送，“没确认过的就当作有”正是本次修的错。
            vendor: 模型厂商 key（``settings.vendor``）。只用于**展示名**——
                banner 要显示提供商而不是协议；行为分支（思考参数）仍按 URL 推断的
                后端走，避免「厂商=anthropic 但端点是自建代理」时被当成 Anthropic
                原生去发 budget_tokens。

        @author aceFelix
        @updated 2026-12-08
        """
        try:
            import anthropic  # type: ignore
        except ImportError as e:  # pragma: no cover
            raise ProviderError(
                "anthropic 包未安装，请运行: pip install anthropic"
            ) from e
        kwargs: dict[str, Any] = {}
        if api_key:
            kwargs["api_key"] = api_key
        if base_url:
            kwargs["base_url"] = base_url
        self._client = anthropic.AsyncAnthropic(**kwargs)
        self._model_type = model_type  # "text" / "multimodal" / "unknown"
        self._base_url = base_url or ""
        self._vendor = (vendor or "").strip().lower()
        # 行为分支用的后端名：按 URL 推断（保持既有行为不变）
        self._backend = self._derive_name(self._base_url)
        # 展示名：优先真实厂商（banner 显示提供商，不是协议）
        self._display_name = self._vendor if self._is_known_vendor(self._vendor) else self._backend
        # 思考模式标志：默认开启（与 OpenAI Provider 的 enable_thinking=True 保持一致）。
        # voice_loop 通过 set_thinking_enabled(False) 统一关闭。
        # stream() 会根据此标志注入 thinking={"type": "enabled"} 参数。
        self._thinking_enabled = True
        # 运行时思考强度档位（low/medium/high）：Anthropic 原生映射 budget_tokens；
        # DeepSeek 兼容端点 budget_tokens 被忽略，改走顶层 output_config.effort 透传；
        # 其余兼容端点仅支持开/关，档位不改变参数。
        self._thinking_effort: str | None = None

    @property
    def name(self) -> str:  # type: ignore[override]
        """Provider SDK 名（这一家恒为 anthropic）。厂商见 :attr:`vendor`。"""
        return "anthropic"

    @property
    def vendor(self) -> str:  # type: ignore[override]
        """厂商（Vendor）：优先用调用方传入的厂商，认不出才按 URL 推断。"""
        return self._display_name

    @staticmethod
    def _derive_name(base_url: str) -> str:
        if not base_url:
            return "anthropic"
        url_lower = base_url.lower()
        if "deepseek" in url_lower:
            return "deepseek"
        if "anthropic.com" in url_lower:
            return "anthropic"
        return "anthropic_compatible"

    @staticmethod
    def _is_known_vendor(vendor: str) -> bool:
        """该 vendor key 是否是厂商表里的真实厂商（``other``/``custom``/空都不算）。"""
        if not vendor or vendor in ("other", "custom"):
            return False
        from agent.config.vendors import find

        return find(vendor) is not None

    def _is_minimax(self) -> bool:
        """当前端点是否 MiniMax（厂商字段优先，其次 URL 兜底）。"""
        return self._vendor == "minimax" or "minimax" in self._base_url.lower()

    def can_disable_thinking(self, model: str = "") -> bool:
        """该模型是否允许关闭思考（只有 MiniMax 需要区分）。

        官方口径（2026-12-08 查证）：M3 可用 ``thinking={"type": "disabled"}`` 关闭；
        M4 / M3.1 / M2.x **思考始终开启**，传 ``disabled`` 或 ``effort: "none"``
        会返回 400。认不出的型号保守按「不能关」，避免把请求打成 400。

        @author aceFelix
        @since 2026-12-08
        """
        if not self._is_minimax():
            return True
        from agent.llm.thinking import minimax_thinking_forced_on

        return not minimax_thinking_forced_on(model)

    def set_model_type(self, model_type: str) -> None:
        """动态切换模型类型（multimodal / text / unknown）。

        与其他三家同接口：`model_manager` 切模型时会复用同一个 provider 实例，
        靠 ``hasattr(provider, "set_model_type")`` 同步图片处理口径——这一家以前
        没有该方法，所以切完模型图片通路停在旧值上。

        @author aceFelix
        """
        self._model_type = model_type

    @property
    def has_vision(self) -> bool:
        """当前是否会把图片真送出去（只有明确 multimodal 算 True）。"""
        return model_has_vision(self._model_type)

    def set_thinking_enabled(self, enabled: bool) -> None:
        """统一开关深度思考模式。

        Anthropic 的 extended thinking 需在 stream() 中传 thinking={"type": "enabled"}。
        DeepSeek 的 Anthropic 兼容端点同样通过此参数开启思考模式。
        voice_loop 进入语音模式时调 set_thinking_enabled(False) 关闭。
        """
        self._thinking_enabled = bool(enabled)

    def is_thinking_enabled(self) -> bool:
        """返回当前思考模式是否开启。"""
        return self._thinking_enabled

    def set_thinking_effort(self, level: str | None) -> None:
        """设置思考强度档位（off 关闭；low/medium/high 开启并映射 budget_tokens）。"""
        if level in (None, "off"):
            self.set_thinking_enabled(False)
            self._thinking_effort = None
            return
        self.set_thinking_enabled(True)
        self._thinking_effort = None if level == "on" else level

    def is_thinking_effort(self) -> str | None:
        """返回当前思考强度档位（关闭时为 off）。"""
        if not self._thinking_enabled:
            return "off"
        return self._thinking_effort or "on"

    async def stream(
        self,
        *,
        model: str,
        system: str,
        messages: list[Message],
        tools: list[ToolDef],
        max_tokens: int = 4096,
        temperature: float | None = None,
        known_tool_names: set[str] | None = None,
    ) -> AsyncIterator[LLMEvent]:
        # 把 agent.core 消息合并进 system
        sys_from_msgs, api_msgs = _messages_to_anthropic(
            messages, skip_images=not model_has_vision(self._model_type)
        )
        full_system = "\n\n".join(p for p in [system, sys_from_msgs] if p)

        tool_defs = [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": t.input_schema,
            }
            for t in tools
        ]

        # ---- Prompt Caching: 在 system 和 tools 上标记 cache_control 断点 ----
        # Anthropic 缓存前缀匹配：system + tools 是每次请求最稳定的前缀，
        # 标记后服务端会缓存这部分的 KV，后续请求命中时 input token 费用降 90%。
        # 策略配置见 agent.llm.cache_policy.CACHE_POLICIES["anthropic"]
        system_blocks: list[dict[str, Any]] = [
            {"type": "text", "text": full_system, "cache_control": {"type": "ephemeral"}}
        ]
        # 在最后一个 tool 上标记断点（tools 整体作为前缀的一部分被缓存）
        if tool_defs:
            tool_defs[-1]["cache_control"] = {"type": "ephemeral"}

        # 滚动断点：最后一条 user 消息上打标记 —— 多轮对话中该位置逐轮滚动，
        # 每轮命中即续期 5 分钟 TTL，且不会破坏 system/tools 的独立缓存块。
        # 注意：CACHE_POLICIES 必须在此处（函数内首次引用前）绑定，
        # 否则下方 usage 解析的 import 会把它遮蔽为局部变量导致 UnboundLocalError。
        from agent.llm.cache_policy import CACHE_POLICIES, apply_cache_markers
        apply_cache_markers(api_msgs, CACHE_POLICIES.get("anthropic"), tool_defs=tool_defs)

        request_kwargs: dict[str, Any] = {
            "model": model or self.default_model,
            "system": system_blocks,
            "messages": api_msgs,
            "max_tokens": max_tokens,
        }
        if tool_defs:
            request_kwargs["tools"] = tool_defs

        # ---- 思考模式参数注入 ----
        # DeepSeek Anthropic 兼容端点：thinking={"type": "enabled/disabled"} 控制开关
        #   ⚠ DeepSeek 思考模式默认打开，必须显式传 {"type": "disabled"} 才能关闭，
        #     仅不传参数会走默认值（开），导致 /think off 后仍输出思考过程。
        # Anthropic 原生端点：需要额外 budget_tokens（最小 1024），默认关闭，
        #   不传参数即关闭，但显式传 disabled 也兼容。
        # 思考模式不支持 temperature（DeepSeek 文档：设置不会报错但不生效）
        if self._thinking_enabled:
            if self._backend == "anthropic":
                # Anthropic 原生 extended thinking 需要预算 token（最小 1024）；
                # 按统一强度档位取预算，无档位时回退默认 10000。@author aceFelix
                _budget_map = {"low": 1024, "medium": 4096, "high": 10000}
                _budget = _budget_map.get(self._thinking_effort or "", 10000)
                request_kwargs["thinking"] = {
                    "type": "enabled",
                    "budget_tokens": _budget,
                }
            elif self._is_minimax():
                # MiniMax 只认 adaptive / disabled，不认 enabled（官方文档 2026-12-08）；
                # 深度走顶层 output_config.effort（low/medium/high/xhigh/max）。
                # @author aceFelix
                # @since 2026-12-08
                request_kwargs["thinking"] = {"type": "adaptive"}
                _effort = {"low": "low", "medium": "medium", "high": "high"}.get(
                    self._thinking_effort or ""
                )
                if _effort:
                    request_kwargs["output_config"] = {"effort": _effort}
            else:
                # DeepSeek 等兼容端点只需 type，不需要 budget_tokens
                #（DeepSeek 官方 Anthropic 兼容文档：thinking.budget_tokens is ignored）
                request_kwargs["thinking"] = {"type": "enabled"}
                # DeepSeek 的思考强度走顶层 output_config.effort 透传（官方文档：
                # output_config 仅支持 effort；档位 low/high/max，medium 官方映射为
                # high）。此前档位不下发，低/中/高发出的请求完全相同。
                # @author aceFelix
                if self._backend == "deepseek" and self._thinking_effort:
                    _effort_map = {"low": "low", "medium": "high", "high": "max"}
                    _effort = _effort_map.get(self._thinking_effort)
                    if _effort:
                        request_kwargs["output_config"] = {"effort": _effort}
            # 思考模式下不传 temperature（DeepSeek 文档：思考模式不支持 temperature）
        else:
            # 显式关闭思考模式——DeepSeek 兼容端点默认是开的，不传会漏
            if self._is_minimax() and not self.can_disable_thinking(model):
                # M4 / M3.1 / M2.x 思考无法关闭：发 disabled 会 400，
                # 只能把深度降到最低档（用户拍板：降到 low）。
                # @author aceFelix
                # @since 2026-12-08
                request_kwargs["output_config"] = {"effort": "low"}
            else:
                request_kwargs["thinking"] = {"type": "disabled"}
            if temperature is not None:
                request_kwargs["temperature"] = temperature

        try:
            async with self._client.messages.stream(**request_kwargs) as stream:
                # 工具调用参数按 index 累积
                # 不依赖 SDK 的 get_final_message()——DeepSeek 等兼容端点
                # 可能不正确实现 final message 聚合。
                content_blocks: dict[int, dict[str, Any]] = {}
                text_buf = ""
                # 文本态工具调用兜底守卫：过滤泄漏进 text block 的 DSML/XML，
                # 流末把泄漏文本转成真实 ToolCall（见 llm/text_tool_calls.py）
                # valid_names = 本轮下发的 ∪ 库内存在的（known_tool_names），
                # 否则模型凭提示词习惯写出的延迟工具调用会被全部过滤。
                _valid = set(t.name for t in tools) | set(known_tool_names or ())
                guard = TextualToolCallGuard(_valid)

                async for event in stream:
                    if event.type == "message_start":
                        continue
                    # 文本增量
                    if event.type == "content_block_delta":
                        delta = event.delta
                        if delta.type == "text_delta":
                            # 走泄漏过滤器：正常文本即时回显，命中 DSML 标记后转缓存不回显
                            _safe = guard.feed(delta.text)
                            if _safe:
                                text_buf += _safe
                                yield TextDelta(text=_safe)
                        elif delta.type == "thinking_delta":
                            # 思考模式下的思维链内容（DeepSeek/Anthropic extended thinking）
                            # thinking_delta 带 .thinking 属性，不是 .text
                            yield ThinkingDelta(text=delta.thinking)
                        elif delta.type == "input_json_delta":
                            # 累积工具参数 JSON 片段（关键修复！）
                            idx = event.index
                            if idx in content_blocks:
                                if "input_json" not in content_blocks[idx]:
                                    content_blocks[idx]["input_json"] = ""
                                content_blocks[idx]["input_json"] += delta.partial_json
                    elif event.type == "content_block_start":
                        block = event.content_block
                        idx = event.index
                        if block.type == "tool_use":
                            content_blocks[idx] = {
                                "id": block.id,
                                "name": block.name,
                                "input_json": "",
                            }
                        elif block.type == "text":
                            # text block 已在 content_block_delta 处理
                            pass
                        # thinking block 的内容通过 thinking_delta 事件流式接收，
                        # 这里不需要额外处理 content_block_start

                # 释放过滤器尾缓冲里剩余的确定安全文本
                _tail = guard.flush()
                if _tail:
                    yield TextDelta(text=_tail)

                # 流结束后，解析累积的工具调用
                for idx in sorted(content_blocks.keys()):
                    entry = content_blocks[idx]
                    raw_json = entry.get("input_json", "")
                    if raw_json:
                        try:
                            parsed_input = json.loads(raw_json)
                        except json.JSONDecodeError:
                            # 容错：尝试修复未闭合的 JSON
                            fixed = raw_json
                            while fixed.count("{") > fixed.count("}"):
                                fixed += "}"
                            try:
                                parsed_input = json.loads(fixed)
                            except json.JSONDecodeError:
                                parsed_input = {"_raw": raw_json}
                    else:
                        parsed_input = {}

                    yield ToolCall(
                        id=entry["id"],
                        name=entry["name"],
                        input=parsed_input,
                    )
                    yield ToolCallEnd(id=entry["id"])

                # 兜底：整轮没有结构化 tool_use，但正文泄漏了文本态调用 → 解析成真实调用
                # （DeepSeek 等 Anthropic 兼容端点的 DSML 泄漏，见 llm/text_tool_calls.py）
                if not content_blocks:
                    for pc in guard.drain():
                        yield ToolCall(id=pc.id, name=pc.name, input=pc.input)
                        yield ToolCallEnd(id=pc.id)
                    # 兜底未产出任何调用（如本轮未发工具 schema）时，把吞掉的原文
                    # 补回显，避免「半句话静默结束」——宁可看到裸码也不能丢信息
                    _rescued = guard.rescue_text
                    if _rescued:
                        yield TextDelta(text=_rescued)

                # 获取 usage（不依赖 final message 的 content）
                try:
                    final = await stream.get_final_message()
                    u = final.usage
                    # 缓存统计按实际厂商查表归一化——Anthropic 兼容端点可能是
                    # DeepSeek 等第三方实现，其 cache_read_input_tokens 语义与
                    # Anthropic 官方不同（如 DeepSeek 返回累计值而非单次命中），
                    # 必须按 self.name 对应的策略字段解析。
                    # 关键：Anthropic 协议下 input_tokens 不含缓存命中部分，
                    # 必须传 input_includes_cache=False，否则备选字段的合理性
                    # 校验会误判命中数（远大于未命中 input_tokens）为累计值异常而丢弃。
                    from agent.llm.cache_policy import CACHE_POLICIES, parse_cache_usage
                    cache_cfg = CACHE_POLICIES.get(self.vendor)
                    cached, created = (0, 0)
                    if cache_cfg:
                        cached, created = parse_cache_usage(
                            u, cache_cfg,
                            input_tokens=u.input_tokens,
                            input_includes_cache=False,  # Anthropic 协议：input_tokens 不含缓存
                        )
                    else:
                        # 未注册厂商回退 Anthropic 官方字段
                        cached = getattr(u, "cache_read_input_tokens", 0) or 0
                        created = getattr(u, "cache_creation_input_tokens", 0) or 0
                    usage = Usage(
                        input_tokens=u.input_tokens,
                        output_tokens=u.output_tokens,
                        cache_read_tokens=cached,
                        cache_creation_tokens=created,
                    )
                    stop_reason = final.stop_reason or "stop"
                except Exception:
                    usage = Usage()
                    stop_reason = "stop"

                yield Stop(reason=stop_reason, usage=usage)
        except Exception as e:
            from agent.llm.errors import to_provider_error
            # 带上分类结果，避免下游靠匹配用户可见文案选恢复动作
            raise to_provider_error(e) from e

    async def close(self) -> None:
        await self._client.close()
