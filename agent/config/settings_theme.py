"""终端主题字段。

单独成 dataclass 基类的原因与 ``settings_resident.py`` 相同：``settings.py``
已到 900 行门禁，新增主题配置不允许继续堆入主类。继承后 ``Settings`` 对外仍是
扁平属性 ``settings.ui_theme``，TOML 映射见 ``settings_domains.py``。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ThemeFields:
    """终端主题相关的扁平配置字段。"""

    #: 终端主题名；未知旧值在主题注册表读取时回退 jarvis。
    ui_theme: str = "jarvis"


__all__ = ["ThemeFields"]
