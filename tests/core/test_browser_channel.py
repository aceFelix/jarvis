"""浏览器内核渠道解析测试（安装器写 install.json，可被环境变量覆盖）。

@author aceFelix
@since 2026-12-06
"""

from __future__ import annotations

import json

from agent.tools.web.browser import installed_kernel_channel


def test_env_override(monkeypatch):
    monkeypatch.setenv("JARVIS_BROWSER_CHANNEL", "msedge")
    assert installed_kernel_channel() == "msedge"


def test_reads_install_json(tmp_path, monkeypatch):
    monkeypatch.delenv("JARVIS_BROWSER_CHANNEL", raising=False)
    monkeypatch.setenv("JARVIS_INSTALL_DIR", str(tmp_path))
    (tmp_path / "install.json").write_text(
        json.dumps({"browser_channel": "chrome"}), encoding="utf-8"
    )
    assert installed_kernel_channel() == "chrome"


def test_defaults_to_chromium(tmp_path, monkeypatch):
    monkeypatch.delenv("JARVIS_BROWSER_CHANNEL", raising=False)
    monkeypatch.setenv("JARVIS_INSTALL_DIR", str(tmp_path))
    assert installed_kernel_channel() == "chromium"
