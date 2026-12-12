"""常驻托盘形态（v2.7）的配置字段：`Settings` 的 dataclass 基类。

为什么独立成文件
----------------
`settings.py` 已到 900 行单文件上限（code-structure 规则），新增一个配置域
不允许继续往里堆。dataclass 继承后，`Settings` 的字段、`with_overrides`
（`Settings(**{**self.__dict__, **data})`）与 TOML 映射（`settings_domains`）
全部照旧工作——对外仍是扁平属性 `settings.resident_enabled`，不搞嵌套对象。

字段与 `[resident]` 表的映射见 `settings_domains.FLAT_DOMAINS`；
可代改元数据见 `config_specs_resident.RESIDENT_SPECS`。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ResidentFields:
    """`[resident]` 域的 Settings 字段（全部带默认值，保持 dataclass 继承约束）。

    默认值取向：常驻形态默认**关闭**。不装 extras、不开开关时，进程行为与
    现状完全一致——新能力只在显式启用后生效。
    """

    # 总开关：false 时 `python -m agent.resident` 直接退出，零副作用
    resident_enabled: bool = False
    # 常驻即进入语音待命（显式开启；麦克风常开的隐私/耗电成本由用户知情选择）
    resident_wake_on_start: bool = False
    # 粒子主题：jarvis=电光蓝 / friday=荧光绿（菜单切换时同步语音模式）
    resident_particle_theme: str = "jarvis"
    # 粒子风格：reactor=SVG 风格反应炉 / particles=现有三层粒子
    resident_particle_style: str = "reactor"
    # 反应炉直径（px）；上限在 ConfigSpec 里声明（480）
    resident_particle_size: int = 360
    # 动画帧率；上限 30（透明窗口走软件合成，高帧率会打满 CPU）
    resident_particle_fps: int = 30
    # 静默多少秒后彻底隐藏粒子窗口（hide 而非透明，隐藏即停表）
    resident_idle_hide_seconds: float = 3.0
    # 终端启动器默认项：auto 表示按 cmd→powershell→pwsh→gitbash→wt 探测
    resident_default_terminal: str = "auto"
    # 终端启动目录；空 = 复用现有 workdir 解析（~/.jarvis 配置）
    resident_default_workdir: str = ""
    # resident.log 轮转阈值（KB）；超出后保留一份 .1 备份
    resident_log_max_kb: int = 512
