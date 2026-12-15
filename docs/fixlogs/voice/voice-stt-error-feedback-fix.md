# 修复：语音识别账号/鉴权错误被吞成「没听清」并反复开关麦克风

- **日期**：2026-12-15
- **作者**：aceFelix
- **影响范围**：`agent/voice/stt/qwen.py`、`agent/voice/voice_loop.py`、`agent/voice/voice_errors.py`（终端 `/voice`、常驻托盘 Jarvis voice、serve 语音共用）
- **严重级别**：高（语音不可用且误导为「没听清」，托盘麦克风图标反复闪烁，用户无法得知真实原因）

## 现象

用户反馈常驻托盘「听不到我说话」，托盘麦克风图标一会儿显示一会儿消失，日志反复输出：

```text
voice: 🎤 聆听中...（说话即可，停顿后自动结束）
voice: 没听清，再说一次
voice: 🎤 聆听中...（说话即可，停顿后自动结束）
voice: 没听清，再说一次
...
voice: 🛌 10 秒没有听到你说话，进入待机（说唤醒词继续）
```

`~/.jarvis/logs/resident.log` 中 2026-12-15 16:17:47–16:18:09、16:19:54–16:20:15
两段均为此节奏；每轮约 3 秒就返回空结果，导致录音流反复打开/关闭，Windows 麦克风
指示图标跟着闪。

## 排查过程

1. **确认不是麦克风硬件**：直接使用 PyAudio 录 4 秒环境音，RMS 稳定有值（平均
   272、峰值 838），默认输入设备为 `麦克风 (Realtek(R) Audio)`，采集正常。
2. **直连 ASR 复现**：用项目 venv 与已安装运行环境（`D:\JARVIS\Jarvis\runtime\venv`）
   分别直连 DashScope 实时语音，均收到：

   ```text
   EVENT session.created
   EVENT None {"message": "Access denied, please make sure your account is in good standing."}
   CLOSE None None
   ```

   随后 `append_audio` 抛出 `WebSocketConnectionClosedException: Connection is already closed.`。
3. **定位代码吞错点**：
   - `_QwenASRCallback.on_event` 只处理带 `type` 的事件；DashScope 网关错误没有
     `type`，只有 `message`，因此错误被完全忽略。
   - `QwenASR.listen` 录音循环中 `stream.read` / `conv.append_audio` 的异常被
     `except Exception: break` 静默吞掉，返回空文本且无 `error`。
   - `voice_loop` 收到空结果只打印「没听清，再说一次」并立即下一轮，形成约 3 秒
     一次的「开麦→失败→关麦」循环。
4. **不是 2.9.25 回归**：开发环境 dashscope 1.25.23 与安装环境 dashscope 2.1.6
   均复现同一服务端错误；2.9.25 发布未改语音链路。

## 根因

1. **外部原因**：DashScope（阿里云百炼）账号状态异常，服务端以无 `type` 的网关
   错误拒绝访问（常见为欠费、未开通百炼、API Key 被禁用）。
2. **代码缺陷**：
   - 不识别无 `type` 的错误事件；
   - 连接关闭/音频发送异常被静默吞掉；
   - 账号/鉴权类永久错误被当作瞬时「没听清」无限重试。

## 修复方案

1. 新增 `agent/voice/voice_errors.py`：
   - `extract_service_error` 兼容标准 `type=error` 与无 `type` 的 `message` 网关错误；
   - `friendly_stt_error` 将常见账号/鉴权/额度错误翻译为中文提示并保留原始信息；
   - `is_permanent_stt_error` 标记永久错误；
   - `VoiceServiceUnavailableError` 表示应退出语音模式的不可恢复错误。
2. `agent/voice/stt/qwen.py`：
   - 回调识别无 `type` 错误事件，写入友好错误并结束等待；
   - `stream.read` / `append_audio` 异常不再静默吞掉，转为 `error` 返回；
   - 建连/配置阶段即报错时直接返回，不打开麦克风。
3. `agent/voice/voice_loop.py`：
   - 对话轮与待机轮遇到永久错误时上抛 `VoiceServiceUnavailableError`；
   - 外层捕获后通过 `events.on_error` 输出真实原因并退出语音模式（自动回到文本模式），
     不再每 3 秒重开麦克风；
   - 普通网络瞬时错误仍继续下一轮。

## 验证结果

- 新增/扩展测试：
  - `tests/voice/test_stt_qwen_session.py`：无 `type` 网关错误翻译且不打开麦克风；
    `append_audio` 异常上报连接断开；
  - `tests/voice/test_voice_stt_error_feedback.py`：错误提取/翻译、对话轮与待机轮
    永久错误上抛、瞬时错误继续、`voice_loop` 外抛原因并退出；
- 定向测试 `tests/voice/test_stt_qwen_session.py tests/voice/test_voice_stt_error_feedback.py
  tests/voice/test_voice_dependency_preflight.py tests/voice/test_voice_idle_standby.py`：
  `29 passed`；
- 全量回归：`5958 passed, 3 skipped, 1 deselected`（排除既有环境问题的 test_update 用例）；
  `ruff --select F821 agent/` 与文档死链检查通过；
- 实机复核：修复前直连可复现 `Access denied`；修复后复测服务端已返回
  `session.updated`（账号侧恢复），用户确认后随 2.9.26 发布。

## 经验总结

- 第三方实时协议里「没有 `type` 的 `message`」也可能是错误事件，不能只按 `type`
  分发；错误处理必须保留原始信息，禁止把连接异常静默转成「没听清」。
- 账号/鉴权/额度类错误无法自愈，应快速失败并提示，不应进入自动重试循环。
- 用户看不到的失败等于没有失败提示：任何兜底重试都要有可观测的出口。

## 涉及文件

| 文件 | 改动说明 |
|---|---|
| `agent/voice/voice_errors.py` | 新增错误提取、翻译、永久错误判定 |
| `agent/voice/stt/qwen.py` | 处理无 type 错误、透传连接/录音异常 |
| `agent/voice/voice_loop.py` | 永久错误退出语音模式，不再重试刷屏 |
| `tests/voice/test_stt_qwen_session.py` | 网关错误与连接断开用例 |
| `tests/voice/test_voice_stt_error_feedback.py` | 错误反馈与停止重试回归 |
| `docs/guide/voice.md` | 补充错误提示行为说明 |
| `docs/test/TEST_CHECKLIST.md` | 新增 T-434 验收项 |
| `docs/log/CHANGELOG.md` | Unreleased 记录修复 |
