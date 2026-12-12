# 常驻反应炉光晕与语音波动体验修复

## 1. 问题现象

用户安装 `2.9.19` 后实机反馈：

- 反应炉效果整体成立，但对比 `assets/jarvis-reactor-header.svg`，光晕不够强、不够亮；
- Jarvis 说话时缺少明显的粒子波动，机械环只是整体旋转/轻微放大。

影响范围：常驻托盘 `reactor` 渲染风格；`particles` 风格不受影响。

## 2. 排查过程

1. 检查 `agent/resident/reactor.py`：`ring_scale()` 的说话外扩上限只有 `6%`，核心缩放只加 `22%` 电平；
2. 检查 `agent/resident/reactor_paint.py`：辉光只有 3 层低透明渐变，中心核心亮度有限；
3. 对比旧 `particles.py`：旧粒子模式有 `ripples`，而新 `reactor.py` 没有声波环，也没有外抛语音粒子；
4. 用离屏渲染确认：当前画面只有机械环与少量卫星点，说话时没有“波前”和“能量碎屑”。

结论不是语音电平总线缺失，而是 `reactor` 渲染层没有消费出足够明显的波动形态。

## 3. 根因分析

- `ReactorField.step()` 只推进环相位，没有声波环与抛射粒子的生命周期；
- 说话外扩幅度太小，视觉上被机械环的粗线宽淹没；
- 辉光层数和中心透明度低于 SVG 参考效果；
- 没有类似旧粒子模式的 `ripples`，所以说话缺少可辨识的波前。

## 4. 修复方案

- `ReactorField` 新增 `VoiceParticle`、`voice_particles` 与 `ripples`；
- `listening` / `speaking` 按电平生成外抛粒子和声波环，说话阈值更低、密度更高；
- `thinking` / `standby` 清空语音波效果，保持机械思考视觉；
- 粒子上限 150，声波环上限 20；粒子带寿命、淡出和品红点缀；
- 机械环外扩提高到说话 `13%`、聆听 `7%`，核心电平缩放提高到 `38%`；
- 辉光改为五层径向渐变，核心白心与高光更强；
- 仍不使用模糊滤镜，隐藏时继续停表。

## 5. 验证结果

- 新增模型测试覆盖：说话生成粒子/声波环、静音不生成、思考清空、粒子上限与寿命；
- `tests/resident/test_reactor.py`、`test_particles.py`、`test_resident_config.py` 定向通过；
- 离屏渲染 `360px / level=0.8 / speaking`：可见声波环、外抛粒子和更强核心辉光；
- 调参后粒子不再呈大片气泡状，数量与光晕半径收敛。

## 6. 涉及文件

| 文件 | 改动说明 |
|---|---|
| `agent/resident/reactor.py` | 增加语音粒子、声波环与更强的电平响应 |
| `agent/resident/reactor_paint.py` | 增加声波环/粒子绘制，增强五层辉光 |
| `tests/resident/test_reactor.py` | 覆盖语音波动、清空与性能上限 |
| `docs/architecture/08-Daemon模式.md` | 同步 reactor 视觉与性能边界 |
| `docs/log/CHANGELOG.md` | 记录 Unreleased 优化 |
| `docs/fixlogs/resident-reactor-glow-voice-fix.md` | 本复盘 |

## 7. 经验总结

- 新视觉模式不能只复用同一个电平数值；必须为该模式设计专属“波形语义”；
- 粒子直径和光晕半径需要一起调，只调数量容易出现气泡状堆叠；
- 透明窗口性能红线要随新效果一起钉住：粒子上限、波前上限、隐藏停表缺一不可。
