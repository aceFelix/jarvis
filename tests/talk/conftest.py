"""tests/talk 共享 fixture。

实时语音相关测试文件（test_realtime_observability /
test_realtime_response_lifecycle）共用同一套环境准备，集中在此避免重复定义。

@author aceFelix
"""

from __future__ import annotations

import pytest

from agent.talk import realtime_events as ev
from tests.talk._fakes import FakeDiag


@pytest.fixture()
def fake_diag(monkeypatch) -> FakeDiag:
    """把 realtime_events 里的 diag 模块换成替身（测试不得落真实日志）。"""
    stub = FakeDiag()
    monkeypatch.setattr(ev, "diag", stub)
    return stub


@pytest.fixture()
def _stub_tools():
    """兼容旧用例：全量工具装配已移除，无需再替换 build_all_tools。"""
