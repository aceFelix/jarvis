# 模型切换：内置 → 自定义切回时端点停在上一个厂商（404，基准取错）

- 日期：2026-12-08
- 影响版本：v2.3.5 起（`_build_switched_provider` 引入 `baseline` 参数之后，基准默认值一直是 `settings`）
- 类型：功能缺陷（多厂商往返切换）
- 严重度：高——用户会认定「自己添加的模型不能切换着用」，报错文案还把方向指向「模型不存在」
- 与 [model-switch-vendor-endpoint-fix.md](model-switch-vendor-endpoint-fix.md)（2026-11-03）**同症状、不同根因**

## 1. 问题现象

同一会话里两次 404，触发路径不同。

**第一次（启动即错）**：

```text
provider dashscope   model deepseek-flash        # banner：厂商是百炼
> /models
模型「deepseek-flash」已添加并保存（多模态）
「deepseek-flash」已经是当前模型。想改它的配置：…
> 你好jarvis
HTTP 404 - The model `deepseek-flash` does not exist or you do not have access to it.
  <- for url 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions'
```

**第二次（重启后，切换才错）**：

```text
provider deepseek   model deepseek-flash         # banner：启动配置已生效
> /model qwen3.6-flash
模型已切换为: qwen3.6-flash（阿里云百炼 · 2026-12-04 上线）
> 几点了                                        # ✅ 正常，走百炼
> /model deepseek-flash
模型已切换为: deepseek-flash（多模态（deepseek-flash））
> 明天天气如何
HTTP 404 - The model `deepseek-flash` does not exist …
  <- for url 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions'
```

决定性线索两次都在 URL：**要的是 DeepSeek 的模型，请求却打到 DashScope 域名**。

用户配置本身是对的（`~/.jarvis/models.toml`）：

```toml
model = "deepseek-flash"
last_model = "deepseek-flash"
base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"   # 顶层（模板默认）

[llm.custom_models."deepseek-flash"]
base_url = "https://api.deepseek.com/v1"
vendor = "deepseek"
provider_type = "openai"
api_key = "sk-6dae…"
```

## 2. 排查过程

### 2.1 先确认不是配置写错

读用户真实 `models.toml`：`[llm.custom_models."deepseek-flash"]` 的端点/厂商/协议/key 全对。
排除「用户填错」。

### 2.2 第一次 404：启动装配没套用自定义配置

`agent/config/settings.py` 的 `last_model` 分支：

- `last_model in custom_models` → 套用其 `provider/api_format/base_url/api_key`；
- 否则 → **只覆盖 `model`**，端点仍用顶层。

用户启动那一刻 `custom_models` 里还没有 `deepseek-flash` 段（是本次会话用 `/models` 才补上的），
于是走第二条：provider = 百炼端点 + 模型名 `deepseek-flash` → 404。
补上配置后仍不好使，是因为运行中的 provider 是启动快照，而 `/models` 添加后只保存不切换、
再选它时又因「已经是当前模型」被跳过（`commands/handlers/model_commands.py`）。

### 2.3 第二次 404：比较基准取错（本次修复的正主）

重启后 banner 已是 `provider deepseek`，说明启动装配正常。失败发生在**切换之后**：

1. 启动：`settings` = DeepSeek 那份（`last_model` 命中 `custom_models`）；
2. `/model qwen3.6-flash`：内置分支重建为**百炼** provider，`_build_switched_provider`
   返回了描述新端点的 `used_settings`——但 `_switch_model` 把它丢进 `_used_settings` 就扔了，
   `handle_model` 也只接 `(provider, loop, model)`，`ctx.settings` 仍是启动那份 DeepSeek；
3. `/model deepseek-flash`：自定义分支的基准 `base = baseline if baseline is not None else settings`
   → 拿到的是**启动 settings（DeepSeek）**，于是四条差异判据全为假：

| 判据 | 取值 | 结果 |
|---|---|---|
| `differs_format` | `openai` vs `openai` | False |
| `differs_explicit_url` | cfg `api.deepseek.com/v1` vs base `api.deepseek.com/v1` | False |
| `differs_key` | cfg key vs base key（同一把） | False |
| `vendor_changed` | deepseek vs deepseek | False |

→ 判定「无需重建」→ **复用第 2 步那个百炼 provider** → 404。

### 2.4 对照：桌面壳为什么没事

`agent/serve/engine/model_switch.py` 每次切换都执行 `engine._provider_settings = used_settings`，
并把它当下一次调用的 `settings` 传进去——基准一直跟着运行中的 provider 走。
REPL 的 `/model`、`/models` 两条路径都没有这个机制。**同一份 `_build_switched_provider`，
一个调用方存了快照、一个没存，缺陷只出现在没存的那边。**

### 2.5 与 2026-11-03 那次修复的区分

上次修的是「cfg 未显式写 `base_url` → 判据短路 → 复用上一厂商」（新增
`_switch_target_changed_vendor` + `_vendor_api_key`）。这次用户的 cfg **显式写了
`base_url`**，判据本身没短路，错的是**比较基准**。同症状、不同根因，所以上次的修复挡不住。

## 3. 根因分析

1. **（已修）比较基准默认取 `settings`**，而 `settings` 在 REPL 里只是「启动快照」，
   不描述切换后的运行状态。`_switch_model` 算出的 `used_settings` 被丢弃，
   `model_commands` 也不传 `baseline`，基准永远停在启动那份配置上。
2. **（已修）复用分支返回 `used_settings = settings`**：即使基准是对的，复用时把
   「没在跑的端点」当成运行配置返回，会让下一次切换继续错下去。
3. **（已修，2026-12-08 续）启动时模型名既不在内置清单也不在 `custom_models`**：
   静默沿用顶层端点、不告警——第一次 404 的直接原因。现由
   `builtin_models.unconfigured_model_warning` 在启动 banner 后明确告警（纯静态比对，
   不发网络请求）；`/models` 补上配置后也会 force 重建 provider，不必重启。

## 4. 修复方案

基准改为「运行中 provider 实际用的那份配置」，并让 provider 自己带着它走：

- `model_manager._build_switched_provider`：基准优先级改为
  `显式 baseline > provider 上的 _endpoint_snapshot > settings`
  （最后一级只对启动时建的 provider 成立——它确实是用 `settings` 建的）；
- 复用分支：`used_settings = base`（原来返回入参 `settings`）；
- `model_manager._switch_model` 与 `serve/engine/model_switch.handle_switch_model`：
  切换后都执行 `new_provider._endpoint_snapshot = used_settings`。

**为什么不用「让 `_switch_model` 多返回一个值」**：那要把签名扩散到 REPL、桌面壳与全部
调用方/测试；而「provider 记下自己是用哪份配置建的」是本来就该有的事实
（`_model` 已经是这个套路），改一处、两条路径同时受益。

顺带按 900 行上限拆分：内置清单的终端渲染移到 `agent/ui/model_list.py`。

**未引入临时方案**，也不需要后续重构。

## 5. 验证结果

- 先写失败用例（红）：`test_builtin_then_custom_rebuilds_from_provider_snapshot`
  （内置 → 自定义必须重建）、`test_switch_model_records_endpoint_snapshot_on_provider`
  （切换后必须留下快照）、`test_baseline_same_endpoint_still_reuses`（复用时返回基准）——
  改前 3 条全红，且失败方式与真机一致（复用旧 provider / 无快照）。
- 改后转绿；全量回归 **5679 passed / 3 skipped**。
- 人工实机验证（2026-12-08）：用户确认「没什么问题」。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `agent/model_manager.py` | 基准优先级加 provider 快照；复用分支返回基准；`_switch_model` 记录 `_endpoint_snapshot`；`_list_models` 渲染委托给 `agent/ui/model_list.py` |
| `agent/serve/engine/model_switch.py` | 切换后记录 `_endpoint_snapshot`（与 REPL 同口径） |
| `agent/ui/model_list.py` | 新增：内置清单的终端渲染（从 `model_manager` 拆出，控 900 行上限） |
| `tests/llm/test_model_manager_extra.py` | 新增 2 条红→绿用例；修正「复用返回基准」口径 |
| `docs/log/CHANGELOG.md` | Unreleased 修复条目 |
| `docs/architecture/12-配置系统.md` | 补「比较基准必须是运行中 provider 的配置快照」 |

## 7. 经验总结

- **同一个 404 症状可能有多个独立根因**。这次和 2026-11-03 那次症状一字不差，
  但上次修的是「判据短路」，这次是「基准取错」。定位时必须看**这次**的 cfg 写法与
  代码落点，不能因为「上次修过」就跳过取证。
- **"基准 = 运行中状态" 这类约定必须跟着对象走**（provider 记 `_endpoint_snapshot`），
  而不是指望每个调用方都记得传 `baseline` / 存快照。桌面壳存了、REPL 没存，
  于是缺陷只出现在一边——这类「多调用方共用一个函数」的约定要在函数 docstring 里写死。
- 遇到「模型不存在」类报错，**先看日志里的 URL**：域名对不对，能一句话分开
  「模型名写错」和「请求发错地方」。
- 未修项留档（均已于 2026-12-08 续修）：启动时模型名不在任何清单里的静默兜底（已改为告警）、
  `/models` 添加的模型若正是当前模型应 force 重建（已实现）。
