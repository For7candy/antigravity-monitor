<#
.SYNOPSIS
    清理缓存并打包 antigravity-monitor 插件发布压缩包至 dist/ 目录。
#>

param(
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Manifest = Get-Content -Raw -Encoding UTF8 (Join-Path $ProjectRoot "plugin.json") | ConvertFrom-Json
$Version = if ($Manifest.version) { $Manifest.version } else { "0.0.0" }

if (-not $OutDir) {
    $OutDir = Join-Path $ProjectRoot "dist"
}

$PackageName = "antigravity-monitor-v$Version"
$StagingRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("agm_pkg_" + [Guid]::NewGuid().ToString("N"))
$StagingDir = Join-Path $StagingRoot $PackageName
$ZipPath = Join-Path $OutDir "$PackageName.zip"

try {
    New-Item -ItemType Directory -Force -Path $StagingDir | Out-Null
    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

    $RootFiles = @(
        "plugin.json",
        "mcp_config.json",
        "hooks.json",
        "README.md",
        "LICENSE",
        "launch_quota_badge.vbs"
    )
    foreach ($f in $RootFiles) {
        $src = Join-Path $ProjectRoot $f
        if (Test-Path $src) {
            Copy-Item -Force $src $StagingDir
        }
    }

    $SubDirs = @("assets", "ui", "sidecars")
    foreach ($d in $SubDirs) {
        $srcDir = Join-Path $ProjectRoot $d
        if (Test-Path $srcDir) {
            Copy-Item -Recurse -Force $srcDir (Join-Path $StagingDir $d)
        }
    }

    $ServerDest = Join-Path $StagingDir "server"
    New-Item -ItemType Directory -Force -Path $ServerDest | Out-Null
    Copy-Item -Force (Join-Path $ProjectRoot "server\*.py") $ServerDest

    $ScriptsDest = Join-Path $StagingDir "scripts"
    New-Item -ItemType Directory -Force -Path $ScriptsDest | Out-Null
    Copy-Item -Force (Join-Path $ProjectRoot "scripts\*.ps1") $ScriptsDest

    if (Test-Path $ZipPath) {
        Remove-Item -Force $ZipPath
    }
    Compress-Archive -Path $StagingDir -DestinationPath $ZipPath -CompressionLevel Optimal
    Write-Host "打包完成: $ZipPath" -ForegroundColor Green
}
finally {
    if (Test-Path $StagingRoot) {
        Remove-Item -Recurse -Force $StagingRoot -ErrorAction SilentlyContinue
    }
}
