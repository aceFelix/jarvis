# 安装器：双击即崩（expand the "app" constant before it was initialized，2026-12-05）

> 模块：`packaging/installer/jarvis-setup.iss.in`
> 版本：2.6.6 首版安装器（GitHub Release 资产）实机双击触发；2.6.7 修复。

## 1. 问题现象

用户从 GitHub Releases 下载 `Jarvis-Setup-2.6.6.exe`（sha256 `e3a09c20…`），双击后立即弹错：

```
Runtime error (at 35:61):
内部错误: An attempt was made to expand the "app" constant
before it was initialized.
```

向导界面完全没有出现（连语言选择页都没到）。

## 2. 排查过程

1. 对照 Inno 事件顺序：`InitializeSetup()` 在**向导常量初始化之前**执行，
   此阶段 `ExpandConstant('{app}')` 不可用；
2. 查 2.6.6 模板：为支持“原地升级”，在 `InitializeSetup()` 里用
   `FileExists(ExpandConstant('{app}') + '\install.json')` 判断 `IsUpgrade`；
3. 结论：崩溃点是**常量展开时机**，与网络/系统环境无关，必现。

## 3. 根因

`InitializeSetup()` 只允许做极早期判断，不能访问 `{app}`、`{tmp}` 等由安装向导
初始化的常量；`IsUpgrade` 的计算被放错了生命周期。

## 4. 修复方案

- 删除 `InitializeSetup()`；
- 把 `IsUpgrade := FileExists(AddBackslash(ExpandConstant('{app}')) + 'install.json')`
  移到 `InitializeWizard()` 开头（此时 `{app}` 已可用，且早于目录校验/依赖页）；
- 其余逻辑不变：`ValidateDir` 仍按 `install.json` 放行原地升级，
  `WriteBootstrapArgs` 仍按 `IsUpgrade` 追加 `-Upgrade`。

## 5. 验证

- 2.6.6 修复版与 2.6.7 均本地 ISCC 编译通过（无警告）；
- 静态核对：模板中已无 `InitializeSetup`，`{app}` 仅在 Wizard 初始化后使用；
- 实机双击复测待用户确认（修复版发 2.6.7）。

## 6. 涉及文件

| 文件 | 改动 |
|---|---|
| `packaging/installer/jarvis-setup.iss.in` | 移除 `InitializeSetup`，`IsUpgrade` 改在 `InitializeWizard` 计算 |

## 7. 经验总结

- Inno 的常量有生命周期：`{app}`/`{tmp}` 不能在 `InitializeSetup` 使用；
  需要安装目录信息的判断一律放 `InitializeWizard` 或更晚的事件。
- 发布前“编译通过”不等于“双击通过”：安装器至少要做一次**真实启动冒烟**
  （打开第一页即可），这类初始化错误窗口期只有一次点击。
