"""CLI 入口分发（从 main.py 拆出）：doctor / init / serve / 常驻形态 / REPL。

拆分依据：入口路由（约 140 行）与 581 行的 REPL 主流程是两种变化节奏——
路由会因新增命令频繁改动，REPL 尽量稳定；分开后 `main.py` 回到 900 行以内，
`--resident` 等新参数也不必再挤占会话代码预算。
纯搬运，不改既有逻辑。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

import asyncio
import os
import sys

from agent.bootstrap import _build_provider
from agent.cli_args import parse_args
from agent.config.settings import load_settings
from agent.permissions import parse_mode


def _maybe_run_identity_onboarding(args) -> None:
    """普通交互式启动时补问用户资料；诊断/serve/显式跳过一律不问。"""
    if (
        getattr(args, "serve", False)
        or getattr(args, "config_show", False)
        or getattr(args, "no_identity", False)
    ):
        return
    from agent.config import user_identity

    if not user_identity.should_ask_identity():
        return
    from agent.ui.cli import RichCLI

    ui = RichCLI(verbose=False, boot_animation=False)
    try:
        user_identity.run_identity_onboarding(ui)
    except KeyboardInterrupt:
        # run_identity_onboarding 已把取消落成 declined；这里只防止继续向上打断启动。
        pass


def main(argv: list[str] | None = None) -> int:
    """程序主入口：先路由独立模式，再进入 REPL / serve。

    @author aceFelix
    """
    # 打印层的编码兜底必须排在第一个：`jarvis --doctor > log.txt` 这类重定向场景下，
    # stdout 用的是区域编码（简体中文 Windows = cp936）且 errors=strict，表格里的
    # emoji 编不出去就会把整条命令打崩（2026-11-10 实修，见 agent/core/stdio.py）。
    # @author aceFelix
    from agent.core.stdio import make_stdio_crash_proof

    make_stdio_crash_proof()

    args = parse_args(argv)

    # ---- 常驻形态入口：不进入 REPL 装配，交给对应模块自己管理生命周期 ----
    if args.resident:
        from agent.resident.app import main as resident_main

        return resident_main()
    if args.launcher:
        from agent.resident.launcher import main as launcher_main

        return launcher_main()
    if args.install_shortcut:
        from agent.resident.shortcut import main as shortcut_main

        return shortcut_main(["install"])
    if args.uninstall_shortcut:
        from agent.resident.shortcut import main as shortcut_main

        return shortcut_main(["uninstall"])
    if args.install_autostart:
        from agent.resident.autostart import main as autostart_main

        return autostart_main(["install"])
    if args.uninstall_autostart:
        from agent.resident.autostart import main as autostart_main

        return autostart_main(["uninstall"])
    if args.autostart_status:
        from agent.resident.autostart import main as autostart_main

        return autostart_main(["status"])

    # 健康检查：放在最前面，避免 settings 加载失败时无法诊断
    # 检查 Python 包 / 系统级依赖 / 配置文件是否就绪，不进入 REPL
    if args.doctor:
        from agent.doctor import run_doctor
        return run_doctor()

    # 脱离 REPL 的升级入口：与 /update 共用同一套下载/校验/安装逻辑。
    if args.update:
        from agent.commands.handlers.update_commands import run_update_cli

        return run_update_cli()

    _launch_cwd = os.getcwd()
    settings = load_settings(
        workdir=args.workdir,
        launch_dir=_launch_cwd,
        follow_launch_cwd=True,
    )

    # CLI 参数覆盖配置（最高优先级）
    overrides: dict[str, object] = {}
    if args.provider_sdk:
        overrides["provider_sdk"] = args.provider_sdk
    if args.model:
        overrides["model"] = args.model
    if args.api_key:
        overrides["api_key"] = args.api_key
    if args.base_url:
        overrides["base_url"] = args.base_url
    if args.workdir:
        overrides["workdir"] = args.workdir
    if args.mode:
        overrides["permission_mode"] = parse_mode(args.mode)
    if args.max_tokens:
        overrides["max_tokens"] = args.max_tokens
    if args.max_iterations:
        overrides["max_iterations"] = args.max_iterations
    if args.verbose:
        overrides["verbose"] = True
    if args.debug:
        overrides["debug"] = True
    if args.no_boot:
        overrides["boot_animation"] = False
    if args.quick:
        overrides["boot_animation"] = False
        overrides["enable_mcp"] = False
        overrides["enable_lsp"] = False
        overrides["quick_start"] = True
    if args.no_update_check:
        overrides["update_check"] = False
    settings = settings.with_overrides(**overrides)

    # serve 模式（桌面壳）未显式指定 --workdir 时，回到上次活跃项目：
    # 桌面「选文件夹作为项目」把当前项目写入 projects.toml 的 last_active，
    # 重启 serve 即据此恢复 workdir（实现"重开续用最近项目"）。仅在记录的
    # 目录仍存在时启用，目录被删/移动则回退到默认 workdir（进程 cwd）。
    # @author aceFelix
    if args.serve and not args.workdir:
        from agent.config.projects_registry import get_last_active_existing
        _last = get_last_active_existing()
        if _last:
            settings = settings.with_overrides(workdir=_last)

    # W1 判断层启动接线：最终 settings 快照注入 policy 模块（CLI 与 serve
    # 都经 main() 进入，daemon 子进程同样受益）；未注入时 policy_gate
    # 用安全缺省，行为全回落既有管线。@author aceFelix
    from agent.core.policy import init_policy
    init_policy(settings)
    # 技能包 / 插件系统总开关：同为启动期快照（改完要重启），口径与
    # enable_mcp / enable_lsp 一致。@author aceFelix
    from agent.bootstrap import init_extension_switches
    init_extension_switches(settings)

    # 切到工作目录（不存在则自动创建）
    try:
        os.makedirs(settings.workdir, exist_ok=True)
        os.chdir(settings.workdir)
    except OSError as e:
        print(f"无法进入工作目录 {settings.workdir}: {e}", file=sys.stderr)
        return 1

    # 交互式首次配置（--init [full|voice]）
    if args.init is not None:
        from agent.commands.handlers.init_command import run_init_cli_from_args

        return run_init_cli_from_args(args.init)

    # 阶段 12 P4：全新机器上直接问三件，不让用户先去读文档跑 /init。
    # 判定与提问都放在 onboarding 里：非交互（管道/CI）不问，取消过一次就不再问。
    # 写完盘要重新 load 一次——provider 构建读的是 settings，内存里的还是旧值。
    # @author aceFelix
    if not args.serve:
        from agent.config import onboarding

        onboarding.note_start()
        if onboarding.should_onboard(settings):
            from agent.ui.cli import RichCLI as _CLI
            _ui = _CLI(verbose=False, boot_animation=False)
            try:
                asyncio.run(onboarding.run_quick_setup(_ui, settings))
            except KeyboardInterrupt:
                pass
            settings = load_settings(
                workdir=args.workdir,
                launch_dir=_launch_cwd,
                follow_launch_cwd=True,
            )
            settings = settings.with_overrides(**overrides)

    # 身份引导独立于模型配置：模型早已配好的老用户也会被问一次。
    _maybe_run_identity_onboarding(args)

    # 查看当前生效配置
    if args.config_show:
        from agent.ui.cli import RichCLI
        ui = RichCLI(verbose=False, boot_animation=False)
        provider = _build_provider(settings, model_type="text")
        from agent.commands.handlers.config_commands import _show_config
        _show_config(ui, settings, provider, mcp_client=None)
        return 0

    # headless API 服务：不渲染本地 UI，桌面壳（jarvis-desktop）经 WS 接入
    if args.serve:
        from agent.serve import run_serve
        return run_serve(settings)

    # REPL 主体仍在 agent.main（581 行的会话流程，不随入口路由搬动）
    from agent.main import repl

    try:
        return asyncio.run(repl(settings))
    except KeyboardInterrupt:
        return 130
