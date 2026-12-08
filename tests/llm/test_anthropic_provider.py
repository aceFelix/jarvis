"""AnthropicProvider 单元测试 — 消息转换与流式事件解析（mock anthropic SDK）。

覆盖内容：
- _block_to_anthropic 各内容块分支（text / tool_use / image / tool_result 含多模态）
- _messages_to_anthropic 的 system 提取与 ThinkingContent 过滤
- _derive_name 的 base_url 推断（deepseek / anthropic / anthropic_compatible）
- stream() 事件解析：TextDelta / ToolCall / ToolCallEnd / Stop、usage、JSON 容错
- 异常路径：流内异常 → ProviderError；get_final_message 失败 → 空 usage

@author aceFelix
"""

from __future__ import annotations

from typing import Any, AsyncIterator
from unittest.mock import AsyncMock, MagicMock

import anthropic
import pytest

from agent.core.message import (
    ImageContent,
    Message,
    TextContent,
    ThinkingContent,
    ToolResultContent,
    ToolUseContent,
)
from agent.llm.anthropic_provider import (
    AnthropicProvider,
    _block_to_anthropic,
    _messages_to_anthropic,
)
from agent.llm.base import ProviderError, Stop, TextDelta, ToolCall, ToolCallEnd, ToolDef, Usage


class _Ev:
    """通用假事件对象（属性动态赋值）。"""

    def __init__(self, **kw: Any) -> None:
        self.__dict__.update(kw)


class _FakeStream:
    """模拟 anthropic messages.stream 的异步上下文管理器 + 事件迭代。"""

    def __init__(self, events: list, final: Any = None) -> None:
        self._events = list(events)
        self._final = final

    async def __aenter__(self) -> "_FakeStream":
        return self

    async def __aexit__(self, *exc: Any) -> bool:
        return False

    def __aiter__(self) -> AsyncIterator:
        async def _gen():
            for e in self._events:
                yield e

        return _gen()

    async def get_final_message(self) -> Any:
        return self._final


class _RaisingStream:
    """迭代时抛出异常的假流（模拟网络中断）。"""

    async def __aenter__(self) -> "_RaisingStream":
        return self

    async def __aexit__(self, *exc: Any) -> bool:
        return False

    def __aiter__(self) -> AsyncIterator:
        async def _gen():
            raise RuntimeError("Connection refused")
            yield  # pragma: no cover

        return _gen()

    async def get_final_message(self) -> Any:
        raise AssertionError("不应到达 get_final_message")


def _final_message(usage: Any = None, stop_reason: str = "end_turn") -> Any:
    """构造 get_final_message 的返回值。"""
    return _Ev(usage=usage, stop_reason=stop_reason)


@pytest.fixture
def provider(monkeypatch) -> AnthropicProvider:
    """替换 anthropic.AsyncAnthropic 为假客户端。"""
    mock_client = MagicMock()
    mock_client.close = AsyncMock()
    monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda **kw: mock_client)
    p = AnthropicProvider(api_key="sk-test", base_url=None)
    p._client = mock_client
    return p


# ─────────────────────────────────────────────────────────────
# 内容块转换
# ─────────────────────────────────────────────────────────────


class TestBlockToAnthropic:
    """_block_to_anthropic 各分支。"""

    def test_text_content(self) -> None:
        assert _block_to_anthropic(TextContent(text="你好")) == {"type": "text", "text": "你好"}

    def test_tool_use_content(self) -> None:
        block = ToolUseContent(id="toolu_1", name="Bash", input={"cmd": "date"})
        assert _block_to_anthropic(block) == {
            "type": "tool_use",
            "id": "toolu_1",
            "name": "Bash",
            "input": {"cmd": "date"},
        }

    def test_image_content(self) -> None:
        block = ImageContent(data="AAA", media_type="image/png")
        assert _block_to_anthropic(block) == {
            "type": "image",
            "source": {"type": "base64", "media_type": "image/png", "data": "AAA"},
        }

    def test_tool_result_without_images(self) -> None:
        block = ToolResultContent(tool_use_id="toolu_1", content="结果", is_error=True)
        assert _block_to_anthropic(block) == {
            "type": "tool_result",
            "tool_use_id": "toolu_1",
            "content": "结果",
            "is_error": True,
        }

    def test_tool_result_with_images(self) -> None:
        """带图片的 tool_result 序列化为 [text, image...] 列表（多模态）。"""
        img = ImageContent(data="BBB", media_type="image/jpeg")
        block = ToolResultContent(tool_use_id="toolu_1", content="截图", images=[img])
        result = _block_to_anthropic(block)
        assert result["type"] == "tool_result"
        assert result["content"] == [
            {"type": "text", "text": "截图"},
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "BBB"}},
        ]

    def test_unknown_block_raises(self) -> None:
        """未知内容块应抛 ValueError。"""
        with pytest.raises(ValueError, match="Unknown content block"):
            _block_to_anthropic(ThinkingContent(text="思考"))


class TestMessagesToAnthropic:
    """_messages_to_anthropic 消息转换。"""

    def test_system_extracted_and_joined(self) -> None:
        msgs = [
            Message.system_text("系统一"),
            Message.system_text("系统二"),
            Message.user_text("你好"),
        ]
        system, api_msgs = _messages_to_anthropic(msgs)
        assert system == "系统一\n\n系统二"
        assert len(api_msgs) == 1
        assert api_msgs[0]["role"] == "user"

    def test_thinking_content_filtered(self) -> None:
        """assistant 消息中的 ThinkingContent 必须被过滤（兼容端点不支持）。"""
        msgs = [
            Message(role="assistant", content=[
                ThinkingContent(text="思考过程"),
                TextContent(text="正式回答"),
            ]),
        ]
        _, api_msgs = _messages_to_anthropic(msgs)
        blocks = api_msgs[0]["content"]
        assert blocks == [{"type": "text", "text": "正式回答"}]

    def test_role_mapping(self) -> None:
        msgs = [Message(role="assistant", content=[ToolUseContent(id="t", name="Bash", input={})])]
        _, api_msgs = _messages_to_anthropic(msgs)
        assert api_msgs[0]["role"] == "assistant"
        assert api_msgs[0]["content"][0]["type"] == "tool_use"


# ─────────────────────────────────────────────────────────────
# _derive_name / 思考开关 / close
# ─────────────────────────────────────────────────────────────


class TestDeriveName:
    """_derive_name 的 base_url 推断。"""

    def test_empty_url(self) -> None:
        assert AnthropicProvider._derive_name("") == "anthropic"

    def test_deepseek(self) -> None:
        assert AnthropicProvider._derive_name("https://api.deepseek.com/anthropic") == "deepseek"

    def test_anthropic_dot_com(self) -> None:
        assert AnthropicProvider._derive_name("https://api.anthropic.com") == "anthropic"

    def test_anthropic_compatible(self) -> None:
        assert AnthropicProvider._derive_name("https://proxy.example.com/v1") == "anthropic_compatible"


class TestProviderBasics:
    """provider 实例基础行为。"""

    def test_name_property(self, monkeypatch) -> None:
        """``name`` 是 Provider SDK 名，``vendor`` 才是厂商（2026-12-08 命名统一）。"""
        mock_client = MagicMock()
        monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda **kw: mock_client)
        p = AnthropicProvider(api_key="sk", base_url="https://api.deepseek.com/anthropic")
        assert p.name == "anthropic"
        assert p.vendor == "deepseek"
        p2 = AnthropicProvider(api_key="sk", base_url=None)
        assert p2.name == "anthropic"
        assert p2.vendor == "anthropic"

    def test_thinking_toggle(self, provider: AnthropicProvider) -> None:
        # 思考模式默认开启（与 OpenAI Provider 的 enable_thinking=True 保持一致）
        assert provider.is_thinking_enabled() is True
        provider.set_thinking_enabled(False)
        assert provider.is_thinking_enabled() is False
        provider.set_thinking_enabled(True)
        assert provider.is_thinking_enabled() is True

    async def test_close(self, provider: AnthropicProvider) -> None:
        await provider.close()
        provider._client.close.assert_awaited_once()

    def test_default_model(self) -> None:
        assert AnthropicProvider.default_model == "claude-3-5-sonnet-20241022"


# ─────────────────────────────────────────────────────────────
# stream() 事件解析
# ─────────────────────────────────────────────────────────────


class TestStream:
    """流式事件解析。"""

    async def test_text_deltas_and_usage(self, provider: AnthropicProvider) -> None:
        """文本增量 + usage 解析 + Stop。"""
        events = [
            _Ev(type="message_start", message=_Ev(id="m1")),
            _Ev(type="content_block_start", index=0, content_block=_Ev(type="text")),
            _Ev(type="content_block_delta", index=0, delta=_Ev(type="text_delta", text="Hello")),
            _Ev(type="content_block_delta", index=0, delta=_Ev(type="text_delta", text=" world")),
        ]
        final = _final_message(
            usage=_Ev(input_tokens=10, output_tokens=5,
                      cache_read_input_tokens=2, cache_creation_input_tokens=3),
            stop_reason="end_turn",
        )
        provider._client.messages.stream.return_value = _FakeStream(events, final)

        msgs = [Message.user_text("hi")]
        out = [e async for e in provider.stream(
            model="claude-3-5-sonnet", system="sys", messages=msgs, tools=[], max_tokens=100
        )]

        texts = [e.text for e in out if isinstance(e, TextDelta)]
        assert texts == ["Hello", " world"]
        stop = [e for e in out if isinstance(e, Stop)][0]
        assert stop.reason == "end_turn"
        assert stop.usage.input_tokens == 10
        assert stop.usage.output_tokens == 5
        assert stop.usage.cache_read_tokens == 2
        assert stop.usage.cache_creation_tokens == 3

    async def test_tool_call_events(self, provider: AnthropicProvider) -> None:
        """input_json_delta 累积 → ToolCall + ToolCallEnd。"""
        events = [
            _Ev(type="content_block_start", index=0,
                content_block=_Ev(type="tool_use", id="toolu_1", name="Bash")),
            _Ev(type="content_block_delta", index=0,
                delta=_Ev(type="input_json_delta", partial_json='{"command": "date"}')),
        ]
        provider._client.messages.stream.return_value = _FakeStream(
            events, _final_message(usage=_Ev(input_tokens=1, output_tokens=1))
        )

        msgs = [Message.user_text("查时间")]
        out = [e async for e in provider.stream(
            model="claude", system="", messages=msgs,
            tools=[ToolDef(name="Bash", description="run", input_schema={})],
        )]

        calls = [e for e in out if isinstance(e, ToolCall)]
        assert len(calls) == 1
        assert calls[0].id == "toolu_1"
        assert calls[0].name == "Bash"
        assert calls[0].input == {"command": "date"}
        ends = [e for e in out if isinstance(e, ToolCallEnd)]
        assert len(ends) == 1
        assert ends[0].id == "toolu_1"

    async def test_json_repair_and_multi_tool(self, provider: AnthropicProvider) -> None:
        """未闭合 JSON 自动补全；非法 JSON 回退 _raw。"""
        events = [
            _Ev(type="content_block_start", index=0,
                content_block=_Ev(type="tool_use", id="t1", name="Read")),
            _Ev(type="content_block_delta", index=0,
                delta=_Ev(type="input_json_delta", partial_json='{"file_path": "a.txt"')),
            _Ev(type="content_block_delta", index=0,
                delta=_Ev(type="input_json_delta", partial_json="}")),
            _Ev(type="content_block_start", index=1,
                content_block=_Ev(type="tool_use", id="t2", name="Glob")),
            _Ev(type="content_block_delta", index=1,
                delta=_Ev(type="input_json_delta", partial_json="not json at all")),
        ]
        provider._client.messages.stream.return_value = _FakeStream(
            events, _final_message(usage=_Ev(input_tokens=1, output_tokens=1))
        )

        msgs = [Message.user_text("x")]
        out = [e async for e in provider.stream(
            model="claude", system="", messages=msgs, tools=[]
        )]

        calls = [e for e in out if isinstance(e, ToolCall)]
        assert len(calls) == 2
        assert calls[0].id == "t1"
        assert calls[0].input == {"file_path": "a.txt"}
        assert calls[1].id == "t2"
        assert calls[1].input == {"_raw": "not json at all"}

    async def test_no_tool_calls_only_stop(self, provider: AnthropicProvider) -> None:
        """无工具调用时仅产出 Stop。"""
        provider._client.messages.stream.return_value = _FakeStream(
            [_Ev(type="message_start")],
            _final_message(usage=_Ev(input_tokens=3, output_tokens=3), stop_reason="stop"),
        )
        msgs = [Message.user_text("hi")]
        out = [e async for e in provider.stream(
            model="claude", system="", messages=msgs, tools=[]
        )]
        assert len(out) == 1
        assert isinstance(out[0], Stop)

    async def test_final_message_failure_falls_back(self, provider: AnthropicProvider) -> None:
        """get_final_message 失败 → 空 usage + stop 兜底。"""
        class _FailFinal(_FakeStream):
            async def get_final_message(self):
                raise RuntimeError("final message not supported")

        provider._client.messages.stream.return_value = _FailFinal(
            [_Ev(type="content_block_delta", index=0, delta=_Ev(type="text_delta", text="hi"))]
        )
        msgs = [Message.user_text("hi")]
        out = [e async for e in provider.stream(
            model="claude", system="", messages=msgs, tools=[]
        )]
        stop = [e for e in out if isinstance(e, Stop)][0]
        assert stop.reason == "stop"
        assert stop.usage.total_tokens == 0

    async def test_stream_error_raises_provider_error(self, provider: AnthropicProvider) -> None:
        """流内异常 → ProviderError（分类后的用户消息）。"""
        provider._client.messages.stream.return_value = _RaisingStream()
        msgs = [Message.user_text("hi")]
        with pytest.raises(ProviderError, match="网络错误"):
            _ = [e async for e in provider.stream(
                model="claude", system="", messages=msgs, tools=[]
            )]

    async def test_request_kwargs_construction(self, provider: AnthropicProvider) -> None:
        """请求参数：cache_control、system 合并、temperature、默认 model。

        思考模式默认开启时不传 temperature（DeepSeek 文档：思考模式不支持 temperature），
        所以这里先关闭思考模式再验证 temperature 传递。
        """
        provider.set_thinking_enabled(False)  # 关闭思考以验证 temperature 传递
        provider._client.messages.stream.return_value = _FakeStream(
            [_Ev(type="message_start")],
            _final_message(usage=_Ev(input_tokens=1, output_tokens=1)),
        )
        msgs = [Message.system_text("来自消息的 system"), Message.user_text("hi")]
        tools = [ToolDef(name="Bash", description="run", input_schema={"type": "object"})]
        _ = [e async for e in provider.stream(
            model="", system="基础 system", messages=msgs, tools=tools,
            max_tokens=50, temperature=0.3,
        )]

        kwargs = provider._client.messages.stream.call_args.kwargs
        assert kwargs["model"] == AnthropicProvider.default_model
        # system 消息合并：基础 system + 消息里的 system
        assert "来自消息的 system" in kwargs["system"][0]["text"]
        assert kwargs["system"][0]["cache_control"] == {"type": "ephemeral"}
        # 最后一个 tool 上标记 cache_control
        assert kwargs["tools"][-1]["cache_control"] == {"type": "ephemeral"}
        assert kwargs["temperature"] == 0.3
        assert kwargs["max_tokens"] == 50
        assert kwargs["messages"][0]["role"] == "user"
        # 关闭思考模式时必须显式传 {"type": "disabled"}——
        # DeepSeek Anthropic 兼容端点思考模式默认开，不传会走默认值（开），
        # 导致 /think off 后仍输出思考过程
        assert kwargs["thinking"] == {"type": "disabled"}

    async def test_no_tools_no_tools_key(self, provider: AnthropicProvider) -> None:
        """无工具时请求里不应有 tools 键。"""
        provider._client.messages.stream.return_value = _FakeStream(
            [_Ev(type="message_start")],
            _final_message(usage=_Ev(input_tokens=1, output_tokens=1)),
        )
        _ = [e async for e in provider.stream(
            model="claude", system="", messages=[Message.user_text("hi")], tools=[]
        )]
        kwargs = provider._client.messages.stream.call_args.kwargs
        assert "tools" not in kwargs


# ─────────────────────────────────────────────────────────────
# 思考强度档位下发（anthropic 协议路径）
# ─────────────────────────────────────────────────────────────


class TestThinkingEffortInjection:
    """各端点思考强度参数注入：deepseek 兼容端点走 output_config.effort，
    anthropic 原生走 thinking.budget_tokens，关闭态两者都不发档位。

    背景：此前 deepseek 走 anthropic 协议时档位不下发，低/中/高请求完全
    相同（2026-10-03 修复，见 docs/fixlogs 与 anthropic_provider.stream）。
    @author aceFelix
    """

    @staticmethod
    def _make(monkeypatch, base_url: str | None) -> AnthropicProvider:
        """按 base_url 构造挂假客户端的 provider（name 由 URL 推导）。"""
        mock_client = MagicMock()
        mock_client.messages.stream.return_value = _FakeStream(
            [_Ev(type="message_start")],
            _final_message(usage=_Ev(input_tokens=1, output_tokens=1)),
        )
        monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda **kw: mock_client)
        p = AnthropicProvider(api_key="sk-test", base_url=base_url)
        p._client = mock_client
        return p

    @staticmethod
    async def _run(p: AnthropicProvider) -> dict:
        """跑一次最小流式请求，返回落到 SDK 的 kwargs。"""
        _ = [e async for e in p.stream(
            model="m", system="", messages=[Message.user_text("hi")], tools=[]
        )]
        return p._client.messages.stream.call_args.kwargs

    async def test_deepseek_effort_maps_to_output_config(self, monkeypatch) -> None:
        """deepseek 兼容端点：low/medium/high → output_config.effort low/high/max。"""
        p = self._make(monkeypatch, "https://api.deepseek.com/anthropic")
        assert p.name == "anthropic"
        assert p.vendor == "deepseek"
        for effort, expect in (("low", "low"), ("medium", "high"), ("high", "max")):
            p.set_thinking_effort(effort)
            kwargs = await self._run(p)
            assert kwargs["thinking"] == {"type": "enabled"}
            assert kwargs["output_config"] == {"effort": expect}

    async def test_deepseek_on_level_no_effort_param(self, monkeypatch) -> None:
        """仅开启（on，无强度档位）时不发 output_config，用端点默认力度。"""
        p = self._make(monkeypatch, "https://api.deepseek.com/anthropic")
        p.set_thinking_effort("on")
        kwargs = await self._run(p)
        assert kwargs["thinking"] == {"type": "enabled"}
        assert "output_config" not in kwargs

    async def test_deepseek_off_disables_without_effort(self, monkeypatch) -> None:
        """off 档位：显式禁用思考且不带 output_config。"""
        p = self._make(monkeypatch, "https://api.deepseek.com/anthropic")
        p.set_thinking_effort("low")  # 先设档位再关，验证残留档位不泄漏
        p.set_thinking_effort("off")
        kwargs = await self._run(p)
        assert kwargs["thinking"] == {"type": "disabled"}
        assert "output_config" not in kwargs

    async def test_native_anthropic_uses_budget_tokens(self, monkeypatch) -> None:
        """anthropic 原生端点：档位映射 thinking.budget_tokens，不走 output_config。"""
        p = self._make(monkeypatch, "https://api.anthropic.com")
        assert p.name == "anthropic"
        p.set_thinking_effort("medium")
        kwargs = await self._run(p)
        assert kwargs["thinking"] == {"type": "enabled", "budget_tokens": 4096}
        assert "output_config" not in kwargs


class TestVendorAwareName:
    """provider.name 必须反映**厂商**，不能退化成协议名。

    回归（真机 2026-12-08）：MiniMax 走 Anthropic 兼容端点时 banner 显示
    ``provider anthropic_compatible``——`_derive_name` 只认 deepseek / anthropic.com，
    其余一律兜底成协议名，用户以为 jarvis 分不清「提供商」和「API 协议」。
    """

    @staticmethod
    def _make(monkeypatch, base_url: str | None, vendor: str = "") -> AnthropicProvider:
        mock_client = MagicMock()
        monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda **kw: mock_client)
        return AnthropicProvider(api_key="sk", base_url=base_url, vendor=vendor)

    def test_vendor_wins_over_url(self, monkeypatch) -> None:
        p = self._make(monkeypatch, "https://api.minimax.cn/anthropic", vendor="minimax")
        assert p.vendor == "minimax"
        assert p.name == "anthropic"  # name 恒为 Provider SDK 名

    def test_unknown_vendor_falls_back_to_url(self, monkeypatch) -> None:
        """自建服务（other/custom）没有厂商事实可依，仍按 URL 推断。"""
        p = self._make(monkeypatch, "https://proxy.example.com/v1", vendor="other")
        assert p.vendor == "anthropic_compatible"

    def test_no_vendor_keeps_url_heuristic(self, monkeypatch) -> None:
        p = self._make(monkeypatch, "https://api.deepseek.com/anthropic")
        assert p.vendor == "deepseek"


class TestMiniMaxThinking:
    """MiniMax（Anthropic 兼容端点）的思考参数。

    官方口径（2026-12-08 查证）：`thinking` 只认 ``adaptive`` / ``disabled``，
    不认 ``enabled``；M4 / M3.1 / M2.x **思考无法关闭**，传 ``disabled`` 会 400，
    只能靠 ``output_config.effort``（low/medium/high/xhigh/max）调深度。
    """

    @staticmethod
    def _make(monkeypatch, vendor: str = "minimax") -> AnthropicProvider:
        mock_client = MagicMock()
        mock_client.messages.stream.return_value = _FakeStream(
            [_Ev(type="message_start")],
            _final_message(usage=_Ev(input_tokens=1, output_tokens=1)),
        )
        monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda **kw: mock_client)
        p = AnthropicProvider(
            api_key="sk", base_url="https://api.minimax.cn/anthropic", vendor=vendor
        )
        p._client = mock_client
        return p

    @staticmethod
    async def _run(p: AnthropicProvider, model: str) -> dict:
        _ = [e async for e in p.stream(
            model=model, system="", messages=[Message.user_text("hi")], tools=[]
        )]
        return p._client.messages.stream.call_args.kwargs

    async def test_on_uses_adaptive_and_effort(self, monkeypatch) -> None:
        p = self._make(monkeypatch)
        p.set_thinking_effort("low")
        kwargs = await self._run(p, "MiniMax-M4")
        assert kwargs["thinking"] == {"type": "adaptive"}
        assert kwargs["output_config"] == {"effort": "low"}

    async def test_off_downgrades_for_model_that_cannot_disable(self, monkeypatch) -> None:
        """M4 思考不能关：off 时不发 disabled（会 400），降到最低档 low。"""
        p = self._make(monkeypatch)
        p.set_thinking_effort("off")
        kwargs = await self._run(p, "MiniMax-M4")
        assert "thinking" not in kwargs
        assert kwargs["output_config"] == {"effort": "low"}

    async def test_off_disables_for_m3(self, monkeypatch) -> None:
        """M3 可以关：off 时正常发 disabled。"""
        p = self._make(monkeypatch)
        p.set_thinking_effort("off")
        kwargs = await self._run(p, "MiniMax-M3")
        assert kwargs["thinking"] == {"type": "disabled"}
        assert "output_config" not in kwargs

    def test_can_disable_thinking_reports_capability(self, monkeypatch) -> None:
        p = self._make(monkeypatch)
        assert p.can_disable_thinking("MiniMax-M4") is False
        assert p.can_disable_thinking("MiniMax-M3.1-Flash") is False
        assert p.can_disable_thinking("MiniMax-M3") is True


# ─────────────────────────────────────────────────────────────
# 文本态工具调用兜底（DSML 泄漏进 text block）
# ─────────────────────────────────────────────────────────────


class TestTextualToolCallFallback:
    """DSML 泄漏进 Anthropic text block 时的端到端兜底（stream() 层）。

    复现 deepseek-flash（provider_sdk="anthropic"，端点 api.deepseek.com/anthropic）
    偶发把工具调用以 DSML 文本吐进 text block、没有结构化 tool_use 的场景：
    provider 应过滤掉裸码回显，并把泄漏文本解析成真实 ToolCall 让工具照常执行。

    @author aceFelix
    """

    async def test_dsml_leak_becomes_real_toolcall(self, provider: AnthropicProvider) -> None:
        P = chr(0xFF5C)  # 全角竖线：与真实泄漏样本码点一致
        DO = "<" + P * 2 + "DSML" + P * 2 + " "
        DC = "</" + P * 2 + "DSML" + P * 2 + " "
        # 真实泄漏样本（取自 ~/.jarvis/sessions）：前言 + calls/invoke/parameter 三层
        chunks = [
            "我看看这个项目的结构。\n\n",
            DO + "calls>",
            DO + 'invoke name="Bash">',
            DO + 'parameter name="command" string="true">ls -la' + DC + "parameter>",
            DC + "invoke>",
            DC + "calls>",
        ]
        events = [_Ev(type="content_block_start", index=0, content_block=_Ev(type="text"))]
        events += [
            _Ev(type="content_block_delta", index=0, delta=_Ev(type="text_delta", text=c))
            for c in chunks
        ]
        provider._client.messages.stream.return_value = _FakeStream(events, _final_message())
        tools = [ToolDef(name="Bash", description="run", input_schema={"type": "object"})]

        out = [e async for e in provider.stream(
            model="deepseek-flash", system="sys",
            messages=[Message.user_text("这是一个什么项目jarvis")],
            tools=tools, max_tokens=100,
        )]

        calls = [e for e in out if isinstance(e, ToolCall)]
        assert len(calls) == 1
        assert calls[0].name == "Bash"
        assert calls[0].input == {"command": "ls -la"}
        # 前言正常回显，裸 DSML 不得出现在任何 TextDelta
        texts = "".join(e.text for e in out if isinstance(e, TextDelta))
        assert "我看看这个项目的结构。" in texts
        assert "DSML" not in texts and P not in texts
        assert isinstance(out[-1], Stop)

    async def test_leak_without_tool_schema_is_not_swallowed(
        self, provider: AnthropicProvider
    ) -> None:
        """本轮没发工具 schema（如 chat_detection 判为纯聊天）时，兜底解析不出调用，
        也必须把吞掉的泄漏原文补回显——不能既不执行也不显示地静默结束。

        @author aceFelix
        """
        P = chr(0xFF5C)
        DO = "<" + P * 2 + "DSML" + P * 2 + " "
        DC = "</" + P * 2 + "DSML" + P * 2 + " "
        chunks = [
            "我来看看当前目录的情况。\n\n",
            DO + 'invoke name="Bash">',
            DO + 'parameter name="command" string="true">ls' + DC + "parameter>",
            DC + "invoke>",
        ]
        events = [_Ev(type="content_block_start", index=0, content_block=_Ev(type="text"))]
        events += [
            _Ev(type="content_block_delta", index=0, delta=_Ev(type="text_delta", text=c))
            for c in chunks
        ]
        provider._client.messages.stream.return_value = _FakeStream(events, _final_message())

        out = [e async for e in provider.stream(
            model="deepseek-flash", system="sys",
            messages=[Message.user_text("当前目录是一个什么项目")],
            tools=[], max_tokens=100,
        )]

        assert [e for e in out if isinstance(e, ToolCall)] == []
        texts = "".join(e.text for e in out if isinstance(e, TextDelta))
        assert "我来看看当前目录的情况。" in texts
        # 兜底失败时原文必须可见（信息不丢），而不是半句话就停
        assert "DSML" in texts

    async def test_structured_tool_use_not_duplicated(self, provider: AnthropicProvider) -> None:
        """结构化 tool_use 在场时不再走文本兜底（避免重复调用）。"""
        events = [
            _Ev(type="content_block_delta", index=0,
                delta=_Ev(type="text_delta", text="好的，执行。")),
            _Ev(type="content_block_start", index=0,
                content_block=_Ev(type="tool_use", id="toolu_9", name="Bash")),
            _Ev(type="content_block_delta", index=0,
                delta=_Ev(type="input_json_delta", partial_json='{"command": "ls"}')),
        ]
        provider._client.messages.stream.return_value = _FakeStream(events, _final_message())
        tools = [ToolDef(name="Bash", description="run", input_schema={"type": "object"})]

        out = [e async for e in provider.stream(
            model="deepseek-flash", system="sys",
            messages=[Message.user_text("列目录")], tools=tools, max_tokens=100,
        )]

        calls = [e for e in out if isinstance(e, ToolCall)]
        assert len(calls) == 1
        assert calls[0].id == "toolu_9"
        assert calls[0].input == {"command": "ls"}
        texts = "".join(e.text for e in out if isinstance(e, TextDelta))
        assert texts == "好的，执行。"

    async def test_normal_text_not_suppressed(self, provider: AnthropicProvider) -> None:
        """正文里正常的 `<` / HTML 不误触发抑制，也不产出多余调用。"""
        body = "比较 a<b 与 <code>x</code>"
        events = [_Ev(type="content_block_delta", index=0, delta=_Ev(type="text_delta", text=body))]
        provider._client.messages.stream.return_value = _FakeStream(events, _final_message())

        out = [e async for e in provider.stream(
            model="deepseek-flash", system="sys",
            messages=[Message.user_text("hi")], tools=[], max_tokens=10,
        )]

        assert [e for e in out if isinstance(e, ToolCall)] == []
        texts = "".join(e.text for e in out if isinstance(e, TextDelta))
        assert texts == body
