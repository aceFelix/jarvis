# 安装器：Chromium 下载卡死无降级 + 日志框过小（2026-12-06）

> 模块：`packaging/installer/bootstrap.ps1` + `jarvis-setup.iss.in`
> 版本：2.6.14 实测反馈；2.6.15 修复。

## 1. 现象

- Chromium 阶段卡 10 分钟以上，日志停在 `playwright install (attempt 1/2)`；
- 明明写了 npmmirror 回退，却一直不触发；
- 依赖页日志框只有固定 170px，下方大片空白。

## 2. 根因

- 回退逻辑在“本次 playwright 进程返回之后”才执行；但下载卡在 socket 读时进程
  永不返回，回退永远到不了；
- `PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT` 只覆盖连接阶段，不覆盖卡住的读；
- `Invoke-Native` 本身没有整体超时（只做重试）；
- Memo 高度固定 170，没有利用页面剩余空间。

## 3. 修复

- 新增 `Invoke-NativeTimed`：`Start-Process + WaitForExit(ms)`，到时
  `taskkill /PID <pid> /T /F` 杀掉整棵进程树；
- Chromium 每次尝试硬超时 **180s**：官方 CDN 1 次 → npmmirror 1 次 →
  仍失败标记 `playwright_error` 并继续安装；
- `PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT` 缩短到 30s（辅助）；
- 日志 Memo 高度改为 `CustomPage.SurfaceHeight - Top - 8`，填满页面剩余空间
  （最小 170）。

## 4. 验证

- PowerShell 语法检查 0 错误；契约测试新增硬超时/自适应高度断言；
- 实机复测：Chromium 阶段最多约 6 分钟后必出结果（就绪/跳过），日志框应占满下方区域。

## 5. 涉及文件

| 文件 | 改动 |
|---|---|
| `packaging/installer/bootstrap.ps1` | Invoke-NativeTimed、Chromium 硬超时与降级 |
| `packaging/installer/jarvis-setup.iss.in` | Memo 高度自适应 |
| `tests/test_installer_iss_contract.py` | 新增断言 |
