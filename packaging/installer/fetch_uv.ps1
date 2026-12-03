# Download, verify and extract a pinned uv.exe for the Windows installer.
#
# Why a pinned version + sha256: the installer ships uv.exe, so a silent upstream
# change must never reach users. Bump the version and hash in components.json.
#
# ASCII only: Windows PowerShell 5.1 reads BOM-less UTF-8 as the system codepage
# (GBK), which corrupts non-ASCII string literals and breaks parsing.
param(
    [Parameter(Mandatory = $true)][string]$Destination,
    [Parameter(Mandatory = $true)][string]$Version,
    [Parameter(Mandatory = $true)][string]$Sha256,
    [string]$Asset = "uv-x86_64-pc-windows-msvc.zip"
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

New-Item -ItemType Directory -Force -Path $Destination | Out-Null
$destExe = Join-Path $Destination "uv.exe"
$marker = Join-Path $Destination "uv.version"

if ((Test-Path $destExe) -and (Test-Path $marker)) {
    $current = (Get-Content $marker -Raw).Trim()
    if ($current -eq $Version) {
        Write-Host "uv.exe $Version already cached, skip download"
        exit 0
    }
}

$url = "https://github.com/astral-sh/uv/releases/download/$Version/$Asset"
$zip = Join-Path $Destination $Asset
$tmp = Join-Path $Destination "_extract"

Write-Host "Downloading $url"
Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing -Headers @{ "User-Agent" = "jarvis-installer-build" }

$actual = (Get-FileHash -Path $zip -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $Sha256.ToLowerInvariant()) {
    Remove-Item $zip -Force -ErrorAction SilentlyContinue
    throw "uv.zip sha256 mismatch: expected $Sha256, got $actual"
}

if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
Expand-Archive -Path $zip -DestinationPath $tmp -Force
$found = Get-ChildItem -Path $tmp -Filter "uv.exe" -Recurse | Select-Object -First 1
if (-not $found) { throw "uv.exe not found inside $Asset" }
Copy-Item $found.FullName $destExe -Force
Set-Content -Path $marker -Value $Version -Encoding ASCII
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $zip -Force -ErrorAction SilentlyContinue
Write-Host "uv.exe $Version ready at $destExe"
