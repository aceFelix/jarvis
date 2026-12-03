# 任务脊柱：审批阻塞自动重跑 + 启动静默续跑（2026-12-03）

> 模块：`agent/core/tasks/{driver,cli_host,approval_ops}.py`
> 触发：人工实机——双击桌面 JARVIS 图标开终端，什么都没说，屏幕上刷出一串 `▶ Bash`。

## 1. 问题现象

- 2026-12-03 15:04，用户用桌面快捷方式启动 jarvis（Git Bash，workdir `E:\J.A.R.V.I.S_Work`）。
- REPL 横幅刚出现，没等输入，连续出现 **14 次 `▶ Bash`**（3299ms / 1844ms / 1858ms …），
  随后回到 `>` 提示符。用户原话：「我啥也没叫他干啊」。
- 工具审计 `~/.jarvis/tool_audit.jsonl` 显示这批调用全是只读探查：
  `ls -la`、`jarvis --help`、`ls agent/...`、`sed -n 280,400p agent/voice/tts.py`、
  `grep CosyVoiceTTS` —— 像在找一个"能出声"的口子。

## 2. 排查过程

1. **先排除启动器**：`launcher.py` 只做「选终端 → 确保托盘在跑 → 开终端执行 `jarvis`」，
   不传任何 prompt；REPL 侧 banner 后也没有自动发消息的路径。
2. **查台账**：`~/.jarvis/goals/2b1860620f10.json` 存在且 `status=active`，
   `updated_at` 正好是 15:04:39（最后一次 Bash 的时间）。目标名「两分钟后提醒先生喝水」，
   第二步「口语播报一句：先生，两分钟到了，该喝水了。」处于
   `state=blocked, block_reason=approval, attempts=6, denied_tools=[Bash,Bash,Bash]`，
   `last_error="Bash 被拒：需要用户确认但当前环境无 UI（另有 2 项）"`。
3. **查配置**：`~/.jarvis/settings.toml` 里 `[tasks] enabled = true`。
   REPL 启动时 `CliSpineHost.start()` 会 `resume()` + `start()` 驱动线程——
   只要台账里有 active 目标，它就会按节拍推进。
4. **查代码**：`TaskDriver._run_step` 遇到 denials 会 `step.next_run_at = blocked_hold()`，
   即 **+1 小时**；`_evaluate` 只判断「`next_run_at` 到没到」，到点照样重新执行。
   而这一步每次执行都会先探索仓库、再尝试 `powershell System.Speech` 播报，
   被 `bash.py` 的语音绕道硬拦（前一次事故加的）→ 再落一个 1 小时退避，循环往复。
5. **结论**：不是启动器、不是模型自己发作，是**遗留目标的审批阻塞步被每小时自动重跑**；
   且启动提示只在 `verbose=true` 时打印，用户完全看不到"后台有东西在跑"。

## 3. 根因分析

| # | 根因 | 说明 |
|---|---|---|
| 1 | 审批阻塞被当成"稍后重试" | 批准前重试必然再撞同一条无 UI 判定（同一 ASK 继续落 DENY），重试没有成功可能，只烧 token、刷屏幕 |
| 2 | 启动续跑静默 | `CliSpineHost.start()` 的提示条件绑在 `verbose` 上，默认用户视角就是"它自己动了" |
| 3 | 步骤提示词缺少边界 | 「口语播报」这类步骤，子代理不知道必须走 `ScheduleReminder`，先探仓库再试系统语音，把三次 Bash 浪费在找发声办法上 |

## 4. 修复方案

- `TaskDriver._evaluate`：**approval 阻塞的步骤直接跳过**，不自动重试；
  仅当 `asked=False`（旧台账/通知被闸门拦）补发一次询问，然后每小时只复查不执行。
  `APPROVAL_HOLD_S` / `blocked_hold()` 保留，但只写入台账供 `/tasks show` 显示
  "下次复查"，不再是"一小时后重试"。
- `CliSpineHost.start()`：新增 `_announce_goals()`，**非 verbose 也提示**：
  - 有目标：`⏱ 任务脊柱：「<目标名>」等 N 个目标会按节拍在后台继续（/tasks 查看，pause/cancel）`
  - 有等授权的：逐个点名 `⏸ 目标「…」在等授权，不批准不会再自动跑：/tasks approve / cancel`
- `TaskDriver._build_prompt`：步骤提示词追加两条硬约束——出声只用 `ScheduleReminder`、
  禁止 Bash 调系统语音/脚本宿主；工具被拒就如实收尾，不要绕道重试。
- 配置模板 `[tasks]` 注释补充上述两条口径（两份模板同步）。

## 5. 验证结果

- 新增 `tests/core/test_task_spine_startup_fix.py`（5 例）：
  - 退避到期后 `_tick()` 三次 → `spawn` 仍只调过 1 次；
  - `/tasks approve` 后同一 tick → 第二遍执行成功；
  - 步骤提示词含 `ScheduleReminder` / `禁止用 Bash` / `不要换着法子绕道重试`；
  - 启动时非 verbose 打印目标与等授权点名；无目标时一条都不打。
- 相关回归：`tests/core/test_task_spine_startup_fix.py tests/core/test_driver_approval_blocked.py
  tests/core/test_task_driver.py tests/commands/test_tasks_command.py tests/core/test_task_spine.py`
  → **138 passed**。
- 人工复验（待用户）：重启 REPL 应看到一行任务脊柱提示、**不再刷 Bash**；
  原「喝水」目标会一直停在等授权，`/tasks cancel 2b18` 可清掉。

## 6. 涉及文件

| 文件 | 改动 |
|---|---|
| `agent/core/tasks/driver.py` | `_evaluate` 跳过 approval 阻塞；`active_goals()` 读侧；`_build_prompt` 硬约束 |
| `agent/core/tasks/cli_host.py` | 启动提示 `_announce_goals()`（非 verbose） |
| `agent/core/tasks/approval_ops.py` | `APPROVAL_HOLD_S` / `blocked_hold()` 语义改为"台账显示值" |
| `tests/core/test_task_spine_startup_fix.py` | 新增 5 例回归 |
| `docs/architecture/18-W3兑现层.md` | 模块表补"审批阻塞不自动重试" |
| `agent/configs/settings.example.toml`（含仓库根同名文件） | `[tasks]` 注释补充 |

## 7. 经验总结

- **"退避"只对"可能自己变好"的失败有意义**：网络抖动、外部程序忙，等一会可能成功；
  权限审批不行——没有人的动作，结果必然一样。把"等人"和"等时间"用同一个 `next_run_at`
  表达，就会得到一小时一次的烧钱循环。
- **后台自治能力必须有"我还在跑"的可见面**：哪怕设计上允许跨会话推进，也要在宿主启动时
  说一句；默认静默的后台工具很容易被用户当成进程发疯。
- **子代理的约束要写在任务提示词里**：系统提示词里的「提醒用 ScheduleReminder」不一定进入
  子代理上下文，步骤级提示词是唯一稳定的落点（与 Bash 硬拦截形成双保险）。
- 该目标本身就是此前"机械女音"的来源（步骤要求"口语播报"，子代理去调 SAPI）；
  硬拦只解决了"不能这么干"，这次才解决"它会一遍遍试"。
