"""共享反应炉规格测试：终端启动动画与托盘绘制必须使用同一真源。

@author aceFelix
@since 2026-12-13
"""

from __future__ import annotations

from agent.reactor_spec import (
    CORE_INNER_TRIANGLE,
    CORE_OUTER_TRIANGLE,
    RING_SPECS,
    SATELLITES,
    dash_segments,
)


def test_ring_specs_cover_svg_nine_layers_in_descending_order():
    """九层环按 SVG 半径从外到内排列，避免两套绘制各自漂移。"""
    assert len(RING_SPECS) == 9
    radii = [spec.radius for spec in RING_SPECS]
    assert radii == sorted(radii, reverse=True)
    assert radii[0] == 0.372
    assert radii[-1] == 0.131


def test_dash_segments_are_normalized_to_360_degrees():
    """dash 数组加间隔后应覆盖整圈；相位只改变起点，不改变总跨度。"""
    segments = dash_segments((38, 7, 20, 7, 55, 7, 16, 7, 70, 7, 30, 7, 42, 7, 33, 7), 31.0)
    assert segments
    total = sum(span for _, span in segments)
    # 可见段总和 304；间隔 7×8=56，两者相加正好 360。
    assert abs(total - 304.0) < 1e-6
    assert all(0 <= start < 360 for start, _ in segments)


def test_empty_dash_means_full_circle():
    assert dash_segments(()) == [(0.0, 360.0)]


def test_satellites_keep_three_orbits_and_one_magenta_point():
    assert len(SATELLITES) == 3
    assert sum(1 for *_rest, accent in SATELLITES if accent) == 1


def test_core_is_inverted_triangle_with_smaller_inner_triangle():
    assert CORE_OUTER_TRIANGLE[0][1] > 0
    assert CORE_OUTER_TRIANGLE[1][1] < 0
    assert CORE_OUTER_TRIANGLE[2][1] < 0
    outer_width = CORE_OUTER_TRIANGLE[1][0] - CORE_OUTER_TRIANGLE[2][0]
    inner_width = CORE_INNER_TRIANGLE[1][0] - CORE_INNER_TRIANGLE[2][0]
    assert inner_width < outer_width
