"""终端探测与启动命令构造单测（不启动进程、不弹窗）。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import os

import pytest

from agent.resident import shells


def _choice(key: str, exe: str = "x.exe") -> shells.TerminalChoice:
    return shells.TerminalChoice(key, key, exe, key)


def test_build_command_cmd_uses_cwd_not_cd():
    """命令里不再拼 cd：工作目录交给 Popen(cwd=)，避免 cmd 的引号陷阱。"""
    cmd = shells.build_command(
        _choice("cmd", r"C:\Windows\System32\cmd.exe"),
        r"E:\工作 区",
        r"E:\py\jarvis.EXE",
    )
    assert cmd == r'"C:\Windows\System32\cmd.exe" /k E:\py\jarvis.EXE'
    assert "cd /d" not in cmd


def test_build_command_cmd_quotes_space_path():
    cmd = shells.build_command(_choice("cmd"), r"E:\w", r"C:\Program Files\jarvis.exe")
    assert '"C:\\Program Files\\jarvis.exe"' in cmd


def test_build_command_powershell_uses_call_operator():
    for key in ("powershell", "pwsh"):
        cmd = shells.build_command(_choice(key), r"E:\w", r"E:\py\jarvis.exe")
        assert "-NoExit" in cmd
        assert "& 'E:\\py\\jarvis.exe'" in cmd


def test_build_command_gitbash_uses_posix_path():
    cmd = shells.build_command(_choice("gitbash"), r"E:\w", r"E:\py\jarvis.exe")
    assert "'/e/py/jarvis.exe'; exec bash" in cmd


def test_build_command_wt():
    cmd = shells.build_command(_choice("wt"), r"E:\w", "jarvis")
    assert '-d "E:\\w"' in cmd
    assert "cmd.exe /k" in cmd


def test_build_command_unknown_raises():
    with pytest.raises(ValueError):
        shells.build_command(_choice("fish"), "E:/w", "jarvis")


def test_find_choice_auto_and_fallback():
    choices = [_choice("cmd"), _choice("powershell")]
    assert shells.find_choice(choices, "auto").key == "cmd"
    assert shells.find_choice(choices, "powershell").key == "powershell"
    assert shells.find_choice(choices, "pwsh").key == "cmd"  # 未命中回退第一项
    assert shells.find_choice([], "auto") is None


def test_resolve_jarvis_prefers_sibling(monkeypatch, tmp_path):
    """优先当前解释器同目录的 jarvis：保证跑的是这份代码。

    文件名随平台变化（Windows 为 jarvis.exe，Linux/macOS 无后缀），
    测试不能写死 .exe，否则 CI 的 Linux 作业会误判（2026-12-02 实发）。
    """
    name = "jarvis.exe" if os.name == "nt" else "jarvis"
    fake = tmp_path / name
    fake.write_text("", encoding="utf-8")
    monkeypatch.setattr(shells.sys, "executable", str(tmp_path / "python.exe"))
    monkeypatch.setattr(shells.shutil, "which", lambda name: r"C:\bin\jarvis.exe")
    assert shells.resolve_jarvis_executable() == str(fake)


def test_resolve_jarvis_falls_back_to_path(monkeypatch, tmp_path):
    monkeypatch.setattr(shells.sys, "executable", str(tmp_path / "python.exe"))
    monkeypatch.setattr(
        shells.shutil, "which",
        lambda name: r"C:\bin\jarvis.exe" if name == "jarvis" else None,
    )
    assert shells.resolve_jarvis_executable() == r"C:\bin\jarvis.exe"


def test_detect_terminals_priority(monkeypatch, tmp_path):
    cmd = tmp_path / "cmd.exe"
    ps = tmp_path / "powershell.exe"
    git = tmp_path / "git-bash.exe"
    for p in (cmd, ps, git):
        p.write_text("", encoding="utf-8")
    monkeypatch.setenv("COMSPEC", str(cmd))
    monkeypatch.setattr(
        shells.shutil, "which",
        lambda name: str(ps) if name == "powershell" else None,
    )
    monkeypatch.setattr(shells, "_git_bash_candidates", lambda: [git])
    assert [c.key for c in shells.detect_terminals()] == ["cmd", "powershell", "gitbash"]


def test_git_bash_candidates_derives_from_which_git(monkeypatch, tmp_path):
    """`where git` 在 D 盘时也能推导出 git-bash.exe（2026-12-02 实机）。"""
    root = tmp_path / "Git"
    (root / "bin").mkdir(parents=True)
    git_exe = root / "bin" / "git.exe"
    git_exe.write_text("", encoding="utf-8")
    bash = root / "git-bash.exe"
    bash.write_text("", encoding="utf-8")
    monkeypatch.setattr(
        shells.shutil, "which",
        lambda name: str(git_exe) if name == "git" else None,
    )
    assert bash in shells._git_bash_candidates()
    assert any(c.key == "gitbash" for c in shells.detect_terminals())
