$PluginRoot = Split-Path -Parent $PSScriptRoot
$ScriptPath = Join-Path $PluginRoot "server\floating_badge.py"
$DataDir = Join-Path $env:USERPROFILE ".gemini\antigravity\plugin_data\antigravity-quota-monitor"

$pyw = Get-Command pythonw -ErrorAction SilentlyContinue
if ($pyw) {
    Start-Process -FilePath $pyw.Source -ArgumentList @("`"$ScriptPath`"", "--data-dir", "`"$DataDir`"", "--follow-antigravity") -WindowStyle Hidden
} else {
    $py = Get-Command python -ErrorAction Stop
    Start-Process -FilePath $py.Source -ArgumentList @("`"$ScriptPath`"", "--data-dir", "`"$DataDir`"", "--follow-antigravity") -WindowStyle Hidden
}
