# 安装器：勾选托盘后没有常驻托盘（2026-12-05）

> 模块：`packaging/installer/`（bootstrap.ps1 + enable_resident.py）
> 版本：2.6.13 实机反馈；2.6.14 修复。

## 1. 现象

安装时勾选「常驻托盘」，装完用桌面/开始菜单的 JARVIS 快捷方式启动，只有终端窗口，
**系统托盘没有 JARVIS 图标**。

## 2. 根因

- 安装器只做了两件事：安装 `resident` extra、创建 `pythonw -m agent.resident.launcher`
  快捷方式；
- 但托盘总开关在 `~/.jarvis/settings.toml`：`[resident] enabled` 默认是 `false`；
- 启动器按设计“开关关着只开终端、不拉托盘”（零副作用），所以托盘不会出现。

## 3. 修复

- 新增 `packaging/installer/enable_resident.py`：只改 `[resident]` 段的 `enabled` 一项，
  保留其余内容与顺序；已为 `true` 时幂等不写；
- `bootstrap.ps1`：当 extras 含 `resident` 时，用 venv python 执行该脚本；
  失败只告警不阻断安装；
- 安装器将脚本随 `bootstrap.ps1` 一起复制到安装目录并纳入 `[Files]`；
- 桌面图标任务说明补注：Windows 自动排列会放入首个空位（无法由安装器追加到末尾）。

## 4. 验证

- `tests/test_enable_resident.py` 4 例：新建段、false→true、缺键插入、JARVIS_HOME；
- 契约测试新增：安装器必须携带并调用 `enable_resident.py`；
- 实机复测：装 2.6.14 → 启动 JARVIS Launcher → 托盘应出现 JARVIS。

## 5. 涉及文件

| 文件 | 改动 |
|---|---|
| `packaging/installer/enable_resident.py` | 新增 settings 安全改写脚本 |
| `packaging/installer/bootstrap.ps1` | resident extra 时调用脚本 |
| `packaging/installer/jarvis-setup.iss.in` | 携带脚本 + 状态文案 |
| `tests/test_enable_resident.py` / `tests/test_installer_iss_contract.py` | 新增测试 |
