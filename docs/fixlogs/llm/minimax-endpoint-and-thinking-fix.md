# MiniMax：base_url 不按协议推断 / 厂商显示成协议 / 思考开关失效

- 日期：2026-12-08
- 影响版本：v2.6.x（MiniMax 以 OpenAI / Anthropic 两种协议接入之后）
- 类型：功能缺陷（端点推断 + 展示文案 + 思考控制）
- 严重度：高——不填 base_url 的模型直接 `404`；`/think off` 回执与实际行为相反

## 1. 问题现象

在 `/models` 里添加 MiniMax 模型（不手填 Base URL），并验证思考开关：

```text
> /models
选择厂商: MINIMAX
接口类型: anthropic
Base URL: （留空，期望自动推断）

# 首次请求
HTTP 404 page not found
  <- https://api.minimaxi.com/v1/chat/completions    # 期望 api.minimax.cn/anthropic
```

```text
                   ╭──────────────────────────────────────╮
                   │ provider anthropic_compatible  model MiniMax-M4 │
                   ╰──────────────────────────────────────╯
```

```text
> /think off
深度思考: ❌ 关
# 实际回复仍输出 💭 思考过程
```

## 2. 排查过程

1. **端点**：读 `agent/config/vendors.py`，每家厂商只有一个 `default_base_url`，
   `_infer_base_url(vendor, provider_sdk)` 的 `provider_sdk` 参数没被用上——
   两个协议共用同一地址，Anthropic SDK 打 OpenAI 端点必然 404。
2. **展示**：banner 取 `provider.vendor`，而 `AnthropicProvider` 的厂商名由
   `_derive_name()` 从 URL 推，只认 `deepseek` / `anthropic.com`，MiniMax 落到
   兜底 `anthropic_compatible`。
3. **思考**：对照 MiniMax 官方文档（`model-docs/minimax/*`）：
   `thinking` 只认 `adaptive` / `disabled`，不认 `enabled`；深度走顶层
   `output_config.effort`；M4 / M3.1-Flash / M2.x 强制思考，`disabled` 直接 400。
   旧实现发 `enabled`、关闭时发 `disabled`，两个方向都不对。

## 3. 根因分析

- 厂商元数据是「一家一个默认端点」的旧模型，无法表达同一厂商多协议端点。
- 展示名与会话行为共用同一份「按 URL 猜厂商」的兜底值，猜不出时把协议名当厂商。
- 思考参数按 Anthropic 原生（`enabled` + `budget_tokens`）一套写死，
  没有给兼容端点留分叉；也没有「型号不可关闭」的能力判断。

## 4. 修复方案

- `vendors.py` 新增 `base_urls: dict[provider_sdk, url]` 与
  `default_base_url(vendor, provider_sdk)`：按协议先查表、查不到再退回默认；
  MiniMax 两个端点分别登记（`api.minimaxi.com/v1`、`api.minimax.cn/anthropic`）。
- `AnthropicProvider` 新增 `vendor` 入参（`init_keys` 下发 `settings.vendor`），
  `name` 恒为 `anthropic`、`vendor` 返回真实厂商；banner `/cost` 用厂商显示。
- 思考参数按厂商分支：MiniMax 发 `thinking={"type":"adaptive"}`，
  深度映射 `output_config.effort`（low/medium/high）；
  新增 `can_disable_thinking(model)`：M4 / M3.1 / M2.x 返回 False，
  `/think off` 改为降到最低档 `low` 并明确提示，不再假装关闭。

## 5. 验证结果

- 真实终端：MiniMax-M4（Anthropic 协议）切换、对话、`/think on|off` 均正常；
  不填 Base URL 时推断出 `https://api.minimax.cn/anthropic`。
- 新增测试：端点推断按协议（`tests/llm/test_model_manager_extra.py`）、
  厂商显示（`tests/llm/test_anthropic_provider.py::test_deepseek_effort_maps_to_output_config`）。
- 全量回归：**5727 passed / 3 skipped**（2026-12-08，含本轮后续 Kimi 修复）。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `agent/config/vendors.py` | 新增 `base_urls` 与 `default_base_url(vendor, provider_sdk)` |
| `agent/model_manager.py` | Base URL 推断改为按厂商 + 协议 |
| `agent/llm/anthropic_provider.py` | `vendor` 入参、厂商展示、`adaptive` + `output_config.effort`、`can_disable_thinking` |
| `agent/commands/handlers/core_commands.py` | `/think off` 对不可关闭型号提示降档 |
| `config-docs/providers.md` | MiniMax 双端点与思考档位说明 |

## 7. 经验总结

- 「厂商」与「接入协议」是两个维度，配置表若只存一个端点，迟早会在第二个协议上翻车；
  元数据要按两者组合建模。
- 展示名不能复用行为兜底值：`anthropic_compatible` 是内部后端标识，不该出现在 UI。
- 官方文档里「默认开启 / 不可关闭」的模型，客户端必须显式建模，
  否则 `/think off` 只会骗自己；**先查官方口径，再写参数**。
