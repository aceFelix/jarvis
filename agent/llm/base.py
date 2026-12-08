"""LLM Provider 抽象基类与流式事件类型。

把不同厂商的流式响应统一成下面这套事件序列，query_loop 只依赖这个抽象：

    [TextDelta(text="..."), ..., ToolCall(id, name, input), ToolCallEnd(), TextDelta(...), Stop()]

一轮对话里模型可能输出多段文本 + 多个工具调用 + 结束。
query_loop 消费完事件流后，把 ToolCall 翻译成内部 ToolUseContent，
把 TextDelta 累积成 TextContent。
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal, Union

from agent.core.message import Message
from agent.core.tool import JSONSchema


class ProviderError(RuntimeError):
    """LLM 调用错误（网络/鉴权/限流/超时/厂商过载）。

    `category` 取 `agent.llm.errors.ErrorCategory` 的值（如 ``network`` /
    ``server_error``），供调用方按**分类**选恢复动作（重试、切厂商、直接结束）。

    为什么要多这个字段（2026-11-03 实机）：旧实现只往下传一句用户可见文案，分类在
    `raise ProviderError(classified.user_message)` 那一步就被丢成了字符串，于是
    `query_loop` 只能用「文案里有没有‘网络错误’四个字」来判断该重试还是该切厂商——
    改一个字就让分支静默失效，测试还全绿。

    空串表示未分类（外部直接构造异常时），调用方应回退到关键词匹配以保持旧行为。

    @author aceFelix
    """

    def __init__(self, message: str, category: str = "") -> None:
        super().__init__(message)
        self.category = category


@dataclass
class Usage:
    """token 用量统计。对应原 EMPTY_USAGE。"""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    # 已结算金额（人民币）。由 query_loop 在每笔请求返回后按官方价目与该笔实际
    # 时段（高峰/空闲）分别计算并累加，不是用「折扣系数」反推总额。
    # @author aceFelix
    cost_cny: float = 0.0
    # 未收录价目的模型所占输入 token。>0 时 /cost 必须显示「部分未计价」，
    # 不能把不完整的合计当成整账单。
    unpriced_input_tokens: int = 0
    # 其中属于思考（reasoning）的 token。**已包含在 output_tokens 里**，仅作展示，
    # 不参与计价——OpenAI/DeepSeek 口径下 reasoning 是 completion_tokens 的子集，
    # 相加会重复计费。@author aceFelix
    reasoning_tokens: int = 0
    # 最近一次请求的原始 usage 键值（供 /cost --raw 核对口径，不参与任何计算）
    raw_usage: dict[str, int] | None = None
    # 最近一次请求的输入 token（API 实计）。这就是**当前上下文的真实规模**，
    # 比任何字符估算都准——有实测就不要估算。@author aceFelix
    last_input_tokens: int = 0
    # 累计缓存**未命中**输入 token。厂商直接给了 prompt_cache_miss_tokens 时取原值，
    # 否则从 input 与 hit 推导。有了它，命中率不必再猜协议。@author aceFelix
    cache_miss_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def cache_hit_rate(self) -> float:
        """缓存命中率（百分数 0~100）：累计缓存命中 token / 真实总输入 token。

        **首选口径**：厂商同时给了命中与未命中（如 DeepSeek 的
        ``prompt_cache_hit_tokens`` / ``prompt_cache_miss_tokens``）时，
        直接 ``hit / (hit + miss)``。这是协议无关的精确值，不依赖任何推测。

        **兜底口径**（厂商只给命中数）：按协议区分分母——
        - OpenAI / DashScope 兼容协议：``input_tokens`` 已包含命中部分 → 分母 = input；
        - Anthropic 协议：``input_tokens`` 只记未命中 → 分母 = input + hit。

        协议无法从 Usage 本身得知，用 ``cache_read > input`` 作为
        「input 不含缓存」的信号，代价是极端情况下分母偏大一档，属可接受近似。

        无输入 token（尚未发生 API 调用）时返回 0，调用方据此隐藏指标。

        @author aceFelix
        """
        if self.input_tokens <= 0:
            return 0.0
        if self.cache_miss_tokens > 0:
            # 精确路径：命中 / (命中 + 未命中)
            return self.cache_read_tokens / (self.cache_read_tokens + self.cache_miss_tokens) * 100
        denom = (
            self.input_tokens + self.cache_read_tokens
            if self.cache_read_tokens > self.input_tokens
            else self.input_tokens
        )
        return self.cache_read_tokens / denom * 100 if denom else 0.0


@dataclass
class ThinkingDelta:
    """思维链思考增量（qwen3.7-plus enable_thinking / DeepSeek R1 等）。

    在流式响应中，reasoning_content 先于 content 返回。
    query_loop 将这些累积成 ThinkingContent。
    """

    text: str


@dataclass
class TextDelta:
    """文本增量。query_loop 累积这些成一段 TextContent。"""

    text: str


@dataclass
class ToolCall:
    """模型发起的一个工具调用。

    一次响应流中可能包含多个 ToolCall（并行工具调用）。
    大多数 SDK 会先发 tool_call_start(name) 再发参数 delta，这里为简化，
    直接在事件里给出完整 input（input 可能为空 dict，表示无参调用）。
    """

    id: str
    name: str
    input: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolCallEnd:
    """标记一个工具调用参数流结束（简化版：和 ToolCall 一起到达）。"""

    id: str


@dataclass
class Stop:
    """响应结束。reason: stop | length | content_filter。"""

    reason: str = "stop"
    usage: Usage = field(default_factory=Usage)


# 一个完整的流由这些事件组成
LLMEvent = Union[ThinkingDelta, TextDelta, ToolCall, ToolCallEnd, Stop]


@dataclass
class ToolDef:
    """给 LLM 的工具定义（Provider 翻译成各厂商格式）。

    name/description/input_schema 直接来自 Tool 实例。
    """

    name: str
    description: str
    input_schema: JSONSchema


class LLMProvider(abc.ABC):
    """LLM Provider 抽象。

    实现者需要把 agent.core 的消息和工具定义翻译成厂商格式，调用 API，
    再把流式响应翻译回 LLMEvent 序列。
    """

    name: str = "base"
    #: 厂商（Vendor）。与 ``name``（Provider SDK 名）刻意分开：2026-12-08 命名统一后，
    #: ``name`` 只表示「用哪个 SDK 接入」，``vendor`` 才表示「哪家厂商」。
    #: 默认回退到 ``name``（dashscope/zai/mock 这类 SDK 名与厂商同名的实现无需覆写）。
    default_model: str = ""

    @property
    def vendor(self) -> str:
        """当前 provider 所属厂商（Vendor）。"""
        return self.name

    @abc.abstractmethod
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
        """流式调用。必须 yield LLMEvent 序列，以 Stop 结尾。

        约定:
        - 出错时 raise ProviderError，不要 yield 半截序列。
        - ToolCall 的 input 一定是完整解析后的 dict（不要发参数 delta）。

        Args:
            known_tool_names: **库内真实存在**的全部工具名（不含本轮下发的
                限定）。只供「文本态工具调用兜底」使用：模型可能从系统提示的
                名字摘要里知道 ``ScreenShot`` 这类延迟工具，没走 ToolSearch
                就直接把调用写成 DSML 文本。若只按本轮 ``tools`` 校验，这些调用
                会被全量过滤——既不执行也不报错，用户只看到一堆裸码。

                因此校验口径分两层：``tools`` 决定模型**看得见**什么，
                ``known_tool_names`` 决定泄漏的调用**能不能被救回来执行**。
                None 表示退化为只看 ``tools``（旧行为）。
        """
        ...
        # 让 mypy 满意：这是 async generator
        yield TextDelta("")  # pragma: no cover

    # ---- 思考模式统一控制 ----
    # 各子类按需 override，把开关落地到各自的 API 参数。
    # voice_loop 进入语音模式时调 set_thinking_enabled(False) 关闭思考，
    # 退出时恢复。基类默认空实现（不支持思考的 provider 无需处理）。
    def set_thinking_enabled(self, enabled: bool) -> None:
        """统一开关深度思考模式。默认空实现，子类按需 override。"""
        return None

    def is_thinking_enabled(self) -> bool:
        """返回当前思考模式是否开启。默认 False（不支持思考的 provider）。"""
        return False

    def set_thinking_effort(self, level: str | None) -> None:
        """统一设置思考强度档位（off/low/medium/high/on）。

        默认空实现：不支持思考的 provider 无需处理。子类 override 时把档位
        落到各自的 reasoning_effort / thinking_budget 参数（off 等价关闭思考）。
        桌面壳「思考」选择器与终端 /think 均经此入口。
        """
        return None

    def is_thinking_effort(self) -> str | None:
        """返回当前思考强度档位。默认 None（未设置/不支持思考的 provider）。"""
        return None

    def can_disable_thinking(self, model: str = "") -> bool:
        """该厂商/型号是否允许真正关闭思考（默认 True）。

        MiniMax 的 M4 / M3.1-Flash 等型号强制思考，传 ``disabled`` 会返回 400，
        子类据此让 ``/think off`` 降档而不是照发关闭参数。

        @author aceFelix
        @since 2026-12-08
        """
        return True

    async def close(self) -> None:
        """释放资源（HTTP client 等）。默认空实现。"""
        return None
