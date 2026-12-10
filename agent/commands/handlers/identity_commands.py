"""``/me``：查看与修改用户明确身份（姓名 / 性别 / 称呼）。

身份档案只由用户本人通过命令修改；模型没有对应工具，不能用 ConfigSet /
MemoryUpdate / Preference 绕道改写。成功写盘后重建当前会话 system prompt，
让新称呼下一轮立即生效。

@author aceFelix
@since 2026-12-10
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from agent.config import user_identity as identity

if TYPE_CHECKING:
    from agent.commands.router import CommandContext

_USAGE = (
    "用法：\n"
    "  /me                         查看当前用户资料\n"
    "  /me init                    交互式重跑姓名/性别/称呼三问\n"
    "  /me set name <值>           修改姓名\n"
    "  /me set gender <值>         修改性别（男/女/其他/不想说）\n"
    "  /me set address <值>        修改贾维斯对您的称呼\n"
    "  /me clear <name|gender|address>\n"
    "  /me reset                   预览清空结果\n"
    "  /me reset yes               清空并允许下次启动重新询问\n"
    "  /me undo                    恢复上一份身份档案"
)

_FIELDS = ("name", "gender", "address")
_STATUS_LABELS = {
    "": "未完成",
    identity.STATUS_COMPLETED: "已完成",
    identity.STATUS_SKIPPED: "已跳过",
    identity.STATUS_DECLINED: "已拒绝",
}


def _esc(value: Any) -> str:
    """Rich markup 转义：姓名/称呼是用户输入，方括号不能被当成标签吞掉。"""
    try:
        from rich.markup import escape

        return escape(str(value))
    except Exception:  # noqa: BLE001 - rich 缺失时退化为原文
        return str(value)


def _display_value(field: str, value: str) -> str:
    if field == "gender":
        return identity.gender_label(value)
    return value or "（未设置）"


def _show(ctx: CommandContext) -> None:
    current = identity.load_identity()
    path = identity.user_identity_path()
    lines = [
        "用户资料",
        f"  姓名：{_esc(_display_value('name', current.name))}",
        f"  性别：{_esc(_display_value('gender', current.gender))}",
        f"  称呼：{_esc(_display_value('address', identity.address_text(current)))}",
        f"  首启状态：{_STATUS_LABELS.get(current.onboarding_status, '未完成')}",
        f"  档案：{_esc(path)}",
    ]
    if current.load_error:
        lines.append(f"  读取提示：{_esc(current.load_error)}")
    ctx.ui.info("\n".join(lines))


def _rebuild_prompt(ctx: CommandContext) -> bool:
    """清身份缓存并把新 system prompt 写回当前 QueryLoop。"""
    try:
        from agent.prompts.identity import reload_identity_cache
        from agent.prompts.system import compose_system_prompt

        reload_identity_cache()
        prompt = compose_system_prompt(
            ctx.settings, ctx.registry, model_name=str(getattr(ctx, "model", "") or "")
        )
        loop = getattr(ctx, "loop", None)
        updater = getattr(loop, "update_system_prompt", None)
        if callable(updater):
            updater(prompt)
        elif loop is not None:
            loop._system = prompt
        return True
    except Exception as exc:  # noqa: BLE001 - 写盘已成功，刷新失败只影响本轮
        ctx.ui.warn(f"身份已保存，但当前会话提示词刷新失败（重启后生效）：{type(exc).__name__}")
        return False


def _save_and_report(
    ctx: CommandContext, current: identity.UserIdentity, *, action: str
) -> bool:
    ok, message = identity.save_identity(current)
    if not ok:
        ctx.ui.warn(message)
        return False
    refreshed = _rebuild_prompt(ctx)
    effect = "当前会话下一轮生效" if refreshed else "重启后生效"
    ctx.ui.info(
        f"用户资料已{action}；{effect}。回退：/me undo 或重新 /me set"
    )
    return True


def _handle_set(ctx: CommandContext, parts: list[str]) -> bool:
    if len(parts) < 4:
        ctx.ui.warn("用法：/me set <name|gender|address> <值>")
        return True
    field = parts[2].lower()
    if field not in _FIELDS:
        ctx.ui.warn("字段只支持 name / gender / address")
        return True
    value = parts[3].strip()
    patch, error = identity.validate_identity_patch({field: value})
    if error:
        ctx.ui.warn(f"{field} 未修改：{error}")
        return True
    current = identity.load_identity()
    before = getattr(current, field)
    setattr(current, field, patch[field])
    if not current.onboarding_status:
        current.onboarding_status = identity.STATUS_COMPLETED
    if not _save_and_report(ctx, current, action="更新"):
        return True
    ctx.ui.info(
        f"  {_esc(field)}：{_esc(_display_value(field, before))} → "
        f"{_esc(_display_value(field, patch[field]))}"
    )
    return True


def _handle_clear(ctx: CommandContext, parts: list[str]) -> bool:
    if len(parts) < 3 or parts[2].lower() not in _FIELDS:
        ctx.ui.warn("用法：/me clear <name|gender|address>")
        return True
    field = parts[2].lower()
    current = identity.load_identity()
    before = getattr(current, field)
    setattr(current, field, "")
    if not _save_and_report(ctx, current, action="清空"):
        return True
    ctx.ui.info(
        f"  {_esc(field)}：{_esc(_display_value(field, before))} → （未设置）"
    )
    return True


def _handle_reset(ctx: CommandContext, parts: list[str]) -> bool:
    if len(parts) < 3 or parts[2].lower() != "yes":
        ctx.ui.info("将清空姓名、性别、称呼，并允许下次启动重新询问。")
        ctx.ui.info("确认执行：/me reset yes")
        return True
    current = identity.load_identity()
    current.name = ""
    current.gender = ""
    current.address = ""
    current.onboarding_status = ""
    if not _save_and_report(ctx, current, action="重置"):
        return True
    ctx.ui.info("  下次交互式启动会重新询问用户资料")
    return True


def _handle_init(ctx: CommandContext) -> bool:
    if not identity.can_prompt():
        ctx.ui.warn("当前宿主不支持交互式输入，请使用 /me set name|gender|address")
        return True
    try:
        identity.run_identity_onboarding(ctx.ui)
    except Exception as exc:  # noqa: BLE001 - 桌面桥接层会用专用异常禁止交互
        ctx.ui.warn(f"当前宿主无法完成交互式引导：{type(exc).__name__}")
        return True
    _rebuild_prompt(ctx)
    return True


async def handle_me(ctx: CommandContext, stripped: str) -> bool:
    """处理 ``/me`` 及其子命令。"""
    parts = stripped.split(maxsplit=3)
    if len(parts) == 1:
        _show(ctx)
        return True

    action = parts[1].lower()
    if action == "init":
        _handle_init(ctx)
    elif action == "set":
        _handle_set(ctx, parts)
    elif action == "clear":
        _handle_clear(ctx, parts)
    elif action == "reset":
        _handle_reset(ctx, parts)
    elif action == "undo":
        ok, message = identity.restore_backup()
        if not ok:
            ctx.ui.warn(message)
        else:
            refreshed = _rebuild_prompt(ctx)
            ctx.ui.info(
                "已恢复上一份用户资料；"
                + ("当前会话下一轮生效" if refreshed else "重启后生效")
            )
    else:
        ctx.ui.info(_USAGE)
    return True


__all__ = ["handle_me"]
