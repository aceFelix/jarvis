"""终端探测与启动命令构造（纯函数，不弹窗、不启动进程）。

支持：cmd / Windows PowerShell / PowerShell 7 / Git Bash / Windows Terminal。

两个关键实现约束（2026-12-02 实机踩坑后修正）：

1. **命令返回字符串，不返回 list**：Windows 上 `Popen(list)` 会用 CRT 的
   `list2cmdline` 给含引号的参数加 `\\"` 转义，而 cmd.exe 不按 CRT 规则
   解析引号——`cmd /k "cd /d \\"...\\" && ..."` 会报「文件名、目录名或卷标
   语法不正确」，jarvis 根本没启动。改传原始命令行字符串，并用 `cwd=` 指定
   工作目录，彻底绕开 `cd` 与双重引号。

2. **Git Bash 装在任意盘都能找到**：除常见路径外，从 `where git` 推导安装根
   （`git.exe` 通常在 `<root>\\bin` 或 `<root>\\cmd`），再找 `<root>\\git-bash.exe`。
   本机实测装在 `D:\\SoftwareDevelopmentKit\\Git`，只扫 Program Files 会漏掉。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TerminalChoice:
    """一个可用的终端宿主。"""

    key: str          # cmd / powershell / pwsh / gitbash / wt
    label: str        # 展示名
    executable: str   # 可执行文件绝对路径
    kind: str         # 与 key 同义，构造命令时区分分支


def _git_bash_candidates() -> list[Path]:
    """Git Bash 候选路径：`where git` 推导优先，再扫常见安装位置。"""
    out: list[Path] = []
    git = shutil.which("git")
    if git:
        # git.exe 在 <root>\\bin 或 <root>\\cmd 下，安装根是上两级
        root = Path(git).resolve().parent.parent
        out.extend([root / "git-bash.exe", root / "bin" / "bash.exe"])
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    out.extend(
        [
            Path(program_files) / "Git" / "git-bash.exe",
            Path(program_files_x86) / "Git" / "git-bash.exe",
        ]
    )
    if local_appdata:
        out.append(Path(local_appdata) / "Programs" / "Git" / "git-bash.exe")
    return out


def detect_terminals() -> list[TerminalChoice]:
    """探测本机可用的终端（按推荐顺序返回）。

    Returns:
        TerminalChoice 列表；为空表示一个都没找到（调用方负责提示）。
    """
    found: list[TerminalChoice] = []

    comspec = os.environ.get("COMSPEC") or shutil.which("cmd")
    if comspec and Path(comspec).is_file():
        found.append(TerminalChoice("cmd", "命令提示符 (cmd)", comspec, "cmd"))

    ps = shutil.which("powershell")
    if ps:
        found.append(TerminalChoice("powershell", "Windows PowerShell", ps, "powershell"))

    pwsh = shutil.which("pwsh")
    if pwsh:
        found.append(TerminalChoice("pwsh", "PowerShell 7 (pwsh)", pwsh, "pwsh"))

    for path in _git_bash_candidates():
        if path.is_file():
            found.append(TerminalChoice("gitbash", "Git Bash", str(path), "gitbash"))
            break

    wt = shutil.which("wt")
    if wt:
        found.append(TerminalChoice("wt", "Windows Terminal", wt, "wt"))

    return found


def resolve_jarvis_executable() -> str:
    """解析 jarvis 可执行文件。

    优先级：**当前解释器同目录的 jarvis**（与快捷方式同一环境，保证跑的是
    这份代码）→ PATH 里的 `jarvis` → 退化到解释器本身。
    """
    name = "jarvis.exe" if os.name == "nt" else "jarvis"
    sibling = Path(sys.executable).with_name(name)
    if sibling.is_file():
        return str(sibling)
    exe = shutil.which("jarvis")
    if exe:
        return exe
    return sys.executable


def _quote_if_needed(path: str) -> str:
    """路径含空格时加引号（cmd 下裸路径可直接执行）。"""
    return f'"{path}"' if " " in path else path


def _to_posix_path(win_path: str) -> str:
    """Windows 路径转 Git Bash 可用形式：``E:\\a\\b`` → ``/e/a/b``。"""
    posix = win_path.replace("\\", "/")
    if len(posix) >= 2 and posix[1] == ":":
        posix = "/" + posix[0].lower() + posix[2:]
    return posix


def build_command(choice: TerminalChoice, workdir: str, jarvis_exe: str) -> str:
    """构造终端启动命令行（字符串，供 ``Popen(cmd, cwd=workdir)``）。

    Args:
        choice: ``detect_terminals()`` 返回的一项。
        workdir: 工作目录（由 Popen 的 cwd 设置，命令里不再 cd）。
        jarvis_exe: ``resolve_jarvis_executable()`` 的结果（不带引号）。
    """
    exe = choice.executable
    kind = choice.kind
    if kind == "cmd":
        return f'"{exe}" /k {_quote_if_needed(jarvis_exe)}'
    if kind in ("powershell", "pwsh"):
        # & 'path' 是 PowerShell 里执行带引号路径的标准写法
        return f'"{exe}" -NoExit -Command "& \'{jarvis_exe}\'"'
    if kind == "gitbash":
        posix = _to_posix_path(jarvis_exe)
        return f'"{exe}" -c "\'{posix}\'; exec bash"'
    if kind == "wt":
        return f'"{exe}" -d "{workdir}" cmd.exe /k {_quote_if_needed(jarvis_exe)}'
    raise ValueError(f"未知终端类型: {kind}")


def find_choice(choices: list[TerminalChoice], key: str) -> TerminalChoice | None:
    """按配置 key 找终端；`auto` 或未命中时返回第一项（无终端则 None）。"""
    if key and key != "auto":
        for choice in choices:
            if choice.key == key:
                return choice
    return choices[0] if choices else None
