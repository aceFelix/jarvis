# 常驻托盘热键冲突修复

## 1. 问题现象

用户按 `Ctrl+Alt+J` 无法拉起 JARVIS 常驻托盘。检查开始菜单快捷方式：

```text
JARVIS Tray.lnk 存在
Target = D:\JARVIS\Jarvis\runtime\venv\Scripts\pythonw.exe
Args   = -m agent.resident
Hotkey = Alt+Ctrl+J
```

但系统没有 resident 进程和有效 `resident.lock`。用户手动把快捷键改为 `Ctrl+Shift+J` 后恢复正常。

## 2. 根因

`Ctrl+Alt+J` 被本机其他程序占用，Windows 无法再把该全局热键绑定到 `JARVIS Tray.lnk`。快捷方式本身没有损坏，target/args 都正确。

## 3. 修复

- 安装器 `[Icons]` 的 JARVIS Tray 热键改为 `ctrl+shift+j`；
- `enable_resident.py` 创建/刷新的快捷方式改为 `CTRL+SHIFT+J`；
- 用户指南与架构文档同步新热键；
- 契约测试改为锁定新默认值，防止回退。

历史版本 CHANGELOG 中 `Ctrl+Alt+J` 的记录保留，作为当时发布事实，不回写历史。

## 4. 验证

- `tests/test_enable_resident.py` 校验脚本包含 `CTRL+SHIFT+J`；
- `tests/test_installer_iss_contract.py` 校验安装器模板使用 `ctrl+shift+j`；
- 用户已实机确认 `Ctrl+Shift+J` 可以拉起托盘。

## 5. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `packaging/installer/jarvis-setup.iss.in` | 默认热键改为 `ctrl+shift+j` |
| `packaging/installer/enable_resident.py` | 快捷方式描述与 Hotkey 改为新组合 |
| `tests/test_enable_resident.py` | 锁定新热键 |
| `tests/test_installer_iss_contract.py` | 锁定安装器新热键 |
| `USER_GUIDE.md` / `docs/architecture/08-Daemon模式.md` | 文档同步 |
| `docs/log/CHANGELOG.md` | 记录 Unreleased 修复 |

## 6. 经验

- 快捷方式存在、target 正确但热键无效时，优先检查全局热键冲突；
- 修改默认热键必须同步安装器与自动刷新脚本，否则下次升级会把用户的手工修复覆盖回冲突组合；
- 热键问题不要先怀疑常驻进程或 Qt，先验证 `.lnk` 的 Hotkey 与 target 是两条独立链路。
