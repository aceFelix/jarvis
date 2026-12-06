"""版本更新命令处理器（/update）。

流程：检查最新版 → 询问是否升级 → 下载（带百分比）→ 启动安装器并自动退出，
安装器等待本进程退出后完成安装。启动时若缓存里有新版本，也会先询问一次。

@author aceFelix
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent.commands.router import CommandContext


def _confirm_upgrade(ui, latest: str, cur: str) -> bool:
    """询问是否升级；用户取消返回 False。"""
    from agent.ui.terminal_picker import pick_from_list

    choice = pick_from_list(
        [
            ("yes", f"立即升级到 {latest}", "下载安装包，退出后自动安装"),
            ("no", "稍后再说", "保留当前版本"),
        ],
        title=f"发现新版本 {latest}（当前 {cur}），是否现在升级？",
        current="yes",
    )
    return choice == "yes"


def _progress_printer(ui):
    """下载进度回调：只在跨过 25% 档位时打印一行，避免刷屏。"""
    state = {"bucket": -1}

    def _cb(done: int, total: int) -> None:
        if total > 0:
            pct = min(100, int(done * 100 / total))
            bucket = pct // 25
            if bucket != state["bucket"]:
                state["bucket"] = bucket
                ui.info(f"下载安装包… {pct}%")
        else:
            bucket = min(3, done // (4 << 20))
            if bucket != state["bucket"]:
                state["bucket"] = bucket
                ui.info(f"下载安装包… {done // (1 << 20)} MB")

    return _cb


def _do_upgrade(ctx: "CommandContext", latest: str) -> bool:
    """下载并安排升级；安装器渠道成功时设置 ctx.should_exit。

    @return True 表示已安排升级且 jarvis 需要退出
    """
    from agent import update as update_mod

    ui = ctx.ui
    ui.info("正在下载升级安装包（约 12–13MB）…")
    ok, output = update_mod.run_upgrade(on_progress=_progress_printer(ui))
    if not ok:
        ui.error(output.splitlines()[-1] if output else "升级失败")
        cmd = update_mod.upgrade_command()
        if cmd:
            ui.info("可手动执行：" + " ".join(cmd))
        elif update_mod.detect_installer() == "installer":
            ui.info(
                "也可到 https://gitcode.com/acefelix/jarvis/releases 手动下载安装。"
            )
        return False

    if update_mod.detect_installer() != "installer":
        ui.info("升级完成，请重启 jarvis 生效。")
        return False

    ui.info(output)
    ui.info("jarvis 即将自动退出并开始安装；安装器会显示进度窗口（安装很快，可能一闪而过）。")
    time.sleep(1.5)  # 留时间给用户看清提示
    ctx.should_exit = True
    return True


def prompt_startup_update(ctx: "CommandContext") -> bool:
    """启动时用 24h 缓存询问一次升级；返回 True 表示已安排升级需退出。"""
    from agent import update as update_mod

    latest = update_mod.cached_latest()
    if not latest:
        return False
    cur = update_mod.current_version()
    if not update_mod.is_newer(latest, cur):
        return False
    if not _confirm_upgrade(ctx.ui, latest, cur):
        return False
    return _do_upgrade(ctx, latest)


def handle_update(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /update：检查、确认、下载并安排升级（安装器渠道自动退出）。

    @param ctx: REPL 共享状态（用到 ui / should_exit）
    @param stripped: 原始输入（本命令无参数）
    @return True 表示命令已处理
    """
    from agent import update as update_mod

    ui = ctx.ui
    cur = update_mod.current_version()
    latest = update_mod.latest_version()
    if not latest:
        ui.info(f"当前版本 {cur}；无法连接 PyPI / GitCode 检查更新（离线或网络受限）。")
        return True

    if not update_mod.is_newer(latest, cur):
        ui.info(f"当前已是最新版本 {cur}。")
        return True

    if not _confirm_upgrade(ui, latest, cur):
        ui.info("已取消；稍后可再执行 /update。")
        return True

    _do_upgrade(ctx, latest)
    return True
