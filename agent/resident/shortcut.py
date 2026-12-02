"""桌面快捷方式（.lnk）的创建 / 删除 / 状态查询。

入口：

    python -m agent.resident.shortcut install|uninstall|status

快捷方式指向 ``pythonw.exe -m agent.resident.launcher``（无控制台），图标由
PIL 画成电光蓝反应炉并缓存到 ``~/.jarvis/jarvis.ico``。

为什么不在 main.py 加 `--install-shortcut`：main.py 已到 900 行上限，
模块入口同样好用且不影响既有 CLI。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_LNK_NAME = "JARVIS.lnk"
_ICO_NAME = "jarvis.ico"


def _shell_folder(name: str) -> Path | None:
    """从注册表 Shell Folders 读真实路径（桌面/启动夹），失败回退。"""
    if sys.platform == "win32":
        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
            )
            try:
                value, _ = winreg.QueryValueEx(key, name)
                if value and Path(value).exists():
                    return Path(value)
            finally:
                winreg.CloseKey(key)
        except OSError:
            pass
    if name == "Desktop":
        return Path.home() / "Desktop"
    if name == "Startup":
        return (
            Path.home() / "AppData" / "Roaming" / "Microsoft" / "Windows"
            / "Start Menu" / "Programs" / "Startup"
        )
    return None


def desktop_dir() -> Path:
    """桌面目录（注册表优先，回退 ~/Desktop）。"""
    return _shell_folder("Desktop") or (Path.home() / "Desktop")


def shortcut_path() -> Path:
    """桌面快捷方式路径。"""
    return desktop_dir() / _LNK_NAME


def icon_path() -> Path:
    """快捷方式图标缓存路径（~/.jarvis/jarvis.ico）。"""
    return Path.home() / ".jarvis" / _ICO_NAME


def _draw_icon():
    """画反应炉图标：深底 + 双层蓝环 + 亮核（与托盘图标同一套配色）。"""
    from PIL import Image, ImageDraw

    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([6, 6, 250, 250], fill=(16, 24, 32, 255), outline=(79, 195, 247, 255), width=6)
    d.ellipse([56, 56, 200, 200], outline=(91, 200, 255, 255), width=4)
    d.ellipse([100, 100, 156, 156], fill=(191, 232, 255, 255))
    return img


def ensure_icon() -> Path | None:
    """确保图标文件存在，缺失则用 PIL 生成；PIL 缺失返回 None。"""
    ico = icon_path()
    if ico.is_file():
        return ico
    try:
        img = _draw_icon()
        ico.parent.mkdir(parents=True, exist_ok=True)
        # 源图 256：sizes 不能大于源图，否则 Pillow 会丢帧（历史坑）
        img.save(ico, format="ICO", sizes=[(256, 256), (64, 64), (32, 32), (16, 16)])
        return ico
    except Exception:  # noqa: BLE001 - 图标失败降级为无图标快捷方式
        return None


def _pythonw() -> str:
    """快捷方式目标：pythonw（无控制台）；不存在时退化为 python。"""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return str(pythonw) if pythonw.is_file() else sys.executable


def _package_root() -> str:
    """快捷方式工作目录：源码根（有 pyproject）或用户主目录。"""
    root = Path(__file__).resolve().parents[2]
    if (root / "pyproject.toml").is_file():
        return str(root)
    return str(Path.home())


def create_shortcut() -> tuple[bool, str]:
    """创建桌面快捷方式（PowerShell WScript.Shell，已在本仓旧实现验证）。"""
    if sys.platform != "win32":
        return False, "当前系统不支持（仅 Windows）"
    lnk = shortcut_path()
    icon = ensure_icon()
    icon_line = f'$Shortcut.IconLocation = "{icon}"' if icon else ""
    script = "\n".join(
        [
            "$WshShell = New-Object -ComObject WScript.Shell",
            f'$Shortcut = $WshShell.CreateShortcut("{lnk}")',
            f'$Shortcut.TargetPath = "{_pythonw()}"',
            '$Shortcut.Arguments = "-m agent.resident.launcher"',
            f'$Shortcut.WorkingDirectory = "{_package_root()}"',
            '$Shortcut.Description = "JARVIS 常驻与终端入口"',
            icon_line,
            "$Shortcut.WindowStyle = 1",
            "$Shortcut.Save()",
        ]
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            check=False, capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"创建失败：{e}"
    if result.returncode != 0:
        return False, f"创建失败：{result.stderr.strip()[:200]}"
    return True, str(lnk)


def remove_shortcut() -> tuple[bool, str]:
    """删除桌面快捷方式（不存在也算成功）。"""
    lnk = shortcut_path()
    try:
        if lnk.exists():
            lnk.unlink()
            return True, f"已删除 {lnk}"
        return True, f"快捷方式不存在：{lnk}"
    except OSError as e:
        return False, f"删除失败：{e}"


def status_text() -> str:
    """一行状态：快捷方式是否存在 + 图标/目标信息。"""
    lnk = shortcut_path()
    lines = [f"快捷方式：{lnk}（{'存在' if lnk.exists() else '不存在'}）"]
    lines.append(f"图标：{icon_path()}（{'存在' if icon_path().exists() else '未生成'}）")
    lines.append(f"目标：{_pythonw()} -m agent.resident.launcher")
    lines.append(f"工作目录：{_package_root()}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """CLI 入口：install / uninstall / status（默认 status）。"""
    args = list(argv if argv is not None else sys.argv[1:])
    action = args[0].lower() if args else "status"
    if action == "install":
        ok, msg = create_shortcut()
        print(("✓ " if ok else "✗ ") + msg)
        return 0 if ok else 1
    if action in ("uninstall", "remove"):
        ok, msg = remove_shortcut()
        print(("✓ " if ok else "✗ ") + msg)
        return 0 if ok else 1
    if action == "status":
        print(status_text())
        return 0
    print("用法：python -m agent.resident.shortcut install|uninstall|status")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
