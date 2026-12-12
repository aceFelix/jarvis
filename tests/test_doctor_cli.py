"""``jarvis --doctor`` 当前依赖与配置覆盖契约测试。

重点锁住三件事：旧 pywebview/WebView2 检查已移除；当前 resident 与核心运行时
依赖已进入检查表；LLM SDK 与厂商清单的口径不会再次混淆。

@author aceFelix
@since 2026-12-11
"""

from __future__ import annotations

from pathlib import Path

from agent import doctor


def test_package_checks_cover_current_architecture():
    names = {pkg for _feature, pkg, _extras in doctor._PKG_CHECKS}
    assert {
        "pydantic",
        "pydantic_settings",
        "rich",
        "prompt_toolkit",
        "yaml",
        "websockets",
        "bs4",
        "anthropic",
        "openai",
        "zai",
        "dashscope",
        "pypinyin",
        "PySide6",
        "paddle",
        "mcp",
    } <= names
    assert "webview" not in names
    assert all(extras != "realtime_ui" for _feature, _pkg, extras in doctor._PKG_CHECKS)


def test_installed_rows_explain_empty_install_column(monkeypatch):
    """全部已安装时最后一列也必须给出回执，不能留空像漏了命令。"""
    monkeypatch.setattr(doctor, "_is_pkg_available", lambda _name: True)
    monkeypatch.setattr(doctor, "_pkg_applicable", lambda _name: True)

    rows = doctor._build_pkg_rows()

    assert rows
    assert all(install_cmd == "无需安装" for _feature, _pkg, _status, install_cmd in rows)


def test_platform_specific_packages_are_not_counted_elsewhere(monkeypatch):
    monkeypatch.setattr(doctor.platform, "system", lambda: "Linux")

    assert doctor._pkg_applicable("win32com") is False
    assert doctor._pkg_applicable("pywinauto") is False
    assert doctor._pkg_applicable("pygetwindow") is False
    assert doctor._pkg_applicable("keyboard") is True


def test_system_rows_no_longer_check_retired_webview(monkeypatch):
    monkeypatch.setattr(doctor.platform, "system", lambda: "Windows")
    monkeypatch.setattr(doctor, "_check_cli_tool", lambda _name: True)
    monkeypatch.setattr(doctor, "_check_playwright_browsers", lambda: (True, "ok"))

    rows = doctor._build_system_rows()

    assert all("WebView2" not in item for item, _status, _desc in rows)
    assert all("webview" not in desc.lower() for _item, _status, desc in rows)


def test_llm_note_explains_sdk_vs_vendor():
    assert "不是厂商列表" in doctor.LLM_SDK_NOTE
    assert "DashScope" in doctor.LLM_SDK_NOTE
    assert "openai" in doctor.LLM_SDK_NOTE
    assert "语音" in doctor.LLM_SDK_NOTE


def test_optional_file_status_is_not_a_failure(tmp_path: Path):
    status, message = doctor._optional_file_status(tmp_path / "missing.json", "未配置")

    assert status == "[blue]ℹ[/blue]"
    assert message == "未配置"


def test_model_summary_reports_vendor_without_secret(monkeypatch, tmp_path: Path):
    models = tmp_path / ".jarvis" / "models.toml"
    models.parent.mkdir(parents=True)
    models.write_text(
        'vendor = "dashscope"\nprovider_sdk = "openai"\nlast_model = "qwen3.7-plus"\n'
        'api_key = "should-not-be-printed"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(doctor.Path, "home", classmethod(lambda _cls: tmp_path))

    ok, message = doctor._model_summary()

    assert ok is True
    assert "vendor=dashscope" in message
    assert "provider_sdk=openai" in message
    assert "model=qwen3.7-plus" in message
    assert "should-not-be-printed" not in message


def test_resident_status_reads_enabled_flag(monkeypatch, tmp_path: Path):
    settings = tmp_path / ".jarvis" / "settings.toml"
    settings.parent.mkdir(parents=True)
    settings.write_text("[resident]\nenabled = true\n", encoding="utf-8")
    monkeypatch.setattr(doctor.Path, "home", classmethod(lambda _cls: tmp_path))

    enabled, message = doctor._resident_status()

    assert enabled is True
    assert "enabled=true" in message
