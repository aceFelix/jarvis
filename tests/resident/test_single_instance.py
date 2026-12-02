"""常驻单实例守卫的单元测试：抢锁 / 占用拒绝 / 过期接管 / 幂等。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import os
import time

from agent.resident import single_instance as si


def _write(lock, pid: int, ts: float) -> None:
    lock.write_text(f"{pid},{ts}", encoding="utf-8")


def test_acquire_creates_lock_and_release_removes_it(tmp_path):
    lock = tmp_path / "resident.lock"
    ok, info = si.acquire(lock)
    try:
        assert ok, info
        assert lock.exists()
        content = lock.read_text(encoding="utf-8")
        assert content.startswith(f"{os.getpid()},")
    finally:
        si.release()
    assert not lock.exists()


def test_live_other_instance_blocks(tmp_path):
    lock = tmp_path / "resident.lock"
    # 另一个"存活"的 PID：时间戳是现在，未过 TTL
    _write(lock, 999999, time.time())
    try:
        ok, info = si.acquire(lock)
        assert not ok
        assert "999999" in info
    finally:
        si.release()
        lock.unlink(missing_ok=True)


def test_expired_lock_is_taken_over(tmp_path):
    lock = tmp_path / "resident.lock"
    # 时间戳早于 TTL（持锁进程已崩溃）→ 可接管
    _write(lock, 999999, time.time() - si.LOCK_TTL_SEC - 5)
    ok, info = si.acquire(lock)
    si.release()
    assert ok, info


def test_same_pid_acquire_is_idempotent(tmp_path):
    lock = tmp_path / "resident.lock"
    _write(lock, os.getpid(), time.time())
    ok, info = si.acquire(lock)
    si.release()
    assert ok, info


def test_corrupted_lock_is_ignored(tmp_path):
    lock = tmp_path / "resident.lock"
    lock.write_text("not-a-pid", encoding="utf-8")
    ok, info = si.acquire(lock)
    si.release()
    assert ok, info


def test_release_without_acquire_is_safe(tmp_path):
    # 未持锁时 release 不应抛异常（退出路径可能被重复调用）
    si.release()
    lock = tmp_path / "never.lock"
    assert not lock.exists()


def test_is_running_reads_active_lock(tmp_path):
    lock = tmp_path / "resident.lock"
    _write(lock, 12345, time.time())
    assert si.is_running(lock) is True


def test_is_running_expired_lock(tmp_path):
    lock = tmp_path / "resident.lock"
    _write(lock, 12345, time.time() - si.LOCK_TTL_SEC - 5)
    assert si.is_running(lock) is False


def test_is_running_missing_lock(tmp_path):
    assert si.is_running(tmp_path / "nope.lock") is False
