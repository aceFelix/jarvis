> ## Documentation Index
> Fetch the complete documentation index at: https://platform.minimaxi.com/docs/llms.txt
> Use this file to discover all available pages before exploring further.

# OpenAI SDK

> 通过 OpenAI SDK 调用 MiniMax 模型

为了满足开发者对 OpenAI API 生态的使用需求，我们的 API 新增了对 OpenAI API 格式的支持。通过简单的配置，即可将 MiniMax 的能力接入到 OpenAI API 生态中。

## 快速开始

### 1. 安装 OpenAI SDK

```bash Python theme={null}
pip install openai
```

```bash Node.js theme={null}
npm install openai
```

### 2. 配置环境变量

```bash theme={null}
export OPENAI_BASE_URL=https://api.minimax.cn/v1
export OPENAI_API_KEY=${YOUR_API_KEY}
```

配置方法见[配置环境变量](https://platform.minimaxi.com/docs/guides/quickstart-preparation.md#env-vars)。

### 3. 调用 API

```python Python theme={null}
from openai import OpenAI

client = OpenAI()

response = client.chat.completions.create(
    model="MiniMax-M4",
    reasoning_effort="max",
    messages=[
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Hi, how are you?"},
    ],
)

print(f"Thinking:\n{response.choices[0].message.reasoning_content}\n")
print(f"Text:\n{response.choices[0].message.content}\n")
```

### 4. 特别注意

在多轮 Function Call 对话中，必须将完整的模型返回（即 `response_message` 对象）添加到对话历史，包括 `tool_calls` 字段，以及 `MiniMax-M4`、`MiniMax-M3.1-Flash` 通过 `reasoning_content` 字段单独返回的思考内容，以保持思维链的连续性。

## 支持的模型

使用 OpenAI SDK 时，支持以下 MiniMax 模型。

| 模型名称 | 上下文窗口 | 模型介绍 |
| :- | :-: | :- |
| MiniMax-M4 | 1,000,000 | **2.74T 总参数原生多模态开源旗舰模型，支持 1M 上下文，长程编码能力全面进阶** |
| MiniMax-M3.1-Flash | 1,000,000 | **原生多模态、1M 上下文的 Frontier Coding 模型，思考深度可调** |
| MiniMax-M3 | 1,000,000 | **原生多模态、1M 上下文的 Frontier Coding 模型** |

> [!NOTE]
>
> 更多模型信息请参考标准的 MiniMax API 接口文档。

## 多模态输入

OpenAI API 兼容的 Chat Completions 支持文本、图片和视频输入。

图片使用 `image_url` 内容块，视频使用 `video_url` 内容块。`detail` 字段可取 `low`、`default`、`high`，默认值为 `default`；可通过 `max_long_side_pixel` 控制最长边。视频可通过 `fps` 设置抽帧频率，默认值为 2，支持 0.2 到 5。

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

图片 token 用量会随图片尺寸和内容变化。以下是单张图片的粗略估算；准确用量以响应中的 `usage` 或可用的 token 计数接口为准：

| `detail` | 单张图片粗略 token 用量 |
| :- | :- |
| `low` | 通常为几百 token，最高约 600 |
| `default` | 通常约 1k-3k token，最高约 5k |
| `high` | 通常为数千 token，最高约 15k+ |

```python Python theme={null}
response = client.chat.completions.create(
    model="MiniMax-M4",
    reasoning_effort="max",
    messages=[
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Summarize what is happening here."},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": "https://example.com/image.png",
                        "detail": "default",
                    },
                },
                {
                    "type": "video_url",
                    "video_url": {
                        "url": "mm_file://file_id",
                        "detail": "default",
                    },
                },
            ],
        }
    ],
)
```

## 请求参数

OpenAI API 兼容接口支持以下 Chat Completions 参数：

| 参数 | 说明 |
| :- | :- |
| `thinking` | 控制 thinking，`type` 可取 `disabled` 或 `adaptive`（省略时默认开启） • `MiniMax-M4`、`MiniMax-M3.1-Flash`：强制开启 thinking，传入 `disabled` 会返回 `400` • `MiniMax-M3`：传入 `disabled` 可跳过 thinking |
| `reasoning_effort` | 思考深度档位，可取 `low`、`medium`、`high`、`xhigh`、`max`（不支持 `none`），档位越高思考越充分 • `MiniMax-M4`、`MiniMax-M3.1-Flash`：省略时均默认为 `max` • `MiniMax-M3`：不支持调节思考深度，该字段会被忽略 |
| `stream_options.include_usage` | 流式调用时，设为 `true` 可在流中返回 token 用量。 |
| `max_tokens` | 旧版生成长度限制参数。思考 token 也计入此上限，设置过小会导致 `finish_reason` 为 `length` 且 `content` 为空。 |
| `max_completion_tokens` | 生成长度限制参数，新接入建议使用此字段。 |
| `tools` | 函数工具定义。 |
| `reasoning_split` | 输出格式开关。为 `true` 时把 thinking 内容拆分到 `reasoning_content` 字段；为 `false` 时 thinking 以 `<think>` 标签保留在 `content` 内。`MiniMax-M4` 和 `MiniMax-M3.1-Flash` 不支持将该参数设为 `false`。 |
| `temperature` | 固定为 1，传入的值不会生效。 |
| `top_p` | 固定为 0.95，传入的值不会生效。若传入，取值需在 (0, 1] 范围内。 |

### Thinking 控制

`thinking` 参数用于控制模型是否可以输出 thinking 内容。不同模型的行为不同：

| 模型 | 省略 `thinking` | `{"type": "adaptive"}` | `{"type": "disabled"}` |
| :- | :- | :- | :- |
| `MiniMax-M4`、`MiniMax-M3.1-Flash` | 开启 thinking | 开启 thinking | **返回 `400`**，thinking 无法关闭 |
| `MiniMax-M3` | 开启 thinking | 开启 thinking | 跳过 thinking，直接回答 |

> [!NOTE]
>
> 传入 `thinking: {"type": "disabled"}` 或 `reasoning_effort: "none"` 时返回的错误信息：
>
> ```text theme={null}
> model "MiniMax-M4" requires adaptive thinking; thinking.type="disabled" (including reasoning.effort=none) is not allowed (2013)
> ```

```python Python theme={null}
response = client.chat.completions.create(
    model="MiniMax-M4",
    reasoning_effort="max",
    messages=[{"role": "user", "content": "Hi, how are you?"}],
    extra_body={
        "thinking": {"type": "adaptive"},
    },
)
```

### 思考深度控制（MiniMax-M4 / MiniMax-M3.1-Flash）

`MiniMax-M4` 和 `MiniMax-M3.1-Flash` 支持通过 `reasoning_effort` 调节思考深度，档位从低到高为 `low`、`medium`、`high`、`xhigh`、`max`，省略时均默认为 `max`。档位越高，模型思考越充分，输出的 thinking token 和响应耗时也越多。

`MiniMax-M3` 不支持调节思考深度，传入 `reasoning_effort` 会被忽略。

`none` 不支持，会返回 `400`。

```python Python theme={null}
response = client.chat.completions.create(
    model="MiniMax-M4",
    reasoning_effort="max",
    messages=[{"role": "user", "content": "Hi, how are you?"}],
)
```

## 示例代码

### 流式响应

```python Python theme={null}
from openai import OpenAI

client = OpenAI()

print("Starting stream response...\n")
print("=" * 60)
print("Thinking Process:")
print("=" * 60)

stream = client.chat.completions.create(
    model="MiniMax-M4",
    reasoning_effort="max",
    messages=[
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Hi, how are you?"},
    ],
    stream=True,
)

reasoning_buffer = ""
text_buffer = ""

for chunk in stream:
    delta = chunk.choices[0].delta

    # 思考内容按增量分片走 reasoning_content
    if getattr(delta, "reasoning_content", None):
        print(delta.reasoning_content, end="", flush=True)
        reasoning_buffer += delta.reasoning_content

    if delta.content:
        text_buffer += delta.content

print("\n" + "=" * 60)
print("Response Content:")
print("=" * 60)
print(f"{text_buffer}\n")

```

### Tool Use & Interleaved Thinking

了解如何通过 OpenAI SDK 使用 M4 Tool Use 和 Interleaved Thinking 能力，请参考以下文档。

> [card] [Tool Use & Interleaved Thinking](https://platform.minimaxi.com/docs/guides/text-m3-function-call.md#openai-sdk)
>
> 了解如何利用 MiniMax-M4 工具调用和 Interleaved Thinking 能力，提升复杂任务中的表现。

## 注意事项

如果在使用MiniMax模型过程中遇到任何问题：

* 通过邮箱 [Model@minimax.io](mailto:Model@minimax.io) 等官方渠道联系我们的技术支持团队
* 在我们的 [Github](https://github.com/MiniMax-AI/MiniMax-M2/issues) 仓库提交Issue

> [!WARNING]
>
> 1. 部分 OpenAI 参数（如 `temperature`、`top_p`、`presence_penalty`、`frequency_penalty`、`logit_bias` 等）会被忽略
>
> 2. 可通过 OpenAI 兼容消息内容块输入图片和视频；当前不支持音频输入
>
> 3. `n` 参数仅支持值为 1
>
> 4. 旧版的`function_call` 已废弃，请使用 `tools` 参数
