"""L2 子 Agent 预算门测试。@author aceFelix @since 2026-11-29"""

from __future__ import annotations

import pytest

from agent.core.context import ToolContext
from agent.tools.collaboration.subagent_tool import SubagentTool


@pytest.mark.asyncio
async def test_batch_over_budget_rejected_before_spawn() -> None:
    tool = SubagentTool(provider=object())
    ctx = ToolContext(workdir=".", messages=[], extra={"max_l2_agents": 1})
    result = await tool.call(
        {"tasks": [{"prompt": "a"}, {"prompt": "b"}]},
        ctx,
    )
    text = str(getattr(result, "data", "") or getattr(result, "error", ""))
    assert "预算已用尽" in text
