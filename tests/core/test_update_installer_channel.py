"""安装器渠道升级（P2）单元测试：识别、URL、sha256 校验与调度。

覆盖 ``agent.update`` 新增的 installer 渠道逻辑：detect_installer 优先
返回 installer、Release URL 拼接、sha256 校验、run_upgrade 分发到下载
+延迟静默安装。

@author aceFelix
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

from agent import update as update_mod


def _make_app(tmp_path: Path) -> Path:
    """构造一个安装器布局：<app>/install.json + runtime/venv/Scripts/python.exe。"""
    app = tmp_path / "Jarvis"
    (app / "runtime" / "venv" / "Scripts").mkdir(parents=True)
    (app / "runtime" / "venv" / "Scripts" / "python.exe").write_bytes(b"")
    (app / "install.json").write_text(
        json.dumps({"installer": "jarvis-setup", "version": "2.6.5", "extras": ["voice"]}),
        encoding="utf-8",
    )
    return app


def test_install_root_detected_from_executable(tmp_path, monkeypatch):
    app = _make_app(tmp_path)
    exe = app / "runtime" / "venv" / "Scripts" / "python.exe"
    monkeypatch.setattr(update_mod.sys, "executable", str(exe))
    monkeypatch.delenv("JARVIS_INSTALL_DIR", raising=False)
    assert update_mod.install_root() == app


def test_install_root_ignores_non_installer_marker(tmp_path, monkeypatch):
    app = tmp_path / "elsewhere"
    app.mkdir()
    (app / "install.json").write_text('{"installer": "other"}', encoding="utf-8")
    monkeypatch.setenv("JARVIS_INSTALL_DIR", str(app))
    monkeypatch.setattr(update_mod.sys, "executable", str(app / "python.exe"))
    assert update_mod.install_root() is None


def test_detect_installer_prefers_installer_channel(tmp_path, monkeypatch):
    app = _make_app(tmp_path)
    monkeypatch.setattr(update_mod, "install_root", lambda: app)
    assert update_mod.detect_installer() == "installer"


def test_installer_setup_url():
    url = update_mod.installer_setup_url("2.7.0")
    assert url.endswith("/v2.7.0/Jarvis-Setup-2.7.0.exe")
    assert url.startswith("https://github.com/")


def test_installer_setup_urls_prefers_gitcode():
    urls = update_mod.installer_setup_urls("2.7.0")
    assert "gitcode.com" in urls[0]
    assert "github.com" in urls[1]
    assert any("ghproxy.net" in u for u in urls)


def test_sha256_matches(tmp_path):
    target = tmp_path / "setup.exe"
    target.write_bytes(b"jarvis-installer")
    digest = hashlib.sha256(b"jarvis-installer").hexdigest()
    assert update_mod._sha256_matches(target, f"{digest}  Jarvis-Setup.exe")
    assert not update_mod._sha256_matches(target, "0" * 64)


def test_run_upgrade_dispatches_to_installer(tmp_path, monkeypatch):
    app = _make_app(tmp_path)
    seen: dict = {}
    monkeypatch.setattr(update_mod, "install_root", lambda: app)
    monkeypatch.setattr(
        update_mod,
        "run_installer_upgrade",
        lambda **kw: seen.update(kw) or (True, "scheduled"),
    )
    assert update_mod.run_upgrade(latest="2.9.13") == (True, "scheduled")
    assert seen["latest"] == "2.9.13"


def test_explicit_latest_is_not_requeried(tmp_path, monkeypatch):
    """已解析版本必须原样下载，不能二次查询后回退到旧版本。"""
    app = _make_app(tmp_path)
    monkeypatch.setattr(update_mod, "install_root", lambda: app)
    monkeypatch.setattr(update_mod, "_IS_WINDOWS", True)
    monkeypatch.setattr(update_mod, "latest_version", lambda: "2.7.2")
    payload = b"fake-setup-binary"
    digest = hashlib.sha256(payload).hexdigest().encode()

    def fake_download(url: str, dest: Path, timeout: float = 120.0, on_progress=None) -> None:
        assert "2.9.13" in url
        dest.write_bytes(payload)

    class _ShaResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(update_mod, "_http_download", fake_download)
    monkeypatch.setattr(update_mod.urllib.request, "urlopen", lambda *a, **k: _ShaResp(digest))
    spawned: list[tuple[Path, Path, Path]] = []
    monkeypatch.setattr(
        update_mod,
        "_spawn_deferred_installer",
        lambda setup, app_dir, log: spawned.append((setup, app_dir, log)),
    )

    ok, message = update_mod.run_installer_upgrade("2.9.13")

    assert ok is True
    assert "2.9.13" in message
    assert "2.7.2" not in message
    assert spawned and spawned[0][0].name == "Jarvis-Setup-2.9.13.exe"


def test_run_installer_upgrade_downloads_verifies_and_spawns(tmp_path, monkeypatch):
    app = _make_app(tmp_path)
    monkeypatch.setattr(update_mod, "install_root", lambda: app)
    # CI 在 Linux 上跑：安装器升级仅在 Windows 生效，测试里显式打开跳平台门禁
    monkeypatch.setattr(update_mod, "_IS_WINDOWS", True)
    payload = b"fake-setup-binary"
    digest = hashlib.sha256(payload).hexdigest().encode()

    def fake_download(url: str, dest: Path, timeout: float = 120.0, on_progress=None) -> None:
        dest.write_bytes(payload)

    class _ShaResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(update_mod, "_http_download", fake_download)
    monkeypatch.setattr(update_mod.urllib.request, "urlopen", lambda *a, **k: _ShaResp(digest))
    spawned: list[tuple[Path, Path, Path]] = []
    monkeypatch.setattr(
        update_mod,
        "_spawn_deferred_installer",
        lambda setup, app_dir, log: spawned.append((setup, app_dir, log)),
    )

    ok, message = update_mod.run_installer_upgrade("9.9.9")
    assert ok is True
    assert "9.9.9" in message
    assert spawned and spawned[0][1] == app


def test_spawn_deferred_installer_uses_waitpid(monkeypatch):
    """升级安装器必须带 /WAITPID，由安装器自己等旧进程退出。"""
    calls = []

    class _P:
        pass

    monkeypatch.setattr(
        update_mod.subprocess,
        "Popen",
        lambda args, **kw: calls.append((args, kw)) or _P(),
    )
    update_mod._spawn_deferred_installer(
        Path("setup.exe"), Path("app"), Path("upgrade.log")
    )
    args = calls[0][0]
    assert any(str(a).startswith("/WAITPID=") for a in args)
    assert "/SILENT" in args
    assert "creationflags" not in calls[0][1]


def test_run_installer_upgrade_falls_back_to_mirror(tmp_path, monkeypatch):
    """官方直连失败时依次尝试国内镜像，校验通过后照常调度。"""
    app = _make_app(tmp_path)
    monkeypatch.setattr(update_mod, "install_root", lambda: app)
    monkeypatch.setattr(update_mod, "_IS_WINDOWS", True)
    payload = b"mirror-payload"
    digest = hashlib.sha256(payload).hexdigest().encode()

    def fake_download(url: str, dest: Path, timeout: float = 120.0, on_progress=None) -> None:
        if "gitcode.com" in url or url.startswith("https://github.com/"):
            raise OSError("connection reset")
        dest.write_bytes(payload)

    class _ShaResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(update_mod, "_http_download", fake_download)
    monkeypatch.setattr(update_mod.urllib.request, "urlopen", lambda *a, **k: _ShaResp(digest))
    spawned = []
    monkeypatch.setattr(update_mod, "_spawn_deferred_installer", lambda *a: spawned.append(a))

    ok, message = update_mod.run_installer_upgrade("9.9.9")
    assert ok is True
    assert "镜像" in message
    assert spawned


def test_run_installer_upgrade_rejects_bad_checksum(tmp_path, monkeypatch):
    app = _make_app(tmp_path)
    monkeypatch.setattr(update_mod, "install_root", lambda: app)
    monkeypatch.setattr(update_mod, "_IS_WINDOWS", True)
    monkeypatch.setattr(update_mod, "_http_download", lambda url, dest, timeout=120.0, on_progress=None: dest.write_bytes(b"x"))

    class _ShaResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(update_mod.urllib.request, "urlopen", lambda *a, **k: _ShaResp(b"0" * 64))
    called = []
    monkeypatch.setattr(update_mod, "_spawn_deferred_installer", lambda *a: called.append(a))

    ok, message = update_mod.run_installer_upgrade("9.9.9")
    assert ok is False
    assert "sha256" in message
    assert not called
