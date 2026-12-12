"""安装器脚本契约：禁止在 {app} 初始化前展开它。

Inno 的 ``{app}`` 常量在“选择目录页”（wpSelectDir）之后才可用；
在 ``InitializeSetup`` / ``InitializeWizard`` 中展开会抛
``An attempt was made to expand the "app" constant before it was initialized``
（实机 2.6.6/2.6.7 连续踩中，见 docs/fixlogs/installer/
installer-initialize-setup-app-constant-fix.md）。

该测试直接扫模板文本，成本零、能在 CI 拦住同类回归。

@author aceFelix
@since 2026-12-05
"""

from __future__ import annotations

from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "packaging" / "installer" / "jarvis-setup.iss.in"


def _template() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def _procedure_body(text: str, header: str) -> str:
    """取 ``header`` 开始到下一个顶层 ``procedure``/``function`` 之前的正文。"""
    start = text.index(header)
    rest = text[start + len(header) :]
    end = len(rest)
    for marker in ("\nprocedure ", "\nfunction "):
        pos = rest.find(marker)
        if pos != -1:
            end = min(end, pos)
    return rest[:end]


def _strip_line_comments(text: str) -> str:
    """去掉 Pascal ``//`` 行注释，避免注释里的 {app} 误报。"""
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


def test_no_initialize_setup_with_app_constant():
    """InitializeSetup 不得展开 {app}（2.6.6 的启动崩溃根因）；允许无 {app} 的等待逻辑。"""
    text = _template()
    if "function InitializeSetup" not in text:
        return
    body = _procedure_body(text, "function InitializeSetup(): Boolean;")
    assert "ExpandConstant('{app}')" not in body
    assert "{app}" not in body


def test_initialize_wizard_never_expands_app():
    """InitializeWizard 阶段 {app} 仍不可用，正文里不得出现。"""
    body = _procedure_body(_template(), "procedure InitializeWizard();")
    code = _strip_line_comments(body)
    assert "{app}" not in code
    assert "ExpandConstant('{app}')" not in code


def test_is_upgrade_computed_in_write_bootstrap_args():
    """IsUpgrade 只能在真正生成 bootstrap 参数时计算（目录页之后）。"""
    text = _template()
    body = _procedure_body(text, "procedure WriteBootstrapArgs(var Args: String);")
    assert "IsUpgrade := FileExists" in body

    # 初始化与目录页事件都不允许提前展开 {app}
    for header in (
        "procedure InitializeWizard();",
        "procedure CurPageChanged(CurPageID: Integer);",
    ):
        code = _strip_line_comments(_procedure_body(text, header))
        assert "ExpandConstant('{app}')" not in code


def test_deinitialize_setup_expands_app_inside_try():
    """选择目录页之前退出时，{app} 仍不可用，必须容错。"""
    body = _procedure_body(_template(), "procedure DeinitializeSetup();")
    assert "try" in body and "except" in body


def test_bootstrap_payload_creates_missing_appdir():
    """依赖页早于 [Files] 执行；目录不存在时必须创建并检查复制结果，不能空转卡死。"""
    body = _procedure_body(_template(), "procedure ExtractBootstrapPayload();")
    assert "ForceDirectories(AppDir)" in body
    assert "Cannot create install directory" in body
    assert "Cannot copy bootstrap.ps1" in body
    assert "Cannot copy uv.exe" in body


def test_failed_upgrade_does_not_delete_existing_install():
    """失败/取消的升级不得清理已有安装，否则旧安装器会把 runtime 一起删掉。"""
    body = _procedure_body(_template(), "procedure DeinitializeSetup();")
    assert "HadExistingInstall" in body
    assert "install.json" in body
    assert "if not HadExistingInstall then" in body


def test_python_archive_has_proxy_and_retry_fallback():
    """镜像/GitHub 失败时要继续尝试代理并重试，不能直接卡死。"""
    boot = (TEMPLATE.parent / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "ghproxy.net" in boot
    assert "attempt $attempt/2" in boot
    assert "all mirrors unreachable" in boot
    # Windows PowerShell 5.1 不允许注释夹在数组元素之间；否则脚本启动即退出，
    # 安装器只会停在“正在启动…”且没有 bootstrap.log。
    start = boot.index("$urls = @(")
    end = boot.index("\n    )", start)
    assert "#" not in boot[start:end]


def test_cancel_uses_async_cleanup():
    """取消时不得同步 DelTree（会卡住窗口），改用后台 cmd 延迟删除。"""
    text = _template()
    assert "procedure ScheduleCleanup(Dir: String);" in text
    body = _procedure_body(text, "procedure DeinitializeSetup();")
    assert "ScheduleCleanup(AppDir)" in body
    assert "DelTree(AppDir" not in body


def test_kernel_choice_page_and_system_browser_support():
    """安装器提供内核选择（自动/Edge/Chrome/Chromium/Firefox），并传递 -Kernel。"""
    text = _template()
    for token in ("KernelPage", "KernelEdge", "KernelChrome", "KernelFirefox", "' -Kernel '"):
        assert token in text
    # 依赖页必须排在内核页之后：同一 AfterID 时后建页面会插到前面（2.6.19 实测 bug）
    assert "CreateCustomPage(KernelPage.ID" in text
    assert "CreateCustomPage(wpSelectTasks, Txt('Installing" not in text
    boot = (TEMPLATE.parent / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "Find-BrowserExe" in boot
    assert "--only-shell" in boot
    assert "'msedge'" in boot and "'chrome'" in boot


def test_silent_upgrade_waits_for_parent_pid():
    """安装器必须支持 /WAITPID，在旧进程退出前不覆盖 runtime。"""
    text = _template()
    assert "WaitForParentExit" in text
    assert "'/WAITPID='" in text or "/WAITPID=" in text
    assert "WaitForSingleObject(Handle" in text


def test_installer_refreshes_icon_cache():
    """安装后必须通知外壳刷新图标缓存，否则桌面快捷方式仍显示旧图标。"""
    text = _template()
    assert "procedure SHChangeNotify" in text
    assert "procedure RefreshIconCache();" in text
    assert "SHChangeNotify($08000000" in text
    assert "ie4uinit.exe" in text


def test_uv_cache_defaults_to_install_dir_and_uninstalls_it():
    """uv 缓存默认放安装目录，卸载随 {app} 清理；不可写时保留旧目录回退。"""
    text = _template()
    boot = (TEMPLATE.parent / "bootstrap.ps1").read_text(encoding="utf-8")
    assert 'Name: "{app}\\uv-cache"' in text
    assert "' -CacheDir \"" in text
    assert 'Join-Path $AppDir "uv-cache"' in boot
    assert 'Join-Path $env:LOCALAPPDATA "Jarvis\\uv-cache"' in boot
    assert "Test-CacheDir" in boot


def test_uninstall_purges_runtime_and_kills_holders():
    """卸载必须结束占用运行时的进程，并在后台强制清掉 {app}\\runtime（长路径/锁定文件）。"""
    text = _template()
    assert "procedure SchedulePurge(Dir: String);" in text
    assert "procedure KillRuntimeProcesses();" in text
    body = _procedure_body(text, "procedure CurUninstallStepChanged(CurStep: TUninstallStep);")
    assert "KillRuntimeProcesses();" in body
    assert "SchedulePurge(ExpandConstant('{app}\\runtime'))" in body


def test_chromium_has_hard_timeout_and_memo_fills_page():
    """Chromium 下载必须有硬超时，否则卡住时永远触发不了镜像回退；日志框自适应高度。"""
    boot = (TEMPLATE.parent / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "function Invoke-NativeTimed" in boot
    assert "WaitForExit($TimeoutSec * 1000)" in boot
    assert "taskkill /PID" in boot
    text = _template()
    assert "CustomPage.SurfaceHeight - BootstrapMemo.Top" in text


def test_dependency_page_has_log_and_locks_back():
    """依赖页必须有滚动日志；运行期间禁用“上一步”。"""
    text = _template()
    assert "TNewMemo.Create(CustomPage)" in text
    assert "BootstrapMemo.Lines.Add" in text
    assert "WizardForm.BackButton.Enabled := False" in text


def test_uv_install_heartbeat_and_verbose_log_are_visible():
    """uv 的 45% 阶段必须持续输出心跳/verbose 行，不能像卡死一样静默。"""
    boot = (TEMPLATE.parent / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "Start-UvProgressMonitor" in boot
    assert "Stop-UvProgressMonitor" in boot
    assert "[progress] cache" in boot
    assert "--verbose" in boot
    text = _template()
    assert "LoadStringsFromFile(AddBackslash(ExpandConstant('{app}')) + 'uv.log', Lines)" in text
    assert "if N > 40 then Start := N - 40" in text


def test_retry_after_abort_is_allowed():
    """中止/失败目录（bootstrap.log/install.status/uv.exe）允许重试。"""
    text = _template()
    assert "bootstrap.log') or" in text
    assert "install.status') or" in text
    assert "uv.exe') then" in text


def test_silent_install_does_not_start_custom_page_bootstrap():
    """静默安装不能在 CurPageChanged 启异步 bootstrap，否则会被推进下一页中止。"""
    body = _procedure_body(_template(), "procedure CurPageChanged(CurPageID: Integer);")
    assert "if WizardSilent() then" in body


def test_tray_hotkey_shortcut_starts_resident():
    """托盘退出后，开始菜单热键快捷方式必须能重新拉起 resident 进程。"""
    text = _template()
    line = next(line for line in text.splitlines() if "JARVIS Tray" in line)
    assert 'Parameters: "-m agent.resident"' in line
    assert 'HotKey: "ctrl+shift+j"' in line
    assert 'WorkingDir: "{%USERPROFILE}"' in line


def test_upgrade_stops_and_restarts_resident():
    """升级必须停旧托盘并在安装完成后按原状态拉起，否则新图标不会生效。"""
    text = _template()
    assert "ResidentWasRunning" in text
    assert "resident.lock" in text
    assert "KillRuntimeProcesses();" in text
    assert "StartResident();" in text
    # Inno 没有 {userprofile} 常量；运行时会报 Unknown constant。
    assert "{%USERPROFILE}" in text
    assert "{%USERPROFILE%}" not in text
    assert "{userprofile}" not in text


def test_resident_setting_helper_is_shipped_and_called():
    """勾选托盘时，安装器必须写入 resident.enabled=true。"""
    text = _template()
    assert 'Source: "enable_resident.py"' in text
    boot = (TEMPLATE.parent / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "enable_resident.py" in boot
    assert "resident" in boot


def test_no_mirror_task_and_npmmirror_playwright_fallback():
    """安装器不再提供“国内镜像”勾选；Chromium 失败需自动走 npmmirror。"""
    import json

    cfg = json.loads((TEMPLATE.parent / "components.json").read_text(encoding="utf-8-sig"))
    assert all(item.get("task") != "mirror" for item in cfg["switches"])
    boot = (TEMPLATE.parent / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "cdn.npmmirror.com/binaries/playwright" in boot
