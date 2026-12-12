# 常驻反应炉渲染器实施细化方案

> 目标：把 `assets/jarvis-reactor-header.svg` 的中心反应堆视觉，重制为常驻托盘可用的透明、点击穿透、语音响应动画。
> 参考资产：[`assets/jarvis-reactor-header.svg`](../../../assets/jarvis-reactor-header.svg)
>
> @author aceFelix
> @since 2026-12-12

## 1. 目标与非目标

### 1.1 目标

- 保留 SVG 的核心视觉语言：多层机械环、刻度环、青/品红撞色、倒三角核心、轨道卫星点与辉光；
- 保持常驻窗口透明、点击穿透、不抢焦点、不占任务栏；
- 继续复用现有 `agent.audio.level_hub`，让聆听、播报和实时语音都能驱动动画；
- 保留现有 `particles` 粒子模式，增加 `reactor` 反应炉模式；
- 默认使用 `reactor`，配置可切回 `particles`；
- 不把 SVG 的 1000×320 背景、网格、标题和 SMIL 动画直接嵌入运行时。

### 1.2 非目标

- 不重做语音采集、TTS、实时音频或状态机；
- 不把常驻窗口改成全屏或横幅；
- 不在透明窗口中使用逐帧 Gaussian blur / `QGraphicsBlurEffect`；
- 不依赖浏览器 SVG SMIL 动画；
- 不改变现有 `thinking` 横向电磁波在 `particles` 模式下的行为。

## 2. 当前实现盘点

| 文件 | 当前职责 | 本次变化 |
|---|---|---|
| `agent/resident/window.py` | 透明窗口、状态显隐、帧循环、粒子绘制 | 增加风格选择，委托 reactor 绘制 |
| `agent/resident/particles.py` | 粒子纯模型 | 保持不变，作为 `particles` 模式 |
| `agent/audio/level_hub.py` | 语音电平总线 | 保持不变 |
| `agent/config/settings_resident.py` | 常驻配置字段 | 增加 `resident_particle_style` |
| `agent/config/settings_domains.py` | TOML 映射 | 增加 `particle_style` |
| `agent/config/config_specs_resident.py` | 配置规格 | 增加枚举与默认值 |
| `agent/resident/reactor.py` | 新增：反应炉纯模型 | 不依赖 Qt，可 CI 单测 |
| `agent/resident/reactor_paint.py` | 新增：QPainter 绘制 | 只负责绘制，不推进状态 |
| `tests/resident/test_reactor.py` | 新增：模型测试 | 覆盖环段、相位、电平、状态 |
| `docs/architecture/08-Daemon模式.md` | 常驻架构文档 | 增加 reactor 模式说明 |

## 3. 配置设计

新增配置字段：

| TOML 键 | Settings 字段 | 类型 | 默认 | 生效方式 | 说明 |
|---|---|---|---|---|---|
| `[resident].particle_style` | `resident_particle_style` | enum | `reactor` | restart | `reactor` 反应炉 / `particles` 现有粒子 |

配置规格：

```python
ConfigSpec(
    "particle_style", "resident", "particle_style",
    "resident_particle_style", "enum",
    "粒子风格", "reactor=反应炉 / particles=现有粒子",
    apply_mode=APPLY_RESTART,
    choices=("reactor", "particles"),
    default="reactor",
)
```

选择理由：

- 用户明确希望常驻效果采用 SVG 反应炉风格；
- 保留 `particles` 作为稳定回退，不删除旧实现；
- 风格在窗口创建时读取，属于 Qt 装配期快照，因此使用 `restart`；
- 未知值回退到 `particles`，避免错误配置导致窗口不可用。

## 4. 视觉模型

### 4.1 SVG 参考结构

SVG 中心位于 `(500, 142)`，核心半径约 44，外层最大半径 134。运行时只取中心反应堆，不取背景、网格、标题和底部文字。

| 层 | SVG 半径 | 运行时相对半径 | 作用 |
|---|---:|---:|---|
| 外刻度环 | 134 | 0.372 | 细密刻度、慢速旋转 |
| 机械环 A | 112 | 0.311 | 粗分段弧、反向旋转 |
| 高亮弧 | 112 | 0.311 | 青色/品红扫过 |
| 结构细环 | 99 / 86 | 0.275 / 0.239 | 结构线 |
| 机械环 B | 76 | 0.211 | 更碎的中环 |
| 内刻度环 | 58 | 0.161 | 快速反转刻度 |
| 内部分段环 | 47 | 0.131 | 贴近核心 |
| 核心辉光 | 44 | 0.122 | 白心 → 主题色 → 透明 |
| 三角核心 | 约 30 | 0.083 | 倒三角轮廓 + 实心内核 |

### 4.2 运行时绘制

使用 `QPainter` 原生绘制：

- 圆环：按 SVG `stroke-dasharray` 归一化为 360°，转换为多段 `drawArc`；
- 旋转：每层维护独立角度，使用 `QPainter.save()/restore()` 旋转；
- 辉光：使用多层 `QRadialGradient`，不使用模糊滤镜；
- 三角：使用 `QPolygonF` 绘制外轮廓和内填充；
- 卫星点：按轨道半径与独立相位绘制；
- 颜色：主题色使用 `THEME_COLORS`，品红作为固定点缀色。

### 4.3 语音状态映射

| 状态 | 环转速 | 半径外扩 | 核心 | 卫星/辉光 |
|---|---|---|---|---|
| `listening` | 基础转速 × `(1 + level × 1.2)` | `level × 4%` | 呼吸 + 电平 | 亮度随电平 |
| `speaking` | 基础转速 × `(1 + level × 2.0)` | `level × 6%` | 明显放大 | 高亮弧增强 |
| `thinking` | 基础转速 × 2.2 | 关闭 | 快速脉动 | 机械环更快 |
| `connecting` / `dialog` | 基础转速 × 1.2 | `level × 3%` | 呼吸 | 常态 |
| `standby` | 基础转速 × 0.6 | 关闭 | 低亮 | 低亮 |
| `idle` / `exited` | 窗口隐藏 | — | — | — |

`thinking` 在 reactor 模式下不再绘制旧横向电磁波，避免两种视觉语言叠加；切回 `particles` 模式后保留原有思考态波形。

## 5. 模块边界

### 5.1 `agent/resident/reactor.py`

纯 Python，不导入 PySide6：

- `RingSpec` 数据结构；
- SVG 环层参数；
- `ReactorField` 状态；
- `step(dt, level, state)`；
- `ring_segments(index)`；
- `core_scale()` / `ring_scale()` / `satellite_angle()`。

该模块可被 Linux CI 单测，不依赖 QApplication。

### 5.2 `agent/resident/reactor_paint.py`

Qt 绘制层：

- `paint_reactor(painter, field, width, height, color, level, state)`；
- 不修改模型状态；
- 不读取音频；
- 不创建窗口；
- 只使用 QPainter、QColor、QPen、QPolygonF、QRadialGradient。

### 5.3 `agent/resident/window.py`

窗口层继续负责：

- 透明、置顶、点击穿透；
- 状态显隐和隐藏停表；
- 读取 `level_hub.latest()`；
- 平滑电平；
- 根据 `resident_particle_style` 选择模型与绘制器；
- reactor 绘制失败时回退到 particles 并记录日志。

## 6. 性能与安全边界

- 窗口尺寸仍限制在 120~480px，默认 360px；
- 帧率仍限制在 10~30fps，默认 30fps；
- 隐藏时停止 QTimer；
- 不使用 `QGraphicsBlurEffect`、阴影或全屏 Canvas；
- 环段数量固定，逐帧只改变角度/缩放/透明度；
- 绘制器不持有音频设备或线程；
- 所有状态更新仍在 Qt 主线程；
- 主题颜色沿用现有 `THEME_COLORS`，不新增配置颜色表。

## 7. 测试计划

### 7.1 纯模型测试

`tests/resident/test_reactor.py` 覆盖：

- 所有环段角度归一化到 360°；
- `step()` 会推进各层相位；
- 电平升高会提高核心缩放和环外扩；
- `thinking` 关闭音频外扩但提高转速；
- 卫星点角度随时间变化；
- 未知主题回退到 `jarvis`；
- 环段数量固定且不随帧变化。

### 7.2 回归测试

- 现有 `tests/resident/test_particles.py` 全部保持通过；
- `tests/resident/test_resident_config.py` 增加 style 默认值、枚举和 TOML 映射断言；
- 现有 window 相关测试不依赖真实屏幕；
- 全量 pytest 保持通过。

## 8. 验收标准

- `[resident] particle_style = "reactor"` 时显示 SVG 风格反应炉；
- `[resident] particle_style = "particles"` 时行为与当前版本一致；
- 默认配置使用 `reactor`；
- 语音电平变化能明显影响核心大小、环半径、亮度和转速；
- `thinking` 有独立视觉，不与 listening/speaking 混淆；
- 窗口仍透明、点击穿透、不抢焦点；
- 隐藏后 CPU 不持续消耗；
- 文档、配置规格、测试与实现一致。

## 9. 实施顺序

1. 增加配置字段、规格和映射；
2. 新增 `reactor.py` 纯模型；
3. 新增 `reactor_paint.py` 绘制器；
4. 在 `window.py` 接入风格选择与回退；
5. 增加模型和配置测试；
6. 更新架构、安装指南和配置文档；
7. 运行定向测试、全量测试与构建验证；
8. 提交代码并记录变更。
