"""S2 事件流测试。@author aceFelix @since 2026-11-29"""

from __future__ import annotations

from agent.talk.collab_store import SessionEventStore


def test_append_seq_and_immutable_snapshot() -> None:
    store = SessionEventStore()
    first = store.append(source="user", type="transcript", payload={"text": "你好"})
    second = store.append(source="jarvis", type="progress", payload={"state": "working"}, task_id="t1")

    assert first.seq == 1 and second.seq == 2
    snapshot = store.snapshot(limit=10)
    assert [e.seq for e in snapshot] == [1, 2]
    snapshot.clear()  # 调用方清副本不能影响内部
    assert len(store.snapshot(limit=10)) == 2


def test_filter_by_task_and_visibility() -> None:
    store = SessionEventStore()
    store.append(source="jarvis", type="task", task_id="t1", visibility="worker")
    store.append(source="friday", type="transcript", task_id="t1", visibility="voice")
    store.append(source="system", type="artifact", task_id="t2")

    assert [e.seq for e in store.events(task_id="t1")] == [1, 2]
    assert [e.seq for e in store.events(task_id="t1", visibility="voice")] == [2]
    assert [e.seq for e in store.events(after_seq=2)] == [3]


def test_invalid_visibility_rejected() -> None:
    store = SessionEventStore()
    try:
        store.append(source="x", type="y", visibility="nobody")
    except ValueError as exc:
        assert "visibility" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected ValueError")
