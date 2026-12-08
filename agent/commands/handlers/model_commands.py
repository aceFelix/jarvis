"""模型相关命令处理器。

包含 /models 交互式选择器与 /model <prefix> 前缀切换。

@author aceFelix
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from agent.llm.builtin_models import fetch_builtin_models
from agent.llm.model_capability import vision_tag
from agent.model_manager import (
    _MODEL_VENDOR_OPTIONS,
    _VENDOR_LABELS,
    _add_custom_model_flow,
    _edit_builtin_model,
    _edit_custom_model,
    _delete_custom_model,
    _infer_model_vendor,
    _pick_model_action,
    _switch_model,
)
from agent.ui.terminal_picker import pick_from_grouped_list, pick_from_list

if TYPE_CHECKING:
    from agent.commands.router import CommandContext


_ADD_MARKER = "__jarvis_add_model__"


async def handle_models(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /models：按厂商分组显示内置+自定义模型，支持添加/编辑/删除/切换。"""
    ui = ctx.ui
    settings = ctx.settings

    # 内置清单：2026-12-08 起改为运行时从阿里云百炼拉最新前 10（见
    # agent/llm/builtin_models.py），不再读 [llm.models] 静态表。进程内缓存，
    # 循环里不必重复拉；拉不到（没 key / 网络失败）就只显示自定义模型。
    # @author aceFelix
    # @since 2026-12-08
    builtin_map = fetch_builtin_models(settings)
    if not builtin_map:
        ui.info(
            "内置模型列表为空：需要阿里云百炼 Key（环境变量 DASHSCOPE_API_KEY），"
            "或在下面选「+ 添加其他模型」自己配"
        )

    while True:
        custom_names: set[str] = set()
        builtin_names: set[str] = set(builtin_map)
        vendor_to_items: dict[str, list[tuple[str, str, str]]] = {
            v: [] for v, _ in _MODEL_VENDOR_OPTIONS
        }

        for k, v in builtin_map.items():
            if k in settings.custom_models and isinstance(settings.custom_models[k], dict):
                cfg = settings.custom_models[k]
                prefix = f"[{vision_tag(cfg.get('model_type'))}]"
                desc = f"{prefix} {v}  ✎ 已自定义配置"
                custom_names.add(k)
            else:
                cfg = None
                desc = v
            vendor = _infer_model_vendor(k, cfg)
            vendor_to_items[vendor].append((k, k, desc))

        for cname, cfg in settings.custom_models.items():
            if not isinstance(cfg, dict):
                continue
            if cname in builtin_names:
                continue
            desc = cfg.get("name", cname)
            prefix = f"[{vision_tag(cfg.get('model_type'))}]"
            vendor = _infer_model_vendor(cname, cfg)
            vendor_to_items[vendor].append((cname, cname, f"{prefix} {desc}"))
            custom_names.add(cname)

        vendor_to_items["other"].append(
            (_ADD_MARKER, "+ 添加其他模型", "添加新的自定义模型")
        )

        grouped_items = [
            (_VENDOR_LABELS[v], vendor_to_items[v])
            for v, _ in _MODEL_VENDOR_OPTIONS
            if vendor_to_items[v]
        ]

        all_space_tags = builtin_names | custom_names

        picked = pick_from_grouped_list(
            grouped_items, title="选择模型", current=ctx.model,
            space_tags=all_space_tags,
        )

        if picked is None:
            break

        if picked.startswith("__SPACE__"):
            cname = picked[len("__SPACE__"):]
            is_custom = cname in custom_names
            is_builtin = cname in builtin_names
            action = _pick_model_action(ui, cname, allow_delete=is_custom)
            saved: str | None = None
            if action == "edit":
                # 返回最终保存的模型名（用户可能在表单里改了名）
                if is_builtin:
                    saved = _edit_builtin_model(ui, settings, cname)
                else:
                    saved = _edit_custom_model(ui, settings, cname)
            elif action == "delete":
                _delete_custom_model(ui, settings, cname)
            # 改的正是**运行中**那个模型：同名也必须按新配置重建 provider。
            # 不加 force 的话，“同名即当前”的短理会把用户刚改的 base_url /
            # key / 模型类型全挡在门外——提示写着「配置已更新」，下一句话却
            # 仍打旧端点，表现为 Connection error（2026-10 真机实测）。
            # 桌面壳早就走 model_switch(force=True)，这里补齐同一条口径。
            if saved and cname == ctx.model:
                result = _switch_model(
                    ui, settings, ctx.provider, ctx.registry, ctx.orchestrator,
                    ctx.system_prompt, saved, force=True,
                )
                if result:
                    ctx.provider, ctx.loop, ctx.model = result
            continue

        if picked == _ADD_MARKER:
            added = _add_custom_model_flow(ui, settings)
            if added:
                # 刚补的配置若正是**当前运行**那个模型：provider 是启动/上次切换时的
                # 快照，不重建的话「已添加并保存」之后下一句仍打旧端点（真机 404）。
                # 与「修改配置」同口径走 force。
                # @author aceFelix
                # @since 2026-12-08
                if ctx.model in settings.custom_models:
                    result = _switch_model(
                        ui, settings, ctx.provider, ctx.registry, ctx.orchestrator,
                        ctx.system_prompt, ctx.model, force=True,
                    )
                    if result:
                        ctx.provider, ctx.loop, ctx.model = result
                continue
            else:
                break
        elif picked != ctx.model:
            result = _switch_model(
                ui, settings, ctx.provider, ctx.registry, ctx.orchestrator,
                ctx.system_prompt, picked,
            )
            if result:
                ctx.provider, ctx.loop, ctx.model = result
        else:
            # 选中的正是当前模型：不能静默什么都不做（用户会以为“切了”），
            # 也不该默默重建（没改东西，白白断一次连接）。但**配置与运行中端点
            # 已经不一致**（用户刚补/改完配置）时必须 force 重建，否则「已保存」
            # 之后下一句仍打旧端点（真机 2026-12-08 404）。
            # @author aceFelix
            # @since 2026-12-08
            cfg = settings.custom_models.get(picked)
            snapshot = getattr(ctx.provider, "_endpoint_snapshot", None) or settings
            stale = bool(cfg) and bool(cfg.get("base_url")) and cfg["base_url"] != snapshot.base_url
            if stale:
                result = _switch_model(
                    ui, settings, ctx.provider, ctx.registry, ctx.orchestrator,
                    ctx.system_prompt, picked, force=True,
                )
                if result:
                    ctx.provider, ctx.loop, ctx.model = result
            else:
                ui.info(
                    f"「{picked}」已经是当前模型。想改它的配置："
                    "在列表里按【空格】打开管理菜单 → 修改配置（保存后立即生效）"
                )
        break

    return True


async def handle_model(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /model <prefix>：前缀匹配切换模型。"""
    ui = ctx.ui
    settings = ctx.settings
    want = stripped.split(None, 1)[1].strip().lower()
    # 内置清单运行时拉取（见 agent/llm/builtin_models.py），不再读 [llm.models]。
    # @author aceFelix
    # @since 2026-12-08
    builtin_map = fetch_builtin_models(settings)
    all_models = list(builtin_map) + list(settings.custom_models)

    exact = next((m for m in all_models if m.lower() == want), None)
    if exact:
        result = _switch_model(
            ui, settings, ctx.provider, ctx.registry, ctx.orchestrator,
            ctx.system_prompt, exact,
        )
        if result:
            ctx.provider, ctx.loop, ctx.model = result
        return True

    matches = [m for m in all_models if m.lower().startswith(want)]
    if not matches:
        ui.warn(f"无匹配模型: {want}（用 /models 查看可用列表）")
    elif len(matches) == 1:
        result = _switch_model(
            ui, settings, ctx.provider, ctx.registry, ctx.orchestrator,
            ctx.system_prompt, matches[0],
        )
        if result:
            ctx.provider, ctx.loop, ctx.model = result
    else:
        match_items = []
        for m in matches:
            if m in builtin_map:
                match_items.append((m, m, builtin_map[m]))
            elif m in settings.custom_models:
                cfg = settings.custom_models[m]
                # 配置不是 dict（写坏了）也不能念成多模态：交给 vision_tag 归入未确认
                raw = cfg.get("model_type") if isinstance(cfg, dict) else None
                prefix_label = f"[{vision_tag(raw)}]"
                match_items.append((m, m, f"{prefix_label} {cfg.get('name', m)}"))
        picked = pick_from_list(match_items, title=f"「{want}」匹配 {len(matches)} 个模型", current=ctx.model)
        if picked:
            result = _switch_model(
                ui, settings, ctx.provider, ctx.registry, ctx.orchestrator,
                ctx.system_prompt, picked,
            )
            if result:
                ctx.provider, ctx.loop, ctx.model = result

    return True
