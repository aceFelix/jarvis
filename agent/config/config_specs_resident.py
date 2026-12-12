"""常驻托盘形态（v2.7）的可改配置项（10 项）。

为什么单独一个模块（同 `config_specs_llm.py` 的先例）：
`config_specs.py` 已贴近 900 行门禁，一个配置域塞不进去；本模块只有数据，
解析/校验/落盘分派全在既有链路（`config_kinds` / `config_store`），不新增逻辑。

分级口径（与计划文档 A.2 一致）：
- `enabled` / `wake_on_start` 涉及「常驻本体与麦克风常开」，归 confirm；
- `particle_*` / `idle_hide_seconds` / `default_terminal` 是纯表达层，归 auto；
- `particle_*` 是 Qt 装配期快照（改完需重启常驻进程），故 restart；
  其余项运行期现读，归 live。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from agent.config.config_specs import (
    APPLY_LIVE,
    APPLY_RESTART,
    TIER_CONFIRM,
    ConfigSpec,
)

#: 终端选择器的可选值（与 launcher 的探测顺序一致）
TERMINAL_CHOICES: tuple[str, ...] = (
    "auto", "cmd", "powershell", "pwsh", "gitbash", "wt",
)

RESIDENT_SPECS: tuple[ConfigSpec, ...] = (
    ConfigSpec(
        "resident_enabled", "resident", "enabled", "resident_enabled", "bool",
        "常驻托盘开关", "开启后可用 python -m agent.resident 常驻托盘（关=完全回到现状）",
        tier=TIER_CONFIRM, apply_mode=APPLY_RESTART, default=False,
    ),
    ConfigSpec(
        "resident_wake_on_start", "resident", "wake_on_start",
        "resident_wake_on_start", "bool",
        "常驻即语音待命", "开启后托盘启动即进入唤醒待命（麦克风常开，耗电与隐私自担）",
        tier=TIER_CONFIRM, apply_mode=APPLY_RESTART, default=False,
    ),
    ConfigSpec(
        "particle_theme", "resident", "particle_theme", "resident_particle_theme", "enum",
        "粒子主题", "反应炉颜色：jarvis=电光蓝 / friday=荧光绿",
        apply_mode=APPLY_RESTART, choices=("jarvis", "friday"), default="jarvis",
    ),
    ConfigSpec(
        "particle_style", "resident", "particle_style",
        "resident_particle_style", "enum",
        "粒子风格", "reactor=SVG 风格反应炉 / particles=现有三层粒子",
        apply_mode=APPLY_RESTART, choices=("reactor", "particles"), default="reactor",
    ),
    ConfigSpec(
        "particle_size", "resident", "particle_size", "resident_particle_size", "int",
        "反应炉直径（px）", "粒子窗口边长；越大越好看也越吃 CPU，上限 480",
        apply_mode=APPLY_RESTART, lo=120, hi=480, default=360,
    ),
    ConfigSpec(
        "particle_fps", "resident", "particle_fps", "resident_particle_fps", "int",
        "粒子帧率", "透明窗口走软件合成，超过 30 会打满 CPU，上限即 30",
        apply_mode=APPLY_RESTART, lo=10, hi=30, default=30,
    ),
    ConfigSpec(
        "idle_hide_seconds", "resident", "idle_hide_seconds",
        "resident_idle_hide_seconds", "float",
        "静默隐藏秒数", "这么久没说话就把粒子窗口彻底藏起来（隐藏即停表，不占 CPU）",
        apply_mode=APPLY_LIVE, lo=0.0, hi=60.0, default=3.0,
    ),
    ConfigSpec(
        "default_terminal", "resident", "default_terminal", "resident_default_terminal",
        "enum",
        "默认终端", "桌面快捷方式用哪种终端打开；auto=按 cmd→powershell→pwsh→gitbash→wt 探测",
        apply_mode=APPLY_LIVE, choices=TERMINAL_CHOICES, default="auto",
    ),
    ConfigSpec(
        "default_workdir", "resident", "default_workdir", "resident_default_workdir", "str",
        "终端启动目录", "桌面快捷方式打开终端的目录；空 = 沿用全局 workdir 解析",
        apply_mode=APPLY_LIVE, default="",
    ),
    ConfigSpec(
        "log_max_kb", "resident", "log_max_kb", "resident_log_max_kb", "int",
        "常驻日志上限（KB）", "resident.log 超过这个大小就轮转一份 .1 备份",
        apply_mode=APPLY_LIVE, lo=64, hi=10240, default=512,
    ),
)

__all__ = ["RESIDENT_SPECS", "TERMINAL_CHOICES"]
