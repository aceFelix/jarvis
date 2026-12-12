# 安装器 userprofile 常量错误与 VPN 下载提示

## 1. 问题现象

用户安装 `2.9.17` 完成后，安装器连续弹出两个运行时错误：

```text
Runtime error (at 100:299):
内部错误: Unknown constant "userprofile"
```

```text
Runtime error (at 99:125):
内部错误: Unknown constant "userprofile"
```

此时 JARVIS 核心文件已经安装完成，`jarvis` 可以正常启动和使用；错误发生在安装后的托盘恢复阶段。

## 2. 根因

`2.9.13` 为“升级后重启托盘”增加了：

- `ResidentWasRunning` 检查 `~/.jarvis/resident.lock`；
- `StartResident` 以用户目录为工作目录启动托盘。

两处使用了 Inno Setup 的 `{userprofile}` 写法。但 Inno Setup **没有这个常量**：它能在编译期作为普通字符串通过，运行时展开才报 `Unknown constant`。项目早期安装器规划文档也记录过同类问题，正确写法是环境变量常量 `{%USERPROFILE%}`。

## 3. 修复

- 两处 `{userprofile}` 全部改为 `{%USERPROFILE%}`；
- 安装器契约测试新增断言：必须包含 `{%USERPROFILE%}`，且不得再出现 `{userprofile}`；
- 安装文档补充 VPN/代理下载提示。

## 4. VPN 提示

安装器会从 PyPI 下载大量依赖。VPN 或代理如果绕到慢速海外节点，会让 `uv pip install` 长时间停在 45%。已在以下文档补充说明：

- `docs/guide/installation.md`
- `README.md`
- `README.zh-CN.md`

提示内容：

- 进度停在 45% 时先看 `uv.log` 和 `uv-cache` 是否增长；
- 增长说明仍在下载，不是卡死；
- 建议关闭 VPN 或换更快节点；
- 可设置 `UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple` 后重新安装。

## 5. 验证

- 安装器模板契约测试；
- Inno 安装器编译；
- 全量发布契约测试。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `packaging/installer/jarvis-setup.iss.in` | `{userprofile}` 改为 `{%USERPROFILE%}` |
| `tests/test_installer_iss_contract.py` | 锁定正确常量 |
| `docs/guide/installation.md` | 增加 VPN/代理提示 |
| `README.md` / `README.zh-CN.md` | 增加下载提示 |
| `docs/fixlogs/installer-userprofile-vpn-note-fix.md` | 本复盘 |

## 7. 经验

- Inno Setup 编译通过不代表常量在运行时可展开，涉及路径常量必须做安装器契约断言；
- 安装成功后的托盘恢复属于“增强步骤”，不能让它影响核心安装完成状态；
- 国内网络下 PyPI 下载慢与安装器卡死要区分：日志/缓存增长就是仍在下载。
