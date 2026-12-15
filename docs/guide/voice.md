# 语音系统

> [← 返回 README](../../README.md) · [命令参考](commands.md) · [桌面与多端](desktop.md) · [语音配置详解](../../config-docs/voice-setup.md)

Jarvis 提供两套独立的语音系统：

| 模式 | 技术路线 | 特点 |
|---|---|---|
| **`/voice` 语音对话** | STT → LLM → TTS 管线 | 识别→思考→朗读，逐轮对话 |
| **`/talk` 实时聊天** | 全双工 WebSocket 直连 | 终端半双工轮替；桌面壳全双工（说话打断） |

> 两套系统独立运行，但共用麦克风硬件。同时开启可能导致 PyAudio 设备冲突。

---

## 语音对话 `/voice`

进入语音对话模式后，形成 **听 → 想 → 说** 闭环：

```
🎤 聆听 → STT 识别 → LLM 思考回答 → TTS 朗读 → 🎤 聆听 → ...
```

- **语音输入**：单一 STT 后端 **QwenASR**（`settings.toml` 的 `[stt].model`，默认 `qwen3-asr-flash-realtime`）
  - WebSocket（OmniRealtimeConversation）流式识别，服务端 VAD 断句，中英混合强
  - 对话聆听与待机唤醒共用同一实例；识别语言由 `language` 参数控制（默认 `zh`）

- **语音输出**：两种 TTS 模式
  - **CosyVoiceTTS**：整段合成播放（`cosyvoice-v3-flash` / `v3-plus` / `v3.5-plus`）
  - **StreamTTSPlayer**：WebSocket 流式合成，LLM 逐句输出 → 即时合成播放，首句延迟 ~500ms
  - 默认音色 `longanlang_v3`；内置 7 个音色，`/tts-voice` 可切换或添加自定义音色（音色带「适配模型」字段：系统音色按模型系列隔离、声音复刻绑定 target_model，切换时不兼容自动联动切 `tts_model`）
- **打断机制**：**空格键**打断当前 AI 播报（2026-11-09 由 ESC 改为 Space），或说"退下"进入待机
- **静默待机**：聆听阶段连续 `[voice] idle_standby_seconds`（默认 **10 秒**）没有任何识别文本，
  自动进入待机并等唤醒词；`0` 表示关闭该行为（一直停留在聆听）。
  **计时从 JARVIS 说完话、重新开始聆听时算起**，思考/工具/TTS 播报时间不计入用户沉默。
- **键盘配置**：`[voice] barge_in_key = true` 启用空格打断；`idle_standby_seconds` 可调静默阈值
- **语音打断**：`[voice] barge_in = true`（默认开）播报/推理中开口即停（AEC+本地 VAD）；外放误触发可关
- **待机唤醒门禁（2026-11-09）**：对话与待机录音**都不带唤醒热词**（防 ASR 在静音/噪音时凭空输出「贾维斯」）；
  待机只接受**短句（≤12 字）且唤醒词在前 8 字内**；服务端没有检测到任何 VAD 语音事件的结果直接丢弃
  （对话阶段同样丢弃，避免“没出声却出现「你说: 贾维斯」”）。
  复盘见 [voice-false-wake-fix.md](../fixlogs/voice/voice-false-wake-fix.md)。
- **错误如实提示（2026-12-15）**：STT 建连/配置/传输失败不再吞成「没听清」；
  DashScope 无 `type` 的网关错误（如 `Access denied, ... good standing`）会翻译成
  中文原因并保留原始信息；账号/鉴权/额度类永久错误会直接退出语音模式，
  不再每 3 秒反复开关麦克风。复盘见
  [voice-stt-error-feedback-fix.md](../fixlogs/voice/voice-stt-error-feedback-fix.md)。
- **轮次收尾**：每轮（回复完成 / 被打断 / 待机退下 / 中途出错）voice_loop 都补发一次
  `on_turn_done()`，serve 适配器映射为文本轮同一 `assistant_done`，桌面壳据此定稿气泡并
  清忙碌态（修复「语音已回复却仍在思考、停不下来」）；终端适配器未覆盖该方法，行为不变
  （2026-10-12，见 [06-语音系统](../architecture/06-语音系统.md) 与 `../fixlogs/voice/voice-turn-done-fix.md`）
- **会话保存与标题（2026-11-09）**：每轮语音对话结束都会**即时落盘**，并与文本对话
  共用同一套收尾逻辑（`advance_session`）：第 1 轮取用户首句前 **15 字**做标题，
  第 2 轮由 LLM 根据前两轮生成 ≤15 字标题。此前语音会话一直沿用启动时的时间戳名字
  （`session-YYYYMMDD-HHMMSS`），从不生成标题。会话元信息保留 `created_at` /
  `updated_at`，`/sessions` 与 `/load` 选择器都会显示**创建/更新时间**。
- **思考隔离**：思考过程只显示在终端面板，不进入 TTS
- **内容清洗**：自动过滤代码块、表格、链接等不适合朗读的内容
- **依赖兜底**：`/voice` 依赖 `dashscope` + `pyaudio`（`[voice]` 可选组）。二者未安装时
  会**直接拒绝进入语音模式**并提示 `pip install "jarvis-agent[voice]"`，不会进入
  「聆听→识别失败→再聆听」的反复失败循环

## 实时双工 `/talk`

基于 DashScope 实时语音 WebSocket 服务（`qwen-audio-3.0-realtime-flash`），2026-09-28 重构为
**传输无关引擎（`RealtimeEngine`）+ 终端/桌面双适配器**：

- **人设：星期五（Friday）**（2026-11-26 起）：贾维斯（JARVIS）之外的第二位智能管家，
  被问身份时自称星期五。人设硬编码在 `agent/talk/realtime_talk.py` 的
  `default_instructions()`（终端与桌面同口径），**无配置项可改**；终端转写标签同步为
  `🤖 星期五:`。`/voice` 与文本模式仍走 `agent/prompts/system.py` 的人设/画像注入，不受此影响
- **server_vad 轮次检测（默认）**：声学 VAD + 静音时长判停，尾音延长当前轮而非误触发新
  轮次；`turn_detection = "smart_turn"` 可切语义判停（支持环境音转写/声纹增强）
- **终端默认全双工（可插话打断）**：AI 说话期间照常上传（经 AEC 处理），开口即打断；
  打断时停流再启 + 丢弃后续分片，~300ms 静音（不等整段说完）；
  外放回声大时设 `half_duplex = true` 切回半双工轮替
- **桌面端真全双工（jarvis-desktop）**：浏览器 `getUserMedia` 系统级 AEC 消除回声，音频经
  serve 协议（`talk.audio` 上行 / `talk_audio` 下行）桥接，说话即打断，无需配置
- **响应救援（rescue）**：服务端吞轮（取消后不补答/建响应超时）时客户端补发
  `response.create` 兜底，防"说了话永远不回复"
- **AEC 回声消除（终端可选）**：基于 WebRTC AEC3（`aec-audio-processing`），未安装时靠
  回声保护与增益衰减兜底（外放不稳可切半双工）
- **Function Calling**：星期五固定 `builtin`——只注册 get_current_time /
  open_url / list_directory / end_conversation 四个工具，低延迟优先。
  `tools_mode = "all"` 已于 2026-11-29 停用：全量注册表/MCP 会拖慢响应，
  并与响应救援、server_vad 尾音重检叠加造成取消死循环。需要文件/命令/MCP 能力时
  开启 `delegate_enabled`，由后台贾维斯执行；高风险操作仍先语音确认。
- **委派联动（可选，默认关）**：`[realtime_talk] delegate_enabled = true` 时额外注册
  一个 `delegate_task`，复杂任务交给后台贾维斯（L1 主 Agent + L2 子 Agent）执行，
  完成后星期五用单音色播报摘要；权限 ASK 走语音二次确认，退下/ESC 会级联取消。
  关闭时工具面仍是四个内置工具，行为与当前完全一致。详见
  [plans/voice/talk-friday-jarvis-collaboration.md](../plans/voice/talk-friday-jarvis-collaboration.md)。
- **协作驾驶舱（可选）**：委派开启且 `[visualization] enabled=true` 时，首次委派会弹
  独立的荧光橙 HUD，展示协作链、时间线、工具、权限、结果、指标、语音状态与原始事件流；
  窗口只读，权限仍用语音确认。详见
  [plans/voice/talk-collab-cockpit.md](../plans/voice/talk-collab-cockpit.md)。
- **工作区与启动目录（2026-11-29）**：`workdir` 仍是文件操作的工作区；`/talk` 的人设
  会额外注入“用户本次启动 jarvis 的目录”。被问到“当前目录”时，星期五先说明启动目录，
  再说明工作区，不会把子目录误当成可写工作区。启动目录不改变工具权限与落盘位置。
- **纯终端 UI**：转录文字流实时显示（2026-09 起不再弹出 pywebview 独立窗口）
- **会话落库与标题（2026-11-09）**：终端 `/talk` 的 user/ai 转写按轮配对后写入会话
  历史，并与文本、`/voice` 共用 `advance_session`（每轮保存 + 15 字标题）。
  配对规则与桌面 `WorkbenchRealtimeUI` 同口径：正常顺序、转写滞后（回答先到先暂存）、
  开场白单独落库、回声轮丢弃、打断轮先落旧问句、退出时 flush 残轮。
  实现见 `agent/talk/talk_history.py`（`TalkHistoryRecorder`）。
- **图形化实时聊天**：由 jarvis-desktop 桌面应用（真全双工）承担（本仓库的三栏
  工作台 `--gui` 已于 2026-10 退役，见
  [workbench-gui-retired](../fixlogs/desktop-serve/workbench-gui-retired.md)）
- 退出方式：ESC 键，或自然说“退下吧 / 不聊了 / 去忙吧 / 再见 / 拜拜 / 没事了”（说退下会先播一句告别再退出）；
  只是“停一下 / 等一下 / 暂停”不会退出

> **AEC 依赖**：终端回声消除依赖 `aec-audio-processing`（WebRTC AEC3 Python 绑定）和 `numpy`，
> 已包含在 `[voice]` 可选依赖组中；未安装时半双工静音兜底。架构与静音/救援策略详见
> [docs/architecture/06-语音系统.md](../architecture/06-语音系统.md)。

## 实时双工配置

在 `~/.jarvis/settings.toml` 中配置：

```toml
[realtime_talk]
api_key = "sk-xxx"              # DashScope API Key（实时语音必需）
model = "qwen-audio-3.0-realtime-flash"
voice = "longanqian"
event_log = false               # 事件时间线日志（写 ~/.jarvis/logs/diag.log），默认关
echo_suppress_with_aec = true   # AI 说话时压低麦克风抑制回声（仅戴耳机时才建议关）
half_duplex = false     # 默认全双工：AI 说话时也能插话打断；外放回声大设 true
rescue = true           # 响应救援：吞轮时补发 response.create（默认开）
turn_detection = "server_vad"   # 轮次检测：server_vad（默认）/ smart_turn
silence_ms = 500        # server_vad 判停静音时长（毫秒，200~6000）
tools_mode = "builtin"  # 已废弃：固定 builtin；all 不再生效
```

> `api_key` 用于 `/talk` 实时双工语音鉴权（映射到 `dashscope_api_key`）。不配置时回退到 `DASHSCOPE_API_KEY` 环境变量；当前 LLM 厂商就是 dashscope 时也可直接复用主 `api_key`。**不会借用 deepseek/openai 等其它厂商的 key**（2026-09 起防呆 fail-fast：缺配置时直接给出中文配置指引，不发起注定被 1007 Access denied 拒绝的连接）。

## TTS 朗读 `/say`

```bash
/say 你好，我是贾维斯
```

将文字转为语音朗读。使用 DashScope CosyVoice 引擎。

## 录音识别 `/listen`

```bash
/listen      # 录音并输出识别文本
/mic         # 别名
```
