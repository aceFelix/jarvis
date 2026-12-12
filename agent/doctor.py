"""依赖健康检查模块（``jarvis --doctor``）。

一键检查 J.A.R.V.I.S 当前架构需要的依赖与配置是否就绪：

1. 核心运行时依赖与 LLM SDK；
2. 可选能力包（语音、GUI、浏览器、MCP、摄像头、视觉、常驻托盘、主动感知、微信）；
3. 系统级依赖：Python、pip、uv、Playwright 浏览器与麦克风权限提示；
4. 配置状态：模型/API Key、权限、用户身份、MCP 配置与常驻开关。

这里的“LLM SDK”不是厂商列表：DashScope、DeepSeek、MiniMax 等兼容接口共用
``openai`` SDK；``dashscope`` 包只负责语音 TTS/STT。输出不显示任何敏感信息。

@author aceFelix
@since 2026-12-11
"""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import sys
import tomllib
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.text import Text

# Python 包检查表：(功能, import 名, extras 组)
# extras 组对应 pyproject.toml [project.optional-dependencies] 中的分组名，
# “核心依赖” 表示是主依赖（pyproject.toml dependencies），无需 extras 安装。
# 注意：这里是 SDK/运行时依赖，不是厂商清单。DashScope、DeepSeek、MiniMax
# 等 OpenAI 兼容接口共用 openai；dashscope 包只用于语音 TTS/STT。
_PKG_CHECKS: list[tuple[str, str, str]] = [
    # 核心运行时依赖
    ("核心运行时", "pydantic", "核心依赖"),
    ("核心运行时", "pydantic_settings", "核心依赖"),
    ("核心运行时", "rich", "核心依赖"),
    ("核心运行时", "prompt_toolkit", "核心依赖"),
    ("核心运行时", "yaml", "核心依赖"),
    ("核心运行时", "websockets", "核心依赖"),
    ("核心运行时", "bs4", "核心依赖"),
    # LLM SDK（不是厂商清单）
    ("LLM SDK", "anthropic", "核心依赖"),
    ("LLM SDK", "openai", "核心依赖"),
    ("LLM SDK", "zai", "核心依赖"),
    # 语音 TTS/STT 与语音打断
    ("语音 TTS/STT", "dashscope", "voice"),
    ("语音 TTS/STT", "pyaudio", "voice"),
    ("语音 TTS/STT", "aec_audio_processing", "voice"),
    ("语音 TTS/STT", "numpy", "voice"),
    ("语音唤醒/打断", "pypinyin", "voice"),
    ("语音唤醒/打断", "keyboard", "daemon"),
    # GUI 操作与图像处理
    ("GUI 操作", "pyautogui", "gui"),
    ("图像处理", "PIL", "gui"),
    ("GUI 操作", "pywinauto", "gui"),
    ("GUI 操作", "pygetwindow", "gui"),
    # 浏览器
    ("浏览器", "playwright", "browser"),
    # MCP
    ("MCP", "mcp", "mcp"),
    # 摄像头与视觉监控
    ("摄像头/视觉", "cv2", "camera"),
    ("视觉监控", "mediapipe", "vision"),
    ("视觉监控", "paddleocr", "vision"),
    ("视觉监控", "paddle", "vision"),
    # 常驻托盘（当前桌面入口；旧的 pywebview 窗口已退役）
    ("常驻托盘", "PySide6", "resident"),
    # 主动感知与系统集成
    ("系统监控", "psutil", "daemon"),
    ("Windows 系统集成", "win32com", "daemon"),
    # 微信
    ("微信", "aiohttp", "wechat"),
    ("微信", "qrcode", "wechat"),
]

# 只在对应平台安装的包，避免 Linux/macOS 上把 Windows 专属依赖误报为缺失。
_WINDOWS_ONLY_IMPORTS = frozenset({"win32com", "pywinauto"})
_DARWIN_SKIP_IMPORTS = frozenset({"keyboard"})
_LINUX_SKIP_IMPORTS = frozenset({"pygetwindow"})


def _pkg_applicable(import_name: str) -> bool:
    """判断依赖是否适用于当前平台（不适用则不计入 doctor 总数）。"""
    system = platform.system()
    return (
        (import_name not in _WINDOWS_ONLY_IMPORTS or system == "Windows")
        and (import_name not in _DARWIN_SKIP_IMPORTS or system != "Darwin")
        and (import_name not in _LINUX_SKIP_IMPORTS or system != "Linux")
    )


LLM_SDK_NOTE = (
    "说明：LLM SDK 不是厂商列表。DashScope/DeepSeek/MiniMax 等兼容接口共用 openai；"
    "dashscope 仅用于语音 TTS/STT。"
)


# 安装命令模板：extras 组 → pip install 命令片段
# 核心依赖无需安装命令；其余按 extras 名拼接 pip install "jarvis-agent[<extras>]"。
_EXTRAS_INSTALL_TEMPLATE = 'pip install "jarvis-agent[{extras}]"'


def _is_pkg_available(import_name: str) -> bool:
    """用 importlib.util.find_spec 探测包是否可导入。

    不实际执行 import，避免触发未安装包的副作用日志
    （例如 pyaudio 缺 portaudio 库时直接 import 会打印 ALSA 警告）。

    @param import_name: 顶层模块名（如 "cv2"、"PIL"、"zai_sdk"）
    @return True 表示已安装且 find_spec 找到，False 表示未安装
    """
    try:
        # find_spec 返回 ModuleSpec 或 None；None 即未找到该包
        spec = importlib.util.find_spec(import_name)
        return spec is not None
    except (ImportError, ValueError):
        # 某些包名在 find_spec 阶段可能抛 ImportError（如命名空间包冲突）
        return False


def _build_pkg_rows() -> list[tuple[str, str, str, str]]:
    """构造 Python 包检查表格的行数据。

    @return 行列表，每行四元素：(功能, 包名, 状态文本, 安装命令)
    """
    rows: list[tuple[str, str, str, str]] = []
    for feature, pkg, extras in _PKG_CHECKS:
        if not _pkg_applicable(pkg):
            continue
        ok = _is_pkg_available(pkg)
        if ok:
            status = "[green]✓ 已安装[/green]"
            # 已安装也给出明确回执，避免表格最后一列看起来像漏了命令。
            install_cmd = "无需安装"
        else:
            status = "[red]✗ 未安装[/red]"
            # 核心依赖缺失属于异常情况，提示重装主包
            if extras == "核心依赖":
                install_cmd = 'pip install "jarvis-agent" --force-reinstall'
            else:
                install_cmd = _EXTRAS_INSTALL_TEMPLATE.format(extras=extras)
        rows.append((feature, pkg, status, install_cmd))
    return rows


def _check_python_version() -> tuple[bool, str]:
    """检查 Python 版本是否 >= 3.11（pyproject.toml requires-python）。

    @return (是否通过, 说明文本)
    """
    major, minor = sys.version_info[:2]
    py_ver_str = f"Python {major}.{minor}.{sys.version_info[2]}"
    if (major, minor) >= (3, 11):
        return True, f"{py_ver_str}，满足 >=3.11"
    return False, f"{py_ver_str}，不满足 >=3.11，请升级 Python"


def _check_cli_tool(name: str) -> bool:
    """检查某个命令行工具（pip/uv 等）是否在 PATH 中可用。

    @param name: 工具名（如 "pip"、"uv"）
    @return True 表示 PATH 中能找到
    """
    return shutil.which(name) is not None


def _check_playwright_browsers() -> tuple[bool, str]:
    r"""检查 Playwright 浏览器是否已下载。

    Playwright 浏览器默认安装在用户缓存目录：
    - Windows: %USERPROFILE%\AppData\Local\ms-playwright
    - macOS/Linux: ~/.cache/ms-playwright

    @return (是否安装, 说明文本)
    """
    system = platform.system()
    if system == "Windows":
        # Windows 下 Playwright 浏览器缓存路径
        local_appdata = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        cache_dir = Path(local_appdata) / "ms-playwright"
    else:
        cache_dir = Path.home() / ".cache" / "ms-playwright"

    if not cache_dir.exists():
        return False, f"未找到 {cache_dir}，运行: playwright install"

    # 目录里有子目录才算真正装了浏览器（chromium-*/firefox-*/webkit-*）
    try:
        subdirs = [p for p in cache_dir.iterdir() if p.is_dir()]
    except OSError:
        return False, f"无法读取 {cache_dir}"

    if not subdirs:
        return False, f"{cache_dir} 为空，运行: playwright install"

    browser_names = ", ".join(sorted(p.name for p in subdirs))
    return True, f"已安装: {browser_names}"


def _build_system_rows() -> list[tuple[str, str, str]]:
    """构造系统级依赖检查表格的行数据。

    @return 行列表，每行三元素：(检查项, 状态文本, 说明文本)
    """
    rows: list[tuple[str, str, str]] = []

    # Python 版本
    py_ok, py_msg = _check_python_version()
    py_status = "[green]✓[/green]" if py_ok else "[red]✗[/red]"
    major, minor = sys.version_info[:2]
    rows.append((f"Python {major}.{minor}.{sys.version_info[2]}", py_status, py_msg))

    # pip
    pip_ok = _check_cli_tool("pip")
    pip_status = "[green]✓[/green]" if pip_ok else "[red]✗[/red]"
    pip_msg = "可用" if pip_ok else "未找到 pip，请检查 Python 安装"
    rows.append(("pip", pip_status, pip_msg))

    # uv（推荐）
    uv_ok = _check_cli_tool("uv")
    uv_status = "[green]✓[/green]" if uv_ok else "[yellow]✗[/yellow]"
    uv_msg = "可用（推荐）" if uv_ok else "推荐安装: pip install uv"
    rows.append(("uv", uv_status, uv_msg))

    # Playwright 浏览器
    pw_ok, pw_msg = _check_playwright_browsers()
    pw_status = "[green]✓[/green]" if pw_ok else "[red]✗[/red]"
    rows.append(("Playwright 浏览器", pw_status, pw_msg))

    # 麦克风权限（仅提示，不实际检测）
    rows.append(("麦克风权限", "[blue]ℹ[/blue]", "请确认系统已授予 Python 麦克风访问权限（仅提示，不实际检测）"))

    return rows


def _check_settings_toml() -> tuple[bool, str, Path | None]:
    """检查用户级配置文件是否存在（settings.toml 或模型域 models.toml）。

    检查 ~/.jarvis/（兼容回退 ~/.my-agent/）。2026-09 模型域拆分为 models.toml
    （模型选择/密钥/自定义模型），两者任一存在都不算缺失。

    @return (是否存在, 说明文本, settings.toml 路径，缺失为 None)
    """
    user_cfg = Path.home() / ".jarvis" / "settings.toml"
    if user_cfg.exists():
        return True, f"已存在: {user_cfg}", user_cfg
    # 兼容旧路径
    legacy_cfg = Path.home() / ".my-agent" / "settings.toml"
    if legacy_cfg.exists():
        return True, f"已存在（旧路径）: {legacy_cfg}", legacy_cfg
    # 只有 models.toml（模型配置已拆分，其余走默认值）也算已初始化
    for models_cfg in (Path.home() / ".jarvis" / "models.toml", Path.home() / ".my-agent" / "models.toml"):
        if models_cfg.exists():
            return True, f"未见 settings.toml，模型配置在: {models_cfg}", None
    return False, "未找到，运行: jarvis --init", None


def _check_api_key(settings_path: Path | None) -> tuple[bool, str]:
    """检查配置文件中是否配置了 api_key（不显示 key 内容）。

    依次查常见环境变量与用户级配置文件；2026-09 起模型密钥随模型配置住在
    models.toml，settings.toml 仍兼容（老配置未迁移时照常生效）。
    仅判断"已配置/未配置"，绝不输出 key 本身。

    @return (是否配置, 说明文本)
    """
    # 1. 先查环境变量（DASHSCOPE_API_KEY / OPENAI_API_KEY 等常见厂商）
    env_keys = [
        "DASHSCOPE_API_KEY",
        "OPENAI_API_KEY",
        "DEEPSEEK_API_KEY",
        "ZAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "KIMI_API_KEY",
        "MINIMAX_API_KEY",
        "MIMO_API_KEY",
        "JARVIS_API_KEY",
    ]
    for env_name in env_keys:
        val = os.environ.get(env_name, "").strip()
        if val:
            return True, f"已配置（环境变量 {env_name}）"

    # 2. 查配置文件中的 api_key（模型域 models.toml 优先，兼容 settings.toml）
    home = Path.home()
    candidates: list[Path] = []
    for d in (home / ".jarvis", home / ".my-agent"):
        candidates.append(d / "models.toml")
        candidates.append(d / "settings.toml")
    if settings_path is not None and settings_path not in candidates:
        candidates.insert(0, settings_path)
    for path in dict.fromkeys(candidates):
        msg = _api_key_in_file(path)
        if msg:
            return True, msg

    return False, "未配置，运行: jarvis --init 或设置环境变量"


def _api_key_in_file(path: Path) -> str | None:
    """读单个配置文件，返回其中 api_key 的说明文本；未命中返回 None。

    分别认顶层 api_key 与 [realtime_talk].api_key（DashScope 实时语音专用）；
    解析失败只提示格式问题，绝不把异常信息（可能含 key）透出。
    """
    if not path.exists():
        return None
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except (OSError, ValueError):
        # 解析失败视为未配置（避免把异常栈当 key 泄露）
        return f"{path.name} 解析失败，请检查格式"

    if str(data.get("api_key", "")).strip():
        return f"已配置（{path.name} [api_key]）"

    realtime = data.get("realtime_talk", {})
    if isinstance(realtime, dict) and str(realtime.get("api_key", "")).strip():
        return f"已配置（{path.name} [realtime_talk.api_key]）"

    return None


def _check_permissions_yaml() -> tuple[bool, str]:
    """检查 permissions.yaml 是否存在。

    查找路径：
    1. ~/.jarvis/configs/permissions.yaml（用户级）
    2. 项目级 configs/permissions.yaml（随包分发，作为兜底默认规则）

    @return (是否存在, 说明文本)
    """
    # 用户级
    user_perm = Path.home() / ".jarvis" / "configs" / "permissions.yaml"
    if user_perm.exists():
        return True, f"已存在: {user_perm}"

    # 项目级：尝试在 agent 包的同级目录找 configs/permissions.yaml
    # agent 包路径：agent/__init__.py 的父目录是 agent/，再上一层是项目根
    try:
        agent_pkg_dir = Path(__file__).resolve().parent
        project_root = agent_pkg_dir.parent
        project_perm = project_root / "configs" / "permissions.yaml"
        if project_perm.exists():
            return True, f"使用项目级默认规则: {project_perm}"
    except OSError:
        pass

    # 没有自定义权限文件也没关系：PermissionChecker 内置了硬编码的"危险目录拒绝"规则
    return True, "未找到自定义权限文件，使用内置默认规则（危险目录拒绝）"


def _read_toml(path: Path) -> dict:
    """读取 TOML；文件不存在或格式错误时返回空字典（不泄露解析异常）。"""
    if not path.is_file():
        return {}
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _model_summary() -> tuple[bool, str]:
    """读取当前模型摘要（只显示厂商/协议/模型，不显示任何密钥）。"""
    home = Path.home()
    for path in (home / ".jarvis" / "models.toml", home / ".jarvis" / "settings.toml",
                 home / ".my-agent" / "models.toml", home / ".my-agent" / "settings.toml"):
        data = _read_toml(path)
        model = data.get("last_model") or data.get("model")
        vendor = data.get("vendor")
        sdk = data.get("provider_sdk")
        if any(value for value in (model, vendor, sdk)):
            return True, (
                f"{path.name}: vendor={vendor or '-'} / provider_sdk={sdk or '-'} / "
                f"model={model or '-'}"
            )
    return False, "未配置，运行: jarvis --init"


def _resident_status() -> tuple[bool, str]:
    """读取 [resident].enabled；未配置视为关闭（不把默认关闭当异常）。"""
    home = Path.home()
    for path in (home / ".jarvis" / "settings.toml", home / ".my-agent" / "settings.toml"):
        resident = _read_toml(path).get("resident")
        if isinstance(resident, dict) and "enabled" in resident:
            enabled = bool(resident.get("enabled"))
            return enabled, f"{path.name}: [resident].enabled={str(enabled).lower()}"
    return False, "未配置（默认关闭，不影响终端使用）"


def _optional_file_status(path: Path, missing: str) -> tuple[str, str]:
    """可选配置文件状态：存在显示路径，缺失只给提示，不计为失败。"""
    if path.is_file():
        return "[green]✓[/green]", f"已存在: {path}"
    return "[blue]ℹ[/blue]", missing


def _build_config_rows() -> list[tuple[str, str, str]]:
    """构造配置检查表格的行数据。

    @return 行列表，每行三元素：(检查项, 状态文本, 说明文本)
    """
    rows: list[tuple[str, str, str]] = []

    # settings.toml
    cfg_ok, cfg_msg, cfg_path = _check_settings_toml()
    cfg_status = "[green]✓[/green]" if cfg_ok else "[red]✗[/red]"
    rows.append(("settings.toml", cfg_status, cfg_msg))

    # models.toml（2026-09 模型域拆分：模型选择/密钥/可选模型/自定义模型）
    models_path = Path.home() / ".jarvis" / "models.toml"
    if not models_path.exists():
        models_path = Path.home() / ".my-agent" / "models.toml"
    if models_path.exists():
        rows.append(("models.toml", "[green]✓[/green]", f"已存在: {models_path}"))
    else:
        rows.append(("models.toml", "[yellow]ℹ[/yellow]", "未使用（模型配置可留在 settings.toml，首次切换模型时自动生成）"))

    # 当前模型摘要（厂商/协议/模型，不显示 key）
    model_ok, model_msg = _model_summary()
    rows.append(("模型配置", "[green]✓[/green]" if model_ok else "[blue]ℹ[/blue]", model_msg))

    # API Key
    key_ok, key_msg = _check_api_key(cfg_path)
    key_status = "[green]✓[/green]" if key_ok else "[red]✗[/red]"
    rows.append(("API Key", key_status, key_msg))

    # permissions.yaml
    perm_ok, perm_msg = _check_permissions_yaml()
    perm_status = "[green]✓[/green]" if perm_ok else "[red]✗[/red]"
    rows.append(("permissions.yaml", perm_status, perm_msg))

    # 用户身份档案（2.8+ 首启引导写入）
    user_status, user_msg = _optional_file_status(
        Path.home() / ".jarvis" / "user.json", "未设置（首次交互启动会询问）"
    )
    rows.append(("用户身份", user_status, user_msg))

    # MCP 配置文件；连接状态由 /mcp 与 /health caps 检查，不在 doctor 里联网
    mcp_status, mcp_msg = _optional_file_status(
        Path.home() / ".jarvis" / "mcp.json", "未配置（可运行 /mcp 管理）"
    )
    rows.append(("MCP 配置", mcp_status, mcp_msg))

    # 常驻托盘开关
    resident_ok, resident_msg = _resident_status()
    rows.append(("常驻托盘", "[green]✓[/green]" if resident_ok else "[blue]ℹ[/blue]", resident_msg))

    return rows


def _render_pkg_table(console: Console, rows: list[tuple[str, str, str, str]]) -> tuple[int, int]:
    """渲染 Python 包状态表格，返回 (通过数, 总数)。

    @param console: rich Console 实例
    @param rows: 包检查行数据
    @return (通过数, 总数)
    """
    table = Table(title="📦 Python 包状态", show_lines=False, expand=True)
    table.add_column("功能", style="cyan", no_wrap=True)
    table.add_column("包名", style="white")
    table.add_column("状态", no_wrap=True)
    table.add_column("安装命令", style="yellow")

    passed = 0
    for feature, pkg, status, install_cmd in rows:
        # 状态列有意使用 rich markup（如 [green]✓ 已安装[/green]），需按 markup 渲染；
        # 但安装命令含 extras 方括号（如 "jarvis-agent[voice]"），若按 markup 解析
        # 方括号会被当成样式标签剥掉，显示成 "jarvis-agent"。故用 Text 强制字面渲染。
        table.add_row(feature, pkg, status, Text(install_cmd))
        if "已安装" in status:
            passed += 1

    console.print(table)
    return passed, len(rows)


def _render_table_three_col(
    console: Console, title: str, rows: list[tuple[str, str, str]]
) -> tuple[int, int]:
    """渲染三列检查表格（检查项/状态/说明），返回 (通过数, 总数)。

    通用渲染器，用于系统级依赖表和配置状态表。

    @param console: rich Console 实例
    @param title: 表格标题
    @param rows: 行数据 (检查项, 状态, 说明)
    @return (通过数, 总数)
    """
    table = Table(title=title, show_lines=False, expand=True)
    table.add_column("检查项", style="cyan", no_wrap=True)
    table.add_column("状态", no_wrap=True)
    table.add_column("说明", style="white")

    passed = 0
    for item, status, desc in rows:
        table.add_row(item, status, desc)
        # 只有红/黄叉（✗）算"失败"；绿勾（✓）和蓝 i（ℹ 仅提示）都算通过
        # 这样麦克风权限等纯提示项不会让 doctor 永远返回非零退出码
        if "✗" not in status:
            passed += 1

    console.print(table)
    return passed, len(rows)


def run_doctor() -> int:
    """执行依赖健康检查并输出结果。

    渲染三张 rich 表格：Python 包状态、系统级依赖、配置状态，
    末尾汇总通过率。退出码：0=全部通过，1=有缺失项。

    @return 退出码（0=全通过，1=有缺失）
    """
    # 本函数是唯二入口（`jarvis --doctor` 与 `python -m agent.doctor`）的公共落点，
    # 在这里再上一道编码兜底：`python -m agent.doctor > log.txt` 不经过 main()，
    # 而下面表格标题带的 emoji 在 cp936 管道上会抛 UnicodeEncodeError（2026-11-10 实修）。
    # 幂等，和 main() 里那次重复调用无副作用。@author aceFelix
    from agent.core.stdio import make_stdio_crash_proof

    make_stdio_crash_proof()

    console = Console()

    # 顶部标题
    console.print()
    console.print("[bold blue]J.A.R.V.I.S 依赖健康检查[/bold blue]")
    console.print("[blue]═" * 60 + "[/blue]")
    console.print(f"[dim]{LLM_SDK_NOTE}[/dim]")
    console.print()

    # 1. Python 包状态
    pkg_rows = _build_pkg_rows()
    pkg_passed, pkg_total = _render_pkg_table(console, pkg_rows)

    # 2. 系统级依赖
    console.print()
    sys_rows = _build_system_rows()
    sys_passed, sys_total = _render_table_three_col(console, "🔧 系统级依赖", sys_rows)

    # 3. 配置状态
    console.print()
    cfg_rows = _build_config_rows()
    cfg_passed, cfg_total = _render_table_three_col(console, "⚙️ 配置状态", cfg_rows)

    # 汇总
    total = pkg_total + sys_total + cfg_total
    passed = pkg_passed + sys_passed + cfg_passed
    missing = total - passed

    console.print()
    if missing == 0:
        console.print(f"[bold green]✓ 总结: {passed}/{total} 项全部通过[/bold green]")
        return 0
    else:
        console.print(
            f"[bold yellow]⚠ 总结: {passed}/{total} 项通过，{missing} 项缺失或异常[/bold yellow]"
        )
        return 1


if __name__ == "__main__":
    sys.exit(run_doctor())
