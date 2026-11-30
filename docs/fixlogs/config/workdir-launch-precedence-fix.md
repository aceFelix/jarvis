# 工作目录优先级修复：安全启动目录优先、配置 workdir 降级为兜底

> 作者：aceFelix　日期：2026-11-29　状态：**已修复**
> 关联：[default-workspace-fallback-fix.md](../default-workspace-fallback-fix.md)

## 1. 问题现象

用户在 `E:\J.A.R.V.I.S_Work\jarvis-work` 启动 `jarvis`，问“当前目录有什么”，
Jarvis 却先列出 `E:\J.A.R.V.I.S_Work`。

两份配置都写了：

```toml
workdir = "E:\\J.A.R.V.I.S_Work"
```

这导致 2026-11-20 之后的“显式 workdir 生效”把启动 cwd 完全盖住。用户要的是
“D 盘启动就用 D 盘的项目目录；系统目录才回退默认工作区”，而不是所有项目都
必须放进 `E:\J.A.R.V.I.S_Work`。

## 2. 排查过程

1. 读 `load_settings`：`resolve_workdir()` 先按显式值/cwd 解析，随后项目级、
   用户级 TOML 合并；配置里的 `workdir` 覆盖初始值。
2. 读 `main.py`：启动后 `os.chdir(settings.workdir)`，所有工具/提示词都用它。
3. 查 `96e70ec`：该提交把 `workdir` 加进 TOML 白名单，修复“配置写了不生效”；
   副作用是配置从“被忽略”变成“硬覆盖启动目录”。
4. 实测：`load_settings(launch_dir=jarvis-work, follow_launch_cwd=True)` 仍返回
   配置里的 `E:\J.A.R.V.I.S_Work`，确认是优先级问题而非目录不可访问。
5. 确认 `workdir` 不是访问边界：绝对路径/Bash 仍可访问工作区外，权限策略负责
   放行或询问。

## 3. 根因

`workdir` 的语义混合了两件事：

- **项目/会话根目录**（相对路径、检查点、记忆、skills）；
- **配置默认值**（没有项目时落在哪里）。

2026-11-20 的修复把“配置 workdir”当成硬覆盖，导致安全启动目录永远输给配置。

## 4. 修复方案

- `agent/config/settings.py`：`load_settings()` 新增 `follow_launch_cwd`；
  - `--workdir` 显式参数仍最优先（main 后续 `with_overrides` 保证）；
  - `follow_launch_cwd=True` 且无显式 `--workdir` 时，安全启动 cwd 覆盖配置；
  - 启动 cwd 是系统目录/盘根/主目录根时，保留配置 workdir/默认工作区。
- `agent/config/workspace.py`：新增 `prefer_launch_workdir()` 承载安全判定。
- `agent/main.py`：首启与 onboarding 重载都启用 `follow_launch_cwd=True`。
- `agent/prompts/system.py`：环境段同时写入只读的“启动目录”，让模型知道两者
  的区别；工具仍以 `workdir` 为准。
- 配置模板/指南/目录说明同步新优先级。

修复后的优先级：

```text
--workdir / 桌面选项目
  > 安全启动目录
  > 配置 workdir（兜底）
  > ~/.jarvis/workspace
```

## 5. 验证结果

- `tests/config/test_workspace_resolution.py`：新增启动目录优先用例；
- 模拟真实配置：从 `jarvis-work` 启动时 `workdir` 与 `launch_workdir` 都是
  `E:\J.A.R.V.I.S_Work\jarvis-work`；
- 全量 `pytest tests/`：5479 passed, 3 skipped；
- build：2.6.3 wheel/sdist 成功。

## 6. 涉及文件

| 文件 | 改动 |
|---|---|
| `agent/config/settings.py` | follow_launch_cwd + 优先级 |
| `agent/config/workspace.py` | prefer_launch_workdir |
| `agent/main.py` | 启动/重载传入 follow 标志 |
| `agent/prompts/system.py` | 环境段注入启动目录 |
| `configs/settings.example.toml`、`config-docs/configuration.md`、`USER_GUIDE.md` | 优先级说明 |

## 7. 经验总结

- `workdir` 是“会话根/默认落点”，不是安全边界；把默认值和强制值混在一个字段里，
  必然出现“配置写了，但用户从项目目录启动时被带偏”的体验。
- 配置项的“生效”修复会改变行为；修复时要同步明确优先级，不能只让它生效。
- 启动目录与工作目录必须分开命名：`launch_workdir` 只读，`workdir` 才决定工具落点。
