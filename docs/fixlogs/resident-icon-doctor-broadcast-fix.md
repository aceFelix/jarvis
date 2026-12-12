# 常驻托盘图标、doctor 安装列与主动播报诊断修复

## 1. 问题现象

用户在 2.9.12 实机反馈三件事：

1. `jarvis --doctor` 的“安装命令”列在全部依赖已安装时为空，看起来像命令丢失；
2. 常驻托盘仍显示旧的双层圆环图标，没有使用新的反应炉图标；
3. 常驻托盘没有按预期听到每日简报。

## 2. 排查过程

### 2.1 doctor 安装命令列

读取 `agent/doctor.py::_build_pkg_rows()`，确认已安装分支把 `install_cmd` 设为空字符串；因此不是命令拼接失败，而是已安装时没有回执。

### 2.2 托盘图标

读取 `agent/resident/app.py::_make_icon()`，确认托盘仍直接用 Qt 画旧双层圆环；新图标只由 `agent/resident/shortcut.py::_draw_icon()` 生成到 `~/.jarvis/jarvis.ico`，两条路径没有共用。

### 2.3 每日简报

实机读取 `~/.jarvis/logs/resident.log`、`notify_state.json` 与 `schedule.json`：

- 09:15 已记录 `播报[briefing]`；
- `notify_state.json` 当日计数为 1；
- 下一次简报任务已排到次日 09:15；
- 配置中 `briefing_enabled=true`、`proactive_tts_enabled=true`、`briefing_time=09:15`。

因此调度器与事件出口正常，问题在“事件已到但没有可验证的 TTS 结果”。`agent/serve/hub.py::_speak_worker()` 原实现对所有异常 `pass`，且忽略 `tts.speak()` 返回的错误，无法从日志判断是忙时跳过、依赖缺失、合成失败还是播放失败。

另用安装器运行时做了不播放音频的诊断：CosyVoice 返回 10 个音频块、约 1.6 秒音频，说明 API Key、合成服务和输出设备本身可用。

## 3. 根因分析

- doctor 的空列是展示语义不清，不是安装器命令丢失；
- 托盘图标与桌面快捷方式各自维护一套绘制逻辑，旧托盘绘制函数没有随图标重设计更新；
- 主动播报的 TTS 失败路径完全静默，且没有记录 `tts.speak()` 返回的 `error`，导致真实失败原因不可观测。

## 4. 修复方案

- 已安装依赖的安装命令列显示 `无需安装`；
- `shortcut.ensure_icon(force=True)` 支持刷新已有缓存；
- 常驻托盘优先加载与桌面快捷方式共用的 `~/.jarvis/jarvis.ico`，失败才回退旧 Qt 图标；
- 主动播报记录 TTS 跳过原因、开始、失败、异常与完成统计，不再静默吞错；
- 升级安装器在已有 resident.lock 时先停旧 runtime 进程，安装完成后按原状态重新拉起托盘；
- 新增 doctor、图标刷新、托盘图标来源、TTS 异常日志与升级重启契约测试。

## 5. 验证结果

- doctor / resident / hub 定向测试：41 passed；
- 本地全量回归：5833 passed，3 skipped，4 warnings；
- Markdown 链接检查：303 个文件、1224 条本地链接、0 dead links；
- Ruff：本次新增/修改路径无新增阻塞项（仓库既有 hub 规则告警保持原状）；
- 安装器运行时 TTS 诊断：真实打开输出设备但不写入音频，返回 10 个音频块、约 1.6 秒音频。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `agent/doctor.py` | 已安装行显示“无需安装” |
| `agent/resident/shortcut.py` | 支持强制刷新图标缓存 |
| `agent/resident/app.py` | 托盘优先使用共享反应炉 ICO |
| `agent/serve/hub.py` | 记录主动播报 TTS 跳过/失败/完成 |
| `packaging/installer/jarvis-setup.iss.in` | 升级前停 runtime，安装后按原状态重启托盘 |
| `tests/test_doctor_cli.py` | 安装列回执契约 |
| `tests/resident/test_shortcut_icon.py` | 强制刷新与托盘图标来源契约 |
| `tests/serve/test_hub.py` | TTS 异常日志契约 |
| `tests/test_installer_iss_contract.py` | 升级停启托盘契约 |
| `docs/fixlogs/resident-icon-doctor-broadcast-fix.md` | 本复盘 |

## 7. 经验总结

- 同一视觉资产不能由多个入口各自绘制，必须共享真实来源；
- “已安装”也需要明确回执，空单元格会被误读成功能缺失；
- 后台增强能力的异常不能静默吞掉，至少要记录跳过原因与返回错误；
- 调度事件触发不等于用户听到播报，事件、合成、播放三层必须分别可观测。
