"""jarvis serve 主入口 —— headless API 服务模式。

供 jarvis-desktop（Electron 桌面壳）等外部前端接入：不渲染任何本地 UI，
装配 ``agent/serve/engine/`` 里的引擎零件（ChatEngine + WorkbenchAPI +
MetricsCollector），经 DesktopBridgeServer 以 WS 事件流对外服务。

进程契约（Electron 主进程侧）：
- 就绪信号：stdout 打印单行握手 JSON（见 protocol.build_handshake）；
- 退出信号：stdin EOF（父进程退出/杀管道时触发）或 SIGINT，优雅停机；
- 绑定收敛：仅 127.0.0.1 + 随机端口，不对局域网暴露。

@author aceFelix
"""

from __future__ import annotations

import asyncio
import json
import os
import queue
import sys
import threading
from typing import Any, Callable

from agent.config.settings import Settings
from agent.serve import protocol
from agent.serve.hub import ProactiveHub
from agent.serve.server import DesktopBridgeServer
from agent.serve.engine.api import WorkbenchAPI
from agent.serve.engine.engine import ChatEngine
from agent.serve.engine.metrics import MetricsCollector


def _watch_stdin(on_eof: Callable[[], None]) -> None:
    """监视 stdin 直到 EOF，随后回调（父进程退出时管道关闭触发优雅停机）。

    在独立守护线程跑：阻塞读不影响主 asyncio loop；
    终端手动运行时 Ctrl+C（KeyboardInterrupt）仍走主线程中断路径。

    @author aceFelix
    """
    try:
        for _ in sys.stdin:
            pass
    except Exception:
        pass
    try:
        on_eof()
    except Exception:
        pass


async def _serve_main(settings: Settings) -> None:
    """serve 主协程：装配 → 启动 → 握手 → 等待停机信号 → 收尾。

    @author aceFelix
    """
    # 装配：引擎零件全在 agent/serve/engine/（ChatEngine + WorkbenchAPI +
    # MetricsCollector），本文件只把它们接到 WS 宿主上；
    # 额外接 ProactiveHub（主动播报中枢，复活 59f746a 休眠的主动感知套件）
    event_queue: queue.Queue[dict[str, Any]] = queue.Queue()
    command_queue: queue.Queue[dict[str, Any]] = queue.Queue()
    hub = ProactiveHub(settings, event_queue)

    def _register_proactive_tools(registry: Any) -> None:
        """registry_hook：把提醒/截止日期工具挂进引擎注册表。

        与老 daemon 同一套工具（schedule_tool / deadline_tool），共享 hub
        内部的 Scheduler / DeadlineTracker 单例；在系统提示词生成前执行，
        对话里说「提醒我」即可创建定时任务。失败由钩子宿主（ChatEngine）
        捕获降级，不阻断引擎装配。

        @author aceFelix
        """
        from agent.tools.extensions.deadline_tool import register_deadline_tools
        from agent.tools.extensions.schedule_tool import register_schedule_tools

        # 定时 run_tool 需要同一份工具表做执行前复验；先挂再注册。
        hub.attach_tool_registry(registry)
        register_schedule_tools(registry, hub.scheduler)
        register_deadline_tools(registry, hub.deadline_tracker)

    engine = ChatEngine(settings, event_queue, command_queue, registry_hook=_register_proactive_tools)
    # 桌面斜杠 /schedule 需要同一份 Scheduler；engine 不强依赖 hub，用后挂句柄。
    engine._scheduler = hub.scheduler
    # 主动播报 TTS「忙时跳过」探针：引擎处于对话轮次 / 语音会话时，hub 只推
    # proactive_notify 事件、不做 TTS 朗读（复刻老 daemon「对话中不打断」语义）
    hub.set_busy_probe(lambda: engine.is_busy)
    metrics = MetricsCollector(event_queue)
    api = WorkbenchAPI(event_queue, command_queue, engine, settings)
    server = DesktopBridgeServer(api, settings, hub=hub)

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    try:
        await server.start()
        engine.start()
        metrics.start()
        server.start_event_pump(event_queue)
        # 主动播报中枢：调度器轮询 + 每日简报/截止日期任务注册（事件泵启动后，
        # 确保到期事件有消费方；补播定时器延迟 5 秒等桌面壳 WS 连上）
        hub.start()
        # P6：人设卡启动补偿（仅 pending 或首次无卡时构建，正常启动不重建）
        try:
            from agent.core.memory import profile_persona

            profile_persona.startup_check_async(settings)
        except Exception:
            pass
        # init 事件改为按连接推送（DesktopBridgeServer._on_client_connected）：
        # 启动期一次性 broadcast 在无在线客户端时会被静默丢弃，桌面壳首屏
        # （含设置面板回填）将永不触发。@author aceFelix
        # 就绪握手：单行 JSON 打到 stdout，Electron 逐行解析识别
        handshake = protocol.build_handshake(
            server.ws_port, server.http_port, server.token, os.getpid()
        )
        print(json.dumps(handshake, ensure_ascii=False), flush=True)

        # stdin EOF 监视线程：父进程（Electron）退出时联动停机
        watcher = threading.Thread(
            target=_watch_stdin,
            args=(lambda: loop.call_soon_threadsafe(stop_event.set),),
            name="serve-stdin-watch",
            daemon=True,
        )
        watcher.start()
        await stop_event.wait()
    finally:
        # 优雅停机：先停主动播报（避免停机中再投事件），再关传输层（含事件泵），
        # 最后停采集与引擎
        try:
            hub.stop()
        except Exception:
            pass
        try:
            await server.stop()
        except Exception:
            pass
        try:
            metrics.stop()
        except Exception:
            pass
        try:
            engine.stop()
        except Exception:
            pass


def _prewarm_native_libs() -> None:
    """启动早期（单线程阶段）预加载 numpy/cv2 等重型原生库。

    背景：首条消息触发 ``build_default_registry`` → ``import cv2`` 时，会在
    引擎线程里 LoadLibrary 加载 libscipy_openblas64_*.dll；该 DLL 的 DllMain
    在多线程进程里并发加载时可能卡在加载器临界区（OpenBLAS 初始化死锁），
    表现为 serve 子进程永久停在"正在初始化对话引擎..."。在尚未创建任何
    工作线程的启动早期单线程预加载，可使后续 import 命中 sys.modules、
    不再触发 LoadLibrary，从根上避开该死锁。缺失依赖时静默跳过（相机工具
    本就可选）。

    @author aceFelix
    """
    for name in ("numpy", "cv2"):
        try:
            __import__(name)
        except Exception:
            pass


def run_serve(settings: Settings) -> int:
    """启动 headless API 服务（阻塞直到停机信号）。

    Returns:
        退出码：0 正常停机；3 缺少 websockets 依赖。

    @author aceFelix
    """
    # W1 判断层配置注入：桌面壳（jarvis-desktop/backend.ts）spawn 的是
    # ``python -m agent.serve``，不经过 ``main()``，以前没人调 init_policy，
    # 导致 policy 模块里的 settings 快照一直是 None：quiet_hours / daily_max /
    # aggregate_window_s / min_salience / away_idle_minutes 五个字段全用硬编码
    # 缺省，用户在 settings.toml 里改了什么都不生效（连 notify_budget_enabled
    # = false 也关不掉闸）。注入放在最前面：它跟 websockets 在不在无关，
    # 且缺依赖提前退出时也不能丢（下游读 budget/stats 仍要是同一份配置）。
    from agent.core.policy import init_policy

    init_policy(settings)
    # websockets 是可选依赖（与手机协同桥接同一口径），缺失时明确报错退出
    from agent.bridge import server as _bridge_server

    if _bridge_server.websockets is None:
        print(
            "缺少 websockets 库，无法启动 serve 模式（pip install websockets）",
            file=sys.stderr,
        )
        return 3
    # 单线程阶段预加载原生库，规避引擎线程懒加载 cv2 的 OpenBLAS 加载器死锁
    _prewarm_native_libs()
    try:
        asyncio.run(_serve_main(settings))
    except KeyboardInterrupt:
        pass
    return 0
