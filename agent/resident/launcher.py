"""桌面快捷方式的启动器：选终端 → 打开并运行 jarvis REPL。

入口（快捷方式指向这里，pythonw 运行、无控制台）：

    pythonw -m agent.resident.launcher

流程：读配置 → 探测终端 → tkinter 选择框 → 确保托盘进程在跑 → 在默认
工作目录打开终端并执行 `jarvis`。终端与托盘是双进程，关终端不影响托盘。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from agent.config.settings import load_settings
from agent.resident import logging as resident_logging
from agent.resident.shells import (
    TerminalChoice,
    build_command,
    detect_terminals,
    find_choice,
    resolve_jarvis_executable,
)

#: tkinter 无头/损坏时的兜底错误码
_EXIT_NO_TERMINAL = 2
_EXIT_LAUNCH_FAILED = 1


def main(argv: list[str] | None = None) -> int:
    """快捷方式入口：返回进程退出码（0 正常 / 1 启动失败 / 2 无终端）。"""
    del argv
    settings = load_settings()
    log = resident_logging.setup_logging(settings.resident_log_max_kb)

    choices = detect_terminals()
    if not choices:
        _error_box("没有找到可用终端（cmd / PowerShell / Git Bash 均未检测到）")
        log.error("启动器：未检测到任何终端")
        return _EXIT_NO_TERMINAL

    default_key = str(getattr(settings, "resident_default_terminal", "auto") or "auto")
    choice = pick_terminal(choices, default_key)
    if choice is None:
        log.info("启动器：用户取消了终端选择")
        return 0

    workdir = _safe_workdir(
        str(
            getattr(settings, "resident_default_workdir", "")
            or getattr(settings, "workdir", "")
            or ""
        )
    )

    # 常驻总开关关着时只开终端，不拉起托盘（零副作用）
    if bool(getattr(settings, "resident_enabled", False)):
        _ensure_resident(log)

    cmd = build_command(choice, workdir, resolve_jarvis_executable())
    kwargs: dict[str, Any] = {"cwd": workdir}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE
    try:
        # 传原始命令行字符串：Windows 上 list 参数会被 CRT 转义引号，
        # cmd.exe 不认那套规则（2026-12-02 实机）。
        subprocess.Popen(cmd, **kwargs)
    except OSError as e:
        log.error("启动终端失败：%s", e)
        _error_box(f"启动终端失败：{e}")
        return _EXIT_LAUNCH_FAILED
    log.info("启动器：已用 %s 在 %s 打开 jarvis", choice.key, workdir)
    return 0


#: HUD 配色：取自任务驾驶舱（`hud_theme.THEME_TASK`）的深渊黑 + 电光青。
_HUD = {
    "bg": "#03060a",
    "panel": "#071019",
    "accent": "#00d4ff",
    "accent_dim": "#0b4d66",
    "text": "#e6f7ff",
    "dim": "#bcd9e6",
    "selected": "#0b2a38",
}


def pick_terminal(
    choices: list[TerminalChoice], default_key: str
) -> TerminalChoice | None:
    """深色 HUD 终端选择框（参考任务驾驶舱）：无边框 + 卡片式单选。

    自绘标题栏可拖动；选中卡片的描边变电光青；回车启动 / ESC 取消。
    取消或关闭返回 None；无 tkinter 时退回默认项。
    """
    fallback = find_choice(choices, default_key)
    try:
        import tkinter as tk
    except ImportError:  # 极端环境：无 tkinter 时退化
        return fallback

    h = _HUD
    root = tk.Tk()
    root.overrideredirect(True)          # 去掉系统标题栏
    root.configure(bg=h["accent_dim"])   # 外层 1px 描边
    root.attributes("-topmost", True)

    width = 400
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    # 先给占位尺寸，构建完再按实际内容高度收缩；否则卡片区 expand
    # 会把多余空间全吐在列表下方，看着一大片空白。
    root.geometry(f"{width}x260+{(sw - width) // 2}+{max(80, sh // 3)}")

    outer = tk.Frame(root, bg=h["bg"])
    outer.pack(fill="both", expand=True, padx=1, pady=1)

    # ---- 标题栏（可拖动）----
    bar = tk.Frame(outer, bg=h["bg"], cursor="fleur")
    bar.pack(fill="x", padx=14, pady=(10, 0))
    tk.Label(bar, text="◉", bg=h["bg"], fg=h["accent"],
             font=("Consolas", 12, "bold")).pack(side="left")
    tk.Label(bar, text="JARVIS · 选择终端", bg=h["bg"], fg=h["accent"],
             font=("Microsoft YaHei UI", 11, "bold")).pack(side="left", padx=6)
    close = tk.Label(bar, text="✕", bg=h["bg"], fg=h["dim"],
                     font=("Microsoft YaHei UI", 10), cursor="hand2")
    close.pack(side="right")
    close.bind("<Button-1>", lambda _e: root.destroy())

    tk.Label(outer, text="SELECT TERMINAL", bg=h["bg"], fg=h["accent_dim"],
             font=("Consolas", 8)).pack(anchor="w", padx=16)
    tk.Frame(outer, bg=h["accent_dim"], height=1).pack(fill="x", padx=14, pady=(6, 8))

    # ---- 终端卡片 ----
    var = tk.StringVar(value=fallback.key if fallback else choices[0].key)
    entries: dict[str, dict[str, Any]] = {}
    cards = tk.Frame(outer, bg=h["bg"])
    # 固定高度、不 expand：窗口高度直接由内容撑出，不留空白
    cards.pack(fill="x", padx=14)

    def render() -> None:
        for key, entry in entries.items():
            active = var.get() == key
            bg = h["selected"] if active else h["panel"]
            entry["card"].configure(
                bg=bg, highlightbackground=h["accent"] if active else h["accent_dim"]
            )
            entry["inner"].configure(bg=bg)
            entry["dot"].configure(
                bg=bg, text="●" if active else "○",
                fg=h["accent"] if active else h["dim"],
            )
            entry["name"].configure(bg=bg, fg=h["text"] if active else h["dim"])

    for choice in choices:
        card = tk.Frame(cards, bg=h["panel"], highlightbackground=h["accent_dim"],
                        highlightthickness=1, cursor="hand2")
        card.pack(fill="x", pady=3)
        inner = tk.Frame(card, bg=h["panel"])
        inner.pack(fill="x", padx=10, pady=5)
        dot = tk.Label(inner, text="○", bg=h["panel"], fg=h["dim"],
                       font=("Consolas", 12))
        dot.pack(side="left")
        name = tk.Label(inner, text=choice.label, bg=h["panel"], fg=h["dim"],
                        font=("Microsoft YaHei UI", 10))
        name.pack(side="left", padx=6)
        tag = tk.Label(inner, text=choice.key.upper(), bg=h["panel"],
                       fg=h["accent_dim"], font=("Consolas", 8))
        tag.pack(side="right")
        entries[choice.key] = {"card": card, "inner": inner, "dot": dot, "name": name}
        for widget in (card, inner, dot, name, tag):
            widget.bind(
                "<Button-1>", lambda _e, k=choice.key: (var.set(k), render())
            )
    render()

    picked: dict[str, str | None] = {"key": None}

    def _ok() -> None:
        picked["key"] = var.get()
        root.destroy()

    # ---- 底部按钮 ----
    foot = tk.Frame(outer, bg=h["bg"])
    foot.pack(fill="x", padx=14, pady=10)
    ok_btn = tk.Label(foot, text="启 动", bg=h["accent_dim"], fg=h["text"],
                      font=("Microsoft YaHei UI", 10, "bold"), width=10,
                      pady=5, cursor="hand2")
    ok_btn.pack(side="right")
    ok_btn.bind("<Button-1>", lambda _e: _ok())
    ok_btn.bind("<Enter>", lambda _e: ok_btn.configure(bg=h["accent"], fg=h["bg"]))
    ok_btn.bind("<Leave>", lambda _e: ok_btn.configure(bg=h["accent_dim"], fg=h["text"]))
    cancel = tk.Label(foot, text="取 消", bg=h["panel"], fg=h["dim"],
                      font=("Microsoft YaHei UI", 10), width=8, pady=5, cursor="hand2")
    cancel.pack(side="right", padx=(0, 10))
    cancel.bind("<Button-1>", lambda _e: root.destroy())
    cancel.bind("<Enter>", lambda _e: cancel.configure(bg=h["accent_dim"], fg=h["text"]))
    cancel.bind("<Leave>", lambda _e: cancel.configure(bg=h["panel"], fg=h["dim"]))

    # ---- 拖动 ----
    drag = {"x": 0, "y": 0}

    def _press(event: Any) -> None:
        drag["x"], drag["y"] = event.x_root, event.y_root

    def _move(event: Any) -> None:
        dx = event.x_root - drag["x"]
        dy = event.y_root - drag["y"]
        root.geometry(f"+{root.winfo_x() + dx}+{root.winfo_y() + dy}")
        drag["x"], drag["y"] = event.x_root, event.y_root

    bar.bind("<Button-1>", _press)
    bar.bind("<B1-Motion>", _move)
    root.bind("<Return>", lambda _e: _ok())
    root.bind("<Escape>", lambda _e: root.destroy())

    # 按实际内容高度收缩窗口（宽度不变），并重新居中偏上
    root.update_idletasks()
    height = outer.winfo_reqheight() + 2  # 含 1px 描边
    root.geometry(
        f"{width}x{height}+{(sw - width) // 2}+{max(60, (sh - height) // 3)}"
    )
    root.mainloop()

    if picked["key"] is None:
        return None
    return next((c for c in choices if c.key == picked["key"]), None)


def _safe_workdir(raw: str) -> str:
    """校验工作目录：存在就用，否则回退用户主目录。"""
    if raw:
        path = Path(raw).expanduser()
        if path.is_dir():
            return str(path)
    return str(Path.home())


def _package_root() -> str:
    """源码根（有 pyproject.toml）或用户主目录（pip 安装版）。"""
    root = Path(__file__).resolve().parents[2]
    if (root / "pyproject.toml").is_file():
        return str(root)
    return str(Path.home())


def _ensure_resident(log: Any) -> None:
    """托盘没在跑就静默拉起（pythonw 无控制台；单实例守卫兜底）。"""
    from agent.resident import single_instance

    if single_instance.is_running():
        return
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    exe = str(pythonw) if pythonw.is_file() else sys.executable
    kwargs: dict[str, Any] = {"cwd": _package_root()}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        subprocess.Popen([exe, "-m", "agent.resident"], **kwargs)
        log.info("启动器：已拉起托盘进程（%s）", exe)
    except OSError as e:
        log.warning("启动器：拉起托盘进程失败：%s", e)


def _error_box(message: str) -> None:
    """尽力弹一个错误框；tkinter 不可用或 pythonw 下静默失败。"""
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("JARVIS", message)
        root.destroy()
    except Exception:  # noqa: BLE001 - 错误提示失败不能再炸一次
        print(message)


if __name__ == "__main__":
    raise SystemExit(main())
