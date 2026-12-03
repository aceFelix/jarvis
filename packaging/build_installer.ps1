# Build the Windows installer: generate the .iss from components.json and compile it.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1 -Version 2.6.5
#
# Output:
#   dist\Jarvis-Setup-<version>.exe
#   dist\Jarvis-Setup-<version>.exe.sha256
#
# Prerequisites:
#   Inno Setup 6 (ISCC.exe). CI installs it with choco; locally it can live in
#   .workbuddy\tools\InnoSetup6\ISCC.exe (per-user install, no admin needed).
#
# ASCII only: Windows PowerShell 5.1 reads BOM-less UTF-8 as the system codepage
# (GBK), which corrupts non-ASCII literals and breaks parsing. Chinese strings
# come from components.json, which is read explicitly as UTF-8.
param(
    [Parameter(Mandatory = $true)][string]$Version,
    [string]$IsccPath = "",
    [switch]$SkipUvFetch
)

$ErrorActionPreference = "Stop"
$PackagingDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent $PackagingDir
$InstallerDir = Join-Path $PackagingDir "installer"
$GeneratedDir = Join-Path $InstallerDir ".generated"
$VendorDir = Join-Path $InstallerDir ".vendor"
$DistDir = Join-Path $RepoRoot "dist"

function Fail([string]$Message) {
    Write-Host "ERROR: $Message"
    exit 1
}

Write-Host "==> Checking project version"
$pyproject = [System.IO.File]::ReadAllText((Join-Path $RepoRoot "pyproject.toml"), [System.Text.Encoding]::UTF8)
$m = [regex]::Match($pyproject, '(?m)^version\s*=\s*"([^"]+)"')
if (-not $m.Success) { Fail "cannot read version from pyproject.toml" }
$projectVersion = $m.Groups[1].Value
if ($projectVersion -ne $Version) {
    Fail "version mismatch: pyproject.toml=$projectVersion, requested=$Version"
}
Write-Host "    project version: $projectVersion"

Write-Host "==> Reading components.json"
$jsonPath = Join-Path $InstallerDir "components.json"
$cfg = [System.IO.File]::ReadAllText($jsonPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json

if (-not $SkipUvFetch) {
    Write-Host "==> Ensuring uv.exe $($cfg.uv.version)"
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $InstallerDir "fetch_uv.ps1") `
        -Destination $VendorDir -Version $cfg.uv.version -Sha256 $cfg.uv.sha256 -Asset $cfg.uv.asset
    if ($LASTEXITCODE -ne 0) { Fail "fetch_uv.ps1 failed ($LASTEXITCODE)" }
}
if (-not (Test-Path (Join-Path $VendorDir "uv.exe"))) { Fail "missing $VendorDir\uv.exe" }

Write-Host "==> Generating tasks and extras blocks"
$taskLines = @()
$extraLines = @()
foreach ($c in $cfg.components) {
    $descZh = "$($c.name) (~" + $c.size + ")"
    $descEn = "$($c.name_en) (~" + $c.size + ")"
    $taskLines += ('Name: "{0}"; Description: "{1}"; Flags: unchecked; Languages: zh' -f $c.task, $descZh)
    $taskLines += ('Name: "{0}"; Description: "{1}"; Flags: unchecked; Languages: en' -f $c.task, $descEn)
    $extraLines += ("  if WizardIsTaskSelected('{0}') then Result := Result + '{1},';" -f $c.task, $c.extra)
}
foreach ($s in $cfg.switches) {
    $taskLines += ('Name: "{0}"; Description: "{1}"; Flags: unchecked; Languages: zh' -f $s.task, $s.name)
    $taskLines += ('Name: "{0}"; Description: "{1}"; Flags: unchecked; Languages: en' -f $s.task, $s.name_en)
}
$tasksBlock = ($taskLines -join "`r`n")
$extrasBlock = ($extraLines -join "`r`n")

Write-Host "==> Rendering jarvis-setup.iss (UTF-8 with BOM)"
$template = [System.IO.File]::ReadAllText((Join-Path $InstallerDir "jarvis-setup.iss.in"), [System.Text.Encoding]::UTF8)
$rendered = $template.Replace(';__TASKS__', $tasksBlock).Replace(';__EXTRAS__', $extrasBlock)
New-Item -ItemType Directory -Force -Path $InstallerDir | Out-Null
# Keep the generated script next to the template: the relative paths inside it
# (.vendor\uv.exe, ..\..\LICENSE) are anchored at packaging\installer.
$generatedIss = Join-Path $InstallerDir "jarvis-setup.generated.iss"
[System.IO.File]::WriteAllText($generatedIss, $rendered, (New-Object System.Text.UTF8Encoding($true)))

Write-Host "==> Locating Inno Setup compiler"
if (-not $IsccPath) {
    $candidates = @(
        (Join-Path $RepoRoot ".workbuddy\tools\InnoSetup6\ISCC.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    )
    foreach ($p in $candidates) {
        if ($p -and (Test-Path $p)) { $IsccPath = $p; break }
    }
    if (-not $IsccPath) {
        $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
        if ($cmd) { $IsccPath = $cmd.Source }
    }
}
if (-not $IsccPath -or -not (Test-Path $IsccPath)) {
    Fail "ISCC.exe not found. Install Inno Setup 6 (choco install innosetup) or pass -IsccPath."
}
Write-Host "    ISCC: $IsccPath"

New-Item -ItemType Directory -Force -Path $DistDir | Out-Null
Write-Host "==> Compiling installer"
& $IsccPath "/DAppVer=$Version" "/O$((Resolve-Path $DistDir).Path)" $generatedIss
if ($LASTEXITCODE -ne 0) { Fail "ISCC failed ($LASTEXITCODE)" }

$exe = Join-Path $DistDir ("Jarvis-Setup-{0}.exe" -f $Version)
if (-not (Test-Path $exe)) { Fail "expected output not found: $exe" }

Write-Host "==> Writing sha256"
$hash = (Get-FileHash -Path $exe -Algorithm SHA256).Hash.ToLowerInvariant()
$shaFile = "$exe.sha256"
Set-Content -Path $shaFile -Value ("{0}  {1}" -f $hash, (Split-Path -Leaf $exe)) -Encoding ASCII

Write-Host ""
Write-Host "Installer built: $exe"
Write-Host "Size:            $((Get-Item $exe).Length) bytes"
Write-Host "SHA256:          $hash"
Write-Host "Checksum file:   $shaFile"
exit 0
