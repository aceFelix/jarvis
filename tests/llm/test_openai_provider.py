"""OpenAIProvider 单元测试 — mock HTTP 验证参数构造、流式解析、错误处理。

测试覆盖:
- _derive_name 厂商检测
- stream() 参数构造（thinking 参数注入）
- 流式事件解析（ThinkingDelta / TextDelta / ToolCall / Stop）
- 错误处理（API 错误 → ProviderError）
- 消息序列化（_messages_to_openai）

@author aceFelix
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, AsyncIterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agent.core.message import Message, TextContent, ThinkingContent, ToolUseContent, ToolResultContent
from agent.llm.base import (
    LLMEvent,
    ProviderError,
    Stop,
    TextDelta,
    ThinkingDelta,
    ToolCall,
    ToolCallEnd,
    ToolDef,
    Usage,
)
from agent.llm.openai_provider import OpenAIProvider, _messages_to_openai, _parse_tool_args


# ── Mock 辅助 ──

@dataclass
class _MockDelta:
    """模拟 OpenAI stream chunk delta。"""
    content: str | None = None
    reasoning_content: str | None = None
    tool_calls: list | None = None


@dataclass
class _MockChoice:
    """模拟 OpenAI stream chunk choice。"""
    delta: _MockDelta = field(default_factory=_MockDelta)
    finish_reason: str | None = None


@dataclass
class _MockUsage:
    """模拟 OpenAI usage 信息。"""
    prompt_tokens: int = 100
    completion_tokens: int = 50
    prompt_tokens_details: Any | None = None


@dataclass
class _MockChunk:
    """模拟 OpenAI stream chunk。"""
    choices: list[_MockChoice] = field(default_factory=lambda: [_MockChoice()])
    usage: _MockUsage | None = None


def _make_chunk(
    content: str | None = None,
    reasoning: str | None = None,
    tool_calls: list | None = None,
    finish_reason: str | None = None,
    usage: _MockUsage | None = None,
) -> _MockChunk:
    return _MockChunk(
        choices=[_MockChoice(
            delta=_MockDelta(content=content, reasoning_content=reasoning, tool_calls=tool_calls),
            finish_reason=finish_reason,
        )],
        usage=usage,
    )


def _make_stream(*chunks: _MockChunk):
    """构造模拟的异步流式响应。"""
    async def _gen():
        for c in chunks:
            yield c
    return _gen()


# ── Provider 实例 ──

@pytest.fixture
def provider() -> OpenAIProvider:
    """不带 api_key 的 OpenAIProvider（mock openai 包 + client）。"""
    mock_client = MagicMock()
    mock_client.chat.completions.create = AsyncMock()
    with patch("openai.AsyncOpenAI", return_value=mock_client):
        p = OpenAIProvider(api_key="sk-test", base_url=None,
                          enable_thinking=False, thinking_budget=0)
        return p


@pytest.fixture
def thinking_provider() -> OpenAIProvider:
    """开启思考的 OpenAIProvider（mock openai 包 + client）。"""
    mock_client = MagicMock()
    mock_client.chat.completions.create = AsyncMock()
    with patch("openai.AsyncOpenAI", return_value=mock_client):
        p = OpenAIProvider(api_key="sk-test", base_url="https://api.deepseek.com/v1",
                          enable_thinking=True, thinking_budget=2000)
        return p


# ── 测试 ──

class TestDeriveName:
    """_derive_name 配置表驱动测试。"""

    def test_dashscope_detection(self) -> None:
        assert OpenAIProvider._derive_name("https://dashscope.aliyuncs.com/v1") == "dashscope"

    def test_deepseek_detection(self) -> None:
        assert OpenAIProvider._derive_name("https://api.deepseek.com/v1") == "deepseek"

    def test_zhipu_detection(self) -> None:
        assert OpenAIProvider._derive_name("https://open.bigmodel.cn/api/v4") == "zhipu"

    def test_empty_url_default(self) -> None:
        assert OpenAIProvider._derive_name("") == "openai"

    def test_unknown_url_fallback(self) -> None:
        assert OpenAIProvider._derive_name("https://api.unknown.com/v1") == "openai_compatible"


class TestParameterConstruction:
    """stream() 请求参数构造测试（thinking 注入）。"""

    @pytest.mark.asyncio
    async def test_deepseek_thinking_params_injected(self, thinking_provider: OpenAIProvider) -> None:
        """DeepSeek provider 应注入 thinking.type + reasoning_effort。"""
        msgs = [Message(role="user", content=[TextContent(text="hello")])]

        mock_create = AsyncMock()
        mock_create.return_value = _make_stream(
            _make_chunk(content="hi", finish_reason="stop",
                       usage=_MockUsage(prompt_tokens=100, completion_tokens=2))
        )
        thinking_provider._client.chat.completions.create = mock_create

        events = [e async for e in thinking_provider.stream(
            model="deepseek-chat", system="sys", messages=msgs, tools=[], max_tokens=100
        )]

        # 验证 thinking 参数被注入
        call_kwargs = mock_create.call_args.kwargs
        assert "extra_body" in call_kwargs
        assert call_kwargs["extra_body"]["thinking"] == {"type": "enabled"}
        assert call_kwargs.get("reasoning_effort") == "high"
        # 验证流式输出
        assert any(isinstance(e, TextDelta) for e in events)
        assert any(isinstance(e, Stop) for e in events)

    @pytest.mark.asyncio
    async def test_dashscope_thinking_params_injected(self) -> None:
        """DashScope provider 应注入 enable_thinking + thinking_budget。"""
        with patch("openai.AsyncOpenAI") as mock_cls:
            p = OpenAIProvider(api_key="sk-test", base_url="https://dashscope.aliyuncs.com/v1",
                              enable_thinking=True, thinking_budget=1000)
        msgs = [Message(role="user", content=[TextContent(text="hello")])]

        mock_create = AsyncMock()
        mock_create.return_value = _make_stream(
            _make_chunk(content="hi", finish_reason="stop",
                       usage=_MockUsage(prompt_tokens=100, completion_tokens=2))
        )
        p._client.chat.completions.create = mock_create

        _ = [e async for e in p.stream(model="qwen", system="sys", messages=msgs, tools=[], max_tokens=100)]

        call_kwargs = mock_create.call_args.kwargs
        assert call_kwargs["extra_body"]["enable_thinking"] is True
        assert call_kwargs["extra_body"]["thinking_budget"] == 1000

    @pytest.mark.asyncio
    async def test_openai_no_thinking_params(self, provider: OpenAIProvider) -> None:
        """OpenAI（不支持思考）不应注入任何 thinking 参数。"""
        msgs = [Message(role="user", content=[TextContent(text="hello")])]

        mock_create = AsyncMock()
        mock_create.return_value = _make_stream(
            _make_chunk(content="hi", finish_reason="stop",
                       usage=_MockUsage(prompt_tokens=100, completion_tokens=2))
        )
        provider._client.chat.completions.create = mock_create

        _ = [e async for e in provider.stream(model="gpt-4o", system="sys", messages=msgs, tools=[], max_tokens=100)]

        call_kwargs = mock_create.call_args.kwargs
        assert "extra_body" not in call_kwargs or "thinking" not in str(call_kwargs.get("extra_body", {}))


    @pytest.mark.asyncio
    async def test_minimax_m4_thinking_off_degrades_to_low(self) -> None:
        """MiniMax M4 无法关闭思考：off 时不能发 disabled（400），改为 adaptive+low。"""
        with patch("openai.AsyncOpenAI"):
            p = OpenAIProvider(api_key="sk-test", base_url="https://api.minimaxi.com/v1",
                              enable_thinking=False)
        msgs = [Message(role="user", content=[TextContent(text="hello")])]

        mock_create = AsyncMock()
        mock_create.return_value = _make_stream(
            _make_chunk(content="hi", finish_reason="stop",
                       usage=_MockUsage(prompt_tokens=100, completion_tokens=2))
        )
        p._client.chat.completions.create = mock_create

        _ = [e async for e in p.stream(model="MiniMax-M4", system="sys",
                                        messages=msgs, tools=[], max_tokens=100)]

        call_kwargs = mock_create.call_args.kwargs
        assert call_kwargs["extra_body"]["thinking"] == {"type": "adaptive"}
        assert call_kwargs.get("reasoning_effort") == "low"
        assert p.can_disable_thinking("MiniMax-M4") is False

    @pytest.mark.asyncio
    async def test_minimax_m3_thinking_off_sends_disabled(self) -> None:
        """MiniMax M3 支持关闭：off 时应发 thinking.type=disabled。"""
        with patch("openai.AsyncOpenAI"):
            p = OpenAIProvider(api_key="sk-test", base_url="https://api.minimaxi.com/v1",
                              enable_thinking=False)
        msgs = [Message(role="user", content=[TextContent(text="hello")])]

        mock_create = AsyncMock()
        mock_create.return_value = _make_stream(
            _make_chunk(content="hi", finish_reason="stop",
                       usage=_MockUsage(prompt_tokens=100, completion_tokens=2))
        )
        p._client.chat.completions.create = mock_create

        _ = [e async for e in p.stream(model="MiniMax-M3", system="sys",
                                        messages=msgs, tools=[], max_tokens=100)]

        call_kwargs = mock_create.call_args.kwargs
        assert call_kwargs["extra_body"]["thinking"] == {"type": "disabled"}
        assert "reasoning_effort" not in call_kwargs
        assert p.can_disable_thinking("MiniMax-M3") is True

    @pytest.mark.asyncio
    async def test_minimax_thinking_on_injects_effort(self) -> None:
        """MiniMax 开启思考：thinking=adaptive + reasoning_effort 跟随统一档位。"""
        with patch("openai.AsyncOpenAI"):
            p = OpenAIProvider(api_key="sk-test", base_url="https://api.minimaxi.com/v1",
                              enable_thinking=True)
        p.set_thinking_effort("high")
        msgs = [Message(role="user", content=[TextContent(text="hello")])]

        mock_create = AsyncMock()
        mock_create.return_value = _make_stream(
            _make_chunk(content="hi", finish_reason="stop",
                       usage=_MockUsage(prompt_tokens=100, completion_tokens=2))
        )
        p._client.chat.completions.create = mock_create

        _ = [e async for e in p.stream(model="MiniMax-M4", system="sys",
                                        messages=msgs, tools=[], max_tokens=100)]

        call_kwargs = mock_create.call_args.kwargs
        assert call_kwargs["extra_body"]["thinking"] == {"type": "adaptive"}
        assert call_kwargs.get("reasoning_effort") == "high"


    @pytest.mark.asyncio
    async def test_moonshot_k3_effort_only_no_thinking_field(self) -> None:
        """Kimi K3 不支持 thinking：只发 reasoning_effort，不发 extra_body.thinking。"""
        with patch("openai.AsyncOpenAI"):
            p = OpenAIProvider(api_key="sk-test", base_url="https://api.moonshot.cn/v1",
                              enable_thinking=True)
        p.set_thinking_effort("high")
        msgs = [Message(role="user", content=[TextContent(text="hello")])]

        mock_create = AsyncMock()
        mock_create.return_value = _make_stream(
            _make_chunk(content="hi", finish_reason="stop",
                       usage=_MockUsage(prompt_tokens=100, completion_tokens=2))
        )
        p._client.chat.completions.create = mock_create

        _ = [e async for e in p.stream(model="kimi-k3.1-pro", system="sys",
                                        messages=msgs, tools=[], max_tokens=100)]

        call_kwargs = mock_create.call_args.kwargs
        assert "extra_body" not in call_kwargs  # 官方不支持 thinking
        assert call_kwargs.get("reasoning_effort") == "max"
        assert p.can_disable_thinking("kimi-k3.1-pro") is False
        assert p.can_disable_thinking("kimi-k2.6") is True

    def test_moonshot_k3_history_carries_reasoning_content(self) -> None:
        """K3 Preserved Thinking：回传历史 assistant 时带上 reasoning_content。"""
        msgs = [
            Message(role="user", content=[TextContent(text="hi")]),
            Message(role="assistant", content=[
                ThinkingContent(text="先想一下"),
                TextContent(text="你好"),
            ]),
        ]
        with_reasoning = _messages_to_openai(msgs, "sys", include_reasoning=True)
        assert with_reasoning[2]["reasoning_content"] == "先想一下"
        assert with_reasoning[2]["content"] == "你好"

        without = _messages_to_openai(msgs, "sys")
        assert "reasoning_content" not in without[2]


class TestStreamParsing:
    """流式事件解析测试。"""

    @pytest.mark.asyncio
    async def test_text_stream(self, provider: OpenAIProvider) -> None:
        """普通文本流应产出 TextDelta → Stop。"""
        msgs = [Message(role="user", content=[TextContent(text="hello")])]

        mock_create = AsyncMock()
        mock_create.return_value = _make_stream(
            _make_chunk(content="Hello"),
            _make_chunk(content=" world", finish_reason="stop",
                       usage=_MockUsage(prompt_tokens=100, completion_tokens=5)),
        )
        provider._client.chat.completions.create = mock_create

        events = [e async for e in provider.stream(
            model="gpt-4o", system="sys", messages=msgs, tools=[], max_tokens=100
        )]

        text_events = [e for e in events if isinstance(e, TextDelta)]
        assert len(text_events) == 2
        assert text_events[0].text == "Hello"
        assert text_events[1].text == " world"

        stop_events = [e for e in events if isinstance(e, Stop)]
        assert len(stop_events) == 1
        assert stop_events[0].usage.input_tokens == 100

    @pytest.mark.asyncio
    async def test_thinking_stream(self, thinking_provider: OpenAIProvider) -> None:
        """思考模式流应产出 ThinkingDelta → TextDelta。"""
        msgs = [Message(role="user", content=[TextContent(text="复杂问题")])]

        mock_create = AsyncMock()
        mock_create.return_value = _make_stream(
            _make_chunk(reasoning="让我思考一下..."),
            _make_chunk(content="答案是42", finish_reason="stop",
                       usage=_MockUsage(prompt_tokens=200, completion_tokens=10)),
        )
        thinking_provider._client.chat.completions.create = mock_create

        events = [e async for e in thinking_provider.stream(
            model="deepseek-chat", system="sys", messages=msgs, tools=[], max_tokens=100
        )]

        thinking_events = [e for e in events if isinstance(e, ThinkingDelta)]
        assert len(thinking_events) == 1
        assert "思考" in thinking_events[0].text

        text_events = [e for e in events if isinstance(e, TextDelta)]
        assert len(text_events) == 1

    @pytest.mark.asyncio
    async def test_tool_call_stream(self, provider: OpenAIProvider) -> None:
        """工具调用流应产出 ToolCall + ToolCallEnd。"""
        msgs = [Message(role="user", content=[TextContent(text="查天气")])]

        # 模拟 tool_call delta（OpenAI 流式分片）
        class _MockToolCall:
            index: int = 0
            id: str = "call_123"
            function: Any = None

        class _MockFunction:
            name: str = "Bash"
            arguments: str = '{"command": "date"}'

        tc = _MockToolCall()
        tc.function = _MockFunction()

        mock_create = AsyncMock()
        mock_create.return_value = _make_stream(
            _make_chunk(tool_calls=[tc], finish_reason="tool_calls",
                       usage=_MockUsage(prompt_tokens=100, completion_tokens=20)),
        )
        provider._client.chat.completions.create = mock_create

        events = [e async for e in provider.stream(
            model="gpt-4o", system="sys", messages=msgs, tools=[
                ToolDef(name="Bash", description="Run a command", input_schema={})
            ], max_tokens=100
        )]

        tool_events = [e for e in events if isinstance(e, ToolCall)]
        assert len(tool_events) == 1
        assert tool_events[0].name == "Bash"
        assert tool_events[0].input == {"command": "date"}

        tool_end = [e for e in events if isinstance(e, ToolCallEnd)]
        assert len(tool_end) == 1


class TestErrorHandling:
    """错误处理测试。"""

    @pytest.mark.asyncio
    async def test_api_error_raises_provider_error(self, provider: OpenAIProvider) -> None:
        """API 调用失败应抛出 ProviderError（含分类后的用户友好消息）。"""
        msgs = [Message(role="user", content=[TextContent(text="hello")])]

        mock_create = AsyncMock(side_effect=RuntimeError("Connection refused"))
        provider._client.chat.completions.create = mock_create

        with pytest.raises(ProviderError, match="网络错误"):
            _ = [e async for e in provider.stream(
                model="gpt-4o", system="sys", messages=msgs, tools=[], max_tokens=100
            )]


class TestMessagesToOpenAI:
    """_messages_to_openai 序列化测试。"""

    def test_simple_user_message(self) -> None:
        msgs = [Message(role="user", content=[TextContent(text="hello")])]
        result = _messages_to_openai(msgs, "system")
        assert result[0]["role"] == "system"
        assert result[1]["role"] == "user"

    def test_tool_use_and_result_roundtrip(self) -> None:
        """工具调用 + 结果应正确序列化为 OpenAI 格式。"""
        msgs = [
            Message(role="assistant", content=[
                ToolUseContent(id="call_1", name="Bash", input={"cmd": "date"})
            ]),
            Message(role="user", content=[
                ToolResultContent(tool_use_id="call_1", content="2026-07-30")
            ]),
        ]
        result = _messages_to_openai(msgs, "system")
        # 第一个是 system
        assert result[0]["role"] == "system"
        # 第二个是 assistant + tool_calls
        assert result[1]["role"] == "assistant"
        assert result[1]["tool_calls"][0]["function"]["name"] == "Bash"
        # 第三个是 tool result
        assert result[2]["role"] == "tool"
        assert "2026-07-30" in result[2]["content"]

    def test_tool_result_with_images_in_text_mode(self) -> None:
        """纯文本模式下，tool result 中的图片应替换为文字说明。

        输入含配对的 assistant tool_use：孤儿 tool_result 会被
        ensure_tool_pairing 丢弃（协议不允许没有调用的结果）。
        """
        from agent.core.message import ImageContent
        img = ImageContent(media_type="image/jpeg", data="fake")
        msgs = [
            Message(role="assistant", content=[
                ToolUseContent(id="call_1", name="ScreenShot", input={})
            ]),
            Message(role="user", content=[
                ToolResultContent(tool_use_id="call_1", content="截图", images=[img])
            ]),
        ]
        result = _messages_to_openai(msgs, "system", skip_images=True)
        tool_content = result[2]["content"]
        # 旧断言写的是「纯文本模型」在文案里——而 skip_images=True 现在也涵盖
        # model_type=unknown（没人声明过视觉能力），那句是在替模型下一个它
        # 无法证实的结论。改钉「图片已省略 + 张数」：这两项才是真事实。
        # @author aceFelix
        assert "图片已省略" in tool_content
        assert "1 张图片" in tool_content


class TestParseToolArgs:
    """_parse_tool_args 容错解析测试。"""

    def test_valid_json(self) -> None:
        assert _parse_tool_args('{"key": "value"}') == {"key": "value"}

    def test_truncated_bracket(self) -> None:
        """截断的 JSON（缺 }）应自动补全。"""
        result = _parse_tool_args('{"cmd": "ls"')
        assert result == {"cmd": "ls"}

    def test_truncated_string_and_bracket(self) -> None:
        """未闭合字符串 + 缺 } 的极端截断应返回空（安全回退）。"""
        result = _parse_tool_args('{"cmd": "ls')
        assert result == {}

    def test_empty_string(self) -> None:
        assert _parse_tool_args("") == {}

    def test_garbled_text_fallback(self) -> None:
        """乱码文本应返回空字典。"""
        assert _parse_tool_args("not json at all") == {}


class TestTextualToolCallFallback:
    """DSML 泄漏进 content 文本时的端到端兜底（stream() 层）。

    复现 deepseek-flash 偶发把工具调用以 DSML 文本形式吐进正文、无结构化
    tool_calls 的场景：provider 应过滤掉裸码回显并解析成真实 ToolCall。

    @author aceFelix
    """

    @pytest.mark.asyncio
    async def test_dsml_leak_becomes_real_toolcall(self, provider: OpenAIProvider) -> None:
        P = chr(0xFF5C)  # 全角竖线：与真实泄漏样本码点一致
        DO = "<" + P * 2 + "DSML" + P * 2 + " "
        DC = "</" + P * 2 + "DSML" + P * 2 + " "
        leak = (
            "我来查一下您所在地。"
            + DO + "calls>"
            + DO + 'invoke name="Bash">'
            + DO + 'parameter name="command" string="true">ls -l' + DC + "parameter>"
            + DC + "invoke>"
            + DC + "calls>"
        )
        provider._client.chat.completions.create = AsyncMock(
            return_value=_make_stream(
                _make_chunk(content=leak, finish_reason="stop",
                           usage=_MockUsage(prompt_tokens=10, completion_tokens=5))
            )
        )
        msgs = [Message(role="user", content=[TextContent(text="列目录")])]
        tools = [ToolDef(name="Bash", description="d", input_schema={})]
        events = [
            e async for e in provider.stream(
                model="deepseek-chat", system="sys", messages=msgs,
                tools=tools, max_tokens=100
            )
        ]
        calls = [e for e in events if isinstance(e, ToolCall)]
        assert len(calls) == 1
        assert calls[0].name == "Bash"
        assert calls[0].input == {"command": "ls -l"}
        # 前言正常回显，裸 DSML 不得出现在任何 TextDelta
        texts = "".join(e.text for e in events if isinstance(e, TextDelta))
        assert "我来查一下您所在地。" in texts
        assert "DSML" not in texts and P not in texts
        assert any(isinstance(e, Stop) for e in events)

    @pytest.mark.asyncio
    async def test_angle_bracket_in_normal_text_not_suppressed(
        self, provider: OpenAIProvider
    ) -> None:
        """正文里正常的 `<` / HTML 标签不应误触发抑制。"""
        body = "比较 a<b 与 <code>x</code>"
        provider._client.chat.completions.create = AsyncMock(
            return_value=_make_stream(
                _make_chunk(content=body, finish_reason="stop",
                           usage=_MockUsage(prompt_tokens=10, completion_tokens=5))
            )
        )
        msgs = [Message(role="user", content=[TextContent(text="hi")])]
        events = [
            e async for e in provider.stream(
                model="gpt-4o", system="sys", messages=msgs, tools=[], max_tokens=100
            )
        ]
        texts = "".join(e.text for e in events if isinstance(e, TextDelta))
        assert texts == body
        assert not any(isinstance(e, ToolCall) for e in events)

    @pytest.mark.asyncio
    async def test_undeclared_tool_rescued_by_known_names(
        self, provider: OpenAIProvider
    ) -> None:
        """**核心回归**（2026-10 第五次复发）：本轮没下发 schema 的工具也能救回来。

        真实事故：用户说「看一下吧」→ 被判纯聊天 → 本轮 tools 里没有
        ScreenShot（延迟工具）、也没有 ToolSearch。模型仍从系统提示的
        ``available-deferred-tools`` 知道有 ScreenShot，于是直接写出 DSML。
        若 valid_names 只看本轮 tools，这个调用会被全量过滤，用户只看到裸码。

        ``known_tool_names``（库内全部工具名）就是为了把它救回来执行。
        """
        P = chr(0xFF5C)
        DO = "<" + P * 2 + "DSML" + P * 2 + " "
        DC = "</" + P * 2 + "DSML" + P * 2 + " "
        leak = (
            DO + "calls>"
            + DO + 'invoke name="ScreenShot">'
            + DC + "invoke>"
            + DC + "calls>"
        )
        provider._client.chat.completions.create = AsyncMock(
            return_value=_make_stream(
                _make_chunk(content=leak, finish_reason="stop",
                            usage=_MockUsage(prompt_tokens=10, completion_tokens=5))
            )
        )
        msgs = [Message(role="user", content=[TextContent(text="看一下吧")])]
        events = [
            e async for e in provider.stream(
                model="deepseek-chat", system="sys", messages=msgs,
                tools=[],                      # 本轮一个 schema 都没发
                max_tokens=100,
                known_tool_names={"ScreenShot", "Bash"},
            )
        ]
        calls = [e for e in events if isinstance(e, ToolCall)]
        assert [c.name for c in calls] == ["ScreenShot"], (
            "库内真实存在的工具，即使本轮没下发 schema 也必须能执行"
        )
        texts = "".join(e.text for e in events if isinstance(e, TextDelta))
        assert "DSML" not in texts, "救回来了就不该再把裸码当正文吐给用户"

    @pytest.mark.asyncio
    async def test_unknown_tool_still_filtered(self, provider: OpenAIProvider) -> None:
        """库内也不存在的工具名仍要被过滤（否则等于让模型凭空造工具）。"""
        P = chr(0xFF5C)
        DO = "<" + P * 2 + "DSML" + P * 2 + " "
        DC = "</" + P * 2 + "DSML" + P * 2 + " "
        leak = (
            DO + "calls>"
            + DO + 'invoke name="NoSuchTool">'
            + DC + "invoke>"
            + DC + "calls>"
        )
        provider._client.chat.completions.create = AsyncMock(
            return_value=_make_stream(
                _make_chunk(content=leak, finish_reason="stop",
                            usage=_MockUsage(prompt_tokens=10, completion_tokens=5))
            )
        )
        msgs = [Message(role="user", content=[TextContent(text="看一下吧")])]
        events = [
            e async for e in provider.stream(
                model="deepseek-chat", system="sys", messages=msgs,
                tools=[], max_tokens=100, known_tool_names={"Bash"},
            )
        ]
        assert not any(isinstance(e, ToolCall) for e in events)
        # 解析不出来就靠 rescue_text 把原文补回显（不丢信息契约）
        texts = "".join(e.text for e in events if isinstance(e, TextDelta))
        assert "NoSuchTool" in texts


class TestStreamTimingLog:
    """流式请求的分段计时日志（2026-10 桌面壳性能排查）。

    为什么要锁这个行为：桌面壳比终端慢，而唯一能分辨「慢在网络、慢在模型
    排队、还是慢在思考阶段」的证据就是这三段耗时。它一旦被静默删掉或改名，
    下次排查又会退回“改档位、关功能”这类靠猜的降级方案。

    @author aceFelix
    """

    @pytest.mark.asyncio
    async def test_timing_log_reports_three_segments_and_char_counts(
        self, thinking_provider: OpenAIProvider, caplog: pytest.LogCaptureFixture
    ) -> None:
        """一轮带思考的流结束后，必须恰好落一条计时日志，且三段与字数都对。"""
        msgs = [Message(role="user", content=[TextContent(text="问题")])]
        thinking_provider._client.chat.completions.create = AsyncMock(
            return_value=_make_stream(
                _make_chunk(reasoning="想一想"),
                _make_chunk(content="答案", finish_reason="stop",
                            usage=_MockUsage(prompt_tokens=10, completion_tokens=2)),
            )
        )

        with caplog.at_level(logging.INFO):
            events = [
                e async for e in thinking_provider.stream(
                    model="gpt-4o", system="sys", messages=msgs, tools=[], max_tokens=50,
                )
            ]

        assert any(isinstance(e, Stop) for e in events), "正常流应以 Stop 收尾"

        rows = [r for r in caplog.records if "LLM 计时" in r.getMessage()]
        assert len(rows) == 1, "每轮流结束应恰好落一条计时日志"

        msg = rows[0].getMessage()
        for seg in ("首包思考", "首字正文", "全程"):
            assert seg in msg, f"计时日志缺少「{seg}」这一段"
        # 字数是判断「思考到底多长」的直接依据，必须按实际内容累计
        assert "思考 3 字" in msg, f"思考字数统计不对: {msg}"
        assert "正文 2 字" in msg, f"正文字数统计不对: {msg}"

    @pytest.mark.asyncio
    async def test_timing_log_marks_absent_segment_as_negative(
        self, provider: OpenAIProvider, caplog: pytest.LogCaptureFixture
    ) -> None:
        """本轮没开思考时，思考段应记 -1.00 而不是 0.00（区分“没想”与“瞬时返回”）。"""
        msgs = [Message(role="user", content=[TextContent(text="你好")])]
        provider._client.chat.completions.create = AsyncMock(
            return_value=_make_stream(
                _make_chunk(content="你好", finish_reason="stop",
                            usage=_MockUsage(prompt_tokens=5, completion_tokens=1)),
            )
        )

        with caplog.at_level(logging.INFO):
            _ = [
                e async for e in provider.stream(
                    model="gpt-4o", system="sys", messages=msgs, tools=[], max_tokens=20,
                )
            ]

        rows = [r for r in caplog.records if "LLM 计时" in r.getMessage()]
        assert len(rows) == 1
        msg = rows[0].getMessage()
        assert "首包思考 -1.00s" in msg, f"无思考时应用 -1 标记: {msg}"
        assert "思考 0 字" in msg
