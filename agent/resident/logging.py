"""常驻进程的文件日志。

为什么必须有
------------
生产形态用 `pythonw -m agent.resident` 启动，**没有控制台**：print/stderr 全部
不可见，异常一旦只打到 stderr 就等于消失。所有日志统一落
``~/.jarvis/logs/resident.log``，出现问题时用户只需贴这一个文件。

轮转策略刻意简单：超过 ``[resident] log_max_kb`` 就把当前文件改名为 ``.1``
（只保留一份备份）。常驻日志是排障工具不是审计流水，不需要按日归档。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

#: 日志文件路径（与单实例锁、语音锁同在 ~/.jarvis 下）
_LOG_NAME = "resident.log"


def default_log_path() -> Path:
    """默认日志路径：``~/.jarvis/logs/resident.log``。"""
    return Path.home() / ".jarvis" / "logs" / _LOG_NAME


def _rotate_if_needed(path: Path, max_kb: int) -> None:
    """超过阈值就轮转一份 ``.1`` 备份（任何 IO 异常静默跳过，不拦启动）。"""
    try:
        if max_kb > 0 and path.exists() and path.stat().st_size > max_kb * 1024:
            backup = path.with_name(path.name + ".1")
            if backup.exists():
                backup.unlink()
            path.replace(backup)
    except OSError:
        pass


def setup_logging(max_kb: int = 512, path: Path | None = None) -> logging.Logger:
    """初始化常驻进程日志：文件 + （有控制台时的）stderr 双写。

    Args:
        max_kb: 轮转阈值（KB），来自 ``[resident] log_max_kb``。
        path: 日志文件路径；None 用默认路径（测试可注入临时目录）。

    Returns:
        名为 ``jarvis.resident`` 的 Logger。
    """
    log_path = path or default_log_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    _rotate_if_needed(log_path, max_kb)

    logger = logging.getLogger("jarvis.resident")
    logger.setLevel(logging.INFO)
    # 重复调用（测试/热重载）不叠加 handler
    if logger.handlers:
        return logger

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")

    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    # pythonw 下 sys.stderr 可能是 None；有控制台时顺带打到屏幕，开发期免开文件
    if sys.stderr is not None:
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        logger.addHandler(sh)

    return logger
