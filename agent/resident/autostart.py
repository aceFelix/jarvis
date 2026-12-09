"""Windows 开机自启：不依赖桌面快捷方式，登录后直接拉起常驻托盘。

实现方式：写当前用户注册表 ``HKCU\\...\\Run``，值为
``"<pythonw.exe>" -m agent.resident``。只改当前用户、可随时撤销，
不需要管理员权限，也不生成桌面 .lnk。

入口：

    jarvis --install-autostart
    jarvis --uninstall-autostart
    jarvis --autostart-status
    python -m agent.resident.autostart install|uninstall|status

@author aceFelix
@since 2026-12-09
"""

from __future__ import annotations

import sys
from pathlib import Path

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_VALUE_NAME = "JarvisResident"


def _winreg():
    """延迟导入 winreg，保证非 Windows 上模块可导入。"""
    import winreg

    return winreg


def _pythonw() -> str:
    """优先 pythonw（无控制台），不存在时退回当前解释器。"""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return str(pythonw) if pythonw.is_file() else sys.executable


def build_command() -> str:
    """注册表 Run 值：启动常驻托盘，不经过 launcher 或快捷方式。"""
    return f'"{_pythonw()}" -m agent.resident'


def _open_run_key(winreg, access: int):
    """打开当前用户 Run 键（不存在时由调用方决定是否创建）。"""
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, access)


def install() -> tuple[bool, str]:
    """启用开机自启；幂等覆盖同名值。"""
    if sys.platform != "win32":
        return False, "当前系统不支持（仅 Windows）"
    command = build_command()
    try:
        winreg = _winreg()
        key = winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE
        )
        try:
            winreg.SetValueEx(key, _VALUE_NAME, 0, winreg.REG_SZ, command)
        finally:
            winreg.CloseKey(key)
        return True, f"已开启开机自启：{command}"
    except OSError as exc:
        return False, f"开启开机自启失败：{exc}"


def uninstall() -> tuple[bool, str]:
    """关闭开机自启；值不存在也算成功。"""
    if sys.platform != "win32":
        return False, "当前系统不支持（仅 Windows）"
    try:
        winreg = _winreg()
        key = _open_run_key(winreg, winreg.KEY_SET_VALUE)
        try:
            winreg.DeleteValue(key, _VALUE_NAME)
        except FileNotFoundError:
            return True, "开机自启本来就没有开启"
        finally:
            winreg.CloseKey(key)
        return True, "已关闭开机自启"
    except OSError as exc:
        return False, f"关闭开机自启失败：{exc}"


def status() -> tuple[bool, str]:
    """返回 ``(是否已开启, 当前命令或错误信息)``。"""
    if sys.platform != "win32":
        return False, "当前系统不支持（仅 Windows）"
    try:
        winreg = _winreg()
        key = _open_run_key(winreg, winreg.KEY_READ)
        try:
            value, _ = winreg.QueryValueEx(key, _VALUE_NAME)
        except FileNotFoundError:
            return False, "未开启"
        finally:
            winreg.CloseKey(key)
        return True, str(value)
    except OSError as exc:
        return False, f"读取注册表失败：{exc}"


def status_text() -> str:
    """给终端/托盘看的一行状态。"""
    enabled, detail = status()
    if enabled:
        return f"开机自启：已开启\n命令：{detail}"
    return f"开机自启：未开启（{detail}）"


def main(argv: list[str] | None = None) -> int:
    """CLI：install / uninstall / status（默认 status）。"""
    args = list(argv if argv is not None else sys.argv[1:])
    action = args[0].lower() if args else "status"
    if action == "install":
        ok, msg = install()
    elif action in ("uninstall", "remove"):
        ok, msg = uninstall()
    elif action == "status":
        print(status_text())
        return 0
    else:
        print("用法：python -m agent.resident.autostart install|uninstall|status")
        return 2
    print(("✓ " if ok else "✗ ") + msg)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
