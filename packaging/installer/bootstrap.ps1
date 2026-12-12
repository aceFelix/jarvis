# Bootstrap a per-user jarvis install: private Python -> venv -> jarvis-agent.
#
# Called by the Inno Setup installer after files are copied, e.g.
#   powershell -NoProfile -ExecutionPolicy Bypass -File bootstrap.ps1 `
#       -AppDir "C:\Users\me\AppData\Local\Jarvis" -Version 2.6.5 `
#       -Extras "resident,voice" -Browser -LogPath "...\bootstrap.log"
#
# Design notes:
# - Program files and the uv cache live under -AppDir by default; the managed
#   runtime may fall back to LOCALAPPDATA when the target drive cannot host it.
# - The legacy LOCALAPPDATA cache remains a fallback and is removed on uninstall.
# - Exit 0 only after `jarvis --version` matches the requested version; any
#   failure exits 1 and leaves the log for the installer to surface.
#
# ASCII only: Windows PowerShell 5.1 reads BOM-less UTF-8 as the system codepage
# (GBK), which corrupts non-ASCII literals and breaks parsing.
param(
    [Parameter(Mandatory = $true)][string]$AppDir,
    [Parameter(Mandatory = $true)][string]$Version,
    [string]$Extras = "",
    [switch]$Browser,
    [ValidateSet('auto', 'edge', 'chrome', 'chromium', 'firefox')]
    [string]$Kernel = 'auto',
    [string]$LogPath = "",
    [string]$UvPath = "",
    [string]$StatusPath = "",
    [string]$PidPath = "",
    [string]$RuntimeDir = "",
    [string]$CacheDir = "",
    [switch]$Upgrade
)

$ErrorActionPreference = "Stop"
$finalUv = Join-Path $AppDir "uv.exe"
if ($UvPath) { $uv = $UvPath } else { $uv = $finalUv }
# Prefer a cache next to the program so uninstall is a directory delete. The
# legacy LOCALAPPDATA path stays as a fallback for drives where uv cannot use
# the install directory (subst/volume mounts and locked profiles).
$defaultCacheDir = Join-Path $AppDir "uv-cache"
$legacyCacheDir = Join-Path $env:LOCALAPPDATA "Jarvis\uv-cache"
$cacheDir = $(if ($CacheDir) { $CacheDir } else { $defaultCacheDir })
# pythonDir / venvDir / pwDir are resolved later, after probing the target drive.

if (-not $LogPath) { $LogPath = Join-Path $AppDir "bootstrap.log" }
New-Item -ItemType Directory -Force -Path $AppDir | Out-Null

# Do NOT use Start-Transcript here: on Windows PowerShell 5.1 with the Qoder
# sandbox, an active transcript makes child process launches fail with
# "access denied" (reproduced 2026-12-03). We append our own log lines instead.
function Log([string]$Text) {
    Write-Host $Text
    try { Add-Content -Path $LogPath -Value $Text -ErrorAction SilentlyContinue } catch {}
}

function Fail([string]$Message) {
    if ($RuntimeDir -and ($Message -match 'venv|virtual environment')) {
        $Message = $Message + "`nHint: the install folder's drive could not host the runtime. Uncheck 'put the Python runtime in the install folder' or pick another drive."
    }
    Log "ERROR: $Message"
    if ($StatusPath) {
        try { Set-Content -Path $StatusPath -Value ("-1|ERROR: {0}" -f $Message) -Encoding ASCII } catch {}
    }
    exit 1
}

function Step([string]$Text) { Log ""; Log "==> $Text" }

function Test-CacheDir([string]$Dir) {
    try {
        New-Item -ItemType Directory -Force -Path $Dir | Out-Null
        $probe = Join-Path $Dir ".jarvis-write-probe"
        Set-Content -Path $probe -Value "ok" -Encoding ASCII
        Remove-Item -Path $probe -Force
        return $true
    } catch {
        return $false
    }
}

if (-not (Test-CacheDir $cacheDir)) {
    Log "Cache directory unavailable: $cacheDir"
    $cacheDir = $legacyCacheDir
    if (-not (Test-CacheDir $cacheDir)) {
        Fail "No writable uv cache directory: $cacheDir"
    }
    Log "Using fallback uv cache: $cacheDir"
} else {
    Log "Using uv cache: $cacheDir"
}

# Progress protocol for the installer's custom page: "<pct>|<text>", pct=-1 means
# failure. Every write is ASCII so Inno can LoadStringFromFile it directly.
function Set-Status([int]$Percent, [string]$Text) {
    Log "[$Percent%] $Text"
    if ($StatusPath) {
        try { Set-Content -Path $StatusPath -Value ("{0}|{1}" -f $Percent, $Text) -Encoding ASCII } catch {}
    }
}

if ($PidPath) {
    try { Set-Content -Path $PidPath -Value $PID -Encoding ASCII } catch {}
}

function Get-PythonPin() {
    $default = [pscustomobject]@{
        version = "3.13.18"
        tag     = "20261201"
        archive = "cpython-3.13.18%2B20261201-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
        mirror  = "https://mirror.nju.edu.cn/github-release/astral-sh/python-build-standalone"
        github  = "https://github.com/astral-sh/python-build-standalone/releases/download"
    }
    try {
        $cfg = Get-Content (Join-Path $AppDir 'components.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($cfg.python.version) { return $cfg.python }
    } catch {}
    return $default
}

function Install-PythonArchive() {
    # Direct tarball extraction: no junctions, no uv python-install step.
    # Works on hosts where traversal hits an untrusted mount point (os error 448).
    $pin = Get-PythonPin
    $dest = Join-Path $pythonDir $pin.version
    $exe = Join-Path $dest 'python.exe'
    if (Test-Path $exe) { return $exe }

    $githubUrl = $pin.github + '/' + $pin.tag + '/' + $pin.archive
    $urls = @(
        ($pin.mirror + '/' + $pin.tag + '/' + $pin.archive),
        $githubUrl,
        # GitHub 直连失败时再走代理；2026-12-12 实测可用，避免旧安装失败后
        # 新安装因单一镜像 404 / GitHub 502 直接卡死。
        ('https://ghproxy.net/' + $githubUrl)
    )
    $arch = Join-Path $env:TEMP ('jarvis-python-' + $pin.version + '.tar.gz')
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $downloaded = $false
    for ($attempt = 1; $attempt -le 2; $attempt++) {
        foreach ($u in $urls) {
            try {
                Log "Downloading $u (attempt $attempt/2)"
                Invoke-WebRequest -Uri $u -OutFile $arch -UseBasicParsing -TimeoutSec 120
                $downloaded = $true
                break
            } catch {
                Log "Download failed: $($_.Exception.Message)"
            }
        }
        if ($downloaded) { break }
        Start-Sleep -Seconds 3
    }
    if (-not $downloaded) { throw "Python archive download failed (all mirrors unreachable)" }

    $tmp = Join-Path $pythonDir '_extract'
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    & $env:ComSpec /d /s /c ('tar.exe -xzf "' + $arch + '" -C "' + $tmp + '" >NUL 2>&1')
    if ($LASTEXITCODE -ne 0) { throw "tar extraction failed ($LASTEXITCODE)" }
    $inner = Join-Path $tmp 'python'
    if (-not (Test-Path $inner)) { throw "unexpected Python archive layout" }
    if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
    Move-Item $inner $dest
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item $arch -Force -ErrorAction SilentlyContinue
    if (-not (Test-Path $exe)) { throw "python.exe missing after extraction" }
    Log "Extracted Python to $dest"
    return $exe
}

function Test-JunctionSupport([string]$Dir) {
    # Kept for diagnostics only: on subst/mounted volumes mklink can succeed
    # while uv's own link creation still fails with os error 448, so this probe
    # is NOT used to decide the runtime location any more.
    $target = Join-Path $Dir "__jarvis_link_target"
    $probe = Join-Path $Dir "__jarvis_link_probe"
    try {
        New-Item -ItemType Directory -Force -Path $target | Out-Null
        & $env:ComSpec /d /s /c ('mklink /J "' + $probe + '" "' + $target + '" >NUL 2>&1')
        $ok = ($LASTEXITCODE -eq 0)
        if (Test-Path $probe) { & $env:ComSpec /d /s /c ('rmdir "' + $probe + '" >NUL 2>&1') | Out-Null }
        Remove-Item $target -Recurse -Force -ErrorAction SilentlyContinue
        return $ok
    } catch {
        return $false
    }
}

$uvLog = Join-Path $AppDir "uv.log"
function Quote([string]$s) {
    if ($s -match '[\s"]') { return '"' + ($s -replace '"', '\"') + '"' }
    return $s
}
function Find-BrowserExe([string]$Kind) {
    # 只查标准安装路径；返回 '' 表示系统未装。
    $candidates = @()
    $pf86 = ${env:ProgramFiles(x86)}
    if (-not $pf86) { $pf86 = $env:ProgramFiles }
    if ($Kind -eq 'edge') {
        $candidates = @(
            (Join-Path $pf86 'Microsoft\Edge\Application\msedge.exe'),
            (Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe'),
            (Join-Path $env:LOCALAPPDATA 'Microsoft\Edge\Application\msedge.exe')
        )
    } elseif ($Kind -eq 'chrome') {
        $candidates = @(
            (Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe'),
            (Join-Path $pf86 'Google\Chrome\Application\chrome.exe'),
            (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe')
        )
    }
    foreach ($p in $candidates) {
        if ($p -and (Test-Path $p)) { return $p }
    }
    return ''
}

function Invoke-NativeTimed([string]$Exe, [string[]]$Arguments, [string]$Label, [int]$TimeoutSec, [int]$Attempts = 1) {
    # 与 Invoke-Native 相同，但每次尝试都有硬超时：playwright 下载卡在 socket 读时
    # 进程不会自己返回，没有硬超时就永远触发不了镜像回退。超时后 taskkill 进程树。
    $quoted = ($Arguments | ForEach-Object { Quote $_ }) -join ' '
    $inner = '"' + $Exe + '" ' + $quoted + ' >> "' + $uvLog + '" 2>&1'
    for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
        Log "==> $Label (attempt $attempt/$Attempts, timeout ${TimeoutSec}s)"
        try {
            $proc = Start-Process -FilePath $env:ComSpec `
                -ArgumentList @('/d', '/s', '/c', ('"' + $inner + '"')) `
                -PassThru -WindowStyle Hidden
        } catch {
            Log "$Label failed to start: $($_.Exception.Message)"
            continue
        }
        if (-not $proc.WaitForExit($TimeoutSec * 1000)) {
            Log "$Label timed out after ${TimeoutSec}s; killing process tree"
            & $env:ComSpec /d /s /c ('taskkill /PID ' + $proc.Id + ' /T /F >NUL 2>&1')
            continue
        }
        if ($proc.ExitCode -eq 0) { return }
        Log "$Label exited $($proc.ExitCode)"
        Start-Sleep -Seconds 3
    }
    throw "$Label failed after $Attempts attempts"
}

function Start-UvProgressMonitor {
    # uv --no-progress suppresses its own progress bars, and a redirected uv log
    # can stay silent for minutes while a 100 MB wheel downloads. This job appends
    # a heartbeat to uv.log so the installer memo visibly keeps moving.
    $script = @'
param([string]$LogPath, [string]$CacheDir, [string]$VenvDir)
while ($true) {
    try {
        $cache = (Get-ChildItem -LiteralPath $CacheDir -Recurse -File -ErrorAction SilentlyContinue |
            Measure-Object -Property Length -Sum).Sum
        $venv = (Get-ChildItem -LiteralPath $VenvDir -Recurse -File -ErrorAction SilentlyContinue |
            Measure-Object -Property Length -Sum).Sum
        if ($null -eq $cache) { $cache = 0 }
        if ($null -eq $venv) { $venv = 0 }
        $line = '[progress] cache {0:N1} MB | venv {1:N1} MB' -f ($cache / 1MB), ($venv / 1MB)
        Add-Content -LiteralPath $LogPath -Value $line -Encoding ASCII -ErrorAction SilentlyContinue
    } catch {}
    Start-Sleep -Seconds 3
}
'@
    try {
        return Start-Job -ScriptBlock ([scriptblock]::Create($script)) `
            -ArgumentList $uvLog, $cacheDir, $venvDir
    } catch {
        return $null
    }
}

function Stop-UvProgressMonitor($Job) {
    if ($null -eq $Job) { return }
    try { Stop-Job -Job $Job -ErrorAction SilentlyContinue } catch {}
    try { Remove-Job -Job $Job -Force -ErrorAction SilentlyContinue } catch {}
}

function Invoke-Native([string]$Exe, [string[]]$Arguments, [string]$Label, [int]$Attempts = 3) {
    # Run through cmd.exe with >>uv.log 2>&1 so uv/playwright's stderr is kept:
    # PowerShell 5.1 turns native stderr into terminating errors under
    # ErrorActionPreference=Stop, and an active Start-Transcript breaks child
    # launches inside sandboxed hosts (2026-12-03 reproduced). cmd redirection
    # avoids both and survives custom install paths with spaces.
    $quoted = ($Arguments | ForEach-Object { Quote $_ }) -join ' '
    $inner = '"' + $Exe + '" ' + $quoted + ' >> "' + $uvLog + '" 2>&1'
    for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
        Log "==> $Label (attempt $attempt/$Attempts)"
        & $env:ComSpec /d /s /c ('"' + $inner + '"')
        $code = $LASTEXITCODE
        if ($code -eq 0) { return }
        Log "$Label exited $code"
        Start-Sleep -Seconds 5
    }
    throw "$Label failed after $Attempts attempts"
}

try {
    if (-not (Test-Path $uv)) { Fail "uv.exe not found at $uv" }
    Set-Status 5 "Preparing"

    Step "Checking install path"
    if ($RuntimeDir) {
        $runtimeRoot = $RuntimeDir
        Log "Runtime directory: $runtimeRoot"
    } else {
        # Standalone runs (tests) keep the product layout: next to the program.
        $runtimeRoot = Join-Path $AppDir "runtime"
        Log "Runtime directory (default): $runtimeRoot"
    }
    Set-Status 9 "Using runtime: $runtimeRoot"
    $pythonDir = Join-Path $runtimeRoot "python"
    $venvDir = Join-Path $runtimeRoot "venv"
    $pwDir = Join-Path $runtimeRoot "ms-playwright"
    New-Item -ItemType Directory -Force -Path $runtimeRoot | Out-Null

    # Keep every byte inside the runtime root so uninstall is a clean delete.
    $env:UV_PYTHON_INSTALL_DIR = $pythonDir
    $env:UV_CACHE_DIR = $cacheDir
    $env:UV_NO_MODIFY_PATH = "1"
    $env:UV_LINK_MODE = "copy"
    $env:UV_PYTHON_DOWNLOADS = "automatic"
    # Do not register the private Python in the Windows registry / Store list:
    # uninstall must leave no trace behind.
    $env:UV_PYTHON_INSTALL_REGISTRY = "0"
    $env:UV_PYTHON_NO_REGISTRY = "1"
    $env:UV_HTTP_TIMEOUT = "120"

    # On a silent upgrade the wizard tasks are not available (defaults only),
    # so recover the previously selected extras / browser / mirror options
    # from install.json before resolving anything.
    if ($Upgrade) {
        $marker = Join-Path $AppDir 'install.json'
        if (Test-Path $marker) {
            try {
                $prev = Get-Content $marker -Raw -Encoding UTF8 | ConvertFrom-Json
                if (-not $Extras -and $prev.extras) { $Extras = ($prev.extras -join ',') }
                if (-not $Browser -and $prev.playwright) { $Browser = $true }
                if ($prev.browser_kernel -and -not $PSBoundParameters.ContainsKey('Kernel')) {
                    $Kernel = [string]$prev.browser_kernel
                }
                Log "Upgrade mode: extras=$Extras browser=$Browser"
            } catch {
                Log "Upgrade: cannot read previous install.json: $($_.Exception.Message)"
            }
        }
    }

    Step "Checking uv"
    Set-Status 8 "Checking uv.exe"
    Invoke-Native $uv @("--version") "uv --version" 2

    # jarvis ships its own isolated Python: never reuse the system interpreter.
    # First try uv's managed install (fast); on failure download the pinned
    # python-build-standalone tarball and extract it (no junctions, 448-safe).
    $pythonSource = "managed"
    $venvOk = $false
    # Reuse an existing runtime on upgrade *or* retry after a previously aborted
    # install (ValidateDir allows a directory that carries our own markers).
    if (Test-Path (Join-Path $venvDir 'Scripts\python.exe')) {
        Step "Reusing existing runtime"
        Set-Status 30 "Reusing existing runtime"
        $venvOk = $true
        $pythonSource = "existing"
    }
    if (-not $venvOk) {
        Step "Installing private Python 3.13"
        Set-Status 10 "Installing private Python 3.13"
        try {
            Invoke-Native $uv @("python", "install", "3.13") "uv python install" 1
            Invoke-Native $uv @("venv", $venvDir, "--python", "3.13", "--python-preference", "only-managed") "uv venv (managed)" 1
            $venvOk = $true
        } catch {
            Log "uv managed Python failed, switching to direct archive extraction"
        }

        if (-not $venvOk) {
            Step "Downloading standalone Python archive"
            Set-Status 38 "Downloading Python archive"
            $managedPy = Install-PythonArchive
            Step "Creating virtual environment (extracted Python)"
            Set-Status 40 "Creating virtual environment"
            try {
                Invoke-Native $uv @("venv", $venvDir, "--python", $managedPy) "uv venv (archive python)" 1
            } catch {
                Log "uv venv failed with the extracted Python, using the stdlib venv module"
                Invoke-Native $managedPy @("-m", "venv", $venvDir) "python -m venv" 1
            }
            $pythonSource = "archive"
        }
    }
    $py = Join-Path $venvDir "Scripts\python.exe"
    if (-not (Test-Path $py)) { Fail "python.exe missing after venv creation" }

    $spec = "jarvis-agent==$Version"
    if ($Extras) {
        $spec = "jarvis-agent[$Extras]==$Version"
        Write-Host "Extras: $Extras"
    }
    Step "Installing $spec"
    Set-Status 45 "Installing jarvis-agent packages"
    $progressJob = Start-UvProgressMonitor
    try {
        try {
            # --verbose writes resolution/download lines to uv.log; the heartbeat
            # job above keeps the memo moving during large wheel downloads.
            Invoke-Native $uv @("pip", "install", "--python", $py, "--verbose", "--no-progress", $spec) "uv pip install"
        } catch {
            # 默认 PyPI 失败后才换清华源（不再让用户预先选镜像；部分网络下预选镜像反而更差）。
            Log "PyPI install failed; retrying with Tsinghua mirror"
            Set-Status 46 "Retrying with Tsinghua mirror"
            $env:UV_DEFAULT_INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple"
            Invoke-Native $uv @("pip", "install", "--python", $py, "--verbose", "--no-progress", $spec) "uv pip install (mirror)" 1
        }
    } finally {
        Stop-UvProgressMonitor $progressJob
    }
    Set-Status 80 "Packages installed"

    # 勾选“常驻托盘”时打开 [resident] enabled，否则启动器只开终端不拉托盘。
    $extraList = @()
    if ($Extras) { $extraList = $Extras.Split(",") | ForEach-Object { $_.Trim().ToLower() } }
    if ($extraList -contains "resident") {
        Step "Enabling resident tray"
        Set-Status 86 "Enabling resident tray"
        try {
            Invoke-Native $py @((Join-Path $AppDir 'enable_resident.py')) "enable resident setting" 1
        } catch {
            Log "WARN: could not enable resident setting: $($_.Exception.Message)"
        }
    }

    $browserFailed = $false
    $browserChannel = ''
    if ($Browser) {
        $kernelKind = $Kernel
        $channel = ''
        if ($kernelKind -in @('auto', 'edge', 'chrome')) {
            if ($kernelKind -ne 'chrome' -and (Find-BrowserExe 'edge')) { $channel = 'msedge' }
            elseif ($kernelKind -ne 'edge' -and (Find-BrowserExe 'chrome')) { $channel = 'chrome' }
            if (-not $channel) {
                Log "No system Edge/Chrome found; downloading kernel instead"
                $kernelKind = 'chromium'
            }
        }
        if ($channel) {
            Step "Using system browser: $channel"
            Set-Status 92 "Using system browser"
            $browserChannel = $channel
            Log "System browser selected: $channel (no kernel download)"
        } else {
            $pkg = $(if ($kernelKind -eq 'firefox') { 'firefox' } else { 'chromium' })
            $hasKernel = @(Get-ChildItem -Path $pwDir -Filter "$($pkg)-*" -Directory -ErrorAction SilentlyContinue).Count -gt 0
            if (-not $hasKernel) {
                $hasKernel = @(Get-ChildItem -Path $pwDir -Filter "$($pkg)_headless_shell-*" -Directory -ErrorAction SilentlyContinue).Count -gt 0
            }
            if ($hasKernel) {
                Log "$pkg already present; skipping download"
                Set-Status 92 "Browser kernel ready"
                $browserChannel = $pkg
            } else {
                Step "Downloading $pkg for playwright"
                Set-Status 82 "Downloading $pkg for Playwright"
                $env:PLAYWRIGHT_BROWSERS_PATH = $pwDir
                $env:PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT = "30000"
                $installArgs = @("-m", "playwright", "install", $pkg)
                if ($pkg -eq 'chromium') { $installArgs += '--only-shell' }
                try {
                    Invoke-NativeTimed $py $installArgs "playwright install $pkg" 600 1
                    Set-Status 92 "Browser kernel ready"
                    $browserChannel = $pkg
                } catch {
                    Log "Playwright CDN failed/timeout; retrying via npmmirror"
                    Set-Status 84 "Retrying browser kernel via mirror"
                    $env:PLAYWRIGHT_DOWNLOAD_HOST = "https://cdn.npmmirror.com/binaries/playwright"
                    try {
                        Invoke-NativeTimed $py $installArgs "playwright install $pkg (mirror)" 600 1
                        Set-Status 92 "Browser kernel ready"
                        $browserChannel = $pkg
                    } catch {
                        $browserFailed = $true
                        Log "WARN: $pkg download failed; install continues without browser kernel"
                        Set-Status 92 "Browser kernel skipped (can repair later)"
                    }
                }
            }
        }
    }

    Step "Writing install.json"
    Set-Status 94 "Writing install metadata"
    $extrasList = @()
    if ($Extras) { $extrasList = $Extras.Split(",") | ForEach-Object { $_.Trim() } | Where-Object { $_ } }
    $info = [ordered]@{
        installer    = "jarvis-setup"
        version      = $Version
        extras       = $extrasList
        app_dir      = $AppDir
        uv           = $finalUv
        python       = $py
        python_source = $pythonSource
        playwright   = $(if ($Browser) { $pwDir } else { "" })
        playwright_error = [bool]$browserFailed
        browser_kernel = $(if ($Browser) { $Kernel } else { "" })
        browser_channel = $(if ($Browser) { $browserChannel } else { "" })
        runtime_dir  = $runtimeRoot
        cache_dir    = $cacheDir
        installed_at = (Get-Date).ToString("s")
    }
    $info | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $AppDir "install.json") -Encoding UTF8
    # Informational only (the installer now uses the fixed runtime constant);
    # UTF-8 so a Chinese user name survives.
    Set-Content -Path (Join-Path $AppDir "runtime.path") -Value $runtimeRoot -Encoding UTF8

    Step "Self-check: jarvis --version"
    Set-Status 96 "Verifying installation"
    $jarvisExe = Join-Path $venvDir "Scripts\jarvis.exe"
    if (-not (Test-Path $jarvisExe)) { Fail "jarvis.exe missing after install" }
    $out = (& $jarvisExe --version 2>&1 | Out-String).Trim()
    Write-Host $out
    if ($LASTEXITCODE -ne 0) { Fail "jarvis --version exited $LASTEXITCODE" }
    if ($out -notmatch [regex]::Escape($Version)) { Fail "version mismatch: expected $Version, got: $out" }

    Log ""
    Log "Bootstrap finished successfully."
    Set-Status 100 "Done"
    exit 0
}
catch {
    Fail $_.Exception.Message
}
