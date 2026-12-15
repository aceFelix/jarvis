"""语音识别错误分类与用户提示（aceFelix）。

背景（2026-12-15）：
DashScope 在账号欠费、未开通百炼或 API Key 被禁用时，会先下发一条**没有
type 字段**的消息::

    {"message": "Access denied, please make sure your account is in good standing."}

随后关闭 WebSocket。旧实现只处理带 ``type`` 的事件，错误被吞掉；录音循环里的
``append_audio`` 异常也被静默 ``break``，最终 ``listen()`` 返回空文本，语音循环
只显示「没听清」，并每 3 秒重开一次麦克风（托盘麦克风图标来回闪）。

本模块集中放置：
- 从服务端事件中提取错误文本（兼容标准 ``type=error`` 与无 ``type`` 网关错误）；
- 把常见账号/鉴权/额度错误翻译成可照着排查的中文提示，并保留原始信息；
- 判断哪些错误是永久性的——继续重试只会反复开关麦克风，应直接退出语音模式。

@author aceFelix
@since 2026-12-15
"""

from __future__ import annotations

from typing import Any


class VoiceServiceUnavailableError(RuntimeError):
    """语音服务永久不可用（账号/鉴权/额度异常），继续重试无意义。

    @author aceFelix
    @since 2026-12-15
    """


#: 永久错误关键字（小写匹配）。命中后 voice_loop 不再重开麦克风，直接退出并提示。
_PERMANENT_MARKERS = (
    "access denied",
    "good standing",
    "arrearage",
    "insufficient balance",
    "invalid api",
    "incorrect api",
    "unauthorized",
    "forbidden",
    "quota",
    "not activated",
    "service not enabled",
    "model not found",
    "未配置",
    "未开通",
    "欠费",
    "余额不足",
    "鉴权失败",
    "权限不足",
    "账号状态异常",
    "拒绝访问",
)


def _flatten(value: Any) -> str:
    """从 error/message 字段提取可读文本（兼容 dict / str）。"""
    if isinstance(value, dict):
        parts: list[str] = []
        for key in ("code", "message", "msg", "type"):
            item = value.get(key)
            if isinstance(item, str) and item.strip():
                parts.append(item.strip())
        return " - ".join(parts)
    if isinstance(value, str):
        return value.strip()
    return ""


def extract_service_error(payload: Any) -> str:
    """从服务端事件里提取错误文本；不是错误事件返回空串。

    兼容两种真实形态：
    - 标准事件：``{"type": "error", "error": {"code": "...", "message": "..."}}``
    - DashScope 网关错误：``{"message": "Access denied, ..."}``（没有 type）

    @author aceFelix
    @since 2026-12-15
    """
    if not isinstance(payload, dict):
        return ""
    evt_type = payload.get("type")
    if evt_type == "error":
        text = _flatten(payload.get("error")) or _flatten(payload.get("message"))
        return text or "语音服务返回未知错误"
    if not evt_type:
        return _flatten(payload.get("message")) or _flatten(payload.get("error"))
    return ""


def friendly_stt_error(raw: str) -> str:
    """把原始错误翻译成中文可操作提示，并保留原始信息（不丢信息）。

    幂等：传入已经翻译过的「语音…」提示时原样返回，避免多层包装。

    @author aceFelix
    @since 2026-12-15
    """
    text = str(raw or "").strip()
    if not text:
        return "语音识别失败：服务端未返回具体原因"
    if text.startswith("语音"):
        return text
    low = text.lower()
    if "access denied" in low and "good standing" in low:
        return (
            "语音服务拒绝访问：DashScope（阿里云百炼）账号状态异常，"
            "常见原因是账号欠费、未开通百炼服务或 API Key 被禁用；"
            "请到阿里云百炼控制台检查。"
            f"原始信息：{text}"
        )
    if any(k in low for k in ("arrearage", "insufficient balance")) or any(
        k in text for k in ("欠费", "余额不足")
    ):
        return (
            "语音服务不可用：阿里云账号可能欠费或余额不足，请检查费用中心。"
            f"原始信息：{text}"
        )
    if any(k in low for k in ("invalid api", "incorrect api", "unauthorized", "forbidden")):
        return (
            "语音服务鉴权失败：请检查 DashScope API Key 是否正确、未过期且未被禁用。"
            f"原始信息：{text}"
        )
    if any(k in low for k in ("quota", "not activated", "service not enabled", "model not found")):
        return (
            "语音服务不可用：百炼模型未开通、额度耗尽或模型不可用，请检查控制台。"
            f"原始信息：{text}"
        )
    return f"语音识别失败：{text}"


def is_permanent_stt_error(message: str) -> bool:
    """判断是否为账号/鉴权/额度类永久错误（重试无意义，应退出语音模式）。

    @author aceFelix
    @since 2026-12-15
    """
    text = str(message or "").lower()
    return any(marker in text for marker in _PERMANENT_MARKERS)
