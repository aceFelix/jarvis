"""终端主题的可改配置项（独立模块，避免继续膨胀主 spec 表）。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

from agent.config.config_specs import ConfigSpec

#: 终端主题的生效方式：由宿主注册一次性 hook 后即时切换 Console。
UI_THEME_APPLY = "ui_theme"

UI_SPECS: tuple[ConfigSpec, ...] = (
    ConfigSpec(
        "ui_theme", "ui", "theme", "ui_theme", "enum",
        "终端主题",
        "切换启动反应炉与终端配色；当前会话即时生效，启动动画下次启动生效",
        apply_mode=UI_THEME_APPLY,
        choices=("jarvis", "neon"),
        default="jarvis",
    ),
)


__all__ = ["UI_SPECS", "UI_THEME_APPLY"]
