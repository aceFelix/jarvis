"""自配置层真源表测试（阶段 12 P1）。

这张表一旦写错，后果都是**静默**的，所以每条都盯一个静默失败：

1. **``attr`` 拼错**：``setattr`` 会在 Settings 上凭空造一个新属性，落盘也"成功"，
   运行时却读的还是旧字段——用户改了音量没反应，日志里一句错都没有。第一条用例
   就是把 spec 的每个 ``attr`` 拿去和 ``dataclasses.fields(Settings)`` 对表。
2. **``apply_mode`` 标错**：``[policy.notify_budget]`` 那四项看着像现读，其实
   ``get_budget()`` 是懒建单例——标成 ``live`` 就是"只落盘不生效"。
3. **``kind`` 太松**：入参是模型给的 JSON，``tts_volume="50"`` 这种脏值必须拒。
4. **禁改项漏登记**：``api_key`` / ``sandbox_*`` 被漏掉就等于模型能给自己提权。

@author aceFelix
"""

from __future__ import annotations

import dataclasses
import re

import pytest

from agent.config.config_specs import (
    APPLY_LLM,
    APPLY_LIVE,
    APPLY_PERCEPT,
    APPLY_POLICY,
    APPLY_RESCHEDULE,
    APPLY_RESTART,
    CONFIG_SPECS,
    FORBIDDEN_SPECS,
    SPEC_BY_KEY,
    STORE_MODELS,
    STORE_SETTINGS,
    STORES,
    TIER_AUTO,
    TIER_CONFIRM,
    TIER_FORBIDDEN,
    clear_apply_hooks,
    clear_change_listeners,
    forbidden_fix,
    forbidden_reason,
    get_spec,
    human_value,
    list_specs,
    notify_changed,
    read_value,
    register_apply_hook,
    register_change_listener,
    run_apply_hooks,
    save_value,
    validate_value,
)
from agent.config.settings import Settings
from agent.config.config_specs_ui import UI_THEME_APPLY


def test_enum_specs_declare_choices():
    """声明 kind="enum" 就必须给 choices。

    没有可选值列表，校验只能放行任意字符串——那不是"宽松"，是这条校验压根不存在，
    而 label/hint 又会告诉用户"这是个选项字段"，比不做更误导。
    """
    for spec in CONFIG_SPECS:
        if spec.kind == "enum":
            assert spec.choices, f"{spec.key} 是 enum 却没有 choices"


def test_every_declared_kind_has_a_zero_value():
    """每种 kind 都要在 _KIND_ZERO 里有回退值，否则读侧缺失时会 KeyError。"""
    from agent.config.config_specs import _KIND_ZERO

    for spec in CONFIG_SPECS:
        assert spec.kind in _KIND_ZERO, f"{spec.key} 的 kind={spec.kind} 没有零值"


def test_store_is_declared_for_every_spec():
    """store 决定落盘去 settings.toml 还是 models.toml；默认必须落在 STORES 里。"""
    for spec in CONFIG_SPECS:
        assert spec.store in STORES, f"{spec.key} 的 store={spec.store} 不合法"


def test_models_store_covers_exactly_the_model_domain():
    """落在 models.toml 的就是那 7 项，一个不多一个不少。

    钉住集合而不是数量：将来往任一边加字段，这条会提醒"先确认它归哪个文件"，
    而 `store` 默认值是 settings——漏改就会把模型字段写进 settings.toml。

    2026-12-08 起 `models`（`[llm.models]` 静态内置表）已删除：内置清单改为运行时
    从阿里云百炼拉取最新前 10（见 agent/llm/builtin_models.py）。
    """
    from agent.config.config_specs import STORE_MODELS

    models_keys = {s.key for s in CONFIG_SPECS if s.store == STORE_MODELS}
    assert models_keys == {
        "vendor", "model", "max_tokens", "temperature",
        "enable_thinking", "thinking_budget", "custom_models",
    }

_SETTINGS_FIELDS = {f.name for f in dataclasses.fields(Settings)}


# ---- 真源表自身的形状 ----


def test_every_attr_exists_on_settings():
    """每个 spec 的 ``attr`` 必须是 Settings 的真实字段（防静默造出假字段）。"""
    bad = [(s.key, s.attr) for s in CONFIG_SPECS if s.attr not in _SETTINGS_FIELDS]
    assert bad == [], f"这些 attr 在 Settings 上不存在（拼错了？）: {bad}"


def test_section_field_matches_the_real_toml_mapping():
    """``(section, field)`` 必须与 ``settings_domains`` 的真实映射对得上。

    写错段落同样是**没有任何报错**的失败：值落进 settings.toml 里一个没人读的地方，
    重启后静默无效——用户说"改了没用"，日志却一路全绿。所以这条把 spec 表和
    ``settings_domains`` 这两份真源直接对账（含 ``[policy.notify_budget]`` 那种
    两级嵌套的表）。
    """
    from agent.config.settings_domains import FLAT_DOMAINS, SUB_TABLES

    real: dict[tuple[str, str], str] = {}
    for entry in FLAT_DOMAINS:
        if len(entry) == 2:                       # (section, ((field, attr), ...))
            section, fields = entry
        else:                                     # (top, sub, ((field, attr), ...))
            top, sub, fields = entry
            section = f"{top}.{sub}"
        for field_name, attr in fields:
            real[(section, field_name)] = attr
    for top, sub, fields in SUB_TABLES:
        for field_name, attr in fields:
            real[(f"{top}.{sub}", field_name)] = attr

    bad = [
        (
            s.key,
            f"[{s.section}] {s.field}",
            f"spec={s.attr} 实际={real.get((s.section, s.field))}",
        )
        for s in CONFIG_SPECS
        # 只校验 settings.toml 那一族；models 族的形状由下面那条单独校验
        # （它们的键在 MODEL_TOP_KEYS 里，不在 settings_domains 的映射表里）。
        if s.store == STORE_SETTINGS and real.get((s.section, s.field)) != s.attr
    ]
    assert bad == [], f"段落/字段名与真实映射对不上（值会被写进没人读的地方）: {bad}"


def test_model_store_specs_match_models_toml_keys():
    """落在 models.toml 的项，键名必须真的归 models_config 管。

    两条都要成立：section 是 `llm` 族、field 出现在 MODEL_TOP_KEYS 里
    （`[llm.models]` / `[llm.custom_models.*]` 这类表结构除外，它们由表块写入）。
    """
    from agent.config.models_config import MODEL_TOP_KEYS

    table_like = {"custom_models"}   # 表结构，不做顶层标量键校验
    for spec in CONFIG_SPECS:
        if spec.store != STORE_MODELS:
            continue
        assert spec.section.startswith("llm"), f"{spec.key} 的 section={spec.section}"
        if spec.field in table_like:
            continue
        assert spec.field in MODEL_TOP_KEYS, f"{spec.key} 的 {spec.field} 不在 MODEL_TOP_KEYS"


def test_repair_domain_is_fully_registered():
    """`[repair]` 段的字段必须**全部**进真源表（反方向对账）。

    上面的用例只查「spec 写的段/字段在真源里存在」，查不出**漏登记**。
    收尾时实测就是漏在这一头：`[repair]` 五个字段只进了四个，`background_over_s`
    没纳管。后果不是“改不了”那么轻：`describe_missing()` 只认目录，用户问
    “修复为什么把我的对话卡住了”时，这项会被报成「没有这个配置项」，而它确实存在
    ——本仓反复强调“存在但未纳管 ≠ 不存在”，这条测的就是不能反过来把它说成不存在。

    为什么只对 `[repair]` 一个段做全量对账：207 项里只有 63 项纳管，其余本来就是
    “只能用户自己改”（凭据、权限、未接线项），全表反向对账会误伤。
    `[repair]` 五项都是行为参数（不涉及凭据与权限本身），本来就该全部纳管。
    @author aceFelix
    """
    from agent.config.settings_domains import FLAT_DOMAINS, SUB_TABLES

    real: set[str] = set()
    for entry in list(FLAT_DOMAINS) + list(SUB_TABLES):
        if len(entry) == 2:
            section, fields = entry
        else:
            top, sub, fields = entry
            section = f"{top}.{sub}"
        if section == "repair":
            real.update(field_name for field_name, _attr in fields)
    registered = {s.field for s in CONFIG_SPECS if s.section == "repair"}

    assert real, "settings_domains 里没有 [repair] 段了——本条测得换写法"
    assert real == registered, (
        f"[repair] 字段与真源表不齐：漏登记 {sorted(real - registered)}，"
        f"凭空登记 {sorted(registered - real)}"
    )


def test_keys_are_unique():
    """协议键唯一：重名会让 ``SPEC_BY_KEY`` 悄悄丢掉前一条。"""
    keys = [s.key for s in CONFIG_SPECS]
    assert len(keys) == len(set(keys))
    assert len(SPEC_BY_KEY) == len(CONFIG_SPECS)


def test_tiers_stay_within_the_three_declared_levels():
    """表里的分级只能是三档之一（没有第四种写法，也没有手滑写错的字符串）。"""
    assert {s.tier for s in CONFIG_SPECS} <= {TIER_AUTO, TIER_CONFIRM, TIER_FORBIDDEN}


@pytest.mark.parametrize("spec", CONFIG_SPECS, ids=lambda s: s.key)
def test_spec_shape_is_complete(spec):
    """每一项都要能解释清自己：有中文名、有人话说明、kind 在支持集里。"""
    assert spec.label and spec.hint
    assert spec.kind in {
        "bool", "int", "str", "float", "time", "quiet", "list",
        # 2026-11 第一批新增：结构化取值（解析在 config_kinds.py）
        "enum", "alias_map", "model_table",
    }
    assert spec.apply_mode in {
        APPLY_LIVE, APPLY_POLICY, APPLY_PERCEPT, APPLY_RESCHEDULE, APPLY_RESTART,
        APPLY_LLM,   # provider/QueryLoop 是装配快照，换模型必须重建
        UI_THEME_APPLY,  # 当前终端即时换色；启动动画下次启动
    }
    assert spec.section and spec.field


def test_notify_budget_items_are_policy_apply_mode():
    """打扰预算四项必须走 ``policy``：``get_budget()`` 是懒建单例，标 live 就白改。"""
    budget = [s for s in CONFIG_SPECS if s.section == "policy.notify_budget"]
    assert {s.key for s in budget} == {
        "quiet_hours", "daily_max", "min_salience", "aggregate_window_s",
    }
    assert all(s.apply_mode == APPLY_POLICY for s in budget)


def test_expression_layer_stays_auto():
    """纯表达层（音量/语速/简报/感知逐源）必须留在 auto，别被顺手提成 confirm。

    这一档的意义是"用户随口一说就改对"，全塞 confirm 等于每次都要点一次确认框。
    """
    for key in ("tts_volume", "tts_speech_rate", "briefing_time", "window_enabled"):
        assert get_spec(key).tier == TIER_AUTO


def test_interrupt_and_scope_items_require_confirm():
    """会改"何时能打断用户/能干什么活"的项必须是 confirm（模型不能给自己放宽护栏）。"""
    for key in ("quiet_hours", "daily_max", "percept_enabled", "tasks_enabled"):
        assert get_spec(key).tier == TIER_CONFIRM


# ---- 阶段 12 补齐：监控阈值 / 上下文压缩 / 能力总开关 ----


def test_monitor_thresholds_apply_via_percept():
    """``[monitor]`` 阈值由 ``percept/factory.py`` 造 ``SystemSource`` 时吃进。

    标成 ``live`` 就是"只落盘不生效"：改运行时 Settings 不会让已经装好的源换
    阈值，用户会以为调了、实际一路沿用旧值。
    """
    for key in (
        "cpu_threshold", "memory_threshold", "disk_threshold",
        "alert_cooldown", "disk_trend_days", "check_interval", "work_break_interval",
    ):
        spec = get_spec(key)
        assert spec is not None, f"{key} 没进真源表"
        assert spec.apply_mode == APPLY_PERCEPT, f"{key} 的 apply_mode 标错了"


def test_factory_really_passes_work_break_interval_to_system_source():
    """真跑一遍 factory，确认 ``work_break_interval`` 落到了源上。

    这条盯的是本次修过的那类毛病：字段存在、真源表收得下、单测全绿，但装配
    那一行忘了传——用户改了配置，值却停在默认的 2 小时，而且没有任何地方报错。
    """
    from agent.config.settings import Settings
    from agent.core.percept.event import SOURCE_SYSTEM
    from agent.core.percept.factory import build_sources

    settings = Settings(monitor_work_break_interval=1800, monitor_check_interval=30)
    sources = {src.name: src for src, _enabled in build_sources(settings)}
    system = sources[SOURCE_SYSTEM]
    assert system.state()["thresholds"]["work_break_interval"] == 1800
    assert system.interval_s == 30.0, "check_interval 没落到源的采集节拍上"


def test_context_and_capability_switches_need_restart():
    """上下文参数与能力总开关都在启动/重建 engine 时构造，改完必须重启。"""
    for key in (
        "context_compaction", "context_window", "compact_ratio",
        "compact_max_output_tokens",
        "enable_mcp", "enable_lsp", "deferred_loading", "chat_detection",
    ):
        spec = get_spec(key)
        assert spec is not None, f"{key} 没进真源表"
        assert spec.apply_mode == APPLY_RESTART, f"{key} 标成 {spec.apply_mode} 会让回执说假话"


def test_dead_settings_never_enter_the_spec_table():
    """当前版本没人读的字段（``catalog.DEAD_FIELDS``）必须留在表外。

    纳管它们等于把用户推到“改一个没用的开关”上去——比“不能代改”更糟。
    """
    from agent.config.catalog import DEAD_FIELDS

    leaked = [s.key for s in CONFIG_SPECS if s.attr in DEAD_FIELDS]
    assert leaked == [], f"死配置进了真源表（改了也不生效）: {leaked}"


def test_capability_switches_require_confirm():
    """关 MCP / 关 LSP / 关延迟加载都在改"能干什么活"，必须 confirm。"""
    for key in ("enable_mcp", "enable_lsp", "deferred_loading"):
        assert get_spec(key).tier == TIER_CONFIRM


# ---- 禁改项 ----


def test_forbidden_items_never_show_up_in_the_model_facing_list():
    """禁改项**不能出现在 ``list_specs()`` 的结果里**。

    这是 P2 调整后的口径（阶段 12）：原先要求"禁改项根本不进表"，但那样面板就
    无从派生——像 `log_events`（本地留痕）那样"人该能改、模型不能改"的项
    就没有位置。改成允许它带着元数据进表，但**硬约束两条**：

    1. 模型的可见列表（``list_specs()``）里一个都不能有——名字都不给，
       否则只会招来反复试探；
    2. 每个 ``tier=forbidden`` 的项都必须有自己的拒绝理由（下一条用例钉住）。

    真正拦住模型的仍然是权限层：`ConfigSet.check_permissions` 先查
    ``forbidden_reason()``、再查 tier，`call()` 里还有一道兜底。
    """
    listed = {s.key for s in list_specs()}
    forbidden_specs = {s.key for s in CONFIG_SPECS if s.tier == TIER_FORBIDDEN}
    assert forbidden_specs.isdisjoint(listed)
    # 纯名字登记的禁改项（沙箱/凭据）不进表也没关系，但同样不得出现在列表里
    assert set(FORBIDDEN_SPECS).isdisjoint(listed)


def test_every_forbidden_spec_carries_a_reason():
    """带 ``tier=forbidden`` 进表的项，必须在禁改表里有自己的理由。

    理由有两处用途：`check_permissions` 回落执、以及模型向用户解释"为什么不改"。
    缺理由会得到一句空拒绝，用户得不到正确改法。
    """
    for spec in CONFIG_SPECS:
        if spec.tier == TIER_FORBIDDEN:
            reason = forbidden_reason(spec.key)
            assert reason, f"{spec.key} 标了 forbidden 却没有理由"
            assert not reason.startswith(("同上", "见上", "同前"))


@pytest.mark.parametrize(
    "key",
    ["sandbox_enabled", "sandbox_excluded_commands", "api_key",
     "api_key_secondary", "email_smtp_password", "email_imap_password"],
)
def test_forbidden_reason_covers_credentials_and_sandbox(key):
    """凭据与沙箱成族字段都要有拒绝理由（模型据此告诉用户正确改法）。"""
    reason = forbidden_reason(key)
    assert reason
    assert "提权" in reason or "只能由人填" in reason or "后门" in reason


def test_every_forbidden_reason_stands_on_its_own():
    """理由与改法都不许出现"同上/见上"这类指代，且都得说清。

    ``forbidden_reason()`` / ``forbidden_fix()`` 一次只返回一条，模型与用户也是分开看的
    ——写成"同上：…"到了那种上下文就是一句废话，用户得不到"为什么不行"或"那该怎么改"，
    只能自己猜替代路径（2026-11 实测：它猜出过不存在的 Shift+Tab 快捷键）。
    """
    for key, (reason, fix) in FORBIDDEN_SPECS.items():
        assert not reason.startswith(("同上", "见上", "同前")), f"{key} 的理由不自洽：{reason}"
        assert len(reason) >= 10, f"{key} 的理由太短，说不清为什么：{reason}"
        assert fix, f"{key} 没有给正确改法"
        assert not fix.startswith(("同上", "见上", "同前")), f"{key} 的改法不自洽：{fix}"
        assert len(fix) >= 6, f"{key} 的改法太短，照着做不了：{fix}"


def test_forbidden_fix_matches_reason_source():
    """理由与改法同源：能拿到理由的键，就必须拿得到改法（反之亦然）。"""
    for key in FORBIDDEN_SPECS:
        assert forbidden_reason(key) and forbidden_fix(key), key
    # 前缀族：还没进表的键也要能给出两条
    assert forbidden_reason("sandbox_whatever") and forbidden_fix("sandbox_whatever")
    assert forbidden_fix("tts_volume") == ""


def test_forbidden_reason_is_empty_for_writable_keys():
    assert forbidden_reason("tts_volume") == ""
    assert forbidden_reason("") == ""


# ---- 校验 ----


@pytest.mark.parametrize(
    "key,raw,frag",
    [
        ("tts_volume", "50", "必须是整数"),        # 字符串数字也要拒
        ("tts_volume", True, "必须是整数"),        # bool 是 int 子类，必须单独挡
        ("tts_volume", 50.5, "必须是整数"),
        ("tts_speech_rate", "1.2", "必须是数值"),
        ("window_enabled", "true", "必须是布尔值"),
        ("briefing_time", "8:30", "HH:MM"),        # 单位数小时不合法
        ("quiet_hours", "23:00~07:00", "HH:MM-HH:MM"),
    ],
)
def test_validate_rejects_dirty_values(key, raw, frag):
    """模型给的 JSON 常见脏写法，一个都不许放过去落盘。"""
    with pytest.raises(ValueError) as ei:
        validate_value(get_spec(key), raw)
    assert frag in str(ei.value)


def test_validate_enforces_range_inclusive():
    """范围含边界：边界值放行、越界（哪怕一点）拒。"""
    spec = get_spec("tts_volume")
    assert validate_value(spec, 0) == 0
    assert validate_value(spec, 100) == 100
    for bad in (-1, 101):
        with pytest.raises(ValueError) as ei:
            validate_value(spec, bad)
        assert "不得" in str(ei.value)


def test_validate_accepts_legal_time_and_quiet_hours():
    assert validate_value(get_spec("briefing_time"), "08:30") == "08:30"
    assert validate_value(get_spec("briefing_time"), "23:59") == "23:59"
    assert validate_value(get_spec("quiet_hours"), "23:00-07:00") == "23:00-07:00"


# ---- 读值 ----


def test_read_value_falls_back_to_default_not_zero():
    """属性缺失时回退出厂缺省，而不是一律零值。

    ``proactive_tts_enabled`` 默认是 True；按零值回 False 会让用户看到
    "我明明没关它" —— 与 ``percept_settings`` 同一口径。
    """
    empty = object()  # 没有该属性的"settings"
    spec = get_spec("proactive_tts_enabled")
    assert read_value(empty, spec) is True
    assert read_value(None, spec) is spec.default


def test_read_value_coerces_by_kind():
    holder = type("S", (), {"tts_volume": "30", "tts_speech_rate": 1.5})()
    assert read_value(holder, get_spec("tts_volume")) == 30
    assert read_value(holder, get_spec("tts_speech_rate")) == 1.5


# ---- 落盘 ----


def test_save_value_keeps_comments_and_other_fields(tmp_path):
    """外科式写入：只动那一行，注释与同节其他字段原样留着。"""
    target = tmp_path / "settings.toml"
    target.write_text(
        "[tts]\n# 用户在 2026-10 手写的备注\nvolume = 50\nvoice = \"longanlang_v3\"\n",
        encoding="utf-8",
    )
    assert save_value(get_spec("tts_volume"), 30, path=target) is True
    text = target.read_text(encoding="utf-8")
    assert "volume = 30" in text
    assert "手写的备注" in text                  # 注释不能丢
    assert 'voice = "longanlang_v3"' in text    # 同节其他字段不能动


def test_save_value_creates_missing_section(tmp_path):
    """节不存在就追加整节（首次配置的常见路径）。"""
    target = tmp_path / "settings.toml"
    target.write_text("[agent]\nname = \"jarvis\"\n", encoding="utf-8")
    assert save_value(get_spec("quiet_hours"), "23:00-07:00", path=target) is True
    text = target.read_text(encoding="utf-8")
    assert "[policy.notify_budget]" in text and 'quiet_hours = "23:00-07:00"' in text


def test_save_value_writes_nested_section_field(tmp_path):
    """嵌套节名（``policy.notify_budget``）要写成 TOML 的点号节头。"""
    target = tmp_path / "settings.toml"
    assert save_value(get_spec("daily_max"), 12, path=target) is True
    text = target.read_text(encoding="utf-8")
    assert "[policy.notify_budget]" in text and "daily_max = 12" in text


def test_save_value_preserves_float_as_float(tmp_path):
    """float 落成 ``1.5`` 而不是 ``1``（否则重启后被解析成整数）。"""
    target = tmp_path / "settings.toml"
    assert save_value(get_spec("tts_speech_rate"), 1.5, path=target) is True
    assert re.search(r"speech_rate = 1\.5", target.read_text(encoding="utf-8"))


# ---- 生效钩子 ----


def test_run_hooks_without_registration_reports_failure():
    """没登记钩子要返回 False——调用方据此如实回执"重启后生效"，不许假装成功。"""
    clear_apply_hooks()
    try:
        ok, notes = run_apply_hooks(APPLY_PERCEPT)
        assert ok is False and notes == []
    finally:
        clear_apply_hooks()


def test_register_hook_is_deduplicated_and_runs():
    clear_apply_hooks()
    calls: list[str] = []

    def hook() -> tuple[bool, str]:
        calls.append("hit")
        return True, "已重装配"

    try:
        register_apply_hook(APPLY_PERCEPT, hook)
        register_apply_hook(APPLY_PERCEPT, hook)   # 重复登记不该跑两次
        ok, notes = run_apply_hooks(APPLY_PERCEPT)
        assert ok is True and notes == ["已重装配"] and calls == ["hit"]
    finally:
        clear_apply_hooks()


def test_broken_hook_does_not_propagate():
    """钩子抛异常不该让"配置已写入"变成"配置失败"——只把说明改成失败。"""
    clear_apply_hooks()

    def boom() -> tuple[bool, str]:
        raise RuntimeError("宿主炸了")

    try:
        register_apply_hook(APPLY_RESCHEDULE, boom)
        ok, notes = run_apply_hooks(APPLY_RESCHEDULE)
        assert ok is False
        assert any("宿主炸了" in n for n in notes)
    finally:
        clear_apply_hooks()


# ---- 变更监听器（与生效钩子分开的那一层） ----


def test_change_listener_receives_new_values_once():
    """变更监听器拿到 `{协议键: 新值}`，且同一个回调不重复登记。"""
    clear_change_listeners()
    seen: list[dict] = []

    def listener(changes: dict) -> None:
        seen.append(changes)

    try:
        register_change_listener(listener)
        register_change_listener(listener)
        notify_changed({"tts_volume": 30})
        assert seen == [{"tts_volume": 30}]
    finally:
        clear_change_listeners()


def test_change_listener_is_not_called_for_empty_changes():
    """空变更不广播（避免无意义的面板重拉）。"""
    clear_change_listeners()
    seen: list[dict] = []
    try:
        register_change_listener(seen.append)
        notify_changed({})
        assert seen == []
    finally:
        clear_change_listeners()


def test_broken_change_listener_does_not_break_the_write():
    """监听器抛异常必须被吞掉：界面刷新失败不该让配置写入变失败。

    这条与 ``test_broken_hook_does_not_propagate`` 不同：钩子失败要如实回执，
    监听器只是旁观者，它坏了不影响"已经改成功"这个事实。
    """
    clear_change_listeners()
    good: list[dict] = []

    def boom(_changes: dict) -> None:
        raise RuntimeError("监听器炸了")

    try:
        register_change_listener(boom)
        register_change_listener(good.append)
        notify_changed({"tts_volume": 40})     # 不抛
        assert good == [{"tts_volume": 40}]   # 后面的监听器照样收到
    finally:
        clear_change_listeners()


# ---- 展示 ----


def test_list_specs_excludes_forbidden_by_default():
    keys = {s.key for s in list_specs()}
    assert "tts_volume" in keys and "api_key" not in keys
    assert {s.key for s in list_specs(tiers=(TIER_CONFIRM,))} <= keys


def test_human_value_renders_bool_and_unset():
    assert human_value(get_spec("proactive_tts_enabled"), True) == "开"
    assert human_value(get_spec("proactive_tts_enabled"), False) == "关"
    assert human_value(get_spec("quiet_hours"), "") == "未设"
    assert human_value(get_spec("tts_speech_rate"), 1.0) == "1"
