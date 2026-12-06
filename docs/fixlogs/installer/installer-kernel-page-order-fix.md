# 安装器：2.6.19 浏览器内核页不显示（2026-12-06）

> 模块：`packaging/installer/jarvis-setup.iss.in`
> 版本：2.6.19 实测反馈；2.6.20 修复。

## 1. 现象

2.6.19 勾选「浏览器自动化」后，任务页点“下一步”直接进入“正在安装运行环境”，
看不到「浏览器内核」选择页。

## 2. 根因

Inno Setup 的 `CreateCustomPage(AfterID, ...)` 会把新页插入到 `AfterID` 之后；
两个页面都用 `wpSelectTasks` 作为 AfterID 时，**后创建的依赖页被插到了内核页前面**：

```
wpSelectTasks → 依赖页（后创建） → 内核页（先创建）
```

于是“下一步”先到依赖页并开始安装，内核页永远轮不到。

## 3. 修复

- 先创建 `KernelPage`（AfterID=`wpSelectTasks`）；
- 再创建 `CustomPage` 时 AfterID 改为 `KernelPage.ID`，顺序固定为：
  `wpSelectTasks → 内核页 → 依赖页`；
- 未勾选浏览器自动化时内核页被 `ShouldSkipPage` 跳过，依赖页仍紧随其后；
- 契约测试新增断言：依赖页不得再用 `wpSelectTasks` 作为 AfterID。

## 4. 验证

- ISCC 编译通过；生成脚本中确认 `CreateCustomPage(KernelPage.ID, ...)`；
- 实机复测：勾选浏览器自动化 → 下一步 → 应出现「浏览器内核」五选一，
  再点下一步才进入依赖安装。

## 5. 涉及文件

| 文件 | 改动 |
|---|---|
| `packaging/installer/jarvis-setup.iss.in` | 依赖页 AfterID 改为 KernelPage.ID |
| `packaging/installer/components.json` | 浏览器任务文案改为“下一步可选内核” |
| `tests/test_installer_iss_contract.py` | 新增页面顺序断言 |
