"""反应炉纯模型单测：环段归一化、相位推进、电平响应与主题回退。

@author aceFelix
@since 2026-12-12
"""

from __future__ import annotations

import math

from agent.resident.reactor import RING_SPECS, SATELLITES, ReactorField, dash_segments


def test_dash_segments_are_normalized_to_360():
    """SVG dash 数组无论总和多少，都必须映射到 360° 环周。"""
    segments = dash_segments((1.2, 4.8), phase=0.0)
    assert segments
    assert all(0.0 <= start < 360.0 for start, _ in segments)
    assert all(0.0 < span <= 360.0 for _, span in segments)
    # 1.2° 刻度 + 4.8° 间隔沿 360° 重复 60 次，可见刻度总长 72°。
    assert math.isclose(sum(span for _, span in segments), 72.0, rel_tol=1e-6)


def test_empty_dash_is_a_full_ring():
    assert dash_segments(()) == [(0.0, 360.0)]


def test_ring_layers_have_fixed_segment_shape():
    """环层数量固定，模型不会随帧生成新层。"""
    field = ReactorField(360)
    assert len(RING_SPECS) == 9
    assert len(field.phases) == len(RING_SPECS)
    for index, spec in enumerate(RING_SPECS):
        segments = field.ring_segments(index)
        assert segments
        assert all(0.0 <= start < 360.0 for start, _ in segments)
        assert all(0.0 < span <= 360.0 for _, span in segments)
        if not spec.dash:
            assert segments == [(0.0, 360.0)]


def test_step_advances_ring_and_satellite_phases():
    field = ReactorField(360)
    ring_before = list(field.phases)
    satellite_before = list(field.satellite_phases)
    field.step(0.2, 0.0, "listening")
    assert any(a != b for a, b in zip(field.phases, ring_before))
    assert any(a != b for a, b in zip(field.satellite_phases, satellite_before))
    assert all(0.0 <= phase < 360.0 for phase in field.phases)
    assert len(SATELLITES) == len(field.satellite_phases)


def test_level_expands_rings_and_core():
    quiet = ReactorField(360)
    loud = ReactorField(360)
    assert loud.ring_scale(1, 1.0, "speaking") > quiet.ring_scale(1, 0.0, "speaking")
    assert loud.core_scale(1.0, "speaking") > quiet.core_scale(0.0, "speaking")
    assert loud.ring_alpha(1, 1.0, "speaking") >= quiet.ring_alpha(1, 0.0, "speaking")


def test_thinking_disables_audio_expansion_but_keeps_motion():
    field = ReactorField(360)
    assert field.ring_scale(1, 1.0, "thinking") == 1.0
    before = field.phases[1]
    field.step(0.2, 1.0, "thinking")
    assert field.phases[1] != before
    assert field.core_scale(1.0, "thinking") > 0.0


def test_theme_switch_and_fallback():
    field = ReactorField(360, "friday")
    assert field.theme == "friday"
    field.set_theme("unknown")
    assert field.theme == "jarvis"
    assert field.color == (79, 195, 247)


def test_scale_is_relative_to_360_baseline():
    assert ReactorField(360).scale == 1.0
    assert ReactorField(180).scale == 0.5
