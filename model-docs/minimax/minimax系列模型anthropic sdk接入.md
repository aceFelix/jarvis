> ## Documentation Index
> Fetch the complete documentation index at: https://platform.minimaxi.com/docs/llms.txt
> Use this file to discover all available pages before exploring further.

# Anthropic SDK

> 通过 Anthropic SDK 调用 MiniMax 模型

为了满足开发者对 Anthropic API 生态的使用需求，我们的 API 新增了对 Anthropic API 格式的支持。通过简单的配置，即可将 MiniMax 的能力接入到 Anthropic API 生态中。

## 快速开始

### 1. 安装 Anthropic SDK

```bash Python theme={null}
pip install anthropic
```

```bash Node.js theme={null}
npm install @anthropic-ai/sdk
```

### 2. 配置环境变量

```bash theme={null}
export ANTHROPIC_BASE_URL=https://api.minimax.cn/anthropic
export ANTHROPIC_API_KEY=${YOUR_API_KEY}
```

配置方法见[配置环境变量](https://platform.minimaxi.com/docs/guides/quickstart-preparation.md#env-vars)。

### 3. 调用 API

```python Python theme={null}
import anthropic

client = anthropic.Anthropic()

message = client.messages.create(
    model="MiniMax-M4",
    output_config={"effort": "max"},
    max_tokens=4096,
    system="You are a helpful assistant.",
    messages=[
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": "Hi, how are you?"
                }
            ]
        }
    ]
)

for block in message.content:
    if block.type == "thinking":
        print(f"Thinking:\n{block.thinking}\n")
    elif block.type == "text":
        print(f"Text:\n{block.text}\n")
```

### 4. 特别注意

在多轮 Function Call 对话中，必须将完整的模型返回（即 assistant 消息）添加到对话历史，以保持思维链的连续性：

* 将完整的 `response.content`（包含 thinking/text/tool\_use 等所有块）添加到消息历史
* `response.content` 是一个列表，包含多种类型的内容块，必须完整回传

## 支持的模型

使用 Anthropic SDK 时，支持以下模型。

| 模型名称 | 上下文窗口 | 模型介绍 |
| :- | :-: | :- |
| MiniMax-M4 | 1,000,000 | **2.74T 总参数原生多模态开源旗舰模型，支持 1M 上下文，长程编码能力全面进阶** |
| MiniMax-M3.1-Flash | 1,000,000 | **原生多模态、1M 上下文的 Frontier Coding 模型，思考深度可调** |
| MiniMax-M3 | 1,000,000 | **原生多模态、1M 上下文的 Frontier Coding 模型** |

## 兼容性说明

### 支持的参数

在使用 Anthropic SDK 接入时，我们支持以下输入参数：

| 参数 | 支持状态 | 说明 |
| :- | :- | :- |
| `model` | 支持 | 模型 ID |
| `messages` | 支持 | 支持文本、图片、视频、工具调用、工具结果和 thinking 内容块 |
| `max_tokens` | 支持 | 最大生成 token 数。思考 token 也计入此上限，设置过小会导致 `stop_reason` 为 `max_tokens` 且无文本输出 |
| `stream` | 支持 | 流式响应 |
| `system` | 支持 | 系统提示词 |
| `tool_choice` | 部分支持 | 工具选择策略，仅支持 `auto` |
| `tools` | 支持 | 工具定义 |
| `thinking` | 支持 | • `MiniMax-M4`、`MiniMax-M3.1-Flash`：强制开启 thinking，传入 `disabled` 会返回 `400` • `MiniMax-M3`：默认关闭 thinking，可通过 `adaptive` 开启 |
| `output_config.effort` | 部分支持 | 调节思考深度，可取 `low`、`medium`、`high`、`xhigh`、`max` • `MiniMax-M4`、`MiniMax-M3.1-Flash`：省略时均默认为 `max` • `MiniMax-M3`：不支持调节思考深度，该字段会被忽略 |
| `metadata` | 支持 | 元信息 |
| `temperature` | 忽略 | 固定为 1，传入的值不会生效 |
| `top_p` | 忽略 | 固定为 0.95，传入的值不会生效。若传入，取值需在 (0, 1] 范围内 |
| `top_k` | 忽略 | 该参数会被忽略 |
| `stop_sequences` | 忽略 | 该参数会被忽略 |
| `mcp_servers` | 忽略 | 该参数会被忽略 |
| `context_management` | 忽略 | 该参数会被忽略 |
| `container` | 忽略 | 该参数会被忽略 |

### Thinking 控制

`thinking` 参数用于控制模型是否可以输出 `thinking` 内容块。不同模型的行为不同：

| 模型 | 省略 `thinking` | `{"type": "adaptive"}` | `{"type": "disabled"}` |
| :- | :- | :- | :- |
| `MiniMax-M4`、`MiniMax-M3.1-Flash` | 开启 thinking | 开启 thinking | **返回 `400`**，thinking 无法关闭 |
| `MiniMax-M3` | 关闭 thinking | 开启 thinking | 保持 thinking 关闭 |

> [!NOTE]
>
> 传入 `thinking: {"type": "disabled"}` 时返回的错误信息：
>
> ```text theme={null}
> model "MiniMax-M4" requires adaptive thinking; thinking.type="disabled" (including reasoning.effort=none) is not allowed (2013)
> ```

当响应包含 `thinking` 内容块时，后续轮次中应原样保留这些内容块，尤其是在工具调用对话中。

### 思考深度控制（MiniMax-M4 / MiniMax-M3.1-Flash）

`MiniMax-M4` 和 `MiniMax-M3.1-Flash` 支持通过 `output_config.effort` 调节思考深度，档位从低到高为 `low`、`medium`、`high`、`xhigh`、`max`，省略时均默认为 `max`。档位越高，模型思考越充分，输出的 thinking token 和响应耗时也越多。

`MiniMax-M3` 不支持调节思考深度，传入 `output_config.effort` 会被忽略。

`none` 不支持，会返回 `400`。

```bash curl theme={null}
curl https://api.minimax.cn/anthropic/v1/messages \
  -H "Authorization: Bearer <MINIMAX_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "MiniMax-M4",
    "max_tokens": 2048,
    "output_config": { "effort": "max" },
    "messages": [{ "role": "user", "content": "Hi, how are you?" }]
  }'
```

### Messages 字段支持

| 字段类型 | 支持状态 | 说明 |
| :- | :- | :- |
| `type="text"` | 支持 | 文本消息 |
| `type="image"` | 支持 | 通过 URL 或 base64 输入图片，支持 JPEG、PNG、GIF、WEBP |
| `type="video"` | 支持 | 通过 URL、base64 或 `mm_file://{file_id}` 输入视频，支持 MP4、AVI、MOV、MKV |
| `type="tool_use"` | 支持 | 工具调用 |
| `type="tool_result"` | 支持 | 工具调用结果 |
| `type="thinking"` | 支持 | 推理内容。多轮 thinking 对话中需要原样回带 |

图片和视频块可在 `source` 中传入 `detail`（`low`、`default`、`high`，默认 `default`）和 `max_long_side_pixel` 控制缩放；视频块还可在 `source` 中传入 `fps`，默认值为 2，支持 0.2 到 5。

### 输入限制

| 维度 | 限制 |
| :- | :- |
| 格式 | 图片支持 JPEG、PNG、GIF、WEBP；视频支持 MP4、AVI、MOV、MKV |
| 文件大小 | URL 或 base64 输入时，图片最大 10 MB，视频最大 50 MB。更大的视频请通过 Files API 上传后传入 `mm_file://{file_id}`，最大 512 MB |
| 请求体 | 最大 128 MB |
| 数量 | 单次请求的 `messages`（含历史轮次）累计最多 200 张图片、20 个视频 |
| 宽高 | 图片和视频的宽、高须大于 0，宽高比不超过 200:1 |
| 视频轨 | 视频必须包含视频轨，纯音频文件不支持 |
| 视频时长 | 大于 0，且不超过 30 分钟 |
| 抽帧帧数 | 抽帧数按 `round(时长 × fps / 2) × 2` 计算，须不少于 2 且不超过视频实际总帧数。`时长 × fps` 小于 1 时一定无法满足；`fps` 高于视频本身的帧率时通常也无法满足 |
| 视频像素总量 | `缩放后单帧宽 × 缩放后单帧高 × 抽帧数 / 2` 不超过 301,056,000。单帧按 `detail` 或 `max_long_side_pixel` 缩放，长边上限：`low` 504、`default` 672、`high` 1288。例如 16:9 视频在 `fps` 为 2 时，`default` 约支持 19 分钟，`high` 约支持 5 分钟 |

图片 token 用量会随图片尺寸和内容变化。以下是单张图片的粗略估算；准确用量以 `POST /anthropic/v1/messages/count_tokens` 或响应中的 `usage` 为准：

| `detail` | 单张图片粗略 token 用量 |
| :- | :- |
| `low` | 通常为几百 token，最高约 600 |
| `default` | 通常约 1k-3k token，最高约 5k |
| `high` | 通常为数千 token，最高约 15k+ |

Anthropic API 兼容接口也支持 `POST /anthropic/v1/messages/count_tokens`，可在调用前预估输入 token 用量，不会生成模型输出。

## 示例代码

### 流式响应

```python Python theme={null}
import anthropic

client = anthropic.Anthropic()

print("Starting stream response...\n")
print("=" * 60)
print("Thinking Process:")
print("=" * 60)

stream = client.messages.create(
    model="MiniMax-M4",
    output_config={"effort": "max"},
    max_tokens=4096,
    system="You are a helpful assistant.",
    messages=[
        {"role": "user", "content": [{"type": "text", "text": "Hi, how are you?"}]}
    ],
    stream=True,
)

reasoning_buffer = ""
text_buffer = ""

for chunk in stream:
    if chunk.type == "content_block_start":
        if hasattr(chunk, "content_block") and chunk.content_block:
            if chunk.content_block.type == "text":
                print("\n" + "=" * 60)
                print("Response Content:")
                print("=" * 60)

    elif chunk.type == "content_block_delta":
        if hasattr(chunk, "delta") and chunk.delta:
            if chunk.delta.type == "thinking_delta":
                # 流式输出 thinking 过程
                new_thinking = chunk.delta.thinking
                if new_thinking:
                    print(new_thinking, end="", flush=True)
                    reasoning_buffer += new_thinking
            elif chunk.delta.type == "text_delta":
                # 流式输出文本内容
                new_text = chunk.delta.text
                if new_text:
                    print(new_text, end="", flush=True)
                    text_buffer += new_text

print("\n")
```

## 注意事项

如果在使用模型过程中遇到任何问题：

* 通过邮箱 [Model@minimax.io](mailto:Model@minimax.io) 等官方渠道联系我们的技术支持团队
* 在我们的 [Github](https://github.com/MiniMax-AI/MiniMax-M2/issues) 仓库提交Issue

> [!WARNING]
>
> 部分 Anthropic 参数（如 `temperature`、`top_p`、`top_k`、`stop_sequences`、`mcp_servers`、`context_management`、`container`）会被忽略。
