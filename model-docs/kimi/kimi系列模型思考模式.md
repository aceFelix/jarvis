> ## Documentation Index
> Fetch the complete documentation index at: https://platform.kimi.com/docs/llms.txt
> Use this file to discover all available pages before exploring further.

# 思考模型

> 了解 Kimi 思考模式的模型选择、`reasoning_content`、多轮保留策略、工具调用和 token 计费。

思考模型在给出最终回答前，会先用推理 token 进行“思考”——分解问题、规划步骤、评估多种方案，推理过程通过响应中的 `reasoning_content` 字段返回。先思考再回答，让模型在复杂推理、代码生成、多步工具调用等任务上表现更好，代价是更高的延迟和更多的 token 消耗。

## 按场景选择思考模型

本页使用以下思考模型：

* **`kimi-k3.1-pro`**：旗舰思考模型，始终进行推理且保留式思考（Preserved Thinking）始终开启，并可能返回 `reasoning_content`；请求通过顶层 `reasoning_effort` 配置推理强度，支持 `"low"` / `"high"` / `"max"`（默认 `"max"`）。
* **`kimi-k3`**：支持 1M token 上下文，思考行为与 K3.1 Pro 一致。

| 请求字段 | `kimi-k3.1-pro` | `kimi-k3` |
| - | - | - |
| `reasoning_effort` | `"low"` / `"high"` / `"max"`（默认 `"max"`） | `"low"` / `"high"` / `"max"`（默认 `"max"`） |
| `thinking` | 不支持 | 不支持 |

如果您使用 kimi api 进行基准测试，请参考这篇 [基准测试最佳实践](https://platform.kimi.com/docs/guide/benchmark-best-practice.md)

## 基本调用

### 调用 kimi-k3.1-pro

`kimi-k3.1-pro` 始终进行推理且保留式思考始终开启，无需（也不应）传入 `thinking` 参数；只需指定 `model`，并按需通过顶层 `reasoning_effort` 调节[推理强度](https://platform.kimi.com/docs/guide/use-reasoning-effort.md)：

> [tab] curl
>
> ```bash theme={null}
> $ curl https://api.moonshot.cn/v1/chat/completions \
>     -H "Content-Type: application/json" \
>     -H "Authorization: Bearer $MOONSHOT_API_KEY" \
>     -d '{
>         "model": "kimi-k3.1-pro",
>         "messages": [
>             {
>                 "role": "user",
>                 "content": "证明根号 2 是无理数。"
>             }
>         ]
>     }'
> ```

> [tab] python
>
> ```python theme={null}
> import os
> from openai import OpenAI
>
> client = OpenAI(
>     api_key=os.environ["MOONSHOT_API_KEY"],
>     base_url="https://api.moonshot.cn/v1",
> )
>
> completion = client.chat.completions.create(
>     model="kimi-k3.1-pro",
>     messages=[{"role": "user", "content": "证明根号 2 是无理数。"}],
> )
>
> message = completion.choices[0].message
> if hasattr(message, "reasoning_content"):
>     print(getattr(message, "reasoning_content"))
> print(message.content)
> ```

多轮对话和工具调用必须把 API 返回的完整 assistant message 原样回传到 `messages`（包括 `reasoning_content`），详见[保留式思考](#preserved-thinking)。更多 K3.1 Pro 用法见 [Kimi K3.1 Pro 快速开始](https://platform.kimi.com/docs/guide/kimi-k3-1-pro-quickstart.md)。

## 控制思考行为

### K3.1 Pro：用 `reasoning_effort` 调节推理强度

`kimi-k3.1-pro` 始终进行推理，不支持 `thinking` 参数。通过请求顶层 `reasoning_effort` 调节推理强度，支持 `"low"` / `"high"` / `"max"` 三档（默认 `"max"`），用法与示例见[推理强度](https://platform.kimi.com/docs/guide/use-reasoning-effort.md)。

## 从响应中读取 reasoning\_content

使用思考模型并启用思考能力时，API 响应通过 `reasoning_content` 字段承载模型的思考内容。读取该字段时注意：

* openai SDK 中的 `ChoiceDelta` 和 `ChatCompletionMessage` 类型并不提供 `reasoning_content` 字段，因此无法直接通过 `.reasoning_content` 的方式访问该字段，仅支持通过 `hasattr(obj, "reasoning_content")` 来判断是否存在字段，如果存在，则使用 `getattr(obj, "reasoning_content")` 获取字段值
* 如果你使用其他框架或自行通过 HTTP 接口对接，可以直接获取与 `content` 字段同级的 `reasoning_content` 字段
* 在流式输出（`stream=True`）的场合，`reasoning_content` 字段一定会先于 `content` 字段出现，你可以在业务代码中通过判断是否出现 `content` 字段来识别思考内容（或称推理过程）是否结束
* `reasoning_content` 中包含的 Tokens 也受 `max_tokens` 参数控制，`reasoning_content` 的 Tokens 数加上 `content` 的 Tokens 数应小于等于 `max_tokens`

## 配置多步工具调用

思考模型支持通过深度推理进行多步工具调用，进而完成复杂任务。为确保最佳效果，**使用思考模型时请务必按以下方式配置调用：**

* 单轮任务和多轮对话中，均应原样回传完整 assistant message，包括 `reasoning_content`。`kimi-k3.1-pro` 和 `kimi-k3` 始终启用 Preserved Thinking。
* 设置 `max_tokens>=16000` 以避免无法输出完整的 `reasoning_content` 和 `content`。
* **无需设置 `temperature`。** `kimi-k3.1-pro` 和 `kimi-k3` 的 `temperature` 固定为 `1.0`，请勿显式传入（详见[模型参数参考](https://platform.kimi.com/docs/api/models-overview.md)）。
* 使用流式输出（`stream=True`）：思考模型的输出内容包含了 `reasoning_content`，相比普通模型其输出内容更多，启用流式输出能获得更好的用户体验，同时一定程度避免网络超时问题。

### 完整示例：生成今日新闻报告

下面的示例展示了一个"今日新闻报告生成"的场景，模型会依次调用 `date`（获取日期）和 `web_search`（搜索今日新闻）等官方工具，并在这个过程中展现深度思考过程：

```python expandable theme={null}
import os
import json
import httpx
import openai


class FormulaChatClient:
    def __init__(self, base_url: str, api_key: str):
        """初始化 Formula 客户端"""
        self.base_url = base_url
        self.api_key = api_key
        self.openai = openai.Client(
            base_url=base_url,
            api_key=api_key,
        )
        self.httpx = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=30.0,
        )
        # 使用 kimi-k3.1-pro，始终进行推理并启用 Preserved Thinking
        self.model = "kimi-k3.1-pro"

    def get_tools(self, formula_uri: str):
        """从 Formula API 获取工具定义"""
        response = self.httpx.get(f"/formulas/{formula_uri}/tools")
        response.raise_for_status()  # 检查 HTTP 状态码

        try:
            return response.json().get("tools", [])
        except json.JSONDecodeError as e:
            print(f"错误: 无法解析响应为 JSON (状态码: {response.status_code})")
            print(f"响应内容: {response.text[:500]}")
            raise

    def call_tool(self, formula_uri: str, function: str, args: dict):
        """调用官方工具"""
        response = self.httpx.post(
            f"/formulas/{formula_uri}/fibers",
            json={"name": function, "arguments": json.dumps(args)},
        )
        response.raise_for_status()  # 检查 HTTP 状态码
        fiber = response.json()

        if fiber.get("status", "") == "succeeded":
            return fiber["context"].get("output") or fiber["context"].get("encrypted_output")

        if "error" in fiber:
            return f"Error: {fiber['error']}"
        if "error" in fiber.get("context", {}):
            return f"Error: {fiber['context']['error']}"
        return "Error: Unknown error"

    def close(self):
        """关闭客户端连接"""
        self.httpx.close()


# 初始化客户端
base_url = os.getenv("MOONSHOT_BASE_URL", "https://api.moonshot.cn/v1")
api_key = os.getenv("MOONSHOT_API_KEY")

if not api_key:
    raise ValueError("MOONSHOT_API_KEY 环境变量未设置，请先设置 API 密钥")

print(f"Base URL: {base_url}")
print(f"API Key: {api_key[:10]}...{api_key[-10:] if len(api_key) > 20 else api_key}\n")

client = FormulaChatClient(base_url, api_key)

# 定义要使用的官方工具 Formula URI
formula_uris = [
    "moonshot/date:latest",
    "moonshot/web-search:latest"
]

# 加载所有工具定义并建立映射
print("正在加载官方工具...")
all_tools = []
tool_to_uri = {}  # function.name -> formula_uri 的映射

for uri in formula_uris:
    try:
        tools = client.get_tools(uri)
        for tool in tools:
            func = tool.get("function")
            if func:
                func_name = func.get("name")
                if func_name:
                    tool_to_uri[func_name] = uri
                    all_tools.append(tool)
                    print(f"  已加载工具: {func_name} from {uri}")
    except Exception as e:
        print(f"  警告: 加载工具 {uri} 失败: {e}")
        continue

print(f"总共加载 {len(all_tools)} 个工具\n")

if not all_tools:
    raise ValueError("未能加载任何工具，请检查 API 密钥和网络连接")

# 初始化消息列表
messages = [
    {
        "role": "system",
        "content": "你是 Kimi，一个专业的新闻分析师。你擅长收集、分析和整理信息，生成高质量的新闻报告。",
    },
]

# 用户请求生成今日新闻报告
user_request = "请帮我生成一份今日新闻报告，包含重要的科技、经济和社会新闻。"
messages.append({
    "role": "user",
    "content": user_request
})

print(f"用户请求: {user_request}\n")

# 开始多步对话循环
max_iterations = 10  # 防止无限循环
for iteration in range(max_iterations):
    # 调用模型
    try:
        completion = client.openai.chat.completions.create(
            model=client.model,
            messages=messages,
            max_tokens=1024 * 32,
            tools=all_tools,
        )
    except openai.AuthenticationError as e:
        print(f"认证错误: {e}")
        print("请检查 API key 是否正确，以及 API key 是否有权限访问该端点")
        raise
    except Exception as e:
        print(f"调用模型时发生错误: {e}")
        raise

    # 获取响应
    message = completion.choices[0].message

    # 打印思考过程
    if hasattr(message, "reasoning_content"):
        print(f"=============第 {iteration + 1} 轮思考开始=============")
        reasoning = getattr(message, "reasoning_content")
        if reasoning:
            print(reasoning[:500] + "..." if len(reasoning) > 500 else reasoning)
        print(f"=============第 {iteration + 1} 轮思考结束=============\n")

    # 添加 assistant 消息到上下文（保留 reasoning_content）
    messages.append(message)

    # 如果模型没有调用工具，说明对话结束
    if not message.tool_calls:
        print("=============最终回答=============")
        print(message.content)
        break

    # 处理工具调用
    print(f"模型决定调用 {len(message.tool_calls)} 个工具:\n")

    for tool_call in message.tool_calls:
        func_name = tool_call.function.name
        args = json.loads(tool_call.function.arguments)

        print(f"调用工具: {func_name}")
        print(f"参数: {json.dumps(args, ensure_ascii=False, indent=2)}")

        # 获取对应的 formula_uri
        formula_uri = tool_to_uri.get(func_name)
        if not formula_uri:
            print(f"错误: 找不到工具 {func_name} 对应的 Formula URI")
            continue

        # 调用工具
        result = client.call_tool(formula_uri, func_name, args)

        # 打印结果（截断过长内容）
        if len(str(result)) > 200:
            print(f"工具结果: {str(result)[:200]}...\n")
        else:
            print(f"工具结果: {result}\n")

        # 添加工具结果到消息列表
        tool_message = {
            "role": "tool",
            "tool_call_id": tool_call.id,
            "name": func_name,
            "content": result
        }
        messages.append(tool_message)

print("\n对话完成！")

# 清理资源
client.close()
```

整个过程展现了思考模型在启用思考能力时，如何通过深度思考规划和执行复杂的多步骤任务。每个步骤都有完整的推理过程（`reasoning_content`），并且思考内容会保留在上下文中，以确保工具调用的准确性。

## 在多轮对话中保留思考（Preserved Thinking）

保留式思考指在多轮对话中，把历史轮次的 `reasoning_content` 一并透传给模型，让模型在本轮推理时能延续之前的思考脉络。

`kimi-k3.1-pro` 和 `kimi-k3` 始终启用 Preserved Thinking。多轮对话和工具调用中，请把 API 返回的完整 assistant message 原样追加到 `messages`，包括 `reasoning_content`，不要只保留最终回答文本。

> [!WARNING]
>
> `reasoning_content` 会计入 token 消耗。历史思考内容会持续占用上下文长度并计费，请合理控制上下文。

## 常见问题

### Q1: 为什么需要保留 `reasoning_content`？

A: 保留 `reasoning_content` 可以确保多步推理的连贯性，特别是在工具调用过程中。对 K3.1 Pro 和 K3，多轮对话和工具调用都必须把 API 返回的完整 assistant message 原样回传到 `messages`。

### Q2: `reasoning_content` 会消耗额外的 token 吗？

A: 是的，`reasoning_content` 会计入输入/输出 token 消耗。具体计费方式请参考[产品定价](https://platform.kimi.com/docs/pricing/chat.md)。
