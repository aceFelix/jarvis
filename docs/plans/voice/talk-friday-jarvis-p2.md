# P2：双音色播报（可选，实施文档）

> 状态：**暂缓（P1 稳定后再做）**（2026-11-29）　作者：aceFelix
> 上位方案：[talk-friday-jarvis-collaboration.md](talk-friday-jarvis-collaboration.md)
> 前置：P1 单音色稳定运行；本阶段只改“结果怎么播”，不改协作协议。

## 1. 目标

让贾维斯的结果用自己的音色播出，星期五负责报幕与仲裁；仍然**不做自由对话**。

## 2. 设计

```text
Jarvis 结果 → 星期五报幕“贾维斯已经处理完了”
            → Jarvis TTS（第二音色）播报摘要
            → 星期五收尾“需要我继续吗？”
```

- 第二音色：复用 `/voice` 的 `CosyVoiceTTS`（独立实例，避免与实时输出流共享状态）；
- 播放仲裁：引擎维护 `_playback_owner`（friday/jarvis）；同一时刻只允许一个 owner；
- 用户开口/ESC：立即停掉当前 owner 的播放，清空队列；贾维斯播报被打断后不再续播；
- AEC：贾维斯 TTS 播放期间，麦克风增益按现有 `echo_suppress_with_aec` 策略处理；
  若 AEC 不可用，回退到“只播报不拾音”窗口（200~400ms），避免把 TTS 当用户声；
- 超时：单段播报 ≤ 30s；超时截断并回报“结果较长，已省略”。

## 3. 涉及文件

| 文件 | 改动 |
|---|---|
| `agent/talk/realtime_engine.py` | `_playback_owner`、`play_external_tts()`、打断时停第二音色 |
| `agent/talk/delegate.py` | 结果回调增加 `speak_as="jarvis"` 标记 |
| `agent/voice/tts.py` 或新 `agent/talk/tts_bridge.py` | 第二音色 TTS 适配（独立实例） |
| `agent/config/settings.py` + example | `delegate_audible_mode`、`delegate_jarvis_voice` |
| `tests/talk/test_dual_voice.py` | 仲裁、打断、超时、AEC 回退 |

## 4. 验收

- A 模式（单音色）与 B 模式（双音色）可配置切换；
- B 模式下两个音色不会同时说话；用户开口 300ms 内静音；
- 贾维斯 TTS 不被麦克风回采成用户轮次（外放与耳机各测 3 次）；
- 关闭 B 模式行为与 P1 完全一致。

## 5. 风险

- 播放仲裁与 AEC 是主要风险；首版可只支持耳机/近场；
- 第二音色 TTS 会引入额外延迟与费用，默认关闭；
- 若实测不稳定，P2 保持“文档保留、代码不合并”。
