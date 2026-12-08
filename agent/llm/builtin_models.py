"""内置模型清单：运行时从阿里云百炼 DashScope 拉取最新前 10 个 Qwen 对话模型。

为什么不再用配置文件（2026-12-08 用户决策）：

原来的内置清单是 ``models.toml`` 的 ``[llm.models]`` 静态表——既滞后（实测
DashScope ``GET /compatible-mode/v1/models`` 单页返回 195 个模型、全部带
``created``、``has_more: False``），又要人肉维护。现在改为运行时拉取，口径固定：

- 只保留 ``qwen*`` 自研（排除第三方托管，如 ``ZHIPU/GLM-5.4``、``stepfun/step-5``）；
- 排除日期快照副本（``-YYYY-MM-DD`` / ``-YYMMDD`` / ``-MMDD``）；
- 排除语音 / 实时 / 全模态（``asr/tts/audio/voice/speech/sambert/cosyvoice/
  realtime/omni``）与专用模型（``research/intent/doc/gui/ocr/embed/rerank/
  translate/character``、``qwen-mt-*``）；
- 按厂商 ``created`` 降序取前 10。

Key 链：显式 ``settings.dashscope_api_key`` > keyring（dashscope）> 环境变量
``DASHSCOPE_API_KEY``；其余（base_url / 协议 / 模型类型）全部走默认，用户不用配。

拉取失败或没 key 时返回空字典，由调用方提示用户——**不读任何配置文件兜底**。

@author aceFelix
@since 2026-12-08
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any, Sequence

#: 内置模型固定来自阿里云百炼（用户决策：内置 = 阿里云最新前 10）。
BUILTIN_VENDOR = "dashscope"

#: 内置模型数量上限。
BUILTIN_LIMIT = 10

#: 描述文案里的厂商显示名。
BUILTIN_VENDOR_LABEL = "阿里云百炼"

# 日期快照副本：-2026-04-16 / -260416 / -0902
_SNAPSHOT_RE = re.compile(r"-(?:\d{4}-\d{2}-\d{2}|\d{6}|\d{4})$")
# 语音 / 实时 / 全模态：都不是「拿来做对话」的模型
_VOICE_RE = re.compile(r"asr|tts|audio|voice|speech|sambert|cosyvoice|realtime|omni")
# 专用模型：研究/意图识别/文档/GUI/OCR/向量/重排/翻译/角色扮演
_SPECIAL_RE = re.compile(
    r"research|intent|doc|gui|ocr|embed|rerank|translate|character|mt-"
)

#: 进程内缓存：key 的 sha256 → {模型 id: 描述}。只缓存成功结果，失败下次重试。
_CACHE: dict[str, dict[str, str]] = {}


def is_builtin_candidate(model_id: str) -> bool:
    """模型 id 是否属于内置候选（纯函数）。

    @author aceFelix
    @since 2026-12-08
    """
    low = model_id.strip().lower()
    if not low.startswith("qwen"):
        return False
    if _SNAPSHOT_RE.search(low):
        return False
    if _VOICE_RE.search(low):
        return False
    if _SPECIAL_RE.search(low):
        return False
    return True


def filter_builtin_candidates(rows: Sequence[tuple[str, int]], *,
                              limit: int = BUILTIN_LIMIT) -> list[str]:
    """按口径过滤 + ``created`` 降序 + 取前 ``limit`` 个（纯函数）。

    先过滤再截断：被排除的模型（语音/快照/专用）不能占掉前 10 的名额。

    @author aceFelix
    @since 2026-12-08
    """
    kept = [(mid, int(created or 0)) for mid, created in rows
            if is_builtin_candidate(mid)]
    kept.sort(key=lambda item: item[1], reverse=True)
    if limit > 0:
        kept = kept[:limit]
    return [mid for mid, _ in kept]


def _format_desc(created: int) -> str:
    """描述文案：「阿里云百炼 · 2026-04-16 上线」。

    接口只给 ``id`` / ``created`` / ``owned_by``，没有中文名——不编造。

    @author aceFelix
    @since 2026-12-08
    """
    if not created:
        return BUILTIN_VENDOR_LABEL
    try:
        day = datetime.fromtimestamp(created).strftime("%Y-%m-%d")
    except (OverflowError, OSError, ValueError):
        return BUILTIN_VENDOR_LABEL
    return f"{BUILTIN_VENDOR_LABEL} · {day} 上线"


def _str_attr(settings: Any, name: str) -> str:
    """读 settings 上的字符串字段；非字符串（测试替身 / 脏配置）一律按空串处理。

    本模块的入参类型是 ``Any``（调用方可能传 Settings、SimpleNamespace 或 mock），
    直接 ``str()`` 会把 mock 对象变成一段非空文本，进而被当成"有 key"去发真实请求。

    @author aceFelix
    @since 2026-12-08
    """
    value = getattr(settings, name, "")
    return value.strip() if isinstance(value, str) else ""


def _resolve_api_key(settings: Any) -> str:
    """内置模型 key 链：显式 ``dashscope_api_key`` > keyring > 环境变量。

    ``model_manager`` 延迟导入：它会反过来引用本模块（内置判定），顶层导入会成环。

    @author aceFelix
    @since 2026-12-08
    """
    explicit = _str_attr(settings, "dashscope_api_key")
    if explicit:
        return explicit
    from agent.model_manager import _vendor_api_key, _vendor_env_key

    return _vendor_api_key(BUILTIN_VENDOR) or _vendor_env_key(BUILTIN_VENDOR)


def fetch_builtin_models(settings: Any = None) -> dict[str, str]:
    """内置模型清单 ``{模型 id: 描述}``；无 key / 拉取失败返回 ``{}``。

    结果按 key 的 sha256 进程内缓存（不落盘、不存明文 key），成功才写缓存。

    注意：实测 DashScope 单页返回全部模型（``has_more: False``）。若将来厂商分页，
    ``model_catalog._read_rows`` 只读首页，需要改成翻页拉取。

    @author aceFelix
    @since 2026-12-08
    """
    key = _resolve_api_key(settings)
    if not key:
        return {}
    cache_key = hashlib.sha256(key.encode("utf-8")).hexdigest()
    cached = _CACHE.get(cache_key)
    if cached is not None:
        return dict(cached)

    from agent.config.vendors import default_base_url
    from agent.llm import model_catalog

    rows, _reason = model_catalog.fetch_rows_with_reason(
        provider_sdk="openai",
        base_url=default_base_url(BUILTIN_VENDOR, "openai"),
        api_key=key,
        timeout=8.0,
    )
    if not rows:
        return {}

    picked = filter_builtin_candidates(rows)
    if not picked:
        return {}
    created_map = dict(rows)
    result = {mid: _format_desc(created_map.get(mid, 0)) for mid in picked}
    _CACHE[cache_key] = dict(result)
    return result


def unconfigured_model_warning(settings: Any, model: str) -> str | None:
    """启动期自检：当前模型「没有自定义配置、又不是顶层端点那一家」时返回告警文案。

    回归（真机 2026-12-08）：``model`` / ``last_model`` 写着 ``deepseek-flash`` 却没有
    ``[llm.custom_models."deepseek-flash"]`` 段时，启动会静默沿用顶层端点（百炼），
    第一句就 404 model_not_found，而报错文案只说「模型不存在」，看不出是发错了地址。

    **不发网络请求**：启动不能因为一句提示卡住，所以不拉内置清单，只做静态比对
    「模型名前缀推断的厂商」与「顶层端点 host 所属厂商」。自建网关/代理的 host 不在
    厂商表里、厂商端点由 SDK 自管、模型名认不出厂商——三种情况都没有事实依据，
    一律不告警（与 ``_switch_target_changed_vendor`` 的保守口径一致）。

    @author aceFelix
    @since 2026-12-08
    """
    name = (model or "").strip()
    base_url = _str_attr(settings, "base_url")
    if not name or not base_url:
        return None
    custom = getattr(settings, "custom_models", None)
    if isinstance(custom, dict) and name in custom:
        return None

    from agent.config.vendors import default_base_url, host_of, is_known_vendor_host
    from agent.model_manager import _infer_model_vendor

    vendor = _infer_model_vendor(name)
    if vendor in ("other", "custom"):
        return None
    official = default_base_url(vendor, _str_attr(settings, "provider_sdk") or "openai")
    if not official or not is_known_vendor_host(base_url):
        return None
    if host_of(official) == host_of(base_url):
        return None
    return (
        f"当前模型「{name}」没有自定义配置，且与默认端点（{host_of(base_url)}）不是同一家厂商，"
        "请求很可能 404。请用 /models → 添加其他模型 给它配端点与 Key，或切换到其他模型。"
    )


def builtin_model_ids(settings: Any = None) -> set[str]:
    """内置模型 id 集合（替代 ``name in settings.models`` 的判定）。

    @author aceFelix
    @since 2026-12-08
    """
    return set(fetch_builtin_models(settings))


def builtin_endpoint(settings: Any = None) -> tuple[str, str, str]:
    """内置模型的 ``(provider_sdk, base_url, api_key)``——内置模型怎么连的唯一真源。

    内置清单固定来自阿里云百炼，所以协议固定 OpenAI 兼容、端点固定百炼地址；
    key 走 :func:`_resolve_api_key` 那条链（显式 > keyring > 环境变量）。

    唯一的例外是用户**自建/代理的百炼端点**：顶层配置本身就是百炼 host 时沿用它的
    base_url，否则把 Qwen 打到别家端点只会 404/401（内置模型不由任何配置文件决定）。

    @author aceFelix
    @since 2026-12-08
    """
    from agent.config.vendors import default_base_url, host_of

    official = default_base_url(BUILTIN_VENDOR, "openai")
    explicit = _str_attr(settings, "default_base_url") or _str_attr(settings, "base_url")
    base_url = explicit if explicit and host_of(explicit) == host_of(official) else official
    return "openai", base_url, _resolve_api_key(settings)


def reset_builtin_cache() -> None:
    """清空进程内缓存（测试用）。

    @author aceFelix
    @since 2026-12-08
    """
    _CACHE.clear()
