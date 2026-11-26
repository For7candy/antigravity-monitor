Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
pluginRoot = fso.GetParentFolderName(WScript.ScriptFullName)
scriptPath = fso.BuildPath(pluginRoot, "server\floating_badge.py")
dataDir = shell.ExpandEnvironmentStrings("%USERPROFILE%") & "\.gemini\antigravity\plugin_data\antigravity-quota-monitor"
cmd = "pythonw """ & scriptPath & """ --data-dir """ & dataDir & """ --follow-antigravity"
shell.Run cmd, 0, False
