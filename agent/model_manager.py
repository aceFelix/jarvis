"""模型管理模块。

负责自定义模型表单、模型切换、模型列表展示等与 LLM 模型相关的交互逻辑。

@author aceFelix
"""

from __future__ import annotations

import os
from dataclasses import replace
from typing import Any

from agent.config.settings import Settings
from agent.core.query_loop import QueryLoop
from agent.llm.model_capability import (
    BUILTIN_MODEL_TYPE,
    MODEL_TYPE_MULTIMODAL,
    MODEL_TYPE_TEXT,
    describe_model_type,
    normalize_model_type,
    resolve_model_type,
    vision_form_default,
)
from agent.ui.cli import RichCLI


# 模型厂商选项，用于 /models 添加/编辑模型表单。
# value 会作为 provider/vendor 写入配置；label 为界面显示文本。
_MODEL_VENDOR_OPTIONS: list[tuple[str, str]] = [
    ("deepseek", "DeepSeek"),
    ("dashscope", "阿里云 DashScope"),
    ("zhipu", "智谱 BigModel"),
    ("moonshot", "Moonshot AI"),
    ("minimax", "MiniMax"),
    ("siliconflow", "SiliconFlow（硅基流动）"),
    ("xiaomimimo", "Xiaomi MIMO"),
    ("google", "Google AI"),
    ("openai", "OpenAI"),
    ("anthropic", "Anthropic"),
    ("other", "其他"),
]

# 厂商 value → 显示名，用于 /models 列表分组标题。
_VENDOR_LABELS: dict[str, str] = {value: label for value, label in _MODEL_VENDOR_OPTIONS}

# 模型类型表单选项。添加、改自定义、改内置三处表单共用（以前各抄一份，
# 改选项时容易漏掉一处，而三处的默认值确实曾不一致）。
#
# 为什么没有 unknown 这一项：选项是要用户拿主意的决定，而“我不知道”不是一个
# 可执行的决定——没确认过的配置打开表单时映射到保守那一边（vision_form_default），
# 用户看过一眼表单保存后它就从 unknown 变成确定值，这正是我们想要的。
# @author aceFelix
_MODEL_TYPE_OPTIONS: list[tuple[str, str]] = [
    (MODEL_TYPE_MULTIMODAL, "多模态 - 支持图片识别"),
    (MODEL_TYPE_TEXT, "纯文本 - 禁用视觉（省 token）"),
]


__all__ = [
    "_MODEL_VENDOR_OPTIONS",
    "_VENDOR_LABELS",
    "_infer_model_vendor",
    "_infer_base_url",
    "_add_custom_model_flow",
    "_pick_model_action",
    "_edit_custom_model",
    "_edit_builtin_model",
    "_delete_custom_model",
    "_remove_custom_model_from_toml",
    "_switch_model",
    "_list_models",
]


def _infer_model_vendor(model_name: str, cfg: dict[str, Any] | None = None) -> str:
    """推断模型所属厂商。

    优先使用自定义模型配置中的 vendor 字段；
    否则根据模型名前缀推断；无法推断时返回 "other"。

    Args:
        model_name: 模型名。
        cfg: 自定义模型配置字典，可选。

    Returns:
        厂商 value（对应 _MODEL_VENDOR_OPTIONS 中的 value）。

    @author aceFelix
    """
    if cfg and isinstance(cfg, dict):
        vendor = cfg.get("vendor") or cfg.get("provider")
        if vendor:
            # zai 是接口类型（智谱 ZhipuAi SDK），不是厂商，映射回 zhipu
            if vendor == "zai":
                return "zhipu"
            if vendor in _VENDOR_LABELS:
                return vendor
    name_lower = model_name.lower()
    if name_lower.startswith("qwen"):
        return "dashscope"
    if name_lower.startswith("deepseek"):
        return "deepseek"
    if name_lower.startswith("glm"):
        return "zhipu"
    if name_lower.startswith("siliconflow"):
        return "siliconflow"
    # MiniMax / Moonshot / OpenAI 等模型名通常与厂商名一致
    for vendor, _ in _MODEL_VENDOR_OPTIONS:
        if name_lower.startswith(vendor):
            return vendor
    return "other"


def _infer_base_url(vendor: str, api_format: str) -> str:
    """根据厂商和接口协议推断默认 Base URL。

    **不在这里维护第二张表**：厂商 → 默认地址的单一来源是
    ``agent/config/vendors.py``（首启 `/init` 也用同一份）。历史上两处各写一份，
    立刻漂移成「DeepSeek 少了 `/v1`、小米 MiMo 只在一边有」——首启配的能连通，
    用 `/models` 添加的同厂商模型连不通。

    DashScope / 智谱 ZhipuAi SDK 模式由 SDK 内部管理 endpoint，返回空串；
    未知厂商同样返回空串，由用户手动填写。

    @author aceFelix
    """
    from agent.config.vendors import default_base_url

    return default_base_url(vendor, api_format)


def _vendor_env_key(vendor: str) -> str:
    """按厂商读环境变量 Key（表单留空且 keyring 没有时的第二兜底）。"""
    names = {
        "dashscope": ("DASHSCOPE_API_KEY",),
        "deepseek": ("DEEPSEEK_API_KEY",),
        "openai": ("OPENAI_API_KEY", "JARVIS_API_KEY"),
        "zhipu": ("ZAI_API_KEY", "ZHIPU_API_KEY", "ZHIPUAI_API_KEY"),
        "anthropic": ("ANTHROPIC_API_KEY",),
        "moonshot": ("KIMI_API_KEY", "MOONSHOT_API_KEY"),
        "minimax": ("MINIMAX_API_KEY",),
        "siliconflow": ("SILICONFLOW_API_KEY",),
        "xiaomimimo": ("MIMO_API_KEY", "XIAOMIMIMO_API_KEY"),
        "google": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    }.get(vendor, ())
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def _rank_catalog_models(vendor: str, models: list[str]) -> list[str]:
    """过滤专用模型并按“版本新→旧”排序（尤其 DashScope 不按时间返回）。

    Args:
        vendor: 厂商 key；DashScope 会按 qwen 版本号/档位排序。
        models: 厂商返回的模型 id。

    @author aceFelix
    @since 2026-12-06
    """
    import re

    noise = (
        "embedding", "embed", "rerank", "tts", "asr", "whisper",
        "cosyvoice", "paraformer", "wanx", "ocr", "image", "video",
        "diffusion", "flux", "sam",
    )
    chat = [m for m in models if not any(n in m.lower() for n in noise)] or models
    if vendor == "zhipu":
        def _glm_key(mid: str) -> tuple:
            m = re.search(r"glm[-_]?(\d+(?:\.\d+)?)", mid.lower())
            if not m:
                return (-1.0, -1, mid)
            low = mid.lower()
            base = 0 if "air" in low else 1
            return (float(m.group(1)), base, mid)
        glm = [m for m in chat if "glm" in m.lower()]
        others = [m for m in chat if "glm" not in m.lower()]
        return sorted(glm, key=_glm_key, reverse=True) + others if glm else chat
    if vendor != "dashscope":
        return chat

    def _key(mid: str) -> tuple:
        m = re.search(r"qwen(\d+(?:\.\d+)?)", mid.lower())
        if not m:
            return (-1.0, 0, -1, mid)
        version = float(m.group(1))
        low = mid.lower()
        tier = 3 if "max" in low else 2 if "plus" in low else 1 if "flash" in low else 0
        alias = 0 if re.search(r"-\d{4}-\d{2}-\d{2}$", low) else 1
        return (version, alias, tier, mid)

    qwen = [m for m in chat if "qwen" in m.lower()]
    if not qwen:
        return chat
    # 同一版本+档位已有别名时，丢掉日期快照（避免占满前 5）
    aliases = {
        (_key(m)[0], _key(m)[2])
        for m in qwen
        if _key(m)[1] == 1
    }
    qwen = [m for m in qwen if not (_key(m)[1] == 0 and (_key(m)[0], _key(m)[2]) in aliases)]
    others = [m for m in chat if "qwen" not in m.lower()]
    return sorted(qwen, key=_key, reverse=True) + others


def _vendor_catalog_options(values: dict[str, str]) -> list[tuple[str, str]]:
    """表单“模型名”字段的动态选项：拉取该厂商最新 5 个模型。

    Key 依次取表单 > keyring > 厂商环境变量；无 Key/拉取失败返回空列表，
    字段会自动退化为手动输入。

    @author aceFelix
    @since 2026-12-06
    """
    from agent.llm import model_catalog

    vendor = (values.get("模型厂商") or "deepseek").strip()
    key = (values.get("API Key") or "").strip()
    key = key or _vendor_api_key(vendor) or _vendor_env_key(vendor)
    if not key:
        return []
    api_format = "anthropic" if vendor == "anthropic" else "openai"
    base_url = _infer_base_url(vendor, api_format)
    models, _reason = model_catalog.fetch_with_reason(
        api_format=api_format,
        base_url=base_url,
        api_key=key,
        timeout=6.0,
    )
    ranked = _rank_catalog_models(vendor, models)[:5]
    return [(m, m) for m in ranked]


def _add_custom_model_flow(ui: RichCLI, settings: Settings) -> bool:
    """两步式添加自定义模型：填参数 → 拉取并选择模型。

    表单内「模型名」为 catalog 字段：焦点移入时即时拉取该厂商最新 5 个模型，
    在字段下方展开供 ↑↓ 选择（也可手动输入），不需要提交后二次弹窗。

    Returns:
        True 表示添加成功（settings.custom_models 已更新）。
    """
    from agent.ui.terminal_picker import form_input

    fields = [
        {
            "name": "模型厂商",
            "type": "select",
            "options": _MODEL_VENDOR_OPTIONS,
            "default": "deepseek",
        },
        {
            "name": "API Key",
            "type": "password",
            "placeholder": "留空使用全局 Key（keyring / 环境变量）",
            "default": "",
        },
        {
            "name": "模型名",
            "type": "catalog",
            "loader": _vendor_catalog_options,
            "placeholder": "移动到此处自动拉取该厂商最新 5 个模型…",
        },
        {
            "name": "接口类型",
            "type": "select",
            "options": [
                ("openai", "OpenAI 兼容"),
                ("anthropic", "Anthropic"),
                ("dashscope", "DashScope SDK（qwen 原生）"),
                ("zai", "智谱 ZhipuAi SDK"),
            ],
            "default": "openai",
        },
        {
            "name": "Base URL",
            "type": "text",
            "placeholder": "留空自动推断（例如: https://api.deepseek.com）",
            "default": "",
        },
        {
            "name": "模型类型",
            "type": "select",
            "options": _MODEL_TYPE_OPTIONS,
            # 新模型保守给 text（见 docs/roadmap/memory-config/PLAN-self-config.md P4 记录 ②）
            "default": MODEL_TYPE_TEXT,
        },
    ]

    result = form_input(title="添加自定义模型", fields=fields)
    if result is None:
        ui.info("已取消")
        return False

    provider_type = result["接口类型"]
    vendor = result.get("模型厂商", "deepseek") or "deepseek"
    base_url = (result.get("Base URL") or "").strip()
    # Base URL 留空时按厂商自动推断，减少用户手动填写。
    if not base_url:
        base_url = _infer_base_url(vendor, provider_type)
    api_key = (result.get("API Key") or "").strip()
    model_type = result["模型类型"]

    name = (result.get("模型名") or "").strip()
    if not name:
        ui.warn("未选择模型（列表没拉到时可选手动输入）")
        return False

    config = {
        "name": name,
        "provider": vendor,       # 模型提供商（vendor），如 deepseek
        "api_format": provider_type,  # API 协议，如 openai / anthropic
        "base_url": base_url,
        "api_key": api_key,
        "model_type": model_type,
        # 保留旧字段名以兼容旧代码读取
        "vendor": vendor,
        "provider_type": provider_type,
    }

    try:
        from agent.config.settings import save_custom_model
        if save_custom_model(name, config):
            settings.custom_models[name] = config
            mlabel = describe_model_type(model_type)
            ui.info(f"模型「{name}」已添加并保存（{mlabel}）")
            return True
        else:
            ui.warn("保存失败：无法写入 ~/.jarvis/models.toml")
            return False
    except Exception as e:
        ui.error(f"保存模型失败: {e}")
        return False


def _pick_model_action(ui: RichCLI, model_name: str, *, allow_delete: bool = True) -> str | None:
    """弹出操作菜单：修改配置 / 删除模型 / 取消。返回 "edit" / "delete" / None。"""
    from agent.ui.terminal_picker import pick_from_list

    items = [
        ("edit", "修改配置", f"修改「{model_name}」的接口/Key/类型等参数"),
    ]
    if allow_delete:
        items.append(("delete", "删除模型", f"从列表中移除「{model_name}」（不可恢复）"))
    items.append(("cancel", "取消", "返回模型列表"))
    return pick_from_list(items, title=f"管理「{model_name}」", current="cancel")


def _edit_custom_model(ui: RichCLI, settings: Settings, name: str) -> str | None:
    """弹出表单编辑自定义模型配置，保存到 TOML 和内存。

    Returns:
        最终保存的模型名（用户可能改了名）；取消、配置无效或保存失败返回 ``None``。
        返回名字而不是 bool，是因为调用方需要知道“改的是不是运行中的那个模型”
        以及“改名后应该切到哪个名字”。

    @author aceFelix
    """
    from agent.ui.terminal_picker import form_input

    cfg = settings.custom_models.get(name)
    if not isinstance(cfg, dict):
        ui.warn(f"模型「{name}」配置无效")
        return None

    fields = [
        {
            "name": "模型厂商", "type": "select",
            "options": _MODEL_VENDOR_OPTIONS,
            "default": cfg.get("provider") or cfg.get("vendor", "deepseek"),
        },
        {"name": "模型名", "type": "text", "default": name},
        {"name": "API Key", "type": "password", "default": cfg.get("api_key", "")},
        {
            "name": "接口类型", "type": "select",
            "options": [
                ("openai", "OpenAI 兼容"),
                ("anthropic", "Anthropic"),
                ("dashscope", "DashScope SDK（qwen 原生）"),
                ("zai", "智谱 ZhipuAi SDK"),
            ],
            "default": cfg.get("api_format") or cfg.get("provider_type", "openai"),
        },
        {"name": "Base URL", "type": "text", "default": cfg.get("base_url", "")},
        {
            "name": "模型类型", "type": "select",
            "options": _MODEL_TYPE_OPTIONS,
            # 历史配置可能没写 model_type → unknown，表单上落到保守的一边（text）
            "default": vision_form_default(cfg.get("model_type")),
        },
    ]

    result = form_input(title=f"修改「{name}」", fields=fields)
    if result is None:
        ui.info("已取消")
        return None

    new_name = (result.get("模型名") or "").strip()
    if not new_name:
        ui.warn("模型名不能为空")
        return None

    new_vendor = result.get("模型厂商", "deepseek") or "deepseek"
    new_api_format = result["接口类型"]
    new_base_url = (result.get("Base URL") or "").strip()
    # Base URL 留空时按厂商自动推断。
    if not new_base_url:
        new_base_url = _infer_base_url(new_vendor, new_api_format)
    new_config = {
        "name": new_name,
        "provider": new_vendor,
        "api_format": new_api_format,
        "base_url": new_base_url,
        "api_key": (result.get("API Key") or "").strip(),
        "model_type": result["模型类型"],
        # 保留旧字段名以兼容
        "vendor": new_vendor,
        "provider_type": new_api_format,
    }

    from agent.config.settings import save_custom_model

    # 先存新名，成功后再删旧名。旧顺序（先删后存）在保存失败时会把用户
    # 现有模型直接从内存里抹掉——一次写盘失败就丢配置。@author aceFelix
    if not save_custom_model(new_name, new_config):
        ui.warn("保存失败")
        return None

    settings.custom_models[new_name] = new_config
    if new_name != name:
        _remove_custom_model_from_toml(name)
        settings.custom_models.pop(name, None)
    ui.info(f"模型「{new_name}」配置已更新")
    return new_name


def _edit_builtin_model(ui: RichCLI, settings: Settings, name: str) -> str | None:
    """编辑内置模型（qwen 系列等）的覆盖配置。

    内置模型名固定不可改（来自项目级 configs/models.toml 的 [llm.models]），
    这里编辑的是"用户级覆盖配置"：保存到 ~/.jarvis/models.toml 的
    [llm.custom_models."{name}"] 节，启动时和 /models 切换时会优先使用此配置
    而非内置默认（settings 顶层的 provider/base_url/api_key）。

    默认值取自 settings 顶层字段（即 models.toml 原始的 provider/base_url/api_key），
    若 last_model 曾覆盖到自定义模型，则用 default_* 字段恢复原始值作为默认。

    Returns:
        保存成功返回模型名（内置模型名不可改）；取消或失败返回 ``None``。

    @author aceFelix
    """
    from agent.ui.terminal_picker import form_input

    # 默认值：优先用 default_*（last_model 覆盖前的原始值），否则用当前 settings 字段
    default_vendor = settings.default_provider or settings.provider or "dashscope"
    default_api_fmt = settings.default_api_format or settings.api_format or "openai"
    default_base_url = settings.default_base_url or settings.base_url or ""
    default_api_key = settings.default_api_key or settings.api_key or ""

    # 若该内置模型已有自定义覆盖配置，用其作为默认值
    existing = settings.custom_models.get(name)
    if isinstance(existing, dict):
        default_vendor = existing.get("provider") or existing.get("vendor", default_vendor)
        default_api_fmt = existing.get("api_format") or existing.get("provider_type", default_api_fmt)
        # DashScope / 智谱 ZhipuAi SDK 模式下 base_url 由 SDK 内部自管，
        # 用空字符串避免误填 OpenAI 兼容路径。
        if default_api_fmt in ("dashscope", "zai"):
            default_base_url = ""
        else:
            default_base_url = existing.get("base_url", default_base_url) or default_base_url
        default_api_key = existing.get("api_key", default_api_key) or default_api_key
        # 已有覆盖配置但没写 model_type → unknown（不能替用户猜成多模态）
        default_model_type = normalize_model_type(existing.get("model_type"))
    else:
        # 未覆盖时，若顶层 api_format 是 dashscope 或 zai，base_url 也用空（避免误导）
        if default_api_fmt in ("dashscope", "zai"):
            default_base_url = ""
        default_model_type = BUILTIN_MODEL_TYPE

    fields = [
        {
            "name": "模型厂商", "type": "select",
            "options": _MODEL_VENDOR_OPTIONS,
            "default": default_vendor,
        },
        {"name": "API Key", "type": "password", "default": default_api_key},
        {
            "name": "接口类型", "type": "select",
            "options": [
                ("openai", "OpenAI 兼容"),
                ("anthropic", "Anthropic"),
                ("dashscope", "DashScope SDK（qwen 原生）"),
                ("zai", "智谱 ZhipuAi SDK"),
            ],
            "default": default_api_fmt,
        },
        {"name": "Base URL", "type": "text", "default": default_base_url},
        {
            "name": "模型类型", "type": "select",
            "options": _MODEL_TYPE_OPTIONS,
            "default": vision_form_default(default_model_type),
        },
    ]

    result = form_input(title=f"修改内置模型「{name}」", fields=fields)
    if result is None:
        ui.info("已取消")
        return None

    vendor = result.get("模型厂商", "dashscope") or "dashscope"
    api_fmt = result["接口类型"]
    base_url = (result.get("Base URL") or "").strip()
    # Base URL 留空时按厂商自动推断。
    if not base_url:
        base_url = _infer_base_url(vendor, api_fmt)
    api_key = (result.get("API Key") or "").strip()
    model_type = result["模型类型"]

    config = {
        "name": name,
        "provider": vendor,
        "api_format": api_fmt,
        "base_url": base_url,
        "api_key": api_key,
        "model_type": model_type,
        # 保留旧字段名以兼容旧代码读取
        "vendor": vendor,
        "provider_type": api_fmt,
    }

    from agent.config.settings import save_custom_model
    if save_custom_model(name, config):
        settings.custom_models[name] = config
        # 不再笼统地说“重启后生效”：若改的正是运行中的模型，/models 会立刻
        # 按新配置重建 provider（见 handle_models 的 force 分支）。
        ui.info(f"内置模型「{name}」已保存自定义覆盖配置（改的是当前模型则立刻生效）")
        return name
    ui.warn("保存失败：无法写入 ~/.jarvis/models.toml")
    return None


def _delete_custom_model(ui: RichCLI, settings: Settings, name: str) -> None:
    """确认并删除自定义模型。"""
    from agent.ui.terminal_picker import pick_from_list

    confirm_items = [
        ("yes", "确认删除", f"永久移除「{name}」"),
        ("no", "取消", "保留模型"),
    ]
    choice = pick_from_list(confirm_items, title=f"⚠ 确认删除「{name}」？", current="no")
    if choice != "yes":
        ui.info("已取消")
        return

    _remove_custom_model_from_toml(name)
    settings.custom_models.pop(name, None)
    ui.info(f"模型「{name}」已删除")


def _remove_custom_model_from_toml(name: str) -> None:
    """从 ~/.jarvis/models.toml 中移除指定自定义模型段（/models 删除）。

    2026-09 模型域拆分后，写入/删除实现统一在 agent/config/models_config.py。

    @author aceFelix
    """
    from agent.config.models_config import remove_custom_model

    remove_custom_model(name)


def _vendor_api_key(vendor: str) -> str:
    """按厂商从系统 keyring 取 API Key；取不到返回空串（由调用方决定回落）。

    为什么跨厂商切换时必须连带查 key：`keyring_store` 的策略是「TOML 不再写入 api_key
    明文（由 keyring 接管）」（S-01），所以自定义模型条目里的 `api_key` **正常就是空的**。
    旧代码拿它做差异判据、空则继承当前 key，于是切回原厂商时带着别家的 key——
    端点修好之后只会从 404 变成 401。查不到不报错：仍由调用方继承 `settings.api_key`。

    @author aceFelix
    """
    if not vendor or vendor in ("other", "custom"):
        return ""
    try:
        from agent.config.keyring_store import load_api_key

        return load_api_key(vendor) or ""
    except Exception:  # noqa: BLE001 - keyring 不可用（无 Secret Service / CI）降级为继承
        return ""


def _switch_target_changed_vendor(
    target_vendor: str, api_fmt: str, cfg: dict[str, Any], base: Settings
) -> bool:
    """判定「目标模型所属厂商」与「运行中 provider 所属厂商」是否已不是同一家。

    只在 cfg 未显式写 base_url（即依赖推断）时参与重建判定。三个不重建的安全边界：
    - 厂商推不出来（custom/other 或模型名不带前缀）：无事实依据，不折腾；
    - 该厂商端点由 SDK 自管（`_infer_base_url` 返回空串）：无 host 可比；
    - 当前 base_url 的 host 不在厂商表里（用户自配网关/代理）：不能拿它当
      「厂商不对」的证据，否则会把本该走代理的流量拐到官方地址。

    @author aceFelix
    """
    if cfg.get("base_url") or not target_vendor or target_vendor in ("other", "custom"):
        return False
    from agent.config.vendors import host_of, is_known_vendor_host

    expected_url = _infer_base_url(target_vendor, api_fmt)
    if not expected_url or not is_known_vendor_host(base.base_url):
        return False
    return host_of(expected_url) != host_of(base.base_url)


def _build_switched_provider(
    settings: Settings,
    provider: object,
    model_name: str,
    *,
    baseline: Settings | None = None,
    force: bool = False,
) -> tuple[object, str, Settings]:
    """按目标模型构造 provider（REPL /model 与工作台热切换共用）。

    自定义模型：先解析该模型**应有**的端点与密钥（显式配置 > 按归属厂商推断 > 留空则
    继承当前），再与「当前 provider 端点」比较 api_format / base_url / api_key，有差异
    才重建，否则复用原 provider 并同步 model_type（同厂商不同模型可能是 text/multimodal）。
    内置模型：一律按 default_* 字段恢复原始端点重建，避免从自定义模型切回时
    误连到自定义端点。

    Args:
        settings: 当前 provider 的端点配置快照。REPL 传全局 settings；热切换
            传上次构造 provider 时的快照，保证比较基准与运行中的 provider 一致
            —— 否则「自定义 → 内置 → 自定义」往返会被误判为无需重建，
            复用到内置端点的 provider。
        provider: 当前 provider（复用判定用）。
        model_name: 目标模型名。
        baseline: **运行中 provider 实际是用哪份配置建的**。与 settings 分开是为了
            `/init` 那条路：它先把新值写回 ``ctx.settings``（原地改，别的模块
            持有同一引用），再调这里切模型。若拿被改过的 settings 当比较基准，
            「差异」早被自己抹掉了 → 永远判定无需重建 → 复用启动时那个旧
            provider，于是「✓ 连接成功」之后下一句话仍打旧端点/旧 key。
            None 表示沿用 settings（调用方保证 settings 就是运行中那份快照）。
        force: 无条件重建。给``/models → 修改配置``用：编辑的若正是**运行中**
            那个模型，端点类字段可能一字未变（只改了 model_type）或改在
            ``baseline`` 看不见的地方，靠差异判断就会静默复用旧 provider。
            桌面壳走的是 ``model_switch.handle_switch_model(force=True)``，
            这里对齐它。

    Returns:
        ``(provider, model_desc, used_settings)``：新 provider（可能是入参本身）、
        展示用模型描述、描述该 provider 端点的 settings 快照（调用方留存，
        作为下一次切换的比较基准）。

    @author aceFelix
    """
    new_provider = provider
    new_is_custom = model_name in settings.custom_models
    # 比较基准：运行中 provider 的端点，而不是「刚写进去的新值」
    base = baseline if baseline is not None else settings

    # 延迟导入 _build_provider，避免 model_manager 与 bootstrap 模块循环引用
    from agent.bootstrap import _build_provider

    if new_is_custom:
        # 自定义模型 → 检查是否需要重建 provider（不同 base_url/api_key/api_format）
        cfg = settings.custom_models[model_name]
        # 兼容旧字段名 provider_type
        api_fmt = cfg.get("api_format") or cfg.get("provider_type", "openai")
        current_ptype = base.api_format.lower()
        # 目标模型「应有」的密钥：显式配置 > 按归属厂商查 keyring > 留空（继承当前）。
        # keyring 接管后 cfg.api_key 正常就是空的，旧代码拿它做判据等于永不触发。
        target_vendor = _infer_model_vendor(model_name, cfg)
        expected_api_key = cfg.get("api_key") or _vendor_api_key(target_vendor)

        # cfg 未写 base_url 时不能直接比全串：官方地址写法本就可能和当前不一致
        # （`api.deepseek.com` vs `…/v1`），比全串会把同厂商误判成需要重建；而用户自配
        # 网关时按厂商推断会拿错地址。所以这里判的是「厂商归属变了没有」：
        #   同厂商 → 保持复用（省重建）；跨厂商 → 必须重建（修 404）；
        #   当前 host 不在厂商表里（自建代理/内网端点）→ 保守不动，不把流量从代理上拐走。
        # 旧实现这里直接拿 cfg.get("base_url") 参与比较，而它正常为空（/models 添加时
        # 留空即按厂商推断），于是三条判据全部短路 → 复用上一个厂商的 provider →
        # 把 deepseek-flash 发到 dashscope 的 compatible-mode 端点拿回 404。
        vendor_changed = _switch_target_changed_vendor(target_vendor, api_fmt, cfg, base)

        # 四条差异判据，任一成立即重建：协议类型 / 显式配置的端点 / 应有密钥 / 厂商归属变更。
        # force 则无条件重建（见上方 docstring：编辑运行中的模型不能靠差异判断）。
        # 写成并列变量而不是 if-elif 链：这里本来就是“或”语义，链式写法会掩盖
        # 判据之间的平等关系（也是 ruff SIM114 报的点）。
        differs_format = api_fmt.lower() != current_ptype
        differs_explicit_url = bool(cfg.get("base_url")) and cfg["base_url"] != base.base_url
        differs_key = bool(expected_api_key) and expected_api_key != base.api_key
        needs_new_provider = bool(force) or any((
            differs_format,
            differs_explicit_url,
            differs_key,
            vendor_changed,
        ))

        # 没写或写法认不出来 → unknown（provider 会按无视觉处理），不再默认多模态
        mtype = normalize_model_type(cfg.get("model_type"))
        if needs_new_provider:
            # 克隆 settings 并覆盖为自定义模型配置：端点用「显式配置 > 按厂商推断 >
            # 继承当前」（推断不出保持旧行为，不增加「切不过去」的新失败），密钥用上面
            # 解析出的应有值。
            expected_base_url = cfg.get("base_url") or _infer_base_url(target_vendor, api_fmt)
            custom_settings = replace(
                settings,
                provider=cfg.get("provider", api_fmt),
                api_format=api_fmt,
                base_url=expected_base_url or settings.base_url,
                api_key=expected_api_key or settings.api_key,
            )
            new_provider = _build_provider(custom_settings, model_type=mtype)
            used_settings = custom_settings
        else:
            # 复用同一个 provider，但必须同步 model_type（同厂商不同模型可能是 text/multimodal/unknown）
            if hasattr(new_provider, "set_model_type"):
                new_provider.set_model_type(mtype)
            # 复用 → 端点配置仍是入参快照描述的那份
            used_settings = settings
    else:
        # 内置模型 → 用 models.toml 原始 api_format/base_url 重建 provider
        # 若启动时 last_model 是自定义模型，settings 字段已被覆盖，
        # 需用 default_* 字段恢复原始值，否则内置模型会错误地连到自定义模型端点
        if settings.default_provider or settings.default_base_url or settings.default_api_key:
            clean_settings = replace(
                settings,
                provider=settings.default_provider or settings.provider,
                api_format=settings.default_api_format or settings.api_format,
                base_url=settings.default_base_url or settings.base_url,
                api_key=settings.default_api_key or settings.api_key,
            )
        else:
            clean_settings = settings
        # 内置模型走 resolve：有覆盖配置（/models 改内置模型写的就是 custom_models）
        # 时拿用户声明的值，没有才用发货清单的 BUILTIN_MODEL_TYPE。
        # 以前这里硬写 "multimodal"，等于把刚编辑过的覆盖配置当成不存在。
        # @author aceFelix
        new_provider = _build_provider(
            clean_settings, model_type=resolve_model_type(clean_settings, model_name)
        )
        used_settings = clean_settings

    # 视觉能力提示（desc 取自当前快照的模型表，与 UI 展示口径一致）。
    # 三态而不是两态：把 unknown 念成“多模态”是同一句谎的另一个说法。
    # @author aceFelix
    model_desc = settings.models.get(model_name, "")
    if model_name in settings.custom_models:
        raw = settings.custom_models[model_name]
        cfg = raw if isinstance(raw, dict) else {}
        label = describe_model_type(cfg.get("model_type"))
        model_desc = f"{label}（{model_desc or cfg.get('name', model_name)}）"
    return new_provider, model_desc, used_settings


def _vision_flipped(old: object, new: object) -> bool:
    """两个 provider 之间「图片能不能进模型」是否翻转。

    供 REPL 切换与工作台热切换共用（两边都需要知道要不要重拼提示词）。

    没有 ``has_vision`` 属性（测试替身、mock provider）时按「有视觉」处理：宁可
    多拼一次提示词（代价是丢一段前缀缓存），也不要漏掉真需要降级约束的那次切换。

    @author aceFelix
    """
    return bool(getattr(old, "has_vision", True)) != bool(getattr(new, "has_vision", True))


def _switch_model(
    ui: RichCLI,
    settings: Settings,
    provider: object,
    registry: object,
    orchestrator: object,
    system_prompt: str,
    model_name: str,
    *,
    baseline: Settings | None = None,
    force: bool = False,
) -> tuple[object, object, str] | None:
    """切换模型并返回新的 (provider, loop, model_name)。

    如果自定义模型指定了不同的 api_format/base_url/api_key，会重建 provider
    （见 _build_switched_provider）。Returns None 表示无需切换。

    Args:
        baseline: 运行中 provider 的端点快照；`/init` 那种「先改 settings 再切」
            的调用方必须传，否则差异被自己抹掉、复用旧 provider。详见
            `_build_switched_provider`。
        force: 目标与当前同名时仍按**现配置**重建 provider。`/models → 修改
            配置` 改的往往就是运行中那个模型：不加这一条，“同名即当前”的
            短理会把用户刚改的 base_url / key / 类型全部挡在门外，于是
            「配置已更新」之后下一句话仍打旧端点（真机实测的 Connection error）。
    """
    old_model = getattr(provider, '_model', '')
    if model_name == old_model and not force:
        return None

    new_provider, model_desc, _used_settings = _build_switched_provider(
        settings, provider, model_name, baseline=baseline, force=force
    )
    # 记录当前模型名，供下次 _switch_model 判断是否需要重置
    new_provider._model = model_name

    # 图片通路翻转 → 重拼 system prompt：视觉输入段是按切换前的模型拼的，切到
    # 无视觉模型却留着「你能看图」的提示词，本次修复就只在 provider 层生效。
    # 只在翻转时重拼：不翻转不该白白丢掉整段前缀缓存。
    # @author aceFelix
    if _vision_flipped(provider, new_provider) and registry is not None:
        from agent.prompts.system import compose_system_prompt

        system_prompt = compose_system_prompt(settings, registry, model_name=model_name)

    new_loop = QueryLoop(
        provider=new_provider,
        registry=registry,
        orchestrator=orchestrator,
        system=system_prompt,
        model=model_name,
        max_iterations=settings.max_iterations,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
        enable_compaction=settings.context_compaction,
        context_window=settings.context_window,
        compact_ratio=settings.compact_ratio,
        compact_refreeze_growth=settings.compact_refreeze_growth,
        compact_max_output_tokens=settings.compact_max_output_tokens,
        vendor_fallback=settings.vendor_fallback,
        custom_models=settings.custom_models,
    )

    ui.info(f"模型已切换为: {model_name}（{model_desc}）")
    # 持久化当前模型，下次启动自动恢复
    try:
        from agent.config.settings import save_last_model
        save_last_model(model_name)
    except Exception:
        pass
    return new_provider, new_loop, model_name


def _list_models(ui: RichCLI, settings: Settings, current: str) -> None:
    """列出可选模型列表，标注当前模型。"""
    models = settings.models
    if not models:
        if ui._console:
            ui._console.print("[dim]暂无配置的可选模型（在 models.toml [llm.models] 里添加）[/dim]")
        else:
            print("暂无配置的可选模型（在 models.toml [llm.models] 里添加）")
        return

    if ui._console:
        from rich.table import Table
        table = Table(title="可选模型", show_header=True)
        table.add_column("模型", style="cyan", no_wrap=True)
        table.add_column("说明", style="dim")
        for name, desc in models.items():
            marker = " ★ 当前" if name == current else ""
            table.add_row(name + marker, str(desc))
        ui._console.print(table)
    else:
        print("[可选模型]")
        for name, desc in models.items():
            mark = " ★ 当前" if name == current else ""
            print(f"  {name}{mark}  — {desc}")
