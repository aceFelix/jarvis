# 升级目标版本回退与交互向导修复

## 1. 问题现象

用户在 `2.9.12` 执行 `jarvis --update`：

```text
发现新版本 2.9.13（当前 2.9.12），开始升级…
新版 2.7.2 已通过GitCode下载并完成 sha256 校验，升级安装器已启动。
```

随后启动的是 `2.7.2` 安装器，并在依赖页失败：

```text
安装失败：ERROR: uv pip install (mirror) failed after 1 attempts
```

同时用户反馈升级安装器仍要求勾选组件、点击“下一步”。

## 2. 排查过程

1. 对照 `agent/update.py::run_upgrade()` 与 `run_installer_upgrade()`，确认前者没有把已经解析出的 `latest` 传给后者。
2. `run_installer_upgrade()` 因参数为空再次调用 `latest_version()`；第二次查询从 GitCode 返回旧版本 `2.7.2`，覆盖了第一次已经确认的 `2.9.13`。
3. 读取 `agent/commands/handlers/update_commands.py`，确认 `/update` 与 `jarvis --update` 两条入口都调用 `run_upgrade()`，但都没有传 `latest`。
4. 读取 `_spawn_deferred_installer()`，确认升级器未传 `/SILENT`，所以进入交互向导，出现组件勾选与“下一步”。
5. 读取安装器模板，确认静默模式已在 `CurPageChanged` 跳过自定义依赖页，并由 `PrepareToInstall` 同步执行依赖安装，具备无交互升级条件。

## 3. 根因分析

- 版本回退根因：升级链路重复查询最新版本，且没有锁定调用方已经解析出的目标版本；
- 交互向导根因：升级器启动参数缺少 `/SILENT`；此前不敢加是因为静默模式会误触发自定义依赖页，该问题已在安装器模板中修复。

## 4. 修复方案

- `run_upgrade()` 新增 `latest` 参数，并原样传给 `run_installer_upgrade()`；
- `/update` 与 `jarvis --update` 都把已解析版本传入，避免二次查询；
- 升级器使用 `/SILENT`，跳过组件勾选与“下一步”，保留 Inno 安装进度窗口；
- 不使用 `/SUPPRESSMSGBOXES` 与 `CREATE_NO_WINDOW`，安装错误仍可见；
- 增加显式版本不回退、静默参数与入口传参契约测试。

## 5. 验证结果

- 升级链路定向测试：43 passed；
- 本地全量回归：5835 passed，3 skipped，4 warnings；
- Markdown 链接检查：304 个文件、1224 条本地链接、0 dead links；
- 显式版本测试确认：传入 `2.9.13` 时不会再次查询并回退到 `2.7.2`；
- 安装器启动参数测试确认包含 `/SILENT`，不含 `/SUPPRESSMSGBOXES` 与 `CREATE_NO_WINDOW`。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `agent/update.py` | 锁定升级目标版本，使用 `/SILENT` 启动安装器 |
| `agent/commands/handlers/update_commands.py` | 两条升级入口传递已解析版本并更新提示 |
| `tests/core/test_update_installer_channel.py` | 版本不回退与静默参数契约 |
| `tests/test_cli_update.py` | CLI 入口传参与静默启动契约 |
| `docs/fixlogs/update-target-version-silent-fix.md` | 本复盘 |

## 7. 经验总结

- 一次升级链路只能有一个版本真源；调用方已解析的值必须显式传递，不能让下游再次查询；
- “发现新版本”与“实际下载版本”必须分别校验，二者不一致就是升级链路缺陷；
- 静默升级不等于隐藏进度：使用 `/SILENT` 保留进度窗口，不能用 `/VERYSILENT` 或 `CREATE_NO_WINDOW`；
- 交互向导与自动升级是两种不同产品语义，自动升级不应要求用户重新选择组件。
