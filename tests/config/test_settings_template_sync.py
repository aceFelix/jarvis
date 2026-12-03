"""settings.example.toml 两份模板同步与关键节存在性。

背景（2026-12-03）：仓库根 `configs/settings.example.toml`（用户复制的样板 +
release contract 的校验对象）与包内 `agent/configs/settings.example.toml`
（wheel 打包，且被 `load_settings` 当作「零项目配置」时的项目层）长期分叉：
根那份多了 `[resident]` / `[percept]` 与 delegate 键，包内那份多了 checkpoint /
crawl / visualization / repair / update 等节，`stt.silence_seconds` 两边也不一致。
这里把「逐字一致 + 可解析 + 关键节不丢」落成用例，避免改一处漏一处再次语义分叉
（models.example.toml 已有同类守卫）。

@author aceFelix
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from agent.config.settings import Settings

_REPO = Path(__file__).resolve().parents[2]
_PKG = _REPO / "agent" / "configs" / "settings.example.toml"
_ROOT = _REPO / "configs" / "settings.example.toml"


def test_settings_templates_stay_identical() -> None:
    """仓库根与包内两份模板必须逐字一致（打包只用包内那份，根那份是样板）。"""
    assert _ROOT.read_text(encoding="utf-8") == _PKG.read_text(encoding="utf-8")


def test_template_parses_and_keeps_core_sections() -> None:
    """模板必须可解析，且关键配置节不因两份合并时的取舍被丢掉。"""
    data = tomllib.loads(_PKG.read_text(encoding="utf-8"))
    for section in (
        "resident",
        "percept",
        "realtime_talk",
        "checkpoint",
        "visualization",
        "repair",
        "maintenance",
    ):
        assert section in data, f"模板缺少 [{section}] 节"
    assert "notify_budget" in data["policy"], "模板缺少 [policy.notify_budget] 节"
    assert "delegate_enabled" in data["realtime_talk"], "模板缺少语音委派键"


def test_stt_silence_matches_dataclass_default() -> None:
    """模板里的 VAD 断句时长必须与 Settings 默认一致（文档口径同为 1.5 秒）。"""
    data = tomllib.loads(_PKG.read_text(encoding="utf-8"))
    assert data["stt"]["silence_seconds"] == Settings().stt_silence_seconds


def test_resident_and_delegate_defaults_are_off() -> None:
    """常驻与语音委派默认关：不装 extras、不开开关时进程行为与现状一致。"""
    data = tomllib.loads(_PKG.read_text(encoding="utf-8"))
    assert data["resident"]["enabled"] is False
    assert data["resident"]["wake_on_start"] is False
    assert data["realtime_talk"]["delegate_enabled"] is False
