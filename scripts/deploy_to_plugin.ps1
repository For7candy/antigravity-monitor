<#
.SYNOPSIS
    将 antigravity-monitor 项目工作区中的插件与悬浮小图标改动部署同步到本机 Antigravity 全局插件目录。
#>

param(
    [string]$TargetDir = (Join-Path $env:USERPROFILE ".gemini\config\plugins\antigravity-quota-monitor")
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot

New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $TargetDir "assets") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $TargetDir "server") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $TargetDir "ui") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $TargetDir "sidecars\floating-badge") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $TargetDir "scripts") | Out-Null

Copy-Item -Force (Join-Path $ProjectRoot "plugin.json") $TargetDir
Copy-Item -Force (Join-Path $ProjectRoot "mcp_config.json") $TargetDir
Copy-Item -Force (Join-Path $ProjectRoot "hooks.json") $TargetDir
Copy-Item -Force (Join-Path $ProjectRoot "README.md") $TargetDir
Copy-Item -Force (Join-Path $ProjectRoot "launch_quota_badge.vbs") $TargetDir
Copy-Item -Force (Join-Path $ProjectRoot "assets\*") (Join-Path $TargetDir "assets")
Copy-Item -Force (Join-Path $ProjectRoot "server\*.py") (Join-Path $TargetDir "server")
Copy-Item -Force (Join-Path $ProjectRoot "ui\*") (Join-Path $TargetDir "ui")
Copy-Item -Force (Join-Path $ProjectRoot "sidecars\floating-badge\*") (Join-Path $TargetDir "sidecars\floating-badge")
Copy-Item -Force (Join-Path $ProjectRoot "scripts\*") (Join-Path $TargetDir "scripts")

Write-Host "已同步部署至: $TargetDir" -ForegroundColor Green
Write-Host "如修改了 floating_badge.py，请退出旧悬浮窗后运行 scripts\start_badge.ps1 重启；如修改了 mcp_server.py，请在 MCP Servers 中重启服务。"
