"""配置加载/迁移单元测试 — T-03 改进项。

测试覆盖:
- _apply_toml: TOML dict → Settings 字段映射（顶层、子表、权限模式）
- apply_env_overrides: 环境变量覆盖（JARVIS_* / MY_AGENT_*）
- save_last_model / save_custom_model: 模型 TOML 持久化（2026-09 起落盘 ~/.jarvis/models.toml，不再写 settings.toml）
- save_proactive_tts_enabled: 主动播报 TTS 开关 [daemon] 节持久化
- _read_toml: UTF-8 BOM 兼容

模型持久化落盘测试用 patch Path.home 重定向到临时目录，不触碰真实 ~/.jarvis；
系统 keyring 替换为 no-op，避免测试用的假 api_key 写入真实凭据管理器。

@author aceFelix
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from agent.config.settings import Settings, _apply_toml, _read_toml, load_settings
from agent.config.env import apply_env_overrides
from agent.config.model_registry import save_last_model, save_custom_model
from agent.config.model_registry import save_proactive_tts_enabled
from agent.permissions.modes import PermissionMode


@pytest.fixture(autouse=True)
def _isolate_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    """隔离系统 keyring：读写替换为 no-op（凭据管理器是进程外状态）。"""
    import agent.config.keyring_store as ks

    monkeypatch.setattr(ks, "store_api_key", lambda *a, **k: None, raising=False)
    monkeypatch.setattr(ks, "load_api_key", lambda *a, **k: None, raising=False)


# ── _read_toml ──

class TestReadToml:
    """TOML 文件读取测试。"""

    def test_read_nonexistent_file(self) -> None:
        assert _read_toml(Path("/nonexistent/settings.toml")) == {}

    def test_read_bom_encoded_file(self) -> None:
        """UTF-8 BOM 文件应正确解析。"""
        with tempfile.NamedTemporaryFile(
            mode="wb", suffix=".toml", delete=False
        ) as f:
            f.write(b"\xef\xbb\xbfmodel = 'gpt-4o'\nvendor = 'openai'\n")
            path = f.name
        try:
            data = _read_toml(Path(path))
            assert data == {"model": "gpt-4o", "vendor": "openai"}
        finally:
            os.unlink(path)

    def test_read_valid_toml(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".toml", delete=False, encoding="utf-8"
        ) as f:
            f.write("vendor = 'dashscope'\nmax_tokens = 4096\n")
            path = f.name
        try:
            data = _read_toml(Path(path))
            assert data["vendor"] == "dashscope"
            assert data["max_tokens"] == 4096
        finally:
            os.unlink(path)

    def test_read_empty_file(self) -> None:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".toml", delete=False, encoding="utf-8"
        ) as f:
            f.write("")
            path = f.name
        try:
            assert _read_toml(Path(path)) == {}
        finally:
            os.unlink(path)


# ── _apply_toml ──

class TestApplyToml:
    """TOML → Settings 字段映射测试。"""

    def test_absent_section_does_not_wipe_existing_values(self) -> None:
        """没有该表时不得清空已读入的字段（分层加载下后者会覆盖前者）。

        回归：models.toml 不含 [lsp] 表，曾导致 lsp_servers 被无条件清空。
        """
        s = _apply_toml(
            Settings(),
            {"lsp": {"enable": True, "servers": {"python": {"command": "pylsp"}}}},
        )
        assert s.lsp_servers == {"python": {"command": "pylsp"}}

        # 随后叠加一份只有模型域的 TOML（模拟 models.toml）
        s = _apply_toml(
            s, {"model": "qwen3.7-plus", "llm": {"custom_models": {}}}
        )
        assert s.model == "qwen3.7-plus"
        assert s.lsp_servers == {"python": {"command": "pylsp"}}

        # [lsp] 表存在但无 servers 子表：同样保留已有值
        s = _apply_toml(s, {"lsp": {"enable": False}})
        assert s.enable_lsp is False
        assert s.lsp_servers == {"python": {"command": "pylsp"}}

        # 显式空子表表达清空
        s = _apply_toml(s, {"lsp": {"servers": {}}})
        assert s.lsp_servers == {}

    def test_top_level_fields(self) -> None:
        """顶层字段应直接映射。"""
        s = Settings()
        result = _apply_toml(s, {
            "vendor": "dashscope",
            "model": "qwen-plus",
            "max_tokens": 8192,
            "temperature": 0.7,
        })
        assert result.vendor == "dashscope"
        assert result.model == "qwen-plus"
        assert result.max_tokens == 8192
        assert result.temperature == 0.7

    def test_permission_mode_parsing(self) -> None:
        """permission_mode 字符串应解析为枚举。"""
        s = Settings()
        result = _apply_toml(s, {"permission_mode": "yolo"})
        assert result.permission_mode == PermissionMode.YOLO

    def test_tts_subtable_mapping(self) -> None:
        """[tts] 表字段应映射到 tts_* 顶层。"""
        s = Settings()
        result = _apply_toml(s, {
            "tts": {
                "model": "cosyvoice-v3-flash",
                "voice": "longanlang_v3",
                "volume": 80,
            }
        })
        assert result.tts_model == "cosyvoice-v3-flash"
        assert result.tts_voice == "longanlang_v3"
        assert result.tts_volume == 80

    def test_stt_subtable_mapping(self) -> None:
        """[stt] 表字段映射到 stt_* 顶层（model 只透传，加载器不校验后端）。"""
        s = Settings()
        result = _apply_toml(s, {
            "stt": {
                "model": "qwen3-asr-flash-realtime",
                "silence_seconds": 2.0,
            }
        })
        assert result.stt_model == "qwen3-asr-flash-realtime"
        assert result.stt_silence_seconds == 2.0

    def test_email_subtable_mapping(self) -> None:
        s = Settings()
        result = _apply_toml(s, {
            "email": {
                "enabled": True,
                "smtp_host": "smtp.163.com",
                "smtp_port": 465,
            }
        })
        assert result.email_enabled is True
        assert result.email_smtp_host == "smtp.163.com"
        assert result.email_smtp_port == 465

    def test_daemon_subtable_mapping(self) -> None:
        """[daemon] 表字段应映射到简报与主动播报字段（含补播窗口）。

        热键三项已于 2026-11-01 随 ``agent/daemon/`` 整包下线，这里刻意多写一个
        ``hotkey`` 键：旧配置里残留它时，加载器必须静默忽略而不是报错。
        """
        s = Settings()
        # 默认值：补播窗口 120 分钟（与旧常量一致，向后兼容）
        assert s.briefing_catchup_window_min == 120
        result = _apply_toml(s, {
            "daemon": {
                "briefing_enabled": False,
                "briefing_time": "09:15",
                "briefing_catchup_window_min": 45,
                "hotkey": "ctrl+alt+j",   # 已下线的旧字段：可带上，应被忽略
            }
        })
        assert result.briefing_enabled is False
        assert result.briefing_time == "09:15"
        assert result.briefing_catchup_window_min == 45
        assert not hasattr(result, "daemon_hotkey"), "热键字段已删除，不该复活"

    def test_llm_models_subtable_is_ignored(self) -> None:
        """[llm.models] 静态表自 2026-12-08 起不再读取。

        内置清单改为运行时从阿里云百炼拉取最新前 10（见 agent/llm/builtin_models.py）。
        旧配置里留着这张表**不能报错**（用户升级后不该被配置拦住），只是不生效。
        """
        s = Settings()
        result = _apply_toml(s, {
            "llm": {
                "models": {
                    "qwen-plus": "通义千问 Plus",
                    "deepseek-chat": "DeepSeek Chat",
                }
            }
        })
        assert not hasattr(result, "models")
        assert result.custom_models == {}

    def test_llm_custom_models_normalization(self) -> None:
        """[llm.custom_models] 应规范化 provider_sdk → provider_sdk 并补充 provider。"""
        s = Settings()
        result = _apply_toml(s, {
            "llm": {
                "custom_models": {
                    "my-model": {
                        "base_url": "https://api.example.com/v1",
                        "api_key": "sk-xxx",
                        "provider_sdk": "openai",  # 旧字段名
                    }
                }
            }
        })
        cm = result.custom_models
        assert "my-model" in cm
        assert cm["my-model"]["provider_sdk"] == "openai"  # 从 provider_sdk 规范化
        assert cm["my-model"]["vendor"] == "openai"    # 自动补充

    def test_llm_custom_models_provider_prefers_vendor(self) -> None:
        """缺 provider 时厂商应优先取 vendor，而非被 provider_sdk（传输协议）顶替。

        复现 deepseek-flash（走 api.deepseek.com/anthropic 兼容端点）旧配置：
        provider_sdk=anthropic + vendor=deepseek 无 provider 键，若按 provider_sdk
        兜底会把厂商误判成 anthropic，导致桌面思考选择器置灰。@author aceFelix
        """
        from agent.llm.provider_sdk_registry import lookup_thinking_key
        from agent.llm.thinking import supported_efforts

        s = Settings()
        result = _apply_toml(s, {
            "llm": {
                "custom_models": {
                    "deepseek-flash": {
                        "base_url": "https://api.deepseek.com/anthropic",
                        "api_key": "sk-xxx",
                        "provider_sdk": "anthropic",  # 传输协议
                        "vendor": "deepseek",          # 真实厂商
                    }
                }
            }
        })
        cm = result.custom_models["deepseek-flash"]
        assert cm["provider_sdk"] == "anthropic"   # 传输协议不变
        assert cm["vendor"] == "deepseek"      # 厂商认 vendor，不被 anthropic 顶替
        # 按厂商解析思考档位：deepseek 有配置 → 非空（选择器不置灰）
        key = lookup_thinking_key(cm["vendor"]) or cm["vendor"]
        assert supported_efforts(key) == ["off", "low", "medium", "high"]

    def test_empty_data_returns_same_instance(self) -> None:
        """空数据应返回原 Settings（无副作用）。"""
        s = Settings()
        result = _apply_toml(s, {})
        assert result is s

    def test_boolean_fields(self) -> None:
        s = Settings(debug=False, verbose=False)
        result = _apply_toml(s, {"debug": True, "verbose": True})
        assert result.debug is True
        assert result.verbose is True

    def test_tools_subtable(self) -> None:
        """[tools] 表应映射到 tools_* 字段。"""
        s = Settings()
        result = _apply_toml(s, {
            "tools": {
                "deferred_loading": False,
                "chat_detection": False,
            }
        })
        assert result.tools_deferred_loading is False
        assert result.tools_chat_detection is False


# ── apply_env_overrides ──

class TestEnvOverrides:
    """环境变量覆盖测试。"""

    def test_provider_env_override(self) -> None:
        with patch.dict(os.environ, {"JARVIS_VENDOR": "deepseek"}, clear=True):
            s = Settings(vendor="dashscope")
            result = apply_env_overrides(s)
            assert result.vendor == "deepseek"

    def test_model_env_override(self) -> None:
        with patch.dict(os.environ, {"JARVIS_MODEL": "gpt-4o"}, clear=True):
            s = Settings(model="qwen")
            result = apply_env_overrides(s)
            assert result.model == "gpt-4o"

    def test_permission_mode_env(self) -> None:
        with patch.dict(os.environ, {"JARVIS_PERMISSION_MODE": "yolo"}, clear=True):
            s = Settings(permission_mode=PermissionMode.DEFAULT)
            result = apply_env_overrides(s)
            assert result.permission_mode == PermissionMode.YOLO

    def test_debug_env(self) -> None:
        with patch.dict(os.environ, {"JARVIS_DEBUG": "1"}, clear=True):
            s = Settings(debug=False)
            result = apply_env_overrides(s)
            assert result.debug is True

    def test_api_key_env(self) -> None:
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test123"}, clear=True):
            s = Settings(api_key="")
            result = apply_env_overrides(s)
            assert result.api_key == "sk-test123"

    def test_dashscope_api_key_env(self) -> None:
        with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "sk-dash"}, clear=True):
            s = Settings(dashscope_api_key="", api_key="sk-main")
            result = apply_env_overrides(s)
            assert result.dashscope_api_key == "sk-dash"
            # api_key 已有值，不应被覆盖
            assert result.api_key == "sk-main"

    def test_base_url_env(self) -> None:
        with patch.dict(os.environ, {"JARVIS_BASE_URL": "https://api.example.com/v1"}, clear=True):
            s = Settings(base_url="")
            result = apply_env_overrides(s)
            assert result.base_url == "https://api.example.com/v1"

    def test_no_env_vars_no_change(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            s = Settings(vendor="dashscope", model="qwen")
            result = apply_env_overrides(s)
            assert result.vendor == "dashscope"
            assert result.model == "qwen"

    def test_my_agent_compat(self) -> None:
        """MY_AGENT_* 环境变量兼容性。"""
        with patch.dict(os.environ, {"MY_AGENT_VENDOR": "zhipu"}, clear=True):
            s = Settings(vendor="dashscope")
            result = apply_env_overrides(s)
            assert result.vendor == "zhipu"


# ── Model Persistence ──

class TestModelPersistence:
    """模型 TOML 持久化测试。

    2026-09 模型域拆分后，last_model / 自定义模型统一落盘 ~/.jarvis/models.toml，
    settings.toml 不再接收模型写入（语音/守护进程等仍写 settings.toml）。
    """

    def test_save_last_model_new_file(self) -> None:
        """新文件写入 last_model（落盘 models.toml，且不创建 settings.toml）。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            with patch.object(Path, "home", return_value=home):
                jarvis_dir = home / ".jarvis"
                jarvis_dir.mkdir(parents=True, exist_ok=True)
                toml_path = jarvis_dir / "models.toml"

                # 首次保存到不存在的文件
                result = save_last_model("qwen-plus")
                assert result is True
                assert toml_path.exists()

                content = toml_path.read_text(encoding="utf-8")
                assert 'last_model = "qwen-plus"' in content
                # 模型写入不得污染 settings.toml
                assert not (jarvis_dir / "settings.toml").exists()

    def test_save_last_model_update_existing(self) -> None:
        """已有文件应更新 last_model 而非重复插入，其他内容原样保留。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            with patch.object(Path, "home", return_value=home):
                jarvis_dir = home / ".jarvis"
                jarvis_dir.mkdir(parents=True, exist_ok=True)
                toml_path = jarvis_dir / "models.toml"
                toml_path.write_text(
                    'model = "qwen-plus"\nlast_model = "gpt-4o"\n'
                    '\n[llm.models]\n"qwen-plus" = "Qwen"\n',
                    encoding="utf-8",
                )

                result = save_last_model("deepseek-chat")
                assert result is True

                content = toml_path.read_text(encoding="utf-8")
                assert 'last_model = "deepseek-chat"' in content
                # 不应有两个 last_model
                assert content.count("last_model") == 1
                # 既有段与注释不受影响
                assert '"qwen-plus" = "Qwen"' in content

    def test_save_custom_model_new(self) -> None:
        """新增自定义模型到 models.toml 的 [llm.custom_models]。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            with patch.object(Path, "home", return_value=home):
                jarvis_dir = home / ".jarvis"
                jarvis_dir.mkdir(parents=True, exist_ok=True)
                toml_path = jarvis_dir / "models.toml"
                toml_path.write_text(
                    'model = "qwen-plus"\n\n[llm.models]\n"qwen-plus" = "Qwen"\n',
                    encoding="utf-8",
                )

                result = save_custom_model("my-gpt", {
                    "base_url": "https://api.example.com/v1",
                    "api_key": "sk-xxx",
                    "provider_sdk": "openai",
                })
                assert result is True

                content = toml_path.read_text(encoding="utf-8")
                # 密钥与模型配置同文件（用户明确要求：模型密钥跟着模型配置走）
                assert '[llm.custom_models."my-gpt"]' in content
                assert 'api_key = "sk-xxx"' in content
                assert '"qwen-plus" = "Qwen"' in content


# ── Proactive TTS Switch Persistence ──

class TestProactiveTtsPersistence:
    """[daemon] proactive_tts_enabled 持久化（桌面壳设置面板 settings.set 落盘路径）。"""

    def test_save_new_file(self) -> None:
        """文件不存在 → 创建最小文件（[daemon] 节 + 开关行）。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            with patch.object(Path, "home", return_value=home):
                assert save_proactive_tts_enabled(False) is True
                content = (home / ".jarvis" / "settings.toml").read_text(encoding="utf-8")
                assert "[daemon]" in content
                assert "proactive_tts_enabled = false" in content

    def test_save_insert_into_existing_section(self) -> None:
        """[daemon] 节存在但无该字段 → 插在节头后，不动其他节字段。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            with patch.object(Path, "home", return_value=home):
                toml_path = home / ".jarvis" / "settings.toml"
                toml_path.parent.mkdir(parents=True, exist_ok=True)
                toml_path.write_text(
                    'model = "qwen-plus"\n\n[daemon]\nbriefing_time = "08:30"\n\n[tts]\nvoice = "v"\n',
                    encoding="utf-8",
                )

                assert save_proactive_tts_enabled(True) is True

                content = toml_path.read_text(encoding="utf-8")
                assert 'briefing_time = "08:30"' in content
                assert 'voice = "v"' in content
                # 开关行落在 [daemon] 节内（节头之后、[tts] 之前）
                assert content.index("proactive_tts_enabled = true") > content.index("[daemon]")
                assert content.index("proactive_tts_enabled = true") < content.index("[tts]")

    def test_save_update_existing_field(self) -> None:
        """字段已存在 → 替换值且全文仅一处，注释保留。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            with patch.object(Path, "home", return_value=home):
                toml_path = home / ".jarvis" / "settings.toml"
                toml_path.parent.mkdir(parents=True, exist_ok=True)
                toml_path.write_text(
                    "# 用户注释\n[daemon]\nproactive_tts_enabled = true\n",
                    encoding="utf-8",
                )

                assert save_proactive_tts_enabled(False) is True

                content = toml_path.read_text(encoding="utf-8")
                assert content.count("proactive_tts_enabled") == 1
                assert "proactive_tts_enabled = false" in content
                assert "# 用户注释" in content

    def test_save_append_section(self) -> None:
        """无 [daemon] 节 → 文件末尾追加新节。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            with patch.object(Path, "home", return_value=home):
                toml_path = home / ".jarvis" / "settings.toml"
                toml_path.parent.mkdir(parents=True, exist_ok=True)
                toml_path.write_text('model = "qwen-plus"\n', encoding="utf-8")

                assert save_proactive_tts_enabled(False) is True

                content = toml_path.read_text(encoding="utf-8")
                assert '[daemon]\nproactive_tts_enabled = false' in content
                assert 'model = "qwen-plus"' in content
