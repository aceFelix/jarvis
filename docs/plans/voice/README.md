# 语音

> [实施计划索引](../README.md) 的第 7 类，共 11 篇。

| 文档 | 内容 | 状态 |
|---|---|---|
| [voice-provider-decoupling.md](voice-provider-decoupling.md) | 语音能力厂商解耦·阶段一（`/talk` 全双工 + `/voice` 半双工） | 阶段一已落地（2026-11-24），第二厂商待议 |
| [realtime-barge-in.md](realtime-barge-in.md) | `/talk` 全双工真打断：停流再启、音频闸门、本地 VAD 与救援 | 已实施（2026-11-25） |
| [talk-voice-layering.md](talk-voice-layering.md) | `/talk` 与 `/voice` 分层：`agent/audio` ← `agent/voice` + `agent/talk` | 已实施（2026-11-26），待合入主干 |
| [talk-hybrid-tools-delegation.md](talk-hybrid-tools-delegation.md) | `/talk` 工具混合：少量直带 + `delegate_task` 委派后台全量 Agent | **草案，待审核（未实施）** |
| [talk-friday-jarvis-collaboration.md](talk-friday-jarvis-collaboration.md) | 星期五 × 贾维斯联动：L0/L1/L2、共享事件流、可听形态、权限二次确认 | **草案，待审核（未实施）** |
| [talk-friday-jarvis-p0.md](talk-friday-jarvis-p0.md) | P0：结果注入协议验证（user 消息 + response.create） | idle 已通过；active/speaking 待补 |
| [talk-friday-jarvis-p1.md](talk-friday-jarvis-p1.md) | P1：稳定联动（单音色 + S2 事件流 + 权限桥 + DelegateRunner） | 实施中（真机联调） |
| [talk-friday-jarvis-p2.md](talk-friday-jarvis-p2.md) | P2：双音色播报（可选） | 暂缓（P1 后） |
| [talk-collab-cockpit.md](talk-collab-cockpit.md) | 星期五 × 贾维斯协作驾驶舱：橙色 HUD、标准 8 项、只读权限 | 已实现（终端，待真机验收） |
| [talk-capability-routing.md](talk-capability-routing.md) | 能力路由与工具分层：direct / delegate / both、L1 权限/上下文对齐 | P0/P1/P2 已实现；P3 未做 |
| [resident-reactor-renderer.md](resident-reactor-renderer.md) | 常驻反应炉渲染：SVG 中心视觉、QPainter 环层、语音电平与配置切换 | 已实施（2026-12-12，待真机验收） |
