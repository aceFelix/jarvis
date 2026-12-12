# 升级失败清理误删安装目录与 Python 下载回退修复

## 1. 问题现象

用户在旧版 `2.7.2` 升级失败后再次运行 `2.9.14` 安装器，安装器没有显示“Reusing existing runtime”，而是重新执行：

```text
Installing private Python 3.13
uv python install ...
```

随后出现：

```text
uv managed Python failed, switching to direct archive extraction
error: Failed to create Python minor version link directory
cause: 无法遍历路径，因为它包含不受信任的装入点。 (os error 448)
```

镜像返回 404、GitHub 返回 502，最终安装失败。

## 2. 排查过程

1. 检查 `D:\JARVIS\Jarvis`，确认安装目录和 `runtime` 已不存在，只剩 `D:\JARVIS`。
2. 读取 `~/.jarvis/logs/resident.log` 与安装器的 `bootstrap.log`，确认新安装器走的是全新安装路径。
3. 读取 `jarvis-setup.iss.in::DeinitializeSetup`，确认安装未完成时会调用 `ScheduleCleanup(AppDir)`；该逻辑没有区分“升级失败”和“首次安装失败”。
4. 读取 `bootstrap.ps1::Install-PythonArchive`，确认 Python 归档只尝试南京镜像与 GitHub；镜像 404、GitHub 502 时没有代理回退，也没有重试。
5. 单独在 `D:\JARVIS\uv-probe` 运行 `uv python install 3.13`，可以成功；说明机器和 D 盘不是永久损坏，失败与旧安装器清理/目录状态或临时网络有关。
6. 实测 `ghproxy.net` 代理地址返回 200，可作为第三个下载源。
7. 2.9.15 实机仍停在“正在启动…”：检查发现 `D:\JARVIS\Jarvis` 不存在，依赖页 `ExtractBootstrapPayload()` 向不存在的目录 `CopyFile`，返回值被忽略，随后启动不存在的 `bootstrap.ps1`，安装器永远等不到 `install.status`。
8. 2.9.16 仍无日志：对安装后的 `bootstrap.ps1` 做 PowerShell 语法解析，确认 `$urls = @(...)` 数组中间夹注释导致脚本启动即退出；安装器因此只知道“启动了脚本”，却收不到任何状态。

## 3. 根因分析

- 旧安装器失败时会把“已有安装目录”当成首次安装的残骸清理，导致 runtime 被删除；
- 下一次安装只能重新下载 Python；此时 `uv` 创建链接目录遇到 `os error 448`，回退归档下载又因单一镜像 404 和 GitHub 502 失败；
- 清理逻辑没有保护 `install.json` 所代表的已有安装；
- 依赖页早于 `[Files]` 执行，但 `ExtractBootstrapPayload()` 没有先创建 `{app}`，复制失败也没有抛出异常；
- `bootstrap.ps1` 的 PowerShell 数组中间夹注释，Windows PowerShell 5.1 解析失败，脚本启动即退出。

## 4. 修复方案

- `DeinitializeSetup` 检测已有 `install.json` 时，失败/取消不再清理安装目录；
- 只有没有 `install.json` 的首次安装残骸才走异步清理；
- Python 归档下载新增 `ghproxy.net` 代理源；
- 依赖页启动前 `ForceDirectories(AppDir)`，每个 `CopyFile` 失败都抛出明确异常，不再让界面永久停在“正在启动…”；
- 将 PowerShell 数组内的注释移到数组外，并用 `[scriptblock]::Create` 做语法回归检查；
- 下载循环改为最多 2 轮重试，每次请求 120 秒超时；
- 错误文案改为 `all mirrors unreachable`，避免误报为单一网络问题；
- 增加安装器契约测试，锁定“失败升级不删已有安装”和“代理/重试回退”。

## 5. 验证结果

- 安装器契约测试：22 passed；
- PowerShell 语法解析：`PARSE_OK`；
- Inno 安装器编译成功；
- 复现路径已确认：缺失 `{app}` 时旧代码向不存在的目录 `CopyFile`，安装器停在“正在启动…”；新代码先 `ForceDirectories` 并在复制失败时弹窗退出；
- 数组注释语法已修复，脚本不会再启动即退出。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `packaging/installer/jarvis-setup.iss.in` | 失败升级不清理已有安装；依赖页先建目录并检查复制 |
| `packaging/installer/bootstrap.ps1` | Python 归档增加 ghproxy 与重试；修复数组内注释导致的 PowerShell 语法错误 |
| `tests/test_installer_iss_contract.py` | 清理保护与下载回退契约 |
| `docs/fixlogs/installer-upgrade-failure-data-loss-fix.md` | 本复盘 |

## 7. 经验总结

- 安装失败的清理必须区分“首次安装残骸”和“已有安装升级失败”；
- 升级失败的第一原则是保留可回退的旧版本，而不是把安装目录清空；
- Python 下载不能只依赖一个镜像；代理源与重试是安装器的基本可用性要求；
- 单机 `uv` 探针成功可快速区分“路径永久损坏”和“安装器状态/网络问题”。
