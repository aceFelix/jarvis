# 03 - LLM Provider 抽象层

LLM Provider 层把不同厂商的 API 统一成一套流式事件协议，让 QueryLoop 不关心底层差异。

> 本文档已同步 A-02 / A-04 改进（思考模式配置表 + Provider 注册表驱动），
> 并新增智谱原生 SDK（ZaiProvider）与 LLM 错误分类（E-01）章节。

## 一、架构设计

```
QueryLoop
    │ 只依赖抽象
    ▼
LLMProvider (抽象基类)
    │
    ├─ OpenAIProvider    → openai SDK      → OpenAI/DeepSeek/智谱/Moonshot/兼容服务
    ├─ AnthropicProvider → anthropic SDK   → Claude 系列
    ├─ DashScopeProvider → dashscope SDK   → Qwen 原生协议
    ├─ ZaiProvider       → zai-sdk         → GLM 系列原生协议
    └─ MockProvider      → 无后端          → 测试/离线
```

Provider SDK 的装配与 Vendor 识别由 [provider_sdk_registry.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/provider_sdk_registry.py) 的配置表统一驱动（A-04）。

## 二、核心文件

| 文件 | 职责 |
|---|---|
| [base.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/base.py) | LLMProvider 基类 + 流式事件类型 |
| [openai_provider.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/openai_provider.py) | OpenAI 兼容协议实现（含 DeepSeek/智谱等厂商参数差异化） |
| [anthropic_provider.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/anthropic_provider.py) | Anthropic 协议实现 |
| [dashscope_provider.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/dashscope_provider.py) | DashScope SDK 原生协议 |
| [zai_provider.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/zai_provider.py) | 智谱 zai-sdk 原生协议（GLM 系列） |
| [mock.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/mock.py) | Mock Provider（测试/离线） |
| [provider_sdk_registry.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/provider_sdk_registry.py) | Provider SDK 注册表（配置表驱动装配 + URL 检测 Vendor） |
| [thinking.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/thinking.py) | 思考模式参数配置表（策略化取代 if-else） |
| [errors.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/errors.py) | LLM 错误分类（鉴权/限流/模型不存在等 → 可操作提示） |
| [text_tool_calls.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/text_tool_calls.py) | 文本态工具调用兜底解析（DSML/XML 泄漏 → 真实 ToolCall） |

## 三、流式事件类型

[base.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/base.py) 定义统一事件：

```python
# 一个完整的流由这些事件组成
LLMEvent = Union[ThinkingDelta, TextDelta, ToolCall, ToolCallEnd, Stop]
```

| 事件 | 含义 | 何时产生 |
|---|---|---|
| `ThinkingDelta(text)` | 思维链增量 | reasoning_content（qwen enable_thinking / GLM thinking） |
| `TextDelta(text)` | 文本增量 | 正式回复内容 |
| `ToolCall(id, name, input)` | 工具调用 | 模型请求调用工具 |
| `ToolCallEnd(id)` | 工具调用参数流结束 | 简化版：和 ToolCall 一起到达 |
| `Stop(reason, usage)` | 响应结束 | stop/length/content_filter |

**事件顺序**：`ThinkingDelta* → TextDelta* → ToolCall* → Stop`

## 四、LLMProvider 基类

[LLMProvider](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/base.py) 核心接口：

```python
class LLMProvider(abc.ABC):
    name: str = "base"
    default_model: str = ""

    @abc.abstractmethod
    async def stream(
        self, *,
        model: str,
        system: str,
        messages: list[Message],
        tools: list[ToolDef],
        max_tokens: int = 4096,
        temperature: float | None = None,
    ) -> AsyncIterator[LLMEvent]:
        """流式调用。必须 yield LLMEvent 序列，以 Stop 结尾。
        约定:
        - 出错时 raise ProviderError，不要 yield 半截序列
        - ToolCall 的 input 一定是完整解析后的 dict
        """
        ...

    # 思考模式统一控制
    def set_thinking_enabled(self, enabled: bool) -> None: ...  # 子类 override
    def is_thinking_enabled(self) -> bool: ...
    # 模型类型动态切换（multimodal / text / unknown）
    def set_model_type(self, model_type: str) -> None: ...
    @property
    def has_vision(self) -> bool: ...   # 图片到底会不会发出去（只读窗）
    async def close(self) -> None: ...
```

**关键约定**：
- 出错 `raise ProviderError`，不 yield 半截序列
- `ToolCall.input` 是完整 dict（不发参数 delta）
- 以 `Stop` 事件结尾
- `set_model_type()` 支持运行时切换模型类型：同厂商不同模型可能是 text/multimodal，
  切模型复用同一个 provider 实例时必须同步这个值（四个 provider 都有此方法，
  2026-11-05 前 anthropic 没有，导致切完图片通路停在旧值）
- 图片是否随消息发送只能问 `model_capability.model_has_vision()`：
  **只有明确声明 multimodal 才算有视觉**，`unknown`（没人填过）按无视觉处理

## 五、Provider SDK 注册表驱动（A-04）

[provider_sdk_registry.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/provider_sdk_registry.py) 把接入协议信息收敛到一张表：

```python
@dataclass
class ProviderSDKMeta:
    provider_sdk: str        # 对应 settings.provider_sdk（openai / anthropic / dashscope_sdk / zai / mock ...）
    name: str                # 显示名称（也是 THINKING_CONFIGS 的 key）
    module_path: str         # Provider 类导入路径（延迟导入避免循环依赖）
    init_keys: tuple[str]    # 构造参数对应的 Settings 字段
    url_patterns: tuple[str] # base_url 子串 → 自动识别所属 Vendor
    thinking_key: str | None # 对应 THINKING_CONFIGS 的 key
    # 没有 model_type 字段：视觉能力由「厂商 × 具体模型」两维决定，放在厂商级
    # 只能给一个默认值，而任何默认值都会被当成事实（以前默认 multimodal
    # 就等于「拿不准算有」）。唯一裁决点在 model_capability.py。

    def create(self, **kwargs): ...  # 延迟 import + 实例化
```

**注册表条目**（新增厂商只需加一行）：

| provider_sdk | 厂商 | Provider 类 | thinking_key |
|---|---|---|---|
| `mock` | Mock | MockProvider | — |
| `anthropic` | Claude | AnthropicProvider | — |
| `openai` | OpenAI | OpenAIProvider | — |
| `dashscope` | 阿里云（兼容接口） | OpenAIProvider | dashscope |
| `deepseek` | DeepSeek | OpenAIProvider | deepseek |
| `zhipu` | 智谱（兼容接口） | OpenAIProvider | zhipu |
| `moonshot` | Moonshot | OpenAIProvider | moonshot |
| `minimax` | MiniMax | OpenAIProvider | minimax |
| `xiaomimimo` | 小米 MiMo | OpenAIProvider | xiaomimimo |
| `google` | Google AI | OpenAIProvider | — |
| `siliconflow` | 硅基流动 | OpenAIProvider | — |
| `dashscope_sdk` | 阿里云（原生 SDK） | DashScopeProvider | dashscope_sdk |
| `zai` | 智谱（原生 SDK） | ZaiProvider | zai_sdk |

**URL 自动识别**：`lookup_by_url(base_url)` 遍历 `url_patterns` 子串匹配，
替换了原先 `_derive_name()` 的 if-else 链（如 `api.deepseek.com` → deepseek、`open.bigmodel.cn` → zhipu）。

**为什么配置表驱动**：此前每加一个厂商就要改 `_build_provider` 的 if-else。
现在新增接入协议只加一行 `ProviderSDKMeta`，工厂函数零改动。

## 六、四类 Provider 实现

### 1. OpenAI Provider

[openai_provider.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/openai_provider.py) 适配 OpenAI 兼容协议：

- **适用模型**：DeepSeek / GPT-4o / 通义千问兼容模式 / 智谱兼容模式 / 各类兼容服务
- **SDK**：`openai` Python SDK（`AsyncOpenAI(timeout=180.0)`，防止后端无响应导致挂死）
- **消息格式转换**：内部 Message → OpenAI messages 格式
  - assistant 消息带 tool_calls 时显式设置 `content: null`
  - tool 消息 content 必须为字符串（不能是 list）
- **工具调用**：OpenAI function calling 格式 → ToolCall 事件
- **思考模式控制**：由 [thinking.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/thinking.py) 配置表驱动（见「八、思考模式控制」）
- **reasoning_content 处理**：检查 `is_thinking_enabled()` 后才 emit `ThinkingDelta`
- **多模态图片**：image content → OpenAI image_url 格式；无视觉能力（text / unknown）时
  换成一句「图片已省略」的文字说明（不能静默抽掉，也不能整条丢弃）
- **厂商参数差异化**：通过 `_derive_name()`（现由 `lookup_by_url()` 支持）识别厂商，
  按 `THINKING_CONFIGS` 注入对应思考参数
- **文本态工具调用兜底**：模型偶发把工具调用以 DSML/XML 文本形式吐进 `content`（无结构化
  `delta.tool_calls`）时，由 [text_tool_calls.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/text_tool_calls.py)
  过滤裸码回显并解析成真实 `ToolCall`（见下方「文本态工具调用兜底」）

**思考模式过滤**：
```python
# /think off 时，即使后端返回 reasoning_content 也不 emit ThinkingDelta
if self.is_thinking_enabled() and hasattr(delta, "reasoning_content"):
    yield ThinkingDelta(text=delta.reasoning_content)
```

**文本态工具调用兜底**（deepseek DSML 泄漏修复）：

DeepSeek 的内部工具调用序列化格式 DSML（`<｜｜DSML｜｜ invoke name="X">…`，`｜` 为全角
竖线 U+FF5C）偶发不被后端拦截转结构化，而是当正文漏进文本字段，jarvis 只认结构化
工具块，就会把裸码原样显示、工具不触发（表现为“抽风，重新说一句才好使”）。两条协议
路径都接同一套兜底（[text_tool_calls.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/text_tool_calls.py)
的 `TextualToolCallGuard`）：

- 命中标记（`<` + 两个竖线）前的正文照常 `TextDelta` 输出，标记起的后续文本转入缓存不再回显；
- 流结束时若无结构化工具调用且发生过抑制，则用 `parse_textual_tool_calls()`
  （先归一化 DSML→XML，再抽 invoke/parameter）解析成 `ToolCall`，并用已注册工具名校验；
- 正文里正常的 `<`/HTML 不会误触发（仅全角竖线组合 `<｜｜` 作为信号）；
- 竖线码点兼容三种写法：全角 U+FF5C（DeepSeek 实际输出）、U+FF5D、半角 U+007C。
- **不丢信息契约**：若发生过抑制却一个调用也没解析出来（典型如 `chat_detection` 判定纯聊天
  导致本轮 `tools=[]`、`valid_names` 为空集），`guard.rescue_text` 会把吞掉的原文补发回显，
  避免「半句话静默结束」这种比裸码更难排查的失效形态。

| 协议路径 | 接入点 | 覆盖厂商 |
|---|---|---|
| OpenAI 兼容 | `openai_provider.stream()` 的 `delta.content` | deepseek(v1) / dashscope 兼容 / moonshot / 智谱兼容 / openai / siliconflow / google 等 |
| Anthropic | `anthropic_provider.stream()` 的 `text_delta` | deepseek `/anthropic` 端点（deepseek-flash）/ minimax `/anthropic` 等 Anthropic 兼容端点 |

⚠ 补漏记录（2026-09-30 三次 + 2026-10-22 一次）：

1. **只接了 OpenAI 路径**：原先假设「Anthropic 原生 Provider 自带结构化工具块」，实机发现
   DeepSeek 的 `/anthropic` 兼容端点在「前言 + 调用」同轮时同样会把 DSML 当 `text` block
   吐出来（终端与桌面壳同时复现裸码），故补齐 Anthropic 路径。
2. **分隔符码点写错**：实现里把竖线误写成 U+FF5D，而测试样本又用同一个错误常量构造，
   导致「实现 + 测试一起绿、线上仍然漏码」。现按真实存档码点 U+FF5C 修正，并新增独立于
   错误常量的真实样本锚点测试（`TestRealLeakSample`）。
3. **兜底静默吞信息**：码点修好后桌面端变为「思考完就停止」——`_is_chat_only` 把「当前目录
   是一个什么项目」误判为纯聊天→本轮 0 工具→模型仍吐 DSML→被空 `valid_names` 全部过滤。
   已补全关键词表并加入 `rescue_text` 回退（见 [query_loop.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/query_loop.py)
   的 `_is_chat_only`，现已拆到 [tool_dispatch.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/tool_dispatch.py)）。
4. **词表补到头了**（2026-10-22）：「把 a.txt 改成 alpha2」又被误判——书面词有「修改」
   而用户说的是「改成」。只要判定靠枚举自然语言说法就会无限复发，故新增**不依赖词表的
   结构判据** `_looks_fileish()`（文件名 `名字.扩展名` / 路径形态），并补一类口语动词；
   误判方向仍取“宁多发不可漏发”。详见 fixlog「四次补漏」。

Zai / DashScope 原生 SDK 走各自的工具块协议，暂未接入，若复现按同一 guard 三行接入即可。
详见 [fixlog](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/docs/fixlogs/llm/deepseek-dsml-toolcall-leak-fix.md)。

### 2. Anthropic Provider

[anthropic_provider.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/anthropic_provider.py) 适配 Anthropic Messages API：

- **适用模型**：Claude 3.5/3.7/4 系列，以及通过 Anthropic 兼容 API 接入的第三方模型（如 DeepSeek-v4-flash）
- **SDK**：`anthropic` Python SDK
- **消息格式转换**：内部 Message → Anthropic messages 格式
- **工具调用**：Anthropic tool_use block → ToolCall 事件
- **文本态工具调用兜底**：text block 里泄漏的 DSML/XML 文本由
  [text_tool_calls.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/text_tool_calls.py)
  的 `TextualToolCallGuard` 过滤裸码回显并转真实 `ToolCall`。2026-09-30 补：DeepSeek
  `/anthropic` 兼容端点（deepseek-flash）同轮「前言 + 调用」时同样会泄漏，见上方
  「文本态工具调用兜底」
- **ThinkingContent 过滤**：Anthropic 兼容后端无法处理 ThinkingContent，发送前过滤
- **Provider 名推断**：从 base_url 动态推断 provider 名
- **多模态图片**：image content → Anthropic image block
- **思考模式默认开启**：DeepSeek-v4-flash 等通过 Anthropic 兼容 API 接入的模型，默认开启 thinking 模式
- **思考强度档位下发（2026-10-03）**：`set_thinking_effort(low/medium/high)` 按端点类型翻译——
  anthropic 原生端点映射 `thinking.budget_tokens`（low 1024 / medium 4096 / high 10000）；
  DeepSeek 兼容端点的 `budget_tokens` 被服务端忽略（官方文档），改走顶层
  `output_config.effort`（low→low / medium→high / high→max，与 DeepSeek 官方档位口径一致）；
  其余兼容端点与 `on` 档位不发强度。此前 deepseek 兼容路径档位完全不下发，
  低/中/高发出的请求相同（桌面选择器形同虚设），见下方代码示例
- **thinking_delta 事件处理**：流式响应中处理 `thinking_delta` 事件，emit `ThinkingDelta`
- **显式 disabled 状态**：关闭思考时显式注入 `thinking: {"type": "disabled"}`，而不是省略参数

**为什么过滤 ThinkingContent**：qwen3.6-flash 等模型生成的 ThinkingContent 块，DeepSeek/Anthropic 后端无法处理，会导致 API 报错。

**思考模式开关修复**（P 系列修复）：

之前关闭思考模式时只是省略 `thinking` 参数，但 DeepSeek-v4-flash 的 Anthropic 兼容 API 默认开启思考，省略参数等同于开启。修复后显式注入 `disabled` 状态：

```python
# stream() 里的思考参数注入
if self._thinking_enabled:
    if self.name == "anthropic":
        # 原生端点：档位 → budget_tokens（最小 1024），无档位回退 10000
        request_kwargs["thinking"] = {"type": "enabled", "budget_tokens": _budget}
    else:
        # 兼容端点：只发 type；budget_tokens 会被忽略
        request_kwargs["thinking"] = {"type": "enabled"}
        # deepseek 额外透传强度：顶层 output_config.effort（仅支持 effort 字段）
        if self.name == "deepseek" and self._thinking_effort:
            request_kwargs["output_config"] = {"effort": _effort}  # low/high/max
else:
    # 显式关闭：不能省略，否则 DeepSeek-v4-flash 会默认开启
    request_kwargs["thinking"] = {"type": "disabled"}

# 流式响应里处理 thinking_delta 事件
elif event.type == "content_block_delta":
    if event.delta.type == "thinking_delta":
        # 思考过程增量
        yield ThinkingDelta(text=event.delta.thinking)
    elif event.delta.type == "text_delta":
        yield TextDelta(text=event.delta.text)
```

**为什么需要显式 disabled**：不同 API 对省略 `thinking` 参数的默认行为不一致。Claude 官方 API 省略时默认关闭，但 DeepSeek-v4-flash 的 Anthropic 兼容 API 省略时默认开启。显式注入 `disabled` 消除歧义。

### 3. DashScope Provider

[dashscope_provider.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/dashscope_provider.py) 适配 DashScope SDK 原生协议：

- **适用模型**：Qwen 系列（qwen3.7-plus / qwen3.6-flash / qwen3.5-flash 等）
- **SDK**：`dashscope` Python SDK
- **双端点选择**：
  - `MultiModalConversation.call()`：多模态模型（qwen3.5-flash 等视觉模型）
  - `Generation.call()`：纯文本模型
- **增量提取**：DashScope 流式响应是增量模式（每块只含新文本），需不同提取逻辑
- **消息格式转换**：使用 `tr.content` 而非 `tr.output`，`tr.tool_use_id` 而非 `tr.id`
- **思考模式控制**：`enable_thinking=True/False` 参数（由 THINKING_CONFIGS 的 `dashscope_sdk` 配置驱动）
- **思考过滤**：检查 `thinking_on` flag 后才 emit ThinkingDelta

**为什么有双端点**：qwen3.5-flash 是多模态模型，必须用 `MultiModalConversation`（multimodal-generation 端点），用 `Generation`（text-generation 端点）会报错。

### 4. Zai Provider（智谱原生 SDK）

[zai_provider.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/zai_provider.py) 适配智谱官方 Python SDK：

- **适用模型**：GLM 系列（glm-4.7-flash / glm-4.6v-flash 等）
- **SDK**：`zai-sdk`（`ZhipuAiClient`），绕开 OpenAI 兼容层，响应更快更稳定
- **同步 SDK 异步桥接**：`asyncio.Queue + 后台线程` 把同步的 `ZhipuAiClient.chat.completions.create()` 桥接到异步生成器
- **思考模式控制**：`thinking={"type": "enabled"/"disabled"}` + `reasoning_effort`（由 THINKING_CONFIGS 的 `zai_sdk` 配置驱动）
- **工具调用**：OpenAI 风格 function calling → ToolCall 事件
- **消息格式转换**：复用 `_messages_to_openai()`，`model_type="text"` 时跳过图片
- **依赖**：未安装时抛 `ProviderError` 提示 `pip install zai-sdk`

**为什么接入原生 SDK**：GLM 系列经 OpenAI 兼容接口存在消息格式兼容问题（tool_calls 需 `content: null`、tool 消息需 string content）
和性能损耗；原生 SDK 规避这些问题，工具调用后能稳定续生成回复。

## 七、Provider SDK 选择逻辑

在 [bootstrap.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/bootstrap.py) 的 `_build_provider()` 中通过 `PROVIDER_SDK_REGISTRY` 配置表选择：

```python
def _build_provider(settings: Settings, model_type: str = "unknown"):
    from agent.llm.provider_sdk_registry import PROVIDER_SDK_REGISTRY
    sdk = settings.provider_sdk.lower()
    meta = PROVIDER_SDK_REGISTRY.get(sdk)
    if not meta:
        raise ValueError(f"未知 provider_sdk: {sdk}（可选: {', '.join(PROVIDER_SDK_REGISTRY.keys())}）")
    # 从 settings 收集 init_keys 指定的构造参数（model_type 由调用方传入）
    ...
    return meta.create(**kwargs)
```

新增接入协议 = 在 `PROVIDER_SDK_REGISTRY` 加一行 `ProviderSDKMeta`，工厂函数无需修改。
`init_keys` 必须与 Provider 构造参数名一字不差，由 `tests/llm/test_provider_registry.py`
的契约测试钉住（2026-12-08 启动崩溃事故后补）。

## 八、思考模式控制（A-02 策略化）

[thinking.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/thinking.py) 用配置表取代 if-else：

```python
@dataclass
class ThinkingConfig:
    placement: str          # "extra_body"（OpenAI 兼容）/"top_level"（SDK 直接参数）
    field: str              # 参数字段名（"thinking"/"enable_thinking"），空 = 不支持
    on_value: Any           # 开启时的值（True 或 {"type": "enabled"}）
    off_value: Any          # 关闭时的值（False 或 {"type": "disabled"}）
    reasoning_effort: str | None = None   # 额外注入的推理强度（如 "high"）
    budget_field: str | None = None       # thinking_budget 字段名
    effort_map: dict[str, str] | None = None  # 统一档位 low/medium/high → 厂商 reasoning_effort
    budget_map: dict[str, int] | None = None  # 统一档位 low/medium/high → 厂商 thinking_budget
    # has_levels 属性：effort_map 或 budget_map 任一非空 = 支持强度档位（否则仅开/关）

THINKING_CONFIGS = {
    "dashscope":    ThinkingConfig(placement="extra_body", field="enable_thinking", budget_field="thinking_budget", budget_map={"low":512,"medium":2000,"high":8000}),
    "deepseek":     ThinkingConfig(placement="extra_body", field="thinking", on_value={"type":"enabled"}, reasoning_effort="high", effort_map={"low":"low","medium":"high","high":"max"}),
    "zhipu":        ThinkingConfig(placement="extra_body", field="thinking", on_value={"type":"enabled"}, reasoning_effort="high", effort_map={"low":"low","medium":"medium","high":"high"}),
    "dashscope_sdk":ThinkingConfig(placement="top_level", field="enable_thinking", budget_field="thinking_budget", budget_map={"low":512,"medium":2000,"high":8000}),
    "zai_sdk":      ThinkingConfig(placement="top_level", field="thinking", on_value={"type":"enabled"}, reasoning_effort="high", effort_map={"low":"low","medium":"medium","high":"high"}),
    "xiaomimimo":   ThinkingConfig(placement="extra_body", field="thinking", on_value={"type":"enabled"}, off_value={"type":"disabled"}),  # 仅开/关
    "moonshot":     ThinkingConfig(placement="extra_body", field="thinking", on_value={"type":"enabled"}, effort_map={"low":"low","medium":"high","high":"max"}),  # K2.x 及更早
    "minimax":      ThinkingConfig(placement="extra_body", field="thinking", on_value={"type":"adaptive"}, off_value={"type":"disabled"}, reasoning_effort="high", effort_map={"low":"low","medium":"medium","high":"high"}),
}

# Kimi K3 / K3.1 Pro 专用（无开关字段，仅顶层 reasoning_effort）
MOONSHOT_K3_CONFIG = ThinkingConfig(
    placement="extra_body", field="",
    reasoning_effort="high", effort_map={"low":"low","medium":"high","high":"max"},
)

# 取规则：厂商 + 型号（同一厂商不同型号口径可能不同）
thinking_config_for(vendor, model) -> ThinkingConfig | None
```

> **MiniMax 注意**：OpenAI / Anthropic 两个兼容端点都只认 `adaptive` / `disabled`（不认
> `enabled`）；`M4` / `M3.1-Flash` / `M2.x` **强制思考**，传 `disabled` 会 `400`。
> 判据收敛在 `minimax_thinking_forced_on(model)`（[thinking.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/thinking.py)），
> 两个 Provider 的 `can_disable_thinking()` 共用；`/think off` 对这类型号改为下发
> `adaptive` + 最低档 `low`，不再照发 `disabled`。

> **Kimi K3 注意**：K3 / K3.1 Pro **不支持 `thinking` 参数**（官方明确不应传入），
> 始终推理且 Preserved Thinking 始终开启，只能顶层 `reasoning_effort`（low/high/max，
> 默认 max）。同一厂商不同型号口径不同，故取规则走
> `thinking_config_for(vendor, model)`：`kimi-k3*` → `MOONSHOT_K3_CONFIG`（无开关字段、
> 仅强度），更早的 K2.x 仍用表内 `moonshot`（`thinking.type` 开关）。`apply_thinking`
> 在 `field` 为空时只写强度、不写开关。历史 `reasoning_content` 对 moonshot / minimax
> 自动随 assistant 消息回传。

统一入口 `apply_thinking(request_kwargs, config, thinking_on, thinking_budget=0, effort=None)`：
- 按 `placement` 决定开关字段去向（extra_body / 顶层 kwargs）
- `thinking_on=False` 写 off_value 后短路返回（不注入强度）
- 开启时：**优先按 `effort` 档位**查 `budget_map`→`thinking_budget`、`effort_map`→`reasoning_effort`（恒写顶层）；档位缺失时回退旧 `thinking_budget` 入参与 `config.reasoning_effort` 默认（向后兼容）
- 不支持的厂商（field 为空）直接跳过

纯函数 `supported_efforts(vendor_key) -> list[str]`：不支持→`[]`；仅开关→`["off","on"]`；支持强度→`["off","low","medium","high"]`。供 `state.get` 告知桌面该模型可选哪些档。

### QueryLoop 统一开关与档位

[QueryLoop.set_thinking_enabled()](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/core/query_loop.py#L161-L170) 统一开关；
`set_thinking_effort(level)` / `is_thinking_effort()` 在此之上叠加强度档位：
- 同步到当前 provider（各 provider 的 `set_thinking_effort` 记录 `_thinking_effort`，`stream()` 调 `apply_thinking` 时传入）
- 记录到 `_thinking_effort_override`（并把 on/off 同步进 `_thinking_override`），`switch_model` / `_try_failover` 重建 provider 后一并注入，档位不丢
- `set_orchestrator(new)` 就地替换工具编排器（权限模式热切换保留会话，不重建 QueryLoop）

**过滤逻辑**：`/think off` 时，Provider 层即使后端返回 `reasoning_content` 也不 emit `ThinkingDelta`，净化输出。

## 九、LLM 错误分类（E-01）

[errors.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/errors.py) 把原始 API 异常映射为用户可操作提示：

```python
class ErrorCategory(str, Enum):
    AUTH            # 鉴权失败（API Key 无效/过期）
    RATE_LIMIT      # 限流（QPS 超限/配额用尽）
    MODEL_NOT_FOUND # 模型不存在/无权访问
    CONTEXT_TOO_LONG# 上下文超长
    NETWORK         # 网络超时/连接失败
    SERVER_ERROR    # 服务端错误（5xx）
    BAD_REQUEST     # 参数错误（4xx）
    UNKNOWN         # 未分类

def classify(exc) -> ClassifiedError:
    # 按 HTTP 状态码 + 错误消息关键词分类
    # 返回 (category, user_message)
    # user_message = 原始错误 + 通俗解释 + 操作建议
    # 原始消息经 mask_error_message() 脱敏
```

**解决痛点**：此前智谱 405 返回原始 HTML，用户看不懂。现在统一输出
「原始错误 + [分类标题] + 操作建议」（如检查 API Key / 切换到其他模型）。

**厂商侧 5xx 单独一档（2026-11-03 实机修正）**：DeepSeek 过载时返回
`503 service_unavailable_error`「Service is too busy」，旧实现把 502/503/504 塞进了
`NETWORK` 兜底，于是界面叫用户「检查网络连接 / base_url / HTTP_PROXY」——而请求明明
已经发出并拿到了对方响应。现在 `classify()` 在关键词表**之前**先按状态码判厂商过载
（`SERVER_ERROR` + 标题「厂商服务暂不可用」+ 建议 `/model` 切走或配 `vendor_fallback`）。
放前面还避开两处误伤：504 的 `Gateway Timeout` 不会被 `timeout` 分支抢成用户侧超时；
关键词表里的 `token` 也不会把带 token 字样的 5xx 误判成上下文超长。5xx 的 `category`
由这条分支与后面的通用 `SERVER_ERROR` 分支**双路保证**，差异只在文案（500/501 仍走
「服务端错误」）。

**category 必须随异常递到调用方**：`to_provider_error()` 把分类一并装进
`ProviderError.category`（四个 Provider 的抛出点统一走它），`effective_category()` 在异常
没带分类时回退到文案匹配（兼容外部裸构造）。以前只有文案往下传，`QueryLoop` 只能靠匹配
「网络错误」四个字选恢复动作——改一句提示语就会让重试静默失效、测试还全绿。复盘见
[fixlogs/llm/provider-busy-error-classification-fix.md](../fixlogs/llm/provider-busy-error-classification-fix.md)。

## 十、工具调用统一抽象

各协议的工具调用格式不同，Provider 层负责转换：

| 协议 | 工具定义格式 | 工具调用响应 |
|---|---|---|
| OpenAI | `functions` / `tools` | `delta.tool_calls` |
| Anthropic | `tools` | `content_block tool_use` |
| DashScope | `tools` | `output.tool_calls` |
| Zai | `tools` | `delta.tool_calls` |

Provider 把它们统一转成 `ToolCall(id, name, input)` 事件，QueryLoop 不需要关心差异。

### 出口兜底：消息配对校验（重要）

`_messages_to_openai()` 与 `_messages_to_anthropic()` 在转换前都会先调 `ensure_tool_pairing()`（[tool_pairing.py](../../agent/core/tool_pairing.py)），保证发出的消息满足协议配对不变量：每个 `tool_use` 后有 `tool_result`，且无孤儿结果。

**为什么放在这里**：悬空调用（如工具执行被用户中断）会让请求在受理前就被拒收，且残缺片段一旦落进历史，该会话每次请求都失败。放在转换入口可一次兜住所有发 LLM 请求的路径（主循环、压缩、标题生成、realtime 语音），并能自愈已中毒的旧会话。

同批消息的输出顺序也很关键：

- **OpenAI**：`role="tool"` 消息必须**先于**同批的 user 文本消息输出（tool 回执必须紧跟 `tool_calls`）
- **Anthropic**：`tool_result` 块排在 user 消息 content 的**前置**位置
- 空 assistant 消息（既无正文也无 tool_calls）→ 补空串/占位文本，**不跳过**（跳过会破坏 role 交替）

详见 [docs/fixlogs/agent-runtime/dangling-tool-use-fix.md](../fixlogs/agent-runtime/dangling-tool-use-fix.md)。

## 十一、多模态图片处理

| 协议 | 图片格式 |
|---|---|
| OpenAI | `{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}}` |
| Anthropic | `{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "..."}}` |
| DashScope | `{"image": "data:image/jpeg;base64,..."}` |
| Zai | OpenAI 兼容 `image_url` 格式 |

Provider 把内部 `ImageContent(data, media_type)` 转换成各自格式。
判据统一是 `model_has_vision(model_type)`：**只有 `multimodal` 会送图**，`text` 与
`unknown`（没人声明过）都换成一句「图片已省略」的文字说明——既避免纯文本端点
拿 400，也不让模型在看不见图时还能声称“我看过”。措辞共用
`model_capability.IMAGE_OMITTED_NOTE`，工具回执则统一来自 `core/images.image_receipt()`。

## 十二、自定义模型配置

用户可通过 `/models` 添加自定义模型，持久化到 `~/.jarvis/models.toml`（与 `settings.toml` 同层；旧配置里留在 `settings.toml` 的模型键仍兼容）：

```toml
[llm.custom_models."glm-4.7-flash"]
provider_sdk = "zai"               # openai/anthropic/dashscope/dashscope_sdk/zai ...
base_url = ""
api_key = "sk-xxx"
model_type = "text"              # text 纯文本 / multimodal 多模态；没写=unknown（按无视觉处理）
vendor = "zhipu"                 # 故障转移按 vendor 匹配
```

启动时加载到 `settings.custom_models`，故障转移时按 `vendor` 查找备选模型
（`_try_failover` 优先使用 `provider_sdk` 字段重建 provider，兼容旧 `provider_sdk`）。
API Key 同时存入系统 keyring（S-01），展示时经 [mask.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/utils/mask.py) 脱敏（S-03）。

### 12.1 在线模型目录（/models 自动拉取）

`agent/llm/model_catalog.py` 通过厂商 SDK 拉取账号可用的模型 id：

- `fetch_with_reason(limit, newest_first)`：`limit>0` 只返回前 N 个，`newest_first` 按厂商返回的 `created` 降序；失败返回原因而不是抛异常，空 Key 不发请求。
- `agent/model_manager.py` 的 `_vendor_catalog_options` 在表单「模型名」获得焦点时调用，最多展示 5 个；手动输入始终保留。
- 排序：DashScope 按 qwen 版本/`max>plus>flash`/别名优先，智谱按 `glm-5.4 > 5.3 > 5 > 4.7…`，并过滤 embedding/tts/asr/rerank 等非对话模型。
- Key 解析顺序：表单输入 > keyring > 厂商环境变量（`ZAI_API_KEY` / `KIMI_API_KEY` / `MIMO_API_KEY`，兼容旧变量名）。

### 12.2 内置模型清单（运行时拉取，2026-12-08 起）

`agent/llm/builtin_models.py` 是「内置模型是什么、怎么连」的唯一真源：

- `fetch_builtin_models(settings) -> {模型 id: 描述}`：向阿里云百炼
  `GET /compatible-mode/v1/models` 拉全量，按口径过滤后按 `created` 降序取**前 10**。
  过滤口径：只留 `qwen*` 自研（排除第三方托管）、排除日期快照副本
  （`-YYYY-MM-DD` / `-YYMMDD` / `-MMDD`）、排除语音/实时/全模态
  （`asr/tts/audio/voice/speech/sambert/cosyvoice/realtime/omni`）与专用模型
  （`research/intent/doc/gui/ocr/embed/rerank/translate/character`、`qwen-mt-*`）。
- `builtin_model_ids(settings)`：替代旧判定 `name in settings.models`（该字段已删除）。
- `builtin_endpoint(settings) -> (provider_sdk, base_url, api_key)`：内置模型固定走
  OpenAI 兼容 + 百炼端点；只有顶层显式配置本身就是百炼 host（用户自建网关）才沿用它的
  base_url。key 链：显式 `dashscope_api_key` > keyring > 环境变量 `DASHSCOPE_API_KEY`。
- 进程内缓存（按 key 的 sha256），**成功才缓存**，失败下次重试；没 key / 拉取失败返回
  `{}`，调用方提示去配 Key，**不读任何配置文件兜底**。
- 消费点：`/models` 与 `/model <prefix>`（`commands/handlers/model_commands.py`）、
  `model_manager._list_models` / `_build_switched_provider` / `_edit_builtin_model`、
  `ui/slash_completer.py`、桌面壳 `serve/engine/model_admin.py`、首启 `config/onboarding.py`。
- 视觉能力不再有「发货清单一律多模态」的例外：按模型 id 启发式
  （`model_capability.infer_model_type_from_id`：`vl`/`omni`/`vision` → `multimodal`）。

## 十三、Prompt 缓存统计

各 Provider 均支持读取 LLM 服务端的 Prompt Cache 命中统计，统一记录到 `Usage.cache_read_tokens`：

| Provider | 缓存字段来源 | 说明 |
|---|---|---|
| OpenAI | `usage.prompt_tokens_details.cached_tokens` | OpenAI 兼容接口标准字段 |
| Anthropic | `usage.cache_read_input_tokens` | Anthropic 原生字段 |
| DashScope | `usage.prompt_cache_hit_tokens` 或 `prompt_tokens_details.cached_tokens` | 双字段兼容 |
| Zai | `usage.prompt_tokens_details.cached_tokens` | 兼容 OpenAI 字段 |

### 协议语义差异（重要）

同一厂商可能提供多种兼容端点，`input_tokens` 语义**完全相反**：

| 协议 | input_tokens 含义 | 缓存命中字段 | 命中率分母 |
|---|---|---|---|
| OpenAI 兼容 | **含**缓存命中部分 | `prompt_cache_hit_tokens` | `input_tokens` |
| Anthropic 兼容 | **不含**缓存命中部分 | `cache_read_input_tokens` | `input_tokens + cache_read_tokens` |

典型场景：DeepSeek 同时提供 OpenAI 兼容端点（如 `deepseek-v4-pro`）和 Anthropic 兼容
端点（如 `deepseek-v4-flash`），两者 `input_tokens` 语义相反。

### parse_cache_usage 协议适配

[cache_policy.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/cache_policy.py) 的 `parse_cache_usage` 通过 `input_includes_cache` 参数区分协议：

```python
def parse_cache_usage(usage_obj, policy, input_tokens=0, *,
                      input_includes_cache: bool = True) -> tuple[int, int]:
    # 仅当 input_tokens 含缓存时做累计值合理性校验
    # Anthropic 协议下 input_tokens 不含缓存，命中数可能远大于 input_tokens（正常）
    if input_includes_cache and input_tokens and v > input_tokens * 3:
        continue  # 丢弃累计值异常
```

- `True`（默认，OpenAI/DashScope）：保留累计值校验
- `False`（Anthropic Provider 调用时传）：跳过校验

### /cost 命中率分母自动判断

[core_commands.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/commands/handlers/core_commands.py) 用数据特征判断协议，而非厂商名：

```python
if session.cache_read_tokens > session.input_tokens:
    # Anthropic 协议：input_tokens 不含缓存，分母需加上缓存命中
    denom = session.input_tokens + session.cache_read_tokens
else:
    # OpenAI/DashScope 协议：input_tokens 已含缓存
    denom = session.input_tokens
```

### Usage 数据结构

```python
@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0       # 缓存命中 token 数
    cache_creation_tokens: int = 0   # 缓存创建 token 数（Anthropic）
```

### 用途

- `--verbose` 模式下在终端显示缓存命中率
- 帮助用户评估 System Prompt 缓存效果（缓存命中越高，费用越低、延迟越小）
- 故障转移后缓存统计重置

## 十四、Mock Provider

[mock.py](file:///e:/2.MyProjects/MyAgentChat/J.A.R.V.I.S/jarvis/agent/llm/mock.py) 提供无网络依赖的测试 Provider：

- 返回固定/回显式响应
- 用于单元测试、离线开发、CI 环境
- `provider_sdk = "mock"` 时自动选择

## 十五、设计取舍

| 决策 | 选择 | 理由 |
|---|---|---|
| 抽象层 | Protocol + ABC | 统一接口，多协议共存 |
| 装配 | 注册表配置表（A-04） | 新增厂商加一行配置，不改代码 |
| 思考控制 | 配置表（A-02） | 各厂商参数差异收敛到一张表 |
| 事件模型 | Union of dataclass | 类型安全，pattern matching 友好 |
| 工具调用 | 完整 input dict | 简化处理，不发参数 delta |
| 思考过滤 | Provider 层过滤 | 统一接口，QueryLoop 不关心 |
| 错误提示 | 分类 + 脱敏（E-01） | 用户看到可操作的提示而非原始 HTML |
| 多端点 | DashScope 双端点 | 适配多模态 vs 纯文本模型 |
| 智谱接入 | 原生 SDK（zai） | 绕开兼容层，工具调用后稳定续生成 |
| 故障转移 | vendor 匹配 | 主模型失败自动切备选 |
