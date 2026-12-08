"""agent/model_manager.py 补充单元测试。

覆盖模型管理交互逻辑：自定义模型添加/编辑/删除流程、厂商与 Base URL 推断
（剩余分支）、模型切换（复用/重建 provider）、模型列表展示等。
所有外部依赖（form_input / pick_from_list / save_custom_model / save_last_model /
_build_provider）均通过 monkeypatch mock，~/.jarvis 路径重定向到 tmp_path。

@author aceFelix
"""

from pathlib import Path
from unittest import mock

import pytest

from agent.config.settings import Settings
from agent.core.query_loop import QueryLoop
from agent.model_manager import (
    _add_custom_model_flow,
    _build_switched_provider,
    _delete_custom_model,
    _edit_builtin_model,
    _edit_custom_model,
    _infer_base_url,
    _infer_model_vendor,
    _list_models,
    _pick_model_action,
    _remove_custom_model_from_toml,
    _switch_model,
)


class StubUI:
    """RichCLI 简化替身。"""

    def __init__(self):
        self.calls: list[tuple] = []
        self._console = None

    def info(self, text):
        self.calls.append(("info", text))

    def warn(self, text):
        self.calls.append(("warn", text))

    def error(self, text):
        self.calls.append(("error", text))


class StubProvider:
    """带 _model 属性与 set_model_type 的 provider 替身。"""

    def __init__(self, model: str = "old-model"):
        self._model = model
        self.model_type = None

    def set_model_type(self, t):
        self.model_type = t


@pytest.fixture
def fake_home(tmp_path):
    """把 pathlib.Path.home() 重定向到 tmp_path（用于 TOML 持久化测试）。

    2026-09 模型域拆分后，模型写入实现移出 model_manager（委托
    agent/config/models_config.py），不再需要 patch model_manager.Path；
    改为直接 patch Path.home，与 tests/llm/test_config_loading.py 同口径。
    """
    with mock.patch.object(Path, "home", return_value=tmp_path):
        yield tmp_path


@pytest.fixture(autouse=True)
def _no_builtin_network(monkeypatch):
    """内置清单替身：单测绝不能发真实网络请求。

    2026-12-08 起内置模型清单改为运行时从阿里云百炼拉取（见
    agent/llm/builtin_models.py）。默认替成空清单，需要内置项的用例自己再覆盖。
    """
    import agent.llm.builtin_models as bm

    monkeypatch.setattr(bm, "fetch_builtin_models", lambda settings=None: {})
    monkeypatch.setattr(bm, "builtin_model_ids", lambda settings=None: set())


def _patch_builtin(monkeypatch, mapping: dict[str, str]) -> None:
    """把内置清单替成给定映射（覆盖 autouse 的空清单）。"""
    import agent.llm.builtin_models as bm

    monkeypatch.setattr(bm, "fetch_builtin_models", lambda settings=None: dict(mapping))
    monkeypatch.setattr(bm, "builtin_model_ids", lambda settings=None: set(mapping))


def _make_settings(**overrides) -> Settings:
    """构造带覆盖字段的 Settings。"""
    s = Settings()
    for k, v in overrides.items():
        setattr(s, k, v)
    return s


def _patch_form_input(monkeypatch, result):
    """mock agent.ui.terminal_picker.form_input。"""
    import agent.ui.terminal_picker as tp

    monkeypatch.setattr(tp, "form_input", lambda *a, **k: result)


def _patch_pick_from_list(monkeypatch, result):
    """mock agent.ui.terminal_picker.pick_from_list。"""
    import agent.ui.terminal_picker as tp

    monkeypatch.setattr(tp, "pick_from_list", lambda *a, **k: result)


def _patch_save_custom_model(monkeypatch, result=True) -> mock.MagicMock:
    """mock agent.config.settings.save_custom_model，返回 mock 对象。"""
    import agent.config.settings as cs

    m = mock.MagicMock(return_value=result)
    monkeypatch.setattr(cs, "save_custom_model", m)
    return m


def _patch_save_last_model(monkeypatch, result=True) -> mock.MagicMock:
    """mock agent.config.settings.save_last_model，返回 mock 对象。"""
    import agent.config.settings as cs

    m = mock.MagicMock(return_value=result)
    monkeypatch.setattr(cs, "save_last_model", m)
    return m


def _patch_build_provider(monkeypatch, provider=None) -> mock.MagicMock:
    """mock agent.bootstrap._build_provider，返回 mock 对象。"""
    import agent.bootstrap as bs

    m = mock.MagicMock(return_value=provider or StubProvider())
    monkeypatch.setattr(bs, "_build_provider", m)
    return m


@pytest.fixture(autouse=True)
def _isolate_keyring(monkeypatch) -> None:
    """全文件隔离系统 keyring：切换判据不得取决于测试机存过哪家的凭据。

    隔离点选在底层 `load_api_key`（外部 I/O）而不是 `_vendor_api_key`（被测逻辑）：
    既不碰真实凭据，又能测到「按厂商取 key」本身的分支。
    不然同一份代码在存过 deepseek key 的机器上会把「复用」断言判成「重建」，
    属测试依赖本地环境。

    @author aceFelix
    """
    import agent.config.keyring_store as ks

    monkeypatch.setattr(ks, "load_api_key", lambda vendor: None)


class TestInferModelVendorExtra:
    """厂商推断剩余分支。"""

    def test_siliconflow_prefix(self) -> None:
        assert _infer_model_vendor("siliconflow-qlip") == "siliconflow"

    def test_vendor_name_prefix_match(self) -> None:
        assert _infer_model_vendor("moonshot-v1") == "moonshot"
        assert _infer_model_vendor("openai-gpt-4o") == "openai"
        assert _infer_model_vendor("google-gemini") == "google"
        assert _infer_model_vendor("anthropic-claude") == "anthropic"
        assert _infer_model_vendor("minimax-abab") == "minimax"
        assert _infer_model_vendor("xiaomimimo-pro") == "xiaomimimo"

    def test_cfg_zai_mapped_to_zhipu(self) -> None:
        """zai 是接口类型而非厂商，映射回 zhipu。"""
        assert _infer_model_vendor("anything", {"vendor": "zai"}) == "zhipu"

    def test_cfg_provider_field(self) -> None:
        assert _infer_model_vendor("x-model", {"vendor": "deepseek"}) == "deepseek"


class TestInferBaseUrlExtra:
    """Base URL 推断剩余分支。"""

    def test_google(self) -> None:
        assert "generativelanguage" in _infer_base_url("google", "openai")

    def test_anthropic(self) -> None:
        assert "api.anthropic.com" in _infer_base_url("anthropic", "anthropic")

    def test_siliconflow(self) -> None:
        assert "api.siliconflow.cn" in _infer_base_url("siliconflow", "openai")

    def test_moonshot(self) -> None:
        assert "api.moonshot.cn" in _infer_base_url("moonshot", "openai")

    def test_minimax(self) -> None:
        """MiniMax 的 OpenAI 兼容地址以官方文档为准（2026-12-08 用户拍板更新）。

        旧值 `api.minimax.chat/v1` 已不是文档里的国内地址；Anthropic 兼容另走
        `api.minimax.cn/anthropic`（见 tests/config/test_vendors.py::TestPerProtocolBaseUrl）。
        """
        assert _infer_base_url("minimax", "openai") == "https://api.minimaxi.com/v1"
        assert _infer_base_url("minimax", "anthropic") == "https://api.minimax.cn/anthropic"

    def test_dashscope_openai_compat(self) -> None:
        assert "dashscope.aliyuncs.com" in _infer_base_url("dashscope", "openai")

    def test_openai(self) -> None:
        assert "api.openai.com" in _infer_base_url("openai", "openai")


class TestAddCustomModelFlow:
    """添加自定义模型流程。"""

    def test_vendor_catalog_options_uses_env_key(self, monkeypatch) -> None:
        """模型名 catalog 字段：用表单/环境 Key 拉取最新模型。"""
        import agent.model_manager as mm
        from agent.llm import model_catalog

        monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
        monkeypatch.setattr(mm, "_vendor_api_key", lambda v: "")
        monkeypatch.setattr(
            model_catalog,
            "fetch_with_reason",
            lambda **kw: (["deepseek-v4-pro", "deepseek-flash"], ""),
        )
        opts = mm._vendor_catalog_options({"模型厂商": "deepseek", "API Key": ""})
        assert opts == [("deepseek-v4-pro", "deepseek-v4-pro"), ("deepseek-flash", "deepseek-flash")]

    def test_vendor_catalog_options_without_key(self, monkeypatch) -> None:
        import agent.model_manager as mm

        monkeypatch.setattr(mm, "_vendor_api_key", lambda v: "")
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        assert mm._vendor_catalog_options({"模型厂商": "deepseek", "API Key": ""}) == []

    def test_vendor_catalog_options_newest_first(self, monkeypatch) -> None:
        """2026-12-08 修复：厂商按 created 升序返回时不能只取前 5 个老模型。

        StepFun 实测 `GET /v1/models` 返回 39 个模型且 created 升序（最老在前），
        旧实现不排序 + `[:5]` 截断，下拉里只剩 step-1o-* / step-audio-2 等老模型，
        step-5 排在第 39 位被截掉（用户实测截图）。
        """
        import agent.model_manager as mm
        from agent.llm import model_catalog

        raw = [
            "step-tts-mini", "step-asr", "step-1o-turbo-vision", "step-1o-audio",
            "step-tts-vivid", "step-audio-2", "step-audio-2-mini", "step-audio-2-think",
            "step-tts-2", "dr-search-api", "step-gui", "step-audio-r1.1",
            "step-3.5-flash", "step-asr-1.1", "step-asr-1.1-stream", "step-3.5-flash-2603",
            "stepaudio-2.5-tts", "stepaudio-2.5-asr", "stepaudio-2.5-asr-stream",
            "stepaudio-2-asr-pro", "step-router-v1", "stepaudio-2.5-chat",
            "stepaudio-2.5-realtime", "step-3.7-flash", "search-image", "step-audio-r1.5",
            "stepaudio-3-asr-max", "stepaudio-3.0-gen", "stepaudio-3-music-preview",
            "stepaudio-3-chat-preview", "stepaudio-3-realtime-preview", "stepaudio-3-tts",
            "stepaudio-3-gen-preview", "step-5-preview", "stepaudio-3-gen",
            "stepaudio-3-music", "stepaudio-3-realtime", "stepaudio-3-chat", "step-5",
        ]
        captured: dict = {}

        def _fake(**kw):
            captured.update(kw)
            models = list(raw)
            if kw.get("newest_first"):
                models.reverse()   # 模拟 _read_ids 按 created 降序
            return models, ""

        monkeypatch.setattr(mm, "_vendor_api_key", lambda v: "k")
        monkeypatch.setattr(model_catalog, "fetch_with_reason", _fake)

        ids = [i for i, _ in mm._vendor_catalog_options(
            {"模型厂商": "stepfun", "API Key": ""})]
        assert captured.get("newest_first") is True
        assert len(ids) == 20
        assert ids[0] == "step-5"
        assert "step-5-preview" in ids

    def test_vendor_env_keys_match_actual_names(self, monkeypatch) -> None:
        """智谱/Kimi 实际使用 ZAI_API_KEY / KIMI_API_KEY。"""
        import agent.model_manager as mm

        monkeypatch.setattr(mm, "_vendor_api_key", lambda v: "")
        monkeypatch.setenv("ZAI_API_KEY", "z")
        monkeypatch.setenv("KIMI_API_KEY", "k")
        assert mm._vendor_env_key("zhipu") == "z"
        assert mm._vendor_env_key("moonshot") == "k"

    def test_zhipu_ranking_prefers_glm_5_4(self) -> None:
        import agent.model_manager as mm

        models = ["glm-4.5", "glm-4.5-air", "glm-4.6", "glm-4.7", "glm-5", "glm-5.3", "glm-5.4"]
        ranked = mm._rank_catalog_models("zhipu", models)[:5]
        assert ranked[:3] == ["glm-5.4", "glm-5.3", "glm-5"]

    def test_dashscope_ranking_prefers_new_version_and_alias(self) -> None:
        import agent.model_manager as mm

        models = [
            "qwen3.5-omni-flash-2026-03-15",
            "deepseek-v4-pro-0813",
            "qwen3.6-flash",
            "qwen3.7-plus",
            "qwen3.8-flash",
            "qwen3.8-max-2026-11-01",
            "qwen4-max",
            "qwen3.8-max",
            "text-embedding-v3",
        ]
        ranked = mm._rank_catalog_models("dashscope", models)[:5]
        assert ranked[:3] == ["qwen4-max", "qwen3.8-max", "qwen3.8-flash"]
        assert "text-embedding-v3" not in ranked


    def test_cancel_returns_false(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, None)
        ui = StubUI()
        settings = _make_settings()
        assert _add_custom_model_flow(ui, settings) is False
        assert ("info", "已取消") in ui.calls

    def test_catalog_selection_adds_model(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, {
            "模型厂商": "deepseek", "API Key": "k1", "模型名": "auto-model",
            "Provider SDK": "openai", "Base URL": "", "模型类型": "text",
        })
        save_mock = _patch_save_custom_model(monkeypatch, True)
        ui = StubUI()
        settings = _make_settings()
        assert _add_custom_model_flow(ui, settings) is True
        assert "auto-model" in settings.custom_models
        save_mock.assert_called_once()

    def test_empty_model_aborts(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, {
            "模型厂商": "deepseek", "API Key": "k1", "模型名": "",
            "Provider SDK": "openai", "Base URL": "", "模型类型": "text",
        })
        ui = StubUI()
        assert _add_custom_model_flow(ui, _make_settings()) is False
        assert any("未选择模型" in c[1] for c in ui.calls if c[0] == "warn")

    def test_success(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, {
            "模型厂商": "deepseek", "API Key": "k1", "模型名": "deepseek-v4-pro",
            "Provider SDK": "openai", "Base URL": "", "模型类型": "text",
        })
        save_mock = _patch_save_custom_model(monkeypatch, True)
        ui = StubUI()
        settings = _make_settings()
        assert _add_custom_model_flow(ui, settings) is True
        # 配置写入 settings.custom_models
        cfg = settings.custom_models["deepseek-v4-pro"]
        assert cfg["vendor"] == "deepseek"
        assert cfg["provider_sdk"] == "openai"
        assert cfg["model_type"] == "text"
        # Base URL 留空 → 按厂商推断，必须与首启表同一个地址（含 `/v1`）。
        # 旧实现少了 `/v1`，导致 `/models` 加的 DeepSeek 模型连不通。
        assert cfg["base_url"] == "https://api.deepseek.com/v1"
        save_mock.assert_called_once()
        assert any("已添加" in c[1] for c in ui.calls if c[0] == "info")

    def test_save_failed_warns(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, {
            "模型厂商": "deepseek", "API Key": "", "模型名": "m",
            "Provider SDK": "openai", "Base URL": "", "模型类型": "text",
        })
        _patch_save_custom_model(monkeypatch, False)
        ui = StubUI()
        assert _add_custom_model_flow(ui, _make_settings()) is False
        assert ui.calls[0][0] == "warn"
        assert "保存失败" in ui.calls[0][1]

    def test_save_exception_errors(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, {
            "模型厂商": "deepseek", "API Key": "", "模型名": "m",
            "Provider SDK": "openai", "Base URL": "", "模型类型": "text",
        })
        import agent.config.settings as cs

        def _boom(*a, **k):
            raise RuntimeError("toml write fail")

        monkeypatch.setattr(cs, "save_custom_model", _boom)
        ui = StubUI()
        assert _add_custom_model_flow(ui, _make_settings()) is False
        assert ui.calls[0][0] == "error"


class TestPickModelAction:
    """模型操作菜单。"""

    def test_returns_edit(self, monkeypatch) -> None:
        _patch_pick_from_list(monkeypatch, "edit")
        assert _pick_model_action(StubUI(), "m1") == "edit"

    def test_returns_delete(self, monkeypatch) -> None:
        _patch_pick_from_list(monkeypatch, "delete")
        assert _pick_model_action(StubUI(), "m1") == "delete"

    def test_returns_none_when_cancelled(self, monkeypatch) -> None:
        _patch_pick_from_list(monkeypatch, None)
        assert _pick_model_action(StubUI(), "m1") is None

    def test_allow_delete_false(self, monkeypatch) -> None:
        captured = {}

        def fake_pick(items, **kw):
            captured["items"] = items
            return "cancel"

        import agent.ui.terminal_picker as tp

        monkeypatch.setattr(tp, "pick_from_list", fake_pick)
        _pick_model_action(StubUI(), "m1", allow_delete=False)
        values = [v for v, _, _ in captured["items"]]
        assert "delete" not in values


class TestEditCustomModel:
    """编辑自定义模型。"""

    def test_invalid_config_warns(self) -> None:
        ui = StubUI()
        settings = _make_settings()
        settings.custom_models["m1"] = "not-a-dict"
        _edit_custom_model(ui, settings, "m1")
        assert ui.calls[0][0] == "warn"
        assert "配置无效" in ui.calls[0][1]

    def test_cancel(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, None)
        ui = StubUI()
        settings = _make_settings()
        settings.custom_models["m1"] = {"vendor": "deepseek"}
        _edit_custom_model(ui, settings, "m1")
        assert ("info", "已取消") in ui.calls

    def test_update_success(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, {
            "模型厂商": "deepseek", "模型名": "m1", "API Key": "k2",
            "Provider SDK": "openai", "Base URL": "", "模型类型": "multimodal",
        })
        _patch_save_custom_model(monkeypatch, True)
        ui = StubUI()
        settings = _make_settings()
        settings.custom_models["m1"] = {
            "vendor": "deepseek", "provider_sdk": "openai", "base_url": "",
            "api_key": "k1", "model_type": "text",
        }
        _edit_custom_model(ui, settings, "m1")
        assert settings.custom_models["m1"]["model_type"] == "multimodal"
        assert settings.custom_models["m1"]["api_key"] == "k2"
        assert any("已更新" in c[1] for c in ui.calls if c[0] == "info")

    def test_rename_removes_old(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, {
            "模型厂商": "deepseek", "模型名": "m2", "API Key": "",
            "Provider SDK": "openai", "Base URL": "", "模型类型": "text",
        })
        _patch_save_custom_model(monkeypatch, True)
        ui = StubUI()
        settings = _make_settings()
        settings.custom_models["m1"] = {"vendor": "deepseek", "provider_sdk": "openai"}
        _edit_custom_model(ui, settings, "m1")
        assert "m1" not in settings.custom_models
        assert "m2" in settings.custom_models

    def test_returns_saved_name_for_caller(self, monkeypatch) -> None:
        """返回值告诉调用方“存成什么名字了”，供判断要不要重建 provider。"""
        _patch_form_input(monkeypatch, {
            "模型厂商": "deepseek", "模型名": "m2", "API Key": "k",
            "Provider SDK": "openai", "Base URL": "", "模型类型": "text",
        })
        _patch_save_custom_model(monkeypatch, True)
        settings = _make_settings()
        settings.custom_models["m1"] = {"vendor": "deepseek", "provider_sdk": "openai"}
        assert _edit_custom_model(StubUI(), settings, "m1") == "m2"  # 改名场景

    def test_cancel_returns_none(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, None)
        settings = _make_settings()
        settings.custom_models["m1"] = {"vendor": "deepseek"}
        assert _edit_custom_model(StubUI(), settings, "m1") is None

    def test_save_failed_returns_none_and_keeps_old(self, monkeypatch) -> None:
        """写盘失败不能把旧模型从内存里抹掉（旧顺序是“先删后存”）。"""
        _patch_form_input(monkeypatch, {
            "模型厂商": "deepseek", "模型名": "m2", "API Key": "k",
            "Provider SDK": "openai", "Base URL": "", "模型类型": "text",
        })
        _patch_save_custom_model(monkeypatch, False)
        ui = StubUI()
        settings = _make_settings()
        settings.custom_models["m1"] = {"vendor": "deepseek", "provider_sdk": "openai"}
        assert _edit_custom_model(ui, settings, "m1") is None
        assert "m1" in settings.custom_models, "保存失败时旧模型必须还在"
        assert any(c[0] == "warn" for c in ui.calls)


class TestEditBuiltinModel:
    """编辑内置模型覆盖配置。"""

    def test_cancel(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, None)
        ui = StubUI()
        _edit_builtin_model(ui, _make_settings(), "qwen-max")
        assert ("info", "已取消") in ui.calls

    def test_success_uses_defaults(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, {
            "模型厂商": "dashscope", "API Key": "k",
            "Provider SDK": "openai", "Base URL": "", "模型类型": "text",
        })
        save_mock = _patch_save_custom_model(monkeypatch, True)
        ui = StubUI()
        settings = _make_settings(provider="dashscope", provider_sdk="openai")
        _edit_result = _edit_builtin_model(ui, settings, "qwen-max")
        cfg = settings.custom_models["qwen-max"]
        assert cfg["name"] == "qwen-max"
        assert cfg["vendor"] == "dashscope"
        save_mock.assert_called_once()
        assert any("自定义覆盖配置" in c[1] for c in ui.calls)
        # 返回值告诉调用方：改的是当前模型时要立刻重建 provider
        assert _edit_result == "qwen-max"

    def test_existing_override_as_default(self, monkeypatch) -> None:
        """已有覆盖配置时，默认值取自覆盖配置。"""
        _patch_form_input(monkeypatch, {
            "模型厂商": "openai", "API Key": "existing-key",
            "Provider SDK": "openai", "Base URL": "https://example.com", "模型类型": "multimodal",
        })
        _patch_save_custom_model(monkeypatch, True)
        ui = StubUI()
        settings = _make_settings(provider_sdk="dashscope")
        settings.custom_models["qwen-max"] = {
            "vendor": "openai", "provider_sdk": "openai",
            "base_url": "https://example.com", "api_key": "existing-key", "model_type": "multimodal",
        }
        _edit_builtin_model(ui, settings, "qwen-max")
        assert settings.custom_models["qwen-max"]["vendor"] == "openai"

    def test_save_failed_warns(self, monkeypatch) -> None:
        _patch_form_input(monkeypatch, {
            "模型厂商": "dashscope", "API Key": "", "Provider SDK": "openai",
            "Base URL": "", "模型类型": "text",
        })
        _patch_save_custom_model(monkeypatch, False)
        ui = StubUI()
        _edit_builtin_model(ui, _make_settings(), "qwen-max")
        assert ui.calls[0][0] == "warn"


class TestDeleteCustomModel:
    """删除自定义模型。"""

    def test_confirm_delete(self, monkeypatch, fake_home) -> None:
        _patch_pick_from_list(monkeypatch, "yes")
        removed = mock.MagicMock()
        import agent.model_manager as mm

        monkeypatch.setattr(mm, "_remove_custom_model_from_toml", removed)
        ui = StubUI()
        settings = _make_settings()
        settings.custom_models["m1"] = {"vendor": "deepseek"}
        _delete_custom_model(ui, settings, "m1")
        removed.assert_called_once_with("m1")
        assert "m1" not in settings.custom_models
        assert any("已删除" in c[1] for c in ui.calls)

    def test_cancel(self, monkeypatch, fake_home) -> None:
        _patch_pick_from_list(monkeypatch, "no")
        ui = StubUI()
        settings = _make_settings()
        settings.custom_models["m1"] = {"vendor": "deepseek"}
        _delete_custom_model(ui, settings, "m1")
        assert "m1" in settings.custom_models
        assert ("info", "已取消") in ui.calls


class TestRemoveCustomModelFromToml:
    """从 models.toml 移除自定义模型段。"""

    def test_no_file_no_error(self, fake_home) -> None:
        _remove_custom_model_from_toml("m1")  # 不抛异常

    def test_no_marker_no_change(self, fake_home) -> None:
        toml = fake_home / ".jarvis" / "models.toml"
        toml.parent.mkdir(parents=True, exist_ok=True)
        toml.write_text('last_model = "x"\n\n[llm]\napi_format = "openai"\n', encoding="utf-8")
        _remove_custom_model_from_toml("ghost")
        content = toml.read_text(encoding="utf-8")
        assert "[llm]\napi_format" in content

    def test_remove_section(self, fake_home) -> None:
        toml = fake_home / ".jarvis" / "models.toml"
        toml.parent.mkdir(parents=True, exist_ok=True)
        toml.write_text(
            'last_model = "m2"\n\n'
            '# 自定义模型（通过 /models 添加）\n'
            '[llm.custom_models."m1"]\n'
            'name = "m1"\n'
            'api_key = "k1"\n\n'
            '[llm.custom_models."m2"]\n'
            'name = "m2"\n',
            encoding="utf-8",
        )
        _remove_custom_model_from_toml("m1")
        content = toml.read_text(encoding="utf-8")
        assert 'custom_models."m1"' not in content
        assert 'custom_models."m2"' in content

    def test_remove_last_section(self, fake_home) -> None:
        toml = fake_home / ".jarvis" / "models.toml"
        toml.parent.mkdir(parents=True, exist_ok=True)
        toml.write_text(
            '[llm.custom_models."only"]\nname = "only"\n',
            encoding="utf-8",
        )
        _remove_custom_model_from_toml("only")
        content = toml.read_text(encoding="utf-8")
        assert 'custom_models."only"' not in content


def _custom_model_settings(**extra) -> Settings:
    """自定义模型 deepseek-chat 的设置快照（切换类用例共用）。

    2026-12-08 起不再预置 ``models``（内置清单运行时拉取，见 _patch_builtin）。
    """
    defaults: dict = {
        "provider_sdk": "openai",
        "base_url": "https://api.deepseek.com",
        "api_key": "base-key",
        "max_iterations": 10,
        "max_tokens": 2000,
        "temperature": 0.1,
        "context_compaction": True,
        "vendor_fallback": "",
    }
    defaults.update(extra)  # 调用方覆盖默认端点（如 default_* 恢复场景）
    settings = _make_settings(**defaults)
    settings.custom_models["deepseek-chat"] = {
        "vendor": "deepseek", "provider_sdk": "openai",
        "base_url": "", "api_key": "", "model_type": "text",
    }
    return settings


class TestBuildSwitchedProvider:
    """热切换共用的 provider 构造（REPL /model 与工作台 models.select 同源）。"""

    def test_custom_reuse_keeps_provider_and_snapshot(self, monkeypatch) -> None:
        """端点与快照一致 → 复用入参 provider，快照原样返回（下轮比较基准不变）。"""
        build_mock = _patch_build_provider(monkeypatch)
        provider = StubProvider(model="old")
        settings = _custom_model_settings()
        new_provider, desc, used = _build_switched_provider(settings, provider, "deepseek-chat")
        assert new_provider is provider
        assert used is settings
        assert provider.model_type == "text"  # 同厂商不同模型可能 text/multimodal
        # 描述里的展示名来自内置清单（已删除的 [llm.models]）；自定义模型没有内置
        # 描述时只报模型类型，不再用模型名占位（避免「纯文本（deepseek-chat）」重复）。
        assert desc == "纯文本"  # 文本模型带禁用视觉提示
        build_mock.assert_not_called()

    def test_baseline_triggers_rebuild_when_settings_already_updated(self, monkeypatch) -> None:
        """回归（真机）：`/init` 先把新值原地写回 settings 再切模型。

        这时 settings 与 cfg **永远相等**，若拿它当比较基准，就一直判定
        “无需重建”而复用启动时那个旧 provider（旧 base_url / 旧 key），
        用户看到“✓ 连接成功”后下一句话仍报 Connection error。
        baseline 传入运行中 provider 的旧端点后，差异才看得见。
        """
        build_mock = _patch_build_provider(monkeypatch)
        provider = StubProvider(model="old")
        # 已被 /init 原地更新的 settings：与 cfg 完全一致
        settings = _custom_model_settings(base_url="https://api.deepseek.com/v1",
                                          api_key="new-key")
        settings.custom_models["deepseek-chat"]["base_url"] = "https://api.deepseek.com/v1"
        settings.custom_models["deepseek-chat"]["api_key"] = "new-key"
        # 运行中 provider 的旧端点（启动时 base_url 为空 → 实际连的 SDK 默认地址）
        baseline = _make_settings(provider_sdk="openai", base_url="", api_key="old-key")

        new_provider, _desc, used = _build_switched_provider(
            settings, provider, "deepseek-chat", baseline=baseline
        )
        build_mock.assert_called_once()          # 有差异 → 必须重建
        assert new_provider is not provider
        assert used.base_url == "https://api.deepseek.com/v1"
        assert used.api_key == "new-key"

    def test_baseline_same_endpoint_still_reuses(self, monkeypatch) -> None:
        """基线与目标一致时仍然复用（baseline 不破坏原有省重建的行为）。

        复用时返回的快照必须是**基线**（运行中 provider 实际用的那份），不是入参
        settings：REPL 不更新 ctx.settings，下一次切换拿它当基准就会把「运行中的
        端点」记错（2026-12-08 真机 404 的根因）。
        """
        build_mock = _patch_build_provider(monkeypatch)
        provider = StubProvider(model="old")
        settings = _custom_model_settings()
        baseline = _make_settings(provider_sdk="openai", base_url="https://api.deepseek.com",
                                  api_key="base-key")
        new_provider, _desc, used = _build_switched_provider(
            settings, provider, "deepseek-chat", baseline=baseline
        )
        assert new_provider is provider
        assert used is baseline
        build_mock.assert_not_called()

    def test_builtin_then_custom_rebuilds_from_provider_snapshot(self, monkeypatch) -> None:
        """真机回归：内置 → 自定义 必须按自定义端点重建（基准 = 运行中 provider 的快照）。

        2026-12-08 真机：启动是自定义 deepseek-flash → ``/model qwen3.6-flash``（内置，
        provider 变成百炼）→ ``/model deepseek-flash``。四条差异判据若拿**启动 settings**
        （仍是 deepseek 那份）比较会全为假 → 复用百炼 provider → 404 model_not_found。
        比较基准必须取「上一步建这个 provider 时用的那份配置」。
        """
        build_mock = _patch_build_provider(monkeypatch)
        settings = _custom_model_settings(
            base_url="https://api.deepseek.com/v1", api_key="ds-key",
        )
        settings.custom_models["deepseek-chat"]["base_url"] = "https://api.deepseek.com/v1"
        settings.custom_models["deepseek-chat"]["api_key"] = "ds-key"
        provider = StubProvider(model="qwen-max")
        # 上一步切内置模型时，provider 是用百炼那份配置建的
        provider._endpoint_snapshot = _make_settings(
            provider_sdk="openai",
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            api_key="bailian-key",
        )

        new_provider, _desc, used = _build_switched_provider(settings, provider, "deepseek-chat")

        build_mock.assert_called_once()
        assert new_provider is not provider
        assert (used.base_url, used.api_key) == ("https://api.deepseek.com/v1", "ds-key")

    def test_switch_model_records_endpoint_snapshot_on_provider(self, monkeypatch, fake_home) -> None:
        """``_switch_model`` 必须把「这个 provider 用哪份配置建的」记在 provider 上。

        REPL 的 ``/model``、``/models`` 既不传 baseline 也不更新 ctx.settings；不记快照
        的话，下一次切换的比较基准又回到启动 settings —— 真机 404 的根因。
        """
        _patch_build_provider(monkeypatch)
        settings = _custom_model_settings()
        provider = StubProvider(model="qwen-max")

        result = _switch_model(StubUI(), settings, provider, None, None, "", "deepseek-chat")

        assert result is not None
        new_provider, _loop, name = result
        assert name == "deepseek-chat"
        snapshot = getattr(new_provider, "_endpoint_snapshot", None)
        assert snapshot is not None, "切换后必须在 provider 上留下端点快照"
        assert snapshot.base_url == "https://api.deepseek.com"

    def test_custom_rebuild_returns_new_snapshot(self, monkeypatch) -> None:
        """端点与快照不同 → 重建 provider，并回报描述新端点的新快照。"""
        build_mock = _patch_build_provider(monkeypatch)
        provider = StubProvider(model="old")
        settings = _custom_model_settings()
        settings.custom_models["deepseek-chat"]["base_url"] = "https://other.com"
        settings.custom_models["deepseek-chat"]["api_key"] = "other-key"
        new_provider, _desc, used = _build_switched_provider(settings, provider, "deepseek-chat")
        assert new_provider is not provider
        assert used is not settings
        assert (used.base_url, used.api_key) == ("https://other.com", "other-key")
        # replace 克隆，不改入参快照
        assert settings.base_url == "https://api.deepseek.com"
        assert settings.api_key == "base-key"
        build_mock.assert_called_once()

    def test_builtin_uses_dashscope_endpoint_not_default_star(self, monkeypatch) -> None:
        """内置模型 → 走阿里云百炼端点 + 内置 key 链，不连到自定义模型端点。

        2026-12-08 起内置清单固定来自阿里云百炼，端点不再取 ``default_*``（那是
        last_model 覆盖前的顶层配置，主 LLM 若是别家就会把 Qwen 打到别家）。
        """
        build_mock = _patch_build_provider(monkeypatch)
        provider = StubProvider(model="deepseek-chat")
        settings = _custom_model_settings(
            default_vendor="deepseek",
            default_provider_sdk="openai",
            default_base_url="https://api.deepseek.com",
            default_api_key="orig-key",
            dashscope_api_key="bailian-key",
        )
        _new_provider, _desc, used = _build_switched_provider(settings, provider, "qwen-max")
        assert used.vendor == "dashscope"
        assert used.provider_sdk == "openai"
        assert used.base_url == "https://dashscope.aliyuncs.com/compatible-mode/v1"
        assert used.api_key == "bailian-key"
        build_mock.assert_called_once()

    def test_roundtrip_uses_snapshot_not_stale_settings(self, monkeypatch) -> None:
        """回归：比较基准取「当前 provider 端点快照」，自定义→内置→自定义不误判复用。

        旧实现（以及热切换若误传启动 settings）拿全局 settings 比较：settings
        已被启动时的自定义模型覆盖，切到内置模型后再切回同名自定义模型会被判
        「配置一致」而复用内置 provider —— provider 指向错误端点。只有用上一步
        返回的快照比较，才能发现端点其实已变。
        """
        build_mock = _patch_build_provider(monkeypatch)
        provider = StubProvider(model="qwen-max")
        # 启动快照：last_model 是自定义模型（端点已被它覆盖）+ default_* 留原始端点
        settings = _custom_model_settings(
            base_url="https://other.com",
            api_key="other-key",
            default_vendor="deepseek",
            default_provider_sdk="openai",
            default_base_url="https://api.deepseek.com",
            default_api_key="base-key",
            dashscope_api_key="bailian-key",
        )
        settings.custom_models["deepseek-chat"]["base_url"] = "https://other.com"
        settings.custom_models["deepseek-chat"]["api_key"] = "other-key"

        # 第一步：切到内置模型 → 快照换成百炼端点 + 内置 key
        _builtin, _desc, snapshot = _build_switched_provider(settings, provider, "qwen-max")
        assert (snapshot.base_url, snapshot.api_key) == (
            "https://dashscope.aliyuncs.com/compatible-mode/v1", "bailian-key",
        )

        # 第二步：切回自定义模型（端点=启动 settings 的 other.com）
        build_mock.reset_mock()
        new_provider, _desc2, used = _build_switched_provider(snapshot, provider, "deepseek-chat")
        build_mock.assert_called_once()  # 端点在快照上已变 → 必须重建
        assert new_provider is not provider
        assert (used.base_url, used.api_key) == ("https://other.com", "other-key")


class TestSwitchVendorEndpointNotSticky:
    """回归（2026-11-03 实机）：切回 base_url 留空的自定义模型时，端点不能停在上一个厂商。

    现象：DeepSeek 过载 → `/model qwen3.7-flash`（切到 DashScope）→ `/model deepseek-flash`
    → 请求打到 https://dashscope.aliyuncs.com/compatible-mode/v1 拿 404。
    旧判据拿 cfg["base_url"]（正常为空）比字符串，三条差异全部短路 → 复用上一个厂商的
    provider。修复后按「厂商归属是否变更」判定，并对同厂商不同写法、自建网关保守复用。
    """

    DS_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    DEEP_URL = "https://api.deepseek.com/v1"

    @classmethod
    def _running_on_dashscope(cls, name: str, entry: dict) -> Settings:
        """构造「运行中 provider 已指向 DashScope」的快照，custom 条目按入参给定。"""
        s = _make_settings(
            provider="dashscope",
            provider_sdk="openai",
            base_url=cls.DS_URL,
            api_key="dash-key",
            model="qwen3.7-flash",
        )
        s.custom_models = {name: entry}
        return s

    @staticmethod
    def _blank_entry() -> dict:
        """/models 添加时的正常形态：端点与 key 都留空（由推断和 keyring 接管）。"""
        return {
            "provider_sdk": "openai", "base_url": "", "api_key": "",
            "model_type": "multimodal",
        }

    def test_blank_entry_switches_back_to_own_vendor(self, monkeypatch) -> None:
        """核心修复：留空条目跨厂商切回 → 必须重建，且端点回到自己那家。"""
        build_mock = _patch_build_provider(monkeypatch)
        provider = StubProvider(model="qwen3.7-flash")
        s = self._running_on_dashscope("deepseek-flash", self._blank_entry())

        new_provider, _desc, used = _build_switched_provider(s, provider, "deepseek-flash")

        build_mock.assert_called_once()
        assert new_provider is not provider
        assert used.base_url == self.DEEP_URL  # 不再是 DashScope
        assert "dashscope" not in used.base_url

    def test_same_vendor_other_url_spelling_still_reuses(self, monkeypatch) -> None:
        """同厂商但当前地址少 /v1 → 仍复用（判据比 host 不比全串，避免无谓重建）。"""
        build_mock = _patch_build_provider(monkeypatch)
        provider = StubProvider(model="deepseek-old")
        s = self._running_on_dashscope("deepseek-flash", self._blank_entry())
        s.base_url = "https://api.deepseek.com"  # 少 /v1，但仍是同一家
        s.api_key = "deep-key"  # key 也对得上，排除 key 判据干扰

        new_provider, _desc, used = _build_switched_provider(s, provider, "deepseek-flash")

        build_mock.assert_not_called()
        assert new_provider is provider
        assert used is s

    def test_custom_gateway_host_is_not_a_vendor_change(self, monkeypatch) -> None:
        """当前走用户自配网关（host 不在厂商表里）→ 保守复用，不把流量拐到官方地址。"""
        build_mock = _patch_build_provider(monkeypatch)
        provider = StubProvider(model="old")
        s = self._running_on_dashscope("deepseek-flash", self._blank_entry())
        s.base_url = "https://gw.internal.example.com/v1"

        new_provider, _desc, _used = _build_switched_provider(s, provider, "deepseek-flash")

        build_mock.assert_not_called()
        assert new_provider is provider  # 仍走代理，不被“修好”成官方端点

    def test_uninferable_vendor_falls_back_to_reuse(self, monkeypatch) -> None:
        """模型名推不出厂商 → 保持旧行为（继承当前端点），不新增「切不过去」的失败。"""
        build_mock = _patch_build_provider(monkeypatch)
        provider = StubProvider(model="old")
        s = self._running_on_dashscope("my-tiny-llm", self._blank_entry())

        new_provider, _desc, _used = _build_switched_provider(s, provider, "my-tiny-llm")

        build_mock.assert_not_called()
        assert new_provider is provider

    def test_keyring_key_follows_target_vendor(self, monkeypatch) -> None:
        """keyring 里有目标厂商的 key → 重建时带上它，不沿用上一家的 key（防 401）。"""
        import agent.config.keyring_store as ks

        _patch_build_provider(monkeypatch)
        monkeypatch.setattr(
            ks, "load_api_key",
            lambda vendor: "deep-key" if vendor == "deepseek" else None,
        )
        provider = StubProvider(model="old")
        s = self._running_on_dashscope("deepseek-flash", self._blank_entry())

        _new, _desc, used = _build_switched_provider(s, provider, "deepseek-flash")

        assert used.api_key == "deep-key"
        assert used.base_url == self.DEEP_URL

    def test_keyring_failure_degrades_to_current_key(self, monkeypatch) -> None:
        """keyring 不可用（CI 无 Secret Service）→ 降级继承当前 key，不硬失败。"""
        import agent.config.keyring_store as ks

        _patch_build_provider(monkeypatch)

        def boom(vendor: str) -> str:
            raise RuntimeError("no secret service")

        monkeypatch.setattr(ks, "load_api_key", boom)
        provider = StubProvider(model="old")
        s = self._running_on_dashscope("deepseek-flash", self._blank_entry())

        _new, _desc, used = _build_switched_provider(s, provider, "deepseek-flash")

        assert used.api_key == "dash-key"  # 继承，而不是抛错
        assert used.base_url == self.DEEP_URL  # 端点仍被修对


class TestSwitchModel:
    """模型切换。"""

    def _settings_with_custom(self, **extra) -> Settings:
        return _custom_model_settings(**extra)

    def test_same_model_returns_none(self) -> None:
        """同模型直接返回 None，不重建 provider。"""
        provider = StubProvider(model="deepseek-chat")
        result = _switch_model(
            StubUI(), self._settings_with_custom(), provider, None, None, "sys", "deepseek-chat"
        )
        assert result is None

    def test_force_rebuilds_even_when_name_matches(self, monkeypatch) -> None:
        """回归（真机 Connection error）：`/models → 修改配置` 改的就是运行中的模型。

        同名短理会把用户刚改的 base_url / key / 模型类型全挡在门外：提示写着
        「配置已更新」，下一句话却仍打旧端点。force=True 必须绕开这个短路
        并按**现配置**重建 provider。
        """
        build_mock = _patch_build_provider(monkeypatch)
        _patch_save_last_model(monkeypatch)
        provider = StubProvider(model="deepseek-chat")
        settings = self._settings_with_custom()
        # 用户刚把该模型的 Base URL 改成新地址（失效的旧地址仍在 settings 顶层）
        settings.custom_models["deepseek-chat"]["base_url"] = "https://new.example.com"

        result = _switch_model(
            StubUI(), settings, provider, None, None, "sys", "deepseek-chat", force=True
        )

        assert result is not None, "同名 + force 必须重建，不能返回 None"
        new_provider, _loop, name = result
        assert name == "deepseek-chat"
        assert new_provider is not provider  # 真的换了 provider
        build_mock.assert_called_once()
        built_settings = build_mock.call_args[0][0]
        assert built_settings.base_url == "https://new.example.com"

    def test_force_off_still_short_circuits(self) -> None:
        """不带 force 时保持原行为（普通同名选择不白建一次 connection）。"""
        provider = StubProvider(model="deepseek-chat")
        result = _switch_model(
            StubUI(), self._settings_with_custom(), provider, None, None, "sys",
            "deepseek-chat", force=False,
        )
        assert result is None

    def test_custom_reuse_provider(self, monkeypatch) -> None:
        """配置与当前 settings 一致 → 复用 provider，仅同步 model_type。"""
        build_mock = _patch_build_provider(monkeypatch)
        save_mock = _patch_save_last_model(monkeypatch)
        ui = StubUI()
        provider = StubProvider(model="old")
        settings = self._settings_with_custom()
        result = _switch_model(ui, settings, provider, None, None, "sys", "deepseek-chat")
        assert result is not None
        new_provider, loop, name = result
        assert new_provider is provider  # 复用
        assert provider.model_type == "text"  # set_model_type 已同步
        assert provider._model == "deepseek-chat"
        assert isinstance(loop, QueryLoop)
        build_mock.assert_not_called()
        save_mock.assert_called_once_with("deepseek-chat")
        assert ui.calls[0][0] == "info"

    def test_custom_needs_new_provider(self, monkeypatch) -> None:
        """自定义模型 provider_sdk 与当前不同 → 重建 provider。"""
        build_mock = _patch_build_provider(monkeypatch)
        _patch_save_last_model(monkeypatch)
        ui = StubUI()
        provider = StubProvider(model="old")
        settings = self._settings_with_custom()
        settings.custom_models["deepseek-chat"]["provider_sdk"] = "anthropic"
        new_provider, _loop, _name = _switch_model(
            ui, settings, provider, None, None, "sys", "deepseek-chat"
        )
        build_mock.assert_called_once()
        assert new_provider is not provider

    def test_custom_base_url_differs_rebuilds(self, monkeypatch) -> None:
        build_mock = _patch_build_provider(monkeypatch)
        _patch_save_last_model(monkeypatch)
        ui = StubUI()
        provider = StubProvider(model="old")
        settings = self._settings_with_custom()
        settings.custom_models["deepseek-chat"]["base_url"] = "https://other.com"
        new_provider, _loop, _name = _switch_model(
            ui, settings, provider, None, None, "sys", "deepseek-chat"
        )
        build_mock.assert_called_once()
        assert new_provider is not provider

    def test_builtin_with_defaults_rebuilds(self, monkeypatch) -> None:
        """内置模型且存在 default_* 覆盖值 → 用原始配置重建。"""
        build_mock = _patch_build_provider(monkeypatch)
        _patch_save_last_model(monkeypatch)
        ui = StubUI()
        provider = StubProvider(model="deepseek-chat")
        settings = self._settings_with_custom(
            default_vendor="dashscope",
            default_provider_sdk="dashscope",
            default_base_url="",
            default_api_key="orig-key",
        )
        new_provider, _loop, name = _switch_model(
            ui, settings, provider, None, None, "sys", "qwen-max"
        )
        build_mock.assert_called_once()
        assert new_provider is not provider
        assert name == "qwen-max"

    def test_builtin_no_defaults_uses_settings(self, monkeypatch) -> None:
        build_mock = _patch_build_provider(monkeypatch)
        _patch_save_last_model(monkeypatch)
        ui = StubUI()
        provider = StubProvider(model="deepseek-chat")
        settings = self._settings_with_custom()
        _switch_model(ui, settings, provider, None, None, "sys", "qwen-max")
        # default_* 全空 → clean_settings 就是 settings 本身
        build_mock.assert_called_once()

    def test_save_last_model_exception_silent(self, monkeypatch) -> None:
        _patch_build_provider(monkeypatch)
        import agent.config.settings as cs

        def _boom(*a, **k):
            raise OSError("no permission")

        monkeypatch.setattr(cs, "save_last_model", _boom)
        ui = StubUI()
        provider = StubProvider(model="old")
        settings = self._settings_with_custom()
        # 不抛异常即为通过
        result = _switch_model(ui, settings, provider, None, None, "sys", "deepseek-chat")
        assert result is not None


class TestListModels:
    """内置模型列表展示（清单运行时从阿里云拉取，测试里用 _patch_builtin 替身）。"""

    def test_no_models_prints_without_console(self, capsys) -> None:
        ui = StubUI()
        _list_models(ui, _make_settings(), "current")
        out = capsys.readouterr().out
        assert "暂无内置模型" in out

    def test_no_models_prints_with_console(self) -> None:
        printed: list = []
        ui = StubUI()
        ui._console = type("Console", (), {"print": lambda self, *a, **k: printed.append(a)})()
        _list_models(ui, _make_settings(), "current")
        assert printed

    def test_models_printed_without_console(self, monkeypatch, capsys) -> None:
        ui = StubUI()
        _patch_builtin(monkeypatch, {"qwen-max": "通义千问", "deepseek-chat": "DeepSeek"})
        _list_models(ui, _make_settings(), "qwen-max")
        out = capsys.readouterr().out
        assert "qwen-max" in out
        assert "★ 当前" in out
        assert "deepseek-chat" in out
        assert "通义千问" in out

    def test_models_table_with_console(self, monkeypatch) -> None:
        printed: list = []
        ui = StubUI()
        ui._console = type("Console", (), {"print": lambda self, *a, **k: printed.append(a)})()
        _patch_builtin(monkeypatch, {"qwen-max": "通义千问"})
        _list_models(ui, _make_settings(), "qwen-max")
        assert printed, "应通过 rich Table 打印模型列表"
