# 安装器：桌面图标仍显示旧图标（2026-12-06）

> 模块：`packaging/installer/jarvis-setup.iss.in`
> 版本：2.6.17 实测反馈；2.6.18 修复。

## 1. 现象

图标文件已替换（`<安装目录>\jarvis.ico` 为新图），但桌面/开始菜单快捷方式仍显示旧图标。

## 2. 根因

快捷方式的 `IconFilename` 路径没变（`{app}\jarvis.ico`），Windows 资源管理器按
“路径 + 索引”缓存图标位图；文件内容变了但路径不变时，外壳继续显示旧缓存。

## 3. 修复

- 安装器 `ssPostInstall` 调用 `RefreshIconCache()`：
  - `SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, 0, 0)` 让外壳重新读取图标；
  - 再执行 `ie4uinit.exe -show`（Win10 图标缓存重建），两招叠加；
- 手动应急：`ie4uinit.exe -show`，必要时重启资源管理器。

## 4. 验证

- ISCC 编译通过；契约测试断言 `SHChangeNotify` / `ie4uinit.exe` 存在；
- 实机复测：装 2.6.18 后桌面图标应刷为新图（若仍有缓存，注销一次）。

## 5. 涉及文件

| 文件 | 改动 |
|---|---|
| `packaging/installer/jarvis-setup.iss.in` | SHChangeNotify + ie4uinit 刷新图标缓存 |
| `tests/test_installer_iss_contract.py` | 新增断言 |
