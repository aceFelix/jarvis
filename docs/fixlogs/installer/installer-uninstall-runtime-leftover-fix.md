# 安装器：卸载后运行时残留（2026-12-06）

> 模块：`packaging/installer/jarvis-setup.iss.in`
> 版本：2.6.15 实测反馈；2.6.16 修复。

## 1. 现象

卸载完成后，`<安装目录>\runtime`（私有 Python + venv + Chromium）仍然存在；
手动删除才发现几十万个小文件。

## 2. 根因

- `[UninstallDelete]` 里虽有 `{app}\runtime`，但 Inno 的删除是**单遍同步**：
  遇到被占用的 `python.exe`（托盘/启动器仍在跑）或超长路径时会中止该子项，
  且不报错、不回滚；
- 卸载前没有结束占用运行时的进程；
- 没有卸载后的兜底清理。

## 3. 修复

- `KillRuntimeProcesses()`：卸载开始时用 WMI 查 `ExecutablePath` 位于
  `*\Jarvis\runtime\*` 的进程并强杀，释放 venv 文件锁；
- `SchedulePurge(Dir)`：卸载完成后延迟 5 秒，用
  `robocopy 空目录 /MIR`（能处理长路径与深层目录）+ `rmdir /s /q` 强制清空；
  依次清理 `{app}\runtime`、`{app}`、旧版 `%LOCALAPPDATA%\Jarvis\runtime`
  与 `uv-cache`；
- 原 `[UninstallDelete]` 保留，正常情况仍走 Inno 原生删除；两者叠加保证不残留。

## 4. 验证

- ISCC 编译通过；契约测试新增：卸载必须调用 KillRuntimeProcesses + SchedulePurge；
- 实机复测：卸载后 `<安装目录>` 与 `%LOCALAPPDATA%\Jarvis\runtime` 均应消失（后台约 5 秒后完成）。

## 5. 涉及文件

| 文件 | 改动 |
|---|---|
| `packaging/installer/jarvis-setup.iss.in` | KillRuntimeProcesses、SchedulePurge、usPostUninstall 清尾 |
| `tests/test_installer_iss_contract.py` | 新增卸载清理断言 |
