"""星期五的实时能力清单与委派路由。

设计见 docs/plans/voice/talk-capability-routing.md：
- direct：星期五直带，低延迟、一次调用能完成；
- delegate：交给 L1 贾维斯；
- 未登记的能力默认 delegate；Router 只做高置信度拦截，不猜参数。

@author aceFelix
@since 2026-11-30
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RealtimeCapability:
    """一个实时能力：工具名、路由模式和意图提示。"""

    name: str
    tier: str  # direct / delegate / both
    tool: str | None
    patterns: tuple[str, ...]
    latency_budget_ms: int = 0
    note: str = ""


@dataclass(frozen=True)
class RouteDecision:
    """委派前的能力路由结论。"""

    action: str  # direct / delegate / ask
    capability: str
    tool: str | None = None
    reason: str = ""


#: 直带能力必须同时有 schema/实现/测试；未登记的工具默认走 L1。
CAPABILITIES: tuple[RealtimeCapability, ...] = (
    RealtimeCapability(
        name="time",
        tier="direct",
        tool="get_current_time",
        patterns=("几点", "时间", "日期", "星期", "几号"),
        latency_budget_ms=100,
    ),
    RealtimeCapability(
        name="open_url",
        tier="direct",
        tool="open_url",
        patterns=("打开网站", "打开网页", "打开http", "open http", "b站", "bilibili"),
        latency_budget_ms=500,
    ),
    RealtimeCapability(
        name="list_directory",
        tier="direct",
        tool="list_directory",
        patterns=("当前目录", "目录下", "列出文件", "看一下目录", "看看目录"),
        latency_budget_ms=300,
    ),
)

#: 出现这些词说明需要多步或写操作，即使命中 direct 关键词也优先委派。
_MULTI_STEP_WORDS = (
    "并", "然后", "搜索", "点击", "登录", "修改", "写入", "删除", "运行",
    "执行", "修复", "整理", "安装", "提交", "部署", "打开并",
)

#: 打开 URL 时至少要出现 URL 或站点名，否则先问用户。
_URL_MARKERS = ("http://", "https://", "b站", "bilibili", "哔哩")


class CapabilityRouter:
    """把“直带还是委派”从模型软约束提升为高置信度守卫。"""

    def route(self, task: str) -> RouteDecision:
        text = " ".join(str(task or "").lower().split())
        if not text:
            return RouteDecision("ask", "empty", reason="任务为空")
        if any(word in text for word in _MULTI_STEP_WORDS):
            return RouteDecision("delegate", "multi_step", reason="包含多步/写操作词")
        # “打开那个网站/网页”是打开类意图，但缺少目标；先问，不要猜。
        if "打开" in text and ("网站" in text or "网页" in text):
            if not any(marker in text for marker in _URL_MARKERS):
                return RouteDecision("ask", "open_url", "open_url", "缺少要打开的网址或站点名")
            return RouteDecision("direct", "open_url", "open_url", "命中打开网站能力")
        for capability in CAPABILITIES:
            if not any(pattern in text for pattern in capability.patterns):
                continue
            if capability.name == "open_url" and not any(
                marker in text for marker in _URL_MARKERS
            ):
                return RouteDecision(
                    "ask", capability.name, capability.tool, "缺少要打开的网址或站点名"
                )
            return RouteDecision(
                "direct", capability.name, capability.tool, "命中直带能力"
            )
        return RouteDecision("delegate", "unknown", reason="未命中直带能力")


__all__ = [
    "CAPABILITIES",
    "CapabilityRouter",
    "RealtimeCapability",
    "RouteDecision",
]
