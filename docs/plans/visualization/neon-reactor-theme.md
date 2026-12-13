# Neon Reactor 终端主题与 `/theme` 设计方案

> 状态：**已验收并合并（2026-12-13，随 2.9.24 发布）**　作者：aceFelix　日期：2026-12-13
>
> 上位目录：[实施计划索引](../README.md)；视觉来源：
> [反应炉 SVG](../../../assets/jarvis-reactor-header.svg)、
> [Neon Doctrine](../../assets/posters/jarvis-cyberpunk-design-philosophy.md)。

## 1. 结论

可以做，复杂度**中等**。现有启动动画已经具备 Braille 像素画布、自适应几何、Live 播放与定格帧分流；托盘反应炉也已把 SVG 的环层、dash、卫星和倒三角核心参数化。真正的工作不是“从零画一套”，而是：

1. 把启动动画的硬编码蓝色谱与硬编码几何改为主题驱动；
2. 把托盘反应炉中的纯数据规格抽成 UI 与 resident 共用的真源；
3. 新增语义主题注册表、配置持久化与 `/theme` 命令；
4. 在不破坏现有 `jarvis` 默认观感的前提下，新增 `neon` 主题。

本期范围只覆盖**终端形态**：启动动画、定格横幅、Rich CLI、prompt_toolkit 补全与思考面板。托盘、HUD 窗口和 `jarvis-desktop` 已有各自的主题配置，本期不联动，避免把 `[ui] theme`、`[resident] particle_theme`、`hud_theme` 与桌面 `data-theme` 四套状态混在一起。

预计终端范围约 **2–3 个开发日**，其中一半以上用于拆分现有大文件、测试与实机验收，而不是绘制本身。

## 1.1 实施记录（2026-12-13）

P0–P3 已落地：共享 `agent/reactor_spec.py`、`boot_canvas` / `boot_reactor` 拆分、
`themes.py`、`[ui] theme`、`/theme` 命令、Neon 九层环与角色画布均已完成。
定向回归 `tests/ui tests/commands tests/config tests/resident` 共 **1185 passed, 1 skipped**；
全量回归（排除本机安装器环境导致的 update 渠道用例）**5879 passed, 3 skipped**；
最终视觉调优后定向回归 **458 passed**（ui/theme/config/reactor）。
最终行数：boot_animation 389 / boot_canvas 360 / boot_reactor 278 / settings 894 /
config_specs 878 / cli 863，均低于 900 行门禁。
**验收记录（2026-12-13）**：用户实机确认效果后合并 GitHub PR #20；随 `2.9.24` 发布。

## 2. 目标与非目标

### 2.1 目标

- 新增 `neon` 主题，视觉语言与 SVG、Neon Doctrine 一致：
  - 深渊黑承载画面；
  - 电光青为唯一主色；
  - 品红只做稀有强调；
  - 亮色带分层辉光，暗部保留结构材质。
- 新增 `/theme` 命令，支持查看、切换、预览与恢复默认。
- 启动动画按主题选择渲染器：
  - `jarvis`：保持当前蓝色方舟反应炉，零行为回归；
  - `neon`：按 SVG 的九层环、卫星、倒三角核心和青/品红角色重绘。
- 当前终端会话切换主题后立即生效；启动动画在下次启动时使用新主题。
- 配置持久化到 `~/.jarvis/settings.toml` 的 `[ui] theme`。
- 保留现有 120 列封顶、缩窗防折行、定格帧尺寸一致与非 TTY 降级。

### 2.2 非目标

- 本期不修改托盘 `[resident] particle_theme`、粒子风格或 Qt 绘制层。
- 本期不修改 Tk HUD 的 `THEME_TASK / THEME_CRAWL / THEME_IMAGE / THEME_COLLAB`。
- 本期不修改 `jarvis-desktop` 的 `dark / light / retro` 主题。
- 不引入外部字体、PNG/SVG 运行时解析或浏览器渲染。
- 不在启动动画中重放 SVG 的 SMIL；只复用其几何、配色与运动关系。
- 不做交互式主题选择器。`/theme` 使用确定性的参数命令，保证终端、管道与测试行为一致。

## 3. 现有实现与证据

| 能力 | 当前落点 | 现状 |
|---|---|---|
| 启动动画 | `agent/ui/boot_animation.py` | 765 行；Braille 画布、22fps、0.72 画布占比、小窗/大窗定格分流已具备 |
| 启动颜色 | `_color_for()` | 五档蓝色硬编码，无法表达品红/高亮/结构角色 |
| 启动几何 | `ReactorGeo` + `_draw()` | 经典三环、线圈、核心、三颗粒子；与 SVG 九层结构不同 |
| 托盘反应炉规格 | `agent/resident/reactor.py` | 已有 `RING_SPECS`、`SATELLITES`、`dash_segments()`，与 SVG 同源 |
| 托盘绘制 | `agent/resident/reactor_paint.py` | 已实现暗层、亮层、角色色、五层辉光、倒三角核心和卫星 |
| HUD 主题 | `agent/ui/hud_theme.py` | 已有 `HudTheme` 与四个舱主题，但语义不同于终端主题 |
| CLI 配色 | `agent/ui/cli.py` 等 | 大量 `blue/cyan/green/yellow/red/dim` 与十六进制硬编码 |
| 命令路由 | `agent/commands/router.py` | 精确表 + 前缀表；当前没有 `/theme` |
| 命令补全 | `agent/ui/slash_completer.py` | `SLASH_COMMANDS` 是补全与桌面命令目录的共同描述源 |
| 配置 | `agent/config/settings.py` | 893 行，已贴近 900 行门禁；UI 字段仍在主 dataclass |
| 配置真源 | `agent/config/config_specs.py` | 862 行；已有按域拆分 spec 的先例 |

关键约束：

- `boot_animation.py` 已 765 行，新增主题渲染器前必须先拆，不能继续堆到 900 行。
- `settings.py` 已 893 行，新增主题字段必须放独立 dataclass 基类。
- `config_specs.py` 已 862 行，新增主题 spec 应放独立模块，只在主表追加聚合。
- `cli.py` 已 837 行，主题应用逻辑应放独立模块，RichCLI 只保留少量委托。

## 4. 主题命名与命令契约

### 4.1 主题名

| 名称 | 定位 | 默认 |
|---|---|---|
| `jarvis` | 现有蓝色方舟反应炉与当前 CLI 配色 | 是 |
| `neon` | SVG + Neon Doctrine 的青/品红反应炉主题 | 否 |

不把新主题命名为 `reactor`，因为 `[resident] particle_style` 已使用 `reactor` 表示“绘制风格”，同名会让“主题”和“风格”混淆。

### 4.2 `/theme` 语法

| 命令 | 行为 |
|---|---|
| `/theme` | 显示当前主题、可用主题、各主题一句话说明与色板 |
| `/theme <name>` | 校验、持久化并立即切换当前 CLI；提示启动动画下次启动生效 |
| `/theme preview <name>` | 只渲染一个紧凑静态反应炉与色板，不落盘、不改当前主题 |
| `/theme reset` | 恢复 `jarvis` |
| `/theme help` | 显示用法 |

约束：

- 未知主题必须返回明确错误并列出可选值，不得静默回退后写入配置。
- `/theme` 不弹交互 picker，不读 stdin；桌面 slash bridge 不加入 `/theme` 白名单，避免与桌面自己的主题控件冲突。
- `/help` 与 `SLASH_COMMANDS` 都必须出现 `/theme`。
- 启动横幅的命令提示可加入 `/theme 主题`，但必须继续满足单行与动态面板宽度测试。

## 5. Neon Doctrine 视觉约束

### 5.1 三色纪律

- **深渊黑**：承载一切，不把终端背景强制改成纯黑；Rich 面板可使用深海军蓝底。
- **电光青**：唯一主色，负责环、标题、核心与大部分信息。
- **品红电流**：稀有强调，只用于关键刻度、定位弧、卫星与短下划线。
- 成功、警告、失败保持跨主题语义色，不随主色漂移。

### 5.2 语义色板

| Token | `neon` | 用途 | 来源 |
|---|---|---|---|
| `bg_deep` | `#01040a` | 最深背景/终端面板底 | SVG 背景外圈 |
| `bg_mid` | `#050d1c` | 面板与暗部 | SVG 背景中段 |
| `bg_center` | `#0a1830` | 核心附近背景 | SVG 背景中心 |
| `primary` | `#00d4ff` | 主色、标题、环 | Neon Doctrine |
| `primary_soft` | `#35e0ff` | 次亮环、核心辉光 | SVG |
| `primary_bright` | `#8deeff` | 扫过弧、核心描边 | SVG |
| `primary_dim` | `#0b4d66` | 次要标注、暗辉光 | 现有 TASK 主题 |
| `structure` | `#0f4d70` | 结构线 | SVG |
| `structure_dark` | `#0d3c5c` | 暗层机械环 | SVG |
| `tick` | `#1d6a92` | 刻度环 | SVG |
| `accent` | `#ff2d78` | 品红强调 | Neon Doctrine |
| `accent_soft` | `#ff7ba6` | 品红卫星柔光 | SVG |
| `text` | `#eefaff` | 主标题/正文 | SVG |
| `text_soft` | `#dff8ff` | 核心描边/高亮文字 | SVG |
| `dim` | `#5fc8e8` | 副标题、次要文字 | SVG |
| `core_top` | `#9df2ff` | 三角核心上亮部 | SVG |
| `core_bottom` | `#00b4e6` | 三角核心下暗部 | SVG |
| `ok` | `#33f0c0` | 成功语义 | 现有跨舱语义 |
| `warn` | `#ffb347` | 警告语义 | 现有跨舱语义 |
| `error` | `#ff4d6a` | 失败语义 | 现有跨舱语义 |

说明：SVG 使用 `#ff2d6f`，Neon Doctrine 使用 `#ff2d78`；两者属于同一品红谱系。主题统一采用 doctrine 的 `#ff2d78`，避免 CLI 与设计哲学出现两个“主强调色”。

### 5.3 终端材质降级

终端不能绘制 SVG 的径向背景、网格、扫描线与高斯模糊，因此只保留可读的结构语义：

- 辉光改为多层低强度圆环/圆盘叠加，不做模糊滤镜；
- 网格与扫描线不铺满 Braille 画布，避免压掉环和文字；
- 只保留四角稀疏氛围点与标题两侧品红短下划线；
- 每个 Braille 字符只能有一个前景色，角色冲突时按优先级选色。

角色优先级：

```text
accent > highlight > primary > structure > dim
```

同一 2×4 Braille 单元内只要存在高优先级亮像素，就使用该角色；亮度取该单元亮像素的最大值与平均值加权，延续现有渲染公式。

## 6. SVG 到启动动画的映射

### 6.1 共享规格真源

新增 `agent/reactor_spec.py`，从 `agent/resident/reactor.py` 抽出纯数据与纯函数：

```python
RingSpec
RING_SPECS
SATELLITES
dash_segments(dash, phase=0.0)
CORE_GLOW_RADIUS
CORE_OUTER_TRIANGLE
CORE_INNER_TRIANGLE
```

`agent/resident/reactor.py` 与 `agent/ui/boot_reactor.py` 都从这里导入。不得让 UI 反向依赖 `agent.resident`，也不得复制第二份半径、dash 与速度表。

### 6.2 九层环

| SVG 层 | 相对半径 | 线宽 | dash/角色 | 启动动画处理 |
|---|---:|---:|---|---|
| 外刻度环 | 0.372 | 0.014 | `1.2/4.8`，tick | 密齿点阵，慢速顺时针 |
| 品红定位弧 | 0.372 | 0.014 | `4/86`，accent | 四段品红，呼吸闪烁 |
| 机械环 A 暗层 | 0.311 | 0.044 | 不等长段，structure_dark | 先铺暗层 |
| 机械环 A 亮层 | 0.311 | 0.044 | 同 dash，primary | 逆时针 |
| A 高亮扫过弧 | 0.311 | 0.044 | `0/45/38/205/22/50`，highlight | 顺时针快转 |
| A 品红弧 | 0.311 | 0.044 | `160/24/20/156`，accent | 逆时针中速 |
| 结构细环 | 0.275 / 0.239 | 0.004 / 0.003 | 整圆，structure | 静态结构线 |
| 机械环 B | 0.211 | 0.025 | 碎段，primary | 顺时针 |
| 内刻度环 | 0.161 | 0.019 | `1.5/3.5`，tick | 快速反转 |
| 内部分段环 | 0.131 | 0.022 | 分段，primary | 逆时针 |

现有 `RING_SPECS` 已包含上述九层；启动动画直接复用，不再手写第二套表。

**终端最终映射**：44–80px 的 Braille 画布不足以同时分辨九层，直接把九层叠加会糊成一坨。若按 SVG 的 `r=134` 归一等比、以 0.42 为外刻度基准，则终端保留：

| 终端层 | 相对半径 | 角色 | 说明 |
|---|---:|---|---|
| 外刻度 | 0.42 | tick + accent | 点阵外圈 + 四段 24° 品红定位弧 |
| A 环青段 | 0.35 | segment | SVG 不等长机械段 |
| A 环高亮 | 0.35 | highlight | SVG 扫过弧 |
| A 环品红 | 0.35 | accent | SVG `160° + 20°` 长品红主强调 |
| B 环 | 0.255 | segment | 碎段机械环 |
| 内刻度 | 0.195 | tick | 稀疏点阵，围住核心 |
| 内分段环 | 0.155 | primary | 在 `erase_disc` 之后补画，填核心外围空档 |

极小画布（<60px）只保留外刻度 + A 青段 + A 品红；常规画布使用上述六条主层级。两条细整圆结构线在 Braille 分辨率下会变成噪点，不参与渲染；九层规格仍由共享真源维护，Qt 托盘继续全量绘制。

### 6.3 核心与卫星

- 核心辉光半径使用 SVG 的 `44/134` 比例映射到共享规格；
- 外三角使用倒三角三点，描边 `text_soft`；
- 内三角使用 `core_top → core_bottom` 的亮度方向；终端无法做线性渐变时，上两行偏亮、底点偏深；
- 三颗卫星沿 `0.311 / 0.211 / 0.372` 轨道运行，第三颗使用品红；
- 核心正上、正下方各保留一个青色呼吸点。

### 6.4 时间线

SVG 的旋转周期为 14–90 秒，直接照搬在 3.5 秒启动动画里几乎看不出运动。启动动画保留**方向与相对速度比**，统一乘以启动加速系数：

| 阶段 | 时间 | 画面 |
|---|---|---|
| 点火 | 0–0.8s | 外刻度与结构线先亮，分段环按 dash 逐段出现，核心由暗到亮 |
| 满功率 | 0.8–2.8s | 九层环按 SVG 方向反向/同向旋转，卫星运行，核心呼吸 |
| 收束 | 2.8–3.5s | 角速度缓出，核心稳定，标题与状态文字点亮 |
| 定格 | Live 退出后 | 使用固定 canonical phase 渲染静态帧，不取随机时刻 |

### 6.5 终端尺寸与性能

- 保留 Braille 2×4 像素映射、44–128px 画布与 `_CANVAS_RATIO = 0.72`；
- Neon 单独使用 `reserve_rows=10, canvas_ratio=0.80`，比经典主题多约 15–20% 像素，但不占满视口；
- 外环相对半径 0.372，在 128px 画布上约 47.6px，四周保留光晕与卫星余量；
- 线宽按共享规格换算，最小 1px；小于 1px 的结构线只降低强度，不丢失整层；
- 帧率保持 22fps，不提高刷新率；
- 单帧预算目标 `< 30ms`，超过时优先减少氛围点与核心辉光层，不缩小环层数量；
- 保留小窗静态反应炉、大窗 ASCII 艺术字的定格分流；大窗 Live 阶段仍播放完整反应炉，只有最终静态帧使用艺术字，避免缩窗 reflow。

## 7. 代码结构与文件落点

### 7.1 新增文件

| 文件 | 职责 |
|---|---|
| `agent/reactor_spec.py` | SVG 反应炉共享纯数据与 dash 算法 |
| `agent/ui/themes.py` | `CliTheme`、主题注册表、Rich/prompt_toolkit 适配 |
| `agent/ui/cli_theme.py` | RichCLI 主题应用、即时切换、prompt session 样式重建 |
| `agent/ui/boot_canvas.py` | 角色感知 Braille 画布与新增图元 |
| `agent/ui/boot_reactor.py` | `jarvis` 与 `neon` 两套反应炉帧绘制 |
| `agent/config/settings_theme.py` | `ThemeFields` dataclass 基类 |
| `agent/config/config_specs_ui.py` | `ui_theme` ConfigSpec 与主题 apply mode |
| `agent/commands/handlers/theme_commands.py` | `/theme` 处理器 |

### 7.2 必须先拆的大文件

`agent/ui/boot_animation.py` 拆分为：

- `boot_canvas.py`：画布、角色、图元、渲染；
- `boot_reactor.py`：两套反应炉绘制；
- `boot_animation.py`：时间线、Live、终端尺寸、定格帧与横幅编排。

`play_boot_animation()`、`_final_renderable()` 等既有公开/测试入口保留原路径与兼容签名，新增 `theme` 关键字参数：

```python
def play_boot_animation(
    console: Console | None,
    vendor: str,
    model: str,
    workdir: str,
    *,
    theme: str = "jarvis",
) -> bool: ...
```

`agent/ui/cli.py` 只增加：

- 构造时接收 `theme`；
- 委托 `cli_theme.py` 创建 Console/prompt 样式；
- `set_theme(name)` 委托；
- `banner()` 把主题传给启动动画。

`agent/config/settings.py` 改为继承独立主题字段，不新增主文件字段：

```python
class Settings(ResidentFields, ThemeFields):
    ...
```

### 7.3 主题数据结构

```python
@dataclass(frozen=True)
class CliTheme:
    name: str
    label: str
    description: str
    bg_deep: str
    bg_mid: str
    bg_center: str
    primary: str
    primary_soft: str
    primary_bright: str
    primary_dim: str
    structure: str
    structure_dark: str
    tick: str
    accent: str
    accent_soft: str
    text: str
    text_soft: str
    dim: str
    core_top: str
    core_bottom: str
    ok: str
    warn: str
    error: str
```

注册表提供：

```python
THEMES: dict[str, CliTheme]
DEFAULT_THEME = "jarvis"
theme_choices() -> tuple[str, ...]
get_theme(name: str) -> CliTheme
to_rich_theme(theme: CliTheme) -> rich.theme.Theme
to_prompt_toolkit_style(theme: CliTheme) -> prompt_toolkit.styles.Style
```

未知值只在**读取旧配置/启动降级**时回退 `jarvis`；`/theme <未知值>` 必须报错，不得把未知值写入配置。

### 7.4 角色感知画布

`BrailleCanvas` 从单亮度缓冲改为“亮度 + 角色”双缓冲：

```python
class PixelRole(IntEnum):
    DIM = 0
    STRUCTURE = 1
    PRIMARY = 2
    HIGHLIGHT = 3
    ACCENT = 4
```

新增图元：

```python
arc_segments(cx, cy, radius, segments, role, intensity, width)
line(x0, y0, x1, y1, role, intensity)
polygon(points, role, intensity, fill=False)
radial_glow(cx, cy, radius, role, intensity, layers)
```

渲染时仍只输出一个 Braille 字符与一个 Rich style；角色按第 5.3 节优先级选择。

## 8. 配置与生效

### 8.1 TOML

```toml
[ui]
boot_animation = true
theme = "jarvis"   # jarvis | neon
```

同步更新：

- `configs/settings.example.toml`
- `agent/configs/settings.example.toml`
- `agent/config/settings_domains.py`
- `agent/config/catalog.py` 的人话说明

### 8.2 ConfigSpec

`config_specs_ui.py` 提供一项：

```python
ConfigSpec(
    "ui_theme", "ui", "theme", "ui_theme", "enum",
    "终端主题",
    "切换启动反应炉与终端配色；当前会话即时生效，启动动画下次启动生效",
    apply_mode="ui_theme",
    choices=("jarvis", "neon"),
    default="jarvis",
)
```

`config_specs.py` 只追加导入与聚合，不把 spec 写进 863 行主表。

### 8.3 即时生效

`/theme` 走既有 `apply_config_patch()`，保证校验、外科式落盘、副作用账本与 `/undo` 一致。处理器在调用前注册一次性 `ui_theme` apply hook：

1. `apply_config_patch()` 写入 `[ui] theme` 并更新 `ctx.settings.ui_theme`；
2. hook 调用 `ctx.ui.set_theme(name)`；
3. hook 返回“当前终端已切换；启动动画下次启动生效”；
4. 处理器在 `finally` 注销 hook，避免跨命令残留。

为此在 `config_specs.py` 增加 `unregister_apply_hook(mode, fn)`；当前文件仍有 38 行余量，追加后不超过 900 行。

模型侧 `ConfigSet` 若没有注册 hook，则如实回执“已保存，重启后生效”，不会假装当前 CLI 已切换。

## 9. CLI 主题应用范围

### 9.1 Rich Console

`cli_theme.py` 创建 `rich.theme.Theme`，覆盖语义样式与现有内置样式别名：

```text
jarvis.primary / jarvis.dim / jarvis.accent / jarvis.rule
jarvis.ok / jarvis.warn / jarvis.error
cyan / blue / green / yellow / red / dim / bold
```

覆盖内置别名是为了让现有工具面板、表格、Markdown 与状态输出无需逐处改色；`neon` 下 `cyan/blue` 映射到电光青，`magenta` 只用于稀有强调。

### 9.2 prompt_toolkit

补全菜单、命令名、描述、选中项与滚动条从主题 token 生成。`/theme` 切换后重建 `PromptSession`，保留 `InMemoryHistory` 与 key bindings，不丢失当前输入历史。

### 9.3 思考面板

`ThinkingPanel` 当前硬编码 `#6a7a8a / #3a4a5a`。改为语义样式：

```text
jarvis.thinking.text
jarvis.thinking.border
```

样式由 Console theme 提供，思考面板不直接依赖具体主题名。

### 9.4 不改范围

- `hud_theme.py` 保持现有四舱；
- `resident` 保持 `jarvis/friday`；
- `jarvis-desktop` 保持 `dark/light/retro`；
- 语义色 `ok/warn/error` 在所有主题中保持一致。

## 10. 测试矩阵

### 10.1 主题注册表

`tests/ui/test_theme_registry.py`：

- 默认主题为 `jarvis`；
- `jarvis` 与 `neon` 均存在；
- 未知值读取回退 `jarvis`；
- `neon` 同时具备电光青与品红，语义色不为空；
- Rich/prompt_toolkit 适配不抛异常。

### 10.2 共享反应炉规格

`tests/test_reactor_spec.py`：

- `RING_SPECS` 九层数量与半径顺序；
- SVG dash 数组转换结果；
- 三角核心为倒三角；
- resident 导入共享规格后现有反应炉测试全绿。

### 10.3 启动动画

`tests/ui/test_boot_canvas.py`：

- 角色优先级；
- 同一 Braille 单元品红优先；
- 新增图元不越界；
- 渲染仍为 U+2800–U+28FF。

`tests/ui/test_boot_reactor_neon.py`：

- 九层环均被绘制；
- 品红角色像素存在但数量受控；
- 核心、卫星与三角核心存在；
- 固定 phase 输出可复现；
- 44px 与 128px 画布均不越界。

`tests/ui/test_boot_banner.py` 保留并扩展：

- `jarvis` 默认输出不变；
- `neon` 小窗定格保留反应炉；
- 大窗仍走 ASCII 艺术字；
- 定格帧与动画最后一帧几何一致；
- 80 列不折行；
- 非 TTY/异常路径仍回退紧凑横幅。

### 10.4 `/theme`

`tests/commands/test_theme_commands.py`：

- 裸 `/theme` 列出当前与可选主题；
- `/theme neon` 落盘并调用 `ui.set_theme("neon")`；
- `/theme preview neon` 不落盘、不切换；
- `/theme reset` 恢复 `jarvis`；
- 未知值报错且不写配置；
- 写入失败时运行时主题不改变；
- `/undo` 可恢复上一主题。

### 10.5 配置

`tests/config/test_ui_theme.py`：

- `[ui] theme` TOML 映射；
- 默认值与 enum choices；
- ConfigSpec 聚合后 `/config list` 可见；
- 非法旧配置回退 `jarvis`；
- `settings.py` 与 `config_specs.py` 不超过 900 行。

### 10.6 CLI

`tests/ui/test_cli_theme.py`：

- Console theme 含语义样式；
- `set_theme()` 即时切换；
- prompt session 重建后历史不丢；
- 思考面板使用语义样式；
- 无 Rich/prompt_toolkit 时仍可运行。

## 11. 实施顺序

### P0：共享规格与拆分

1. 新建 `agent/reactor_spec.py`；
2. resident 改为导入共享规格，保持测试全绿；
3. 拆 `boot_animation.py` 为 canvas/reactor/orchestrator；
4. 不改变任何视觉输出。

### P1：主题注册表与配置

1. 新建 `themes.py`、`settings_theme.py`、`config_specs_ui.py`；
2. 接入 Settings、TOML 映射、ConfigSpec 与示例配置；
3. 完成主题注册表与配置测试。

### P2：`/theme` 与 CLI 即时切换

1. 新增 handler、router、补全与帮助；
2. 接入 `cli_theme.py`；
3. 完成命令、撤销与 prompt session 测试。

### P3：Neon 启动反应炉

1. 角色感知画布；
2. SVG 九层环、核心、卫星与时间线；
3. 小窗/大窗定格帧主题化；
4. 性能与 80/120/180 列回归。

### P4：文档与实机验收

1. 更新 `docs/architecture/07-UI层.md`、`USER_GUIDE.md`、README；
2. 更新 AOCI；
3. Windows Git Bash、PowerShell、cmd 三种终端实机走查；
4. 全量测试、L3 审查、双远程发布。

## 12. 验收标准

- `/theme`、`/theme neon`、`/theme preview neon`、`/theme reset` 行为符合契约；
- `[ui] theme` 持久化，重启后保持；
- `jarvis` 默认主题的启动动画与当前版本视觉一致；
- `neon` 启动动画能辨认出 SVG 的外刻度、A/B 机械环、内刻度、内分段环、三卫星与倒三角核心；
- 品红只出现在定位弧、A 环品红弧、第三颗卫星与标题短下划线；
- 小窗定格帧与动画最后一帧尺寸一致；
- 大窗定格仍不折行，缩回 80 列后画面整齐；
- 22fps 下单帧目标 `< 30ms`；
- 非 TTY、窄终端、无 Rich、动画异常均能回退；
- 全量测试通过，新增测试不依赖本机字体或 GUI；
- `boot_animation.py`、`settings.py`、`config_specs.py`、`cli.py` 均不超过 900 行。

## 13. 风险与回滚

| 风险 | 处理 |
|---|---|
| Braille 单字符无法逐点着色 | 角色优先级 + 单元最大/平均亮度，不承诺 SVG 级逐像素混色 |
| 现有 CLI 硬编码颜色过多 | 用 Rich Theme 覆盖内置别名，避免逐文件替换 |
| 主题与 resident/HUD 语义混淆 | 本期明确只管终端，不联动其他表面 |
| 大文件继续膨胀 | 先拆再写，所有新增模块单一职责 |
| Neon 画面过密 | 画布仍限 128px；暗层降强度，氛围点有上限 |
| 终端颜色能力不足 | `NO_COLOR`/非真彩时按亮度降级为单色，不影响字符结构 |
| 切换后 prompt 样式未刷新 | 重建 PromptSession，并保留历史 |
| 主题切换写入失败 | 沿用 `apply_config_patch()` 原子回写，运行时不变 |

回滚方式：

- `/theme jarvis` 立即恢复默认；
- 删除 `[ui] theme` 后启动会回退 `jarvis`；
- Neon 渲染器异常时，编排器回退经典反应炉；
- 代码级可单独 revert `boot_reactor.py` 的 Neon 分支，不影响共享规格与 `/theme` 基础能力。

## 14. 人工走查清单

1. 默认配置启动，确认与当前版本一致；
2. `/theme preview neon`，确认色板与紧凑反应炉；
3. `/theme neon`，确认当前 CLI 立即换色；
4. 退出并重新启动，确认 Neon 启动动画与定格帧；
5. 在 80、120、180 列终端分别启动，再缩放窗口；
6. 在 Git Bash、PowerShell、cmd 各跑一次；
7. 验证 `/theme reset` 与 `/undo`；
8. 验证非 TTY、`--no-boot` 与异常降级；
9. 记录单帧耗时与启动总时长；
10. 确认托盘、HUD、桌面主题未被改变。

## 15. 设计来源

- `assets/jarvis-reactor-header.svg`：九层环、dash、卫星、倒三角核心、配色与运动方向；
- `docs/assets/posters/jarvis-cyberpunk-design-philosophy.md`：三色纪律、空间分区、辉光与材质、字体节奏和工艺标准；
- `agent/resident/reactor.py`：已验证的 SVG 参数化；
- `agent/resident/reactor_paint.py`：角色色与无滤镜辉光实现；
- `agent/ui/boot_animation.py`：终端 Braille、尺寸自适应与定格帧约束；
- `agent/ui/hud_theme.py`：现有语义色与跨舱主题边界。
