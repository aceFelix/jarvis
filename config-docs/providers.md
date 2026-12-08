# J.A.R.V.I.S 厂商接入指南

> 各 LLM 厂商的接入方式、环境变量、接入协议（Provider SDK）。

---

## 快速方式：`jarvis --init`

```bash
jarvis --init
```

交互式引导：选厂商 → 确认模型 → 选多模态/纯文本 → 输 Key → 自动测试连接 → 保存。一行命令搞定所有配置。

---

## 各厂商详情

### 阿里云百炼DashScope（Qwen系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `DASHSCOPE_API_KEY` |
| 接入协议（Provider SDK） | `openai`（OpenAI 兼容） |
| base_url | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| 推荐模型 | `qwen3.7-plus`（多模态视觉） |
| 实时语音 | ✅ 支持（需 `dashscope_api_key`） |
| 深度思考 | ✅ 支持 |

```toml
# configs/settings.toml
vendor = "dashscope"
provider_sdk = "openai"
model = "qwen3.7-plus"
base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
```

> **内置模型清单由运行时拉取（2026-12-08 起）**：`/models` 的内置分组 = 阿里云百炼
> **最新前 10 个 Qwen 对话模型**（按 `created` 降序；排除语音 / 实时 / 全模态 /
> 日期快照 / 专用模型）。Key 默认读 `DASHSCOPE_API_KEY`（也可在 `models.toml` 顶层写
> `dashscope_api_key`，或在 `/models` 给单个模型单独配），协议 / 端点 / 模型类型全部
> 走默认，不用自己配；没 Key 或拉取失败时内置分组为空并提示去配 Key。
> 旧的 `[llm.models]` 静态表不再读取（留着不报错，只是不生效）。
> 实现见 `agent/llm/builtin_models.py`。

---

### 深度求索DeepSeek（DeepSeek系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `DEEPSEEK_API_KEY` |
| 接入协议（Provider SDK） | `openai`（OpenAI 兼容） |
| base_url | `https://api.deepseek.com/v1` |
| 推荐模型 | `deepseek-v4-flash` |
| 深度思考 | ✅ 支持（thinking={"type":"enabled"}） |

```toml
vendor = "deepseek"
provider_sdk = "openai"
model = "deepseek-v4-flash"
base_url = "https://api.deepseek.com/v1"
```

---

### OpenAI（GPT系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `OPENAI_API_KEY` |
| 接入协议（Provider SDK） | `openai`（原生） |
| base_url | `https://api.openai.com/v1` |
| 推荐模型 | `gpt-5.5` |
| 深度思考 | ❌ 不支持 |

```toml
vendor = "openai"
provider_sdk = "openai"
model = "gpt-5.5"
```

---

### 智谱BigModel（GLM系列模型）

支持两种接入方式：

#### 方式 A：OpenAI 兼容（推荐）

| 项 | 值 |
|---|---|
| 环境变量 | `ZAI_API_KEY` |
| 接入协议（Provider SDK） | `openai`（OpenAI 兼容） |
| base_url | `https://open.bigmodel.cn/api/paas/v4` |
| 推荐模型 | `glm-4.7-flash（免费模型）` |
| 深度思考 | ✅ GLM-4.7 以上支持 |

```toml
vendor = "zhipu"
provider_sdk = "openai"
model = "glm-4.7-flash"
base_url = "https://open.bigmodel.cn/api/paas/v4"
```

#### 方式 B：原生 SDK

| 项 | 值 |
|---|---|
| 环境变量 | `ZAI_API_KEY` |
| 接入协议（Provider SDK） | `zai_sdk`（智谱原生 SDK） |
| base_url | 不需要（SDK 自动连接） |
| 推荐模型 | `glm-5.2` |

```bash
pip install zai-sdk
```

```toml
vendor = "zai"
provider_sdk = "zai_sdk"
model = "glm-5.2"
```

> 原生 SDK 更稳定，绕过 OpenAI 兼容层。

---

### Anthropic（Claude系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `ANTHROPIC_API_KEY` |
| 接入协议（Provider SDK） | `anthropic`（原生协议） |
| base_url | 不需要（SDK 自动连接） |
| 推荐模型 | `claude-sonnet-4.8` |
| 深度思考 | ✅ 原生 `thinking` 块 |
| 上下文缓存 | ✅ 显式断点标记，90% 折扣 |

```toml
vendor = "anthropic"
provider_sdk = "anthropic"
model = "claude-sonnet-4.8"
```

---

### 月之暗面Moonshot AI（Kimi系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `KIMI_API_KEY` |
| 接入协议（Provider SDK） | `openai`（OpenAI 兼容） |
| base_url | `https://api.moonshot.cn/v1` |
| 推荐模型 | `kimi-k3` |

> **思考参数**：`kimi-k3` / `kimi-k3.1-pro` **始终推理**，官方**不支持 `thinking`
> 参数**（不要传），只能用顶层 `reasoning_effort` 调强度（`low` / `high` / `max`，
> 省略默认 `max`）。jarvis 的 `/think low|medium|high` 映射为 `low` / `high` / `max`；
> `/think off` 对这类模型无法真正关闭，会降为最低档 `low` 并提示。
> 多轮与工具调用必须原样回传历史 `reasoning_content`（Preserved Thinking），
> jarvis 已自动带回。更早的 K2.x 仍走 `thinking.type` 开关。

---

### MINIMAX（MiniMax系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `MINIMAX_API_KEY` |
| 接入协议（Provider SDK） | `openai` / `anthropic`（两个协议端点不同，见下） |
| base_url（OpenAI 兼容） | `https://api.minimaxi.com/v1` |
| base_url（Anthropic 兼容） | `https://api.minimax.cn/anthropic` |
| 推荐模型 | `MiniMax-M3` |

> **两个协议的端点不一样**：选 `anthropic` 协议时 base_url 留空会按协议推断成
> `https://api.minimax.cn/anthropic`（2026-12-08 起；此前无论选哪个协议都推断成
> OpenAI 兼容地址，Anthropic SDK 打过去会 `404 page not found`）。

> **思考参数（两个协议同一档位语义）**：MiniMax 的 `thinking` 只认 `adaptive` /
> `disabled`，**不认 `enabled`**。Anthropic 兼容端点深度走顶层 `output_config.effort`，
> OpenAI 兼容端点走顶层 `reasoning_effort`，取值均为
> `low` / `medium` / `high` / `xhigh` / `max`（官方省略时默认 `max`）。
> jarvis 统一档位只暴露 `low` / `medium` / `high` 三档（`/think low`），默认下发
> `high`——比官方默认 `max` 低一档，省 token；要更充分可自行在配置里调。
> M4 / M3.1 / M2.x **思考始终开启、无法关闭**——传 `disabled` 或 `effort: "none"`
> 会返回 400，jarvis 在 `/think off` 时改为降到最低档 `low` 并提示。
> 只有 M3 可以用 `disabled` 真正关闭（OpenAI 兼容端点下 M3 默认开启、Anthropic
> 兼容端点下默认关闭）。

---

### 小米MIMO（MiMo系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `MIMO_API_KEY` |
| 接入协议（Provider SDK） | `openai` |
| base_url | `https://api.mimo.chat/v1` |
| 推荐模型 | `mimo-v2.5` |

---

### 腾讯云TokenHub（Hy系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `TOKENHUB_API_KEY` |
| 接入协议（Provider SDK） | `openai` |
| base_url | `https://tokenhub.tencentmaas.com/v1` |
| 推荐模型 | `hy4` |

> 腾讯云大模型服务平台 TokenHub，混元 Hy 系列；`hy4` / `hy4-flash` / `hy3` 均兼容 OpenAI Chat Completions。

---

### 阶跃星辰StepFun（Step系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `STEPFUN_API_KEY` |
| 接入协议（Provider SDK） | `openai` |
| base_url | `https://api.stepfun.com/v1` |
| 推荐模型 | 留空（按控制台模型 id 填写） |

---

### 火山方舟（Doubao系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `ARK_API_KEY` |
| 接入协议（Provider SDK） | `openai` |
| base_url | `https://ark.cn-beijing.volces.com/api/v3` |
| 推荐模型 | 留空（按接入点 / 模型 id 填写） |

---

### 百度千帆（ERNIE系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `QIANFAN_API_KEY` |
| 接入协议（Provider SDK） | `openai` |
| base_url | `https://qianfan.baidubce.com/v2` |
| 推荐模型 | 留空（按控制台模型 id 填写） |

---

### 华为云MaaS（openPangu系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `MAAS_API_KEY` |
| 接入协议（Provider SDK） | `openai` |
| base_url | `https://api.modelarts-maas.com/openai/v1` |
| 推荐模型 | `openpangu-2.0-pro` |

---

### xAI（Grok系列模型）

| 项 | 值 |
|---|---|
| 环境变量 | `XAI_API_KEY` |
| 接入协议（Provider SDK） | `openai` |
| base_url | `https://api.x.ai/v1` |
| 推荐模型 | 留空（按控制台模型 id 填写） |

---

### SiliconFlow（硅基流动）

| 项 | 值 |
|---|---|
| 接入协议（Provider SDK） | `openai` |
| base_url | `https://api.siliconflow.cn/v1` |
| 推荐模型 | `deepseek-ai/deepseek-v4-flash` |

> 开源模型托管平台，支持 DeepSeek/Qwen/Llama 等。

---

### Google AI（Gemini系列模型）

| 项 | 值 |
|---|---|
| 接入协议（Provider SDK） | `openai` |
| base_url | `https://generativelanguage.googleapis.com/v1beta/openai` |
| 推荐模型 | `gemini-2.5-flash` |

---

### 其他（OpenAI 兼容服务）

任何支持 OpenAI `/v1/chat/completions` 接口的服务都可接入：

```toml
vendor = "my-service"
provider_sdk = "openai"
model = "your-model-name"
base_url = "https://your-api-endpoint.com/v1"
```

包括但不限于：Ollama 本地模型、vLLM、Groq、Together AI、Fireworks 等。

---

## 添加自定义模型到 /models 列表

```toml
# ~/.jarvis/settings.toml

[llm.custom_models."my-custom-model"]
name = "my-custom-model"
base_url = "https://api.example.com/v1"
api_key = "sk-xxx"
provider_sdk = "openai"
model_type = "multimodal"
vendor = "openai"
```

或在 REPL 中运行 `/models` → 选择「+ 添加其他模型」交互式添加。

---

## 切换模型

```bash
# REPL 内
/model deepseek-v4-flash       # 前缀匹配
/models                     # 交互式列表选择

# CLI
jarvis --model deepseek-v4-flash
```
