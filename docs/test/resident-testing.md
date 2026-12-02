# 常驻托盘形态 · 手动走查清单（v2.7）

> 适用范围：`agent/resident/`（托盘 + 语音 + 粒子 + 播报 + 启动器 + 快捷方式）。
> 自动测试覆盖：`tests/resident/`、`tests/talk/`、`tests/voice/`；本清单补人工项。
> 判据统一看：托盘 tooltip / 气泡 / 屏幕效果 / `~/.jarvis/logs/resident.log`。

## 0. 环境准备

```powershell
cd <jarvis 仓库根>
.\.venv\Scripts\pip.exe install -e ".[resident]"     # 或已装 PySide6
# settings.toml 的 [resident] 至少有：
#   enabled = true
.\.venv\Scripts\python.exe -m agent.resident          # 或 jarvis --resident
```

- [ ] 装好 extras `resident`（PySide6）；
- [ ] `[resident] enabled = true`；
- [ ] 桌面快捷方式已安装（`jarvis --install-shortcut`，可选）。

## A. 启动与外壳

| # | 操作 | 预期 | 判据 |
|---|---|---|---|
| R-01 | 启动托盘；再启动第二个 | 第二个提示「已有常驻实例在运行（PID x）」并退出 | 终端输出 + `resident.log` WARNING |
| R-02 | 查看日志 | `~/.jarvis/logs/resident.log` 有启动、主题、MCP、播报启动记录 | 文件内容 |
| R-03 | 右键 → 退出 | 进程干净结束，托盘消失，锁文件删除 | `~/.jarvis/resident.lock` 不存在 |

## B. 托盘菜单

| # | 操作 | 预期 |
|---|---|---|
| R-04 | 右键托盘 | 深色 HUD 菜单：顶部状态行「● JARVIS · 待命」+ 两项语音 + 打开日志 + 退出 |
| R-05 | 点 Jarvis voice，再点 Friday talk | 先停旧再起新；勾选态只保留当前模式；状态行跟着变 |
| R-06 | 打开发言日志 | 系统默认程序打开 `resident.log` |

## C. 气泡

| # | 操作 | 预期 |
|---|---|---|
| R-07 | 启动托盘 | 气泡贴在**托盘图标正上方**（小尾巴指向图标），不是屏幕正中 |
| R-08 | 等 6 秒 / 点气泡 | 自动淡出 / 点击立即关闭 |
| R-09 | 触发一条提醒（见 R-22） | 气泡标题为「贾维斯」，内容为提醒文本 |

## D. Jarvis voice（半双工）

| # | 操作 | 预期 |
|---|---|---|
| R-10 | 菜单 → Jarvis voice；喊「贾维斯」 | 进入聆听，能正常问答；粒子随说话波动 |
| R-11 | 说「退下」 | 告别后进入待机（tooltip「待机（喊「贾维斯」唤醒）」）；3 秒后粒子隐藏 |
| R-12 | 终端另开 `jarvis` 跑 `/voice`，再点托盘 Jarvis voice | 提示麦克风被占用（PID），回 idle |

## E. Friday talk（全双工 + 待机唤醒）

| # | 操作 | 预期 |
|---|---|---|
| R-13 | 菜单 → Friday talk | 直接说话即可对话（全双工）；粒子为**荧光绿** |
| R-14 | 说「退下」 | 告别后托盘状态变「星期五 · 待机（喊「星期五」唤醒）」；粒子 3 秒后隐藏 |
| R-15 | 喊「星期五」 | 约 2~3 秒后重连，可继续对话；粒子重新出现 |
| R-16 | 让星期五说一段长回复 | 粒子随播报电平波动（不是只有麦风波动） |
| R-17 | 待机时右键 → 退出 | 待机循环被打断，进程干净退出 |

## F. 反应炉粒子

| # | 操作 | 预期 |
|---|---|---|
| R-18 | Jarvis voice 下观察 | 屏幕中央蓝色三层粒子 + 中心核；说话时明显外扩并有声波环 |
| R-19 | Friday talk 下观察 | 同上但为荧光绿 |
| R-20 | 粒子显示时点下层软件 | **点击穿透**，鼠标操作正常 |
| R-21 | 待机 3 秒后看任务管理器 | 粒子窗口隐藏，CPU ≈ 0%（隐藏即停表） |
| R-22 | 连续对话 10 分钟 | CPU 说话时 < 5%，无内存持续增长 |

## G. 主动播报与语音拦截

| # | 操作 | 预期 |
|---|---|---|
| R-23 | 托盘 Jarvis voice 里说「两分钟后提醒我喝水」，然后说「退下」 | 到点：**气泡 + 贾维斯音色（CosyVoice）** 朗读「先生，提醒您：喝水」 |
| R-24 | 语音会话进行中到点的提醒 | 只弹气泡，不朗读（busy_probe 不抢麦） |
| R-25 | 终端 REPL 里让模型「用 powershell System.Speech 念一句话」 | 被 Bash 拦截：拒绝并提示改用 ScheduleReminder（日志有拒绝原因） |

## H. 启动器与快捷方式

| # | 操作 | 预期 |
|---|---|---|
| R-26 | 双击桌面 JARVIS 图标 | 深色 HUD 选择框，列出本机终端（cmd / PowerShell / Git Bash / pwsh / wt） |
| R-27 | 选 Git Bash 启动 | 终端在 `[resident] default_workdir`（空则全局 workdir）打开并自动跑 `jarvis` |
| R-28 | 关掉终端窗口 | 托盘仍在，播报正常 |
| R-29 | 再次双击快捷方式 | 不产生第二个托盘进程（单实例） |
| R-30 | workdir 含中文/空格 | 三种终端都能正确进入目录 |

## I. CLI 入口

| # | 命令 | 预期 |
|---|---|---|
| R-31 | `jarvis --resident` | 等价 `python -m agent.resident`（单实例守卫照常） |
| R-32 | `jarvis --launcher` | 弹出 HUD 终端选择框 |
| R-33 | `jarvis --install-shortcut` / `--uninstall-shortcut` | 创建/删除桌面 `JARVIS.lnk` |
| R-34 | `jarvis --version` / `--help` | 正常输出，help 含 4 个新参数 |

## J. MCP 与能力完整性

| # | 操作 | 预期 |
|---|---|---|
| R-35 | 启动托盘看日志 | `MCP: x/y server 已连接` 或 `MCP 未配置 server，跳过`（按配置） |
| R-36 | 托盘语音里让贾维斯用 MCP 工具（先 ToolSearch） | 能找到并调用 `mcp__*` 工具（跨循环代理生效） |
| R-37 | 托盘语音里问「现在几点」等 | 内置工具、harness、LoadSkill 与终端同源可用 |

## K. wake_on_start

| # | 操作 | 预期 |
|---|---|---|
| R-38 | `[resident] wake_on_start = true` 后重启托盘 | 约 1.5 秒后自动进入 Jarvis voice 待命（tooltip/粒子出现） |
| R-39 | 改回 false 重启 | 启动后保持 idle，不自动开麦 |

## 清理与恢复

- 测完把 `wake_on_start` 改回 false（如不需要常开麦）；
- 若测试过程强杀过进程，等 60 秒锁自动过期，或删除 `~/.jarvis/resident.lock`；
- 临时提醒可在托盘语音里说「取消所有提醒」，或在 `~/.jarvis/schedule.json` 中确认状态。
