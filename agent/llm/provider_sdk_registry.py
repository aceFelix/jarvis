"""LLM 厂商元数据注册表 —— 配置表驱动的 Provider 管理。

A-04 改进项：将分散在 _build_provider / _derive_name 中的 if-else 收敛到一张表。
新增厂商只需在 PROVIDER_SDK_REGISTRY 加一行，无需修改任何 Provider 或工厂函数。

设计要点:
- ProviderSDKMeta 描述一个厂商的类路径、构造参数、URL 检测规则、思考支持
- PROVIDER_SDK_REGISTRY 是唯一的厂商信息源
- create() 方法通过延迟导入避免循环依赖

@author aceFelix
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProviderSDKMeta:
    """单个 LLM 厂商的完整元数据。

    @author aceFelix
    """

    # API 格式标识（对应 settings.provider_sdk）
    provider_sdk: str = ""
    # 显示名称（对应的 THINKING_CONFIGS key 也以此为准）
    name: str = ""
    # Provider 类的完整导入路径（"agent.llm.openai_provider.OpenAIProvider"）
    module_path: str = ""
    # 构造函数需要的 Settings 字段名（model_type 是特殊值，由调用方传入）
    init_keys: tuple[str, ...] = ()
    # base_url 子串匹配规则 → 用于 _derive_name 自动检测厂商
    url_patterns: tuple[str, ...] = ()
    # 思考模式支持（None = 不支持，对应 THINKING_CONFIGS 中的 key）
    thinking_key: str | None = None
    # 刻意没有 model_type 字段：视觉能力是「厂商 × 具体模型」两维决定的，
    # 放在厂商级只能给一个默认值，而任何默认值都会被当成事实（曾经
    # 默认 multimodal 就等于「拿不准算有」）。唯一裁决点在 model_capability.py。
    # @author aceFelix

    def create(self, **kwargs: Any):
        """延迟导入 Provider 类并实例化。

        延迟导入避免 provider_sdk_registry.py 被 import 时触发
        所有 Provider 模块的加载（可能有重依赖如 openai / anthropic SDK）。

        Args:
            **kwargs: 匹配 init_keys 的关键字参数

        Returns:
            LLMProvider 实例

        @author aceFelix
        """
        parts = self.module_path.rsplit(".", 1)
        mod = __import__(parts[0], fromlist=[parts[1]])
        cls = getattr(mod, parts[1])
        return cls(**kwargs)


# ═══════════════════════════════════════════════════════════════
# 厂商注册表 —— 新增厂商只加这一行
# ═══════════════════════════════════════════════════════════════
PROVIDER_SDK_REGISTRY: dict[str, ProviderSDKMeta] = {
    # ── 模拟（无后端）──
    "mock": ProviderSDKMeta(
        provider_sdk="mock",
        name="mock",
        module_path="agent.llm.mock.MockProvider",
    ),

    # ── Anthropic 原生 ──
    "anthropic": ProviderSDKMeta(
        provider_sdk="anthropic",
        name="anthropic",
        module_path="agent.llm.anthropic_provider.AnthropicProvider",
        # model_type 一并下发：这条链上以前不传，所以 Anthropic 兼容端点（含
        # DeepSeek）会把图片硬塞给纯文本模型，而 openai/dashscope/zai 都有 skip_images。
        # vendor 只用于展示名：banner 要显示厂商而不是协议（MiniMax 走 Anthropic
        # 兼容端点时曾显示成 anthropic_compatible）。
        # ⚠ init_keys 的键必须与构造函数参数名一字不差：bootstrap 按 init_keys 从
        # settings 取值后直接 cls(**kwargs)。写成 "vendor" 会让启动直接 TypeError
        # （2026-12-08 真机事故）。
        # @author aceFelix
        init_keys=("api_key", "base_url", "model_type", "vendor"),
    ),

    # ── OpenAI 及兼容（统一走 OpenAIProvider）──
    "openai": ProviderSDKMeta(
        provider_sdk="openai",
        name="openai",
        module_path="agent.llm.openai_provider.OpenAIProvider",
        url_patterns=("api.openai.com",),
        init_keys=(
            "api_key", "base_url", "model", "enable_thinking", "thinking_budget",
            "model_type",
            # 允许后台任务（记忆提炼等）要求创建独占 HTTP 连接池，
            # 值由 _build_provider 的 dedicated_client 参数决定，不从 settings 取。
            # @author aceFelix
            "dedicated_client",
        ),
    ),

    "dashscope": ProviderSDKMeta(
        provider_sdk="dashscope",
        name="dashscope",
        module_path="agent.llm.openai_provider.OpenAIProvider",
        url_patterns=("dashscope",),
        init_keys=(
            "api_key", "base_url", "model", "enable_thinking", "thinking_budget",
            "model_type",
            # 允许后台任务（记忆提炼等）要求创建独占 HTTP 连接池，
            # 值由 _build_provider 的 dedicated_client 参数决定，不从 settings 取。
            # @author aceFelix
            "dedicated_client",
        ),
        thinking_key="dashscope",
    ),

    "deepseek": ProviderSDKMeta(
        provider_sdk="deepseek",
        name="deepseek",
        module_path="agent.llm.openai_provider.OpenAIProvider",
        url_patterns=("deepseek",),
        init_keys=(
            "api_key", "base_url", "model", "enable_thinking", "thinking_budget",
            "model_type",
            # 允许后台任务（记忆提炼等）要求创建独占 HTTP 连接池，
            # 值由 _build_provider 的 dedicated_client 参数决定，不从 settings 取。
            # @author aceFelix
            "dedicated_client",
        ),
        thinking_key="deepseek",
    ),

    "zhipu": ProviderSDKMeta(
        provider_sdk="zhipu",
        name="zhipu",
        module_path="agent.llm.openai_provider.OpenAIProvider",
        url_patterns=("open.bigmodel.cn",),
        init_keys=(
            "api_key", "base_url", "model", "enable_thinking", "thinking_budget",
            "model_type",
            # 允许后台任务（记忆提炼等）要求创建独占 HTTP 连接池，
            # 值由 _build_provider 的 dedicated_client 参数决定，不从 settings 取。
            # @author aceFelix
            "dedicated_client",
        ),
        thinking_key="zhipu",
    ),

    "moonshot": ProviderSDKMeta(
        provider_sdk="moonshot",
        name="moonshot",
        module_path="agent.llm.openai_provider.OpenAIProvider",
        url_patterns=("moonshot",),
        init_keys=(
            "api_key", "base_url", "model", "enable_thinking", "thinking_budget",
            "model_type",
            # 允许后台任务（记忆提炼等）要求创建独占 HTTP 连接池，
            # 值由 _build_provider 的 dedicated_client 参数决定，不从 settings 取。
            # @author aceFelix
            "dedicated_client",
        ),
    ),

    "minimax": ProviderSDKMeta(
        provider_sdk="minimax",
        name="minimax",
        module_path="agent.llm.openai_provider.OpenAIProvider",
        url_patterns=("minimax",),
        init_keys=(
            "api_key", "base_url", "model", "enable_thinking", "thinking_budget",
            "model_type",
            # 允许后台任务（记忆提炼等）要求创建独占 HTTP 连接池，
            # 值由 _build_provider 的 dedicated_client 参数决定，不从 settings 取。
            # @author aceFelix
            "dedicated_client",
        ),
    ),

    "xiaomimimo": ProviderSDKMeta(
        provider_sdk="xiaomimimo",
        name="xiaomimimo",
        module_path="agent.llm.openai_provider.OpenAIProvider",
        url_patterns=("xiaomimimo",),
        init_keys=(
            "api_key", "base_url", "model", "enable_thinking", "thinking_budget",
            "model_type",
            # 允许后台任务（记忆提炼等）要求创建独占 HTTP 连接池，
            # 值由 _build_provider 的 dedicated_client 参数决定，不从 settings 取。
            # @author aceFelix
            "dedicated_client",
        ),
    ),

    "google": ProviderSDKMeta(
        provider_sdk="google",
        name="google",
        module_path="agent.llm.openai_provider.OpenAIProvider",
        url_patterns=("generativelanguage", "googleapis"),
        init_keys=(
            "api_key", "base_url", "model", "enable_thinking", "thinking_budget",
            "model_type",
            # 允许后台任务（记忆提炼等）要求创建独占 HTTP 连接池，
            # 值由 _build_provider 的 dedicated_client 参数决定，不从 settings 取。
            # @author aceFelix
            "dedicated_client",
        ),
    ),

    "siliconflow": ProviderSDKMeta(
        provider_sdk="siliconflow",
        name="siliconflow",
        module_path="agent.llm.openai_provider.OpenAIProvider",
        url_patterns=("siliconflow",),
        init_keys=(
            "api_key", "base_url", "model", "enable_thinking", "thinking_budget",
            "model_type",
            # 允许后台任务（记忆提炼等）要求创建独占 HTTP 连接池，
            # 值由 _build_provider 的 dedicated_client 参数决定，不从 settings 取。
            # @author aceFelix
            "dedicated_client",
        ),
    ),

    # ── DashScope 原生 SDK ──
    "dashscope_sdk": ProviderSDKMeta(
        provider_sdk="dashscope_sdk",
        name="dashscope_sdk",
        module_path="agent.llm.dashscope_provider.DashScopeProvider",
        init_keys=("api_key", "base_url", "model", "enable_thinking", "thinking_budget", "model_type"),
        thinking_key="dashscope_sdk",
    ),

    # ── 智谱原生 SDK ──
    "zai": ProviderSDKMeta(
        provider_sdk="zai",
        name="zai",
        module_path="agent.llm.zai_provider.ZaiProvider",
        init_keys=("api_key", "base_url", "model", "enable_thinking", "thinking_budget", "model_type"),
        thinking_key="zai_sdk",
    ),
}

# openai_compatible 兜底（不在此表中，_derive_name 未匹配时返回）
_FALLBACK_NAME = "openai_compatible"


def lookup_by_url(base_url: str) -> str:
    """根据 base_url 自动检测厂商名。

    遍历 PROVIDER_SDK_REGISTRY，检查 url_patterns 子串匹配。
    用于替换 _derive_name 的 if-else 链。

    Args:
        base_url: API 端点 URL

    Returns:
        厂商名（如 "deepseek"），未匹配返回 "openai_compatible"

    @author aceFelix
    """
    if not base_url:
        return "openai"
    url_lower = base_url.lower()
    for name, meta in PROVIDER_SDK_REGISTRY.items():
        if any(p in url_lower for p in meta.url_patterns):
            return name
    return _FALLBACK_NAME


def lookup_thinking_key(vendor_name: str) -> str | None:
    """根据厂商名查找对应的 ThinkingConfig key。

    Args:
        vendor_name: 厂商名

    Returns:
        THINKING_CONFIGS 的 key，不支持思考返回 None

    @author aceFelix
    """
    meta = PROVIDER_SDK_REGISTRY.get(vendor_name)
    if meta and meta.thinking_key:
        return meta.thinking_key
    return None
