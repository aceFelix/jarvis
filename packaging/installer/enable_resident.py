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


def main(argv: list[str] | None = None) -> int:
    argv = list(argv if argv is not None else sys.argv)
    path = settings_path(argv)
    path.parent.mkdir(parents=True, exist_ok=True)
    changed = enable_resident(path)
    print(("enabled resident in " if changed else "resident already enabled in ") + str(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
