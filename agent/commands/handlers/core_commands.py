"""核心 REPL 命令处理器。

包含 /exit, /help, /mode, /reset, /clear, /compact, /cost, /context,
/rewind, /diff, /doctor, /think 等核心命令。

@author aceFelix
"""

from __future__ import annotations

import asyncio
import platform
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from agent.core.message import Message, TextContent
from agent.core.orchestrator import ToolOrchestrator
from agent.core.query_loop import QueryLoop
from agent.permissions import parse_mode
from agent.permissions.modes import PermissionMode
from agent.prompts.system import compose_system_prompt
from agent.ui.cli import RichCLI
from agent.ui.markdown_renderer import render_diff, render_table, render_tree, render_panel
from agent.utils.mask import mask_key

if TYPE_CHECKING:
    from agent.commands.router import CommandContext


async def handle_exit(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /exit /quit /q：标记退出信号，由 repl 执行清理。"""
    ctx.should_exit = True
    return True


def _print_help(ui: RichCLI) -> None:
    """打印可用命令帮助。"""
    help_text = (
        "[bold]命令:[/bold]\n"
        "  /exit        退出\n"
        "  /help        查看帮助\n"
        "  /mode <m>    切换权限模式 (default/plan/accept_edits/yolo)\n"
        "  /model [前缀] 前缀匹配切换模型（支持模糊输入）\n"
        "  /reset       清空对话历史\n"
        "  /compact     手动压缩上下文（摘要旧消息）\n"
        "  /cost        显示本会话 token 用量与成本估算\n"
        "  /context     显示上下文窗口使用情况\n"
        "  /rewind [n]  回退最近 n 条消息（默认 1，可连带回滚工作区文件）\n"
        "  /diff [path] 显示 git diff（工作区改动）\n"
        "  /doctor      系统诊断（环境/配置/日志/迁移状态）\n"
        "  /update      检查并升级 jarvis 到最新版本（重启生效）\n"
        "  /theme       查看/切换终端主题（jarvis / neon；preview 只预览）\n"
        "  /schedule    查看/暂停/恢复/改期/取消定时任务（list|pause|resume|reschedule|run|cancel|result）\n"
        "  /config show 查看当前生效的完整配置（含 MCP 状态）\n"
        "  /me          查看/修改用户资料（姓名、性别、称呼）\n"
        "  /workdir     查看/设置桌面快捷方式的默认工作区\n"
        "  /trace       查看最近一轮操作轨迹（哪些工具、耗时、失败原因）\n"
        "  /net         网络诊断（出口、引擎可达性、关键站点），排查墙/代理/引擎\n"
        "  /config list 列出可以改的配置项（协议键/当前值/要不要确认）\n"
        "  /config set 改一项配置（需确认的项先给预览，再加 --yes 执行）\n"
        "  /prefs       查看记住的偏好（带条件的「以后…」；suggest 提炼 / accept 接受）\n"
        # 系统维护层（BLUEPRINT 6.1/6.2/6.4）@author aceFelix
        "  /disk        磁盘占用与可回收清单（只读）；--top 看空间被谁占了\n"
        "  /clean       清理：不带 --yes 只预览，执行后进隔离区（--restore 还原）\n"
        "  /health      系统体检与安全诊断（--save 存报告；security/threats/scan/caps）\n"
        "  /repair      能力自我修复的闸门（off 急停；disable <动作> 只关一类）\n"
        "  /save [name] 保存当前会话\n"
        "  /load [前缀]  前缀匹配加载会话（支持模糊输入）\n"
        "  /loads       列出并选择已保存会话\n"
        "  /memory      查看长期记忆文件\n"
        "  /skills      列出已加载的技能包\n"
        "  /mcp         查看 MCP server 连接状态\n"
        "  /tools       列出可用工具\n"
        "  /server [目录] [--port N] [--command \"cmd\"] 启动开发服务器（Vite/Next/...）\n"
        "  /server stop [--pid N|--port N] 关闭由 Jarvis 启动的开发服务器\n"
        "  /plugin                 列出已安装插件（Plugin 系统）\n"
        "  /plugin search [关键词]  搜索 Plugin 系统市场\n"
        "  /plugin install <名称>   安装 Plugin 系统的插件\n"
        "  /plugin uninstall <名称> 卸载 Plugin 系统的插件\n"
        "  /plugin info <名称>      查看 Plugin 插件详情\n"
        "  /plugin update           检查 Plugin 插件更新\n"
        "  /plugin enable <名称>    启用被禁用的插件（通用）\n"
        "  /plugin disable <名称>   禁用插件，不卸载（通用）\n"
        "  /plugin create <名称>    创建新插件脚手架（--type harness|plugin）\n"
        "  /plugin validate <路径>  校验 plugin.json / SKILL.md（通用）\n"
        "  /cli_anything list    列出已安装 CLI-Anything harness\n"
        "  /cli_anything market  列出市场可用 harness\n"
        "  /cli_anything install <id>  安装 harness\n"
        "  /cli_anything uninstall <id> 卸载 harness\n"
        "  /image <path> 添加本地图片到待发送列表（下条消息附带）\n"
        "  /img <path>   添加本地图片（/image 别名）\n"
        "  /paste       添加剪贴板图片到待发送列表（同 Ctrl+V，下条消息附带）\n"
        "  /p           添加剪贴板图片（/paste 别名）\n"
        "  /say <text>  用语音朗读一段文字\n"
        "  /listen      录音并识别成文字（麦克风→文字）\n"
        "  /voice       进入语音对话模式（连续听→想→说，说「退出」结束）\n"
        "  /connect-phone  手机扫码连接 JARVIS（共享当前会话，手机端 PLAN 模式）\n"
        "  /connect-wechat 微信扫码连接 JARVIS（通过微信 ClawBot 对话）\n"
        "  /disconnect-wechat 断开微信 ClawBot 连接\n"
        "  /away /back    无人值守开关（需确认的操作入待批清单，回来呈批）\n"
        "  /pending       查看无人值守期间积压的待批请求\n"
        "  /lease <tools> [路径] [分钟]  签发授权租约（期内免确认）；/lease list|revoke <id>\n"
    )
    if ui._console:
        ui._console.print(help_text)
    else:
        print(help_text)


def handle_help(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /help /h /?。"""
    _print_help(ctx.ui)
    return True


def handle_reset(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /reset /clear：清空对话历史与工具上下文。"""
    ctx.messages.clear()
    ctx.ctx.extra.clear()
    ctx.ui.info("对话已重置")
    return True


def handle_clear(ctx: "CommandContext", stripped: str) -> bool:
    """/clear 是 /reset 的别名。"""
    return handle_reset(ctx, stripped)


def handle_mode(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /mode [mode]：切换权限模式并重建相关组件。"""
    cmd = stripped.lower()
    settings = ctx.settings
    ui = ctx.ui

    if cmd == "/mode":
        # 无参数 → 终端内联选择器
        from agent.ui.terminal_picker import pick_from_list
        modes = ["default", "plan", "accept_edits", "yolo"]
        mode_descs = {
            "default": "默认：写操作需确认，危险命令拒绝",
            "plan": "规划：只读规划，拒绝所有写操作",
            "accept_edits": "接受编辑：文件编辑自动放行，其他需确认",
            "yolo": "全自动：受保护根（默认 C 盘）之外全放行；C 盘上的不可逆动作需你点头一次",
        }
        items = [(m, m, mode_descs.get(m, "")) for m in modes]
        choice = pick_from_list(items, title="选择权限模式")
        if choice is None:
            return True
        mode_str = choice
    elif cmd.startswith("/mode "):
        # /mode xxx — 带参数切换
        mode_str = stripped.split(None, 1)[1].strip().lower()
        valid_modes = ["default", "plan", "accept_edits", "yolo"]
        matches = [m for m in valid_modes if m.startswith(mode_str)]
        if not matches:
            ui.warn(f"未知模式: {mode_str}（可选: default/plan/accept_edits/yolo）")
            return True
        if len(matches) > 1:
            from agent.ui.terminal_picker import pick_from_list
            items = [(m, m, "") for m in matches]
            choice = pick_from_list(items, title="多个匹配，请选择")
            if choice is None:
                return True
            mode_str = choice
        else:
            mode_str = matches[0]
    else:
        return False

    new_mode = parse_mode(mode_str)
    settings.permission_mode = new_mode

    # 延迟导入 bootstrap 中的构建函数，避免循环引用
    from agent.bootstrap import _build_checker, _build_recovery_executor

    checker = _build_checker(settings)
    recovery = _build_recovery_executor(settings)
    orchestrator = ToolOrchestrator(
        registry=ctx.registry,
        permission_checker=checker,
        recovery_executor=recovery,
    )
    loop = QueryLoop(
        provider=ctx.provider,
        registry=ctx.registry,
        orchestrator=orchestrator,
        system=ctx.system_prompt,
        model=ctx.model,
        max_iterations=settings.max_iterations,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
        enable_compaction=settings.context_compaction,
        context_window=settings.context_window,
        compact_ratio=settings.compact_ratio,
        compact_refreeze_growth=settings.compact_refreeze_growth,
        compact_max_output_tokens=settings.compact_max_output_tokens,
        vendor_fallback=settings.vendor_fallback,
        custom_models=settings.custom_models,
    )

    ctx.checker = checker
    ctx.recovery = recovery
    ctx.orchestrator = orchestrator
    ctx.loop = loop
    ctx.ctx.permission_mode = new_mode.value
    ui.info(f"权限模式切换为: {new_mode.value}")
    return True


async def _compact(ui: RichCLI, loop: QueryLoop, ctx: Any) -> None:
    """手动触发上下文压缩。/compact 命令的执行体。

    必须是 async：dispatch_command 已运行在事件循环里，
    内部调用 loop.compact_now()（async）需直接 await，
    不能用 asyncio.run() 嵌套（会抛 RuntimeError）。

    token 统计仅含对话历史（不含 system prompt），因为压缩
    只作用于对话历史，system prompt 不参与压缩。

    @author aceFelix
    """
    from agent.core.memory.compactor import estimate_tokens

    pre_tokens = estimate_tokens(ctx.messages)
    keep_recent = loop.keep_recent_messages

    # 提前判断：消息数 ≤ 保留阈值时，没有可摘要的内容，直接提示
    if not loop.enable_compaction:
        ui.warn(f"压缩功能已禁用（enable_compaction=False）")
        return
    if len(ctx.messages) <= keep_recent:
        ui.info(
            f"当前 {len(ctx.messages)} 条消息，约 {pre_tokens} tokens（对话历史，不含 system）\n"
            f"消息数 ≤ 保留阈值（{keep_recent}），全部保留，无需压缩"
        )
        return

    ui.info(f"开始压缩（{len(ctx.messages)} 条消息，约 {pre_tokens} tokens）...")
    # 直接 await，不能用 asyncio.run()——会与已运行的事件循环冲突导致崩溃
    ok = await loop.compact_now(ctx)
    if ok:
        post_tokens = estimate_tokens(ctx.messages)
        ui.info(
            f"压缩完成：{pre_tokens} → {post_tokens} tokens"
            f"（节省 {pre_tokens - post_tokens}，现在 {len(ctx.messages)} 条消息）"
        )
    else:
        ui.warn("压缩未执行（摘要为空或 LLM 调用失败）")


async def handle_compact(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /compact。"""
    await _compact(ctx.ui, ctx.loop, ctx.ctx)
    return True


def _print_cost(ui: RichCLI, messages: list[Message], dialog_count: int, model: str, vendor_name: str, ctx: "CommandContext", show_raw: bool = False) -> None:
    """/cost: 显示本会话累计 token 用量与估算成本。

    token 估算拆分为三部分，让用户清晰看到各组成占比：
    - System Prompt token：系统提示词（含工具说明/技能包/平台规范）
    - 对话历史 token：用户与助手交互的消息（不含 system）
    - 完整上下文 token：上述两者之和，即每轮请求的实际上下文规模

    @author aceFelix
    """
    from agent.core.memory.compactor import estimate_tokens
    from agent.llm.base import Usage
    from agent.llm.pricing import VERIFIED_AT as PRICING_VERIFIED_AT

    session = ctx.loop.session_usage if ctx.loop is not None else Usage()
    dialog_tokens = estimate_tokens(messages)
    rows = [
        ["对话轮数", str(dialog_count)],
        ["消息数", str(len(messages))],
    ]
    # 上下文规模：优先报**实测**（最近一次请求的输入 token），没有实测才留空。
    # 不再用字符比例估算——实测反推显示中文/英文粗估都比真值大一档到一倍，
    # 有 API 实计数还去估算，等于把准数据换成不准的。@author aceFelix
    if session.last_input_tokens:
        rows.append(["当前上下文（最近一次请求实计）", f"{session.last_input_tokens:,}"])
    else:
        rows.append(["当前上下文（尚无请求）", "—"])
    # 系统提示只报字符数：字符数是确定的，换算成 token 必然带估算误差
    rows.append(["System Prompt 字符数", f"{len(ctx.system_prompt or ''):,}"])
    rows.append(["对话历史 token（字符估算）", f"{dialog_tokens:,}"])
    rows.append(["模型", model])
    rows.append(["Vendor", vendor_name])

    # 会话级真实用量统计（含缓存命中，来自各 Provider 归一化后的 usage）
    if session.input_tokens:
        rows.append(["累计输入 token（API 实计）", f"{session.input_tokens:,}"])
        rows.append(["累计输出 token（API 实计）", f"{session.output_tokens:,}"])
        rows.append(["缓存命中 token", f"{session.cache_read_tokens:,}"])
        rows.append(["缓存未命中 token", f"{session.cache_miss_tokens:,}"])
        rows.append(["缓存创建 token", f"{session.cache_creation_tokens:,}"])
        # 命中率：厂商给了命中/未命中一对时直接相除（精确、协议无关）；否则按协议
        # 口径兜底。实现见 Usage.cache_hit_rate —— 与桌面壳 cost.get 共用同一份
        # 计算，避免两处各写一套分母规则导致指标对不上。@author aceFelix
        rows.append(["缓存命中率", f"{session.cache_hit_rate:.1f}%"])
        # 思考 token 已包含在输出 token 内（OpenAI/DeepSeek 口径下是子集），
        # 这里只作展示，不参与计价——相加会重复计费。@author aceFelix
        if session.reasoning_tokens:
            rows.append(["其中思考 token（含在输出内）", f"{session.reasoning_tokens:,}"])

        # 金额：每笔请求返回时按「该笔实际时段」结算后累加，不是用折扣系数从
        # 总 token 反推——DeepSeek 命中价是未命中的 1/50，系数近似会差几十倍。
        # @author aceFelix
        rows.append(["累计金额（人民币）", f"¥{session.cost_cny:.4f}"])
        # 按模型拆分（2026-11）：跨模型会话里只报"当前模型"会误导——实测一次 7 轮
        # 会话显示 ¥0.2491，而按当时的 flash 算只该 ¥0.065，差的都是中途切进贵模型
        # 那几轮烧的。金额必须能自己解释自己。@author aceFelix
        by_model = getattr(ctx.loop, "cost_by_model", {}) if ctx.loop is not None else {}
        if by_model:
            for name, b in sorted(by_model.items(), key=lambda kv: -kv[1].get("cost", 0.0)):
                rows.append([
                    f"其中 {name}",
                    f"输入 {int(b.get('input', 0)):,} / 命中 {int(b.get('hit', 0)):,}"
                    f" / 输出 {int(b.get('output', 0)):,} · ¥{b.get('cost', 0.0):.4f}",
                ])
        # 缓存失效归因：让"命中率为什么低"自解释，不必等人去猜。
        breaks = getattr(ctx.loop, "cache_breaks", []) if ctx.loop is not None else []
        if breaks:
            from agent.core.cache_attribution import summarize_breaks

            rows.append(["缓存失效归因", summarize_breaks(breaks)])
        if session.unpriced_input_tokens:
            rows.append([
                "未计价部分",
                f"{session.unpriced_input_tokens:,} 输入 token（该模型未收录官方价目）",
            ])
        rows.append(["价目来源", f"DeepSeek 官方中文页（核对于 {PRICING_VERIFIED_AT}）"])

    ui.info("本会话成本统计：token 数为 API 实计，金额按官方价目逐笔结算")
    render_table(rows, headers=["指标", "值"])
    ui.info("提示: 高峰/空闲按北京时间周一至周五 9-12、14-18 点判定，空闲价 = 高峰价一半；"
            "最终以厂商账单为准")
    if show_raw:
        # 只读核对用：把厂商返回的原始 usage 键值照原样打出来，便于确认
        # 「completion_tokens 是否含思考」「缓存字段用的是哪个名字」这类口径问题。
        # 不参与任何计算，也不改写任何数据。@author aceFelix
        import json as _json

        raw = getattr(session, "raw_usage", None)
        ui.info("最近一次请求的原始 usage（厂商原样返回，未做任何加工）：")
        ui.info(
            _json.dumps(raw, ensure_ascii=False, indent=2, sort_keys=True)
            if raw
            else "（本会话还没收到过 usage，先发一句话再试）"
        )


def handle_cost(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /cost。

    Provider 显示运行时实际检测名（如 DeepSeek Anthropic 兼容端点检测为
    deepseek），而非 settings.vendor 静态配置。
    """
    vendor_name = getattr(ctx.provider, "vendor", None) or ctx.settings.vendor
    args = (stripped or "").split()[1:]   # 首段是命令名本身
    show_raw = "--raw" in args
    unknown = [a for a in args if a not in ("--raw",)]
    if unknown:
        # 静默忽略参数会让人以为命令生效了（/cost --raww 这种手滑最难查）
        ctx.ui.warn(f"未知参数: {' '.join(unknown)}（可用: --raw）")
    _print_cost(ctx.ui, ctx.messages, ctx.dialog_count, ctx.model, vendor_name, ctx, show_raw)
    return True


def _print_context(
    ui: RichCLI, messages: list[Message], model: str, system_prompt: str = "",
    window: int = 0, window_configured: bool = False, measured: int = 0,
) -> None:
    """/context: 显示上下文窗口使用情况，按角色分组统计消息数。

    system_prompt 单独传入并单独统计 token，因为 system prompt 不在
    messages 列表内，但实际占上下文窗口。窗口占比必须含 system 才准确。
    window 传入用户配置的 context_window（比例压缩模式）；window_configured
    区分窗口来源——用户配置值直接标「窗口」，未配置回退保守假设值 128k
    才标「假设窗口」，不把真实配置写成假设口径。

    @author aceFelix
    """
    from agent.core.memory.compactor import estimate_tokens, estimate_text_tokens

    role_counts: dict[str, int] = {}
    role_tokens: dict[str, int] = {}
    for m in messages:
        role_counts[m.role] = role_counts.get(m.role, 0) + 1
        role_tokens[m.role] = role_tokens.get(m.role, 0) + estimate_tokens([m])
    # System Prompt 独立统计（不在 messages 里，但占上下文窗口）
    system_tokens = estimate_text_tokens(system_prompt) if system_prompt else 0
    if system_tokens:
        role_tokens["system"] = role_tokens.get("system", 0) + system_tokens
        role_counts["system"] = role_counts.get("system", 0) + (1 if system_tokens else 0)
    dialog_total = estimate_tokens(messages)
    total = dialog_total + system_tokens
    # 窗口：优先用用户配置的 context_window（比例压缩模式），
    # 未配置时取主流大模型的保守值（128k）。仅用于估算占比，非精确值。
    if not window:
        window = 128000
    pct = (total / window * 100) if window else 0
    # 文案区分窗口来源：用户配置值是真实窗口，只有回退值才叫「假设窗口」。
    # @author aceFelix
    window_label = "窗口" if window_configured else "假设窗口"
    ui.info(f"上下文使用情况（模型: {model}，{window_label} {window:,} tokens）")
    rows = [
        [role, str(role_counts.get(role, 0)), f"{role_tokens.get(role, 0):,}"]
        for role in ["system", "user", "assistant", "tool"]
        if role in role_counts
    ]
    render_table(rows, headers=["角色", "消息数", "tokens"])
    # 「字符估算」与「含 tools schema」两个限定必须写明：估算按字符比例算，
    # 而真实请求还带工具 schema 那一大块（本机实测约占四成），不说明就会被
    # 当成上下文总量的账。@author aceFelix
    ui.info(
        f"合计（字符估算，不含 tools schema）: {len(messages)} 条消息 + system prompt"
        f" / {total:,} tokens / 窗口占比 {pct:.1f}%"
    )
    if measured:
        # 上面各行是按字符比例的估算，只能用来**看构成**；真实占用以 API 实计为准。
        # 两个数并列，避免把估算当账。@author aceFelix
        ui.info(
            f"实计: 最近一次请求输入 {measured:,} tokens（含 tools schema 与 system，"
            f"与 /cost 同一口径）/ 窗口占比 {measured / window * 100:.1f}%"
            if window
            else f"实计: 最近一次请求输入 {measured:,} tokens（与 /cost 同一口径）"
        )
    children = []
    for m in messages[-5:]:
        first_text = ""
        for b in m.content:
            if hasattr(b, "text") and b.text:
                first_text = b.text[:50].replace("\n", " ")
                break
            elif hasattr(b, "name"):  # ToolUseContent
                first_text = f"[工具调用: {b.name}]"
                break
        children.append((f"{m.role}: {first_text}...", None))
    render_tree("最近 5 条消息", children)


def handle_context(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /context。"""
    # 优先使用用户配置的 context_window（比例压缩模式），未配置回退 128k 假设值；
    # window_configured 透传给文案层，配置值不叫「假设窗口」。@author aceFelix
    window = getattr(ctx.loop, "context_window", 0) if getattr(ctx, "loop", None) else 0
    # 实计数与 /cost 同源：最近一次请求的输入 token。有它就报，避免两个命令
    # 对「上下文多大」给出两个数。@author aceFelix
    usage = getattr(getattr(ctx, "loop", None), "session_usage", None)
    measured = int(getattr(usage, "last_input_tokens", 0) or 0)
    _print_context(
        ctx.ui, ctx.messages, ctx.model, ctx.system_prompt,
        window=window or 128000, window_configured=bool(window), measured=measured,
    )
    return True


def _rewind(ui: RichCLI, messages: list[Message], cmd: str) -> None:
    """/rewind [n]: 回退最近 n 条消息（默认 1 条）。纯对话回退。

    保留为 handle_rewind 解析失败时的行为基准；文件回滚联动见 handle_rewind。
    """
    parts = cmd.split()
    n = 1
    if len(parts) > 1:
        try:
            n = int(parts[1])
            if n < 1:
                ui.warn("参数必须 ≥ 1")
                return
        except ValueError:
            ui.warn(f"无效参数: {parts[1]}（应为正整数）")
            return
    if n > len(messages):
        ui.warn(f"消息数不足：当前 {len(messages)} 条，无法回退 {n} 条")
        return
    for _ in range(n):
        messages.pop()
    ui.info(f"已回退 {n} 条消息，当前 {len(messages)} 条")


async def _confirm_restore_files(ui: RichCLI, mgr, cid: str) -> None:
    """列出检查点的回滚影响面，交互确认是否连带回滚工作区文件。

    @author aceFelix
    """
    desc = mgr.describe(cid) or {}
    files = desc.get("files") or []
    untracked = desc.get("untracked") or []
    if files or untracked:
        ui.info("该消息有工作区检查点，回滚将恢复以下文件：")
        _marks = {"M": "修改", "A": "新增", "D": "删除"}
        for f in files[:20]:
            mark = _marks.get(str(f.get("status", "")), str(f.get("status", "")))
            ui.info(f"  [{mark}] {f.get('path', '')}")
        if len(files) > 20:
            ui.info(f"  …… 共 {len(files)} 项改动")
        if untracked:
            ui.info(f"  另有 {len(untracked)} 个新增未跟踪文件将被删除")
    else:
        ui.info("该检查点与工作区无差异，无需回滚文件")
        return
    try:
        answer = await ui.read_user_input_async("同时回滚工作区文件？[y/N] ")
    except Exception:
        answer = ""
    if answer.strip().lower() in ("y", "yes"):
        ok, note = mgr.restore(cid)
        (ui.info if ok else ui.warn)(f"文件回滚：{note}")
    else:
        ui.info("跳过文件回滚，仅回退对话（下次可加 --chat-only 跳过询问）")


async def handle_rewind(ctx: "CommandContext", stripped: str) -> bool:
    """/rewind [n] [--chat-only]: 回退最近 n 条消息，可连带回滚工作区文件。

    回滚目标：回退范围内最早一条带 checkpoint_id 的用户消息的"发出前"状态
    （shadow git 检查点，见 core/checkpoint.py）。无检查点/未启用/--chat-only
    时维持纯对话回退。@author aceFelix
    """
    parts = stripped.split()[1:]
    chat_only = "--chat-only" in parts
    n = 1
    for p in parts:
        if p == "--chat-only":
            continue
        try:
            n = int(p)
        except ValueError:
            ctx.ui.warn(f"无效参数: {p}（应为正整数或 --chat-only）")
            return True
        if n < 1:
            ctx.ui.warn("参数必须 ≥ 1")
            return True
    messages = ctx.messages
    if n > len(messages):
        ctx.ui.warn(f"消息数不足：当前 {len(messages)} 条，无法回退 {n} 条")
        return True

    # 文件回滚联动：从后往前扫，第一条带有效检查点的用户消息即最早目标
    if not chat_only:
        tool_ctx = getattr(ctx, "ctx", None)
        mgr = getattr(tool_ctx, "extra", {}).get("checkpoint_mgr") if tool_ctx else None
        if mgr is not None and mgr.available():
            target_cid = ""
            for m in reversed(messages[-n:]):
                cid = (m.extra or {}).get("checkpoint_id", "")
                if m.role == "user" and cid and mgr.has_checkpoint(cid):
                    target_cid = cid  # 继续往前找更早的
            if target_cid:
                await _confirm_restore_files(ctx.ui, mgr, target_cid)

    for _ in range(n):
        messages.pop()
    ctx.ui.info(f"已回退 {n} 条消息，当前 {len(messages)} 条")
    return True


async def _show_diff(ui: RichCLI, settings: Any, cmd: str) -> None:
    """/diff [path]: 显示工作目录的 git diff。"""
    parts = cmd.split(maxsplit=1)
    path_arg = parts[1].strip() if len(parts) > 1 else ""
    try:
        cmd_args = ["git", "diff", "--color=never"]
        if path_arg:
            cmd_args.append("--")
            cmd_args.append(path_arg)
        proc = await asyncio.create_subprocess_exec(
            *cmd_args,
            cwd=settings.workdir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        diff_text = stdout.decode("utf-8", errors="replace")
        err = stderr.decode("utf-8", errors="replace")
        if not diff_text and not err:
            ui.info("工作区干净，无未提交改动")
            return
        if err and not diff_text:
            ui.warn(f"git diff 失败: {err.strip()}")
            if "not a git repository" in err.lower():
                ui.info("（提示: 当前目录不是 git 仓库，/diff 仅支持 git）")
            return
        render_diff(diff_text)
    except FileNotFoundError:
        ui.warn("找不到 git 命令，请确认 git 已安装并加入 PATH")
    except Exception as e:
        ui.error(f"/diff 执行失败: {type(e).__name__}: {e}")


async def handle_diff(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /diff [path]。"""
    await _show_diff(ctx.ui, ctx.settings, stripped)
    return True


def _doctor(ui: RichCLI, settings: Any, provider, model: str, messages: list[Message]) -> None:
    """/doctor: 系统诊断。检查配置、依赖、日志、迁移状态等。"""
    from agent.core.diag import get_log_path, read_recent_logs
    from agent.config.migrations import list_all_migrations

    ui.info("JARVIS 系统诊断")
    env_rows = [
        ["Python", sys.version.split()[0]],
        ["Platform", platform.platform()],
        ["Working dir", settings.workdir],
        ["Provider", settings.vendor],
        ["Model", model],
        ["Debug", "on" if settings.debug else "off"],
        ["Permissions file", settings.permissions_file or "(未配置)"],
    ]
    render_table(env_rows, headers=["项", "值"], title="环境信息")

    prov_rows = [
        ["Provider 类", type(provider).__name__],
        ["思考模式", "on" if provider.is_thinking_enabled() else "off"],
        ["模型", model],
    ]
    render_table(prov_rows, headers=["项", "值"], title="Provider 状态")

    # 配置文件是否存在。2026-11-05 实修：main 拆分那次重构把 `from pathlib import Path`
    # 弄丢了，而此前没有任何用例真的执行过 `_doctor` 的函数体（只测了路由），于是
    # `/doctor` 在 REPL 里直接 NameError 崩掉整个会话。改这个函数请先跑
    # tests/commands/test_doctor_command.py。
    # @author aceFelix
    user_cfg = Path.home() / ".jarvis" / "settings.toml"
    # 模型域配置（2026-09 拆分到 models.toml，密钥与模型定义同处）
    models_cfg = Path.home() / ".jarvis" / "models.toml"
    if not models_cfg.exists():
        models_cfg = Path.home() / ".my-agent" / "models.toml"
    cfg_rows = [
        ["用户配置", "存在" if user_cfg.exists() else "不存在（用默认值）"],
        [
            "模型配置",
            str(models_cfg) if models_cfg.exists() else "未拆分（模型键仍在 settings.toml）",
        ],
        ["API key", mask_key(settings.api_key)],
        ["Base URL", settings.base_url or "(默认)"],
    ]
    render_table(cfg_rows, headers=["项", "状态"], title="配置")

    migrations = list_all_migrations()
    if migrations:
        mig_rows = [
            [mid, desc, "已执行" if done else "待执行"]
            for mid, desc, done in migrations
        ]
        render_table(mig_rows, headers=["ID", "描述", "状态"], title="配置迁移")
    else:
        ui.info("迁移: 无待执行迁移")

    log_path = get_log_path()
    if log_path and log_path.exists():
        recent = read_recent_logs(max_lines=5)
        if recent:
            render_panel("\n".join(recent), title=f"最近 5 条诊断日志 ({log_path.name})")
        else:
            ui.info(f"诊断日志: 空 ({log_path})")
    else:
        ui.info("诊断日志: 尚未生成")

    sess_rows = [
        ["消息数", str(len(messages))],
        ["对话轮数", "(请用 /cost 查看)"],
    ]
    render_table(sess_rows, headers=["项", "值"], title="当前会话")

    _doctor_recovery(ui, settings)


def _doctor_recovery(ui: RichCLI, settings: Any) -> None:
    """/doctor 子面板：展示工具错误自愈统计与建议。"""
    from agent.core.error_recovery import RecoveryTelemetry, _CATEGORY_REASONS

    telemetry = RecoveryTelemetry()
    summary = telemetry.get_summary()
    ui.info("工具错误自愈")
    state_rows = [
        ["总开关", "开启" if settings.enable_tool_self_healing else "关闭"],
        ["最大重试", str(settings.tool_retry_max)],
        ["退避基数", f"{settings.tool_retry_backoff_base}s"],
        ["最大退避", f"{settings.tool_retry_backoff_max}s"],
        ["历史事件", str(summary["total_incidents"])],
        ["已自愈", str(summary["resolved"])],
        ["未恢复", str(summary["unresolved"])],
    ]
    render_table(state_rows, headers=["项", "值"], title="自愈配置")

    if summary["by_category"]:
        cat_rows = [
            [_CATEGORY_REASONS.get(cat, cat), str(cnt)]
            for cat, cnt in sorted(summary["by_category"].items(), key=lambda x: -x[1])
        ]
        render_table(cat_rows, headers=["错误类型", "次数"], title="错误分布")
        top = telemetry.top_category()
        if top:
            ui.warn(f"高频错误类型: {_CATEGORY_REASONS.get(top, top)}，建议检查相关依赖/网络/配置")

    recent = telemetry.get_recent(5)
    if recent:
        recent_rows = [
            [
                i.tool_name,
                _CATEGORY_REASONS.get(i.category.value, i.category.value),
                "成功" if i.resolved else "失败",
                str(i.attempts),
                i.message,
            ]
            for i in recent
        ]
        render_table(recent_rows, headers=["工具", "错误", "结果", "重试", "说明"], title="最近 5 次自愈")


def handle_doctor(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /doctor。"""
    _doctor(ctx.ui, ctx.settings, ctx.provider, ctx.model, ctx.messages)
    return True


async def _toggle_plan(ui: RichCLI, settings: Any, ctx: Any) -> None:
    """/plan —— 切换规划模式。"""
    current = ctx.permission_mode
    if current == "plan":
        prev = ctx.extra.pop("_plan_mode_previous", "default")
        ctx.permission_mode = prev
        ctx.extra.pop("_plan_mode_entered", None)
        plan_content = ctx.extra.pop("_plan_content", None)
        ui.info(f"已退出规划模式，权限恢复为: {prev}")
        if plan_content:
            ui.info(f"方案内容已保留在上下文中（{len(plan_content)} 字符）")
    else:
        ctx.extra["_plan_mode_entered"] = True
        ctx.extra["_plan_mode_previous"] = current
        ctx.permission_mode = "plan"
        ui.info("已进入规划模式（只读）。")
        ui.info("调研完整后，用 ExitPlanMode 提交方案，或用 /plan 切回。")


async def handle_plan(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /plan。"""
    await _toggle_plan(ctx.ui, ctx.settings, ctx.ctx)
    return True


def _toggle_thinking(
    ui: RichCLI,
    settings: Any,
    provider,
    loop: QueryLoop,
    registry: Any,
    raw: str,
    model: str = "",
) -> None:
    """/think [on|off|low|medium|high] —— 开关或调节深度思考强度。

    ``model`` 必须是**当前运行**的模型（/model 切换后以 ctx.model 为准）；
    若退回 ``settings.model``，切过模型后会拿配置默认模型判能力，提示就错了。

    @author aceFelix
    @updated 2026-12-08
    """
    current = getattr(provider, '_enable_thinking', True)

    parts = raw.split(maxsplit=1)
    if len(parts) == 1:
        new_state = not current
        effort = "on" if new_state else "off"
    else:
        arg = parts[1].strip().lower()
        # 模糊前缀匹配：l/m/h/on/off 均可辨认；数字速记 1/2/3 = low/medium/high。
        # "o" 同时命中 on/off、其余无唯一命中 → 提示歧义/无效并列出全部档位。
        # @author aceFelix
        if arg in ("on", "true", "enable"):
            new_state, effort = True, "on"
        elif arg in ("off", "0", "false", "disable"):
            new_state, effort = False, "off"
        elif arg in ("low", "medium", "high"):
            # 强度档位：开启思考并记录档位，后端按厂商 THINKING_CONFIGS 翻译
            new_state, effort = True, arg
        elif arg in ("1", "2", "3"):
            new_state, effort = True, {"1": "low", "2": "medium", "3": "high"}[arg]
        else:
            hits = [e for e in ("on", "off", "low", "medium", "high") if e.startswith(arg)]
            if len(hits) == 1:
                new_state, effort = True, hits[0]
            else:
                ui.warn(
                    f"用法: /think on|off|low|medium|high（支持模糊前缀，如 /think l；"
                    f"1/2/3 = low/medium/high；当前: {'开' if current else '关'}）"
                )
                return

    # 经 loop 统一入口设置（同步 provider 并记录覆盖，故障转移/切模型后不丢）
    loop.set_thinking_effort(effort)
    settings.enable_thinking = new_state
    settings.thinking_effort = effort

    # 统一走 compose_system_prompt：上两行已把 enable_thinking 落到 settings，这里现读即可；
    # 末尾的 system_prompt_append 段由它一并拼上，不再在此手抄。
    loop._system = compose_system_prompt(settings, registry)

    # 关不掉思考的模型（MiniMax M4/M3.1、Kimi K3 等始终推理）不能回执「已关」，
    # 否则用户以为关了、实际只是被降档。@author aceFelix @since 2026-12-08
    can_off = True
    if not new_state and hasattr(provider, "can_disable_thinking"):
        runtime_model = model or getattr(settings, "model", "") or ""
        can_off = provider.can_disable_thinking(runtime_model)

    if not new_state and not can_off:
        ui.warn("当前模型不支持关闭思考（始终推理），已降到最低档 low")
    else:
        ui.info(f"深度思考: {'✅ ' + effort if new_state else '❌ 关'}")


def handle_think(ctx: "CommandContext", stripped: str) -> bool:
    """处理 /think [on|off|low|medium|high]（参数支持模糊前缀）。"""
    _toggle_thinking(
        ctx.ui, ctx.settings, ctx.provider, ctx.loop, ctx.registry, stripped,
        model=getattr(ctx, "model", "") or "",
    )
    return True
