"""厂商默认表 —— 首启引导（`/init`）与 `/models` 添加模型共用的**唯一**默认值来源。

为什么要单独一个模块（2026-10 实测后改的）：

原先同一份「厂商 → 默认 base_url」在两个地方各写一遍——`init_command._VENDORS`
和 `model_manager._infer_base_url`。两处立刻漂移了：首启表里 DeepSeek 是
`https://api.deepseek.com/v1`，推断表里是 `https://api.deepseek.com`（少了 `/v1`），
小米 MiMo 更是只在首启表里有。结果是「首启配出来的模型能连通，用 `/models`
添加的同厂商模型连不通」——同一个厂商，两条入口给出两个地址。

现在只保留这张表：`/init` 直接读它，`/models` 的 base_url 留空时也从这里推断。

字段说明：

- ``key``           写入配置的 vendor 值（`/init` 与 `/models` 表单共用）
- ``name``/``desc`` 仅供界面展示，**不写具体型号**——写上去就是下一张会过期的表
- ``default_model`` 断网/无 key 时的兜底款，不是"推荐款"
- ``default_base_url`` 该厂商的接入地址；空串表示由 SDK 自己管（或必须问用户）
- ``provider_sdk``    协议类型：``openai`` / ``anthropic``（决定用哪个 Provider 类）

@author aceFelix
"""

from __future__ import annotations

#: 内置厂商表（顺序即选择器里的顺序）。
#:
#: `default_model` 只是**断网/无 key 时的兜底**。首启拿到 key 后会实时拉取在线
#: 模型列表（`agent/llm/model_catalog.py`），**不依赖这张表是否最新**。
#: 2026-10-27 用真实 key 实测 `GET /models` 修正过三处兜底：DeepSeek 账号里只有
#: `deepseek-flash` / `deepseek-v4-pro`（`deepseek-v4-flash` 已不在列表）；MiniMax
#: 返回的是 `MiniMax-M3`（模型 id 大小写敏感）；小米返回里没有 `mimo-v2.5-pro`，
#: 且前四个是 asr/tts 语音模型（所以选模型时必须提醒用户选"对话模型"）。
#:
#: 2026-12-08：展示名统一为「厂商（模型系列）」，并新增 6 家 OpenAI 兼容厂商。
#: 新增厂商的 `default_base_url` 均取自各厂商官方文档（查证日期 2026-12-08）：
#: 腾讯云 TokenHub 混元调用指南、StepFun 开放平台文档、火山方舟「兼容 OpenAI SDK」、
#: 华为云 MaaS「OpenAI 兼容接口」；百度千帆 v2 与 xAI 端点来自多方一致的一手示例。
#: 未在官方文档中确认到稳定模型 id 的厂商，`default_model` 一律留空——宁可让用户
#: 手填，也不写一个会 404 的兜底 id。
#: @author aceFelix
VENDORS: list[dict] = [
    {
        "key": "dashscope", "name": "阿里云百炼DashScope（Qwen系列模型）",
        "desc": "国内首选，千问系列多模态视觉",
        "default_model": "qwen3.7-plus",
        "default_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容（推荐）",
    },
    {
        "key": "deepseek", "name": "深度求索DeepSeek（DeepSeek系列模型）",
        "desc": "高性价比，推理能力强",
        "default_model": "deepseek-flash",
        "default_base_url": "https://api.deepseek.com/v1",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "zhipu", "name": "智谱BigModel（GLM系列模型）",
        "desc": "国产大模型，GLM 系列",
        "default_model": "glm-5.2",
        "default_base_url": "https://open.bigmodel.cn/api/paas/v4",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容（推荐，支持 thinking）",
    },
    {
        "key": "moonshot", "name": "月之暗面Moonshot AI（Kimi系列模型）",
        "desc": "Kimi 系列，长上下文与多模态",
        "default_model": "kimi-k3",
        "default_base_url": "https://api.moonshot.cn/v1",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "xiaomimimo", "name": "小米MIMO（MiMo系列模型）",
        "desc": "小米自研大模型",
        "default_model": "mimo-v2.6-flash",
        "default_base_url": "https://api.xiaomimimo.com/v1",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "minimax", "name": "MINIMAX（MiniMax系列模型）",
        "desc": "国内大模型，长上下文支持",
        "default_model": "MiniMax-M3",
        "default_base_url": "https://api.minimaxi.com/v1",
        # 同一家两个协议的端点不同（2026-12-08 官方文档查证）：OpenAI 兼容走
        # api.minimaxi.com/v1，Anthropic 兼容走 api.minimax.cn/anthropic。
        # 不按协议区分的话，选 Anthropic + base_url 留空会被推断成 OpenAI 兼容地址，
        # Anthropic SDK 打过去 404 page not found（真机 2026-12-08）。
        # @author aceFelix
        "base_urls": {
            "openai": "https://api.minimaxi.com/v1",
            "anthropic": "https://api.minimax.cn/anthropic",
        },
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "tokenhub", "name": "腾讯云TokenHub（Hy系列模型）",
        "desc": "腾讯云大模型服务平台，混元 Hy 系列",
        "default_model": "hy4",
        "default_base_url": "https://tokenhub.tencentmaas.com/v1",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "stepfun", "name": "阶跃星辰StepFun（Step系列模型）",
        "desc": "阶跃星辰 Step 系列",
        "default_model": "",
        "default_base_url": "https://api.stepfun.com/v1",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "ark", "name": "火山方舟（Doubao系列模型）",
        "desc": "火山引擎方舟，豆包 Doubao 系列",
        "default_model": "",
        "default_base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "qianfan", "name": "百度千帆（ERNIE系列模型）",
        "desc": "百度智能云千帆，文心 ERNIE 系列",
        "default_model": "",
        "default_base_url": "https://qianfan.baidubce.com/v2",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "huaweimaas", "name": "华为云MaaS（openPangu系列模型）",
        "desc": "华为云 ModelArts MaaS，开源盘古 openPangu 系列",
        "default_model": "openpangu-2.0-pro",
        "default_base_url": "https://api.modelarts-maas.com/openai/v1",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "openai", "name": "OpenAI（GPT系列模型）",
        "desc": "综合能力最强，生态最成熟",
        "default_model": "gpt-5.5",
        "default_base_url": "https://api.openai.com/v1",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 原生",
    },
    {
        "key": "google", "name": "Google AI（Gemini系列模型）",
        "desc": "Google 多模态大模型",
        "default_model": "gemini-3.5",
        "default_base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "anthropic", "name": "Anthropic（Claude系列模型）",
        "desc": "擅长长文本、复杂推理、代码生成",
        "default_model": "claude-sonnet-4.8",
        # 显式写出来（与 SDK 默认值相同）：留空会让「留空=按厂商推断」这条
        # 兜底路径返回空串，`/models` 添加时就得让用户手填。
        "default_base_url": "https://api.anthropic.com",
        "provider_sdk": "anthropic",
        "provider_sdk_desc": "Anthropic 原生协议",
    },
    {
        "key": "xai", "name": "xAI（Grok系列模型）",
        "desc": "xAI Grok 系列",
        "default_model": "",
        "default_base_url": "https://api.x.ai/v1",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "siliconflow", "name": "SiliconFlow（硅基流动）",
        "desc": "开源模型托管平台，DeepSeek/Qwen/Llama 等",
        "default_model": "deepseek-ai/deepseek-v4-flash",
        "default_base_url": "https://api.siliconflow.cn/v1",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容",
    },
    {
        "key": "custom", "name": "其他（OpenAI 兼容服务）",
        "desc": "手动输入 base_url、model 名和 provider_sdk",
        "default_model": "",
        "default_base_url": "",
        "provider_sdk": "openai",
        "provider_sdk_desc": "OpenAI 兼容（可修改）",
    },
]

#: `/models` 表单里自建服务叫 ``other``，首启表里叫 ``custom``——同一件事的两个历史叫法。
_ALIASES: dict[str, str] = {"other": "custom"}

#: API 格式 → 由 SDK 自己管端点、不需要 base_url 的协议。
_SDK_MANAGED_FORMATS = frozenset({"dashscope", "zai"})


def find(vendor_key: str) -> dict | None:
    """按 vendor key 查表；未知厂商返回 ``None``（别名 ``other`` 会归一到 ``custom``）。

    @author aceFelix
    """
    key = _ALIASES.get(vendor_key, vendor_key)
    for v in VENDORS:
        if v["key"] == key:
            return v
    return None


def default_base_url(vendor_key: str, provider_sdk: str = "") -> str:
    """按厂商 + 接口类型给出默认接入地址。

    Args:
        vendor_key: 厂商 key（如 ``deepseek``；``other`` 视同 ``custom``）。
        provider_sdk: 协议类型；``dashscope`` / ``zai`` 由 SDK 接管端点，返回空串。

    Returns:
        接入地址；未知厂商或 SDK 自管端点时为空串（由调用方决定要不要问用户）。

    同一家的两个协议端点可能不同（MiniMax：OpenAI 兼容 ``api.minimaxi.com/v1``、
    Anthropic 兼容 ``api.minimax.cn/anthropic``），所以先按协议查 ``base_urls``，
    查不到再退回 ``default_base_url``（绝大多数厂商两个协议同址）。

    @author aceFelix
    @updated 2026-12-08
    """
    fmt = (provider_sdk or "").strip().lower()
    if fmt in _SDK_MANAGED_FORMATS:
        return ""
    vendor = find(vendor_key)
    if vendor is None:
        return ""
    by_format = vendor.get("base_urls")
    if isinstance(by_format, dict):
        url = str(by_format.get(fmt, "") or "")
        if url:
            return url
    return str(vendor.get("default_base_url", "") or "")


def default_model(vendor_key: str) -> str:
    """按厂商 key 给出兜底模型名（断网/无 key 时用）。

    @author aceFelix
    """
    vendor = find(vendor_key)
    return str(vendor.get("default_model", "") or "") if vendor else ""


def default_provider_sdk(vendor_key: str) -> str:
    """按厂商 key 给出协议类型（未知厂商按 OpenAI 兼容处理）。

    @author aceFelix
    """
    vendor = find(vendor_key)
    return str(vendor.get("provider_sdk", "openai") or "openai") if vendor else "openai"


def host_of(url: str) -> str:
    """取接入地址的 host（小写、去首尾空白与路径）；空/无法解析返回空串。

    为什么只比 host 而不比整个 URL：同一厂商的接入地址写法可以不同都算“那家”——
    `https://api.deepseek.com` 与 `https://api.deepseek.com/v1` 只差一个版本路径，
    拿全串相等当“同端点”会把本来该复用的 provider 判成需要重建。

    @author aceFelix
    """
    if not url:
        return ""
    try:
        from urllib.parse import urlparse

        return (urlparse(str(url).strip()).netloc or "").lower()
    except ValueError:
        return ""


def is_known_vendor_host(url: str) -> bool:
    """该地址的 host 是否命中厂商表里的某一家。

    用于“留空则按厂商推断”这条兼容路径上的保守判定：表里没有的 host（用户自建的
    网关/代理、企业内网端点）**不能**被当作“厂商不对”而重建，否则会把流量从用户自己
    配的代理拐到官方地址上去（绕过代理，行为变更比原 bug 更糟）。

    @author aceFelix
    """
    host = host_of(url)
    if not host:
        return False
    return any(host_of(str(v.get("default_base_url", ""))) == host for v in VENDORS)


#: `/models` 添加/编辑模型表单的厂商选项（value 写入配置，label 为界面显示文本）。
#:
#: 与 ``VENDORS`` 的分工：``VENDORS`` 是首启引导的厂商表（带默认端点与兜底模型），
#: 这张表只管 `/models` 表单的选项与分组标题，两者共用同一套 vendor key。
#: 2026-12-08 按厂商官方命名统一展示名（带模型系列），并新增 6 家 OpenAI 兼容厂商：
#: tokenhub / stepfun / ark / qianfan / huaweimaas / xai；只改 label 不改 value，
#: 已配置模型不会因此被归到别的分组。
#: @author aceFelix
#: @since 2026-12-08
MODEL_VENDOR_OPTIONS: list[tuple[str, str]] = [
    ("dashscope", "阿里云百炼DashScope（Qwen系列模型）"),
    ("deepseek", "深度求索DeepSeek（DeepSeek系列模型）"),
    ("zhipu", "智谱BigModel（GLM系列模型）"),
    ("moonshot", "月之暗面Moonshot AI（Kimi系列模型）"),
    ("xiaomimimo", "小米MIMO（MiMo系列模型）"),
    ("minimax", "MINIMAX（MiniMax系列模型）"),
    ("tokenhub", "腾讯云TokenHub（Hy系列模型）"),
    ("stepfun", "阶跃星辰StepFun（Step系列模型）"),
    ("ark", "火山方舟（Doubao系列模型）"),
    ("qianfan", "百度千帆（ERNIE系列模型）"),
    ("huaweimaas", "华为云MaaS（openPangu系列模型）"),
    ("openai", "OpenAI（GPT系列模型）"),
    ("google", "Google AI（Gemini系列模型）"),
    ("anthropic", "Anthropic（Claude系列模型）"),
    ("xai", "xAI（Grok系列模型）"),
    ("siliconflow", "SiliconFlow（硅基流动）"),
    ("other", "其他"),
]

#: 厂商 value → 显示名，用于 `/models` 列表分组标题。
VENDOR_LABELS: dict[str, str] = {value: label for value, label in MODEL_VENDOR_OPTIONS}

#: 模型名前缀 → 厂商 value：厂商 key 与模型前缀不一致的必须显式映射，否则
#: 「模型名以厂商 key 开头」的兜底循环认不出来（hy4 / doubao / ernie / openpangu /
#: grok / step 都不以厂商 key 开头）。
#: @author aceFelix
#: @since 2026-12-08
VENDOR_PREFIX_HINTS: dict[str, str] = {
    "hy": "tokenhub",
    "step": "stepfun",
    "doubao": "ark",
    "ernie": "qianfan",
    "openpangu": "huaweimaas",
    "grok": "xai",
}

#: 厂商 value → 环境变量名（表单留空且 keyring 没有时的第二兜底），按顺序取第一个非空。
#: 2026-12-08 新增 6 家的变量名取自各厂商官方文档示例。
#: @author aceFelix
#: @since 2026-12-08
VENDOR_ENV_KEYS: dict[str, tuple[str, ...]] = {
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
    "tokenhub": ("TOKENHUB_API_KEY",),
    "stepfun": ("STEPFUN_API_KEY",),
    "ark": ("ARK_API_KEY",),
    "qianfan": ("QIANFAN_API_KEY",),
    "huaweimaas": ("MAAS_API_KEY",),
    "xai": ("XAI_API_KEY",),
}
