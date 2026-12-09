"""粒子模型单测：数量/角度推进/电平外扩/思考态不扩散/主题切换。"""

from __future__ import annotations

import math

from agent.resident.particles import THEME_COLORS, ParticleField, ThinkingHold


def test_particle_count_and_initial_radius():
    field = ParticleField(360, "jarvis")
    assert len(field.particles) == 48 + 68 + 44
    # 初始 radius 为 0（step 后才算出实际半径）
    assert all(p.radius == 0.0 for p in field.particles)


def test_step_advances_angles_and_computes_radius():
    field = ParticleField(360, "jarvis")
    before = [p.angle for p in field.particles]
    field.step(0.1, 0.0, "listening")
    after = [p.angle for p in field.particles]
    assert any(abs(a - b) > 1e-6 for a, b in zip(after, before))
    assert all(p.radius > 0 for p in field.particles)


def test_level_expands_particles_more():
    quiet = ParticleField(360, "jarvis")
    loud = ParticleField(360, "jarvis")
    quiet.step(0.1, 0.0, "speaking")
    loud.step(0.1, 1.0, "speaking")
    assert sum(p.radius for p in loud.particles) > sum(p.radius for p in quiet.particles)


def test_thinking_does_not_expand_with_level():
    """思考态还没出声：电平外扩应关闭（转速加快代替）。"""
    field = ParticleField(360, "jarvis")
    field.step(0.1, 1.0, "thinking")
    # thinking 下 expand=0，半径应等于 base_radius
    for p in field.particles:
        assert math.isclose(p.radius, p.base_radius, rel_tol=1e-6)


def test_thinking_wave_is_horizontal_and_bounded():
    """思考态应把粒子映射到横向电磁波，x 覆盖窗口、y 保持在中心带内。"""
    field = ParticleField(360, "jarvis")
    field.step(0.1, 0.0, "thinking")
    path = field.wave_path(0)
    points = field.wave_points()

    assert len(path) == 72
    assert path[0][0] == 0.0 and path[-1][0] == 1.0
    assert all(0.30 < y < 0.70 for _, y in path)
    assert len(points) == len(field.particles)
    assert all(0.0 <= x <= 1.0 and 0.30 < y < 0.70 for x, y, _ in points)


def test_thinking_wave_phase_advances():
    field = ParticleField(360, "jarvis")
    field.step(0.1, 0.0, "thinking")
    before = field.wave_path(0)[10][1]
    field.step(0.1, 0.0, "thinking")
    after = field.wave_path(0)[10][1]
    assert before != after


def test_thinking_hold_keeps_wave_visible_after_fast_reply():
    """推理很快时，thinking 结束后仍至少保留一小段电磁波。"""
    hold = ThinkingHold(min_seconds=1.2)
    hold.observe("thinking", 10.0)
    assert hold.resolve("speaking", 10.5) == "thinking"
    assert hold.resolve("speaking", 11.3) == "speaking"
    hold.observe("listening", 20.0)
    assert hold.resolve("listening", 20.1) == "listening"


def test_theme_switch_and_fallback():
    field = ParticleField(360, "jarvis")
    assert field.color == THEME_COLORS["jarvis"]
    field.set_theme("friday")
    assert field.color == THEME_COLORS["friday"]
    field.set_theme("unknown")
    assert field.color == THEME_COLORS["jarvis"]


def test_core_radius_grows_with_level():
    field = ParticleField(360, "jarvis")
    assert field.core_radius(1.0) > field.core_radius(0.0)


def test_ripples_spawn_and_expand_on_loud_level():
    """说话时从核心发出声波环，且半径逐帧增长。"""
    field = ParticleField(360, "jarvis")
    field.step(0.1, 1.0, "speaking")
    assert field.ripples, "高电平应生成声波环"
    first = field.ripples[0]
    field.step(0.1, 1.0, "speaking")
    assert field.ripples[0] > first, "声波环应向外扩散"
    assert all(0.10 <= r <= 0.52 for r in field.ripples)


def test_quiet_does_not_spawn_ripples():
    field = ParticleField(360, "jarvis")
    for _ in range(10):
        field.step(0.1, 0.0, "listening")
    assert field.ripples == []


def test_thinking_does_not_spawn_ripples():
    """思考态还没出声，不应出现声波环。"""
    field = ParticleField(360, "jarvis")
    for _ in range(10):
        field.step(0.1, 1.0, "thinking")
    assert field.ripples == []
