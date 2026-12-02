"""常驻进程单实例守卫。

为什么不用 `os.kill(pid, 0)` 探活
--------------------------------
Windows 上该调用对已死进程同样可能成功（只要句柄可打开），检活不可靠。
沿用 `agent/audio/mic_lock.py` 已验证的方案：锁文件写 ``PID,时间戳``，
持锁进程每 30 秒心跳续约；时间戳超过 60 秒未更新即视为进程已崩溃，可接管。

与语音锁的区别：语音锁管「麦克风独占」，本锁管「常驻进程唯一」——
两把锁互不替代，常驻进程同时持有本锁，语音会话期间再叠加语音锁。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

#: 锁过期秒数（心跳中断超过此时长视为持锁进程已崩溃）
LOCK_TTL_SEC = 60.0
#: 心跳续约间隔，须明显小于 LOCK_TTL_SEC
HEARTBEAT_SEC = 30.0

# 心跳线程状态（模块级单例：同一进程只会持有一把常驻锁）
_heartbeat_thread: threading.Thread | None = None
_heartbeat_stop: threading.Event | None = None
_held_path: Path | None = None


def default_lock_path() -> Path:
    """默认锁文件路径：``~/.jarvis/resident.lock``。"""
    return Path.home() / ".jarvis" / "resident.lock"


def _write_lock(path: Path) -> None:
    """写入/续约锁文件：当前 PID + 最新时间戳。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{os.getpid()},{time.time()}", encoding="utf-8")


def _heartbeat_loop(path: Path, stop: threading.Event) -> None:
    """心跳线程：定期续约时间戳，直到 ``release()`` 通知停止。"""
    while not stop.wait(HEARTBEAT_SEC):
        try:
            _write_lock(path)
        except OSError:
            pass  # 续约失败不致命，下个周期重试；最坏情况锁过期被接管


def acquire(path: Path | None = None) -> tuple[bool, str]:
    """尝试获取常驻单实例锁，成功后启动心跳线程保活。

    Args:
        path: 锁文件路径；None 用 ``default_lock_path()``（测试可注入临时目录）。

    Returns:
        ``(success, info)``。success=False 时 info 说明占用者或失败原因；
        锁文件本身异常时放行（info 说明异常），不让 IO 问题拦住启动。
    """
    global _heartbeat_thread, _heartbeat_stop, _held_path

    lock_path = path or default_lock_path()
    try:
        if lock_path.exists():
            try:
                pid_str, ts_str = lock_path.read_text(encoding="utf-8").strip().split(",", 1)
                pid = int(pid_str)
                ts = float(ts_str)
                # 同进程重复获取视为成功（幂等），不误报"已有实例"
                if pid == os.getpid():
                    return True, ""
                if time.time() - ts < LOCK_TTL_SEC:
                    return False, f"已有常驻实例在运行（PID {pid}）"
            except (ValueError, OSError):
                pass  # 文件损坏 → 视为失效锁，覆盖

        _write_lock(lock_path)
        _heartbeat_stop = threading.Event()
        _heartbeat_thread = threading.Thread(
            target=_heartbeat_loop,
            args=(lock_path, _heartbeat_stop),
            name="resident-lock-heartbeat",
            daemon=True,
        )
        _heartbeat_thread.start()
        _held_path = lock_path
        return True, ""
    except OSError as e:
        return True, f"锁文件异常但放行: {e}"


def is_running(path: Path | None = None) -> bool:
    """只读检查：锁存在且时间戳未过期 → 视为已有常驻实例在运行。

    供启动器判断“要不要拉起托盘进程”；不抢锁、不写文件，读失败一律
    当作没在跑（拉起一个新实例时，真正的 acquire 会兜底）。
    """
    lock_path = path or default_lock_path()
    try:
        pid_str, ts_str = lock_path.read_text(encoding="utf-8").strip().split(",", 1)
        int(pid_str)  # 格式校验：非法内容当作无锁
        return time.time() - float(ts_str) < LOCK_TTL_SEC
    except (OSError, ValueError):
        return False


def release() -> None:
    """释放单实例锁：停心跳、删锁文件。进程退出路径必须调用（幂等）。"""
    global _heartbeat_thread, _heartbeat_stop, _held_path

    try:
        if _heartbeat_stop is not None:
            _heartbeat_stop.set()
        _heartbeat_thread = None
        _heartbeat_stop = None
        path = _held_path or default_lock_path()
        if path.exists():
            path.unlink()
    except OSError:
        pass
    finally:
        _held_path = None
