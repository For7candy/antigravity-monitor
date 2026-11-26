<#
.SYNOPSIS
    一键在线安装或更新 Antigravity Monitor（无需手动 git clone）。
    用法：irm https://raw.githubusercontent.com/For7candy/antigravity-monitor/main/scripts/install.ps1 | iex
#>

function Install-AntigravityMonitor {
    param(
        [string]$RepoOwner = "For7candy",
        [string]$RepoName = "antigravity-monitor",
        [string]$Branch = "main",
        [string]$TargetDir = (Join-Path $env:USERPROFILE ".gemini\config\plugins\antigravity-quota-monitor"),
        [switch]$NoStartBadge
    )

    $ErrorActionPreference = "Stop"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

    $DataDir = Join-Path $env:USERPROFILE ".gemini\antigravity\plugin_data\antigravity-quota-monitor"
    $TempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("agm_install_" + [Guid]::NewGuid().ToString("N"))

    $SourceRoot = $null
    if ($PSScriptRoot) {
        $CandidateRoot = Split-Path -Parent $PSScriptRoot
        if (Test-Path (Join-Path $CandidateRoot "plugin.json")) {
            $SourceRoot = $CandidateRoot
        }
    }

    try {
        if (-not $SourceRoot) {
            New-Item -ItemType Directory -Force -Path $TempRoot | Out-Null
            $ZipUrl = "https://github.com/$RepoOwner/$RepoName/archive/refs/heads/$Branch.zip"
            $ZipFile = Join-Path $TempRoot "repo.zip"
            $ExtractDir = Join-Path $TempRoot "src"

            Write-Host "[1/3] 正在从 GitHub 下载最新插件包..." -ForegroundColor Cyan
            Invoke-WebRequest -Uri $ZipUrl -OutFile $ZipFile -UseBasicParsing
            Expand-Archive -Path $ZipFile -DestinationPath $ExtractDir -Force

            $ExtractedSub = Get-ChildItem -Path $ExtractDir -Directory | Select-Object -First 1
            if (-not $ExtractedSub -or -not (Test-Path (Join-Path $ExtractedSub.FullName "plugin.json"))) {
                throw "解压后的安装包结构异常，未找到 plugin.json。"
            }
            $SourceRoot = $ExtractedSub.FullName
        } else {
            Write-Host "[1/3] 检测到本地仓库，直接从本地部署..." -ForegroundColor Cyan
        }

        Write-Host "[2/3] 正在安装到 Antigravity 插件目录: $TargetDir" -ForegroundColor Cyan
        $Dirs = @(
            $TargetDir,
            (Join-Path $TargetDir "assets"),
            (Join-Path $TargetDir "server"),
            (Join-Path $TargetDir "ui"),
            (Join-Path $TargetDir "sidecars\floating-badge"),
            (Join-Path $TargetDir "scripts")
        )
        foreach ($d in $Dirs) {
            New-Item -ItemType Directory -Force -Path $d | Out-Null
        }

        $RootFiles = @("plugin.json", "mcp_config.json", "hooks.json", "README.md", "LICENSE", "launch_quota_badge.vbs")
        foreach ($f in $RootFiles) {
            $src = Join-Path $SourceRoot $f
            if (Test-Path $src) {
                Copy-Item -Force $src $TargetDir
            }
        }

        Copy-Item -Force (Join-Path $SourceRoot "assets\*") (Join-Path $TargetDir "assets")
        Copy-Item -Force (Join-Path $SourceRoot "server\*.py") (Join-Path $TargetDir "server")
        Copy-Item -Force (Join-Path $SourceRoot "ui\*") (Join-Path $TargetDir "ui")
        Copy-Item -Force (Join-Path $SourceRoot "sidecars\floating-badge\*") (Join-Path $TargetDir "sidecars\floating-badge")
        Copy-Item -Force (Join-Path $SourceRoot "scripts\*.ps1") (Join-Path $TargetDir "scripts")

        Write-Host "[3/3] 校验运行环境与悬浮微件状态..." -ForegroundColor Cyan
        $pyCmd = Get-Command python -ErrorAction SilentlyContinue
        $pywCmd = Get-Command pythonw -ErrorAction SilentlyContinue
        if (-not $pyCmd -and -not $pywCmd) {
            Write-Warning "未在 PATH 中检测到 python / pythonw，请先安装 Python 3.9+ 并勾选 Add to PATH。"
        } elseif (-not $NoStartBadge) {
            # 若已有旧版悬浮胶囊在运行，先平滑重启为最新版
            $oldProcs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
                $_.CommandLine -match 'floating_badge\.py'
            }
            foreach ($p in $oldProcs) {
                Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
            }

            $agRunning = Get-Process -Name "Antigravity" -ErrorAction SilentlyContinue
            if ($agRunning) {
                $launcher = if ($pywCmd) { $pywCmd.Source } else { $pyCmd.Source }
                $badgeScript = Join-Path $TargetDir "server\floating_badge.py"
                Start-Process -FilePath $launcher -ArgumentList @("`"$badgeScript`"", "--data-dir", "`"$DataDir`"", "--follow-antigravity") -WindowStyle Hidden
                Write-Host "已自动启动左下角悬浮额度胶囊。" -ForegroundColor Green
            }
        }

        Write-Host "`n安装完成！" -ForegroundColor Green
        Write-Host "使用入口："
        Write-Host "  1. 左下角悬浮胶囊：随 Antigravity 自动启动，或双击 $TargetDir\launch_quota_badge.vbs"
        Write-Host "  2. 右侧辅助栏面板：右上角辅助栏 -> '+' -> 选择 '额度与上下文'"
        Write-Host "  3. 左侧全局面板：左侧插件栏 -> 点击 '用量与额度'"
    }
    finally {
        if (Test-Path $TempRoot) {
            Remove-Item -Recurse -Force $TempRoot -ErrorAction SilentlyContinue
        }
    }
}

Install-AntigravityMonitor
