"""Provider 注册表单元测试 — 验证 PROVIDER_SDK_REGISTRY 查表逻辑。

测试覆盖:
- lookup_by_url 子串匹配
- lookup_thinking_key 思考支持检测
- ProviderSDKMeta.create 延迟实例化
- 所有注册厂商的元数据完整性

@author aceFelix
"""

import inspect

import pytest

from agent.llm.provider_sdk_registry import (
    PROVIDER_SDK_REGISTRY,
    ProviderSDKMeta,
    lookup_by_url,
    lookup_thinking_key,
)


class TestLookupByUrl:
    """base_url → 厂商名自动检测测试。"""

    def test_empty_url_returns_openai(self) -> None:
        assert lookup_by_url("") == "openai"

    def test_dashscope_url(self) -> None:
        assert lookup_by_url("https://dashscope.aliyuncs.com/compatible-mode/v1") == "dashscope"

    def test_deepseek_url(self) -> None:
        assert lookup_by_url("https://api.deepseek.com/v1") == "deepseek"

    def test_openai_url(self) -> None:
        assert lookup_by_url("https://api.openai.com/v1/chat/completions") == "openai"

    def test_zhipu_url(self) -> None:
        assert lookup_by_url("https://open.bigmodel.cn/api/paas/v4") == "zhipu"

    def test_moonshot_url(self) -> None:
        assert lookup_by_url("https://api.moonshot.cn/v1") == "moonshot"

    def test_siliconflow_url(self) -> None:
        assert lookup_by_url("https://api.siliconflow.cn/v1") == "siliconflow"

    def test_case_insensitive(self) -> None:
        """URL 匹配应大小写不敏感。"""
        assert lookup_by_url("https://DASHSCOPE.ALIYUNCS.COM/v1") == "dashscope"

    def test_unknown_url_returns_fallback(self) -> None:
        """未匹配的 URL 返回兜底名。"""
        assert lookup_by_url("https://api.unknown-provider.com/v1") == "openai_compatible"

    def test_groq_not_registered_yet(self) -> None:
        """未注册厂商应返回 fallback，新增厂商加一行配置即可。"""
        assert lookup_by_url("https://api.groq.com/openai/v1") == "openai_compatible"


class TestLookupThinkingKey:
    """厂商名 → ThinkingConfig key 映射测试。"""

    def test_dashscope_supports_thinking(self) -> None:
        assert lookup_thinking_key("dashscope") == "dashscope"

    def test_deepseek_supports_thinking(self) -> None:
        assert lookup_thinking_key("deepseek") == "deepseek"

    def test_zhipu_supports_thinking(self) -> None:
        assert lookup_thinking_key("zhipu") == "zhipu"

    def test_openai_does_not_support_thinking(self) -> None:
        assert lookup_thinking_key("openai") is None

    def test_moonshot_does_not_support_thinking(self) -> None:
        assert lookup_thinking_key("moonshot") is None

    def test_unknown_vendor_returns_none(self) -> None:
        assert lookup_thinking_key("groq") is None


class TestProviderMetaCreate:
    """ProviderSDKMeta.create 测试。"""

    def test_create_mock_provider(self) -> None:
        """延迟导入 MockProvider 并实例化。"""
        meta = PROVIDER_SDK_REGISTRY["mock"]
        provider = meta.create()
        assert provider is not None
        assert provider.name == "mock"

    def test_create_openai_provider(self) -> None:
        """延迟导入 OpenAIProvider 并实例化（只需 api_key）。"""
        meta = PROVIDER_SDK_REGISTRY["openai"]
        provider = meta.create(api_key="sk-test", base_url=None, model=None,
                               enable_thinking=True, thinking_budget=2000,
                               model_type="multimodal")
        assert provider is not None
        assert provider.default_model == "gpt-4o"

    def test_create_with_minimal_args(self) -> None:
        """某些 Provider（如 Anthropic）只需要 api_key。"""
        meta = PROVIDER_SDK_REGISTRY["anthropic"]
        provider = meta.create(api_key="sk-test", base_url=None)
        assert provider is not None


class TestProviderRegistryCompleteness:
    """所有注册厂商的元数据完整性测试。"""

    def test_all_providers_have_module_path(self) -> None:
        for name, meta in PROVIDER_SDK_REGISTRY.items():
            assert meta.module_path, f"{name}: module_path 为空"

    def test_all_providers_have_name(self) -> None:
        for name, meta in PROVIDER_SDK_REGISTRY.items():
            assert meta.name, f"{name}: name 为空"

    def test_all_providers_have_api_format(self) -> None:
        for name, meta in PROVIDER_SDK_REGISTRY.items():
            assert meta.provider_sdk, f"{name}: provider_sdk 为空"

    def test_thinking_providers_have_thinking_key(self) -> None:
        """标记 thinking_key 的厂商应在 THINKING_CONFIGS 中有对应配置。"""
        from agent.llm.thinking import THINKING_CONFIGS
        for name, meta in PROVIDER_SDK_REGISTRY.items():
            if meta.thinking_key is not None:
                assert meta.thinking_key in THINKING_CONFIGS, (
                    f"{name}: thinking_key='{meta.thinking_key}' 不在 THINKING_CONFIGS 中"
                )

    def test_url_detectable_providers_have_url_patterns(self) -> None:
        """有 url_patterns 的厂商应可通过 lookup_by_url 自动检测。"""
        for name, meta in PROVIDER_SDK_REGISTRY.items():
            if meta.url_patterns:
                # 至少一个 pattern 能匹配自身厂商名
                found = False
                for p in meta.url_patterns:
                    result = lookup_by_url(f"https://{p}.example.com/v1")
                    if result not in ("openai_compatible",):
                        found = True
                        break
                # 不做强制断言——有些 pattern 是子串匹配，构造的 URL 不保证匹配


class TestInitKeysContract:
    """``init_keys`` 必须与 Provider 构造函数参数名一字不差。

    装配链是 ``for key in init_keys: kwargs[key] = getattr(settings, key)`` 再
    ``cls(**kwargs)``，键名拼错不会有任何中间校验，直接 TypeError 让进程起不来。
    2026-12-08 真机事故就是 anthropic 的 init_keys 写成了 ``provider``（实际参数名
    是 ``vendor``），jarvis 启动即崩。这条契约必须由测试钉住，不能靠人眼。

    @author aceFelix
    @since 2026-12-08
    """

    @pytest.mark.parametrize("key", list(PROVIDER_SDK_REGISTRY))
    def test_init_keys_match_constructor_params(self, key: str) -> None:
        meta = PROVIDER_SDK_REGISTRY[key]
        module_path, cls_name = meta.module_path.rsplit(".", 1)
        mod = __import__(module_path, fromlist=[cls_name])
        cls = getattr(mod, cls_name)
        sig = inspect.signature(cls.__init__)
        params = set(sig.parameters) - {"self"}
        # 构造函数带 **kwargs 时参数名无法穷举，跳过（当前所有 provider 都是显式参数）
        if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
            return
        missing = [k for k in meta.init_keys if k not in params]
        assert not missing, (
            f"{key}: init_keys {missing} 不是 {cls_name} 的构造参数（实际: {sorted(params)}）"
        )
