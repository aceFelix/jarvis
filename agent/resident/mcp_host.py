"""托盘进程的 MCP 常驻宿主：专用事件循环 + 跨循环代理。

为什么不能像终端那样「顺手 await connect_all」
--------------------------------------------------
终端的 REPL 主循环与 MCP 连接共用同一个 asyncio 循环，连接天然保活。
托盘的语音会话是**每次启动都新开一个 asyncio.run 循环**，而 Friday 委派的
L1 又跑在自己的独立循环里（`delegate.py` 新建 loop）。MCP client 绑定创建
它的循环，跨循环直接 `await client.call_tool()` 会抛
"attached to a different loop"。

因此这里给 MCP 一个**进程级常驻循环**：连接只做一次，工具调用统一经
`MCPProxy` 投递到该循环执行；任意线程/任意循环里的工具都能安全调用。

生命周期：app 启动时 `start()`（后台线程，不阻塞托盘）→ 语音会话装配时
`wait_proxy()` 取代理注册工具 → 退出时 `stop()`。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from typing import Any


class MCPProxy:
    """MCPClient 的跨循环代理：同循环直调，异循环投递。"""

    def __init__(self, client: Any, loop: asyncio.AbstractEventLoop) -> None:
        self._client = client
        self._loop = loop

    def list_tools(self) -> Any:
        """工具清单（同步读本地缓存，跨循环安全）。"""
        return self._client.list_tools()

    def list_connections(self) -> Any:
        """连接列表（同步读）。"""
        return self._client.list_connections()

    def breaker_remaining(self, server_name: str) -> Any:
        """熔断状态（同步读，工具描述每轮都会调用）。"""
        return self._client.breaker_remaining(server_name)

    async def call_tool(self, server_name: str, tool_name: str, args: dict[str, Any]) -> str:
        """调用 MCP 工具：按当前循环决定直调还是投递。"""
        try:
            current = asyncio.get_running_loop()
        except RuntimeError:
            current = None
        if current is self._loop:
            return await self._client.call_tool(server_name, tool_name, args)
        future = asyncio.run_coroutine_threadsafe(
            self._client.call_tool(server_name, tool_name, args), self._loop
        )
        return await asyncio.wrap_future(future)


class MCPHost:
    """MCP 常驻宿主（进程内单例语义，由 app 持有）。"""

    def __init__(
        self,
        settings: Any,
        log: Any,
        *,
        client_factory: Callable[[], Any] | None = None,
    ) -> None:
        """
        Args:
            settings: 全局配置（读 `enable_mcp`）。
            log: 常驻 Logger。
            client_factory: MCPClient 工厂（测试注入用；None 用真实实现）。
        """
        self._settings = settings
        self._log = log
        self._client_factory = client_factory
        self._client: Any = None
        self._proxy: MCPProxy | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()

    # ---- 生命周期 ----

    def start(self) -> None:
        """后台连接 MCP；未启用/未装 SDK/无配置时立即就绪（零副作用）。"""
        if not bool(getattr(self._settings, "enable_mcp", False)):
            self._log.info("MCP 未启用（[mcp] enable=false），跳过")
            self._ready.set()
            return
        try:
            from agent.core.extensions.mcp_client import load_mcp_config
        except ImportError:
            self._log.warning("MCP 模块不可用，跳过")
            self._ready.set()
            return
        if not load_mcp_config():
            self._log.info("MCP 未配置 server，跳过")
            self._ready.set()
            return
        self._thread = threading.Thread(
            target=self._run, name="resident-mcp", daemon=True
        )
        self._thread.start()

    def wait_proxy(self, timeout: float = 5.0) -> MCPProxy | None:
        """等待连接完成并返回代理；超时/失败返回 None（本次会话无 MCP）。"""
        self._ready.wait(timeout)
        return self._proxy

    def stop(self) -> None:
        """停循环并断开全部 MCP 连接（幂等；退出路径调用）。"""
        if self._loop is None:
            return
        try:
            self._loop.call_soon_threadsafe(self._loop.stop)
        except RuntimeError:
            pass
        if self._thread is not None:
            self._thread.join(timeout=5)

    # ---- 线程实现 ----

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._connect())
        except Exception:  # noqa: BLE001 - MCP 失败不能拖垮托盘
            self._log.exception("MCP 连接线程异常")
        finally:
            self._ready.set()
        try:
            loop.run_forever()
        finally:
            try:
                loop.run_until_complete(self._shutdown())
            except Exception:  # noqa: BLE001 - 关闭阶段只记日志
                self._log.debug("MCP 关闭异常", exc_info=True)
            loop.close()

    async def _connect(self) -> None:
        """在常驻循环里连接全部 server；失败只降级，不抛给调用方。"""
        try:
            from agent.core.extensions.mcp_client import MCPClient, load_mcp_config
        except ImportError:
            return
        client = (self._client_factory or MCPClient)()
        if not bool(getattr(client, "available", False)):
            self._log.info("MCP SDK 未安装，跳过（pip install mcp 启用）")
            return
        config = load_mcp_config()
        if not config:
            return
        results = await client.connect_all(config)
        connected = sum(1 for ok in results.values() if ok)
        failed = [name for name, ok in results.items() if not ok]
        if not connected:
            self._log.warning("MCP: 所有 server 连接失败（%s）", ", ".join(config))
            return
        self._client = client
        assert self._loop is not None
        self._proxy = MCPProxy(client, self._loop)
        msg = f"MCP: {connected}/{len(config)} server 已连接"
        if failed:
            msg += f"（{', '.join(failed)} 连接失败，对应工具不可用）"
        self._log.info(msg)

    async def _shutdown(self) -> None:
        """断开所有连接（在常驻循环里执行）。"""
        if self._client is None:
            return
        try:
            await self._client.disconnect_all()
        except Exception:  # noqa: BLE001 - 退出阶段尽力而为
            self._log.debug("MCP disconnect_all 异常", exc_info=True)
