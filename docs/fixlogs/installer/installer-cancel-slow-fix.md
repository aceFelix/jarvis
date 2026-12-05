# 安装器：取消卡顿（窗口等清理完才能关，2026-12-05）

> 模块：`packaging/installer/jarvis-setup.iss.in`
> 版本：2.6.12 实测反馈；2.6.13 修复。

## 1. 现象

点击“取消”后窗口卡住，必须等安装目录被全部删除才能关闭；venv 几万个小文件时尤其明显。

## 2. 根因

- `DeinitializeSetup()` 里用 `DelTree(AppDir, True, True, True)` **同步**删目录，
  该函数运行在 UI 线程，删除完成前窗口无法响应；
- `StopBootstrap()` 的 `taskkill` 用 `ewWaitUntilTerminated`，还要额外等进程树退出。

## 3. 修复

- 新增 `ScheduleCleanup(Dir)`：安装器退出时用 `Exec(..., ewNoWait)` 启动延迟 4 秒的
  后台 `cmd`：`ping` 等待 → 若目录内没有 `install.json`（安装未完成）则
  `rmdir /s /q`；安装已完成则不动，避免竞态误删新安装；
- `DeinitializeSetup` 不再同步删除，改为对安装目录、旧版 `%LOCALAPPDATA%\Jarvis\runtime`
  与 `uv-cache` 各安排一次后台清理；
- `taskkill /PID ... /T /F` 改为 `ewNoWait`，取消动作立即返回。

## 4. 验证

- ISCC 编译通过；契约测试新增“取消必须异步清理、不得同步 DelTree”；
- 实机取消耗时待用户复测（预期：点取消 → 确认 → 窗口立刻关，后台 4 秒后清理）。

## 5. 涉及文件

| 文件 | 改动 |
|---|---|
| `packaging/installer/jarvis-setup.iss.in` | ScheduleCleanup、DeinitializeSetup 异步化、taskkill 不等待 |
| `tests/test_installer_iss_contract.py` | 新增取消异步清理断言 |
