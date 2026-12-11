"""桌面快捷方式（.lnk）的创建 / 删除 / 状态查询。

入口：

    python -m agent.resident.shortcut install|uninstall|status

快捷方式指向 ``pythonw.exe -m agent.resident.launcher``（无控制台），图标由
PIL 画成海报风反应炉（分段弧环 + 三角核心）并缓存到 ``~/.jarvis/jarvis.ico``。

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
    """画海报风反应炉图标：深蓝圆底 + 分段弧环 + 三角核心（与横幅 SVG 同族）。

    构图与 assets/jarvis-reactor-header.svg / 安装器 jarvis.ico 同一套设计语言：
    青色分段机械弧环 + 品红弧段/对角刻度 + 白描边三角核心 + 辉光。
    4096 超采样 → 256 输出，保证 16px 帧缩放后仍可辨认。

    @author aceFelix
    @since 2026-12-02
    @updated 2026-12-11  # 图标重设计为海报反应炉风格（分段环 + 三角核心）
    """
    import math

    from PIL import Image, ImageDraw, ImageFilter

    size = 256
    s = 4
    px = size * s
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = px / 2

    def box(r: float) -> list[float]:
        return [c - r, c - r, c + r, c + r]

    def arcs(draw: ImageDraw.ImageDraw, radius: float, width: float,
             color, segments: list[tuple[float, float]]) -> None:
        """按 (起角, 终角) 度数画弧段（0°=3 点钟，顺时针）。"""
        w = max(1, int(width))
        for a0, a1 in segments:
            draw.arc(box(radius), start=a0, end=a1, fill=color, width=w)

    # 底：深海军蓝圆 + 外沿细环
    d.ellipse(box(c * 0.94), fill=(10, 24, 48, 255))
    d.ellipse(box(c * 0.94), outline=(22, 74, 104, 255), width=max(1, int(0.016 * c)))

    # 核心辉光垫底
    glow = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(box(c * 0.30), fill=(53, 216, 255, 200))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(c * 0.10)))

    # 外圈分段机械环（青）+ 品红弧段
    arcs(d, c * 0.70, 0.062 * c, (53, 216, 255, 255),
         [(95, 170), (185, 215), (238, 330), (345, 68)])
    arcs(d, c * 0.70, 0.062 * c, (255, 45, 111, 255), [(300, 342)])

    # 内圈：细整环 + 亮弧段
    d.ellipse(box(c * 0.50), outline=(31, 106, 146, 255), width=max(1, int(0.018 * c)))
    arcs(d, c * 0.50, 0.030 * c, (141, 238, 255, 255), [(10, 80), (150, 205), (250, 330)])

    # 刻度环：细密齿
    n = 48
    for i in range(n):
        a = math.radians(i * 360 / n)
        r0, r1 = c * 0.585, c * 0.615
        d.line([c + r0 * math.cos(a), c + r0 * math.sin(a),
                c + r1 * math.cos(a), c + r1 * math.sin(a)],
               fill=(53, 216, 255, 150), width=max(1, int(0.006 * c)))

    # 品红四角刻度（45° 对角）
    for ang in (45, 135, 225, 315):
        d.arc(box(c * 0.94), start=ang - 3, end=ang + 3,
              fill=(255, 45, 111, 255), width=max(1, int(0.016 * c)))

    # 三角核心：白描边 + 内实心
    def tri(r: float) -> list[tuple[float, float]]:
        return [(c, c - r),
                (c + r * math.cos(math.radians(30)), c + r * math.sin(math.radians(30))),
                (c - r * math.cos(math.radians(30)), c + r * math.sin(math.radians(30)))]

    d.line(tri(c * 0.235) + [tri(c * 0.235)[0]], fill=(234, 250, 255, 255),
           width=max(1, int(0.026 * c)), joint="curve")
    d.polygon(tri(c * 0.105), fill=(138, 230, 255, 255))

    return img.resize((size, size), Image.LANCZOS)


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
