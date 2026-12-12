"""桌面快捷方式（.lnk）的创建 / 删除 / 状态查询。

入口：

    python -m agent.resident.shortcut install|uninstall|status

快捷方式指向 ``pythonw.exe -m agent.resident.launcher``（无控制台），图标由
PIL 画成横幅 SVG 同款静态反应炉（三环 dasharray 段型 + 倒三角核心），
缓存到 ``~/.jarvis/jarvis.ico``。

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
    """画横幅 SVG 环系的静态同款图标：三环递进 + 品红在左 + 无外虚线圈。

    与 assets/jarvis-reactor-header.svg 完全同源：A 宽环 / B 中环 / 内环的
    段型（dasharray）、配色、透明度按 SVG 等比静态映射，比例 k=0.80/120。
    4096 超采样 → 256 输出，保证 16px 帧缩放后仍可辨认。

    @author aceFelix
    @since 2026-12-02
    @updated 2026-12-12  # 环系改为横幅 SVG 的等比静态映射（dasharray 同源）
    """
    import math

    from PIL import Image, ImageDraw, ImageFilter

    size = 256
    s = 4
    px = size * s
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    c = px / 2
    # SVG→图标比例：A 环外缘（r112+宽8=120）映射到 1.0c 撑满画布。
    # 圆形内切方形时面积只有约 78.5%，已到圆形外观的上限
    k = 1.0 / 120

    def box(r: float) -> list[float]:
        return [c - r, c - r, c + r, c + r]

    def dash_segments(dasharray: list[float]) -> list[tuple[float, float]]:
        """把 pathLength=360 的 dasharray 换算成 (起角, 终角) 弧段。"""
        segs: list[tuple[float, float]] = []
        pos, on = 0.0, True
        for dd in dasharray:
            if on and dd > 0:
                segs.append((pos, pos + dd))
            pos += dd
            on = not on
        return segs

    d = ImageDraw.Draw(img, "RGBA")

    def ring(outer: float, width: float, color, segs) -> None:
        """画环段：outer 为外缘半径（c 比例），线宽向内。"""
        w = max(1, int(width * c))
        for a0, a1 in segs:
            if a1 > a0:
                d.arc(box(c * outer), start=a0, end=a1, fill=color, width=w)

    # 底：深海军蓝圆（与 A 环外缘齐平，图标撑满画布不留深色外环）
    d.ellipse(box(c * 1.0), fill=(10, 24, 48, 255))

    # A 环（SVG r=112 宽16）：暗底 + 青段 + 亮青高亮 + 品红（左半边）
    # 配色与 gen 同源：SVG 有辉光滤镜叠加，PIL 里 alpha 拉满、色值偏亮一档
    a_outer, a_w = 120 * k, 16 * k
    ring(a_outer, a_w, (13, 60, 92, 160), [(0, 360)])
    ring(a_outer, a_w, (0, 213, 245, 248),
         dash_segments([38, 7, 20, 7, 55, 7, 16, 7, 70, 7, 30, 7, 42, 7, 33, 7]))
    ring(a_outer, a_w, (168, 244, 255, 255), [(45, 83), (288, 310)])
    ring(a_outer, a_w, (255, 72, 126, 235), [(135, 255), (265, 285)])

    # 细整圆结构线（SVG r=99 / r=86）
    ring(99 * k, 1.5 * k, (23, 100, 142, 210), [(0, 360)])
    ring(86 * k, 1.0 * k, (23, 100, 142, 150), [(0, 360)])

    # B 环（SVG r=76 宽9）：暗底 + 青碎段
    b_outer, b_w = 80.5 * k, 9 * k
    ring(b_outer, b_w, (13, 60, 92, 175), [(0, 360)])
    ring(b_outer, b_w, (80, 226, 250, 242),
         dash_segments([26, 9, 48, 9, 14, 9, 60, 9, 36, 9, 22, 9, 52, 9, 30, 9]))

    # 内刻度密齿（SVG r=58 宽7，dash 1.5/3.5 → 72 齿）
    ring(61.5 * k, 7 * k, (41, 140, 186, 215), dash_segments([1.5, 3.5] * 72))

    # 内环（SVG r=47 宽8）：暗底 + 青段
    n_outer, n_w = 51 * k, 8 * k
    ring(n_outer, n_w, (12, 56, 84, 185), [(0, 360)])
    ring(n_outer, n_w, (30, 200, 240, 248),
         dash_segments([40, 8, 18, 8, 58, 8, 26, 8, 34, 8, 48, 8, 22, 8, 50, 8]))

    # 核心辉光（SVG r=44 radialGradient → 模糊垫底）
    glow_r = 44 * k * c
    glow = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(box(glow_r * 0.78), fill=(120, 235, 255, 235))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(glow_r * 0.30)))
    d = ImageDraw.Draw(img, "RGBA")

    # 倒三角核心（SVG 外描边 r=30 宽3.5；内实心 r=13 上下渐变）
    def tri(r: float) -> list[tuple[float, float]]:
        return [(c, c + r),
                (c + r * math.cos(math.radians(30)), c - r * math.sin(math.radians(30))),
                (c - r * math.cos(math.radians(30)), c - r * math.sin(math.radians(30)))]

    r_edge = 30 * k * c
    d.line(tri(r_edge) + [tri(r_edge)[0]], fill=(238, 252, 255, 255),
           width=max(1, int(3.5 * k * c)), joint="curve")
    # 内实心：上亮下深垂直渐变（提亮版 #9df2ff → #00b4e6），mask 裁出三角形
    verts = tri(13 * k * c)
    xs = [p[0] for p in verts]
    ys = [p[1] for p in verts]
    x0, y0 = int(min(xs)) - 2, int(min(ys)) - 2
    w_box = int(max(xs) - min(xs)) + 4
    h_box = int(max(ys) - min(ys)) + 4
    grad = Image.new("RGBA", (w_box, h_box), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for yy in range(h_box):
        t = yy / max(1, h_box - 1)
        gd.line([(0, yy), (w_box, yy)],
                fill=tuple(int(a + (b - a) * t) for a, b in
                           zip((180, 246, 255, 255), (20, 196, 244, 255))))
    mask = Image.new("L", (w_box, h_box), 0)
    ImageDraw.Draw(mask).polygon([(p[0] - x0, p[1] - y0) for p in verts], fill=255)
    img.paste(grad, (x0, y0), mask)

    return img.resize((size, size), Image.LANCZOS)


def ensure_icon(force: bool = False) -> Path | None:
    """确保图标文件存在；``force=True`` 时重绘并覆盖旧缓存。

    托盘与桌面快捷方式必须共用同一份反应炉图标：只判断文件存在会让旧版本
    生成的图标永久留在 ``~/.jarvis/jarvis.ico``，升级后托盘仍显示旧图。

    @param force: True 表示忽略已有文件并重新生成
    @return 图标路径；PIL 缺失或生成失败时返回 None
    """
    ico = icon_path()
    if ico.is_file() and not force:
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
