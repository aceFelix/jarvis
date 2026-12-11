"""CLI 参数定义（从 main.py 拆出，纯声明式，不依赖业务逻辑）。

拆分依据：`main.py` 已到 900 行上限，而 argparse 契约与 REPL 主流程无关；
独立成文件后新增参数不再挤占会话代码的行数预算。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import argparse


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """解析命令行参数。

    @author aceFelix
    """
    from agent import __version__

    p = argparse.ArgumentParser(
        prog="jarvis",
        description="个人电脑 AI Agent",
    )
    p.add_argument(
        "--version",
        action="version",
        version=f"jarvis {__version__}",
        help="显示版本号并退出",
    )
    p.add_argument(
        "--provider-sdk",
        choices=["mock", "anthropic", "openai"],
        help="Provider SDK（接入协议，默认 mock，无 key 也能跑）",
    )
    p.add_argument("--model", help="模型名（默认用厂商默认）")
    p.add_argument("--api-key", help="API key（也可用环境变量）")
    p.add_argument("--base-url", help="API base URL（OpenAI 兼容服务用）")
    p.add_argument("--workdir", help="工作目录（默认当前目录）")
    p.add_argument(
        "--mode",
        choices=["default", "plan", "accept_edits", "yolo"],
        help="权限模式",
    )
    p.add_argument("--max-tokens", type=int, help="单轮最大输出 token")
    p.add_argument("--max-iterations", type=int, help="单次对话最大工具迭代数")
    p.add_argument("--verbose", action="store_true", help="详细输出（含统计）")
    p.add_argument("--debug", action="store_true", help="调试模式（打印异常栈）")
    p.add_argument(
        "--no-boot",
        action="store_true",
        help="跳过启动动画（直接显示横幅）",
    )
    p.add_argument(
        "--config-show",
        action="store_true",
        dest="config_show",
        help="展示当前生效的完整配置（含多层合并结果 + MCP 状态）",
    )
    p.add_argument(
        "--quick",
        action="store_true",
        help="快速启动：跳过 boot animation / MCP / LSP，延迟加载 harness（热键唤起用）",
    )
    p.add_argument(
        "--init",
        # nargs="?"+const=""：裸 --init 等价于原 store_true；跟一个词才选流程
        # （"-" 开头的 token 不会被当成值，所以 `jarvis --init --workdir x` 安全）
        nargs="?",
        const="",
        default=None,
        metavar="[full|voice]",
        help="交互式配置引导（选厂商→输Key→测连接→保存）；可跟 full 或 voice",
    )
    p.add_argument(
        "--serve",
        action="store_true",
        help="headless API 服务（供 jarvis-desktop 等外部前端经 WebSocket 接入）",
    )
    # ---- 常驻形态入口（2026-12-02 接线，等价 python -m agent.resident.*）----
    p.add_argument(
        "--resident",
        action="store_true",
        help="以常驻托盘模式启动（等同 python -m agent.resident）",
    )
    p.add_argument(
        "--launcher",
        action="store_true",
        help="打开终端选择器，在默认工作目录启动 jarvis（桌面快捷方式入口）",
    )
    p.add_argument(
        "--install-shortcut",
        action="store_true",
        help="在桌面创建 JARVIS 快捷方式",
    )
    p.add_argument(
        "--uninstall-shortcut",
        action="store_true",
        help="删除桌面 JARVIS 快捷方式",
    )
    p.add_argument(
        "--install-autostart",
        action="store_true",
        help="开启开机自启：登录后直接拉起常驻托盘（不依赖快捷方式）",
    )
    p.add_argument(
        "--uninstall-autostart",
        action="store_true",
        help="关闭开机自启",
    )
    p.add_argument(
        "--autostart-status",
        action="store_true",
        help="查看开机自启状态",
    )
    p.add_argument(
        "--update",
        action="store_true",
        help="检查并升级 jarvis 到最新版本（不进入对话，等价 REPL 内 /update）",
    )
    p.add_argument(
        "--doctor",
        action="store_true",
        help="检查核心运行时、能力依赖与配置状态（LLM SDK 不等于厂商列表）",
    )
    p.add_argument(
        "--no-identity",
        action="store_true",
        dest="no_identity",
        help="跳过首次启动的用户资料三问（姓名/性别/称呼）",
    )
    p.add_argument(
        "--no-update-check",
        action="store_true",
        dest="no_update_check",
        help="跳过启动时的版本更新检查（等价 settings.toml [update] check = false）",
    )
    return p.parse_args(argv)
