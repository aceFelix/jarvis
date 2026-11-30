"""协作驾驶舱视图模型测试（不创建 Tk）。@author aceFelix @since 2026-11-29"""

from __future__ import annotations

from agent.talk.collab_store import SessionEvent
from agent.ui.cockpit_collab import CollabViewModel


def _task() -> dict:
    return {
        "type": "task",
        "source": "jarvis",
        "seq": 1,
        "ts": 100.0,
        "task_id": "t1",
        "payload": {"state": "submitted", "task": "查看当前目录"},
    }


def test_task_tool_result_flow() -> None:
    vm = CollabViewModel()
    vm.feed(_task())
    vm.feed({"type": "tool_start", "source": "jarvis", "seq": 2, "ts": 101.0,
             "task_id": "t1", "payload": {"tool": "Bash", "tool_id": "c1", "args_preview": "ls"}})
    vm.feed({"type": "tool_end", "source": "jarvis", "seq": 3, "ts": 101.449,
             "task_id": "t1", "payload": {"tool_id": "c1", "status": "ok", "duration_ms": 449}})
    vm.feed({"type": "artifact", "source": "jarvis", "seq": 4, "ts": 103.6,
             "task_id": "t1", "payload": {"state": "completed", "summary": "4 个文件夹、2 个文件"}})

    snap = vm.snapshot()
    assert snap["task_id"] == "t1"
    assert snap["state"] == "completed"
    assert snap["metrics"]["tool_ms"] == 449
    assert snap["result_summary"].startswith("4 个文件夹")
    assert [row["name"] for row in snap["tools"]] == ["Bash"]
    assert any(row["type"] == "tool_end" for row in snap["timeline"])


def test_permission_pending_and_deny() -> None:
    vm = CollabViewModel()
    vm.feed(_task())
    vm.feed({"type": "permission_request", "source": "jarvis", "seq": 2, "ts": 100.0,
             "task_id": "t1",
             "payload": {"request_id": "r1", "action": "修改 profile.py", "scope": "agent/", "risk": "ask", "ttl_s": 60}})
    snap = vm.snapshot()
    assert snap["permission"]["action"] == "修改 profile.py"
    assert snap["permission"]["ttl"] > 0

    vm.feed({"type": "permission_response", "source": "friday", "seq": 3, "ts": 101.0,
             "task_id": "t1", "payload": {"request_id": "r1", "allow": False, "reason": "用户拒绝"}})
    snap = vm.snapshot()
    assert snap["permission"] is None
    assert snap["permission_history"][-1]["allow"] is False


def test_secret_is_redacted() -> None:
    vm = CollabViewModel()
    vm.feed(_task())
    vm.feed({"type": "progress", "source": "jarvis", "seq": 2, "ts": 101.0,
             "task_id": "t1", "payload": {"state": "sk-abcdefghijklmnop"}})
    snap = vm.snapshot()
    assert "sk-abcdefghijklmnop" not in str(snap)
    assert "sk-***" in str(snap)


def test_session_event_duck_typed_and_agents() -> None:
    vm = CollabViewModel()
    vm.feed(SessionEvent(seq=1, ts=100.0, task_id="t1", source="jarvis",
                         type="task", payload={"state": "submitted", "task": "demo"}))
    vm.feed_agents([
        {"agent_id": "a1", "role": "explorer", "status": "running", "elapsed_ms": 12},
        {"agent_id": "a2", "role": "coder", "status": "done", "elapsed_ms": 30},
    ])
    snap = vm.snapshot()
    assert len(snap["children"]) == 2
    assert snap["metrics"]["l2"] == 2
