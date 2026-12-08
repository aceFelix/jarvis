"""内置模型清单：运行时拉取阿里云最新前 10 个 Qwen 对话模型（2026-12-08）。

口径（用户逐项拍板）：
- 只保留 ``qwen*`` 自研，排除第三方托管（``ZHIPU/GLM-5.4``、``stepfun/step-5``…）；
- 排除日期快照副本（``-YYYY-MM-DD`` / ``-YYMMDD`` / ``-MMDD``）；
- 排除语音 / 实时 / 全模态与专用模型；
- 按厂商 ``created`` 降序取前 10；
- key 默认环境变量（也可 keyring / 显式配置），拉不到就返回空——不读任何配置文件兜底。

@author aceFelix
@since 2026-12-08
"""

from __future__ import annotations

import pytest

import agent.llm.builtin_models as bm
from agent.llm import model_catalog


@pytest.fixture(autouse=True)
def _clear_cache():
    bm.reset_builtin_cache()
    yield
    bm.reset_builtin_cache()


class TestCandidateFilter:
    def test_keeps_plain_qwen_chat_models(self) -> None:
        for mid in ("qwen3.8-flash", "qwen3.7-plus", "qwen4-max",
                    "qwen4-35b-a3b", "qwen3.7-max-preview", "qwen3-coder-flash"):
            assert bm.is_builtin_candidate(mid) is True, mid

    def test_excludes_third_party_hosted(self) -> None:
        for mid in ("ZHIPU/GLM-5.4", "stepfun/step-5", "kimi/kimi-k3.1-pro",
                    "MiniMax/MiniMax-M3.1-Flash", "deepseek-v4-pro-0813", "glm-5.4"):
            assert bm.is_builtin_candidate(mid) is False, mid

    def test_excludes_date_snapshots(self) -> None:
        for mid in ("qwen3.6-flash-2026-04-16", "qwen3.8-max-0902",
                    "qwen3.7-flash-260715"):
            assert bm.is_builtin_candidate(mid) is False, mid

    def test_excludes_voice_realtime_omni(self) -> None:
        for mid in ("qwen3.5-omni-flash", "qwen3.8-omni-flash-realtime",
                    "qwen-audio-3.0-asr-flash", "qwen3-tts-flash",
                    "qwen-audio-3.1-realtime-plus", "cosyvoice-v2", "sambert-x"):
            assert bm.is_builtin_candidate(mid) is False, mid

    def test_excludes_special_purpose(self) -> None:
        for mid in ("qwen-deep-research", "tongyi-intent-detect-v3", "qwen-doc-turbo",
                    "gui-plus", "qwen3.7-text-embedding", "qwen3.7-text-rerank",
                    "qwen-flash-character", "qwen-mt-uni",
                    "qwen3.8-livetranslate-flash"):
            assert bm.is_builtin_candidate(mid) is False, mid


class TestFilterBuiltinCandidates:
    def test_sorted_by_created_desc_and_limited_to_10(self) -> None:
        rows = [(f"qwen-m{i}", 1000 + i) for i in range(15)]
        got = bm.filter_builtin_candidates(rows)
        assert len(got) == 10
        assert got == [f"qwen-m{i}" for i in range(14, 4, -1)]

    def test_filters_before_limiting(self) -> None:
        """被排除的模型不能占掉前 10 的名额。"""
        rows = [("qwen3.5-omni-flash", 999), ("qwen-audio-asr", 998),
                ("qwen3.6-flash", 100), ("qwen3.5-plus", 90)]
        assert bm.filter_builtin_candidates(rows) == ["qwen3.6-flash", "qwen3.5-plus"]

    def test_missing_created_sorts_last(self) -> None:
        rows = [("qwen-a", 0), ("qwen-b", 50)]
        assert bm.filter_builtin_candidates(rows) == ["qwen-b", "qwen-a"]

    def test_empty_rows(self) -> None:
        assert bm.filter_builtin_candidates([]) == []


class TestDesc:
    def test_desc_has_vendor_and_date(self) -> None:
        # 2026-04-16 00:00:00 本地时间
        from datetime import datetime

        ts = int(datetime(2026, 4, 16).timestamp())
        assert bm._format_desc(ts) == "阿里云百炼 · 2026-04-16 上线"

    def test_desc_without_created(self) -> None:
        assert bm._format_desc(0) == "阿里云百炼"


class TestFetch:
    def _patch(self, monkeypatch, rows, *, key="sk-test"):
        calls: list[dict] = []

        def _fake(**kw):
            calls.append(kw)
            return (list(rows), "" if rows else "厂商返回了空的模型列表")

        monkeypatch.setattr(bm, "_resolve_api_key", lambda _s: key)
        monkeypatch.setattr(model_catalog, "fetch_rows_with_reason", _fake)
        return calls

    def test_no_key_returns_empty_without_request(self, monkeypatch) -> None:
        calls = self._patch(monkeypatch, [("qwen3.8-flash", 100)], key="")
        assert bm.fetch_builtin_models(None) == {}
        assert calls == []

    def test_returns_ids_with_desc(self, monkeypatch) -> None:
        from datetime import datetime

        ts = int(datetime(2026, 4, 16).timestamp())
        self._patch(monkeypatch, [("qwen3.6-flash", ts), ("qwen3.5-omni-flash", ts + 1)])
        got = bm.fetch_builtin_models(None)
        assert list(got) == ["qwen3.6-flash"]
        assert got["qwen3.6-flash"] == "阿里云百炼 · 2026-04-16 上线"

    def test_uses_dashscope_default_endpoint(self, monkeypatch) -> None:
        calls = self._patch(monkeypatch, [("qwen3.8-flash", 100)])
        bm.fetch_builtin_models(None)
        assert calls[0]["provider_sdk"] == "openai"
        assert calls[0]["base_url"] == "https://dashscope.aliyuncs.com/compatible-mode/v1"

    def test_success_is_cached(self, monkeypatch) -> None:
        calls = self._patch(monkeypatch, [("qwen3.8-flash", 100)])
        first = bm.fetch_builtin_models(None)
        second = bm.fetch_builtin_models(None)
        assert first == second
        assert len(calls) == 1

    def test_failure_is_not_cached(self, monkeypatch) -> None:
        calls = self._patch(monkeypatch, [])
        assert bm.fetch_builtin_models(None) == {}
        assert bm.fetch_builtin_models(None) == {}
        assert len(calls) == 2

    def test_builtin_model_ids(self, monkeypatch) -> None:
        self._patch(monkeypatch, [("qwen3.8-flash", 100), ("qwen3.7-plus", 90)])
        assert bm.builtin_model_ids(None) == {"qwen3.8-flash", "qwen3.7-plus"}


class TestUnconfiguredModelWarning:
    """启动期自检：当前模型「没自定义配置、又不是顶层端点那家」时必须告警。

    回归（真机 2026-12-08）：``model``/``last_model`` 写着 ``deepseek-flash`` 却
    没有 ``[llm.custom_models."deepseek-flash"]`` 段，启动时静默沿用顶层百炼端点，
    第一句就 404 model_not_found，而报错文案只说「模型不存在」，看不出是发错了地址。
    """

    def _settings(self, **over):
        from types import SimpleNamespace

        base = {
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "provider_sdk": "openai",
            "custom_models": {},
        }
        base.update(over)
        return SimpleNamespace(**base)

    def test_warns_when_model_vendor_differs_from_endpoint(self) -> None:
        msg = bm.unconfigured_model_warning(self._settings(), "deepseek-flash")
        assert msg is not None
        assert "deepseek-flash" in msg

    def test_silent_for_builtin_qwen_on_dashscope(self) -> None:
        assert bm.unconfigured_model_warning(self._settings(), "qwen3.8-flash") is None

    def test_silent_when_custom_config_exists(self) -> None:
        s = self._settings(custom_models={"deepseek-flash": {"vendor": "deepseek"}})
        assert bm.unconfigured_model_warning(s, "deepseek-flash") is None

    def test_silent_for_self_hosted_endpoint(self) -> None:
        """自建网关/代理的 host 不在厂商表里：不能拿它当「厂商不对」的证据。"""
        s = self._settings(base_url="https://llm.mycorp.internal/v1")
        assert bm.unconfigured_model_warning(s, "deepseek-flash") is None

    def test_silent_without_model_or_endpoint(self) -> None:
        assert bm.unconfigured_model_warning(self._settings(), "") is None
        assert bm.unconfigured_model_warning(self._settings(base_url=""), "deepseek-flash") is None


if __name__ == "__main__":  # pragma: no cover
    pytest.main([__file__, "-q"])
