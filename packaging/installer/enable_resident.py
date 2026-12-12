"""安装器辅助：勾选“常驻托盘”时，把 [resident] enabled 打开。

为什么需要：resident 依赖装好、启动器快捷方式也创建了，但托盘总开关
`[resident] enabled` 默认是 false；启动器按设计“开关关着只开终端、不拉托盘”，
于是用户看到“装完了却没有托盘”。

本脚本只改 settings.toml 里 [resident] 段的 enabled 一项，其它内容与顺序原样保留；
支持 JARVIS_HOME 覆盖（便于测试），默认 ~/.jarvis/settings.toml。

用法（安装器 bootstrap 调用）：
    python enable_resident.py [settings.toml]

@author aceFelix
@since 2026-12-05
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

_SECTION = re.compile(r"^\s*\[resident\]\s*$")
_NEXT_SECTION = re.compile(r"^\s*\[[^\]]+\]\s*$")
_ENABLED = re.compile(r"^\s*enabled\s*=")


def settings_path(argv: list[str]) -> Path:
    if len(argv) > 1 and argv[1]:
        return Path(argv[1])
    home = os.environ.get("JARVIS_HOME")
    base = Path(home) if home else Path.home() / ".jarvis"
    return base / "settings.toml"


def enable_resident(path: Path) -> bool:
    """把 [resident] enabled 置为 true。

    @return True 表示文件被修改；False 表示本来就已开启
    @author aceFelix
    @since 2026-12-05
    """
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    lines = text.splitlines()

    for i, line in enumerate(lines):
        if not _SECTION.match(line):
            continue
        j = i + 1
        while j < len(lines) and not _NEXT_SECTION.match(lines[j]):
            if _ENABLED.match(lines[j]):
                if lines[j].strip() == "enabled = true":
                    return False
                lines[j] = "enabled = true"
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return True
            j += 1
        lines.insert(i + 1, "enabled = true")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True

    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + "\n[resident]\nenabled = true\n", encoding="utf-8")
    return True


def _pythonw() -> str:
    """返回无控制台的 pythonw.exe（不存在时退回当前解释器）。"""
    current = Path(sys.executable)
    pythonw = current.with_name("pythonw.exe")
    return str(pythonw if pythonw.is_file() else current)


def _ps_quote(value: str) -> str:
    """PowerShell 单引号字符串转义（路径中少见单引号，但不能不处理）。"""
    return str(value).replace("'", "''")


def tray_shortcut_script() -> str:
    """生成创建开始菜单 JARVIS Tray 快捷方式的 PowerShell 脚本。"""
    pythonw = _ps_quote(_pythonw())
    home = _ps_quote(str(Path.home()))
    icon = Path(sys.executable).with_name("jarvis.exe")
    icon_line = (
        f"$s.IconLocation = '{_ps_quote(str(icon))},0'" if icon.is_file() else ""
    )
    return "\n".join([
        "$programs = [Environment]::GetFolderPath('Programs')",
        "$group = Join-Path $programs 'JARVIS'",
        "New-Item -ItemType Directory -Force -Path $group | Out-Null",
        "$ws = New-Object -ComObject WScript.Shell",
        "$s = $ws.CreateShortcut((Join-Path $group 'JARVIS Tray.lnk'))",
        f"$s.TargetPath = '{pythonw}'",
        "$s.Arguments = '-m agent.resident'",
        f"$s.WorkingDirectory = '{home}'",
        "$s.Description = 'JARVIS Tray (Ctrl+Shift+J)'",
        icon_line,
        "$s.Hotkey = 'CTRL+SHIFT+J'",
        "$s.Save()",
    ])


def create_tray_shortcut() -> tuple[bool, str]:
    """创建/刷新开始菜单 JARVIS Tray 快捷方式（Windows）。

    不依赖 Inno 的 [Icons]：静默升级可能跳过开始菜单文件夹，导致旧版本
    没有这个快捷方式，热键也就无从注册。
    """
    if sys.platform != "win32":
        return False, "非 Windows，跳过托盘快捷方式"
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", tray_shortcut_script()],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"创建托盘快捷方式失败：{exc}"
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[:200]
        return False, f"创建托盘快捷方式失败：{detail}"
    return True, "已创建/刷新 JARVIS Tray 快捷方式（Ctrl+Shift+J）"


def main(argv: list[str] | None = None) -> int:
    argv = list(argv if argv is not None else sys.argv)
    skip_shortcut = "--no-shortcut" in argv
    args = [item for item in argv if item != "--no-shortcut"]
    path = settings_path(args)
    path.parent.mkdir(parents=True, exist_ok=True)
    changed = enable_resident(path)
    print(("enabled resident in " if changed else "resident already enabled in ") + str(path))
    if not skip_shortcut:
        ok, message = create_tray_shortcut()
        print(message)
        if not ok and sys.platform == "win32":
            print("WARN: 托盘热键快捷方式未创建，可从安装器重新安装或手动创建")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
