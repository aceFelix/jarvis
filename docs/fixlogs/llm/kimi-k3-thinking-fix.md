# Kimi K3：思考参数不符官方口径 / `/think off` 误报已关

- 日期：2026-12-08
- 影响版本：v2.6.x（Kimi 接入后，`THINKING_CONFIGS` 只有一份 `moonshot` 规则时）
- 类型：功能缺陷（思考参数 + 命令能力判定 + 历史回传 + 回执文案）
- 严重度：中——请求不报错（服务端忽略违规参数），但开关与档位实际无效，且历史思考丢失

## 1. 问题现象

以 `vendor = "moonshot"`、模型 `kimi-k3.1-pro` 运行：

```text
> /model kimi-k3.1-pro
模型已切换为: kimi-k3.1-pro（多模态（kimi-k3.1-pro））
> /think off
深度思考: ❌ 关
> jarvis haizaima
在的，先生。随时待命，您说。
```

两处异常：

1. `/think off` 回执「已关」，但官方文档明确 K3 / K3.1 Pro **始终推理**；
   抓请求可见仍带 `extra_body.thinking`（服务端忽略后才没报错）。
2. `/model` 回执文案重复：`kimi-k3.1-pro（多模态（kimi-k3.1-pro））`。

## 2. 排查过程

1. **对照官方文档**（`model-docs/kimi/kimi系列模型思考模式.md`）：
   - `thinking` **不支持**，「无需（也不应）传入」；
   - 只能顶层 `reasoning_effort`：`low` / `high` / `max`（默认 `max`）；
   - 始终推理、Preserved Thinking 始终开启，多轮/工具调用必须原样回传
     `reasoning_content`。
2. **读代码**：`THINKING_CONFIGS["moonshot"]` 只有一份规则（`thinking.type` 开关 +
   `reasoning_effort`），把 K3 也当 K2.x 处理，于是发出不支持的 `thinking`。
3. **复现开关判定**：`/think` 把 `settings.model` 传给 `can_disable_thinking`，
   而 `/model` 切换只更新 `ctx.model` / `QueryLoop._model`，配置默认模型不变，
   导致 K3 被按「别的模型」判成可关闭。
4. **历史回传**：`_messages_to_openai` 对 assistant 一律跳过 `ThinkingContent`
   （注释「思考块不发给 API」），Kimi 的 Preserved Thinking 因此断链。
5. **文案**：`_build_switched_provider` 在自定义模型没有内置描述时用模型名占位，
   外层再套一层「模型名（描述）」，出现重复。

## 3. 根因分析

- 思考规则只按**厂商**索引，而同一厂商不同型号口径不同（K3 vs K2.x）。
- 命令层把「配置默认模型」当成「当前运行模型」使用。
- 消息序列化采用「全厂商统一过滤思考块」的保守策略，没有给要求回传的厂商开口。
- 回执拼接把「类型标签」与「描述」的兜底写在一起，描述为空时退化成模型名。

## 4. 修复方案

- `thinking.py`：
  - 新增 `thinking_config_for(vendor, model)`：`moonshot` + `kimi-k3*` 返回
    `MOONSHOT_K3_CONFIG`（`field=""`，仅 `reasoning_effort`），其余走原表；
  - `ThinkingConfig.supported` 支持「只有强度、没有开关」；
    `apply_thinking` 在 `field` 为空时只写强度、不创建 `extra_body`。
- `openai_provider.py`：
  - 请求构造改用 `thinking_config_for`；
  - `can_disable_thinking()`：K3 返回 False，`/think off` 降 `reasoning_effort=low`；
  - 新增 `include_reasoning`：moonshot / minimax 的历史 assistant 把
    `ThinkingContent` 作为 `reasoning_content` 回传，其余厂商维持过滤。
- `core_commands.py`：`/think` 使用 `ctx.model`（当前运行模型）判定能力；
  提示文案去掉 MiniMax 专属的「会返回 400」。
- `model_manager.py`：自定义模型无内置描述时只报模型类型；
  描述为空时不输出空括号。

## 5. 验证结果

- 新增 `tests/commands/test_think_command.py`（2 例）：
  「运行模型 K3 + 配置默认模型 deepseek-flash」必须提示降档；
  「运行模型 K2.6 + 配置默认模型 MiniMax-M4」必须回执已关。
- 新增 `TestMoonshotK3`（4 例）与 Provider 参数/历史回传（2 例）。
- 真实终端：`/think off` 对 K3 提示「始终推理，已降到最低档 low」；
  `/model` 回执变为 `kimi-k3.1-pro（多模态）`。
- 全量回归：**5727 passed / 3 skipped**（2026-12-08）。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `agent/llm/thinking.py` | `MOONSHOT_K3_CONFIG`、`thinking_config_for`、`moonshot_k3_effort_only`；支持无开关字段 |
| `agent/llm/openai_provider.py` | 按型号取思考规则、`can_disable_thinking`、`include_reasoning` 历史回传 |
| `agent/commands/handlers/core_commands.py` | `/think` 按运行模型判定；提示文案通用化 |
| `agent/model_manager.py` | `/model` 回执文案去重 |
| `tests/commands/test_think_command.py` | 运行模型 ≠ 配置默认模型的回归用例 |
| `tests/llm/test_thinking_config.py`、`tests/llm/test_openai_provider.py` | K3 配置与请求参数用例 |
| `config-docs/providers.md`、`docs/guide/commands.md`、`docs/architecture/03-LLMProvider层.md` | Kimi 口径与分流说明 |

## 7. 经验总结

- **同一厂商不同型号可能是两套协议**：思考规则必须能按 `(vendor, model)` 取值，
  不能假设「厂商规则=所有型号规则」。
- **「配置默认模型」不是「当前运行模型」**：凡是按模型判能力的命令，
  一律用 `ctx.model` / `loop._model`，`settings.model` 只代表配置文件里的默认值。
- 官方写「不支持 / 不应传入」的参数，即使服务端会静默忽略，也不能发——
  参数被忽略时功能看似正常，实际只是走了默认行为，排障时极具迷惑性。
- 多轮保留思考（Preserved Thinking）不是可选项：要求回传的厂商必须带上
  `reasoning_content`，否则工具调用链路会在细节上退化。
