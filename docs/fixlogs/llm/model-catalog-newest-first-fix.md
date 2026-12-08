# /models 模型名下拉只剩老模型（厂商按 created 升序返回 + 截断）

- 日期：2026-12-08
- 影响版本：在线模型目录上线起（`_vendor_catalog_options` 一直是「不排序 + `[:5]`」）
- 类型：功能缺陷（模型目录排序）
- 严重度：中——用户看到的全是老模型，会认定「拉取坏了」

## 1. 问题现象

用户在 `/models → 添加其他模型` 选阶跃星辰后，「模型名」下拉里全是老模型：

> 阶跃星辰模型拉取的不对啊，我记得最新的模型是 step5，你这都是些老模型

下拉里出现的是 `step-1o-turbo-vision` / `step-audio-2` 一类老音频模型，最新的 `step-5` 不在列表里。

## 2. 排查过程

### 2.1 直接看厂商原始响应

`GET https://api.stepfun.com/v1/models` 实测：

- 返回 **39 个模型**，无分页字段；
- 每项都带 `created`，**按 `created` 升序排列（最老在前）**；
- `step-5` 排在**第 39 位**（最后）。

### 2.2 对照代码落点

`agent/model_manager.py::_vendor_catalog_options`：

- 调用 `model_catalog.fetch_with_reason(...)` 时**没有传 `newest_first`**，拿到什么顺序就用什么顺序；
- 拿到之后直接 `[:5]` 截断。

两条叠加：升序返回 + 取前 5 = 必然只剩最老的 5 个。与用户截图一致。

### 2.3 排除其它可能

- 不是 key/权限问题：39 个模型都返回了；
- 不是 `model_catalog` 解析丢数据：数量对得上；
- 不是厂商分页：响应里没有分页字段，一次返回全量。

## 3. 根因分析

厂商返回顺序**没有任何「新→旧」的保证**。实现假设了「响应本来就是新→旧」，于是在排序之前就截断，把顺序问题放大成「只剩老模型」。DashScope 等厂商恰好近似新→旧，所以问题只在部分厂商暴露。

## 4. 修复方案

口径由用户逐项拍板：**按 `created` 降序**、**选项上限 5 → 20**、**`/init` 首启一起改**。

- `agent/model_manager.py::_vendor_catalog_options`：拉取时传 `newest_first=True`，截断改为 `[:20]`；
- `agent/config/onboarding.py`：首启的在线目录同样传 `newest_first=True`（它不截断，但原先老模型排在最前）；
- `agent/llm/model_catalog.py`：`newest_first` 参数已存在，无需改动。

排序放在截断**之前**——这是本次修复的核心，顺序不能反。

未引入临时方案。

## 5. 验证结果

- 回归用例：`tests/llm/test_model_manager_extra.py`（用真实 StepFun 顺序的 fixture 钉住「升序输入也必须新→旧」）、
  `tests/config/test_onboarding.py`（首启目录同样降序）；
- 全量回归通过；用户确认「行就这样吧」，之后未再复现该现象。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `agent/model_manager.py` | `_vendor_catalog_options` 传 `newest_first=True`，上限 5 → 20 |
| `agent/config/onboarding.py` | 首启在线目录 `newest_first=True` |
| `tests/llm/test_model_manager_extra.py` | 新增真实顺序 fixture 的回归用例 |
| `tests/config/test_onboarding.py` | 首启排序用例 |
| `docs/log/CHANGELOG.md` | Unreleased 修复条目 |

## 7. 经验总结

- **外部 API 的返回顺序不可信**：任何「取前 N 个」的逻辑，必须先按确定字段排序再截断。
- 排查这类「数据不对」的问题，**先看原始响应**（顺序、数量、字段），再看代码——顺序问题在代码里看不出来。
- 同一份目录逻辑有两个消费点（`/models` 表单、`/init` 首启），改口径时要一起改，否则只修好一半。
