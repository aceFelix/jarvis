# `--doctor` 依赖检查覆盖修复

## 1. 问题现象

用户在 2.8.9 实机执行 `jarvis --doctor`，输出显示 `28/29` 项通过，并报告：

```text
实时窗口  webview  ✗ 未安装
pip install "jarvis-agent[realtime_ui]"
```

同时用户发现 LLM 核心只列出 `anthropic` / `openai` / `zai`，容易误以为 DashScope
没有纳入检查。

## 2. 排查过程

1. 读取 `agent/doctor.py` 的 `_PKG_CHECKS`，确认旧表仍包含 `webview` / `realtime_ui`。
2. 读取 `pyproject.toml`，确认当前可选依赖实际包含 `resident=PySide6`、核心运行时
   `websockets` / `beautifulsoup4` / `pydantic` 等，而 doctor 没有覆盖。
3. 读取 `agent/config/vendors.py` 与 `agent/llm/provider_sdk_registry.py`，确认
   DashScope LLM 走 OpenAI 兼容接口，`dashscope` 包主要服务语音 TTS/STT。
4. 读取 `docs/architecture/20-能力自检与自我修复.md`，确认旧文档也明确记录了
   `webview` / WebView2 的过期检查。
5. 结论：截图中的 `webview` 是退役窗口的假告警；doctor 同时缺少当前 resident、核心运行时
   与运行配置摘要。

## 3. 根因分析

`agent/doctor.py` 的依赖表和系统检查在 pywebview 三栏窗口退役后没有同步更新：

- `_PKG_CHECKS` 仍检查 `webview` / `realtime_ui`；
- `_build_system_rows()` 仍检查 Edge WebView2 Runtime；
- 核心运行时依赖、常驻托盘 `PySide6`、语音唤醒 `pypinyin`、OCR 后端 `paddle` 等未列出；
- LLM 行按 SDK 展示，但没有说明 SDK 与厂商不是同一维度。

## 4. 修复方案

### 移除旧项

- 删除 `webview` / `realtime_ui` 包检查；
- 删除 Edge WebView2 Runtime 注册表检查；
- 删除对应的 `subprocess` 依赖。

### 补上当前能力

- 增加核心运行时依赖：`pydantic`、`pydantic_settings`、`rich`、`prompt_toolkit`、
  `yaml`、`websockets`、`bs4`；
- 增加当前能力依赖：`pypinyin`、`keyboard`、`PySide6`、`paddle`、`psutil`、`win32com`、
  `pywinauto`、`pygetwindow`；
- 对 Windows / macOS / Linux 专属依赖按平台跳过，避免跨平台误报。

### 修正信息口径

- 将 `LLM 核心` 改为 `LLM SDK`；
- doctor 顶部输出明确说明：DashScope / DeepSeek / MiniMax 等兼容接口共用 `openai`，
  `dashscope` 仅用于语音 TTS/STT；
- 配置表增加当前厂商/协议/模型摘要、用户身份、MCP 配置与常驻开关；
- 模型摘要只显示厂商、协议和模型名，不输出 API Key。

## 5. 验证结果

新增 `tests/test_doctor_cli.py`，覆盖：

- 当前核心与 resident 依赖已进入检查表；
- `webview` / `realtime_ui` 已移除；
- 平台专属依赖不会在其他平台误报；
- 系统表不再检查 WebView2；
- LLM SDK 与厂商口径说明存在；
- 模型摘要不泄露 API Key；
- 常驻开关可读取。

- 本地定向测试：`tests/test_doctor_cli.py` + `tests/commands/test_doctor_command.py` 共 14 passed；
- 本地全量回归：5827 passed，3 skipped，3 warnings；
- Ruff：`agent/doctor.py`、`agent/cli_args.py` 与新增测试全部通过；
- Markdown 链接检查：301 个文件、1223 条本地链接、0 dead links；
- 实跑 `python -m agent.doctor`：不再出现 `实时窗口 webview` 与 `Edge WebView2 Runtime`，顶部已显示 SDK/厂商口径说明。

全量测试第一次失败是本机环境变量 `JARVIS_INSTALL_DIR=D:\JARVIS\Jarvis` 让更新渠道测试把源码仓误判为安装器；清掉该变量后全量通过，和本次 doctor 改动无关。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `agent/doctor.py` | 移除旧窗口检查，补齐当前依赖、运行配置与 LLM SDK 说明 |
| `agent/cli_args.py` | 更新 `--doctor` 帮助文本 |
| `tests/test_doctor_cli.py` | 新增覆盖契约测试 |
| `docs/guide/installation.md` | 更新 doctor 检查范围与 SDK 口径 |
| `docs/architecture/20-能力自检与自我修复.md` | 更新 doctor 与 `/health caps` 的差异 |
| `docs/fixlogs/doctor-dependency-check-fix.md` | 本次修复复盘 |

## 7. 经验总结

- 依赖检查表必须跟随架构退役同步更新，不能只检查“包是否存在”；
- SDK 依赖与厂商列表是两个维度，doctor 必须明确口径，避免用户误判；
- 平台专属依赖需要按平台过滤，否则 Linux/macOS 会产生无意义的缺失项；
- doctor 只做安装与配置体检，真实能力可用性仍由 `/health caps` 的探针与冒烟档负责。
