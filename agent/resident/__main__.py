"""`python -m agent.resident` 入口。

生产形态用 ``pythonw -m agent.resident``（无控制台）：所有输出落
``~/.jarvis/logs/resident.log``，见 ``agent/resident/logging.py``。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from agent.resident.app import main

if __name__ == "__main__":
    raise SystemExit(main())
